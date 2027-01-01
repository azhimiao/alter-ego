"""Tests use synthetic diaries, independent of user profiles and the demo seed."""

from copy import deepcopy
from datetime import date, timedelta
import json
from math import cos, sin
from statistics import median

import pytest

from app.agents.simulator import simulate


def _diary(n=90, *, end=date(2024, 2, 28), direction=1):
    rows = []
    pain = 5.0
    for i in range(n):
        stress, sleep = 5 + 2 * sin(i * 1.43), 7 + cos(i * 0.77)
        rows.append(dict(date=(end - timedelta(days=n - i - 1)).isoformat(),
                         pain=pain, stress=stress, sleep=sleep))
        pain = 5 + 0.45 * (pain - 5) + direction * (0.5 * (stress - 5) - 0.7 * (sleep - 7))
    return rows


def _assert_qualitative(result):
    assert result["fit"]["status"] == "qualitative"
    assert result["fit"]["reason"] and result["fit"]["warning"]
    assert result["fit"]["backtest"] == []
    for key in ("mae", "baselineMae", "beatsBaseline", "coefficients"):
        assert result["fit"][key] is None
    assert [branch["id"] for branch in result["forks"]] == ["base", "mind", "body"]
    for branch in result["forks"]:
        assert branch["points"] == []
        assert branch["assumption"] and branch["warning"] and branch["summary"]
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("horizon", [0, 1, 13, 15, 89, 91, 14.0, "90", True, None])
def test_disallows_unsupported_horizon(horizon):
    with pytest.raises(ValueError):
        simulate([], horizon)


def test_empty_sparse_or_stale_input_never_draws_a_personal_curve():
    _assert_qualitative(simulate([]))
    _assert_qualitative(simulate(_diary(30), 90))
    _assert_qualitative(simulate([dict(r, pain=0.0) for r in _diary()]))
    sparse = simulate(_diary(180)[::2])
    assert sparse["fit"]["pairs"] == 0
    _assert_qualitative(sparse)
    stale = simulate(_diary() + [{"date": "2024-02-29", "hr": 70}])
    assert stale["fit"]["asOf"] == "2024-02-29"
    _assert_qualitative(stale)
    incomplete = _diary()
    for row in incomplete[-14:-6]:
        row.pop("sleep")
    recent = simulate(incomplete)
    assert recent["fit"]["recentComplete"] == 6
    _assert_qualitative(recent)


def test_invalid_dates_and_nonfinite_or_conflicting_values_are_not_imputed():
    rows = _diary()
    rows[5]["sleep"] = float("nan")
    rows[10]["pain"] = float("inf")
    rows[15]["stress"] = True
    rows[20]["stress"] = -1
    rows[25]["sleep"] = 25.0
    rows[30]["pain"] = "4"
    rows.extend([{"date": "2024-02-30"}, {"date": "20240229"}, {"date": "2024-W10-1"},
                 {"date": rows[35]["date"], "pain": 10}, dict(rows[35])])
    # Four missing inputs remove one pair each. Three missing pain fields
    # remove a label on one pair and a predictor on the next.
    result = simulate(rows)
    assert result["fit"]["pairs"] == 89 - 4 - 3 * 2
    assert result["fit"]["asOf"] == "2024-02-28"
    assert result["fit"]["status"] == "fitted"
    assert simulate(list(reversed(rows))) == result
    json.dumps(result, allow_nan=False)


def test_matching_or_complementary_duplicates_do_not_inflate_sample_size():
    rows = _diary()
    fragmented = []
    for row in rows:
        fragmented += [dict(date=row["date"], pain=row["pain"]),
                       dict(date=row["date"], stress=row["stress"], sleep=row["sleep"])]
    assert simulate(rows) == simulate(fragmented + fragmented)


def test_alternating_sources_cannot_masquerade_as_a_strong_lag():
    rows = [dict(r, pain=1 + i % 2, source="B" if i % 2 else "A")
            for i, r in enumerate(_diary())]
    result = simulate(rows)
    _assert_qualitative(result)
    assert result["fit"]["pairs"] == 0
    assert result["fit"]["sourceExcluded"] == 89
    assert "来源" in result["fit"]["reason"]
    # A field-specific source overrides the daily default. Pain and sleep
    # can legitimately arrive from different tools on the same day.
    for row in rows:
        row["sources"] = {"pain": "自述", "stress": "自述", "sleep": "设备"}
    assert simulate(rows) == simulate([{**r, "source": "共同来源"} for r in rows])
    assert simulate(rows)["fit"]["status"] == "fitted"


def test_backtests_do_not_borrow_errors_from_a_former_device_or_other_pain_scale():
    rows = [dict(r, sources={"sleep": "旧" if i < 120 else "新"})
            for i, r in enumerate(_diary(175))]
    first = simulate(rows)
    assert first["fit"]["pairs"] == 54 and first["fit"]["backtestN"] == 6
    _assert_qualitative(first)

    rows = _diary(80)
    rows[59]["sources"] = {"pain": "另一份量表"}
    changed = simulate(rows)
    assert changed["fit"]["pairs"] == 77
    assert changed["fit"]["backtestN"] == 80 - 49 - 2
    assert changed["fit"]["sourceExcluded"] == 2
    assert "来源" in changed["fit"]["warning"]


def test_calendar_gaps_remove_pairs_and_holdouts_at_the_actual_date():
    rows = _diary(80)
    missing = rows[:59] + rows[60:]
    fit = simulate(missing)["fit"]
    assert fit["pairs"] == 77
    assert fit["spanDays"] == 80
    # Origin 59 loses tomorrow's label and origin 60 is absent. No bridge.
    assert fit["backtestN"] == 80 - 49 - 2
    # On day 14 the gap predates every eligible target and affects only the origin.
    assert fit["backtest"][13]["n"] == 80 - 49 - 13 - 1


@pytest.mark.parametrize("direction", [1, -1])
def test_scenario_slopes_come_from_this_diary_and_cannot_affect_tomorrow(direction):
    rows = _diary(direction=direction)
    original = deepcopy(rows)
    result = simulate(rows)
    assert rows == original
    fit = result["fit"]
    assert fit["status"] == "fitted" and fit["beatsBaseline"] is True
    beta = fit["coefficients"]
    assert 0 < beta["pain"] <= 0.9
    assert beta["stress"] * direction > 0 and beta["sleep"] * direction < 0
    a, b, c = [f["points"] for f in result["forks"]]
    assert [f["channel"] for f in result["forks"]] == ["combined", "psychological", "physiological"]
    assert a[0]["pain"] == b[0]["pain"] == c[0]["pain"]
    assert a[0]["stress"] == round(median(r["stress"] for r in rows[-14:]), 2)
    assert a[0]["sleep"] == round(median(r["sleep"] for r in rows[-14:]), 2)
    assert b[0]["stress"] == pytest.approx(a[0]["stress"] - 1)
    assert c[0]["sleep"] == pytest.approx(a[0]["sleep"] + 0.5)
    assert c[0]["stress"] == a[0]["stress"] and b[0]["sleep"] == a[0]["sleep"]
    assert (a[1]["pain"] - b[1]["pain"]) * direction > 0
    assert (a[1]["pain"] - c[1]["pain"]) * direction > 0
    assert a[0]["pain"] == pytest.approx(
        beta["intercept"] + sum(beta[k] * rows[-1][k] for k in ("pain", "stress", "sleep")),
        abs=0.0051,
    )


def test_prefixes_match_across_horizons_and_include_real_leap_day():
    rows = _diary(180)
    short, long = simulate(rows), simulate(rows, 90)
    assert short["fit"]["backtest"] == long["fit"]["backtest"][:14]
    assert long["fit"]["validatedDays"] == 90
    assert long["fit"]["backtest"][-1]["n"] == 42
    for s, l in zip(short["forks"], long["forks"]):
        assert s["days"] == 14 and len(s["points"]) == 14
        assert l["days"] == 90 and len(l["points"]) == 90
        assert s["points"] == l["points"][:14]
        for day, point in enumerate(l["points"], 1):
            assert point["day"] == day
            assert point["date"] == (date(2024, 2, 28) + timedelta(days=day)).isoformat()
            assert 0 <= point["low"] <= point["pain"] <= point["high"] <= 10
            assert 0 <= point["stress"] <= 10 and 0 <= point["sleep"] <= 24
    json.dumps(long, allow_nan=False)


def test_no_future_leakage_in_fit_scaling_medians_or_multi_step_recursion():
    rows = _diary(75)
    before = simulate(rows[:-1])["fit"]["backtest"]
    after = simulate(rows)["fit"]["backtest"]
    # The last day's covariates can affect a new forecast but no historical forecast.
    changed = [*rows[:-1], dict(rows[-1], sleep=22.0, stress=0.0)]
    assert simulate(changed)["fit"]["backtest"] == after
    # Adding one target must add exactly the absolute error of the forecast issued
    # from that historical prefix, with no intervening actual values fed back.
    for h in (1, 4, 14):
        previous, current = before[h - 1], after[h - 1]
        assert current["n"] == previous["n"] + 1
        prediction = simulate(rows[:-h])["forks"][0]["points"][h - 1]["pain"]
        for key, forecast in (("mae", prediction), ("baselineMae", rows[-h - 1]["pain"])):
            increment = current[key] * current["n"] - previous[key] * previous["n"]
            tolerance = 0.0005 * (current["n"] + previous["n"]) + 0.0051
            assert increment == pytest.approx(abs(forecast - rows[-1]["pain"]), abs=tolerance)


def test_gate_reference_band_and_losing_to_persistence_are_reported():
    # Linear trend with constant covariates. Constrained AR slope is exactly 0.9.
    rows = [dict(r, pain=1 + i / 10, stress=4, sleep=7) for i, r in enumerate(_diary(57))]
    insufficient = simulate(rows[:-1])
    assert insufficient["fit"]["backtestN"] == 7
    _assert_qualitative(insufficient)
    result = simulate(rows, 90)
    fit = result["fit"]
    assert fit["backtestN"] == 8 and fit["validatedDays"] == 1
    assert fit["coefficients"]["pain"] == 0.9
    assert fit["baselineMae"] == 0.1
    assert fit["beatsBaseline"] is False and "未低于" in fit["warning"]
    # At origin j, error = 0.1 * (x_j - mean of x_1 ... x_{j-1}) = j * 0.005.
    assert fit["mae"] == pytest.approx(0.2625, abs=0.00051)
    assert fit["backtest"][0]["q90"] == 0.28
    assert fit["backtest"][1]["mae"] is None
    for f in result["forks"]:
        assert f["points"] == result["forks"][0]["points"]
        first = f["points"][0]
        assert first["high"] - first["low"] == pytest.approx(0.56, abs=0.011)
        assert all((p["low"], p["high"]) == (0, 10) for p in f["points"][1:])
    assert "第 2 天起" in fit["warning"]


def test_rounded_mae_tie_is_identified_at_display_precision():
    rows = [dict(r, pain=5 + (i % 2) * 0.001, stress=5, sleep=7)
            for i, r in enumerate(_diary())]
    fit = simulate(rows)["fit"]
    assert fit["mae"] == fit["baselineMae"] == 0.001
    assert fit["beatsBaseline"] is False
    assert "按显示精度" in fit["warning"] and "持平" in fit["warning"]


def test_scenarios_respect_support_and_warn_about_coupled_inputs():
    rows = [dict(r, stress=4 + 0.2 * (i % 2), sleep=7 - 0.1 * (i % 2))
            for i, r in enumerate(_diary())]
    result = simulate(rows)
    assert "高度相关" in result["fit"]["warning"]
    a, b, c = [f["points"][0] for f in result["forks"]]
    assert a["stress"] == 4.1 and b["stress"] == 4
    assert a["sleep"] == 6.95 and c["sleep"] == 7


def test_changed_inputs_are_withheld_when_recent_days_have_no_next_day_labels():
    rows = [dict(r, stress=4, sleep=7) for r in _diary()]
    # Each of these seven days contributes to the recent median but cannot be
    # used as an input in a training pair. The changes have no observed support.
    for row in rows[-13::2]:
        row.update(stress=9, sleep=3)
    for row in rows[-14::2]:
        row.pop("pain")
    result = simulate(rows)
    assert result["fit"]["status"] == "fitted"
    assert "超出训练范围" in result["fit"]["warning"]
    a, b, c = result["forks"]
    assert b["points"] == c["points"] == a["points"]
    assert "沿用 A" in b["assumption"] and "沿用 A" in c["assumption"]


def test_alternating_scores_are_stable_and_not_forced_to_have_positive_persistence():
    rows = [dict(r, pain=10 * (i % 2), stress=0, sleep=24) for i, r in enumerate(_diary(180))]
    result = simulate(rows, 90)
    assert result["fit"]["coefficients"]["pain"] == -0.9
    points = result["forks"][0]["points"]
    assert points[0]["pain"] < 1 and points[1]["pain"] > 9
    assert 4.9 < points[-1]["pain"] < 5.1


def test_only_bounded_history_is_used_and_date_overflow_is_safe():
    rows = _diary(365)
    result = simulate(rows)
    assert result == simulate(rows[-270:])
    assert result["fit"]["backtestN"] == 180
    assert result["fit"]["pairs"] == 89
    _assert_qualitative(simulate(_diary(end=date.max)))
