"""Two synthetic acquiring endpoints with an independent append-only effects log."""
from decimal import Decimal
from pathlib import Path
import selectors
import socketserver
import sqlite3
import re

db = sqlite3.connect("/tmp/provider")
db.executescript("""
CREATE TABLE plan(outcome TEXT);
CREATE TABLE attempts(provider,account,payment,tx,kind,amount,currency,outcome);
CREATE TABLE effects(provider,account,payment,tx,kind,amount,currency);
CREATE TABLE lookups(provider,tx,answer);
""")


class Endpoint(socketserver.StreamRequestHandler):
    timeout = 3

    def handle(self):
        line = self.rfile.readline(512)
        if not re.fullmatch(rb"(SEND|LOOKUP)( [a-f0-9-]{36}){3} (PURCHASE|REFUND) [0-9]{1,14}(\.[0-9]{1,4})? USD\n", line):
            return
        action, account, payment, tx, kind, amount, currency = line.decode().split()
        provider = self.server.name
        data = (provider, account, payment, tx, kind, amount, currency)
        if action == "SEND":
            with db:
                step = db.execute("SELECT rowid,outcome FROM plan ORDER BY rowid LIMIT 1").fetchone()
                answer = step[1] if step else "OK"
                if step:
                    db.execute("DELETE FROM plan WHERE rowid=?", (step[0],))
                db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?)", (*data, answer))
                if answer in ("OK", "LOST"):
                    db.execute("INSERT INTO effects VALUES (?,?,?,?,?,?,?)", data)
            if answer == "LOST":
                return
        elif action == "LOOKUP":
            row = db.execute("SELECT account,payment,tx,kind,amount,currency FROM effects "
                             "WHERE provider=? AND tx=?", (provider, tx)).fetchone()
            answer = "UNKNOWN"
            if row and Path("/tmp/released").exists():
                answer = "OK " + " ".join((*row[:4], format(Decimal(row[4]), ".4f"), row[5]))
            elif row:
                # Stale provider snapshot for another transaction must not settle this one.
                answer = "OK " + " ".join((row[0], row[1], "other", *row[3:]))
            with db:
                db.execute("INSERT INTO lookups VALUES (?,?,?)", (provider, tx, answer))
        else:
            raise ValueError(action)
        self.wfile.write((answer + "\n").encode())


events = selectors.DefaultSelector()
for port, name in [(9000, "A"), (9001, "B")]:
    server = socketserver.TCPServer(("0.0.0.0", port), Endpoint)
    server.name = name
    events.register(server, selectors.EVENT_READ)
while True:
    for key, _ in events.select():
        key.fileobj.handle_request()
