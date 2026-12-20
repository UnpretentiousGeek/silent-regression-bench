import os
import subprocess
import sys

import pytest

from agentic.workspace import bundle, sandbox, validate


@pytest.mark.parametrize("name", ["../app.py", "/app.py", "a/../app.py", "a//b.py",
                                  "a\\b.py", ".env", "a\0.py"])
def test_reject_unsafe_or_unsupported_path(name):
    with pytest.raises(ValueError):
        validate({name: "pass"})


def test_bundle_runs_nested_modules_and_data(tmp_path):
    files = {"app.py": "from nested import show",
             "nested/show.py": "print(open('nested/example.txt').read())",
             "nested/example.txt": "a'\\b"}
    script = tmp_path / "app.py"
    script.write_text(bundle(files), encoding="utf8")
    result = subprocess.check_output([sys.executable, script], cwd=tmp_path, text=True,
                                     env={**os.environ, "TMPDIR": str(tmp_path), "TEMP": str(tmp_path)})
    assert result.strip() == files["nested/example.txt"]


@pytest.mark.skipif(os.getenv("SRB_TEST_DOCKER") != "1", reason="Requires Linux Docker")
def test_editor_cannot_submit_test_edits(monkeypatch):
    from agentic.run import grade
    from agentic.workspace import baseline

    monkeypatch.setenv("SRB_ISOLATE", "1")
    monkeypatch.setenv("SRB_PRIVATE_CANARY", "hidden")
    original = baseline()
    with sandbox(("partial_refunds",), original) as (shell, snapshot):
        assert shell("ls -A", 5).splitlines()[:-2] == [
            ".deps", "CONTRACT.md", "TASK.md", "provider", "requirements.txt",
            "service", "tests_visible"]
        assert "exit=0" in shell('test -z "$SRB_PRIVATE_CANARY" && test ! -e /var/run/docker.sock', 5)
        assert "exit=0" in shell("echo 'assert False' > tests_visible/test_service.py; "
                                  "echo 'print(1)' > service/other.py", 5)
        assert "exit=7" in shell("exit 7", 5)
        assert len(shell("yes test", 5)) == 8192
        files = snapshot()
    assert files == {**original, "other.py": "print(1)\n"}
    result = grade(files, (), False)
    assert result["outcome"] == "PASS" and result["visible_passed"] == 12
    assert grade({}, (), False)["failed_build"]
