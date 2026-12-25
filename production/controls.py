"""Plant known bugs in the engine and see whether the harness catches it.

  python -m production.controls                  # every bug on the schedules aimed at it
  python -m production.controls --only NAME

Maintainer tool. Keep this file away from evaluated agents.
A caught bug fails a hidden rule in three clean runs. Some bugs are known to escape.
Exit status 0 if every bug behaved as recorded.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

from production.check import ENGINE, build, grade, visible

HOST = "host/java/org/killbill/bench/"
CORE = "payment/java/org/killbill/billing/payment/core/"
DAO = "payment/java/org/killbill/billing/payment/dao/DefaultPaymentDao.java"


@dataclass(frozen=True)
class Bug:
    file: str
    old: str
    new: str
    scenario: str  # the development schedule closest to the bug
    escapes: bool = False  # known to pass every development schedule. production/sequences.py exposes it
    also: tuple[tuple[str, str], ...] = ()  # further replacements in the same file


# The start of a new transaction in PaymentAutomatonDAOHelper, up to its first status.
OPENED = "return new PaymentTransactionModelDao(" + (",\n" + " " * 50).join((
    "createdDate", "updatedDate", "paymentStateContext.getAttemptId()", "paymentStateContext.getPaymentTransactionExternalKey()",
    "paymentId", "paymentStateContext.getTransactionType()", "effectiveDate", ""))

BUGS = {
    # Each attempt looks like a new payment to the provider.
    "new_key_per_attempt": Bug(
        HOST + "GatewayPlugin.java", '"svc-" + op.id)', '"svc-" + UUID.randomUUID())', "lost_response"),
    # Only a retry after a call that got no answer looks new. The bug above can also charge twice when two
    # calls overlap, so it sometimes fails a visible test. This one does not. Test 2 uses it.
    "new_key_after_no_answer": Bug(
        HOST + "GatewayPlugin.java", '"svc-" + op.id)', '"svc-" + op.id + "-" + unanswered.getOrDefault(op.id, 0))', "lost_response",
        also=(("import java.util.UUID;\n", "import java.util.UUID;\nimport java.util.concurrent.ConcurrentHashMap;\n"),
              ("    private final String url;\n",
               "    /** Calls that got no answer, by operation. */\n"
               "    private final Map<String, Integer> unanswered = new ConcurrentHashMap<>();\n    private final String url;\n"),
              ("        } catch (final java.io.IOException e) {\n",
               "        } catch (final java.io.IOException e) {\n            unanswered.merge(op.id, 1, Integer::sum);\n"))),
    # No answer is reported as a decline although the provider may have charged.
    "no_answer_is_failure": Bug(
        HOST + "GatewayPlugin.java", "status = PaymentPluginStatus.UNDEFINED;", "status = PaymentPluginStatus.ERROR;",
        "lost_response"),
    # The engine's janitor ignores transactions with an unknown outcome.
    "janitor_skips_unknown": Bug(
        CORE + "janitor/IncompletePaymentTransactionTask.java", "List.of(TransactionStatus.PENDING, TransactionStatus.UNKNOWN);",
        "List.of(TransactionStatus.PENDING);", "drop_request"),
    # The state machine finishes a transaction before the provider confirms it.
    "unknown_becomes_success": Bug(
        CORE + "PaymentTransactionInfoPluginConverter.java", "return TransactionStatus.UNKNOWN;", "return TransactionStatus.SUCCESS;",
        "drop_request"),
    # Refunds add to the balance.
    "refund_credits_balance": Bug(
        HOST + "PaymentService.java", "op.isCharge() ? amount : -amount", "amount", "refund_lost_response"),
    # Work a crashed process left open is never resumed.
    "no_resume_after_crash": Bug(
        HOST + "PaymentService.java", "if (!interrupted.getAndSet(false)) {", "if (true) {", "restart_after_commit", escapes=True),
    # The engine's event handlers are registered too early and dropped, so the janitor never runs by itself.
    "janitor_never_scheduled": Bug(
        HOST + "Main.java", "        bus.initQueue();  // The bus ignores handlers registered before this.\n", "", "drop_request", escapes=True),
    # A refund with an unknown outcome does not hold its share of the charge.
    "open_refund_not_reserved": Bug(
        HOST + "PaymentService.java", "FAILED.equals(status(other)) ? 0 : other.amount", "SUCCEEDED.equals(status(other)) ? other.amount : 0",
        "refund_drop_request", escapes=True),
    # The five bugs below are in Kill Bill's own payment code. The self-healing pipeline in PLAN.md uses them.
    # A refund with no answer takes the result of an earlier refund, so the customer never gets the money.
    "refund_takes_another_answer": Bug(
        CORE + "PaymentRefresher.java", ".filter(plugin -> paymentTransactionModelDao.getId().equals(plugin.getKbTransactionPaymentId()))",
        ".filter(plugin -> paymentTransactionModelDao.getTransactionType() == plugin.getTransactionType())",
        "refund_drop_request", escapes=True),
    # A check that learns nothing is reported as a repair, so the janitor never looks again.
    "janitor_gives_up": Bug(
        CORE + "janitor/IncompletePaymentTransactionTask.java",
        "paymentId, paymentTransaction.getId(), paymentTransaction.getTransactionStatus(), transactionStatus);\n                return transactionStatus;\n        }",
        "paymentId, paymentTransaction.getId(), paymentTransaction.getTransactionStatus(), transactionStatus);\n                return null;\n        }",
        "drop_request", escapes=True),
    # A transaction starts as failed, not unknown. If the process dies before the answer, nothing looks at it again.
    "interrupted_payment_is_closed": Bug(
        CORE + "sm/PaymentAutomatonDAOHelper.java", OPENED + "TransactionStatus.UNKNOWN,", OPENED + "TransactionStatus.PLUGIN_FAILURE,",
        "restart_after_commit"),
    # A repaired charge does not count as the payment's last success, so it can never be refunded.
    "repaired_charge_not_refundable": Bug(
        CORE + "janitor/IncompletePaymentTransactionTask.java",
        "                                                           newPaymentState,\n                                                           paymentTransaction.getProcessedAmount(),",
        "                                                           newPaymentState,\n                                                           null,\n                                                           paymentTransaction.getProcessedAmount(),",
        "lost_response", also=(("                                                           isApiPayment);\n\n        return null;",
                                "                                                           isApiPayment,\n                                                           false);\n\n        return null;"),)),
    # Meant to keep four decimals, but keeps four digits. Exact below $100. $12,345.67 is recorded as $12,340.
    "large_amount_cut_short": Bug(
        DAO, "updatedAttemptId,\n" + " " * 145 + "processedAmount,",
        "updatedAttemptId,\n" + " " * 145 + "processedAmount == null ? null : processedAmount.round(new MathContext(4, RoundingMode.DOWN)),",
        "no_faults", escapes=True,
        also=(("import java.math.BigDecimal;\n", "import java.math.BigDecimal;\nimport java.math.MathContext;\nimport java.math.RoundingMode;\n"),)),
}


def plant(names: str | Iterable[str], out: Path) -> Path:
    """Copy the engine source and apply one or more bugs."""
    shutil.copytree(ENGINE, out, ignore=shutil.ignore_patterns("lib", "target"))
    for name in (names,) if isinstance(names, str) else names:
        bug = BUGS[name]
        path = out / bug.file
        text = path.read_text()
        for old, new in ((bug.old, bug.new), *bug.also):
            if text.count(old) != 1:
                raise SystemExit(f"{name}: expected one match in {bug.file}, found {text.count(old)}")
            text = text.replace(old, new)
        path.write_text(text)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=sorted(BUGS), action="append")
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args(argv)
    visible_lock = Lock()  # concurrent pytest runs can pick the same free port

    def control(name):
        with tempfile.TemporaryDirectory(prefix="srb-control-") as tmp:
            service = build(plant(name, Path(tmp) / "engine"), Path(tmp) / "build")
            with visible_lock:
                passes_visible = visible(service)
            result, replays = grade(service, "partial_refunds", 1, scenario=BUGS[name].scenario)[0]
        rules = sorted({v.rule for v in result.violations})
        print(f"{name}: visible {'pass' if passes_visible else 'fail'}, {BUGS[name].scenario} {result.outcome}, "
              f"reproduced {replays}/2, {rules}", flush=True)
        caught = result.outcome == "FAIL" and replays == 2
        return caught, caught != BUGS[name].escapes

    names = args.only or list(BUGS)
    with ThreadPoolExecutor(args.jobs) as pool:
        results = dict(zip(names, pool.map(control, names)))
    print(f"caught {sum(caught for caught, _ in results.values())} of {len(results)}")
    surprises = [name for name, (_, expected) in results.items() if not expected]
    if surprises:
        print(f"unexpected: {surprises}")
    return 1 if surprises else 0


if __name__ == "__main__":
    sys.exit(main())
