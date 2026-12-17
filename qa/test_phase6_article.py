#!/usr/bin/env python3
"""Offline checks for the actual Phase 6 article snippets (no HTTP or real payments)."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import unittest
from pathlib import Path
from urllib.parse import parse_qsl

ROOT = Path(__file__).resolve().parents[1]
SLUG = "newebpay-mpg-tutorial"
ARTICLE = ROOT / "content/articles/2026-12-17-newebpay-mpg-tutorial.md"
ARTICLE_TEXT = ARTICLE.read_text(encoding="utf-8")
SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
SOURCE = (ROOT / "qa/ndnf-padding-compat-test.js").read_text(encoding="utf-8")


def snippet(lang):
    blocks = re.findall(r"^```" + lang + r"\s*\n(.*?)^```\s*$", ARTICLE_TEXT, re.M | re.S)
    if len(blocks) != 1:
        raise AssertionError("Expected one " + lang + " example")
    return blocks[0]


def fixture(name):
    # Reuse the official vector already audited by Phase 5C, not a self-generated answer.
    m = re.search(r"^const " + name + r"\s*=\s*([\s\S]*?);", SOURCE, re.M)
    if not m:
        raise AssertionError("missing audited fixture " + name)
    parts = re.findall(r'"(?:[^"\\]|\\.)*"', m.group(1))
    if not parts:
        raise AssertionError("empty audited fixture " + name)
    return "".join(json.loads(p) for p in parts)


KEY, IV, PLAIN, EXPECTED_HEX = map(fixture, ["NP_KEY", "NP_IV", "NDNF_PLAIN", "NDNF_ENC_HEX"])
# The JS hex initializer includes a whitespace replace pattern and an empty string.
assert re.fullmatch(r"[0-9a-f]+", EXPECTED_HEX)
# NDNF-1.2.6 §4.1.2 p22 and §4.1.3 p24, independently checked against supplied PDF.
EXPECTED_SHA = "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287"
RESPONSE_HEX = fixture("NDNF_DEC_HEX")
RESPONSE_PLAIN = fixture("NDNF_DEC_PLAIN")
RESPONSE_SHA = "C80876AEBAC0036268C0E240E5BFF69C0470DE9606EEE083C5C8DD64FDB3347A"
PAIRS = parse_qsl(PLAIN, keep_blank_values=True)
ESCAPE_PAIRS = [("a", "中文 ~*+&!'()"), ("b", ""), ("c", "a/b")]
ESCAPE_EXPECTED = "a=%E4%B8%AD%E6%96%87+%7E%2A%2B%26%21%27%28%29&b=&c=a%2Fb"
assert hashlib.sha256(f"HashKey={KEY}&{EXPECTED_HEX}&HashIV={IV}".encode()).hexdigest().upper() == EXPECTED_SHA
SYNTHETIC = "MerchantID=TEST&ItemDesc=%E6%B8%AC%E8%A9%A6&Note=a%2Bb"
BAD_SHA = ("0" if EXPECTED_SHA[0] != "0" else "1") + EXPECTED_SHA[1:]


class ContentTests(unittest.TestCase):
    def test_front_matter_and_internal_links(self):
        from datetime import date

        fm = dict(line.split(": ", 1) for line in ARTICLE_TEXT.split("---\n", 2)[1].strip().splitlines())
        self.assertEqual(fm["slug"], SLUG)
        self.assertEqual(fm["draft"], "false")
        self.assertTrue(date.fromisoformat(fm["date"]))
        tools = {t["slug"]: t for t in SITE["tools"] if t["status"] == "live"}
        for slug in ("newebpay-tradeinfo", "newebpay-tradesha"):
            self.assertIn(SLUG, tools[slug]["articles"])
            self.assertIn("/tools/" + slug + "/", ARTICLE_TEXT)
        for slug in re.findall(r"\]\(/tools/([a-z0-9-]+)/\)", ARTICLE_TEXT):
            self.assertIn(slug, tools)
        self.assertIn(SLUG, {x["slug"] for s in SITE["learning_path"] for x in s["links"]})
        self.assertEqual(len(SITE["learn"][SLUG]), 4)

    def test_no_simplified_text(self):
        # Evaluate only the existing literal set declaration; no markdown dependency needed.
        tree = ast.parse((ROOT / "build.py").read_text(encoding="utf-8"))
        assign = next(n for n in tree.body if isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "SIMPLIFIED" for t in n.targets))
        simplified = eval(compile(ast.Expression(assign.value), "<SIMPLIFIED>", "eval"), {"__builtins__": {"set": set}})
        for path in (ARTICLE, ROOT / "site.json"):
            self.assertFalse(set(path.read_text(encoding="utf-8")) & simplified, path.name)

    def test_python_documented_example(self):
        ns = {}
        exec(compile(snippet("python"), str(ARTICLE), "exec"), ns)
        enc, sha, verify = (ns[n] for n in ("encrypt_trade_info", "trade_sha", "verify_and_decrypt"))
        build = ns["build_trade_query"]
        self.assertEqual(build(PAIRS), PLAIN)
        self.assertEqual(build(ESCAPE_PAIRS), ESCAPE_EXPECTED)
        with self.assertRaises(ValueError):
            build([("a", "1"), ("a", "2")])
        self.assertEqual(enc(PLAIN, KEY, IV), EXPECTED_HEX)
        self.assertEqual(sha(EXPECTED_HEX, KEY, IV), EXPECTED_SHA)
        self.assertEqual(verify(EXPECTED_HEX, EXPECTED_SHA, KEY, IV), PLAIN)
        self.assertEqual(verify(RESPONSE_HEX, RESPONSE_SHA, KEY, IV), RESPONSE_PLAIN)
        encrypted = enc(SYNTHETIC, KEY, IV)
        self.assertEqual(verify(encrypted, sha(encrypted, KEY, IV), KEY, IV), SYNTHETIC)
        for size in (0, 1, 15, 16, 17, 31, 32, 33):
            ciphertext = enc("a" * size, KEY, IV)
            self.assertEqual(len(ciphertext) // 2, ((size // 16) + 1) * 16)
            self.assertEqual(verify(ciphertext, sha(ciphertext, KEY, IV), KEY, IV), "a" * size)
        for info, sign, key, iv in [(EXPECTED_HEX, BAD_SHA, KEY, IV),
                                    (EXPECTED_HEX, EXPECTED_SHA, "bad", IV),
                                    ("zz", EXPECTED_SHA, KEY, IV),
                                    (EXPECTED_HEX, "bad", KEY, IV),
                                    (EXPECTED_HEX.upper(), EXPECTED_SHA, KEY, IV)]:
            with self.assertRaises(ValueError):
                verify(info, sign, key, iv)

    def test_node_documented_example(self):
        data = json.dumps(dict(key=KEY, iv=IV, plain=PLAIN, hex=EXPECTED_HEX,
                               sha=EXPECTED_SHA, synthetic=SYNTHETIC, badSha=BAD_SHA,
                               pairs=PAIRS, escapePairs=ESCAPE_PAIRS, escapeExpected=ESCAPE_EXPECTED,
                               responseHex=RESPONSE_HEX, responseSha=RESPONSE_SHA, responsePlain=RESPONSE_PLAIN))
        script = snippet("js") + """
const assert = require("node:assert/strict");
const d = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
assert.equal(buildTradeQuery(d.pairs), d.plain);
assert.equal(buildTradeQuery(d.escapePairs), d.escapeExpected);
assert.throws(() => buildTradeQuery([["a", "1"], ["a", "2"]]));
assert.equal(encryptTradeInfo(d.plain, d.key, d.iv), d.hex);
assert.equal(tradeSha(d.hex, d.key, d.iv), d.sha);
assert.equal(verifyAndDecrypt(d.hex, d.sha, d.key, d.iv), d.plain);
assert.equal(verifyAndDecrypt(d.responseHex, d.responseSha, d.key, d.iv), d.responsePlain);
const ct = encryptTradeInfo(d.synthetic, d.key, d.iv);
assert.equal(verifyAndDecrypt(ct, tradeSha(ct, d.key, d.iv), d.key, d.iv), d.synthetic);
for (const n of [0, 1, 15, 16, 17, 31, 32, 33]) {
  const plain = "a".repeat(n);
  const hex = encryptTradeInfo(plain, d.key, d.iv);
  assert.equal(hex.length / 2, (Math.floor(n / 16) + 1) * 16);
  assert.equal(verifyAndDecrypt(hex, tradeSha(hex, d.key, d.iv), d.key, d.iv), plain);
}
for (const args of [[d.hex, d.badSha, d.key, d.iv],
                    [d.hex, d.sha, "bad", d.iv],
                    ["zz", d.sha, d.key, d.iv],
                    [d.hex, "bad", d.key, d.iv],
                    [d.hex.toUpperCase(), d.sha, d.key, d.iv]]) {
  assert.throws(() => verifyAndDecrypt(...args));
}
process.stdout.write(ct);
"""
        result = subprocess.run(["node", "-e", script], input=data, text=True, encoding="utf-8",
                                capture_output=True, check=True)
        ns = {}
        exec(compile(snippet("python"), str(ARTICLE), "exec"), ns)
        self.assertEqual(result.stdout, ns["encrypt_trade_info"](SYNTHETIC, KEY, IV))


if __name__ == "__main__":
    unittest.main(verbosity=2)
