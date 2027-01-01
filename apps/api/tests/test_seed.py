"""Regression checks for the isolated fictional case, without storage or imports."""

import json
import random
import unittest
from datetime import date, datetime, timedelta
from statistics import correlation

from app.seed import build_seed


class SeedTests(unittest.TestCase):
    def setUp(self):
        self.today = "2026-12-31"
        self.seed = build_seed(self.today)
        self.by_date = {row["date"]: row for row in self.seed["rows"]}

    def test_reproducible_fresh_json_without_global_randomness(self):
        state = random.getstate()
        another = build_seed(self.today)
        self.assertEqual(random.getstate(), state)
        self.assertEqual(self.seed, another)
        self.assertEqual(set(self.seed), {"rows", "records", "notes", "checkpoints"})
        wire = json.dumps(self.seed, ensure_ascii=False, allow_nan=False)
        self.assertEqual(json.loads(wire), self.seed)
        another["rows"][0]["sources"].clear()
        another["records"][1]["evidenceAtTime"].clear()
        self.assertEqual(self.seed, build_seed(self.today))
        self.assertTrue(another["records"][2]["evidenceAtTime"])

    def test_contiguous_calendar_and_anchored_history(self):
        for today in (self.today, "2024-03-01", "2026-01-01"):
            with self.subTest(today=today):
                data = build_seed(today)
                end = date.fromisoformat(today)
                days = [(end - timedelta(days=age)).isoformat() for age in reversed(range(180))]
                self.assertEqual([r["date"] for r in data["rows"]], days)
                for name in ("notes", "records", "checkpoints"):
                    dates = [r["date"] for r in data[name]]
                    self.assertEqual(dates, sorted(dates))
                    self.assertTrue(set(dates).issubset(days))
                    self.assertTrue(all(r["regionId"] == "left_shoulder" for r in data[name]))
                for visit in data["records"]:
                    stamp = datetime.fromisoformat(visit["timestamp"])
                    self.assertIsNotNone(stamp.tzinfo)
                    self.assertLessEqual(visit["date"], stamp.date().isoformat())
                    self.assertLess(stamp.date(), end)

    def test_invalid_or_unsupported_anchor_date(self):
        for today in (None, "", "20260201", "2026-02-29", "2026-W01-5", "0001-01-01"):
            with self.subTest(today=today), self.assertRaises(ValueError):
                build_seed(today)

    def test_daily_fields_and_explicit_missingness(self):
        limits = {
            "hr": (1, 400), "hrv": (0, 5000), "sleep": (0, 24), "breathing": (0.01, 200),
            "stress": (0, 10), "pain": (0, 10), "mood": (0, 10), "steps": (0, 1_000_000),
        }
        rows = self.seed["rows"]
        for row in rows:
            present = row.keys() & limits.keys()
            self.assertIn("模拟", row["source"])
            self.assertEqual(set(row["sources"]), present)
            self.assertEqual(row["sampleCounts"], {k: 1 for k in present})
            self.assertEqual(row.get("hrvType"), "RMSSD" if "hrv" in present else None)
            self.assertEqual(row.get("hrType"), "heartRate" if "hr" in present else None)
            if "steps" in present:
                self.assertIs(type(row["steps"]), int)
            for key in present:
                low, high = limits[key]
                self.assertIn(type(row[key]), (int, float))
                self.assertTrue(low <= row[key] <= high)
                self.assertIn("模拟", row["sources"][key])
                self.assertEqual("自述" in row["sources"][key], key in ("stress", "pain", "mood"))
        for key in limits:
            self.assertIn(sum(key not in r for r in rows), range(1, 11))
            self.assertTrue(all(key in r for r in rows[-14:]))

    def test_one_day_associations_have_noise_and_counterexamples(self):
        for x, y, expected in (("sleep", "pain", 173), ("sleep", "stress", 173),
                               ("stress", "sleep", 171)):
            with self.subTest(x=x, y=y):
                pairs = []
                for day, row in self.by_date.items():
                    tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
                    following = self.by_date.get(tomorrow, {})
                    if x in row and y in following:
                        pairs.append((row[x], following[y]))
                self.assertEqual(len(pairs), expected)
                self.assertTrue(-0.75 < correlation(*zip(*pairs)) < -0.35)
        rows = self.seed["rows"]
        for age, sleep, pain in ((142, 5.8, 2.4), (78, 7.4, 5.6)):
            self.assertEqual(rows[-2 - age]["sleep"], sleep)
            self.assertEqual(rows[-1 - age]["pain"], pain)

    def test_three_memories_and_current_narrative(self):
        notes = self.seed["notes"]
        self.assertTrue(all("模拟自述" in note["text"] for note in notes))
        self.assertEqual(notes[-1]["date"], self.today)
        self.assertIn("白天开会时我挺平静，深夜左肩却又发紧了", notes[-1]["text"])
        points = self.seed["checkpoints"]
        self.assertEqual([c["persona"] for c in points], [True, False, True])
        self.assertTrue(all("模拟" in c["title"] for c in points))
        self.assertTrue(all(c["date"] in {n["date"] for n in notes} for c in points))
        ages = [(date.fromisoformat(self.today) - date.fromisoformat(c["date"])).days for c in points]
        self.assertEqual(ages, [154, 82, 2])
        self.assertEqual([self.by_date[c["date"]]["stress"] for c in points], [3.6] * 3)
        self.assertEqual([self.by_date[c["date"]]["pain"] for c in points], [3.3, 6.3, 1.9])

    def test_two_institutions_three_visits_and_one_reviewed_correction(self):
        records = self.seed["records"]
        self.assertEqual(len({r["id"] for r in records}), 4)
        self.assertEqual(len({r["rootId"] for r in records}), 3)
        self.assertEqual(len({r["institution"] for r in records}), 2)
        self.assertEqual([r["symptomScore"] for r in records], [3, 5, 5, 4])
        for record in records:
            self.assertIn("模拟", record["source"])
            self.assertIn("模拟", record["institution"])
            self.assertIn("左肩疼痛自评", " ".join(record["evidenceAtTime"]))
            self.assertNotEqual(record["symptomScore"], self.by_date[record["date"]]["pain"])
        _, first, revision, latest = records
        for key in ("rootId", "date", "institution", "evidenceAtTime"):
            self.assertEqual(first[key], revision[key])
        self.assertEqual([first["version"], revision["version"]], [1, 2])
        self.assertLess(first["timestamp"], revision["timestamp"])
        self.assertNotEqual(first["diagnosis"], revision["diagnosis"])
        self.assertEqual(first["longitudinalStatus"], "diverging_needs_review")
        self.assertEqual(revision["longitudinalStatus"], "resolved")
        self.assertEqual(latest["longitudinalStatus"], "diverging_needs_review")
