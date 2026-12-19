"""Development checks only. The candidate never opens query or label files."""
import copy
import json
from pathlib import Path
import unittest

import candidate
import search


ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def article(key, title, body="", **changes):
    doc = dict(id=key, title=title, body=body, product="Example", roles=["reader"],
               start="2020-01-01", end=None)
    doc.update(changes)
    return doc


def request(text):
    return dict(product="Example", role="reader", as_of="2025-01-01", text=text)


class CandidateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.glossary = read("aliases.json")

    def lookup(self, docs, text, **options):
        return candidate.lookup(docs, request(text), self.glossary, **options)

    def test_original_development_examples_and_translations(self):
        docs = read("documents.json")
        translations = {r["source"]: r["variant"] for r in read("variants.json")}
        for question in read("queries.json"):
            for text in (question["text"], translations[question["text"]]):
                with self.subTest(text=text, role=question["role"], date=question["as_of"]):
                    scope = {k: question[k] for k in ("product", "as_of", "role")}
                    result = candidate.lookup(docs, dict(scope, text=text), self.glossary)
                    self.assertIn(result["cited"], question["gold"] or [None])

    def test_scope_and_keys_preserved(self):
        docs = [
            article("visible", "Sync", start="2025-01-01"),
            article("past", "Sync", end="2025-01-01"),
            article("pending", "Sync", start="2025-01-02"),
            article("private", "Sync", roles=["admin"]),
            article("elsewhere", "Sync", product="Other"),
        ]
        scope = request("Sync")
        old = search.search(docs, scope, search.Tokenizer(self.glossary))
        result = self.lookup(docs, "Sync")
        self.assertEqual(set(result), set(old))
        self.assertEqual(set(result["hits"][0]), set(old["hits"][0]))
        self.assertEqual(result["excluded"], old["excluded"])
        self.assertEqual(result["eligible"], 1)
        self.assertEqual(result["cited"], "visible")
        self.assertEqual(result["hits"], self.lookup(docs[:1], "Sync")["hits"])

    def test_title_boost_before_top_k_cutoff(self):
        docs = [article("a", "News", "sync sync"), article("b", "Sync", "other text")]
        result = self.lookup(docs, "同步", k=1)
        self.assertEqual(result["cited"], "b")
        self.assertEqual(len(result["hits"]), 1)
        self.assertEqual(result["hits"][0]["matched"], ["@sync"])

    def test_query_uses_composable_concepts(self):
        docs = [article("sync", "Scheduled sync", "Change its settings")]
        result = self.lookup(docs, "请问如何修改定时同步设置？")
        self.assertEqual(result["cited"], "sync")
        self.assertEqual(result["hits"][0]["coverage"], 1.0)

    def test_explicit_format_is_required_even_at_zero_threshold(self):
        docs = [article("manual", "Download report", "Choose JSONL or CSV")]
        for fmt in ("JSON", "ＸＬＳＸ", ".odt"):
            result = self.lookup(docs, f"下载报告 {fmt}", threshold=0)
            self.assertTrue(result["hits"])
            self.assertIsNone(result["cited"])
            self.assertEqual(candidate.reason(result, 0), "missing_format")
        for fmt in ("JSON Lines", "ＣＳＶ", "jsonl"):
            self.assertEqual(self.lookup(docs, f"下载报告 {fmt}")["cited"], "manual")

    def test_explicit_extension_does_not_leak_between_requests(self):
        docs = [article("manual", "Download report", "ODT is available")]
        first = self.lookup(docs, "download .odt")
        second = self.lookup(docs, "download odt")
        self.assertEqual(first["cited"], "manual")
        self.assertIn("@format_odt", first["terms"])
        self.assertNotIn("@format_odt", second["terms"])

    def test_formats_cannot_be_borrowed_from_another_article(self):
        docs = [article("one", "Download report", "CSV"),
                article("two", "Archive", "PDF")]
        result = self.lookup(docs, "download report csv pdf")
        self.assertIsNone(result["cited"])
        self.assertEqual(candidate.reason(result), "missing_format")

    def test_unsupported_action_rejects_broad_topic_match(self):
        docs = [article("one", "Device history")]
        result = self.lookup(docs, "Device history retention")
        self.assertGreater(result["hits"][0]["coverage"], 0.55)
        self.assertIsNone(result["cited"])
        self.assertEqual(candidate.reason(result), "missing_concept")

    def test_threshold_is_inclusive_and_has_a_reason(self):
        docs = [article("one", "Archive")]
        self.assertEqual(self.lookup(docs, "archive file", threshold=0.5)["cited"], "one")
        rejected = self.lookup(docs, "archive file")
        self.assertEqual(candidate.reason(rejected), "low_coverage")
        self.assertIsNone(rejected["cited"])

    def test_empty_or_unmatched_queries(self):
        docs = [article("one", "Device")]
        for text, reason in (("", "empty_query"), ("请问如何", "empty_query"),
                             ("devicesXYZ", "no_match")):
            result = self.lookup(docs, text)
            self.assertIsNone(result["cited"])
            self.assertEqual(candidate.reason(result), reason)
        self.assertEqual(self.lookup(docs, "device", k=0)["hits"], [])
        self.assertIsNone(self.lookup(docs, "device", k=0)["cited"])

    def test_tie_break_and_input_immutability(self):
        docs = [article("z", "Device"), article("a", "Device")]
        glossary = {"custom": ["DEVICE", "终端"]}
        scope = request("终端")
        before = copy.deepcopy((docs, glossary, scope))
        first = candidate.lookup(docs, scope, glossary)
        second = candidate.lookup(reversed(docs), scope, glossary)
        self.assertEqual(first, second)
        self.assertEqual(first["terms"], ["@custom"])
        self.assertEqual(first["cited"], "a")
        self.assertEqual((docs, glossary, scope), before)

    def test_invalid_options(self):
        for options in ({"k": -1}, {"k": True}, {"threshold": -1},
                        {"threshold": 1.1}, {"threshold": float("nan")}):
            with self.assertRaises(ValueError):
                self.lookup([], "", **options)


if __name__ == "__main__":
    unittest.main()
