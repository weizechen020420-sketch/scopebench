import io
import json
import math
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from scopebench import main
from evaluate import (assess, evaluate, load, metrics, pair_groups,
                                 unique_keys, validate_date, violations)
from report import render
from search import Tokenizer, exclusion, search

DATA = Path(__file__).resolve().parent


class TokenTests(unittest.TestCase):
    def test_unicode_and_bigrams(self):
        self.assertEqual(Tokenizer()("ＡＢＣ 传感器"), ["abc", "传感", "感器"])

    def test_longest_alias(self):
        tok = Tokenizer({"week": ["weekly"], "digest": ["weekly digest", "周报"]})
        self.assertEqual(tok("Weekly digest 周报"), ["@digest", "@digest"])

    def test_whole_ascii_word(self):
        self.assertEqual(Tokenizer({"day": ["day"]})("day today"), ["@day", "today"])

    def test_punctuation_in_alias(self):
        self.assertEqual(Tokenizer({"pp": ["c++"]})("C++"), ["@pp"])

    def test_normalized_collision(self):
        with self.assertRaises(ValueError):
            Tokenizer({"one": ["logs"], "two": ["ＬＯＧＳ"]})

    def test_empty_alias(self):
        with self.assertRaises(ValueError):
            Tokenizer({"foo": [" "]})


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.docs, self.queries, aliases = load(DATA)
        self.tok = Tokenizer(aliases)
        self.q = self.queries[1]

    def test_effective_date_rollover(self):
        for q in self.queries[:2]:
            result = search(self.docs, q, self.tok)
            self.assertEqual(result["cited"], q["gold"][0])
            self.assertEqual(result["excluded"].get("expired", 0), int(q["id"] == "Q02"))

    def test_no_future_version(self):
        self.assertEqual(exclusion(self.docs[1], self.queries[0]), "future")

    def test_wrong_product(self):
        self.assertEqual(exclusion(self.docs[-1], self.q), "product")

    def test_default_deny(self):
        result = search(self.docs, dict(self.q, role="unknown"), self.tok)
        self.assertEqual(result["eligible"], 0)
        self.assertIsNone(result["cited"])

    def test_hidden_text_cannot_influence_scores(self):
        first = search(self.docs, self.q, self.tok)
        self.docs[2]["body"] = "export logs " * 200
        self.assertEqual(first, search(self.docs, self.q, self.tok))

    def test_empty_text_never_cited(self):
        result = search(self.docs, dict(self.q, text="?!"), self.tok, threshold=0)
        self.assertEqual(result["hits"], [])
        self.assertIsNone(result["cited"])

    def test_exact_bm25_and_tie_order(self):
        docs = [dict(self.docs[1], id=name, title="alpha", body="beta") for name in ("Z", "A")]
        result = search(docs, dict(self.q, text="alpha alpha"), Tokenizer(), k=1)
        self.assertEqual([h["id"] for h in result["hits"]], ["A"])
        self.assertAlmostEqual(result["hits"][0]["score"], math.log(1.2))

    def test_threshold_inclusive(self):
        q = self.queries[27]
        self.assertEqual(search(self.docs, q, self.tok, threshold=2/3)["cited"], "D02")
        self.assertIsNone(search(self.docs, q, self.tok, threshold=.67)["cited"])

    def test_audit_both_hits_and_citation(self):
        row = {"hits": [{"id": "D02"}, {"id": "D01"}, {"id": "L02"}], "cited": "D03"}
        index = {d["id"]: d for d in self.docs}
        self.assertEqual(violations(row, self.q, index), ["D01", "D03", "L02"])


class ExperimentTests(unittest.TestCase):
    def test_default_benchmark(self):
        run = evaluate(DATA)
        a, b = run["summary"].values()
        self.assertEqual((a["hits"], b["hits"]), (11, 20))
        self.assertEqual((a["false_citations"], b["false_citations"]), (0, 1))
        self.assertEqual((a["pairs_passed"], b["pairs_passed"]), (3, 6))
        self.assertEqual(a["leaked_ids"] + b["leaked_ids"], 0)
        self.assertEqual([c["query"]["id"] for c in run["cases"]
                          if c["change"] == "regressed"], ["Q28"])

    def test_multiple_acceptable_references(self):
        result = assess({"cited": "X", "hits": [{"id": "X"}, {"id": "Y"}]}, ["Y", "Z"])
        self.assertFalse(result["correct"])
        self.assertEqual(result["rank"], 2)
        self.assertEqual(metrics([result], [{"gold": ["Y", "Z"]}])["mrr"], .5)

    def test_no_positives(self):
        row = metrics([{"correct": True}], [{"gold": []}])
        self.assertIsNone(row["mrr"])

    def test_bad_date(self):
        for value in ("2026-02-29", "20260301", "2026-03-01T00:00", 1):
            with self.assertRaises(ValueError):
                validate_date(value)

    def test_bad_arguments(self):
        for k, threshold in [(0, .2), (1, 1.2), (1, float("nan"))]:
            with self.assertRaises(ValueError):
                evaluate(DATA, k, threshold)

    def test_pairs_must_change_only_one_dimension(self):
        _, cases, _ = load(DATA)
        cases[0]["role"] = "owner"
        with self.assertRaises(ValueError):
            pair_groups(cases)
        with self.assertRaises(ValueError):
            pair_groups(cases[:1])

    def test_duplicate_json_key(self):
        with self.assertRaises(ValueError):
            json.loads('{"q":1,"q":2}', object_pairs_hook=unique_keys)

    def test_invalid_gold_and_duplicate_docs(self):
        docs, queries, aliases = load(DATA)
        with tempfile.TemporaryDirectory() as folder:
            for name, value in (("documents", docs), ("aliases", aliases),
                                ("queries", [dict(queries[0], gold=["D03"])])):
                Path(folder, name + ".json").write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "out-of-scope"):
                load(folder)
            Path(folder, "documents.json").write_text(json.dumps(docs + docs), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Duplicate id"):
                load(folder)

    def test_escaped_html(self):
        data = evaluate(DATA)
        data["cases"][0]["query"]["text"] = "<script>alert(1)</script>"
        html = render(data)
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertEqual(html.count("<details "), 30)


class CliTests(unittest.TestCase):
    def test_query_redacts_forbidden_matches(self):
        with redirect_stdout(io.StringIO()) as out:
            status = main(["--data", str(DATA), "--query", "transfer workspace", "--product",
                           "Drift", "--role", "viewer", "--as-of", "2026-06-01"])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out.getvalue()), {"citation": None})

    def test_strict_and_repeatability(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            args = ["--data", str(DATA), "--out", folder]
            self.assertEqual(main(args), 0)
            before = Path(folder, "results.json").read_bytes()
            self.assertEqual(main(args + ["--strict"]), 1)
            self.assertEqual(before, Path(folder, "results.json").read_bytes())
            self.assertTrue(Path(folder, "index.html").is_file())
            self.assertEqual(main(args + ["--strict", "--threshold", ".75"]), 0)

    def test_missing_input(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--data", folder]), 2)


if __name__ == "__main__":
    unittest.main()
