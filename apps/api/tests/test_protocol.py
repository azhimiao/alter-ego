"""Synthetic calendars only. No wall clock, profiles or network access."""

from copy import deepcopy
from datetime import date, timedelta
import json

import pytest

from app.agents import protocol
from app.agents.protocol import evaluate_plan
from app.agents.statistics import pair_series


def _day(i):
    return (date(2028, 2, 20) + timedelta(days=i)).isoformat()


def _plan(**overrides):
    return {
        "id": "case", "title": "睡眠与次日疼痛", "x": "sleep", "y": "pain",
        "lag": 1, "direction": "negative", "start": _day(0), "days": 14,
        "createdAt": "2028-02-19T23:59:59-08:00", **overrides,
    }


def _rows(n=14):
    return [
        {"date": _day(i), "sleep": 4 + i / 10, "pain": 10 - i / 10, "source": "日记"}
        for i in range(n)
    ]


def test_scheduled_and_active_never_peek_at_direction_or_unfinished_days(monkeypatch):
    def forbidden(*_args):
        pytest.fail("No interim estimate may be computed")

    monkeypatch.setattr(protocol, "pair_series", forbidden)
    rows = _rows(35)
    for day, expected in ((-1, 0), (0, 0), (1, 0), (2, 1), (13, 12)):
        result = evaluate_plan(_plan(), rows, _day(day))
        assert result["status"] == ("scheduled" if day < 0 else "active")
        assert result["totalPairs"] == 13 and result["observedPairs"] == expected
        assert result["pair"] is None
        # Same coverage, opposite effects and extra data dated today or later.
        opposite = [dict(row, pain=10 - row["pain"]) for row in rows[:max(day, 0)]]
        assert result == evaluate_plan(_plan(), opposite, _day(day))
    assert "尚未到期" in result["detail"] and _day(14) in result["summary"]


@pytest.mark.parametrize("days", [14, 30, 60, 90])
@pytest.mark.parametrize("lag", [0, 1, 2])
def test_both_endpoints_in_closed_window_only(days, lag):
    plan = _plan(days=days, lag=lag)
    rows = _rows(days)
    expected = evaluate_plan(plan, rows, _day(days))
    assert expected["start"] == _day(0) and expected["end"] == _day(days - 1)
    assert expected["status"] == "complete"
    assert expected["totalPairs"] == expected["observedPairs"] == days - lag
    assert expected["pair"] == pair_series(rows, "sleep", "pain", lag)
    assert expected["pair"]["dates"] == [_day(i) for i in range(days - lag)]
    assert "2028-02-29" in expected["pair"]["dates"]
    # A dominant source outside the window must not affect selection, caveats,
    # medians, uncertainty or counts. An out-of-window conflict stays invisible.
    other = [
        dict(date=_day(i), sleep=6, pain=4, source="窗外记录")
        for i in range(-110, days + 110) if not 0 <= i < days
    ]
    combined = other + rows[::-1] + [
        dict(other[0], pain=7), {"date": "2028-02-30"}, {"date": "20280221"},
        {"date": None}, {"date": []}, {}, None,
    ]
    original = deepcopy((plan, combined))
    assert expected == evaluate_plan(plan, combined, _day(days + 111))
    assert (plan, combined) == original
    assert json.loads(json.dumps(expected, allow_nan=False)) == expected


def test_missing_days_cannot_be_replaced_by_adjacent_rows_or_outside_endpoints():
    rows = _rows(20)
    del rows[4]
    rows.append({"date": _day(-1), "sleep": 3, "pain": 4, "source": "日记"})
    result = evaluate_plan(_plan(), rows, _day(20))
    # Lost (3, 4) and (4, 5). (3, 5) is not a next-day pair.
    assert result["status"] == "insufficient" and result["pair"] is None
    assert result["observedPairs"] == 11
    assert "缺失或无效 2 对" in result["detail"]
    assert "至少需要 12 对" in result["summary"]
    assert evaluate_plan(_plan(), [], _day(14))["observedPairs"] == 0


def test_coverage_separates_missing_and_excluded_across_the_entire_window():
    rows = _rows(30)
    for i, row in enumerate(rows):
        row.update(hrv=i + 25, hrvType="RMSSD" if i < 20 else "SDNN")
    rows[0]["hrv"] = float("nan")
    rows[29]["pain"] = False
    rows[11]["sources"] = {"hrv": "另一设备"}
    rows.extend([dict(rows[7], hrv=45), rows[12].copy()])
    plan = _plan(x="hrv", days=30, lag=0)
    result = evaluate_plan(plan, rows, _day(30))
    assert result["observedPairs"] == 17 and result["pair"]["excluded"] == 10
    assert result["pair"]["xType"] == "RMSSD"
    assert "缺失或无效 3 对" in result["detail"]
    assert "来源或口径不同 10 对" in result["detail"]
    assert evaluate_plan(plan, rows, _day(29))["observedPairs"] == 17
    json.dumps(result, allow_nan=False)


def test_counterexamples_follow_the_plan_even_when_observed_sign_is_opposite():
    rows = _rows()
    matches = evaluate_plan(_plan(), rows, _day(14))
    opposite = evaluate_plan(_plan(direction="positive"), rows, _day(14))
    assert matches["pair"] == opposite["pair"]
    assert matches["pair"]["rho"] == -1 and matches["pair"]["counterDates"] == []
    assert "与原设一致" in matches["summary"] and "原设反向" in matches["detail"]
    assert "相反的配对有 0 对" in matches["detail"]
    assert "与原设相反" in opposite["summary"] and "原设同向" in opposite["detail"]
    assert "相反的配对有 12 对" in opposite["detail"] and "1 对落在中位数" in opposite["detail"]
    for i in range(14):
        assert (_day(i) in opposite["detail"]) == (i not in (6, 13))
    assert "多项计划" in opposite["detail"] and "不能说明因果" in opposite["detail"]


def test_constant_zero_and_autocorrelation_have_distinct_interpretations():
    rows = _rows()
    flat = evaluate_plan(_plan(), [dict(r, pain=5) for r in rows], _day(14))
    assert flat["status"] == "insufficient" and flat["pair"] is None
    assert "没有变化" in flat["summary"] and flat["observedPairs"] == 13
    symmetric = [dict(r, pain=(i - 7) ** 2 / 5) for i, r in enumerate(rows)]
    zero = evaluate_plan(_plan(), symmetric, _day(14))
    assert zero["status"] == "complete" and zero["pair"]["rho"] == 0
    assert "接近零" in zero["summary"]
    auto = evaluate_plan(_plan(x="sleep", y="sleep", lag=2), rows, _day(14))
    assert auto["status"] == "complete" and auto["observedPairs"] == 12


@pytest.mark.parametrize("overrides", [
    {"lag": True}, {"lag": 0.0}, {"lag": 3}, {"lag": -1}, {"days": 14.0},
    {"days": 13}, {"direction": None}, {"x": []}, {"y": "unregistered"},
    {"x": "pain", "lag": 0}, {"start": "2028-02-19"}, {"start": "2028-01-01"},
    {"start": "20280220"}, {"start": "2028-02-30"}, {"start": "9999-12-31"},
    {"createdAt": None}, {"createdAt": "2028-02-19T23:59:00"},
    # Offset is local. UTC conversion would incorrectly allow registration day.
    {"createdAt": "2028-02-20T00:01:00+14:00"},
])
def test_invalid_or_backdated_plans_fail_before_any_data_selection(overrides):
    with pytest.raises(ValueError):
        evaluate_plan(_plan(**overrides), _rows(), _day(14))


def test_invalid_as_of_dates_do_not_fall_back_to_the_system_clock():
    for bad in (None, "2028-02-30", "2028-W08-7", "20280220", "2028-02-20T01:00:00Z"):
        with pytest.raises(ValueError):
            evaluate_plan(_plan(), _rows(), bad)
