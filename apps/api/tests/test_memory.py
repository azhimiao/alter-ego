"""Offline journal search, including the historical information boundary."""

import json
import math
import unittest
from copy import deepcopy
from datetime import date, timedelta

from app.agents.memory import retrieve


def event(key, text, region="", day="2024-02-29", **fields):
    return dict(id=key, text=text, regionId=region, date=day, kind="note", **fields)


def ids(results):
    return [item["id"] for item in results]


class MemoryTests(unittest.TestCase):
    def test_archive_day_is_inclusive_and_future_cannot_change_scores(self):
        history = [event("a", "夜里醒来，左肩发紧。"), event("b", "咖啡", day="2023-12-30")]
        later = [
            event("c", "夜醒" * 500, day="2024-03-01"),
            event("d", "夜醒", timestamp="2024-03-01T08:30:00+08:00"),
            event("e", "夜醒", day="2024-02-30"),
        ]
        expected = retrieve("半夜醒来", history)
        self.assertEqual(ids(expected), ["a"])
        self.assertEqual(retrieve("半夜醒来", later + history, before="2024-02-29"), expected)
        self.assertEqual(retrieve("夜醒", history, before="2024-02-28"), [])
        self.assertEqual(retrieve("夜醒", history, before="2024-03-01"), expected)

    def test_invalid_dates_never_open_the_archive(self):
        for bad in ("", "20240229", "2024-W09-4", "2023-02-29", "2024-02-29T00:00:00", "明天"):
            with self.subTest(day=bad):
                self.assertEqual(retrieve("开会", [event("x", "开会")], before=bad), [])
                self.assertEqual(retrieve("开会", [event("x", "开会", day=bad)]), [])
        self.assertEqual(retrieve("开会", [{}, None, event("x", None)]), [])

    def test_demo_style_compound_query_requires_more_than_the_body_tag(self):
        archive = [
            event("a", "模拟自述 · 散会整理笔记时，左肩有点紧。", "left_shoulder"),
            event("b", "周会结束后天气转晴。", "left_shoulder"),
            event("c", "没开会，左肩却紧得分心。", "left_shoulder"),
            event("d", "左肩发紧，晚上散步。", "left_shoulder"),
        ]
        result = retrieve("以前开会的时候左肩也会发紧吗？", archive)
        self.assertEqual(ids(result), ["a"])
        self.assertEqual(result[0]["matches"], ["左肩", "散会", "紧"])
        self.assertEqual(ids(retrieve("没有开会，肩膀紧绷", archive)), ["c"])
        self.assertEqual(retrieve("咖啡", archive, regions=["left_shoulder"]), [])

    def test_negation_polarity_and_scope(self):
        archive = [
            event("a", "左肩没有明显的疼痛，右肩疼。"),
            event("b", "没有开会，左肩酸痛。"),
            event("c", "左肩没有发紧，只是有点疼。"),
            event("d", "左肩没什么不舒服。"),
            event("e", "没睡好，左肩不舒服。"),
            event("f", "紧急通知，抓紧时间，心里很紧张。"),
        ]
        self.assertCountEqual(ids(retrieve("左肩疼", archive)), ["b", "c"])
        self.assertEqual(ids(retrieve("左肩不痛", archive)), ["a"])
        self.assertEqual(ids(retrieve("右肩有疼痛吗", archive)), ["a"])
        self.assertEqual(ids(retrieve("左肩不适", archive)), ["e"])
        self.assertEqual(ids(retrieve("睡不好", archive)), ["e"])
        self.assertEqual(retrieve("发紧", archive), [])
        self.assertEqual(retrieve("开会", archive), [])

    def test_side_alias_and_region_only_search(self):
        archive = [
            event("a", "跑步", "shoulder_l"), event("b", "跑步", "left_trapezius"),
            event("c", "跑步，肩膀紧", "right_shoulder"),
            event("d", "跑步", "trapezius_r"), event("e", "跑步", "stomach"),
            event("f", "跑步"),
        ]
        hits = retrieve("跑步", archive, regions=["left_shoulder"])
        self.assertEqual(ids(hits), ["a", "b"])
        self.assertGreater(hits[0]["score"], hits[1]["score"])
        self.assertIn("相近部位·左斜方肌", hits[1]["matches"])
        self.assertEqual(ids(retrieve("左边的肩膀", archive)), ["a", "b"])
        self.assertEqual(ids(retrieve("", archive, regions=["stomach"])), ["e"])

    def test_missing_context_is_not_a_denial(self):
        archive = [
            event("a", "今天喝了咖啡，胃部有点疼。"),
            event("b", "没有喝咖啡，但是胃疼。"),
            event("c", "饭后胃疼。"),
            event("d", "今天喝了咖啡，胃不再有明显的疼痛。"),
        ]
        self.assertEqual(ids(retrieve("喝咖啡，胃痛", archive)), ["a"])
        self.assertEqual(ids(retrieve("没喝咖啡，胃痛", archive)), ["b"])
        self.assertEqual(ids(retrieve("胃不疼", archive)), ["d"])

    def test_unseen_chinese_terms_and_latin_normalization(self):
        archive = [event("a", "昨天去逛了青桐书市，顺便看了HRV。"), event("b", "参加了读书会")]
        self.assertEqual(retrieve("青桐书市", archive)[0]["matches"], ["青桐书市"])
        self.assertEqual(retrieve("ｈｒｖ", archive)[0]["matches"], ["HRV"])
        self.assertEqual(retrieve("HR", archive), [])
        self.assertEqual(retrieve("青桐", [event("a", "青，桐")]), [])

    def test_bm25_and_stable_tie_breaks(self):
        archive = [event("b", "咖啡"), event("a", "咖啡"), event("c", "咖啡", day="2023-01-01"),
                   event("d", "茶水")]
        hits = retrieve("咖啡", archive)
        self.assertEqual(hits, retrieve("咖啡", list(reversed(archive))))
        self.assertEqual(ids(hits), ["a", "b", "c"])
        self.assertAlmostEqual(hits[0]["score"], math.log1p(1.5 / 3.5))
        self.assertEqual(retrieve("咖啡", archive, limit=1), hits[:1])

    def test_abstention_without_evidence(self):
        archive = [event("a", "今天有点不适。"), event("b", "模拟自述 · 最近很紧张。")]
        for query in ("", "   ", "嗯", "今天有点", "最近有没有类似的情况？", "花展"):
            self.assertEqual(retrieve(query, archive), [])
        self.assertEqual(retrieve("紧张", archive, limit=0), [])
        self.assertEqual(retrieve("紧张", archive, limit=-1), [])

    def test_thousand_days_original_fields_json_and_no_mutation(self):
        start = date(2020, 1, 1)
        archive = [
            event(str(i), "每周开会后左肩发紧。", "left_shoulder",
                  (start + timedelta(days=i)).isoformat(), source="个人记录")
            for i in range(1000)
        ]
        snapshot = deepcopy(archive)
        result = retrieve("周会，左肩紧绷", archive)
        self.assertEqual(ids(result), ["999", "998", "997", "996", "995"])
        self.assertEqual(archive, snapshot)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        for hit in result:
            self.assertEqual({**archive[int(hit["id"])], "score": hit["score"],
                              "matches": hit["matches"]}, hit)
            self.assertGreater(hit["score"], 0)


if __name__ == "__main__":
    unittest.main()
