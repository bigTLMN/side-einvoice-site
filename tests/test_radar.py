#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""API 異動雷達：Profile、評分、去重、歷史查詢、fixture 管線與站內頁 SEO。"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PUBLIC = ROOT / "public"
BASE = "https://einvoice.tmfdesk.com"
ISSUE_SLUG = "2026-12-28-official-baseline"
FIXTURE = ROOT / "tests" / "fixtures" / "radar"

from radar.history import history_search, load_history  # noqa: E402
from radar.pipeline import run_pipeline  # noqa: E402
from radar.profile import load_profile, load_profiles  # noqa: E402
from radar.score import score_item, score_items  # noqa: E402
from radar.select import apply_quotas, dedup_topics, dedup_urls, filter_threshold  # noqa: E402


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _build():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout + proc.stderr)


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = dict(attrs).get("href")
        if href:
            self.hrefs.append(href)


class ProfileAndScoreTests(unittest.TestCase):
    def test_profile_loads_required_files_and_blocks(self):
        profile = load_profile(ROOT / "profiles" / "taiwan-pay-invoice")
        self.assertEqual(profile["id"], "taiwan-pay-invoice")
        self.assertIn("0 到 10", profile["analysis"])
        self.assertIn("history_search", json.dumps(profile["blocks"]))
        self.assertGreaterEqual(len(profile["sources"]), 5)
        ids = [b["id"] for b in profile["blocks"]]
        self.assertEqual(ids[0], "summary")
        self.assertTrue(any(b.get("primary") for b in profile["blocks"]))
        profiles = load_profiles(ROOT / "profiles")
        self.assertIn("taiwan-pay-invoice", profiles)

    def test_score_keeps_official_api_items_and_drops_noise(self):
        official = {
            "title": "藍新 MPG 技術串接手冊 NDNF-1.2.6",
            "url": "https://www.newebpay.com/website/Page/content/download_api",
            "summary": "NotifyURL TradeSha AES API 手冊",
            "published": "2026-10-01",
            "category": "docs",
            "source_name": "藍新",
        }
        noise = {
            "title": "商店尾牙抽獎與優惠券整理",
            "url": "https://example.com/lottery",
            "summary": "純行銷抽獎",
            "published": "2026-12-01",
            "category": "other",
            "source_name": "示例",
        }
        high = score_item(official)
        low = score_item(noise)
        self.assertGreaterEqual(high["score"], 6.0)
        self.assertLessEqual(high["score"], 10.0)
        self.assertLess(low["score"], 6.0)
        kept = filter_threshold(score_items([official, noise]), 6.0)
        self.assertEqual([x["title"] for x in kept], [official["title"]])

    def test_url_and_topic_dedup_keeps_higher_score(self):
        items = score_items([
            {
                "title": "綠界 PHP SDK 1.3.2506240",
                "url": "https://github.com/ECPay/SDK_PHP/releases/tag/1.3.2506240",
                "summary": "SDK release",
                "published": "2025-09-18",
                "category": "sdk",
                "source_name": "GitHub",
            },
            {
                "title": "綠界 PHP SDK 1.3.2506240",
                "url": "https://github.com/ECPay/SDK_PHP/releases/tag/1.3.2506240?utm_source=radar",
                "summary": "SDK release duplicate",
                "published": "2025-09-18",
                "category": "sdk",
                "source_name": "GitHub",
            },
        ])
        url_deduped = dedup_urls(items)
        self.assertEqual(len(url_deduped), 1)
        topic_kept, dropped = dedup_topics(items)
        self.assertEqual(len(topic_kept), 1)
        self.assertEqual(len(dropped), 1)

    def test_quota_limits_single_category(self):
        items = []
        for i in range(5):
            items.append({
                "title": "SDK %d" % i,
                "url": "https://github.com/ECPay/SDK_PHP/releases/tag/%d" % i,
                "category": "sdk",
                "analysis": {"score": 9.0 - i * 0.1},
            })
        selected, overflow = apply_quotas(items, {
            "max_items": 12,
            "category_groups": {"sdk": {"limit": 3, "categories": ["sdk"]}},
            "default_group": "other",
            "default_group_limit": 2,
        })
        self.assertEqual(len(selected), 3)
        self.assertEqual(len(overflow), 2)

    def test_history_search_finds_prior_issue_and_skips_same_url(self):
        records = load_history(str(FIXTURE / "history"))
        hits = history_search(
            "藍新 MPG 技術串接手冊 NDNF-1.2.6 NotifyURL",
            records,
            current_url="https://www.newebpay.com/website/Page/download_file?name=NDNF-1.2.6.pdf",
            current_date="2026-12-28",
            days=400,
        )
        self.assertTrue(hits)
        self.assertIn("NDNF-1.2.5", hits[0]["title"])
        same = history_search(
            "藍新",
            records,
            current_url="https://www.newebpay.com/website/Page/content/download_api",
            current_date="2026-12-28",
            days=400,
        )
        self.assertFalse(any(h["url"].endswith("/download_api") for h in same))


class FixturePipelineTests(unittest.TestCase):
    def test_fixture_end_to_end_without_network_or_api_key(self):
        env_backup = {k: os.environ.get(k) for k in ("RADAR_LLM", "RADAR_LLM_API_KEY")}
        os.environ.pop("RADAR_LLM", None)
        os.environ.pop("RADAR_LLM_API_KEY", None)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                result = run_pipeline(
                    fixture_dir=str(FIXTURE),
                    history_dirs=[str(FIXTURE / "history")],
                    issue_date="2026-12-28",
                    slug="fixture-radar",
                    title="fixture 雷達",
                    dry_run=False,
                    write=True,
                    out_dir=tmp,
                )
                issue = result["issue"]
                self.assertEqual(issue["mode"], "deterministic")
                titles = [x["title"] for x in issue["items"]]
                self.assertIn("藍新 MPG 技術串接手冊 NDNF-1.2.6", titles)
                self.assertIn("電子發票應用程式介面(API)流量管制作業注意事項", titles)
                self.assertNotIn("商店尾牙抽獎與優惠券整理", titles)
                self.assertNotIn("NBA movie recipe 旅遊補助", titles)
                self.assertEqual(sum(1 for t in titles if t == "綠界 PHP SDK 1.3.2506240"), 1)
                neweb = next(x for x in issue["items"] if "NDNF-1.2.6" in x["title"])
                self.assertTrue(neweb["history"])
                self.assertTrue((Path(tmp) / "fixture-radar.json").is_file())
                dry = run_pipeline(
                    fixture_dir=str(FIXTURE),
                    history_dirs=[str(FIXTURE / "history")],
                    issue_date="2026-12-28",
                    slug="fixture-radar-dry",
                    dry_run=True,
                    write=False,
                )
                self.assertTrue(dry["dry_run"])
                self.assertEqual(dry["written"], [])
        finally:
            for key, val in env_backup.items():
                if val is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = val

    def test_cli_dry_run_fixture(self):
        proc = subprocess.run(
            [sys.executable, "-m", "radar", "--fixture", str(FIXTURE),
             "--history-dir", str(FIXTURE / "history"), "--dry-run",
             "--date", "2026-12-28", "--slug", "cli-fixture"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["slug"], "cli-fixture")
        self.assertGreaterEqual(payload["stats"]["kept"], 1)
        self.assertNotIn("RADAR_LLM_API_KEY", proc.stdout)


class RadarSiteTests(unittest.TestCase):
    server = None
    thread = None
    port = None

    @classmethod
    def setUpClass(cls):
        _build()
        cls.port = _free_port()
        cls.server = subprocess.Popen(
            [sys.executable, str(ROOT / "serve.py"), str(cls.port)],
            cwd=str(ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 8
        last_err = None
        while time.time() < deadline:
            try:
                conn = HTTPConnection("127.0.0.1", cls.port, timeout=1)
                conn.request("GET", "/")
                resp = conn.getresponse()
                resp.read()
                conn.close()
                if resp.status == 200:
                    break
            except OSError as exc:
                last_err = exc
                time.sleep(0.1)
        else:
            raise RuntimeError("serve.py 未能啟動：%s" % last_err)

    @classmethod
    def tearDownClass(cls):
        if cls.server:
            cls.server.terminate()
            try:
                cls.server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                cls.server.kill()

    def _get(self, path):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp.status, body

    def test_radar_pages_seo_jsonld_sitemap_and_rss(self):
        index = (PUBLIC / "radar" / "index.html").read_text(encoding="utf-8")
        issue = (PUBLIC / "radar" / ISSUE_SLUG / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>API 異動雷達｜台灣發票金流串接筆記</title>", index)
        self.assertIn('<link rel="canonical" href="%s/radar/">' % BASE, index)
        self.assertIn('property="og:title"', index)
        self.assertIn('name="description"', index)
        self.assertIn("/radar/feed.xml", index)
        self.assertIn("mailto:yixin0279@gmail.com", index)
        self.assertNotIn("AI 生成", index)
        self.assertNotIn("AI 協助生成", issue)
        self.assertIn('<html lang="zh-Hant-TW">', issue)
        self.assertIn('<link rel="canonical" href="%s/radar/%s/">' % (BASE, ISSUE_SLUG), issue)
        self.assertIn('property="og:type" content="article"', issue)
        ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', issue, flags=re.S)
        types = {json.loads(x).get("@type") for x in ld}
        self.assertIn("Article", types)
        self.assertIn("BreadcrumbList", types)
        index_ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', index, flags=re.S)
        index_types = {json.loads(x).get("@type") for x in index_ld}
        self.assertIn("CollectionPage", index_types)
        self.assertIn("BreadcrumbList", index_types)
        sitemap = (PUBLIC / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("%s/radar/" % BASE, sitemap)
        self.assertIn("%s/radar/%s/" % (BASE, ISSUE_SLUG), sitemap)
        feed = (PUBLIC / "radar" / "feed.xml").read_text(encoding="utf-8")
        root = ET.fromstring(feed)
        self.assertEqual(root.tag, "rss")
        titles = [el.text for el in root.findall("./channel/item/title")]
        self.assertTrue(any("基準期" in (t or "") for t in titles))
        home = (PUBLIC / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="/radar/"', home)
        self.assertIn("API 異動雷達", home)
        self.assertIn('src="/assets/app.js?v=', home)
        self.assertIn("defer></script>", home)
        self.assertIn("/_member/member.js", home)
        issue_json = json.loads((ROOT / "content" / "radar" / "issues" / (ISSUE_SLUG + ".json")).read_text(encoding="utf-8"))
        for item in issue_json["items"]:
            self.assertTrue(item["url"].startswith("https://"))
            self.assertTrue(item["sources"])

    def test_all_known_routes_http_200_and_internal_links_exist(self):
        routes = [
            "/", "/articles/", "/tools/", "/services/", "/about/",
            "/pricing-calculator/", "/radar/", "/radar/%s/" % ISSUE_SLUG,
            "/radar/feed.xml", "/feed.xml", "/sitemap.xml", "/robots.txt",
        ]
        article_dir = PUBLIC / "articles"
        for path in sorted(article_dir.iterdir()):
            if (path / "index.html").is_file():
                routes.append("/articles/%s/" % path.name)
        tools_dir = PUBLIC / "tools"
        for path in sorted(tools_dir.iterdir()):
            if (path / "index.html").is_file():
                routes.append("/tools/%s/" % path.name)
        for route in routes:
            status, body = self._get(route)
            self.assertEqual(status, 200, route)
            self.assertTrue(body, route)
        pages = [
            PUBLIC / "index.html",
            PUBLIC / "radar" / "index.html",
            PUBLIC / "radar" / ISSUE_SLUG / "index.html",
        ]
        missing = []
        for page in pages:
            parser = _LinkParser()
            parser.feed(page.read_text(encoding="utf-8"))
            for href in parser.hrefs:
                if href.startswith(("mailto:", "https://", "http://", "#")):
                    continue
                parsed = urlparse(urljoin("http://127.0.0.1" + "/", href))
                path = parsed.path or "/"
                status, _ = self._get(path)
                if status != 200:
                    missing.append("%s -> %s (%s)" % (page.name, path, status))
        self.assertEqual(missing, [])

    def test_repo_has_no_embedded_api_keys(self):
        skip = {".git", "public", "node_modules", "__pycache__"}
        pat = re.compile(r"(sk-[A-Za-z0-9]{10,}|OPENAI_API_KEY\s*=\s*['\"][^'\"]+['\"])")
        hits = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in skip]
            for name in filenames:
                if name.endswith((".png", ".ico", ".jpg", ".webp")):
                    continue
                path = Path(dirpath) / name
                try:
                    text = path.read_text(encoding="utf-8")
                except (UnicodeDecodeError, OSError):
                    continue
                if pat.search(text):
                    hits.append(str(path.relative_to(ROOT)))
        self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
