"""Local controls for the feasibility report comparison."""

import subprocess
import sys
from pathlib import Path


def test_comparison(tmp_path):
    base = tmp_path / "base.log"
    other = tmp_path / "other.log"
    summary = "[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS\n"
    a = '<testcase name="a" classname="Payment"/>\n'
    b = '<testcase name="b" classname="Payment"/>\n'
    base.write_text(summary + a + b + a)
    for body, success in [
        (summary + a + a + b, True),
        (summary + a + b + b, False),
        (summary + a + b, False),
        (summary.replace("Skipped: 0", "Skipped: 1") + a + a + b, False),
        (summary.replace("SUCCESS", "FAILURE") + a + a + b, False),
        (summary.replace("run: 3", "run: 0"), False),
    ]:
        other.write_text(body)
        result = subprocess.run(
            [sys.executable, Path(__file__).with_name("compare.py"), base, other],
            capture_output=True,
        )
        assert (result.returncode == 0) == success, result.stderr
