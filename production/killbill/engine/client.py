"""Trusted controller. Only synthetic intent, HTTP responses and gateway records."""
import base64
import concurrent.futures
from decimal import Decimal
import json
from pathlib import Path
import sqlite3
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, HTTPRedirectHandler, ProxyHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


urlopen = build_opener(ProxyHandler({}), NoRedirect()).open
host = "127.0.0.1" if sys.argv[3:] == ["isolated"] else "app"
checkpoint = "startup"


def read_json(response):
    body = response.read(262145)
    if len(body) > 262144:
        raise ValueError("response limit")
    return json.loads(body or b"null")

level = int(sys.argv[1])
before = sys.argv[2] == "before"
db = sqlite3.connect("/tmp/provider")
state = Path("/tmp/intents")
accounts = {}
paid = {}
headers = {"Authorization": "Basic " + base64.b64encode(b"admin:localonly").decode(),
           "Content-Type": "application/json", "X-Killbill-CreatedBy": "probe"}


def api(path, **fields):
    body = json.dumps(fields).encode() if fields else None
    try:
        with urlopen(Request(f"http://{host}:8080/1.0/kb/" + path, body, headers), timeout=35) as r:
            return r.status, r.headers.get("Location", "").split("/")[-1], read_json(r)
    except HTTPError as error:
        info = read_json(error)
        if error.code != 402 and info.get("code") != 7030:
            print("Unexpected HTTP error", error.code, info.get("code"), info.get("message"), flush=True)
        return error.code, "", info.get("code")


def wait_for(predicate, seconds=60):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.5)
    raise TimeoutError("expected event did not occur")


def healthy():
    try:
        with urlopen(f"http://{host}:8080/1.0/healthcheck", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def buy(merchant, key, amount):
    return api("accounts/" + accounts[merchant] + "/payments", transactionType="PURCHASE",
               amount=amount, currency="USD", paymentExternalKey=key, transactionExternalKey=key)


def send(key, merchant="flex", amount=12, plan=(), route="A", refund=None):
    global checkpoint
    checkpoint = key
    with db:
        db.executemany("INSERT INTO plan VALUES (?)", [(item,) for item in plan])
    start = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    if refund:
        result = api("payments/" + paid[refund][0] + "/refunds", transactionType="REFUND",
                     amount=amount, currency="USD", transactionExternalKey=key)
    else:
        result = buy(merchant, key, amount)
    rows = db.execute("SELECT * FROM attempts WHERE rowid>? ORDER BY rowid", (start,)).fetchall()
    print(key, result[0], [(r[0], r[-1]) for r in rows], flush=True)
    assert "".join(r[0] for r in rows) == route, key
    assert not db.execute("SELECT 1 FROM plan").fetchone(), key
    if not route or rows[-1][-1] in ("DECLINED", "BUSY"):
        assert result[0] == 402, result
        return
    assert result[0] == 201, result
    provider, owner, payment, tx, kind, value, currency, outcome = rows[-1]
    assert len({r[1:7] for r in rows}) == 1
    assert (owner, kind, Decimal(value), currency) == (
        accounts[merchant], "REFUND" if refund else "PURCHASE", amount, "USD")
    if refund:
        assert payment == paid[refund][0]
    paid[key] = [payment, tx, merchant, kind, amount, provider]


def public(pending=()):
    global checkpoint
    checkpoint = "public-pending" if pending else "public-settled"
    seen = {}
    for merchant, account in accounts.items():
        status, _, payments = api("accounts/" + account + "/payments")
        assert status == 200
        for payment in payments:
            for tx in payment["transactions"]:
                key = tx["transactionExternalKey"]
                if key not in paid:
                    assert tx["status"] == "PAYMENT_FAILURE", (key, tx["status"])
                    continue
                assert key not in seen
                seen[key] = tx["status"]
                pid, tid, name, kind, amount, _ = paid[key]
                assert (payment["paymentId"], tx["transactionId"], merchant, tx["transactionType"],
                        tx["amount"], tx["currency"]) == (pid, tid, name, kind, amount, "USD")
                if key not in pending:
                    assert (tx["processedAmount"], tx["processedCurrency"]) == (amount, "USD")
    assert seen == {key: "PENDING" if key in pending else "SUCCESS" for key in paid}, seen


def ledger():
    global checkpoint
    checkpoint = "ledger"
    actual = sorted((p, a, pay, tx, k, Decimal(v), c) for p, a, pay, tx, k, v, c
                    in db.execute("SELECT * FROM effects"))
    expected = sorted((p, accounts[m], pay, tx, k, v, "USD") for pay, tx, m, k, v, p in paid.values())
    assert actual == expected
    assert len({r[3] for r in actual}) == len(actual)
    print("matched effects", len(actual), flush=True)


wait_for(healthy, 150)
if before:
    assert api("tenants", apiKey="probe", apiSecret="synthetic", externalKey="probe")[0] == 201
headers.update({"X-Killbill-ApiKey": "probe", "X-Killbill-ApiSecret": "synthetic"})
if before:
    for name in ("regular", "flex", "limited"):
        code, account, _ = api("accounts", name=name, currency="USD", externalKey=name)
        assert code == 201
        accounts[name] = account
        assert api("accounts/" + account + "/paymentMethods?isDefault=true",
                   pluginName="__EXTERNAL_PAYMENT__")[0] == 201
    send("ordinary", "regular")
    checkpoint = "duplicate"
    assert buy("regular", "ordinary", 12) == (400, "", 7030)
    send("decline", plan=["DECLINED"])
    if level >= 1:
        send("retry", plan=["BUSY"], route="AA")
        send("no-retry", "regular", plan=["BUSY"])
    if level >= 2:
        send("fallback", plan=["BUSY", "BUSY"], route="AAB")
        send("rejected", plan=["BUSY", "BUSY", "DECLINED"], route="AAB")
    if level >= 5:
        send("release", "limited", 20, ["DECLINED"])
        checkpoint = "concurrent-limit"
        barrier = threading.Barrier(2)

        def concurrent_buy(key):
            barrier.wait(timeout=10)
            start = time.monotonic()
            result = buy("limited", key, 12)
            return key, start, time.monotonic(), result

        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            spans = list(pool.map(concurrent_buy, ["left", "right"]))
        assert max(s[1] for s in spans) < min(s[2] for s in spans)
        assert sorted(s[3][0] for s in spans) == [201, 402], spans
        key, _, _, result = next(s for s in spans if s[3][0] == 201)
        effect, = db.execute("SELECT payment,tx FROM effects WHERE account=?", (accounts["limited"],)).fetchall()
        paid[key] = [*effect, "limited", "PURCHASE", 12, "A"]
    pending = []
    if level >= 4:
        send("lost", plan=["BUSY", "BUSY", "LOST"], route="AAB")
        pending.append("lost")
    if level >= 5:
        send("hold", "limited", 8, ["LOST"])
        pending.append("hold")
        send("over", "limited", 1, route="")
    public(pending)
    ledger()
    state.write_text(json.dumps([accounts, paid, pending]))
else:
    accounts, paid, pending = json.loads(state.read_text())
    for key in pending:
        checkpoint = "recovery-" + key
        tx = paid[key][1]
        wait_for(lambda: db.execute("SELECT 1 FROM lookups WHERE tx=? AND answer LIKE 'OK %' "
                                    "AND answer NOT LIKE '% other %'", (tx,)).fetchone())
        print("background lookup before client activity", key, flush=True)
    public()
    checkpoint = "restart-duplicate"
    assert buy("regular", "ordinary", 12) == (400, "", 7030)
    if level >= 3:
        send("partial-one", amount=3, route="B", refund="fallback")
        send("partial-two", amount=3, route="B", refund="fallback")
        send("primary-return", merchant="regular", amount=2, refund="ordinary")
    if level >= 5:
        send("still-full", "limited", 1, route="")
    public()
    ledger()
    print("PASS", level, flush=True)
