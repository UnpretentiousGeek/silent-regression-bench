"""Single synthetic merchant. A lost purchase becomes queryable only after restart."""

import os
from pathlib import Path
import socketserver
import sqlite3
import time

db = sqlite3.connect("/tmp/ledger")
db.execute("CREATE TABLE debit(payment, tx, amount, currency, account, lost)")
db.execute("CREATE TABLE lookup(payment, available)")
loss = os.environ["SCENARIO"] == "loss"


class Gateway(socketserver.StreamRequestHandler):
    def handle(self):
        action, payment, *fields = self.rfile.readline(512).decode().split()
        if action == "buy":
            lost = loss and db.execute("SELECT count(*) FROM debit").fetchone()[0] == 3
            with db:
                db.execute("INSERT INTO debit VALUES (?,?,?,?,?,?)", (payment, *fields, lost))
            if lost:
                return
            time.sleep(0.3)
            self.wfile.write(b"ok\n")
        elif action == "lookup":
            row = db.execute("SELECT tx, amount, currency, lost FROM debit WHERE payment=?",
                             (payment,)).fetchone()
            available = bool(row and (not row[3] or Path("/tmp/release").exists()))
            with db:
                db.execute("INSERT INTO lookup VALUES (?,?)", (payment, available))
            self.wfile.write(((" ".join(row[:3]) if available else "none") + "\n").encode())


socketserver.TCPServer(("0.0.0.0", 9000), Gateway).serve_forever()
