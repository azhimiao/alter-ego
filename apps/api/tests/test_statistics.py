"""Calendar alignment and numerical checks. The runtime does not require SciPy."""

from copy import deepcopy
from datetime import date, timedelta
import json
from statistics import correlation

import pytest

from app.agents.statistics import analyze_series, pair_series, paired_values


def _date(i: int) -> str:
    return (date(2024, 1, 1) + timedelta(days=i)).isoformat()


def _rows(n: int) -> list[dict]:
    return [
        dict(date=_date(i), sleep=5 + i % 6, pain=(3 * i + i // 6) % 10,
             stress=10 - ((i - 1) % 6), mood=i % 11, hr=66 + i % 5,
             hrType="heartRate", source="模拟记录")
        for i in range(n)
    ]


def _midranks(values):
    # Independent textbook implementation, including ties in both columns.
    return [sum(v < x for v in values) + (1 + values.count(x)) / 2 for x in values]


def test_empty_and_preset_order_without_selection_by_effect():
    empty = analyze_series([])
    assert empty["lead"] is None
    assert all(p["n"] == 0 and p["dates"] == [] for p in empty["pairs"])
    assert all(p["start"] is None and p["end"] is None for p in empty["pairs"])
    rows = _rows(30)
    original = deepcopy(rows)
    result = analyze_series(rows)
    assert rows == original
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    assert result == analyze_series(rows[::-1])
    assert [(p["x"], p["y"], p["lag"]) for p in result["pairs"]] == [
        ("sleep", "pain", 1), ("sleep", "stress", 1), ("sleep", "mood", 1),
        ("sleep", "hr", 1), ("stress", "sleep", 1),
    ]
    assert result["lead"] == result["pairs"][0]
    assert abs(result["lead"]["rho"]) < abs(result["pairs"][1]["rho"])
    for row in rows:
        del row["pain"]
    assert analyze_series(rows)["lead"]["y"] == "stress"


def test_leap_day_missing_endpoints_and_conflicting_days():
    rows = [dict(date=_date(i), sleep=5 + i % 4, pain=i % 6) for i in (57, 58, 59, 60, 62, 63)]
    assert rows[2]["date"] == "2024-02-29"
    rows += [rows[1].copy(), {"date": "2024-02-30"}, {"date": "20240228"}, {}]
    p = pair_series(rows[::-1], "sleep", "pain", 1)
    assert p["dates"] == [_date(i) for i in (57, 58, 59, 62)]
    assert p["start"] == "2024-02-27" and p["end"] == "2024-03-04"
    assert (p["spanDays"], p["gaps"], p["n"]) == (7, 2, 4)
    assert "3 行无效日期" in p["caveat"]
    assert paired_values(rows, "sleep", "pain", 2) == [
        (_date(i), 5 + i % 4, (i + 2) % 6) for i in (57, 58, 60)
    ]
    rows.append(dict(rows[2], pain=9))
    p = pair_series(rows, "sleep", "pain", 1)
    assert p == pair_series(rows[::-1], "sleep", "pain", 1)
    assert p["dates"] == [_date(i) for i in (57, 62)]
    assert "汇总冲突" in p["caveat"]


def test_same_source_and_definition_on_each_axis_latest_breaks_a_tie():
    rows = _rows(30)
    for i, row in enumerate(rows):
        row["sources"] = {"hr": "手表" if i < 29 else "手环", "sleep": "日记"}
        row["hrType"] = "heartRate" if i < 15 else "restingHeartRate"
    p = pair_series(rows, "sleep", "hr", 1)
    assert (p["n"], p["excluded"]) == (14, 15)
    assert p["start"] == _date(14) and p["end"] == _date(28)
    assert (p["xSource"], p["ySource"], p["yType"]) == ("日记", "手表", "restingHeartRate")
    assert "静息心率" in p["summary"]
    assert [d for d, _, _ in paired_values(rows, "sleep", "hr", 1)] == p["dates"]
    # An autocorrelation may not bridge a switch of device or definition.
    auto = pair_series(rows, "hr", "hr", 1)
    assert auto["n"] == 14 and auto["end"] == _date(14)
    assert auto["xType"] == auto["yType"] == "heartRate"
    assert not pair_series(rows, "hr", "hr", 0)["usable"]


def test_split_hrv_and_unlabelled_sources_even_if_values_look_similar():
    rows = _rows(36)
    for i, row in enumerate(rows):
        row["hrv"] = 20 + i
        if i < 24:
            row["hrvType"] = "RMSSD" if i < 12 else "SDNN"
    p = pair_series(rows, "hrv", "mood", 0)
    assert p["n"] == 12 and p["xType"] == "unspecified"
    assert "口径未注明" in p["caveat"]
    for row in rows[24:30]:
        del row["source"]
    p = pair_series(rows, "hrv", "mood", 0)
    assert p["n"] == 12 and p["xType"] == "SDNN"
    assert p["excluded"] == 24 and p["xSource"] == "模拟记录"


def test_zeroes_kept_and_invalid_values_never_become_zero():
    values = [0, False, 0.5, -1, 11, 10, "5", None, float("inf"), float("nan")]
    rows = [dict(date=_date(i), pain=v, sleep=0) for i, v in enumerate(values)]
    assert paired_values(rows, "sleep", "pain", 0) == [
        (_date(0), 0, 0), (_date(2), 0, 0.5), (_date(5), 0, 10),
    ]
    json.dumps(analyze_series(rows), allow_nan=False)


@pytest.mark.parametrize("flag", [True, False])
def test_conflicting_boolean_and_integer_never_depend_on_input_order(flag):
    rows = [dict(date=_date(0), pain=flag), dict(date=_date(0), pain=int(flag)),
            dict(date=_date(1), sleep=7)]
    for sequence in (rows, rows[::-1]):
        assert paired_values(sequence, "pain", "sleep", 1) == []
        assert "汇总冲突" in pair_series(sequence, "pain", "sleep", 1)["caveat"]


@pytest.mark.parametrize("bad_lag", [-1, 1.5, True, None])
def test_invalid_comparison_rejected(bad_lag):
    with pytest.raises(ValueError):
        pair_series([], "sleep", "hr", bad_lag)
    with pytest.raises(ValueError):
        paired_values([], "sleep", "unknown", 0)


@pytest.mark.parametrize("n", [0, 1, 11, 12, 19, 20, 29])
def test_support_thresholds_and_tied_spearman(n):
    rows = _rows(n + 1)
    p = pair_series(rows, "sleep", "pain", 1)
    assert p["n"] == len(p["dates"]) == n
    assert p["usable"] == (n >= 12)
    if n < 12:
        assert p["rho"] is None and not p["counterDates"]
    else:
        a = [r["sleep"] for r in rows[:-1]]
        b = [r["pain"] for r in rows[1:]]
        expected = correlation(_midranks(a), _midranks(b))
        assert p["rho"] == pytest.approx(expected, abs=1e-13)
    if n < 20:
        assert p["lo"] is p["hi"] is None
        assert p["replicates"] == 0
    else:
        assert -1 <= p["lo"] < p["hi"] <= 1 and p["replicates"] == 999


def test_constant_columns_and_degenerate_bootstraps_return_no_false_precision():
    rows = _rows(30)
    constant = pair_series([dict(r, sleep=7) for r in rows], "sleep", "pain", 1)
    assert not constant["usable"] and constant["rho"] is None
    perfect = pair_series(rows, "sleep", "stress", 1)
    assert perfect["rho"] == -1 and perfect["lo"] is perfect["hi"] is None
    assert "过于集中" in perfect["caveat"]
    rare = pair_series([dict(r, sleep=6 + int(i == 0)) for i, r in enumerate(rows)],
                       "sleep", "pain", 1)
    assert 0 < rare["replicates"] < 900 and rare["lo"] is rare["hi"] is None
    assert "九成" in rare["caveat"]


def test_masked_calendar_bootstrap_matches_independent_scipy_fixture():
    # Reference computed by drawing full calendar windows, dropping only the
    # empty slots inside each replicate, then running scipy.stats.spearmanr.
    rows = [r for i, r in enumerate(_rows(30)) if i not in (5, 15)]
    p = pair_series(rows, "sleep", "pain", 1)
    assert (p["n"], p["spanDays"], p["gaps"], p["deltaN"]) == (25, 30, 4, 22)
    assert (p["blockDays"], p["replicates"]) == (3, 999)
    assert p["rho"] == pytest.approx(0.21359186944765512, abs=1e-13)
    assert (p["lo"], p["hi"]) == pytest.approx((-0.13804171666565054, 0.610104154242492))
    assert "含零" in p["caveat"]


def test_sparse_calendar_does_not_invent_blocks_or_daily_changes():
    rows = [dict(row, date=_date(2 * i)) for i, row in enumerate(_rows(30))]
    rows[-1]["date"] = "9999-12-31"
    p = pair_series(rows, "sleep", "pain", 0)
    assert p["usable"] and p["gaps"] > 100000
    assert p["deltaN"] == 0 and p["deltaRho"] is None
    assert p["lo"] is p["hi"] is p["blockDays"] is None
    assert "连续配对不足" in p["caveat"]


def test_trend_and_tail_checks_are_separate_from_primary_estimate():
    rows = [dict(date=_date(i), sleep=5 + i / 10 + (i % 2) / 20,
                 pain=2 + i / 10 - (i % 2) / 20) for i in range(30)]
    p = pair_series(rows, "sleep", "pain", 0)
    assert p["rho"] == p["trimRho"] == 1
    assert p["trimN"] == 26
    assert p["deltaRho"] == -1 and p["deltaN"] == 29
    assert "共同趋势" in p["caveat"]
    rows[0]["pain"], rows[-1]["pain"] = 10, 0
    changed = pair_series(rows, "sleep", "pain", 0)
    assert changed["rho"] < changed["trimRho"] == 1


@pytest.mark.parametrize("inverse", [False, True])
def test_counterexamples_use_strict_median_sides(inverse):
    a = [1, 1, 2, 2, 3, 3, 3, 3, 4, 4, 5, 5]
    b = [1, 1, 2, 5, 1, 3, 3, 3, 4, 4, 5, 5]
    rows = [dict(date=_date(i), sleep=x, pain=10 - y if inverse else y)
            for i, (x, y) in enumerate(zip(a, b))]
    p = pair_series(rows, "sleep", "pain", 0)
    assert (p["rho"] < 0) == inverse
    assert p["counterDates"] == [_date(3)]  # X on day 4 equals its median.


def test_long_history_retains_every_pair_with_a_bounded_draw_budget():
    p = pair_series(_rows(1501), "sleep", "pain", 1)
    assert p["n"] == 1500 and p["dates"][-1] == _date(1499)
    assert p["replicates"] == 399 and p["lo"] < p["hi"]


def test_do_not_claim_a_direction_that_rounds_to_zero():
    order = [3, 2, 9, 6, 11, 10, 7, 14, 5, 4, 13, 8, 1, 12, 0]
    rows = [dict(date=_date(i), sleep=i, hr=60 + v) for i, v in enumerate(order)]
    p = pair_series(rows, "sleep", "hr", 0)
    assert -0.005 < p["rho"] < 0
    assert not p["counterDates"] and "接近零" in p["summary"]
