#!/usr/bin/env python3
"""Strict final-regression verdicts, used directly by run-final-regression.ps1.

Only build/build-check use exit status alone. Test suites must produce their
documented final result, and browser suites must also write fresh result JSON.
No arbitrary OK/ALL PASS fallback, no guessed test counts.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re

TOTAL = r"TOTAL\s+(\d+)\s+PASS\s+(\d+)\s+FAIL\s+(\d+)(?:\s+PARTIAL\s+(\d+))?(?:\s+NOT_TESTED\s+(\d+))?"
STATUSES = ("PASS", "FAIL", "PARTIAL", "NOT_TESTED")
CONTRACTS = {
    "build-check": "exit", "build": "exit",
    "validate-api-error-codes": "validator",
    "tool-core-test": "all-pass", "padding-boundary": "all-pass",
    "ndnf-padding-compat": "fail-total",
    "p5a-crosscheck": "all-pass", "p5b-crosscheck": "all-pass",
    "js-syntax": "total", "py-syntax": "total",
    "p3qa": "total", "p4qa": "total", "p4fqa": "total", "qa-hero": "total",
    "p5aqa": "p5a", "p5bqa": "p5b", "p5cqa": "p5c",
    "seo-diff": "seo", "seo-diff-selftest": "total",
    "runner-failure-selftest": "total", "result-parser-selftest": "total",
}
BROWSER_SUITES = {"p3qa", "p4qa", "p4fqa", "qa-hero", "p5aqa", "p5bqa", "p5cqa"}


def stats(pass_=None, fail=None, partial=None, not_tested=None, total=None, parsed=True):
    return {"parsed": parsed, "pass": pass_, "fail": fail, "partial": partial,
            "not_tested": not_tested, "total": total}


def only_match(lines, pattern, prefix, description):
    """Exactly one candidate and a complete, anchored format."""
    candidates = [line for line in lines if line.startswith(prefix)]
    if len(candidates) != 1 or not re.fullmatch(pattern, candidates[0]):
        raise ValueError("missing or malformed " + description)
    return re.fullmatch(pattern, candidates[0])


def total_stats(lines):
    m = only_match(lines, TOTAL, "TOTAL", "TOTAL statistics")
    total, p, f, part, nt = (int(v or 0) for v in m.groups())
    if total <= 0 or total != p + f + part + nt:
        raise ValueError("inconsistent TOTAL statistics")
    return stats(p, f, part, nt, total)


def details(lines):
    return (sum(line.startswith("PASS ") for line in lines),
            sum(line.startswith("FAIL ") for line in lines))


def parse_output(lines, contract):
    if contract == "exit":
        return stats(parsed=False)
    if contract == "total":
        return total_stats(lines)
    if contract == "all-pass":
        p, f = details(lines)
        if not lines or lines[-1] != "ALL PASS" or p == 0 or f:
            raise ValueError("missing terminal ALL PASS or invalid case results")
        return stats(p, f, 0, 0, p + f)
    if contract == "fail-total":
        m = only_match(lines, r"TOTAL FAIL\s+(\d+)", "TOTAL", "TOTAL FAIL statistics")
        p, f = details(lines)
        if lines[-1] != m.group() or p + f == 0 or f != int(m[1]):
            raise ValueError("inconsistent TOTAL FAIL statistics")
        return stats(p, f, 0, 0, p + f)
    if contract == "validator":
        m = only_match(lines, r"OK: (\d+) 筆；唯一鍵 (\d+)；服務商 .+", "OK:", "API validation summary")
        ran = only_match(lines, r"Ran (\d+) tests? in \S+", "Ran ", "unittest summary")
        ran_index = lines.index(ran.group())
        if not int(m[1]) or int(m[1]) != int(m[2]) or not int(ran[1]):
            raise ValueError("invalid validator counts")
        if not lines or lines[-1] != "OK" or lines.index(m.group()) >= ran_index or ran_index >= len(lines)-1:
            raise ValueError("missing terminal unittest OK")
        # This count describes unittest cases, not validated API records.
        return stats(int(ran[1]), 0, 0, 0, int(ran[1]))
    if contract == "p5a":
        m = only_match(lines, r"Summary: FAIL=(\d+)\s*/\s*total=(\d+)", "Summary:", "p5a summary")
        f, total = map(int, m.groups())
        if f > total or total == 0:
            raise ValueError("invalid p5a totals")
        return stats(fail=f, total=total)
    if contract == "p5b":
        m = only_match(lines, r"Wrote .+ FAIL=(\d+)", "Wrote ", "p5b summary")
        return stats(fail=int(m[1]))
    if contract == "p5c":
        m = only_match(lines, r"Wrote .+ PASS=(\d+) FAIL=(\d+) PARTIAL=(\d+) NOT_TESTED=(\d+)",
                       "Wrote ", "p5c summary")
        p, f, part, nt = map(int, m.groups())
        if p + f + part + nt <= 0:
            raise ValueError("empty p5c results")
        return stats(p, f, part, nt, p + f + part + nt)
    if contract == "seo":
        mark = only_match(lines, r"PHASE5C_RESULT (PASS|FAIL)", "PHASE5C_RESULT", "SEO verdict")
        warn = [i for i, line in enumerate(lines) if line.startswith("== PHASE5C_EXPECTED_WARN")]
        fail = [i for i, line in enumerate(lines) if line == "== PHASE5C_REAL_FAIL"]
        paths = [i for i, line in enumerate(lines) if line.startswith("EXPECTED_NEW_PATHS ")]
        status = only_match(lines, r"PHASE5C_SITEMAP_STATUS (warn|fail)", "PHASE5C_SITEMAP_STATUS", "sitemap status")
        if not (len(warn) == len(fail) == len(paths) == 1 and
                warn[0] < fail[0] < paths[0] < lines.index(status.group()) < len(lines)-1 and
                lines[-1] == mark.group() and fail[0]+1 < paths[0]):
            raise ValueError("missing or malformed SEO result blocks")
        real_fail = lines[fail[0]+1:paths[0]]
        nonzero = real_fail != ["無"]
        if (mark[1] == "FAIL") != nonzero or (status[1] == "fail" and not nonzero):
            raise ValueError("inconsistent SEO verdict")
        return stats(fail=len(real_fail) if nonzero else 0)
    raise ValueError("unknown required result contract")


def parse_json_result(path, claimed, head, base, suite):
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if suite == "p5cqa" and (not isinstance(payload, dict) or payload.get("commit_sha") != head):
        raise ValueError("JSON HEAD missing or mismatched")
    if suite in {"p5bqa", "p5cqa"} and (not isinstance(payload, dict) or payload.get("base") != base):
        raise ValueError("JSON BASE missing or mismatched")
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not rows:
        raise ValueError("missing/empty browser results")
    if any(not isinstance(row, dict) or row.get("status") not in STATUSES or
           not isinstance(row.get("name"), str) or not row["name"] for row in rows):
        raise ValueError("malformed browser result row")
    c = Counter(row["status"] for row in rows)
    actual = stats(c["PASS"], c["FAIL"], c["PARTIAL"], c["NOT_TESTED"], len(rows))
    for key in ("pass", "fail", "partial", "not_tested", "total"):
        if claimed[key] is not None and actual[key] != claimed[key]:
            raise ValueError("JSON/log result mismatch: " + key)
    if isinstance(payload, dict):
        for key in ("pass", "fail", "partial", "notTested"):
            stat_key = "not_tested" if key == "notTested" else key
            if key in payload and (type(payload[key]) is not int or payload[key] != actual[stat_key]):
                raise ValueError("JSON summary mismatch: " + key)
        if "commit_sha" in payload and payload["commit_sha"] != head:
            raise ValueError("JSON HEAD mismatch")
        if "base" in payload and payload["base"] != base:
            raise ValueError("JSON BASE mismatch")
    return actual


def evaluate(suite, log_path, exit_code, head, base, result_file=None, contract=None):
    reasons = []
    result = stats(parsed=False)
    if exit_code != 0:
        reasons.append("exit_code=" + str(exit_code))
    try:
        raw = Path(log_path).read_text(encoding="utf-8-sig").splitlines()
        if (len(raw) < 6 or raw[:3] != ["HEAD="+head, "SUITE="+suite, "BASE="+base] or
                not re.fullmatch(r"START=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", raw[3]) or
                raw[-2] != "EXIT_CODE="+str(exit_code) or
                not re.fullmatch(r"END=\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", raw[-1])):
            raise ValueError("incomplete or mismatched log header/trailer")
        lines = [line.strip() for line in raw[4:-2] if line.strip()]
        mode = contract or CONTRACTS.get(suite)
        result = parse_output(lines, mode)
        if suite in {"js-syntax", "py-syntax", "seo-diff-selftest", "result-parser-selftest"}:
            if not re.fullmatch(TOTAL, lines[-1]):
                raise ValueError("TOTAL is not the terminal result")
            if suite in {"js-syntax", "py-syntax"} and sum(
                    line.startswith("SYNTAX_FAIL ") for line in lines) != result["fail"]:
                raise ValueError("syntax failures disagree with TOTAL")
        if suite == "runner-failure-selftest":
            case_results = [line for line in lines if re.match(r"RESULT (PASS|FAIL) ", line)]
            if len(case_results) != result["total"] or sum(
                    line.startswith("RESULT FAIL ") for line in case_results) != result["fail"]:
                raise ValueError("probe results disagree with TOTAL")
        if suite in BROWSER_SUITES and not result_file:
            raise ValueError("required browser result path missing")
        if result_file:
            result = parse_json_result(result_file, result, head, base, suite)
        if result["fail"]:
            reasons.append("FAIL=" + str(result["fail"]))
    except (OSError, ValueError, TypeError) as exc:
        reasons.append("invalid or missing required result: " + str(exc))
    return {"verdict": "FAIL" if reasons else "PASS", "reasons": reasons, "stats": result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--exit-code", required=True, type=int)
    parser.add_argument("--head", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--result-file")
    parser.add_argument("--contract")
    args = parser.parse_args()
    print(json.dumps(evaluate(args.suite, args.log, args.exit_code, args.head, args.base,
                              args.result_file, args.contract), ensure_ascii=True))


if __name__ == "__main__":
    main()
