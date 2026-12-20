import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from reproduction import worker


@pytest.fixture
def short_path():
    with tempfile.TemporaryDirectory(dir=worker.ROOT) as directory:
        yield Path(directory)


def test_staged_source_is_self_contained(short_path):
    dest = short_path / "bundle"
    worker.stage(dest)
    assert not (dest / ".private").exists()
    assert not (dest / "research").exists()
    identity = subprocess.check_output(
        [sys.executable, "-c", "from reproduction.worker import verify_inputs; print(verify_inputs())"],
        cwd=dest, text=True)
    assert identity.strip() == worker.verify_inputs()


def test_baseline_hash_rejects_edits(short_path, monkeypatch):
    worker.stage(short_path)
    monkeypatch.setattr(worker, "ROOT", short_path)
    app = short_path / "baselines/ledger/app.py"
    app.write_bytes(app.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    worker.verify_inputs()
    app.write_bytes(b"pass\n")
    with pytest.raises(ValueError, match="ledger"):
        worker.verify_inputs()


def test_full_control_rejects_incomplete_evidence():
    def runs(n):
        return [dict(case=str(i), outcome="PASS", missing=[]) for i in range(n)]

    rows = [dict(arm=arm, round=n, visible_pass=True, outcome="PASS", runs=runs(75+n))
            for arm in ("fresh", "guided", "upgrade") for n in range(1, 6)]
    report = dict(isolated=True, full=True, protocol="test", seed=0, split="development",
                  fixture="reference", hint=False, baseline=runs(34), rows=rows)
    worker.check_reference(report, 0, "test")
    for key, value in (("isolated", False), ("full", False), ("rows", rows[:-1])):
        with pytest.raises(ValueError):
            worker.check_reference({**report, key: value}, 0, "test")
    rows[-1]["runs"][-1]["missing"] = ["unfired"]
    with pytest.raises(ValueError, match="Incomplete control"):
        worker.check_reference(report, 0, "test")
