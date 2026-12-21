"""Generate a cumulative, trusted development reference on the pinned export."""
from pathlib import Path
import argparse
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = Path("payment/src/main/java/org/killbill/billing/payment")
PKG = "org.killbill.billing.payment.core.merchant."


def change(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError(f"unexpected revision in {path}: {before}")
    path.write_text(text.replace(before, after))


def export(src, dest, level):
    subprocess.run(["bash", HERE.parent / "extract.sh", src, dest, "core"],
                   check=True, stdout=subprocess.DEVNULL)
    root = dest / ROOT
    output = root / "core/merchant"
    output.mkdir()
    for name, first in [("Dispatch", 0), ("Journal", 3), ("Reconcile", 4), ("Limit", 5)]:
        if level >= first:
            file = name + ".java"
            (output / file).write_bytes((HERE / "java" / file).read_bytes())
    for kind in ("Purchase", "Refund"):
        path = root / f"core/sm/payments/{kind}Operation.java"
        call = f"return paymentPluginApi.{kind.lower()}Payment("
        change(path, "import org.killbill.automaton.OperationResult;",
               f"import {PKG}Dispatch;\nimport org.killbill.billing.payment.provider.ExternalPaymentProviderPlugin;\n"
               "import org.killbill.automaton.OperationResult;")
        change(path, call, """if (Dispatch.enabled() && paymentPluginApi instanceof ExternalPaymentProviderPlugin) {
            var request = paymentStateContext;
            return new Dispatch(request.getAccount().getId(), request.getPaymentId(), request.getTransactionId(),
                request.getTransactionType(), request.getAmount(), request.getCurrency(),
                request.getCallContext().getCreatedDate()).execute(request.getAccount().getExternalKey());
        }
        """ + call)
    d = output / "Dispatch.java"
    if level >= 1:
        policy = """if (kind == TransactionType.PURCHASE) {
                try (Connection db = open(); PreparedStatement q = db.prepareStatement(
                        "SELECT retries, secondary_enabled FROM merchant_policy WHERE merchant=?")) {
                    q.setString(1, merchant);
                    try (ResultSet row = q.executeQuery()) {
                        if (row.next()) {
                            retries = Math.max(0, Math.min(2, row.getInt(1)));
                            // secondary
                        }
                    }
                }
            }"""
        change(d, "// policy", policy)
    if level >= 2:
        change(d, "// secondary", "secondary = row.getBoolean(2);")
        change(d, "// failover", """if (secondary && reply.equals("BUSY")) {
                provider = "B";
                // reroute
                reply = attempt(provider, 0);
            }""")
    if level >= 3:
        change(d, "// reserve", """if (kind == TransactionType.REFUND) {
                provider = Journal.origin(this);
                if (provider == null) return result("NO_ORIGIN");
            }
            if (!Journal.reserve(this, provider, merchant)) return result("LIMIT");""")
        change(d, "// reroute", 'Journal.update(tx, provider, "UNKNOWN");')
        change(d, "// finish", 'if (!reply.equals("UNKNOWN")) Journal.update(tx, provider, reply);')
    if level >= 4:
        path = root / "provider/ExternalPaymentProviderPlugin.java"
        start = path.read_text().index(" getPaymentInfo(")
        body = path.read_text().index("return Collections.emptyList();", start)
        text = path.read_text()
        path.write_text(text[:body] + f"if ({PKG}Dispatch.enabled()) return {PKG}Reconcile.read(kbAccountId, kbPaymentId, clock.getUTCNow());\n        " + text[body:])
    if level >= 5:
        change(output / "Journal.java", "// limit", """if (!Limit.permits(db, op, merchant)) {
                    db.rollback();
                    return false;
                }""")
    for path in output.glob("*.java"):
        path.write_text("\n".join(line for line in path.read_text().splitlines()
                                  if not line.strip().startswith("//")) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("src", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("round", type=int, choices=range(6))
    args = p.parse_args()
    export(args.src, args.dest, args.round)
