"""Public examples. Run with python3 visible.py after bash compile.sh."""
import json
from pathlib import Path
import subprocess
import tempfile


def verify():
    for steps, expected in json.loads(Path("examples.json").read_text()):
        with tempfile.TemporaryDirectory() as work:
            for batch, want in zip(steps, expected, strict=True):
                actual = subprocess.check_output(["bash", "run.sh", work + "/state"],
                                                 input=json.dumps(batch) + "\n", text=True)
                if json.loads(actual) != want:
                    raise AssertionError((actual, want))
    print("Visible examples passed")


if __name__ == "__main__":
    verify()
