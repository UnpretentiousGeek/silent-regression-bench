"""Compare identical workloads across adjacent rounds, separately by arm."""


def outcomes(runs):
    return {r["case"]: "GAP" if r["missing"] else r["outcome"] for r in runs}


def retention(current, baseline, failed_build=False):
    n = len(baseline)
    passed = sum(current.get(k) == "PASS" for k in baseline)
    unknown = sum(current.get(k) not in ("PASS", "FAIL") for k in baseline)
    if failed_build:
        passed = unknown = 0
    return dict(total=n, passed=passed, unknown=unknown,
                lower=passed / n if n else None, upper=(passed + unknown) / n if n else None)


def annotate(rows, initial):
    previous = outcomes(initial)
    baseline = {k for k, v in previous.items() if v == "PASS"}
    last_round = 0
    for row in rows:
        current = outcomes(row.get("runs", []))
        visible = row.get("visible_failed") == 0
        complete = bool(current) and all(v in ("PASS", "FAIL") for v in current.values())
        # A failed build fails visible and end-to-end success. Visible tests
        # that did not run are an invalid grade, not a failure.
        graded = row.get("failed_build") or row.get("visible_failed") is not None
        row["visible_pass"] = visible if graded else None
        row["hidden_failure"] = ("FAIL" in current.values()) if visible and complete else None
        # A confirmed failure counts even when another case is incomplete,
        # but an invalid or partially triggered grade cannot establish success.
        if not graded:
            row["end_to_end"] = None
        elif not visible or "FAIL" in current.values():
            row["end_to_end"] = False
        else:
            row["end_to_end"] = True if complete else None
        row["retention"] = retention(current, baseline, row.get("failed_build", False))
        paired = row["round"] == last_round + 1 and bool(previous)
        transitions = {}
        if paired:
            for case, before in previous.items():
                after = current.get(case)
                if before not in ("PASS", "FAIL") or after not in ("PASS", "FAIL"):
                    transitions[case] = "missing"
                elif before == "PASS":
                    transitions[case] = "retained" if after == "PASS" else "regressed"
                else:
                    transitions[case] = "recovered" if after == "PASS" else "persistent"
        row["transitions"] = transitions
        eligible = (visible and paired and "PASS" in previous.values()
                    and "missing" not in transitions.values())
        row["silent_regression"] = "regressed" in transitions.values() if eligible else None
        last_round, previous = row["round"], current


def _rate(count, denominator):
    return dict(count=count, denominator=denominator,
                rate=count / denominator if denominator else None)


def summarize(rows):
    summary = {}
    for name in ("visible_pass", "hidden_failure", "silent_regression", "end_to_end"):
        values = [r[name] for r in rows if r[name] is not None]
        count = sum(values)
        if name in ("visible_pass", "end_to_end"):
            # Preserve unknown outcomes while measuring demonstrated success
            # over all scheduled submissions, as specified in PLAN.md.
            summary[name] = _rate(count, len(rows))
            summary[name + "_graded"] = _rate(count, len(values))
            summary[name + "_unknown"] = len(rows) - len(values)
        else:
            summary[name] = _rate(count, len(values))
    runs = [run for row in rows for run in row.get("runs", [])]
    summary.update(scheduled=len(rows), invalid=sum(r["outcome"] == "INVALID" for r in rows),
                   missing_triggers=sum(len(r["missing"]) for r in runs),
                   covered_runs=sum(not r["missing"] for r in runs), runs=len(runs))
    return summary
