"""Independent, synthetic bilingual cases for the review CLI and release gate."""
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import review


SCOPE = dict(product="Example", role="reader", as_of="2024-02-29")
ARTICLE = dict(id="A", title="Alpha Beta", body="甲乙 丙丁", product="Example",
               roles=["reader"], start="2024-02-29", end="2024-03-01")


def questions():
    groups = {}
    for group, (prefix, count) in review.GROUPS.items():
        groups[group] = []
        for number in range(1, count + 1):
            key = f"{prefix}{number:02d}"
            groups[group].append(dict(SCOPE, id=key, en="Alpha Beta " + key,
                                      zh="甲乙 丙丁 " + key, gold=["A"], why="In scope."))
    return groups


def pair(group, before=("A", "A"), after=("A", "A"), gold=("A",)):
    return dict(group=group, gold=list(gold),
                base=dict(zip(("en", "zh"), before)),
                candidate=dict(zip(("en", "zh"), after)))


class ReviewScoring(unittest.TestCase):
    def test_all_bilingual_outcomes_including_alternative_sources(self):
        for gold in ([], ["A"], ["A", "B"]):
            valid = set(gold) if gold else {None}
            for a, b, c, d in product((None, "A", "B"), repeat=4):
                with self.subTest(gold=gold, values=(a, b, c, d)):
                    before = {a, b} <= valid
                    after = {c, d} <= valid
                    expected = dict(
                        before=before, after=after, fixed=after and not before,
                        regressed=(a in valid and c not in valid) or
                                  (b in valid and d not in valid),
                        wrong_citation=bool({c, d} - valid - {None}),
                        miss=bool(gold) and None in (c, d),
                    )
                    self.assertEqual(review.score(pair("known", (a, b), (c, d), gold)),
                                     expected)

    def test_denominators_are_separate_and_every_group_is_required(self):
        rows = [pair("known"), pair("known", (None, "A")), pair("unseen"),
                pair("challenge", after=("B", "B"))]
        stats = review.summary(rows)
        self.assertEqual((stats["known"]["pairs"], stats["known"]["before"],
                          stats["known"]["after"], stats["known"]["fixed"]), (2, 1, 2, 1))
        self.assertEqual(stats["challenge"]["wrong_citation"], 1)
        self.assertEqual(stats["unseen"]["wrong_citation"], 0)
        with self.assertRaises(ValueError):
            review.decide(rows[:-1])

    def test_unchanged_miss_is_distinct_from_an_unsupported_citation(self):
        rows = [pair("known"), pair("unseen"), pair("challenge", ("A", None), ("A", None))]
        self.assertEqual(review.summary(rows)["challenge"]["miss"], 1)
        self.assertEqual(review.decide(rows), "READY")
        rows[-1] = pair("challenge", ("A", "B"), ("A", "B"))
        self.assertEqual(review.decide(rows), "HOLD")

    def test_language_regression_blocks_even_if_pair_totals_improve(self):
        rows = [pair("known"), pair("challenge"), pair("unseen", (None, None)),
                pair("unseen", ("A", None), (None, "A"))]
        counts = review.summary(rows)["unseen"]
        self.assertGreater(counts["after"], counts["before"])
        self.assertEqual((counts["regressed"], counts["wrong_citation"]), (1, 0))
        self.assertEqual(review.decide(rows), "HOLD")


class ReviewEvidence(unittest.TestCase):
    def test_reject_incomplete_ids_duplicate_ids_and_repeated_pairs(self):
        batches = questions()
        first, second = batches["challenge"]
        for records in ([first], [first, first],
                        [first, dict(batches["known"][0], id=second["id"])]):
            with self.subTest(records=records), self.assertRaises(ValueError):
                review.validate(dict(batches, challenge=records), [ARTICLE])

    def test_reject_invalid_language_date_text_and_gold_shape(self):
        for key, value in (("en", "中文"), ("zh", "English"), ("why", "  "),
                           ("as_of", "2023-02-29"), ("gold", "A"), ("gold", ["A", "A"])):
            batch = questions()
            batch["challenge"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.validate(batch, [ARTICLE])

    def test_scope_includes_start_and_excludes_end(self):
        batch = questions()
        self.assertTrue(review.validate(batch, [ARTICLE]))
        for changes in (dict(as_of="2024-02-28"), dict(as_of=ARTICLE["end"]),
                        dict(product="Other"), dict(role="admin"), dict(gold=["unknown"])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                altered = questions()
                altered["challenge"][0].update(changes)
                review.validate(altered, [ARTICLE])

    def test_scope_isolation_includes_ranking_and_terms(self):
        docs = [ARTICLE, dict(ARTICLE, id="B", roles=["admin"])]
        for field, value in (("terms", ["unexpected"]), ("eligible", 2), ("cited", None),
                             ("hits", [dict(id="A", score=0.8)])):
            def engine(articles, scope):
                output = dict(terms=["alpha"], eligible=1, cited="A",
                              hits=[dict(id="A", score=0.9)])
                if len(articles) > 1:
                    output[field] = value
                return output

            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "influenced"):
                review.cite(engine, docs, SCOPE)

    def test_consistently_invalid_engines_are_also_rejected(self):
        docs = [ARTICLE, dict(ARTICLE, id="B"), dict(ARTICLE, id="C", roles=["admin"])]
        for ids, cited, count in [(["C"], "C", 2), (["A", "B"], "B", 2),
                                  (["A", "A"], "A", 2), ([], "A", 2), ([], None, 3)]:
            def engine(articles, scope):
                return dict(terms=[], eligible=count, hits=[dict(id=k) for k in ids], cited=cited)

            with self.subTest(ids=ids, cited=cited), self.assertRaises(ValueError):
                review.cite(engine, docs, SCOPE)


class ReviewCLI(unittest.TestCase):
    """Execute the actual entry point in a fresh directory with no saved snapshots."""

    def setUp(self):
        sandbox = TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.root = Path(sandbox.name)
        for name in ("review.py", "review.tmpl", "counterfactual.py", "candidate.py",
                     "evaluate.py", "search.py"):
            shutil.copyfile(review.HERE / name, self.root / name)

        self.batch = questions()
        queries, variants = [], []
        for i, q in enumerate(self.batch["known"]):
            left, right = ("zh", "en") if i % 2 else ("en", "zh")
            queries.append(dict(SCOPE, id=q["id"], text=q[left], gold=q["gold"]))
            variants.append(dict(source=q[left], variant=q[right]))
        self.write("queries", queries)
        self.write("variants", variants)
        self.write("documents", [ARTICLE])
        self.write("glosses", {"A": "Reading aid"})
        self.write("aliases", {"alpha": ["alpha", "甲乙"], "beta": ["beta", "丙丁"]})
        self.write("unseen", self.batch["unseen"])
        self.write("challenge", self.batch["challenge"])

    def write(self, name, value):
        (self.root / (name + ".json")).write_text(
            json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def hold(self):
        self.batch["challenge"][0]["gold"] = []
        self.write("challenge", self.batch["challenge"])

    def cli(self, *flags, status=0):
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", "review.py", *flags],
                              cwd=self.root, capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(proc.returncode, status, proc.stderr)
        if status == 2:
            self.assertEqual(proc.stdout, "")
            self.assertTrue(proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            return proc.stderr
        self.assertEqual(proc.stderr, "")
        report = json.loads(proc.stdout)
        self.assertEqual(set(report), {"decision", "summary"})
        return report

    def test_gate_status_and_standard_output(self):
        ready = self.cli("--gate")
        self.assertEqual(ready["decision"], "READY")
        for name, (_, n) in review.GROUPS.items():
            self.assertEqual(ready["summary"][name]["after"], n)
        self.hold()
        hold = self.cli()
        self.assertEqual(hold["decision"], "HOLD")
        self.assertEqual(hold["summary"]["challenge"]["wrong_citation"], 1)
        self.assertEqual(self.cli("--gate", status=1), hold)

    def test_export_round_trip_script_boundary_and_evidence_queue(self):
        marker = "原文 </script> <sample> & café"
        self.write("glosses", {"A": marker})
        self.hold()
        summary = self.cli("--out", "new/review")
        folder = self.root / "new" / "review"
        self.assertEqual({p.name for p in folder.iterdir()},
                         {"review.html", "review.json", "DECISION.md"})
        data = json.loads((folder / "review.json").read_text(encoding="utf-8"))
        self.assertEqual(data["summary"], summary["summary"])
        self.assertEqual(data["docs"]["A"]["english"], marker)
        self.assertEqual(data["rows"][1]["en"], self.batch["known"][1]["en"])
        self.assertEqual(data["rows"][1]["zh"], self.batch["known"][1]["zh"])
        page = (folder / "review.html").read_text(encoding="utf-8")
        before, after = (self.root / "review.tmpl").read_text(encoding="utf-8").split("__REVIEW__")
        self.assertTrue(page.startswith(before) and page.endswith(after))
        embedded = page[len(before):len(page)-len(after)]
        self.assertNotIn("<", embedded)
        self.assertEqual(json.loads(embedded), data)
        note = (folder / "DECISION.md").read_text(encoding="utf-8")
        self.assertIn(review.LINK + "#X01", note)
        self.assertNotIn(review.LINK + "#X02", note)

    def test_check_accepts_reproducible_hold_and_never_repairs_drift(self):
        self.hold()
        report = self.cli("--out", "fresh")
        for source in (self.root / "fresh").iterdir():
            shutil.copyfile(source, self.root / source.name)
        self.assertEqual(self.cli("--check"), report)
        for name in ("review.html", "review.json", "DECISION.md"):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                self.assertIn(name, self.cli("--check", status=2))
                self.assertEqual(path.read_bytes(), original + b" ")
                path.write_bytes(original)

    def test_existing_output_directory_is_untouched(self):
        path = self.root / "existing"
        path.mkdir()
        (path / "review.json").write_bytes(b"keep")
        self.cli("--out", "existing", status=2)
        self.assertEqual(list(path.iterdir()), [path / "review.json"])
        self.assertEqual((path / "review.json").read_bytes(), b"keep")

    def test_invalid_or_duplicate_glosses_fail_before_output(self):
        for raw in ('{}', '{"A":"  "}', '{"A":"one","A":"two"}', '{"A":'):
            with self.subTest(raw=raw):
                (self.root / "glosses.json").write_text(raw, encoding="utf-8")
                self.cli("--out", "bad", status=2)
                self.assertFalse((self.root / "bad").exists())

    def test_conflicting_flags_never_generate_files(self):
        self.cli("--gate", "--check", status=2)
        self.cli("--check", "--out", "bad", status=2)
        self.assertFalse((self.root / "bad").exists())

    def test_missing_snapshot_or_invalid_template_returns_input_error(self):
        self.cli("--check", status=2)
        for content in ("no token", "__REVIEW__ __REVIEW__"):
            with self.subTest(content=content):
                (self.root / "review.tmpl").write_text(content, encoding="utf-8")
                self.cli("--out", "bad", status=2)
                self.assertFalse((self.root / "bad").exists())


if __name__ == "__main__":
    unittest.main()
