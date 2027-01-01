"""A single prespecified observation window. See docs/前瞻观察协议.md."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import median

from .statistics import pair_series, paired_values


_METRICS = ("sleep", "hr", "hrv", "steps", "breathing", "stress", "pain", "mood")
_LIMIT = "多项计划可能偶然吻合，请一并查看。观察结果不能说明因果。"


def _day(value: object) -> date:
    if isinstance(value, str) and len(value) == 10:
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return parsed
        except ValueError:
            pass
    raise ValueError("日期须为有效的 YYYY-MM-DD。")


def _window(plan: dict) -> tuple[date, date]:
    """Return [start, review) in the calendar used for the daily summaries."""
    if not isinstance(plan, dict):
        raise ValueError("观察计划格式不正确。")
    x, y, lag = plan.get("x"), plan.get("y"), plan.get("lag")
    if x not in _METRICS or y not in _METRICS:
        raise ValueError("请选择支持的日汇总指标。")
    if type(lag) is not int or lag not in (0, 1, 2):
        raise ValueError("观察间隔须为 0、1 或 2 天。")
    if x == y and lag == 0:
        raise ValueError("同日观察需选择两项不同的指标。")
    if plan.get("direction") not in ("positive", "negative"):
        raise ValueError("请预先指定同向或反向。")
    days = plan.get("days")
    if type(days) is not int or days not in (14, 30, 60, 90):
        raise ValueError("观察期须为 14、30、60 或 90 天。")
    start = _day(plan.get("start"))
    try:
        created = datetime.fromisoformat(plan.get("createdAt"))
    except (ValueError, TypeError):
        raise ValueError("请提供含时区的登记时间。") from None
    if created.utcoffset() is None:
        raise ValueError("登记时间须含时区。")
    # The registration day can contain observations made before registration.
    # Do not convert to the server timezone or fall back to historical data.
    if start <= created.date():
        raise ValueError("观察最早从登记次日开始，不能回填观察窗口。")
    try:
        return start, start + timedelta(days=days)
    except OverflowError:
        raise ValueError("观察期超出日历范围。") from None


def _exceptions(values: list[tuple[str, float, float]], sign: int) -> str:
    """Check the planned sign independently of the sign of the observed rho."""
    mx = median(a for _, a, _ in values)
    my = median(b for _, _, b in values)
    contrary = []
    ties = 0
    for stamp, a, b in values:
        if a == mx or b == my:
            ties += 1
        elif ((a > mx) == (b > my)) != (sign > 0):
            contrary.append(stamp)
    result = f"按两项各自的中位数比较，与原设相反的配对有 {len(contrary)} 对"
    if contrary:
        result += f"（起始日 {'、'.join(contrary)}）"
    if ties:
        result += f"，另有 {ties} 对落在中位数上，未判方向"
    return result + "。"


def evaluate_plan(plan: dict, rows: list[dict], today: str) -> dict:
    """Describe one plan as of the beginning of today's local calendar day.

    All data selection, including source selection, occurs after truncation.
    Only the final window receives an effect estimate. Neither inputs nor
    persistent state are modified. Invalid plans raise ValueError.
    """
    start, review = _window(plan)
    now = _day(today)
    x, y, lag = plan["x"], plan["y"], plan["lag"]
    sign = 1 if plan["direction"] == "positive" else -1
    direction = "同向" if sign > 0 else "反向"
    total = plan["days"] - lag
    result = {
        "start": start.isoformat(),
        "end": (review - timedelta(days=1)).isoformat(),
        "totalPairs": total,
        "observedPairs": 0,
        "pair": None,
    }
    if now < start:
        return {
            **result,
            "status": "scheduled",
            "summary": f"等待 {start.isoformat()} 开始观察。",
            "detail": f"原设{direction}。只观察计划内的完整日，登记日和之前的记录不参与。",
        }

    elapsed = (min(now, review) - start).days
    due = max(0, elapsed - lag)
    dates = {(start + timedelta(days=i)).isoformat() for i in range(elapsed)}
    window = [
        row for row in rows
        if isinstance(row, dict) and isinstance(row.get("date"), str) and row["date"] in dates
    ]
    if now < review:
        # Do not estimate an interim coefficient, even with enough observations.
        n = len(paired_values(window, x, y, lag)) if due else 0
        return {
            **result,
            "status": "active",
            "observedPairs": n,
            "summary": f"记录中，{review.isoformat()} 起再评估预设方向。",
            "detail": (
                f"原设{direction}。截至昨日应有 {due} 对，同口径 {n} 对，"
                f"缺失、无效或口径不同 {due - n} 对。另有 {total - due} 对尚未到期。"
            ),
        }

    pair = pair_series(window, x, y, lag)
    n, excluded = pair["n"], pair["excluded"]
    result["observedPairs"] = n
    coverage = (
        f"原设{direction}。全期同口径 {n} 对，缺失或无效 {total - n - excluded} 对，"
        f"来源或口径不同 {excluded} 对。"
    )
    if not pair["usable"]:
        return {
            **result,
            "status": "insufficient",
            "summary": "已到期，" + pair["summary"],
            "detail": coverage + "无法判断预设方向。未延长观察期。" + _LIMIT,
        }

    rho = pair["rho"]
    if abs(rho) < 0.005:  # Same two-decimal display convention as pair_series.
        summary = "已到期，秩相关接近零，未呈现明确方向。"
    elif sign * rho > 0:
        summary = "已到期，秩相关的方向与原设一致。"
    else:
        summary = "已到期，秩相关的方向与原设相反。"
    examples = _exceptions(paired_values(window, x, y, lag), sign)
    return {
        **result,
        "status": "complete",
        "summary": summary,
        "detail": coverage + examples + _LIMIT,
        "pair": pair,
    }
