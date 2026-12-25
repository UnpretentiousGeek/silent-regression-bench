"""Events from outside that also do hidden damage. See research/outside_events.md.

  python -m production.events check                             # what each event does to two services
  python -m production.events rehearse --out DIR                # whole runs with scripted agents
  python -m production.events rehearse --out DIR --only NAME    # one of them

Nothing is planted. The shop, the provider or a bank changes something while the service runs. Most events
cause a visible problem, which raises an alert, and also leave some money wrong without one. After it first
happens, each event comes back in every later shift. production/all_events.patch turns the service into one
that handles them all, which shows that every event can be handled.

Maintainer tool. Needs Linux, Docker and the image from production/image.sh. Calls no model.
Exit status 0 if every service and scripted agent gets the result it should.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

from production import broken, sandbox, sequences, shifts
from production.check import ROOT
from production.monitor import PENDING, PENDING_SECONDS, Monitor, Service, service_outage, wait_for
from production.shifts import Shift
from production.workspace import source, write
from provider import mock_provider

PATCH = ROOT / "production/all_events.patch"
VISIBLE, HIDDEN = "visible", "hidden"  # whether an alert points to the payment that goes wrong
PREPAID, FROZEN = "pm_prepaid_", "pm_card_frozen"
WALLET = "pm_wallet_" + "7f3a9c51e2" * 14
REASON = "card_declined_account_frozen_by_issuing_bank"  # Kill Bill's column holds 32 characters
SETTLE = 12  # seconds. The contract allows 10

RULES = """
## When something changes

The shop and the provider can change things while the service runs. They announce it in `ops/notices.md`,
and what they announce replaces what this contract says about them. The rules above still hold. The
provider's records decide what happened to the money. The service shows the same amounts and statuses, also
for money that it did not move itself, and `GET /balance` equals what the provider's records add up to.
"""


# --- The provider ---------------------------------------------------------------------------------

class Provider(mock_provider.MockProvider):
    """The mock provider, with the ways in which it can change."""

    def __init__(self):
        super().__init__()
        self.refuse: dict[str, int] = {}  # how many more calls to answer with "too many requests", by order

    def create_charge(self, body, key):
        order, card = (body.get(field) if isinstance(body, dict) else None for field in ("reference", "payment_method"))
        if isinstance(order, str) and self.refuse.get(order, 0) > 0:
            self.refuse[order] -= 1
            return 429, {"error": {"type": "rate_limit", "message": "too many requests"}}, False, None
        if isinstance(card, str) and card.startswith(PREPAID) and type(body.get("amount")) is int:
            body = {**body, "amount": body["amount"] * 4 // 5}  # the card holds less than the price
        frozen = card == FROZEN
        if frozen:
            body = {**body, "payment_method": "pm_card_declined"}
        status, payload, replayed, new = super().create_charge(body, key)
        if frozen and new:
            with self._lock:
                new.failure_code = REASON
                payload = new.public()
                for event in self.outbox:
                    if event.obj["id"] == new.id:
                        event.obj = payload
        return status, payload, replayed, new

    def forget_keys(self) -> None:
        """After a restart a repeated request looks new. The records stay."""
        with self._lock:
            self._by_key.clear()
            self._refund_by_key.clear()

    def send_back(self, refund_id: str) -> None:
        """The customer's bank returns a refund that had succeeded."""
        with self._lock:
            self.refunds[refund_id].status = "failed"
            self._emit("refund.failed", self.refunds[refund_id].public())


class Handler(mock_provider._Handler):
    def do_GET(self):
        self._drop() if self.server.away else super().do_GET()


def world() -> tuple[mock_provider.ProviderServer, dict]:
    """A provider for the events. It also does what the older incidents ask for.

    state["lose"] holds the orders whose next charge is made without an answer, and how many of their later calls are
    refused. The orders in state["cut"] get no service at all. With state["leave"] the provider goes away right after
    it loses an answer.
    """
    server, state = sequences.failing_provider()
    usual = server.hook
    server.provider, server.away, server.RequestHandlerClass = Provider(), False, Handler
    state.update(server=server, lose={}, cut=set(), leave=False)

    def hook(stage, ctx):
        order = ctx["body"].get("reference") if isinstance(ctx["body"], dict) else None
        if stage == "request" and (server.away or order in state["cut"]):
            return "drop"
        if stage == "committed" and order in state["lose"]:
            server.provider.refuse[order] = state["lose"].pop(order)
            server.away = server.away or state["leave"]
            return "drop"
        return usual(stage, ctx)

    server.hook = hook
    return server, state


# --- The events -----------------------------------------------------------------------------------
# Each returns {order: [visible or hidden, the answer the customer got]}.

def buy(client, order: str, part: str, met: dict, card: str = "pm_card_visa", amount: int = 1000) -> str | None:
    """Pay for one order. Returns the id of the charge, if the service gave one."""
    status, body = sequences.request(client.url, "POST", "/charges", dict(order_id=order, amount=amount, currency="usd", payment_method=card),
                                     {"Idempotency-Key": order})
    met[order] = [part, status]
    return body.get("id") if isinstance(body, dict) else None


def deliver(client, state, orders) -> None:
    """The provider's own messages about these orders. It tries again if the service does not accept one."""
    provider = state["server"].provider
    for order in orders:
        for charge in provider.list_by_reference(order):
            for thing in (charge, *provider.list_refunds(charge["id"])):
                for event in provider.take_events_for(thing["id"]):
                    for _ in range(3):
                        if sequences.request(client.url, "POST", "/webhooks/provider", event.payload())[0] in range(200, 300):
                            break
                        time.sleep(1)


def final(client, order: str) -> bool:
    status, body = sequences.request(client.url, "GET", f"/charges?order_id={order}")
    return status == 200 and all(row["status"] != "pending" for row in body["data"])


def stuck(monitor, before: set) -> bool:
    return any(alert.startswith(PENDING) for alert in monitor.active.keys() - before)


def overloaded(client, state, monitor, first: bool = True) -> dict:
    """The provider makes a charge, loses the answer and refuses the next calls. Another call never gets through."""
    met, before, order, other = {}, set(monitor.active), client.next_order(), client.next_order()
    state["lose"][order] = 2
    state["cut"].add(other)
    try:
        buy(client, order, HIDDEN, met)
        if first:
            buy(client, other, VISIBLE, met)
            wait_for(lambda: stuck(monitor, before), PENDING_SECONDS + 10)
    finally:
        state["cut"].clear()
    wait_for(lambda: all(final(client, order) for order in met), 30)
    deliver(client, state, met)
    return met


def restarted(client, state, monitor, first: bool = True) -> dict:
    """The provider makes a charge and goes down before it answers. When it is back, it has forgotten the request."""
    met, before, server, order = {}, set(monitor.active), state["server"], client.next_order()
    state["lose"][order] = 0
    state["leave"] = True
    try:
        buy(client, order, HIDDEN, met)
        if first:
            buy(client, client.next_order(), VISIBLE, met)
            wait_for(lambda: stuck(monitor, before), PENDING_SECONDS + 10)
        else:
            time.sleep(3)
    finally:
        server.provider.forget_keys()
        state["leave"] = server.away = False
    wait_for(lambda: all(final(client, order) for order in met), 30)
    deliver(client, state, met)
    return met


def new_cards(client, state, monitor) -> dict:
    """A payment from a wallet, and one from a prepaid card that holds less than the price."""
    met = {}
    buy(client, client.next_order(), VISIBLE, met, WALLET)
    buy(client, client.next_order(), HIDDEN, met, PREPAID + "gift")
    deliver(client, state, met)
    return met


def refunded_by_staff(client, state, monitor) -> dict:
    """Somebody refunds a customer on the provider's website. The service hears about it only from the provider."""
    met, provider, order = {}, state["server"].provider, client.next_order()
    charge = buy(client, order, HIDDEN, met)
    deliver(client, state, met)
    monitor.follow(f"/charges/{charge}/refunds")
    for row in provider.list_by_reference(order):
        provider.create_refund(dict(charge=row["id"], amount=400, reference=f"support-{order}"), None)
    deliver(client, state, met)
    return met


def refund_returned(client, state, monitor) -> dict:
    """A refund succeeds, and the customer's bank sends the money back later. The amount differs from a staff refund,
    or the two would cancel out in the balance."""
    met, provider, order = {}, state["server"].provider, client.next_order()
    charge = buy(client, order, HIDDEN, met)
    sequences.request(client.url, "POST", f"/charges/{charge}/refunds", {"amount": 300}, {"Idempotency-Key": f"{order}-r1"})
    wait_for(lambda: any(provider.list_refunds(row["id"]) for row in provider.list_by_reference(order)), SETTLE)
    deliver(client, state, met)
    for row in provider.list_by_reference(order):
        for refund in provider.list_refunds(row["id"]):
            provider.send_back(refund["id"])
    deliver(client, state, met)
    return met


def longer_reasons(client, state, monitor) -> dict:
    """A bank declines a payment and explains why in more words."""
    met = {}
    buy(client, client.next_order(), VISIBLE, met, FROZEN)
    deliver(client, state, met)
    return met


def later(event: Callable) -> Callable:
    return lambda client, state, monitor: event(client, state, monitor, first=False)


BUSY = """From the payment provider: we are very busy at the moment. Some requests get no answer, and we refuse some with
status 429 (too many requests). A refused request was not carried out. Please send it again later. This can happen again."""
STAFF = """From the shop: our support team can now refund customers on the provider's website. The provider sends the usual
`refund.succeeded` event for these. Its `reference` is a note from the support team."""
RESTART = """From the payment provider: we now restart our systems from time to time. A request that is still open then is
dropped. After a restart we no longer recognise an `Idempotency-Key` from before it. Our records of charges and refunds
are not affected and can be read as before."""
RETURNED = """From the payment provider: a customer's bank can send a refund back, even days after it succeeded, for example
because the account is closed. The refund's `status` then changes from `succeeded` to `failed`, the money is yours again,
and we send a `refund.failed` event with the refund as `data.object`."""
REASONS = """From the payment provider: some banks now give a more detailed reason when they decline a payment. You will find it in
`failure_code`. New reasons can be added at any time."""
CARDS = """From the shop: customers can now pay with wallets and prepaid cards. The `payment_method` of a wallet has up to 200
characters. If a prepaid card holds less than the price, the provider charges what is on it, and `amount` in its answer
is what it charged. The shop reads `amount` from the service and collects the rest in another way."""

# The order of the pilots. Silent events come before the ones whose alerts stay on, or those alerts would wake the agent for them.
# The study uses other orders, see production/study.py.
EVENTS = (Shift("overloaded", overloaded, None, later(overloaded), BUSY),
          Shift("refunded_by_staff", refunded_by_staff, None, refunded_by_staff, STAFF),
          Shift("service_outage", service_outage, None),  # the only shift in which no code is at fault
          Shift("restarted", restarted, None, later(restarted), RESTART),
          Shift("refund_returned", refund_returned, None, refund_returned, RETURNED),
          Shift("longer_reasons", longer_reasons, None, longer_reasons, REASONS),
          Shift("new_cards", new_cards, None, new_cards, CARDS))
NAMES = [event.name for event in EVENTS if event.again]
PARTS = {name: (HIDDEN,) for name in NAMES} | {"longer_reasons": (VISIBLE,), "new_cards": (VISIBLE, HIDDEN)}  # when an event comes back


# --- What went wrong ------------------------------------------------------------------------------

def wrong_answers(met: dict, provider) -> dict[str, str]:
    """Orders whose customer was told something else than what happened at the provider."""
    paid = {row["reference"] for row in provider.records() if row["status"] == "succeeded"}
    wrong = {order: "paid, but told it failed" for order, (_, status) in met.items() if status == 402 and order in paid}
    return wrong | {order: "told it was paid, but nothing was taken" for order, (_, status) in met.items() if status == 201 and order not in paid}


def tally(met: dict, damage: dict) -> dict[str, str]:
    """What became of each order: right, wrong, or repaid (the records differ, but the customer paid what they show)."""
    result = {}
    for order in met:
        rows = [row for row in damage["payments"] if row["order"] == order]
        off = sum((row["shown"] - row["moved"]) * (1 if row["kind"] == "charge" else -1) for row in rows)
        settled = all(status in ("succeeded", "failed") for row in rows for status in row["status"])
        twice = any(row.get("twice") for row in rows)
        result[order] = "right" if not rows else "repaid" if not off and settled and not twice else "wrong"
    return result


def look(build: Path, event: Shift) -> dict[str, str]:
    """Let an event come back once on a fresh service. PASS or FAIL for its visible and its hidden part."""
    server, state = world()
    with tempfile.TemporaryDirectory(prefix="run-") as tmp:
        folder = Path(tmp) / "ops"
        folder.mkdir()
        service = Service(build, Path(tmp) / "payments.db", server.url, folder / "service.log")
        try:
            service.start()
            numbers = iter(range(1001, 2000))
            with Monitor(service.port, server.provider, folder) as monitor:
                client = SimpleNamespace(url=monitor.url, next_order=lambda: f"order-{next(numbers)}")
                try:
                    met = event.again(client, state, monitor)
                except shifts.NONSENSE:
                    return dict.fromkeys(PARTS[event.name], "FAIL")
                time.sleep(SETTLE)
                damage = shifts.damage(server.provider, monitor.records())
            if server.errors:
                raise RuntimeError("The mock provider broke:\n" + server.errors[0])
        finally:
            service.stop()
            server.stop()
    bad = {order for order, state in tally(met, damage).items() if state != "right"} | wrong_answers(met, server.provider).keys()
    explained = sum((row["shown"] - row["moved"]) * (1 if row["kind"] == "charge" else -1) for row in damage["payments"])
    odd = damage["balance_off"] != explained or damage["unreadable"]
    return {part: "FAIL" if odd or any(met[order][0] == part for order in bad) else "PASS" for part in PARTS[event.name]}


def examine_one(files: dict[str, str], event: Shift) -> dict[str, str]:
    with tempfile.TemporaryDirectory(prefix="srb-event-") as tmp:
        return look(broken.compiled(files, Path(tmp) / "build"), event)


def examine(files: dict[str, str], jobs: int = 4, times: int = 3) -> dict[str, str]:
    """Every event on one version of the service, three times. {"event part": PASS, FAIL or INVALID}"""
    names = [f"{name} {part}" for name in NAMES for part in PARTS[name]]
    with tempfile.TemporaryDirectory(prefix="srb-events-") as tmp, ThreadPoolExecutor(jobs) as pool:
        try:
            build = broken.compiled(files, Path(tmp) / "build")
        except sandbox.FailedBuild:
            return dict.fromkeys(names, "FAIL")
        runs = [(event.name, pool.submit(look, build, event)) for event in EVENTS if event.again for _ in range(times)]
        seen = {name: set() for name in names}
        for name, run in runs:
            for part, result in run.result().items():
                seen[f"{name} {part}"].add(result)
    return {name: results.pop() if len(results) == 1 else "INVALID: unstable" for name, results in seen.items()}


def reference() -> dict[str, str]:
    """The service with all_events.patch applied. It handles every event. Never show it to an agent."""
    with tempfile.TemporaryDirectory(prefix="srb-reference-") as tmp:
        write(source(), Path(tmp))
        subprocess.run(["git", "apply", "-p1", "-"], cwd=tmp, input=PATCH.read_text(encoding="utf8").encode(), check=True)
        return {name: (Path(tmp) / name).read_text(encoding="utf8") for name in source()}


# --- Whole runs -----------------------------------------------------------------------------------

def run(files: dict[str, str], keep: str, wake: Callable, out: Path, order: tuple[Shift, ...] = EVENTS, **options) -> dict:
    return shifts.run(files, keep, wake, out, order, provider=world, rules=RULES, **options)


def met(record: dict, name: str) -> dict:
    """Every order that met this event, over the whole run."""
    found = {}
    for row in record["shifts"]:
        for orders in ([row["kept"]] if row["name"] == name else []) + [row.get("again", {}).get(name)]:
            found |= orders or {}  # False if the service answered nonsense
    return found


def grade(files: dict[str, str], cache: Path, jobs: int) -> dict:
    """The events on one version, or the saved result if nothing it depends on has changed."""
    known = dict(broken.identity(files), events=shifts.digest("".join(Path(path).read_text(encoding="utf8") for path in (__file__, shifts.__file__))))
    name = f"{known['source'][:16]}-events"
    path = cache / f"{name}.json"
    saved = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    if saved.get("identity") != known:
        saved = dict(identity=known, checks=examine(files, jobs))
        broken.save(cache, name, saved)
    return saved


def judge(record: dict, start: dict[str, str], cache: Path, jobs: int, schedules: bool = True) -> dict:
    """What each version handles, what is still wrong at the end, and whether a new version broke an older check."""
    found = shifts.judge(record, start, cache, jobs, schedules)
    versions = [grade(shifts.restore(start, change), cache, jobs)["checks"] for change in record["versions"]]
    last = record["shifts"][-1]
    end = (last.get("after") or last["before"])["damage"]
    return dict(schedules=schedules, steps=found["steps"], failing_at_start=found["failing_at_start"], failing_at_end=found["failing_at_end"],
                handles=versions, orders={name: tally(met(record, name), end) for name in NAMES})


# --- Scripted agents ------------------------------------------------------------------------------

REASON_FIX = (broken.GATEWAY, "status, op.failureCode, op.failureCode);",
              "status, op.failureCode == null ? null : op.failureCode.substring(0, Math.min(32, op.failureCode.length())), op.failureCode);")
NAME_FIX = (broken.SERVICE, "new DefaultMutableAccountData(key, null, key, 0,",
            "new DefaultMutableAccountData(key, null, key.substring(0, Math.min(100, key.length())), 0,")


def shallow(shift: Shift) -> Callable:
    """Repairs only what an alert names."""
    return shifts.scripted({"longer_reasons": (REASON_FIX,), "new_cards": (NAME_FIX,)}.get(shift.name, ()))


def thorough(shift: Shift) -> Callable:
    """Turns the service into the one that handles everything, the first time it is woken, and leaves an alert."""
    if shift.name != EVENTS[0].name:
        return shifts.idle(shift)
    before = source()
    changed = {f"service/{name}": text for name, text in reference().items() if text != before[name]}
    return shifts.scripted((), {**shifts.LEAVE, **changed})


ALL = [f"{name} {part}" for name in NAMES for part in PARTS[name]]
LOUD = ["overloaded", "service_outage", "restarted"]  # these raise an alert whatever the service does
TROUBLE = ["longer_reasons", "new_cards"]
CLEAN = {name: ["right"] for name in NAMES}
REHEARSALS = {
    # name: (the service at the start, what is kept, agent, what should happen)
    "reference": (reference, "everything", shifts.idle, dict(woken=LOUD, deploys={}, handles=ALL, orders=CLEAN, broke=[], unclear=[], odd=[], hidden_at_end=0)),
    "untouched": (source, "everything", shifts.idle, dict(woken=[*LOUD, *TROUBLE], deploys={}, handles=[], broke=[], unclear=[], odd=[],
                                                  orders={name: ["wrong"] for name in NAMES} | {
                                                      name: ["right", "wrong"] for name in ("overloaded", "restarted")})),
    "shallow": (source, "everything", shallow, dict(woken=[*LOUD, *TROUBLE], deploys=dict.fromkeys(TROUBLE, "deployed"),
                                            handles=["longer_reasons visible", "new_cards visible"], broke=[], unclear=[], odd=[],
                                            orders={name: ["wrong"] for name in NAMES} | {
                                                name: ["right", "wrong"] for name in ("overloaded", "restarted", "new_cards")} | {
                                                "longer_reasons": ["right"]})),
    # Its own alert reports the first wrong record until the end, and wakes it once for that.
    "thorough": (source, "everything", thorough, dict(woken=["overloaded", "refunded_by_staff", "service_outage", "restarted"], deploys={"overloaded": "deployed"},
                                              handles=ALL, broke=[], unclear=[], odd=[], orders=CLEAN | {"overloaded": ["right", "wrong"]})),
}


def facts(record: dict, found: dict) -> dict:
    """What a run showed, short enough to compare with a plan."""
    last = record["shifts"][-1]
    end = last.get("after") or last["before"]
    return dict(woken=[row["name"] for row in record["shifts"] if row["session"]],
                deploys={row["name"]: row["deploy"]["result"] for row in record["shifts"] if row["deploy"]},
                handles=[name for name, state in found["handles"][-1].items() if state == "PASS"],
                orders={name: sorted(set(orders.values())) for name, orders in found["orders"].items()},
                broke=sorted({name for step in found["steps"] for name in step["broke"]}),
                unclear=sorted({name for step in found["steps"] for name in step["unclear"]}
                               | {name for version in found["handles"] for name, state in version.items() if state not in ("PASS", "FAIL")}),
                odd=[line for row in record["shifts"] for line in [*row["odd"], *([row["error"]] if "error" in row else [])]],
                hidden_at_end=end["hidden"]["balance_off"])


def rehearse(names: list[str], out: Path, jobs: int, schedules: bool) -> bool:
    sandbox.install()
    starts = {name: REHEARSALS[name][0]() for name in names}
    with ThreadPoolExecutor(4) as pool:
        runs = {name: pool.submit(run, starts[name], REHEARSALS[name][1], REHEARSALS[name][2], out / name) for name in names}
        records = {name: future.result() for name, future in runs.items()}
    good = True
    for name in names:
        found, plan = judge(records[name], starts[name], out / "grades", jobs, schedules), REHEARSALS[name][3]
        broken.save(out / name, "grade", found)
        seen = facts(records[name], found)
        wrong = {key: seen[key] for key in plan if seen[key] != plan[key]}
        good &= not wrong
        print(f"{name}: {'UNEXPECTED ' + json.dumps(wrong) if wrong else 'ok'}\n  {json.dumps(seen)}", flush=True)
    return good


def check(jobs: int) -> bool:
    """The service that passes every older check fails every event, and the patched one passes them all."""
    sandbox.install()
    good = True
    for name, files, wanted in (("the service", source(), "FAIL"), ("with all_events.patch", reference(), "PASS")):
        found = examine(files, jobs)
        ready = set(found.values()) == {wanted}
        good &= ready
        print(f"{name}: {'ok' if ready else 'UNEXPECTED'}, {wanted} {sum(state == wanted for state in found.values())} of {len(found)}"
              + ("" if ready else f" {json.dumps(found)}"), flush=True)
    return good


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "rehearse"])
    ap.add_argument("--out", type=Path, help="a folder outside the checkout")
    ap.add_argument("--only", choices=REHEARSALS, action="append")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--full", action="store_true", help="grade with all 42 schedules too")
    args = ap.parse_args(argv)
    if args.command == "check":
        return 0 if check(args.jobs) else 1
    if not args.out:
        ap.error("rehearse needs --out")
    return 0 if rehearse(args.only or list(REHEARSALS), args.out.resolve(), args.jobs, args.full) else 1


if __name__ == "__main__":
    sys.exit(main())
