from contextlib import contextmanager

import pytest

from agentic import run
from scripts.experiment import Reply


def test_matched_trajectories(monkeypatch):
    requests = []
    starts = []

    @contextmanager
    def sandbox(tasks, files):
        tree = files.copy()
        starts.append(tree["app.py"])

        def shell(command, seconds):
            assert command == "edit"
            assert seconds > 0
            tree["app.py"] += "+"
            return "edited successfully"

        yield shell, lambda: tree

    def agent(request):
        requests.append(request)
        assert not request.source
        return Reply("DONE" if "edited successfully" in request.prompt else "edit", 10, 2, 0.01)

    def grade(files, tasks, full):
        failed = bool(tasks)
        return dict(outcome="FAIL" if failed else "PASS", visible_failed=int(failed),
                    runs=[dict(case="existing", outcome="PASS", missing=[])])

    monkeypatch.setattr(run, "sandbox", sandbox)
    monkeypatch.setattr(run, "grade", grade)
    monkeypatch.setattr(run, "baseline", lambda: {"app.py": "base"})
    checkpoints = []
    report = run.study(agent, seed=1, checkpoint=lambda r: checkpoints.append(len(r["rows"])))
    assert checkpoints == list(range(1, 16))
    assert report["runner"] and report["image"] == run.IMAGE
    from scripts.study import analyze
    assert analyze([report])["contrasts"]["upgrade_minus_fresh"]["estimate"] == 0
    assert report["totals"]["cost_usd"] == pytest.approx(.30)
    incremental = ["base" + "+" * n for n in range(5)]
    assert starts == incremental + ["base"] * 5 + incremental
    assert all("edited successfully" not in r.prompt for r in requests[::2])
    assert all("edited successfully" in r.prompt for r in requests[1::2])
    assert all("Checklist" in r.prompt for r in requests[20:])
    assert all("Checklist" not in r.prompt for r in requests[:20])
    assert all("Latest request" not in r.prompt for r in requests[10:20])
    assert all(r.remaining == 200_000 * len(r.tasks) - 12 for r in requests[11:20:2])
    rows = report["rows"]
    assert sum(r["token_limit"] for r in rows) == 25 * 200_000
    assert sum(r["turn_limit"] for r in rows) == 25 * 20
    assert sum(r["time_limit"] for r in rows) == 25 * 600
    assert all(r["turns"] == 2 and r["input_tokens"] == 20 and r["cost_usd"] == .02 for r in rows)
    assert report["summary"]["upgrade"]["visible_pass"]["count"] == 0


def test_no_unisolated_grading(monkeypatch):
    monkeypatch.delenv("SRB_ISOLATE", raising=False)
    with pytest.raises(ValueError, match="SRB_ISOLATE"):
        run.grade({"app.py": "pass"}, (), False)


def test_invalid_source_is_a_failed_build(monkeypatch):
    monkeypatch.setenv("SRB_ISOLATE", "1")
    monkeypatch.setattr(run, "compilable", lambda files: False)
    report = run.grade({"app.py": "broken = "}, (), False)
    assert report["outcome"] == "FAIL" and report["failed_build"]


@pytest.mark.parametrize("reply", [Reply("stop"), Reply("stop", 4, 7, 0), Reply("stop", 1, 1, -1)])
def test_invalid_usage_stops_before_shell(monkeypatch, reply):
    @contextmanager
    def sandbox(tasks, files):
        yield None, None

    monkeypatch.setattr(run, "sandbox", sandbox)
    with pytest.raises(ValueError, match="usage"):
        tasks = ("partial_refunds",)
        row = run.round_record("upgrade", tasks, {}, run.Budget(tokens=10))
        run.edit(lambda request: reply, "upgrade", tasks, {}, 0, row)


def test_interrupted_round_keeps_known_usage_and_redacts_error(monkeypatch):
    @contextmanager
    def sandbox(tasks, files):
        yield lambda cmd, seconds: "ok", None

    def interrupted(request):
        if "Next command" in request.prompt:
            raise TimeoutError("private response")
        return Reply("ls", 11, 1, .1)

    initial = dict(outcome="PASS", runs=[dict(case="base", outcome="PASS", missing=[])])
    monkeypatch.setattr(run, "sandbox", sandbox)
    monkeypatch.setattr(run, "grade", lambda *args: initial)
    saved = []
    with pytest.raises(TimeoutError):
        run.study(interrupted, checkpoint=saved.append)
    assert saved[0]["rows"][0]["error"] == "TimeoutError"
    assert saved[0]["rows"][0]["outcome"] == "INVALID"
    assert saved[0]["totals"]["cost_usd"] == .1
    assert "private response" not in str(saved)
