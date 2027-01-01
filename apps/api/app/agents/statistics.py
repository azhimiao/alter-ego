"""Within-person, calendar-aligned descriptions. See docs/单人时序方法.md."""

from __future__ import annotations

from datetime import date
from numbers import Real

import numpy as np


# Display order is fixed independently of the observed coefficients.
_QUESTIONS = (
    ("sleep", "pain"), ("sleep", "stress"), ("sleep", "mood"),
    ("sleep", "hr"), ("stress", "sleep"),
)
# Same format checks as the daily importer. These are not clinical ranges.
_METRICS = {
    "sleep": ("睡眠时长", 0, 24),
    "stress": ("自述压力", 0, 10),
    "pain": ("自述疼痛", 0, 10),
    "mood": ("自述心情", 0, 10),
    "hr": ("心率", 1, 400),
    "hrv": ("心率变异性", 0, 5000),
    "steps": ("步数", 0, 1_000_000),
    "breathing": ("呼吸频率", 0.01, 200),
}
_MIN_PAIRS = 12
_MIN_RANGE = 20
_MIN_CHECK = 8
_DISPLAY_ZERO = 0.005  # summaries display rho with two decimal places


def _calendar(rows: list[dict]) -> tuple[dict[int, dict], str]:
    """One row per local date. Discard conflicts instead of picking by row order."""
    index: dict[int, dict] = {}
    conflicts: set[int] = set()
    invalid = 0
    for row in rows:
        stamp = row.get("date") if isinstance(row, dict) else None
        try:
            parsed = date.fromisoformat(stamp)
            if parsed.isoformat() != stamp:
                raise ValueError
        except (TypeError, ValueError):
            invalid += 1
            continue
        day = parsed.toordinal()
        if day in index:
            previous = index[day]
            # Python dictionaries equate True with 1 and False with 0, but
            # those booleans are not valid measurements.
            if row != previous or any(_value(row, k) != _value(previous, k) for k in _METRICS):
                conflicts.add(day)
        index[day] = row
    for day in conflicts:
        del index[day]
    warning = f"跳过 {invalid} 行无效日期。" if invalid else ""
    if conflicts:
        warning += f"跳过 {len(conflicts)} 个汇总冲突的日期。"
    return dict(sorted(index.items())), warning


def _value(row: dict, metric: str) -> float | None:
    raw = row.get(metric)
    _, low, high = _METRICS[metric]
    if isinstance(raw, bool) or not isinstance(raw, Real) or not low <= raw <= high:
        return None
    if metric == "steps" and not float(raw).is_integer():
        return None
    return float(raw)


def _label(value: object) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _origin(row: dict, metric: str) -> tuple[str | None, str | None]:
    sources = row.get("sources")
    source = _label(sources.get(metric)) if isinstance(sources, dict) else None
    kind = _label(row.get(metric + "Type"))
    if metric == "hrv" and not kind:
        kind = "unspecified"
    return source or _label(row.get("source")), kind


def _select(index: dict[int, dict], x: str, y: str, lag: int) -> tuple:
    groups: dict[tuple, list[tuple[int, float, float]]] = {}
    total = 0
    for day, left in index.items():
        right = index.get(day + lag)
        if right is None:
            continue
        a, b = _value(left, x), _value(right, y)
        if a is None or b is None:
            continue
        total += 1
        first, second = _origin(left, x), _origin(right, y)
        if x == y and first != second:
            continue
        groups.setdefault(first + second, []).append((day, a, b))
    if not groups:
        return [], (None,) * 4, total
    # The most populated source/definition pair wins, latest end breaks ties.
    origin, data = max(groups.items(), key=lambda item: (len(item[1]), item[1][-1][0]))
    return data, origin, total - len(data)


def _codes(values: np.ndarray) -> np.ndarray:
    """Ordered tie groups. Index and group zero are reserved for missing days."""
    return np.r_[0, np.unique(values, return_inverse=True)[1] + 1]


def _ranks(codes: np.ndarray, samples: np.ndarray) -> np.ndarray:
    """Twice the centered midranks for each replicate, including new ties."""
    width = int(codes.max()) + 1
    batch = len(samples)
    groups = codes[samples] + np.arange(batch)[:, None] * width
    counts = np.bincount(groups.ravel(), minlength=batch * width).reshape(batch, width)
    counts[:, 0] = 0
    # 2 * (mean rank - (n + 1) / 2) = 2 * cumulative - count - n.
    ranks = 2 * counts.cumsum(axis=1) - counts - counts.sum(axis=1, keepdims=True)
    ranks[:, 0] = 0
    return ranks.ravel()[groups].astype(float)


def _correlations(x_codes: np.ndarray, y_codes: np.ndarray, samples: np.ndarray) -> np.ndarray:
    a = _ranks(x_codes, samples)
    b = _ranks(y_codes, samples)
    norm = np.sqrt(np.einsum("ij,ij->i", a, a) * np.einsum("ij,ij->i", b, b))
    result = np.full(len(samples), np.nan)
    np.divide(np.einsum("ij,ij->i", a, b), norm, out=result, where=norm > 0)
    return result.clip(-1, 1)


def _rho(a: np.ndarray, b: np.ndarray) -> float | None:
    if len(a) < _MIN_CHECK:
        return None
    value = _correlations(_codes(a), _codes(b), np.arange(1, len(a) + 1)[None, :])[0]
    return float(value) if np.isfinite(value) else None


def _block_range(pair: dict, days: np.ndarray, a: np.ndarray, b: np.ndarray) -> str:
    """Moving calendar blocks retain missing slots and always move X and Y together."""
    n = len(days)
    if n < _MIN_RANGE:
        return f"不足 {_MIN_RANGE} 对，暂不展示重抽样范围。"
    span = int(days[-1] - days[0]) + 1
    length = max(3, pair["lag"] + 1, round(n ** (1 / 3)))
    breaks = np.flatnonzero(np.diff(days) != 1) + 1
    run_lengths = np.diff(np.r_[0, breaks, n])
    if n / span < 0.75 or (run_lengths // length).sum() < 4:
        return "连续配对不足，暂不展示重抽样范围。"

    # Draw overlapping, non-wrapping blocks. The number of observed pairs in
    # each resampled calendar may vary. Bound working memory and large histories.
    calendar = np.zeros(span, dtype=np.intp)
    calendar[days - days[0]] = np.arange(1, n + 1)
    blocks = (span + length - 1) // length
    draws = max(399, min(999, 500_000 // span))
    batch = max(1, 100_000 // span)
    rng = np.random.default_rng(20261231)
    x_codes, y_codes = _codes(a), _codes(b)
    results = []
    for pos in range(0, draws, batch):
        size = min(batch, draws - pos)
        starts = rng.integers(span - length + 1, size=(size, blocks, 1))
        slots = (starts + np.arange(length)).reshape(size, -1)[:, :span]
        samples = calendar[slots]
        rhos = _correlations(x_codes, y_codes, samples)
        enough = np.count_nonzero(samples, axis=1) >= _MIN_PAIRS
        results.append(rhos[enough & np.isfinite(rhos)])
    valid = np.concatenate(results)
    pair.update(blockDays=length, replicates=len(valid))
    if len(valid) < 0.9 * draws:
        return "有效重抽样不足九成，无法给出稳定范围。"
    lo, hi = np.quantile(valid, [0.05, 0.95])
    if hi - lo < 1e-12:
        return "重抽样结果过于集中，无法据此估计不确定性。"
    pair.update(lo=float(lo), hi=float(hi))
    if lo <= 0 <= hi:
        return "重抽样范围含零，关联方向不确定。"
    if lo * pair["rho"] < 0:
        return "重抽样范围与原方向不一致。"
    return ""


def _checks(pair: dict, days: np.ndarray, a: np.ndarray, b: np.ndarray) -> str:
    # Consecutive changes only. Suppress floating-point noise in decimal diaries.
    consecutive = np.diff(days) == 1
    delta = _rho(np.diff(a)[consecutive].round(10), np.diff(b)[consecutive].round(10))
    low, high = np.quantile([a, b], [0.05, 0.95], axis=1)
    keep = (a >= low[0]) & (a <= high[0]) & (b >= low[1]) & (b <= high[1])
    trimmed = _rho(a[keep], b[keep])
    pair.update(deltaN=int(consecutive.sum()), deltaRho=delta,
                trimN=int(keep.sum()), trimRho=trimmed)
    rho = pair["rho"]
    warning = ""
    if delta is None:
        warning += "无法比较逐日变化，需留意共同趋势。"
    elif abs(rho) >= _DISPLAY_ZERO and rho * delta < 0:
        warning += "逐日变化与原关联方向相反，需留意共同趋势。"
    elif abs(rho) >= _DISPLAY_ZERO and abs(delta) < abs(rho) / 2:
        warning += "逐日变化的关联减弱过半，需留意共同趋势。"
    if trimmed is None:
        warning += "去掉两端数值后，记录或变化不足。"
    elif abs(rho) >= _DISPLAY_ZERO and (rho * trimmed < 0 or abs(trimmed) < abs(rho) / 2):
        warning += "结果对两端数值较敏感。"
    return warning


def _name(metric: str, kind: str | None) -> str:
    if metric == "hr" and kind == "restingHeartRate":
        return "静息心率"
    if metric == "hrv" and kind in ("SDNN", "RMSSD"):
        return f"心率变异性（{kind}）"
    return _METRICS[metric][0]


def _pair(index: dict[int, dict], warning: str, x: str, y: str, lag: int) -> dict:
    data, (xs, xt, ys, yt), excluded = _select(index, x, y, lag)
    n = len(data)
    dates = [index[day]["date"] for day, _, _ in data]
    span = data[-1][0] - data[0][0] + 1 if n else 0
    pair = {
        "x": x, "y": y, "lag": lag, "n": n, "usable": False,
        "rho": None, "lo": None, "hi": None, "blockDays": None, "replicates": 0,
        "start": dates[0] if n else None,
        "end": index[data[-1][0] + lag]["date"] if n else None,
        "spanDays": span + lag if n else 0, "gaps": span - n, "excluded": excluded,
        "xSource": xs, "ySource": ys, "xType": xt, "yType": yt,
        "deltaN": 0, "trimN": 0, "deltaRho": None, "trimRho": None,
        "dates": dates, "counterDates": [],
    }
    when = {0: "同日", 1: "次日"}.get(lag, f"{lag} 天后的")
    subject = f"{_name(x, xt)}与{when}{_name(y, yt)}"
    if excluded:
        warning += f"另有 {excluded} 对来源或口径不同，未合并。"
    if pair["gaps"]:
        warning += f"区间内有 {pair['gaps']} 天未配对。"
    if n and (xs is None or ys is None):
        warning += "存在未标明的来源。"
    if n and any(m in ("hr", "hrv") and t in (None, "unspecified")
                 for m, t in ((x, xt), (y, yt))):
        warning += "部分测量口径未注明。"

    if x == y and lag == 0:
        summary = "同日同一指标无需比较，请选择另一个指标或不同日期。"
    elif not n:
        summary = f"{subject}还没有可配对的记录。"
    elif n < _MIN_PAIRS:
        summary = f"{subject}只有 {n} 对记录，至少需要 {_MIN_PAIRS} 对。"
    else:
        days = np.array([row[0] for row in data])
        a, b = np.array([row[1:] for row in data]).T
        rho = _rho(a, b)
        if rho is None:
            summary = f"{subject}共 {n} 对，至少一项没有变化，无法计算秩相关。"
        else:
            pair.update(usable=True, rho=rho)
            if abs(rho) >= _DISPLAY_ZERO:
                direction = np.sign(a - np.median(a)) * np.sign(b - np.median(b))
                pair["counterDates"] = [dates[i] for i in np.flatnonzero(direction * rho < 0)]
            uncertainty = _block_range(pair, days, a, b)
            checks = _checks(pair, days, a, b)
            warning = uncertainty + checks + warning
            if abs(rho) < _DISPLAY_ZERO:
                relation = "的秩相关接近零"
            elif uncertainty or checks:
                relation = "的秩相关"
            else:
                relation = "呈同向关联" if rho > 0 else "呈反向关联"
            coefficient = f"{rho:.2f}" if abs(rho) >= _DISPLAY_ZERO else "0.00"
            summary = f"{subject}{relation}（ρ = {coefficient}，{n} 对）。"
    pair.update(summary=summary, caveat=warning + "观察记录不能说明因果。")
    return pair


def _validate(x: str, y: str, lag: int) -> None:
    if not all(isinstance(key, str) and key in _METRICS for key in (x, y)):
        raise ValueError("请选择支持的日汇总指标。")
    if type(lag) is not int or not 0 <= lag <= date.max.toordinal():
        raise ValueError("间隔应为日历内的非负整数天。")


def paired_values(rows: list[dict], x: str, y: str, lag: int) -> list[tuple[str, float, float]]:
    """Return (X date, X, Y) for protocol counts, without computing any effect."""
    _validate(x, y, lag)
    index, _ = _calendar(rows)
    data, _, _ = _select(index, x, y, lag)
    return [(index[day]["date"], a, b) for day, a, b in data]


def pair_series(rows: list[dict], x: str, y: str, lag: int) -> dict:
    """Compare X(T) with Y(T + lag calendar days) in one profile."""
    _validate(x, y, lag)
    return _pair(*_calendar(rows), x, y, lag)


def analyze_series(rows: list[dict]) -> dict:
    """Report every preset comparison, including inconclusive and missing ones."""
    index, warning = _calendar(rows)
    pairs = [_pair(index, warning, x, y, 1) for x, y in _QUESTIONS]
    return {
        "pairs": pairs,
        "lead": next((p for p in pairs if p["usable"]), None),
        "notes": [
            "睡眠按醒来日记录。次日指下一个日历日，缺测不补。",
            "只比较同一组来源和口径。按预设顺序展示五组，首项取第一个可计算的组合。",
            "ρ 描述个人记录的秩相关。分块重抽样中间 90% 仅展示波动，不代表置信水平。",
            "共同趋势、活动和选择性记录都可能影响结果。多次比较容易遇到偶然关联，不能推断因果。",
        ],
    }
