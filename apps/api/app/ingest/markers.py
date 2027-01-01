"""Extract candidate results from a single lab report line.

No reference-range comparison, diagnosis, laterality inference or conversion of
laboratory units. A region is only an optional link to an anatomical structure.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

# Display name, optional navigation anchor, explicit units, aliases.
_ENZYME = ("U/L", "IU/L", "U/mL", "μkat/L")
_MASS = ("g/L", "g/dL", "mg/dL", "mg/L", "mg/mL", "μg/L", "μg/mL", "ng/mL", "ng/L", "pg/mL")
_MOLAR = ("mmol/L", "μmol/L", "nmol/L", "pmol/L", "mol/L")
_CONCENTRATION = (*_MASS, *_MOLAR)
_MILLIS = ("ms", "毫秒")
_TESTS = (
    ("丙氨酸氨基转移酶", "liver", _ENZYME, ("谷丙转氨酶", "谷丙氨基转移酶", "丙氨酸转氨酶", "ALT", "SGPT")),
    (
        "天门冬氨酸氨基转移酶",
        "liver",
        _ENZYME,
        ("谷草转氨酶", "天冬氨酸氨基转移酶", "谷草氨基转移酶", "AST", "SGOT"),
    ),
    ("γ-谷氨酰转移酶", "liver", _ENZYME, ("谷氨酰转肽酶", "谷氨酰转移酶", "GGT", "γ-GT")),
    ("碱性磷酸酶", "liver", _ENZYME, ("ALP",)),
    ("总胆红素", "liver", _CONCENTRATION, ("TBIL", "T-BIL", "总胆红质")),
    ("直接胆红素", "liver", _CONCENTRATION, ("DBIL", "D-BIL")),
    ("间接胆红素", "liver", _CONCENTRATION, ("IBIL", "I-BIL")),
    ("肌酐", "kidneys", _CONCENTRATION, ("血肌酐", "肌酸酐", "Scr", "Crea", "Creatinine")),
    ("尿素氮", "kidneys", _CONCENTRATION, ("BUN", "血尿素氮")),
    ("尿素", "kidneys", _CONCENTRATION, ("Urea",)),
    (
        "估算肾小球滤过率",
        "kidneys",
        ("mL/min/1.73m²", "mL/min/1.73m2", "mL/min"),
        ("eGFR", "估算肾小球过滤率"),
    ),
    ("心率", "heart", ("次/分", "次/分钟", "bpm", "beats/min"), ("HR", "heart rate")),
    ("静息心率", "heart", ("次/分", "次/分钟", "bpm", "beats/min"), ("RHR",)),
    ("心率变异性 SDNN", "heart", _MILLIS, ("SDNN", "HRV SDNN")),
    ("心率变异性 RMSSD", "heart", _MILLIS, ("RMSSD", "HRV RMSSD")),
    ("心率变异性（未注明算法）", "heart", _MILLIS, ("HRV", "心率变异性")),
    ("PR 间期", "heart", _MILLIS, ("PR interval", "P-R间期")),
    ("QRS 时限", "heart", _MILLIS, ("QRS duration", "QRS波群时限", "QRS波宽度")),
    ("QT 间期", "heart", _MILLIS, ("QT interval", "QT间隔")),
    ("QTc", "heart", _MILLIS, ("校正QT间期", "QTc间期")),
    ("QT/QTc", "heart", _MILLIS, ("QT/QTc间期",)),
    ("肌钙蛋白 I", "heart", _MASS, ("肌钙蛋白I", "心肌肌钙蛋白I", "cTnI", "hs-cTnI")),
    ("肌钙蛋白 T", "heart", _MASS, ("肌钙蛋白T", "心肌肌钙蛋白T", "cTnT", "hs-cTnT")),
    ("B 型钠尿肽", "heart", _MASS, ("BNP", "脑钠肽", "B型钠尿肽")),
    ("NT-proBNP", "heart", _MASS, ("NTproBNP", "氨基末端脑钠肽前体")),
    ("用力肺活量", "lungs", ("L", "mL"), ("FVC",)),
    ("第一秒用力呼气容积", "lungs", ("L", "mL"), ("FEV1", "一秒量")),
    ("FEV1/FVC", "lungs", ("%",), ("一秒率",)),
    ("血压", "", ("mmHg", "kPa"), ("BP",)),
    ("收缩压", "", ("mmHg", "kPa"), ("SBP",)),
    ("舒张压", "", ("mmHg", "kPa"), ("DBP",)),
    ("白细胞计数", "", ("10^9/L", "10⁹/L"), ("白细胞", "WBC")),
    ("红细胞计数", "", ("10^12/L", "10¹²/L"), ("红细胞", "RBC")),
    ("血小板计数", "", ("10^9/L", "10⁹/L"), ("血小板", "PLT")),
    ("血红蛋白", "", _MASS, ("血红蛋白浓度", "HGB", "Hb")),
    ("糖化血红蛋白", "", ("%", "mmol/mol"), ("HbA1c", "糖化血红蛋白A1c")),
    ("葡萄糖", "", _CONCENTRATION, ("GLU", "血糖", "glucose")),
    ("空腹血糖", "", _CONCENTRATION, ("空腹葡萄糖", "空腹血浆葡萄糖", "FPG", "FBG")),
    ("尿酸", "", _CONCENTRATION, ("血尿酸", "UA", "Uric Acid")),
    ("甘油三酯", "", _CONCENTRATION, ("三酰甘油", "TG", "Triglycerides")),
    ("总胆固醇", "", _CONCENTRATION, ("TC", "TCHO", "CHOL")),
    ("高密度脂蛋白胆固醇", "", _CONCENTRATION, ("HDL-C", "HDLC", "高密度脂蛋白")),
    ("低密度脂蛋白胆固醇", "", _CONCENTRATION, ("LDL-C", "LDLC", "低密度脂蛋白")),
    ("非高密度脂蛋白胆固醇", "", _CONCENTRATION, ("non-HDL-C",)),
    ("白蛋白", "", _MASS, ("ALB", "血清白蛋白")),
    ("C 反应蛋白", "", _MASS, ("CRP", "C反应蛋白")),
    ("超敏 C 反应蛋白", "", _MASS, ("超敏C反应蛋白", "hs-CRP")),
    ("血氧饱和度", "", ("%",), ("SpO2", "指脉氧饱和度")),
    ("体温", "", ("°C", "°F"), ()),
    ("体重", "", ("kg", "千克", "公斤"), ("Weight",)),
    ("身高", "", ("cm", "m", "厘米"), ("Height",)),
)


def _normal(s: str) -> str:
    return unicodedata.normalize("NFKC", s).casefold().replace(" ", "")


_TEST_BY_NAME = {
    _normal(alias): (name, region, tuple(_normal(u) for u in units))
    for name, region, units, aliases in _TESTS
    for alias in (name, *aliases)
}
_UNIT_NAMES = {_normal(unit) for _, _, units, _ in _TESTS for unit in units}
_UNIT_NAMES.update(u.replace("μ", "u") for u in tuple(_UNIT_NAMES) if "μ" in u)


def _options(values: Any) -> str:
    return "|".join(map(re.escape, sorted(values, key=len, reverse=True)))


# Both names and units are from fixed dictionaries. A unit is mandatory. The
# optional alias between a name and its value is handled by a separate scan.
_NAME = re.compile(r"(?<![a-z])(?P<name>" + _options(_TEST_BY_NAME) + r")(?![a-z])")
_READING = re.compile(
    r" ?[\)\]:=,，|·*]{0,5}(?:结果)?[:=]?[\u2191\u2193]?"
    r"(?P<value>(?:[<>≤≥]=?)?\d{1,7}(?:\.\d{1,6})?(?:/\d{1,4})?)"
    r"[\u2191\u2193*]? ?(?P<unit>(?:[×x*])?(?:" + _options(_UNIT_NAMES) + r"))"
    r"(?![a-z/])",
)
_H_PYLORI = re.compile(
    r"(?:幽门螺[杆旋]菌|幽门螺旋杆菌|h\.?pylori)(?:抗原|抗体|检测|检查)?[:=]?(阴性|阳性|可疑)"
)
_REFERENCE = re.compile(r"参考(?:区间|范围|值)?|正常(?:范围|值)|reference|区间|上限|下限")
_SKIP = re.compile(r"目标值|目标范围|既往|上一次|上次|建议|应小于|示例值|临界值|正常人")


def parse_line(line: str, page: int, line_number: int, method: str) -> list[dict[str, Any]]:
    """Extract self-contained name/value/unit triples with a verbatim line."""
    if len(line) > 600:
        return []
    # The index map preserves the exact original unit's case (e.g., mL and
    # mmol/L) and characters such as μ, ² and ⁹ after normalized matching.
    index_map: list[int] = []
    tokens: list[str] = []
    last_was_space = False
    for i, char in enumerate(line):
        token = _normal(char) if not char.isspace() else ""
        if token:
            # Never join two number columns into a single fabricated result.
            if last_was_space and tokens and tokens[-1][-1].isdigit() and token[0].isdigit():
                tokens.append(" ")
                index_map.append(i - 1)
            tokens.append(token)
            index_map.extend([i] * len(token))
        last_was_space = char.isspace()
    s = _REFERENCE.split("".join(tokens), maxsplit=1)[0]
    if not s or _SKIP.search(s):
        return []
    info = {
        "page": page,
        "lineNumber": line_number,
        "method": method,
        "line": line,
        "source": f"{method} · 第 {page} 页 · 第 {line_number} 行",
    }
    out: list[dict[str, Any]] = []
    for name_match in _NAME.finditer(s):
        found = _READING.match(s, name_match.end())
        if not found:
            continue
        name, region, allowed = _TEST_BY_NAME[name_match["name"]]
        unit = found["unit"].lstrip("x×*")
        if unit.replace("u", "μ") in allowed:
            # Laboratories sometimes print 'umol' instead of the Greek prefix.
            unit = unit.replace("u", "μ")
        if unit not in allowed or ("/" in found["value"]) != (name in {"血压", "QT/QTc"}):
            continue
        i, j = found.span("unit")
        out.append(
            {
                **info,
                "name": name,
                "regionId": region,
                "value": found["value"],
                "unit": line[index_map[i] : index_map[j - 1] + 1],
            }
        )
    if m := _H_PYLORI.search(s):
        out.append({**info, "name": "幽门螺杆菌", "regionId": "stomach", "value": m[1], "unit": ""})
    return out
