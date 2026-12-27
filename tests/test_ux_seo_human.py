#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UX／SEO 人工稽核回歸：封面完整顯示、窄螢幕換行、og:image:alt。"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LINE_ID = "@583fspad"
COVER_SVG_RE = re.compile(
    r"<svg\b[^>]*\bclass=\"[^\"]*\bcover-svg\b[^\"]*\"[^>]*>",
    re.I,
)
ASPECT_RE = re.compile(r"aspect-ratio\s*:\s*([^;]+)", re.I)
NON_2_1 = {"auto", "12/5", "12 / 5", "2.4/1", "5/2"}


def _build():
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT / ".pydeps")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py")],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout + proc.stderr)


def _html_files():
    return sorted((ROOT / "public").rglob("*.html"))


def _media_blocks(css, query):
    """Return concatenated bodies of matching @media rules (brace-balanced)."""
    bodies = []
    start = 0
    needle = query
    while True:
        pos = css.find(needle, start)
        if pos < 0:
            break
        brace = css.find("{", pos)
        if brace < 0:
            break
        depth = 0
        i = brace
        while i < len(css):
            if css[i] == "{":
                depth += 1
            elif css[i] == "}":
                depth -= 1
                if depth == 0:
                    bodies.append(css[brace + 1 : i])
                    start = i + 1
                    break
            i += 1
        else:
            break
    return "\n".join(bodies)


def _rules_for(css, selector_substr):
    found = []
    for m in re.finditer(r"([^{}]+)\{([^{}]+)\}", css):
        sel, body = m.group(1).strip(), m.group(2)
        if selector_substr in sel:
            found.append((sel, body))
    return found


def _compact(s):
    return re.sub(r"\s+", "", s)


class _MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metas = []

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        ad = dict(attrs)
        key = ad.get("property") or ad.get("name")
        if key:
            self.metas.append((key, ad.get("content", "")))


def _meta_map(html_text):
    parser = _MetaParser()
    parser.feed(html_text)
    out = {}
    for key, val in parser.metas:
        out.setdefault(key, val)
    return out


class UxSeoHumanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _build()
        cls.site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        cls.html_files = _html_files()
        cls.style = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        cls.tools = (ROOT / "static" / "tools.css").read_text(encoding="utf-8")

    def test_generated_covers_use_meet_not_slice(self):
        self.assertTrue(self.html_files, "expected generated HTML in public/")
        cover_count = 0
        for path in self.html_files:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(
                'preserveAspectRatio="xMidYMid slice"',
                text,
                str(path.relative_to(ROOT)),
            )
            for tag in COVER_SVG_RE.findall(text):
                cover_count += 1
                par = re.search(r'preserveAspectRatio="([^"]+)"', tag)
                if par:
                    self.assertEqual(
                        par.group(1),
                        "xMidYMid meet",
                        "%s: %s" % (path.relative_to(ROOT), tag[:180]),
                    )
        self.assertGreaterEqual(cover_count, 10)

    def test_featured_cover_css_keeps_2_1_and_no_hover_scale(self):
        css = self.style
        hover_scale = re.findall(
            r"[^{}]*:hover[^{}]*\{[^}]*transform\s*:\s*scale\([^)]+\)[^}]*\}",
            css,
        )
        for rule in hover_scale:
            self.assertNotRegex(
                rule,
                r"cover-svg|acard-cover|ft-cover|ft-thumb|bt-art",
                "hover scale must not crop cover illustrations: %s" % rule,
            )
        self.assertNotIn("scale(1.025)", _compact(css))

        feat_rules = [
            (sel, body)
            for sel, body in _rules_for(css, "acard-cover")
            if "acard-feat" in sel
        ]
        self.assertTrue(feat_rules, "expected .acard-feat .acard-cover rules")
        for sel, body in feat_rules:
            for raw in ASPECT_RE.findall(body):
                ratio = raw.strip().lower()
                self.assertNotIn(ratio, NON_2_1, "%s { aspect-ratio:%s }" % (sel, raw))
                compact = ratio.replace(" ", "")
                self.assertIn(
                    compact,
                    {"2/1", "2 / 1".replace(" ", "")},
                    "%s must keep 2:1, got aspect-ratio:%s" % (sel, raw),
                )

        for sel_key in (".ft-cover", ".ft-thumb", ".acard-cover"):
            rules = _rules_for(css, sel_key)
            self.assertTrue(rules, "missing %s" % sel_key)
            ratios = []
            for sel, body in rules:
                if sel_key[1:] not in sel.replace(" ", ""):
                    continue
                ratios.extend(ASPECT_RE.findall(body))
            if ratios:
                for raw in ratios:
                    compact = raw.strip().lower().replace(" ", "")
                    self.assertNotIn(compact, {"auto", "12/5"}, "%s aspect-ratio:%s" % (sel_key, raw))

        list_feat = _rules_for(css, ".is-list .acard-feat .acard-cover")
        for sel, body in list_feat:
            for raw in ASPECT_RE.findall(body):
                self.assertEqual(raw.strip().replace(" ", ""), "2/1", sel)

        bt_rules = _rules_for(css, ".bt-art")
        for sel, body in bt_rules:
            for raw in ASPECT_RE.findall(body):
                compact = raw.strip().lower().replace(" ", "")
                self.assertNotEqual(compact, "12/5", sel)

    def test_mobile_media_wraps_outputs_and_16px_inputs(self):
        style_m = _media_blocks(self.style, "@media (max-width:640px)")
        tools_m = _media_blocks(self.tools, "@media (max-width:640px)")
        self.assertTrue(style_m, "style.css needs max-width:640px rules")
        self.assertTrue(tools_m, "tools.css needs max-width:640px rules")
        style_c = _compact(style_m)
        tools_c = _compact(tools_m)

        self.assertRegex(tools_m, r"\.tk-pre[^{]*\{[^}]*white-space\s*:\s*pre-wrap")
        self.assertRegex(tools_m, r"\.tk-ta[^{]*\{[^}]*white-space\s*:\s*pre-wrap")
        self.assertIn("overflow-wrap:anywhere", tools_c)
        self.assertRegex(
            tools_m,
            r"\.tk-pre[^{]*\{[^}]*max-height\s*:\s*none",
        )

        self.assertTrue(
            "pre-wrap" in style_c and ".code" in style_m,
            "article code blocks must wrap on <=640px",
        )
        self.assertRegex(style_m, r"\.code[^{]*pre[^{]*\{[^}]*white-space\s*:\s*pre-wrap")
        self.assertRegex(style_m, r"\.code[^{]*code[^{]*\{[^}]*min-width\s*:\s*0")

        self.assertRegex(tools_m, r"\.tk-input[^{]*\{[^}]*font-size\s*:\s*16px")
        self.assertRegex(tools_m, r"\.tk-ta[^{]*\{[^}]*font-size\s*:\s*16px")
        self.assertTrue(
            re.search(r"select[^{]*\{[^}]*font-size\s*:\s*16px", tools_m)
            or re.search(r"\.tk-input[^{]*\{[^}]*font-size\s*:\s*16px", tools_m),
            "tool selects must be 16px on mobile",
        )

        fx = _rules_for(self.style, ".fx-ev")
        self.assertTrue(fx, "missing .fx-ev")
        fx_body = " ".join(body for _sel, body in fx)
        fx_c = _compact(fx_body)
        self.assertNotIn("text-overflow:ellipsis", fx_c)
        self.assertNotIn("white-space:nowrap", fx_c)
        self.assertTrue(
            "pre-wrap" in fx_c or "overflow-wrap:anywhere" in fx_c or "white-space:normal" in fx_c,
            ".fx-ev must wrap instead of ellipsis: %s" % fx_body,
        )

        kv_wrap = _rules_for(self.tools, ".tk-kv-wrap")
        self.assertTrue(kv_wrap)
        self.assertIn("overflow-x:auto", _compact(kv_wrap[0][1]))

    def test_og_and_twitter_image_alt_match_page_title(self):
        self.assertGreaterEqual(len(self.html_files), 10)
        for path in self.html_files:
            text = path.read_text(encoding="utf-8")
            metas = _meta_map(text)
            self.assertIn("og:title", metas, str(path))
            self.assertIn("og:image:alt", metas, str(path))
            og_title = html.unescape(metas["og:title"])
            og_alt = html.unescape(metas["og:image:alt"])
            self.assertEqual(og_alt, og_title, str(path.relative_to(ROOT)))
            if "twitter:image" in metas:
                self.assertIn("twitter:image:alt", metas, str(path))
                tw_alt = html.unescape(metas["twitter:image:alt"])
                self.assertEqual(tw_alt, og_title, str(path.relative_to(ROOT)))

    def test_mobile_show_ln_no_double_spacing_and_hanging_indent(self):
        article = ROOT / "public" / "articles" / "einvoice-webhook-idempotency" / "index.html"
        html_text = article.read_text(encoding="utf-8")
        self.assertIn('<span class="line">', html_text)
        self.assertRegex(
            html_text,
            r'</span>\n<span class="line">',
            "highlight.py joins .line spans with literal newlines",
        )

        style_m = _media_blocks(self.style, "@media (max-width:640px)")
        self.assertTrue(style_m, "style.css needs max-width:640px rules")
        compact = _compact(style_m)

        line_display_block = bool(
            re.search(
                r"\.code\.show-ln\.line\{[^}]*display:block",
                compact,
            )
        )
        if not line_display_block:
            # Alternate layout is fine if mobile line-number rows are not blockified.
            return

        code_rules = [
            body
            for sel, body in _rules_for(style_m, ".code.show-ln")
            if re.search(r"\.code\.show-ln\s+code\b", sel)
            and ".line" not in sel
        ]
        self.assertTrue(
            code_rules,
            "mobile .code.show-ln code rule required to suppress inter-line newlines",
        )
        code_c = _compact(" ".join(code_rules))
        self.assertTrue(
            "font-size:0" in code_c or "line-height:0" in code_c,
            "mobile .code.show-ln code must suppress newline text (font-size:0 or equivalent): %s"
            % code_rules,
        )

        line_rules = [
            body
            for sel, body in _rules_for(style_m, ".code.show-ln")
            if re.search(r"\.code\.show-ln\s+\.line\b", sel) and "::before" not in sel
        ]
        self.assertTrue(line_rules, "missing mobile .code.show-ln .line rules")
        line_c = _compact(" ".join(line_rules))
        fs = re.search(r"font-size:([0-9.]+)(px|em|rem)", line_c)
        self.assertIsNotNone(
            fs,
            "mobile .code.show-ln .line must restore a non-zero font-size: %s" % line_rules,
        )
        self.assertGreater(float(fs.group(1)), 0)

        self.assertRegex(
            line_c,
            r"padding-left:",
            "mobile .code.show-ln .line needs padding-left hanging indent",
        )
        before_rules = [
            body
            for sel, body in _rules_for(style_m, ".code.show-ln")
            if ".line::before" in sel.replace(" ", "") or ".line:before" in sel.replace(" ", "")
        ]
        before_c = _compact(" ".join(before_rules))
        has_neg_margin = bool(re.search(r"margin-left:-", before_c) or re.search(r"margin-left:calc\(-", before_c))
        has_neg_indent = bool(re.search(r"text-indent:-", line_c) or re.search(r"text-indent:calc\(-", line_c))
        self.assertTrue(
            has_neg_margin or has_neg_indent,
            "hanging indent needs compensating negative margin-left on ::before or text-indent on .line; line=%s before=%s"
            % (line_rules, before_rules),
        )

        # Desktop / unscoped show-ln rules must keep inline lines.
        desktop_line = _rules_for(self.style, ".code .line")
        self.assertTrue(desktop_line)
        self.assertIn("display:inline", _compact(desktop_line[0][1]))

    def test_line_id_still_present(self):
        self.assertEqual(self.site["contact"]["line_id"], LINE_ID)
        pages_with_line = 0
        for path in self.html_files:
            text = path.read_text(encoding="utf-8")
            if LINE_ID in text:
                pages_with_line += 1
        self.assertGreaterEqual(pages_with_line, 1)
        contact_pages = [
            ROOT / "public" / "index.html",
            ROOT / "public" / "about" / "index.html",
            ROOT / "public" / "services" / "index.html",
        ]
        for path in contact_pages:
            self.assertIn(LINE_ID, path.read_text(encoding="utf-8"), str(path))


if __name__ == "__main__":
    unittest.main()
