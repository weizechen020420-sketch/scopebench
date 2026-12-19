"""Regression checks for one-field probes and their offline report."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import counterfactual as cf


class CounterfactualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = cf.audit()
        cls.rows = cls.report["cases"]
        cls.docs, cls.queries, _ = cf.load(cf.HERE)

    def row(self, qid, axis, value=None):
        matches = [r for r in self.rows if r["id"] == qid and r["axis"] == axis
                   and (value is None or r["value"] == value)]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def test_every_probe_changes_one_input_and_has_no_gold_in_request(self):
        self.assertEqual(len(self.rows), 180)
        for row in self.rows:
            self.assertEqual(set(row["before"]), set(cf.FIELDS))
            self.assertNotEqual(row["before"][row["field"]], row["value"])

    def test_denominators_and_isolation(self):
        for engine, passed, new in (("bilingual", 63, 7), ("lexical", 36, 14)):
            summary = self.report["summary"][engine]
            self.assertEqual(summary["labeled"], 72)
            self.assertEqual(summary["passed"], passed)
            self.assertEqual(summary["newly_wrong"], new)
            self.assertEqual(summary["isolation_failures"], 0)
            self.assertEqual(sum(r[engine]["pair_ok"] is None for r in self.rows), 108)

    def test_date_boundaries(self):
        for qid, day, ref, change in (
                ("Q01", "2026-04-01", "Q02", "switch"),
                ("Q02", "2026-03-31", "Q01", "switch"),
                ("Q06", "2026-05-01", "Q24", "abstain"),
                ("Q23", "2026-06-01", "Q05", "restore")):
            row = self.row(qid, "day", day)
            self.assertEqual((row["reference"], row["expected"]), (ref, change))
            self.assertTrue(row["bilingual"]["pair_ok"])

    def test_role_and_product_both_directions(self):
        for qid, ref, axis in (("Q03", "Q21", "role"), ("Q04", "Q22", "product")):
            self.assertEqual(self.row(qid, axis)["target"], [])
            self.assertEqual(self.row(ref, axis)["expected"], "restore")
            self.assertEqual(self.row(ref, axis)["reference"], qid)

    def test_observation_does_not_assume_wrong_product_means_abstain(self):
        row = self.row("Q01", "product")
        self.assertEqual(row["expected"], "observe")
        self.assertIsNone(row["target"])
        self.assertIsNone(row["bilingual"]["target_correct"])
        self.assertIsNone(row["bilingual"]["pair_ok"])

    def test_no_eligible_document_requires_abstention(self):
        q = self.queries[0]
        self.assertEqual(cf.expected(q, q, {}, "role", 0), ([], "empty"))

    def test_same_wrong_answer_is_not_a_pass(self):
        unchanged = self.row("Q28", "spacing")["bilingual"]
        self.assertFalse(unchanged["changed"])
        self.assertFalse(unchanged["original_correct"])
        self.assertFalse(unchanged["pair_ok"])

    def test_translation_failure_breakdown(self):
        errors = [r["bilingual"]["after"]["cited"] for r in self.rows
                  if r["axis"] == "translation" and r["bilingual"]["original_correct"]
                  and r["bilingual"]["target_correct"] is False]
        self.assertCountEqual(errors, [None] * 6 + ["D04"])
        run = self.row("Q12", "translation")["bilingual"]
        self.assertEqual((run["before"]["cited"], run["after"]["cited"]), ("D12", "D04"))

    def test_reference_sets_can_overlap(self):
        self.assertEqual(cf.relation(["A", "B"], ["B", "C"]), "overlap")
        self.assertEqual(cf.relation(["A", "B"], ["B", "A"]), "keep")

    def test_dates_cannot_overflow(self):
        for day in ("0001-01-01", "9999-12-31"):
            q = dict(self.queries[0], as_of=day)
            rows = cf.probes(q, {"role": [], "product": []}, {})
            self.assertEqual([r[0] for r in rows], ["day", "spacing"])

    def test_contradictory_references_are_rejected(self):
        q = self.queries[0]
        other = dict(q, id="other", gold=[])
        with self.assertRaises(ValueError):
            cf.reference_index([q, other])
        with self.assertRaises(ValueError):
            cf.expected(q, q, cf.reference_index([other]), "translation", 1)

    def test_optional_variants_and_validation(self):
        with TemporaryDirectory() as folder:
            self.assertEqual(cf.translations(folder, self.queries), {})
            row = {"source": self.queries[0]["text"], "variant": "如何导出日志？"}
            for rows in ([row, row], [dict(row, source="unknown")], [{}], [dict(row, variant=row["source"])]):
                (Path(folder) / "variants.json").write_text(json.dumps(rows), encoding="utf-8")
                with self.assertRaises(ValueError):
                    cf.translations(folder, self.queries)

    def test_detect_score_contamination_and_unreturned_citation(self):
        q = self.queries[0]
        index = {d["id"]: d for d in self.docs}
        base = dict(eligible=1, terms=[], hits=[dict(id="D01", score=2)], cited="unknown")
        isolated = dict(base, hits=[dict(id="D01", score=1)])
        with patch.object(cf, "search", side_effect=[base, isolated]):
            result = cf.inspect(self.docs, index, q, None, 3, .55)
        self.assertEqual(result["differs"], ["hits"])
        self.assertEqual(result["leaks"], ["unknown"])

    def test_cli_status_json_and_invalid_settings(self):
        output = StringIO()
        with patch.object(cf, "audit", return_value=self.report), redirect_stdout(output):
            self.assertEqual(cf.main(["--strict", "--json"]), 1)
        self.assertEqual(json.loads(output.getvalue()), self.report)
        with redirect_stderr(StringIO()):
            for options in (["-k", "0"], ["--threshold", "nan"], ["--threshold", "1.1"]):
                self.assertEqual(cf.main(options), 2)

    def test_html_reproduces_and_escapes_script_boundary(self):
        self.assertEqual(cf.render(self.report) + "\n", (cf.HERE / "counterfactual.html").read_text(encoding="utf-8"))
        self.assertNotIn("</script><img", cf.render({"query": "</script><img src=x>"}))


if __name__ == "__main__":
    unittest.main()
