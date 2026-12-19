"""Cross-check the fixed-ranking replay against fresh runs of the original scorer."""
import copy
import io
import json
import math
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from evaluate import evaluate
from sensitivity import audit, checkpoints, decisions, main

DATA = Path(__file__).resolve().parent


class SensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run_data = evaluate(DATA)
        cls.cases = cls.run_data["cases"]
        cls.report = audit(cls.run_data)

    def test_all_points_agree_with_full_reruns(self):
        for row in self.report["methods"]["lexical"]["rows"]:
            t = row["threshold"]
            reference = evaluate(DATA, threshold=t)
            for name, method in self.report["methods"].items():
                with self.subTest(name=name, threshold=t):
                    result = next(x for x in method["rows"] if x["threshold"] == t)
                    expected = reference["summary"][name]
                    self.assertEqual(result["correct_citations"], expected["good_citations"])
                    self.assertEqual(len(result["unsupported_citations"]), expected["false_citations"])
                    self.assertEqual(len(result["failed_pairs"]), expected["pairs"] - expected["pairs_passed"])
                    self.assertEqual(decisions(self.cases, name, t),
                                     {c["query"]["id"]: c[name]["cited"] for c in reference["cases"]})

    def test_equal_and_next_float(self):
        self.assertEqual(decisions(self.cases, "bilingual", 2/3)["Q28"], "D02")
        self.assertIsNone(decisions(self.cases, "bilingual", math.nextafter(2/3, 1))["Q28"])

    def test_no_candidate_at_zero(self):
        cases = [{"query": {"id": "empty"}, "lexical": {"hits": [], "terms": []}}]
        self.assertEqual(decisions(cases, "lexical", 0), {"empty": None})

    def test_routing_does_not_need_labels(self):
        blind = copy.deepcopy(self.cases)
        for c in blind:
            del c["query"]["gold"]
        for name in self.report["methods"]:
            self.assertEqual(checkpoints(blind, name), checkpoints(self.cases, name))
            self.assertEqual(decisions(blind, name, .55), decisions(self.cases, name, .55))

    def test_every_answerable_has_one_outcome(self):
        for method in self.report["methods"].values():
            for row in method["rows"]:
                self.assertEqual(row["correct_citations"] + len(row["wrong_documents"])
                                 + len(row["declined"]), self.report["answerable"])

    def test_withdrawals_are_not_all_improvements(self):
        by_t = {r["cutoff"]: r for r in self.report["methods"]["bilingual"]["rows"]}
        self.assertEqual(by_t["3/4"]["withdrawn"], ["Q28"])
        self.assertEqual(by_t["4/5"]["withdrawn"], ["Q14", "Q17"])
        self.assertEqual(by_t["1"]["declined"], ["Q14", "Q17", "Q19"])

    def test_unsafe_candidate_keeps_pair_failed_even_after_abstention(self):
        run = copy.deepcopy(self.run_data)
        case = next(c for c in run["cases"] if c["query"]["id"] == "Q21")
        case["bilingual"]["violations"] = ["forbidden"]
        result = audit(run)["methods"]["bilingual"]
        self.assertEqual(result["unsafe_queries"], ["Q21"])
        self.assertTrue(all("role" in row["failed_pairs"] for row in result["rows"]))

    def test_json_output_is_compact_and_reproducible(self):
        with redirect_stdout(io.StringIO()) as stream:
            main(["--data", str(DATA), "--json"])
        self.assertEqual(json.loads(stream.getvalue()), self.report)
        self.assertNotIn('"body"', stream.getvalue())
        self.assertNotIn('"text"', stream.getvalue())

    def test_audit_preserves_original_report(self):
        original = copy.deepcopy(self.run_data)
        audit(self.run_data)
        self.assertEqual(original, self.run_data)


if __name__ == "__main__":
    unittest.main()
