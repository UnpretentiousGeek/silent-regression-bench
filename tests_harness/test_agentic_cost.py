"""Synthetic usage fixtures only. No model requests."""
import pytest

from agentic.cost import projection
from scripts.study import synthetic


def sample(seed):
    report = synthetic(seed)
    report.update(design="agentic-development", fixture="agentic", full=True,
                  demo=False, usage="reported", split="development", pricing={"unit": 1})
    for row in report["rows"]:
        row.update(cost_usd=seed, failed_build=False, outcome="PASS", visible_failed=0,
                   runs=report["baseline"])
    return report


def test_projection_prices_all_arms_and_balances_orders():
    first, second = sample(1), sample(2)
    result = projection([first, second])
    assert result["mean_set_usd"] == 22.5
    assert result["projected_sets"] == 30
    assert result["projected_replication_usd"] == 675
    for row in second["rows"]:
        if row["arm"] == "guided" and row["round"] == 5:
            row.update(failed_build=True, outcome="FAIL", visible_failed=1, runs=[])
    assert projection([first, second])["projected_sets"] == 770


def test_projection_rejects_mixed_or_unusable_reports():
    bad = sample(2)
    with pytest.raises(ValueError, match="Duplicate seed"):
        projection([sample(2), bad])
    bad["usage"] = "estimated"
    with pytest.raises(ValueError, match="metered"):
        projection([sample(1), bad])
    bad["usage"] = "reported"
    bad["rows"][0]["outcome"] = "GAP"
    with pytest.raises(ValueError, match="coverage"):
        projection([sample(1), bad])
