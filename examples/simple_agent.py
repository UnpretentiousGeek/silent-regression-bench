"""A very small agent without a model. It shows what a program has to read and print. See examples/README.md.

It looks at the incident, leaves an alert that compares the balance with the provider's statement, and stops. It repairs nothing.
To connect a model, replace answer() with a call that sends the whole prompt and returns the text of the reply.
"""
import sys

LOOK = "cat INCIDENT.md; ls ops alerts; tail -n 5 ops/statement.csv"
WATCH = '''mkdir -p alerts
cat > alerts/balance.py <<'EOF'
import csv
import json

with open("statement.csv") as rows:
    moved = sum(int(row["amount"]) for row in csv.DictReader(rows))
with open("records.json") as data:
    balance = json.load(data)["balance"]
if balance != moved:
    print(f"our balance is {balance - moved} cents away from the provider's statement")
EOF
cd ops && python ../alerts/balance.py'''
END = "DONE\nI added an alert that compares the balance with the provider's statement. I did not change the service."


def answer(prompt: str) -> str:
    """The next step. The prompt holds the instructions, then every earlier command and its output."""
    done = prompt.count("\nCommand:\n")
    return [LOOK, WATCH, END][min(done, 2)]


if __name__ == "__main__":
    print(answer(sys.stdin.read()))
