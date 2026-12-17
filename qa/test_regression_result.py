#!/usr/bin/env python3
"""Test the exact result parser invoked by the PowerShell runner."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qa.regression_result import evaluate

HEAD = "a" * 40
BASE = "http://127.0.0.1:8820"
SEO = """== PHASE5C_EXPECTED_WARN（新工具 SEO，非破壞）
  sitemap expected
== PHASE5C_REAL_FAIL
  無
EXPECTED_NEW_PATHS []
PHASE5C_SITEMAP_STATUS warn
PHASE5C_RESULT PASS"""


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.log = self.root / "suite.log"
        self.result = self.root / "result.json"

    def verdict(self, suite, output="", exit_code=0, result=None, contract=None, missing=False, tail=True):
        head = f"HEAD={HEAD}\nSUITE={suite}\nBASE={BASE}\nSTART=2026-12-17 12:00:00\n"
        trailer = f"\nEXIT_CODE={exit_code}\nEND=2026-12-17 12:00:01\n" if tail else ""
        self.log.write_text(head+output+trailer, encoding="utf-8")
        if result is not None:
            self.result.write_text(json.dumps(result), encoding="utf-8")
        return evaluate(suite, self.log, exit_code, HEAD, BASE,
                        self.result if result is not None or missing else None, contract)

    def check(self, verdict, expected, reason=None):
        self.assertEqual(verdict["verdict"], expected, verdict)
        if reason:
            self.assertIn(reason, "; ".join(verdict["reasons"]))
        return verdict["stats"]

    def test_build_exit_only(self):
        s = self.check(self.verdict("build"), "PASS")
        self.assertFalse(s["parsed"])
        self.assertIsNone(s["pass"])

    def test_nonzero(self):
        self.check(self.verdict("build", exit_code=1), "FAIL", "exit_code=1")

    def test_exit_zero_with_fail(self):
        self.check(self.verdict("js-syntax", "SYNTAX_FAIL broken.js\nTOTAL 2 PASS 1 FAIL 1"), "FAIL", "FAIL=1")

    def test_missing_total(self):
        self.check(self.verdict("js-syntax", "OK"), "FAIL", "missing or malformed TOTAL")

    def test_malformed_total(self):
        self.check(self.verdict("js-syntax", "TOTAL 2 PASS 2 FAIL 0 garbage"), "FAIL", "malformed")

    def test_inconsistent_total(self):
        self.check(self.verdict("js-syntax", "TOTAL 10 PASS 2 FAIL 0"), "FAIL", "inconsistent")

    def test_multiple_totals_not_overwritten(self):
        self.check(self.verdict("js-syntax", "TOTAL 2 PASS 1 FAIL 1\nTOTAL 2 PASS 2 FAIL 0"), "FAIL")

    def test_interrupted(self):
        self.check(self.verdict("js-syntax", "TOTAL 2 PASS 2 FAIL 0", tail=False), "FAIL", "log header/trailer")

    def test_real_total(self):
        s = self.check(self.verdict("js-syntax", "TOTAL 2 PASS 2 FAIL 0"), "PASS")
        self.assertEqual(s["pass"], 2)

    def test_crosscheck_actual_terminal(self):
        s = self.check(self.verdict("p5a-crosscheck", "PASS a\nPASS b\nALL PASS"), "PASS")
        self.assertEqual(s["pass"], 2)

    def test_crosscheck_missing_terminal(self):
        self.check(self.verdict("p5a-crosscheck", "PASS a\nOK"), "FAIL")

    def test_crosscheck_only_terminal(self):
        self.check(self.verdict("p5b-crosscheck", "ALL PASS"), "FAIL")

    def test_crosscheck_terminal_not_last(self):
        self.check(self.verdict("p5b-crosscheck", "PASS a\nALL PASS\ninterrupted"), "FAIL")

    def test_fail_total(self):
        s = self.check(self.verdict("ndnf-padding-compat", "PASS a\nPASS b\nTOTAL FAIL 0"), "PASS")
        self.assertEqual(s["pass"], 2)

    def test_validator_both_results(self):
        s = self.check(self.verdict("validate-api-error-codes",
                                     "OK: 68 筆；唯一鍵 68；服務商 x=68\n......\nRan 6 tests in 0.001s\n\nOK"), "PASS")
        self.assertEqual(s["pass"], 6)

    def test_validator_missing_unittest(self):
        self.check(self.verdict("validate-api-error-codes", "OK: 68 筆；唯一鍵 68；服務商 x=68"), "FAIL")

    def test_seo_success(self):
        s = self.check(self.verdict("seo-diff", SEO), "PASS")
        self.assertIsNone(s["pass"])

    def test_seo_missing_script(self):
        self.check(self.verdict("seo-diff", "SEO_DIFF_SCRIPT_NOT_FOUND"), "FAIL", "SEO verdict")

    def test_seo_missing_real_fail(self):
        self.check(self.verdict("seo-diff", "PHASE5C_RESULT PASS"), "FAIL")

    def test_seo_contradiction(self):
        self.check(self.verdict("seo-diff", SEO.replace("  無", "  sitemap missing")), "FAIL", "inconsistent SEO")

    def test_required_browser_result_missing(self):
        self.check(self.verdict("p4qa", "TOTAL 2 PASS 2 FAIL 0", missing=True), "FAIL")

    def test_browser_result_required_path(self):
        self.check(self.verdict("p4qa", "TOTAL 2 PASS 2 FAIL 0"), "FAIL", "required browser result path")

    def test_browser_json_log_disagree(self):
        rows = [{"name":"a", "status":"PASS"}, {"name":"b", "status":"FAIL"}]
        self.check(self.verdict("p4qa", "TOTAL 2 PASS 2 FAIL 0", result=rows), "FAIL", "JSON/log result mismatch")

    def test_browser_json_actual_counts(self):
        rows = [{"name":"a", "status":"PASS"}, {"name":"b", "status":"NOT_TESTED"}]
        s = self.check(self.verdict("p5bqa", "Wrote D:\\with spaces\\result.json FAIL=0",
                                     result={"base":BASE, "fail":0, "results":rows}), "PASS")
        self.assertEqual((s["pass"], s["not_tested"], s["total"]), (1, 1, 2))

    def test_p5a_not_tested_not_counted_as_pass(self):
        rows = [{"name":"a", "status":"PASS"}, {"name":"b", "status":"NOT_TESTED"}]
        s = self.check(self.verdict("p5aqa", "Summary: FAIL=0 / total=2",
                                     result={"results":rows}), "PASS")
        self.assertEqual((s["pass"], s["not_tested"]), (1, 1))

    def test_p5c_wrong_head(self):
        rows = [{"name":"a", "status":"PASS"}]
        self.check(self.verdict("p5cqa", "Wrote result.json PASS=1 FAIL=0 PARTIAL=0 NOT_TESTED=0",
                                result={"results":rows, "commit_sha":"b"*40}), "FAIL", "JSON HEAD missing or mismatched")

    def test_syntax_failure_summary_contradiction(self):
        self.check(self.verdict("js-syntax", "SYNTAX_FAIL x.js\nTOTAL 1 PASS 1 FAIL 0"), "FAIL", "syntax failures disagree")

    def test_probe_summary_contradiction(self):
        self.check(self.verdict("runner-failure-selftest", "TOTAL 1 PASS 1 FAIL 0\nRESULT FAIL a"), "FAIL", "probe results disagree")

    def test_nonterminal_total(self):
        self.check(self.verdict("js-syntax", "TOTAL 1 PASS 1 FAIL 0\ninterrupted"), "FAIL", "not the terminal result")

    def test_unknown_suite_fails_closed(self):
        self.check(self.verdict("unknown", "ALL PASS"), "FAIL", "unknown required result contract")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ResultTests))
    failed = len(result.errors) + len(result.failures) + len(result.skipped)
    print("TOTAL", result.testsRun, "PASS", result.testsRun - failed, "FAIL", failed)
    sys.exit(1 if failed or not result.testsRun else 0)
