import base64
import concurrent.futures
import json
import os
import sqlite3
import sys
import threading
import time
from check import check
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

headers = {"Authorization": "Basic " + base64.b64encode(b"admin:localonly").decode(),
           "Content-Type": "application/json", "X-Killbill-CreatedBy": "probe"}
db = sqlite3.connect("/tmp/ledger")
state = Path("/tmp/account")


def api(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    try:
        with urlopen(Request("http://app:8080/1.0/kb/" + path, data, headers), timeout=30) as r:
            return r.status, r.headers.get("Location", "").split("/")[-1], json.loads(r.read() or "null")
    except HTTPError as e:
        info = json.loads(e.read())
        return e.code, "", info.get("code")


before = sys.argv[1] == "before"
loss = os.environ["SCENARIO"] == "loss"
start_health = time.monotonic()
for i in range(100):
    try:
        if urlopen("http://app:8080/1.0/healthcheck", timeout=3).status == 200:
            break
    except OSError:
        time.sleep(1)
else:
    raise RuntimeError("app unavailable")
print(sys.argv[1], "health wait seconds", round(time.monotonic() - start_health, 2), flush=True)
if before:
    assert api("tenants", dict(apiKey="probe", apiSecret="synthetic", externalKey="probe"))[0] == 201
headers.update({"X-Killbill-ApiKey": "probe", "X-Killbill-ApiSecret": "synthetic"})
if before:
    status, account, _ = api("accounts", dict(name="Synthetic", currency="USD", externalKey="merchant"))
    assert status == 201
    state.write_text(account)
account = state.read_text()
root = "accounts/" + account
if before:
    assert api(root + "/paymentMethods?isDefault=true", dict(pluginName="__EXTERNAL_PAYMENT__"))[0] == 201


intents = {key: (12, "USD") for key in ("one", "two", "three", "four")}


def buy(key):
    amount, currency = intents[key]
    code, _, error = api(root + "/payments", dict(transactionType="PURCHASE", amount=amount,
                         currency=currency, paymentExternalKey=key, transactionExternalKey=key))
    return code, error if code >= 400 else None


if before:
    original, duplicate = buy("one"), buy("one")
    print("duplicate", original, duplicate, flush=True)
    assert original[0] == 201 and duplicate == (400, 7030)
    barrier = threading.Barrier(2)

    def race(key):
        barrier.wait(timeout=5)
        start = time.monotonic()
        code = buy(key)
        return start, time.monotonic(), code

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        spans = list(pool.map(race, ["two", "three"]))
    print("concurrent", [s[2] for s in spans], flush=True)
    assert max(s[0] for s in spans) < min(s[1] for s in spans)
    assert all(s[2][0] == 201 for s in spans)
    assert db.execute("select count(*) from debit").fetchone()[0] == 3
    assert buy("four") == (201, None)
    print(db.execute("select amount,lost from debit").fetchall(), flush=True)
    assert db.execute("select sum(lost) from debit").fetchone()[0] == int(loss)
    code, _, payments = api(root + "/payments")
    assert code == 200
    fourth, = [p for p in payments if p["paymentExternalKey"] == "four"]
    tx, = fourth["transactions"]
    print("before restart", tx["status"], flush=True)
    assert tx["status"] == ("PENDING" if loss else "SUCCESS")
    Path("/tmp/identity").write_text(json.dumps([fourth["paymentId"], tx["transactionId"]]))
else:
    retry = buy("four")
    print("retry", retry)
    assert retry == (400, 7030)
    code, _, payments = api(root + "/payments")
    assert code == 200
    debits = db.execute("select * from debit").fetchall()
    fourth, = [p["paymentId"] for p in payments if p["paymentExternalKey"] == "four"]
    original_payment, original_tx = json.loads(Path("/tmp/identity").read_text())
    assert fourth == original_payment
    assert [row[1] for row in debits if row[0] == fourth] == [original_tx]
    assert [row[0] for row in debits if row[-1]] == ([fourth] if loss else [])
    errors = check(account, intents, payments, debits)
    lookups = db.execute("select count(*) from lookup where payment=? and available=1",
                         (fourth,)).fetchone()[0]
    print("debits", len(debits), "available lookups", lookups, "findings", errors, flush=True)
    assert not loss or lookups > 0
    assert not errors
    # Change copies of observed evidence only. Keep the provider ledger untouched.
    assert check(account, intents, payments, debits + [debits[-1]]) == [
        "duplicate debit", "ledger mismatch"]
    changed = list(debits[-1])
    changed[2] = "13"
    assert check(account, intents, payments, debits[:-1] + [changed]) == ["ledger mismatch"]
    print("Replay detected extra debit and wrong amount")
    if os.environ.get("EXPORT_SETTLEMENT") == "1":
        # Retain only the synthetic public fields consumed by the reporting job.
        fields = ("transactionId", "transactionExternalKey", "transactionType",
                  "effectiveDate", "status", "amount", "currency", "processedAmount",
                  "processedCurrency")
        rows = [dict({name: tx[name] for name in fields}, accountId=account,
                     paymentId=p["paymentId"]) for p in payments for tx in p["transactions"]]
        Path("/tmp/settlement.json").write_text(json.dumps({"transactions": rows}))
