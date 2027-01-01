"""Individual daily pain scenarios. Only the supplied profile is used, even on fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

import numpy as np


# Fixed design choices, not clinical cut-offs. Reuse them at every historical origin.
_WINDOW = 90
_ORIGINS = 180
_MIN_SPAN = 49
_MIN_PAIRS = 35
_MIN_TESTS = 8
_RECENT = 14
_MIN_RECENT = 7
_RIDGE = 0.1
_AR_BOUND = 0.9
_METHOD = "单人滞后岭回归 · 逐日前推回测"
_PATHS = (
    ("base", "维持近期水平", "combined", "假设压力自评和总睡眠都维持近期水平。",
     "把相邻两天的记录连起来，对照次日的疼痛自评。"),
    ("mind", "压力自评较低", "psychological", "只假设压力自评较低，总睡眠与 A 相同。",
     "对照睡眠时长相近的日子，看看压力较低时次日疼痛是否也有差异。"),
    ("body", "总睡眠较长", "physiological", "只假设总睡眠较长，压力自评与 A 相同。",
     "对照压力自评相近的日子，看看睡眠较长时次日疼痛是否也有差异。"),
)


def _source(row: dict, key: str) -> tuple[str, str]:
    """Keep the same source/measurement-definition distinction as the lag analysis."""
    def label(value: object) -> str:
        return value.strip() if isinstance(value, str) else ""

    sources = row.get("sources")
    source = label(sources.get(key)) if isinstance(sources, dict) else ""
    return source or label(row.get("source")), label(row.get(key + "Type"))


def _calendar(rows: list[dict]) -> tuple[date | None, np.ndarray, np.ndarray]:
    """Resolve duplicates per field, never shift observations across calendar gaps."""
    by_day: dict[date, list[tuple[float, int] | None]] = {}
    labels: dict[tuple[str, str], int] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        raw = row.get("date")
        if not isinstance(raw, str) or len(raw) != 10:
            continue
        try:
            day = date.fromisoformat(raw)
        except ValueError:
            continue
        if day.isoformat() != raw:
            continue
        fields = by_day.setdefault(day, [None, None, None])
        for j, (key, upper) in enumerate((("pain", 10), ("stress", 10), ("sleep", 24))):
            value = row.get(key)
            if type(value) in (int, float) and 0 <= value <= upper:
                # A conflicting field stays missing even if one value occurs again.
                origin = labels.setdefault(_source(row, key), len(labels) + 1)
                reading = (float(value), origin)
                fields[j] = reading if fields[j] in (None, reading) else (np.nan, 0)

    # Fixed calendar memory even when the input contains dates centuries apart.
    data = np.full((_WINDOW + _ORIGINS, 3), np.nan)
    sources = np.zeros(data.shape, dtype=int)
    end = max(by_day, default=None)
    if end is not None:
        for day, fields in by_day.items():
            offset = (end - day).days
            if offset < len(data):
                for j, reading in enumerate(fields):
                    if reading is not None:
                        data[-offset - 1, j], sources[-offset - 1, j] = reading
    return end, data, sources


@dataclass(frozen=True)
class _Sample:
    x: np.ndarray
    y: np.ndarray
    recent: np.ndarray
    current: np.ndarray
    span: int
    source_excluded: int

    @classmethod
    def at(cls, history: np.ndarray, sources: np.ndarray) -> _Sample:
        """Only complete inputs on t and a pain observation on t+1 form a pair."""
        observed = np.isfinite(history)
        pairs = observed[:-1].all(axis=1) & observed[1:, 0]
        same = sources == sources[-1]
        complete = (observed & same).all(axis=1)
        i = np.flatnonzero(pairs & same[:-1].all(axis=1) & same[1:, 0])
        span = int(i[-1] - i[0] + 2) if len(i) else 0
        recent = history[-_RECENT:][complete[-_RECENT:]]
        excluded = int(pairs.sum()) - len(i) if observed[-1].all() else 0
        return cls(history[i], history[i + 1, 0], recent, history[-1], span, excluded)

    def issue(self) -> str:
        if not np.isfinite(self.current).all():
            return "最新一天需同时记录疼痛自评、压力自评和总睡眠。"
        if self.span < _MIN_SPAN or len(self.y) < _MIN_PAIRS:
            return "近 90 天需至少 35 对相邻日记录，覆盖至少 49 天。"
        if len(self.recent) < _MIN_RECENT:
            return "近 14 天至少要有 7 天同时记录疼痛、压力和总睡眠。"
        if np.ptp(self.y) < 1e-8:
            return "可配对的次日疼痛自评没有变化，无法估计个人波动。"
        return ""

    def settings(self) -> tuple[float, float]:
        stress, sleep = np.median(self.recent[:, 1:], axis=0)
        return float(stress), float(sleep)


def _fit(sample: _Sample) -> tuple[float, float, float, float]:
    """Constrained ridge in original units with a free intercept."""
    mean_x = sample.x.mean(axis=0)
    mean_y = sample.y.mean()
    x = sample.x - mean_x
    y = sample.y - mean_y
    # Penalise slopes per one rating point and per half hour of sleep.
    gram = x.T @ x / len(y) + _RIDGE * np.diag([1.0, 1.0, 0.5**2])
    rhs = x.T @ y / len(y)
    beta = np.linalg.solve(gram, rhs)
    if abs(beta[0]) > _AR_BOUND:
        # At the active boundary the other two slopes must be re-optimised.
        beta[0] = np.copysign(_AR_BOUND, beta[0])
        beta[1:] = np.linalg.solve(gram[1:, 1:], rhs[1:] - gram[1:, 0] * beta[0])
    return float(mean_y - mean_x @ beta), float(beta[0]), float(beta[1]), float(beta[2])


def _project(
    coefficients: tuple[float, float, float, float],
    current: np.ndarray,
    settings: tuple[float, float],
    horizon: int,
) -> list[float]:
    """Tomorrow uses observed inputs. Day 2 onward uses only scenario settings."""
    intercept, ar, stress_slope, sleep_slope = coefficients
    pain, stress, sleep = map(float, current)
    path = []
    for _ in range(horizon):
        estimate = intercept + ar * pain + stress_slope * stress + sleep_slope * sleep
        pain = max(0.0, min(10.0, estimate))
        path.append(pain)
        stress, sleep = settings
    return path


def _backtest(data: np.ndarray, sources: np.ndarray, horizon: int) -> list[dict]:
    """Roll forward A, then pair each horizon with its actual and persistence error."""
    errors = np.full((_ORIGINS, horizon, 2), np.nan)
    for i in range(_ORIGINS):
        stop = i + _WINDOW
        # Fit, initialise, and derive the medians strictly before the test period.
        sample = _Sample.at(data[i:stop], sources[i:stop])
        if sample.issue():
            continue
        predicted = _project(_fit(sample), sample.current, sample.settings(), horizon)
        same_pain = sources[stop:stop + horizon, 0] == sources[stop - 1, 0]
        actual = np.where(same_pain, data[stop:stop + horizon, 0], np.nan)
        errors[i, :len(actual), 0] = np.abs(actual - predicted[:len(actual)])
        errors[i, :len(actual), 1] = np.abs(actual - sample.current[0])

    # Stratify the finished scores by the three source labels at their origins.
    # Never calibrate a newly changed source with errors from a previous one.
    comparable = (sources[_WINDOW - 1:-1] == sources[-1]).all(axis=1)
    errors = errors[comparable]
    scores = []
    for day, pairs in enumerate(errors.transpose(1, 0, 2), 1):
        valid = pairs[np.isfinite(pairs[:, 0])]
        n = len(valid)
        score = {"day": day, "n": n, "mae": None, "baselineMae": None, "q90": None}
        if n >= _MIN_TESTS:
            mae, naive = valid.mean(axis=0)
            q90 = np.sort(valid[:, 0])[ceil(0.9 * n) - 1]
            score.update(mae=round(float(mae), 3), baselineMae=round(float(naive), 3),
                         q90=round(float(q90), 4))
        scores.append(score)
    return scores


def _qualitative(fit: dict, horizon: int, reason: str) -> dict:
    fit["reason"] = ("已排除不同来源的配对。" if fit["sourceExcluded"] else "") + reason
    fit["warning"] = "暂不生成个人分数。可在独立演示档案查看模拟轨迹。"
    forks = [
        dict(id=key, title=title, channel=channel, days=horizon, points=[],
             assumption=assumption, summary=summary, warning="仅供观察，尚不能判断差异的方向或大小。")
        for key, title, channel, assumption, summary in _PATHS
    ]
    return {"forks": forks, "fit": fit}


def _scenarios(sample: _Sample) -> list[tuple[tuple[float, float], str, str]]:
    stress, sleep = sample.settings()
    # Stay inside the training inputs' marginal support. Never reverse a change.
    stress_min, sleep_min = sample.x[:, 1:].min(axis=0)
    stress_max, sleep_max = sample.x[:, 1:].max(axis=0)
    lower = max(stress - 1, float(stress_min))
    longer = min(sleep + 0.5, float(sleep_max))
    change_stress = f"压力自评从 {stress:.2f} 设为 {lower:.2f} 分，总睡眠同 A。"
    change_sleep = f"总睡眠从 {sleep:.2f} 设为 {longer:.2f} 小时，压力同 A。"
    # Recent complete days need not have a next-day label. Their median may
    # therefore lie outside the range seen in the paired training data.
    if lower > stress_max or round(lower, 2) >= round(stress, 2):
        lower = stress
        change_stress = "记录不足以支持更低的压力设定，沿用 A。"
    if longer < sleep_min or round(longer, 2) <= round(sleep, 2):
        longer = sleep
        change_sleep = "记录不足以支持更长的睡眠设定，沿用 A。"
    note = "仅借用 A 的误差带，无法推断因果或疗效。"
    return [
        ((stress, sleep), f"取近 14 天中位数，压力 {stress:.2f} 分，睡眠 {sleep:.2f} 小时。",
         "两项输入都假设固定，未来实际记录可能不同。"),
        ((lower, sleep), change_stress, note),
        ((stress, longer), change_sleep, note),
    ]


def simulate(rows: list[dict], horizon: int = 14) -> dict:
    """Return three independent scenarios and rolling-origin diagnostics as JSON data."""
    if type(horizon) is not int or horizon not in (14, 90):
        raise ValueError("试算天数仅支持 14 或 90。")
    end, data, sources = _calendar(rows)
    sample = _Sample.at(data[-_WINDOW:], sources[-_WINDOW:])
    fit = dict(
        status="qualitative", reason="", method=_METHOD, asOf=end.isoformat() if end else None,
        spanDays=sample.span, pairs=len(sample.y), recentComplete=len(sample.recent),
        sourceExcluded=sample.source_excluded,
        backtestN=0, mae=None, baselineMae=None, beatsBaseline=None, validatedDays=0,
        coefficients=None, backtest=[], warning="",
    )
    if end is None:
        return _qualitative(fit, horizon, "需要带日期的疼痛自评、压力自评和总睡眠记录。")
    if (date.max - end).days < horizon:
        return _qualitative(fit, horizon, "支线日期超出日历范围，请核对最新记录的日期。")
    if reason := sample.issue():
        return _qualitative(fit, horizon, reason)

    scores = _backtest(data, sources, horizon)
    first = scores[0]
    fit["backtestN"] = first["n"]
    if first["n"] < _MIN_TESTS:
        return _qualitative(fit, horizon, "至少需 8 次可核对的次日回测，请继续按日记录。")

    # Empirical history only, no statistical coverage guarantee. Beyond the first
    # unsupported step, show the entire rating scale rather than inventing precision.
    widths = []
    width = 0.0
    for score in scores:
        if score["q90"] is None:
            break
        width = max(width, score["q90"])
        widths.append(width)
    validated = len(widths)
    widths.extend([10.0] * (horizon - validated))
    coefficients = _fit(sample)
    beats = first["mae"] < first["baselineMae"]
    warning = "仅回测 A，误差带不表示未来概率。"
    if sample.source_excluded:
        warning += f"已排除 {sample.source_excluded} 对来源不同的样本。"
    low, high = sample.x.min(axis=0), sample.x.max(axis=0)
    anchor = sample.settings()
    if (np.any(sample.current < low) or np.any(sample.current > high)
            or np.any(anchor < low[1:]) or np.any(anchor > high[1:])):
        warning += "起点或 A 设定超出训练范围，含外推。"
    if first["mae"] == first["baselineMae"]:
        warning += "按显示精度，次日误差与沿用前日评分的基准持平。"
    elif not beats:
        warning += "次日误差未低于沿用前日评分。"
    if validated < horizon:
        warning += f"第 {validated + 1} 天起仅外推，范围为 0–10 分。"
    if np.all(np.ptp(sample.x[:, 1:], axis=0) > 1e-8):
        if abs(np.corrcoef(sample.x[:, 1:].T)[0, 1]) >= 0.9:
            warning += "压力和睡眠高度相关，难以分别估计。"
    fit.update(
        status="fitted", reason="首日试算共用起点记录，第二天起比较设定。固定输入会让曲线渐趋平稳。",
        mae=first["mae"], baselineMae=first["baselineMae"], beatsBaseline=beats,
        validatedDays=validated, warning=warning, backtest=scores,
        coefficients={k: round(v, 8) for k, v in zip(("intercept", "pain", "stress", "sleep"), coefficients)},
    )

    forks = []
    for path, scenario in zip(_PATHS, _scenarios(sample)):
        key, title, channel, _, _ = path
        settings, assumption, note = scenario
        trajectory = _project(coefficients, sample.current, settings, horizon)
        points = [
            dict(day=day, date=(end + timedelta(days=day)).isoformat(), pain=round(pain, 2),
                 stress=round(settings[0], 2), sleep=round(settings[1], 2),
                 low=round(max(0.0, pain - radius), 2), high=round(min(10.0, pain + radius), 2))
            for day, (pain, radius) in enumerate(zip(trajectory, widths), 1)
        ]
        last = points[-1]["pain"]
        kind = "试算" if validated == horizon else "外推"
        summary = f"第 {horizon} 天疼痛自评{kind}为 {last:.2f} 分"
        if forks:
            diff = round(last - forks[0]["points"][-1]["pain"], 2)
            summary += f"，比 A {'高' if diff > 0 else '低'} {abs(diff):.2f} 分。" if diff else "，与 A 持平。"
        else:
            summary += "，供其他支线对照。"
        forks.append(dict(id=key, title=title, channel=channel, days=horizon,
                          assumption=assumption, points=points, summary=summary, warning=note))
    return {"forks": forks, "fit": fit}
