"""Regression tests for local-only data ingestion. Uses only fictional records."""

from __future__ import annotations

import io
import json
import socket
import zipfile
from itertools import pairwise
from pathlib import Path
from statistics import correlation

import pytest
from app.ingest import parse_file, sanitize_photo
from app.ingest.daily import number
from app.ingest.markers import parse_line
from PIL import Image

SAMPLES = Path(__file__).resolve().parents[3] / "samples"


def csv_input(text: str) -> dict:
    return parse_file("wearable.CSV", text.encode())


def json_input(payload) -> dict:
    return parse_file("data.json", json.dumps(payload).encode())


def xml_input(records: str) -> bytes:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE HealthData [<!ELEMENT HealthData (Record*)><!ELEMENT Record EMPTY>]>\n"
        f'<HealthData locale="zh_CN">{records}</HealthData>'
    ).encode()


def zipped(entries: dict[str, bytes]) -> bytes:
    target = io.BytesIO()
    with zipfile.ZipFile(target, mode="w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, contents in entries.items():
            z.writestr(name, contents)
    return target.getvalue()


@pytest.mark.parametrize(
    "metric, raw, unit, expected",
    [
        ("sleep", "7小时25分", "", 7 + 25 / 60),
        ("sleep", "06:30:00", "", 6.5),
        ("sleep", 22800, "s", 6 + 1 / 3),
        ("sleep", 330, "min", 5.5),
        ("sleep", "7.5h", "", 7.5),
        ("hrv", "0.048", "s", 48),
        ("hr", "72次/分钟", "", 72),
        ("hr", 88, "count/min", 88),
        ("hr", 0, "bpm", None),
        ("hrv", "72次/分钟", "", None),
        ("hrv", "0.4s", "ms", None),
        ("sleep", "25:00", "", None),
        ("sleep", "07:69", "", None),
        ("sleep", "NaN", "", None),
        ("steps", "4,125", "", 4125),
        ("steps", 1.5, "", None),
        ("stress", 85, "", None),
        ("pain", -1, "", None),
        ("pain", 0, "", 0),
        ("mood", True, "", None),
        ("breathing", "15.4", "次/分", 15.4),
    ],
)
def test_formats_and_missing(metric, raw, unit, expected):
    value = number(metric, raw, unit)
    if expected is None:
        assert value is None
    else:
        assert value == pytest.approx(expected)


@pytest.mark.parametrize("encoding,sep", [("utf-8-sig", ","), ("utf-16", "\t"), ("gb18030", ";")])
def test_csv_common_encodings_and_unambiguous_day(encoding, sep):
    table = "日期,心率 (bpm),睡眠时长（分钟）,步数,情绪,疼痛评分,压力\n2026年3月2日,60,390,0,8,,4\n"
    doc = parse_file("wearable.csv", table.replace(",", sep).encode(encoding))
    assert doc["kind"] == "series"
    (row,) = doc["rows"]
    assert row["date"] == "2026-03-02"
    assert row["sleep"] == 6.5
    assert row["hr"] == 60 and row["hrType"] == "heartRate"
    assert row["steps"] == 0 and "pain" not in row
    assert row["mood"] == 8 and row["stress"] == 4
    assert row["sources"]["stress"].startswith("自述")
    assert "hrvType" not in row
    assert row["sampleCounts"]["steps"] == 1
    assert doc["markers"] == [] and doc["text"] == ""
    assert not doc["isSynthetic"]
    json.dumps(doc, allow_nan=False)


def test_daily_missing_invalid_and_duplicate_columns():
    doc = csv_input(
        "date,hr,stress,mood,pain,steps,sleep,睡眠质量\n"
        "2026-02-31,72,2,3,5,3400,7,5\n"
        "2026/02/21,78,62,6,0,6000,6,4\n"
        "2026/02/21,80,-2,8,0,4000,5,4\n"
        "2026/02/25,NaN,6,inf,,2,0,7"
    )
    assert [r["date"] for r in doc["rows"]] == ["2026-02-21", "2026-02-25"]
    a, b = doc["rows"]
    assert a["steps"] == 6000 and a["sleep"] == 6 and a["hr"] == 79
    assert a["mood"] == 7 and a["pain"] == 0 and "stress" not in a
    assert "hr" not in b and "mood" not in b and b["sleep"] == 0
    assert doc["warnings"]
    with pytest.raises(ValueError, match="重复"):
        csv_input("date,hr,HR\n2026-03-04,75,77")


def test_same_instant_and_no_double_count_between_devices():
    doc = csv_input(
        "timestamp,source,hr,step_delta\n"
        "2026-04-30T23:00:00-05:00,private-device-alpha,64,250\n"
        "2026-04-30T23:00:00-05:00,private-device-alpha,64,250\n"
        "2026-04-30T23:02:00-05:00,private-device-alpha,68,310\n"
        "2026-04-30T23:00:00-05:00,private-device-beta,100,450\n"
    )
    (row,) = doc["rows"]
    assert row["date"] == "2026-04-30"
    assert row["hr"] == 66 and row["steps"] == 560
    assert row["sampleCounts"]["hr"] == 2
    assert "private-device" not in json.dumps(doc)
    assert any("去重" in s for s in doc["warnings"])
    other = json_input({"date": "2026-05-01", "source": "private-device-alpha", "hr": 80})
    assert row["sources"]["hr"] == other["rows"][0]["sources"]["hr"]
    unnamed = json_input({"date": "2026-05-01", "hr": 80})
    next_file = json_input({"date": "2026-05-02", "hr": 80})
    assert unnamed["rows"][0]["sources"]["hr"] != next_file["rows"][0]["sources"]["hr"]


def test_hrv_definitions_never_pool():
    with pytest.raises(ValueError, match="SDNN"):
        csv_input("date,SDNN,RMSSD\n2026-03-10,24,38")
    with pytest.raises(ValueError, match="HRV"):
        csv_input("date,hrv,hrvType\n2026-03-10,24,RMSSD\n2026-03-11,28,")
    with pytest.raises(ValueError, match="不一致"):
        csv_input("date,SDNN,hrvType\n2026-03-10,24,RMSSD")
    doc = csv_input("date,hrv_ms,resting_heart_rate\n2026-03-10,24,54")
    (row,) = doc["rows"]
    assert row["hrvType"] == doc["hrvType"] == "unspecified"
    assert row["hrType"] == "restingHeartRate"
    (row,) = csv_input("date,hr,rhr\n2026-03-10,80,50")["rows"]
    assert row["hr"] == 80 and row["hrType"] == "heartRate"


def test_pressure_index_and_unit_conflicts_not_accepted_as_self_reports():
    d = csv_input("日期,时间,心率,压力指数,心情\n2026-05-04,8:27,68,7,8")
    (row,) = d["rows"]
    assert "stress" not in row and row["mood"] == 8 and row["hr"] == 68
    assert any("设备压力" in w for w in d["warnings"])
    with pytest.raises(ValueError):
        csv_input("date,type,value,unit\n2026-05-04,sleep_minutes,6,h")


def test_coarse_apple_sleep_with_overlapping_awake_sample():
    doc = json_input(
        [
            {
                "type": "HKCategoryTypeIdentifierSleepAnalysis",
                "startDate": "2026-04-01T23:00:00",
                "endDate": "2026-04-02T07:00:00",
                "value": 1,
            },
            {
                "type": "HKCategoryTypeIdentifierSleepAnalysis",
                "startDate": "2026-04-02T02:30:00",
                "endDate": "2026-04-02T03:00:00",
                "value": 2,
            },
            {
                "type": "HKCategoryTypeIdentifierSleepAnalysis",
                "startDate": "2026-04-02T02:40:00",
                "endDate": "2026-04-02T03:00:00",
                "value": 2,
            },
        ]
    )
    (row,) = doc["rows"]
    assert row["date"] == "2026-04-02" and row["sleep"] == 7.5
    assert any("扣除" in w for w in doc["warnings"])


def test_generic_numeric_stage_codes_need_explicit_vendor():
    with pytest.raises(ValueError):
        json_input(
            [
                {
                    "type": "sleep_stage",
                    "start": "2026-04-01T23:00:00",
                    "end": "2026-04-02T07:00:00",
                    "value": 1,
                }
            ]
        )


@pytest.mark.parametrize(
    "data",
    [
        {"2026-04-12": {"heart_rate": 74}},
        {
            "data": {
                "metrics": [
                    {
                        "name": "heart_rate",
                        "units": "count/min",
                        "data": [{"date": "2026-04-12", "Avg": 74}],
                    }
                ]
            }
        },
        {"heart_rate": [{"date": "2026-04-12", "value": 74}]},
        {"records": [{"date": "2026-04-12", "hr_bpm": 74}]},
        [{"date": "2026-04-12", "hr": 74}],
        {"date": "2026-04-12", "hr": 74},
    ],
)
def test_json_shapes(data):
    (row,) = json_input(data)["rows"]
    assert row["hr"] == 74 and row["date"] == "2026-04-12"


def test_long_format_sleep_hrv_and_missing_day():
    doc = json_input(
        {
            "data": {
                "metrics": [
                    {
                        "name": "sleep_analysis",
                        "units": "hr",
                        "data": [{"date": "2026-04-06", "asleep": 7.25, "inBed": 8.5}],
                    },
                    {
                        "name": "heart_rate_variability_sdnn",
                        "units": "s",
                        "data": [{"date": "2026-04-06", "qty": 0.048}],
                    },
                    {
                        "name": "respiratory_rate",
                        "units": "count/min",
                        "data": [{"date": "2026-04-08", "qty": 15.25}],
                    },
                ]
            }
        }
    )
    a, b = doc["rows"]
    assert a["sleep"] == 7.25 and a["hrv"] == 48 and a["hrvType"] == "SDNN"
    assert b["breathing"] == 15.25 and b["date"] == "2026-04-08"


def test_synthetic_notices_survive_reimport_and_whole_archive_is_not_a_wearable():
    row = {"date": "2026-05-01", "hr": 71}
    assert json_input({"rows": [row], "demo": True})["isSynthetic"]
    assert json_input([{**row, "source": "模拟 · 独立演示档案"}])["isSynthetic"]
    assert json_input([{**row, "isSynthetic": True}])["isSynthetic"]
    with pytest.raises(ValueError, match="档案导出文件"):
        json_input({"rows": [row], "checkpoints": [], "reports": [], "events": [], "revision": 1})


def test_apple_sleep_join_crosses_midnight_and_dst_without_counting_intervening_awake():
    def stage(name, start, end):
        return (
            '<Record type="HKCategoryTypeIdentifierSleepAnalysis" sourceName="Watch" '
            f'value="HKCategoryValueSleepAnalysis{name}" startDate="{start}" endDate="{end}"/>'
        )

    records = "".join(
        [
            stage("InBed", "2026-03-07 22:00:00 -0500", "2026-03-08 08:15:00 -0400"),
            stage("AsleepCore", "2026-03-07 22:30:00 -0500", "2026-03-07 23:45:00 -0500"),
            stage("Awake", "2026-03-07 23:45:00 -0500", "2026-03-08 00:15:00 -0500"),
            stage("AsleepDeep", "2026-03-08 00:15:00 -0500", "2026-03-08 03:15:00 -0400"),
            stage("AsleepREM", "2026-03-08 03:15:00 -0400", "2026-03-08 07:15:00 -0400"),
            stage("AsleepREM", "2026-03-08 03:15:00 -0400", "2026-03-08 07:15:00 -0400"),
        ]
    )
    doc = parse_file("export.xml", xml_input(records))
    (row,) = doc["rows"]
    assert row["date"] == "2026-03-08"
    assert row["sleep"] == 7.25
    assert row["sampleCounts"] == {"sleep": 1}
    assert any("重叠" in s for s in doc["warnings"])


def test_xml_sensor_units_and_zip_member_selection():
    records = "".join(
        f'<Record type="HKQuantityTypeIdentifier{kind}" startDate="2026-03-11 08:00:00 +0800" '
        f'value="{value}" unit="{unit}"/>'
        for kind, value, unit in [
            ("HeartRate", 70, "count/min"),
            ("RestingHeartRate", 48, "count/min"),
            ("HeartRateVariabilitySDNN", 41, "ms"),
            ("RespiratoryRate", 13, "count/min"),
            ("StepCount", 123, "count"),
            ("BodyMass", 66, "kg"),
        ]
    )
    data = zipped({"apple_health_export/导出.xml": xml_input(records), "export_cda.xml": b"unrelated"})
    (row,) = parse_file("health.zip", data)["rows"]
    assert row["hr"] == 70 and row["hrv"] == 41 and row["hrvType"] == "SDNN"
    assert row["breathing"] == 13 and row["steps"] == 123
    assert "BodyMass" not in str(row)


def test_limits_checked_before_decoding(monkeypatch):
    import app.ingest as importer
    import app.ingest.wearables as wearables

    monkeypatch.setattr(importer, "MAX_DOCUMENT", 4)
    with pytest.raises(ValueError, match="MiB"):
        parse_file("bad.jpg", b"oversized")
    monkeypatch.setattr(wearables, "MAX_EXPANDED", 12)
    with pytest.raises(ValueError, match="压缩比"):
        parse_file("health.zip", zipped({"export.xml": xml_input("")}))


@pytest.mark.parametrize(
    "ext, data",
    [
        ("zip", zipped({"a/export.xml": b"", "b/export.xml": b""})),
        ("zip", zipped({"note.txt": b"no xml"})),
        ("xml", b'<HealthData><Record type="Sleep" /></HealthData>'),
        ("xml", b'<!DOCTYPE HealthData [<!ENTITY sample "value">]><HealthData/>'),
        ("xml", b"<not-health></not-health>"),
        ("json", b'{"records":[{"date":"x","value":"private-123"}]}'),
        ("csv", b""),
        ("csv", b"private-123\n"),
        ("pdf", b"private-123"),
        ("png", b"private-123"),
        ("exe", b"private-123"),
    ],
)
def test_invalid_data_reports_only_safe_message(ext, data):
    with pytest.raises(ValueError) as error:
        parse_file("private-123." + ext, data)
    assert "private-123" not in str(error.value)


@pytest.mark.parametrize(
    "line,expected",
    [
        ("丙氨酸氨基转移酶（ALT）24.0 U/L 参考范围 3-45", ("24.0", "U/L", "liver")),
        ("肌酐 78 μmol/L", ("78", "μmol/L", "kidneys")),
        ("肌酐 78 umol/L", ("78", "umol/L", "kidneys")),
        ("eGFR >90 mL/min/1.73m²", (">90", "mL/min/1.73m²", "kidneys")),
        ("cTnT <0.01 ng/mL", ("<0.01", "ng/mL", "heart")),
        ("HRV (RMSSD) 32.5 ms", ("32.5", "ms", "heart")),
        ("SDNN 115 毫秒", ("115", "毫秒", "heart")),
        ("QT/QTc 370/410 ms", ("370/410", "ms", "heart")),
        ("用力肺活量 3.58 L", ("3.58", "L", "lungs")),
        ("FEV1 3.11 L", ("3.11", "L", "lungs")),
        ("白细胞 6.12 10^9/L", ("6.12", "10^9/L", "")),
        ("幽门螺杆菌检测：阴性", ("阴性", "", "stomach")),
        ("空腹血糖 5.30 mmol/L", ("5.30", "mmol/L", "")),
        ("收缩压 112 mmHg", ("112", "mmHg", "")),
        ("血压 112/76 mmHg", ("112/76", "mmHg", "")),
        ("白细胞 6.8 ×10⁹/L", ("6.8", "×10⁹/L", "")),
    ],
)
def test_lab_result_retains_unit_and_origin(line, expected):
    (candidate,) = parse_line(line, 2, 4, "OCR")
    assert (candidate["value"], candidate["unit"], candidate["regionId"]) == expected
    assert candidate["line"] == line and candidate["page"] == 2 and candidate["lineNumber"] == 4
    assert candidate["source"] == "OCR · 第 2 页 · 第 4 行"


@pytest.mark.parametrize(
    "line",
    [
        "肌酐 参考值 90 μmol/L",
        "ALT 0-40 U/L",
        "ALT 30 14 U/L",
        "AST 31",
        "建议 ALT 24 U/L",
        "血压 78 mmHg",
        "上次心率 73 bpm",
        "心率 85 kg",
        "肌酐 66%",
    ],
)
def test_does_not_promote_reference_or_ambiguous_column(line):
    assert parse_line(line, 1, 1, "PDF 文本") == []


def test_photo_reencoding_orients_strips_metadata_and_limits_size():
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "private-123"
    with io.BytesIO() as f:
        Image.new("RGB", (2000, 1000), "blue").save(f, format="JPEG", exif=exif)
        raw = f.getvalue()
    assert b"private-123" in raw
    converted = sanitize_photo(raw)
    assert b"private-123" not in converted
    with Image.open(io.BytesIO(converted)) as image:
        assert image.format == "JPEG" and image.size == (800, 1600)
        assert not image.getexif()
    with pytest.raises(ValueError):
        sanitize_photo(b"not an image")


def test_bundled_series_are_flagged_and_have_calendar_day_lag():
    for name, n in (("wearable-30d.csv", 30), ("wearable-90d.json", 90), ("apple-health.zip", 3)):
        doc = parse_file(name, (SAMPLES / name).read_bytes())
        assert doc["isSynthetic"] and doc["source"].startswith("模拟")
        rows = doc["rows"]
        assert len(rows) == n
        assert all(r["sources"]["hr"].startswith("模拟") for r in rows)
        if n == 3:
            assert [r["sleep"] for r in rows] == [7.5, 7.25, 7.0]
            assert rows[0]["steps"] == 5900
        else:
            pairs = [(a["sleep"], b["pain"]) for a, b in pairwise(rows) if "pain" in b]
            assert correlation(*zip(*pairs, strict=True)) < -0.7
            assert len(pairs) == (29 if n == 30 else 86)


def test_real_pdf_text_extraction_keeps_trace_and_no_ocr():
    doc = parse_file("report.pdf", (SAMPLES / "report.pdf").read_bytes())
    assert doc["isSynthetic"] and doc["kind"] == "report"
    assert len(doc["markers"]) == 8
    assert all(m["method"] == "PDF 文本" for m in doc["markers"])
    assert doc["markers"][4]["value"] == "68" and doc["markers"][4]["unit"] == "μmol/L"
    assert doc["markers"][4]["line"] in doc["text"]
    assert not doc["markers"][5]["regionId"]


def test_report_navigation_uses_real_shared_anatomy_anchors_for_both_models():
    from app.ingest.markers import _TESTS

    catalog = SAMPLES.parent / "packages" / "shared-schema" / "anchors.json"
    anchors = json.loads(catalog.read_text(encoding="utf-8-sig"))
    regions = {test[1] for test in _TESTS if test[1]} | {"stomach"}
    for region in regions:
        assert len(anchors[region]["male"]) == len(anchors[region]["female"]) == 3
        assert anchors[region]["meshes"]


def test_ocr_image_and_scanned_pdf_are_offline(monkeypatch):
    def no_internet(*args, **kwargs):
        raise AssertionError("OCR requested network access")

    monkeypatch.setattr(socket.socket, "connect", no_internet)
    monkeypatch.setattr(socket, "getaddrinfo", no_internet)
    png = (SAMPLES / "report.png").read_bytes()
    image_result = parse_file("report.png", png)
    assert image_result["kind"] == "report" and image_result["isSynthetic"]
    assert all(m["method"] == "OCR" for m in image_result["markers"])
    expected = [
        ("心率", "72"),
        ("用力肺活量", "4.12"),
        ("丙氨酸氨基转移酶", "24"),
        ("天门冬氨酸氨基转移酶", "21"),
        ("肌酐", "68"),
        ("空腹血糖", "5.20"),
        ("血红蛋白", "136"),
        ("总胆固醇", "4.95"),
    ]
    observed = [(m["name"], m["value"]) for m in image_result["markers"]]
    assert observed == expected
    with Image.open(io.BytesIO(png)) as src, io.BytesIO() as sink:
        src.convert("RGB").save(sink, "PDF", resolution=180, quality=96)
        scanned = parse_file("scan.pdf", sink.getvalue())
    assert scanned["kind"] == "report" and "OCR" in scanned["source"]
    assert len(scanned["markers"]) >= 6
    assert all((m["name"], m["value"]) in expected for m in scanned["markers"])
    with io.BytesIO() as blank:
        Image.new("RGB", (620, 420), "white").save(blank, "PNG")
        assert parse_file("blank.png", blank.getvalue())["kind"] == "photo"
