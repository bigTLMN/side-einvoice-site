#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文章／工具互鏈、JSON-LD、事件追蹤，以及靜態快取與敏感路徑防呆。"""
from __future__ import annotations

import gzip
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
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BASE = "https://einvoice.tmfdesk.com"
LINE_ID = "@583fspad"
LINE_URL = "https://line.me/R/ti/p/@583fspad"
ORIGINAL_TOOL_ARTICLES = {
    "ecpay-checkmacvalue": ["ecpay-checkmacvalue-guide"],
    "ecpay-invoice-aes": ["ecpay-einvoice-api-tutorial"],
    "ecpay-invoice-request": ["ecpay-einvoice-api-tutorial"],
    "einvoice-payload": ["ecpay-einvoice-api-tutorial"],
    "newebpay-tradeinfo": ["newebpay-mpg-tutorial"],
    "newebpay-tradesha": ["newebpay-mpg-tutorial"],
    "webhook-inspector": ["ecpay-checkmacvalue-guide", "woocommerce-ecpay-faq"],
    "api-error-codes": [
        "ecpay-checkmacvalue-guide",
        "ecpay-einvoice-api-tutorial",
        "woocommerce-ecpay-faq",
    ],
    "json-formatter": ["ecpay-einvoice-api-tutorial"],
    "url-encode-decode": ["ecpay-checkmacvalue-guide", "ecpay-einvoice-api-tutorial"],
    "taiwan-taxid-carrier": ["ecpay-einvoice-api-tutorial"],
    "newebpay-mpg-crypto": ["newebpay-mpg-tutorial"],
    "ecpay-einvoice-crypto": ["ecpay-einvoice-api-tutorial"],
    "taiwan-vat-calculator": ["ecpay-einvoice-api-tutorial"],
}


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


def _ld_blocks(html):
    blocks = []
    marker = '<script type="application/ld+json">'
    rest = html
    while marker in rest:
        rest = rest.split(marker, 1)[1]
        block, rest = rest.split("</script>", 1)
        blocks.append(json.loads(block))
    return blocks


def _article_slugs():
    slugs = []
    for path in sorted((ROOT / "content" / "articles").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        m = re.search(r"^slug:\s*(\S+)\s*$", text, re.M)
        if m:
            slugs.append(m.group(1))
    return slugs


class FakeHeaderMap:
    def __init__(self, pairs):
        self._pairs = list(pairs)

    def items(self):
        return list(self._pairs)

    def get(self, name, default=None):
        target = name.lower()
        for key, val in self._pairs:
            if key.lower() == target:
                return val
        return default

    def get_all(self, name):
        target = name.lower()
        values = [val for key, val in self._pairs if key.lower() == target]
        return values or None


class FakeProxyResp:
    def __init__(self, status, pairs, body=b"ok"):
        self.status = status
        self.headers = FakeHeaderMap(pairs)
        self._body = body

    def getheaders(self):
        return list(self.headers.items())

    def getheader(self, name, default=None):
        return self.headers.get(name, default)


class BuildAndLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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
        cls.site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
        cls.article_slugs = _article_slugs()
        cls.live_tools = [t for t in cls.site["tools"] if t.get("status") == "live"]

    def test_contact_line_unchanged(self):
        contact = self.site["contact"]
        self.assertEqual(contact["line_id"], LINE_ID)
        self.assertEqual(contact["line_url"], LINE_URL)

    def test_tool_article_links_are_real_unique_and_keep_originals(self):
        self.assertEqual(len(self.article_slugs), 17)
        self.assertEqual(len(self.live_tools), 14)
        known = set(self.article_slugs)
        by_slug = {t["slug"]: t for t in self.live_tools}
        for slug, original in ORIGINAL_TOOL_ARTICLES.items():
            arts = by_slug[slug].get("articles") or []
            self.assertEqual(len(arts), len(set(arts)), slug)
            for item in original:
                self.assertIn(item, arts, slug)
            for item in arts:
                self.assertIn(item, known, item)

    def test_article_tool_cta_zero_one_and_multi(self):
        zero = 0
        one = 0
        multi = 0
        for slug in self.article_slugs:
            html = (ROOT / "public" / "articles" / slug / "index.html").read_text(encoding="utf-8")
            matched = [t for t in self.live_tools if slug in (t.get("articles") or [])]
            shown = matched[:3]
            entries = re.findall(
                r'<aside class="tool-entry[^"]*" aria-label="相關開發者工具">(.*?)</aside>',
                html,
                re.S,
            )
            if not shown:
                self.assertEqual(entries, [], slug)
                zero += 1
                continue
            self.assertEqual(len(entries), 1, slug)
            block = entries[0]
            links = re.findall(
                r'<a class="btn btn-primary btn-sm" href="/tools/([^"/]+)/"([^>]*)>開啟工具</a>',
                block,
            )
            self.assertEqual([item[0] for item in links], [t["slug"] for t in shown], slug)
            self.assertLessEqual(len(links), 3, slug)
            for tool_slug, attrs in links:
                self.assertIn('data-track="article_tool_cta"', attrs)
                self.assertIn('data-tool="%s"' % tool_slug, attrs)
            if len(shown) == 1:
                self.assertIn("需要快速驗證時，可用本站<strong>", html)
                self.assertNotIn("tool-entry-multi", html)
                one += 1
            else:
                self.assertIn("tool-entry-multi", html)
                self.assertIn("tool-entry-list", html)
                for tool in shown:
                    self.assertIn(tool["title"], block)
                multi += 1
        self.assertGreaterEqual(zero, 1)
        self.assertGreaterEqual(one, 1)
        self.assertGreaterEqual(multi, 1)

    def test_tool_pages_have_line_cta(self):
        for tool in self.live_tools:
            html = (ROOT / "public" / "tools" / tool["slug"] / "index.html").read_text(encoding="utf-8")
            self.assertIn("需要代為串接？", html)
            self.assertIn(LINE_ID, html)
            self.assertRegex(
                html,
                r'<a class="btn btn-ghost btn-sm" href="%s" target="_blank" rel="noopener">%s</a>'
                % (re.escape(LINE_URL), re.escape(LINE_ID)),
            )

    def test_jsonld_collection_and_service_pages(self):
        import build

        escaped = build.dumps_ld({"x": "</script><b>嗨</b>"})
        self.assertNotIn("</script>", escaped)
        self.assertIn("<\\/script>", escaped)
        self.assertEqual(json.loads(escaped)["x"], "</script><b>嗨</b>")

        tools_html = (ROOT / "public" / "tools" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="%s/tools/">' % BASE, tools_html)
        tools_ld = _ld_blocks(tools_html)
        collection = next(x for x in tools_ld if x.get("@type") == "CollectionPage")
        crumbs = next(x for x in tools_ld if x.get("@type") == "BreadcrumbList")
        items = collection["mainEntity"]["itemListElement"]
        self.assertEqual(collection["mainEntity"]["@type"], "ItemList")
        self.assertEqual(len(items), 14)
        for i, tool in enumerate(self.live_tools, 1):
            self.assertEqual(items[i - 1]["@type"], "ListItem")
            self.assertEqual(items[i - 1]["position"], i)
            self.assertEqual(items[i - 1]["name"], tool["title"])
            self.assertEqual(items[i - 1]["url"], "%s/tools/%s/" % (BASE, tool["slug"]))
        self.assertEqual(
            [(x["name"], x["item"]) for x in crumbs["itemListElement"]],
            [("首頁", BASE + "/"), ("開發者工具", BASE + "/tools/")],
        )

        articles_html = (ROOT / "public" / "articles" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="%s/articles/">' % BASE, articles_html)
        articles_ld = _ld_blocks(articles_html)
        ac = next(x for x in articles_ld if x.get("@type") == "CollectionPage")
        ab = next(x for x in articles_ld if x.get("@type") == "BreadcrumbList")
        a_items = ac["mainEntity"]["itemListElement"]
        self.assertEqual(len(a_items), 17)
        titles = {}
        for slug in self.article_slugs:
            html = (ROOT / "public" / "articles" / slug / "index.html").read_text(encoding="utf-8")
            m = re.search(r"<h1>(.*?)</h1>", html)
            titles[slug] = m.group(1)
        listed = {item["url"]: item["name"] for item in a_items}
        self.assertEqual(len(listed), 17)
        for i, item in enumerate(a_items, 1):
            self.assertEqual(item["position"], i)
            self.assertTrue(item["url"].startswith(BASE + "/articles/"))
            self.assertTrue(item["name"])
        self.assertEqual(
            [(x["name"], x["item"]) for x in ab["itemListElement"]],
            [("首頁", BASE + "/"), ("教學文章", BASE + "/articles/")],
        )

        services_html = (ROOT / "public" / "services" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<link rel="canonical" href="%s/services/">' % BASE, services_html)
        services_ld = _ld_blocks(services_html)
        service = next(x for x in services_ld if x.get("@type") == "Service")
        sb = next(x for x in services_ld if x.get("@type") == "BreadcrumbList")
        blob = json.dumps(service, ensure_ascii=False)
        self.assertEqual(service["areaServed"], "TW")
        self.assertEqual(service["provider"]["@type"], "Organization")
        self.assertEqual(service["provider"]["name"], self.site["name"])
        self.assertIn("電子發票", service["description"])
        self.assertIn("金流", service["description"])
        self.assertIn("物流", service["description"])
        self.assertNotIn("aggregateRating", blob)
        self.assertNotIn("reviewCount", blob)
        self.assertNotIn("ratingValue", blob)
        self.assertEqual(
            [(x["name"], x["item"]) for x in sb["itemListElement"]],
            [("首頁", BASE + "/"), ("服務說明", BASE + "/services/")],
        )
        sitemap = (ROOT / "public" / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(sitemap.count("<url>"), 40)

    def test_events_ingest_accepts_article_tool_cta(self):
        import events_ingest

        parsed = events_ingest.parse_event_body(
            json.dumps(
                {
                    "event": "article_tool_cta",
                    "target": "ecpay-checkmacvalue",
                    "path": "/articles/ecpay-checkmacvalue-guide/",
                }
            ).encode("utf-8")
        )
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["event"], "article_tool_cta")
        self.assertEqual(parsed["target"], "ecpay-checkmacvalue")
        bad = events_ingest.parse_event_body(
            json.dumps(
                {"event": "article_tool_cta", "target": "not-a-tool", "path": "/"}
            ).encode("utf-8")
        )
        self.assertIsNone(bad)

    def test_track_js_article_tool_cta_and_qa_isolation(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");

function matches(el, sel) {
  if (!el || el.nodeType !== 1) return false;
  return sel.split(",").map(s => s.trim()).some(part => matchOne(el, part));
}
function matchOne(el, sel) {
  if (sel === "a[href]") return el.tagName === "A" && el.attrs.href != null;
  if (sel.startsWith("#")) return el.attrs.id === sel.slice(1);
  if (sel.startsWith(".")) return (" " + (el.attrs.class || "") + " ").indexOf(" " + sel.slice(1) + " ") >= 0;
  const attr = /^\[([^=\]]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]+)))?\]$/.exec(sel);
  if (attr) {
    const name = attr[1];
    if (el.attrs[name] == null) return false;
    const want = attr[2] || attr[3] || attr[4];
    return want == null || String(el.attrs[name]) === want;
  }
  return false;
}
function el(tag, attrs, parent) {
  const node = {
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    attrs: Object.assign({}, attrs || {}),
    parentElement: parent || null,
    getAttribute(name) { return this.attrs[name] != null ? String(this.attrs[name]) : null; },
    closest(sel) {
      let n = this;
      while (n) {
        if (matches(n, sel)) return n;
        n = n.parentElement;
      }
      return null;
    }
  };
  return node;
}

function run(search, extraNav, sessionSeed) {
  const sent = [];
  const fetches = [];
  const listeners = [];
  const sessionData = Object.assign({}, sessionSeed || {});
  const sessionStorage = {
    getItem(k) { return Object.prototype.hasOwnProperty.call(sessionData, k) ? sessionData[k] : null; },
    setItem(k, v) { sessionData[k] = String(v); },
    removeItem(k) { delete sessionData[k]; }
  };
  const document = {
    referrer: "",
    addEventListener(type, fn) { if (type === "click") listeners.push(fn); },
    querySelector() { return null; }
  };
  const windowObj = {
    location: {
      pathname: "/articles/ecpay-checkmacvalue-guide/",
      href: "https://einvoice.tmfdesk.com/articles/ecpay-checkmacvalue-guide/" + (search || ""),
      search: search || "",
      origin: "https://einvoice.tmfdesk.com"
    },
    localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} },
    sessionStorage
  };
  const navigator = Object.assign({
    userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    webdriver: false,
    sendBeacon(url, blob) { sent.push({ url, blob }); return true; }
  }, extraNav || {});
  const context = {
    document, window: windowObj, location: windowObj.location,
    localStorage: windowObj.localStorage, sessionStorage, navigator,
    fetch(url, opts) { fetches.push({ url, opts }); return Promise.resolve(); },
    Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  const aside = el("aside", { class: "tool-entry" });
  const link = el("a", {
    href: "/tools/ecpay-checkmacvalue/",
    "data-track": "article_tool_cta",
    "data-tool": "ecpay-checkmacvalue"
  }, aside);
  const inner = el("span", {}, link);
  const ev = { target: inner, preventDefault() { ev.prevented = true; }, prevented: false };
  listeners.forEach(fn => fn(ev));
  listeners.forEach(fn => fn(ev));
  return { sent, fetches, prevented: ev.prevented, sessionData };
}

if (src.indexOf('data-track="article_tool_cta"') < 0 && src.indexOf("[data-track=\"article_tool_cta\"]") < 0) {
  console.error("missing article_tool_cta selector");
  process.exit(2);
}

const normal = run("", {}, {});
if (normal.prevented) { console.error("navigation blocked"); process.exit(3); }
if (normal.sent.length !== 2) { console.error("expected two clicks", normal.sent.length); process.exit(4); }

function payloadOf(entry) {
  const blob = entry.blob;
  if (blob && typeof blob.text === "function") return blob.text();
  return Promise.resolve(String(blob));
}

Promise.all(normal.sent.map(payloadOf)).then(texts => {
  const bodies = texts.map(t => JSON.parse(t));
  if (bodies.some(b => b.event !== "article_tool_cta" || b.target !== "ecpay-checkmacvalue")) {
    console.error("bad payload", bodies);
    process.exit(5);
  }
  if (bodies[0].path !== "/articles/ecpay-checkmacvalue-guide/") {
    console.error("bad path", bodies[0]);
    process.exit(6);
  }
  if (bodies[0].qa) { console.error("public click marked qa", bodies[0]); process.exit(7); }

  const qa = run("?qa=1", {}, {});
  return Promise.all(qa.sent.map(payloadOf)).then(qaTexts => {
    const qaBodies = qaTexts.map(t => JSON.parse(t));
    if (!qaBodies[0].qa || qaBodies[0].qa_source !== "qa_param") {
      console.error("qa param not isolated", qaBodies[0]);
      process.exit(8);
    }
    const sess = run("", {}, { tmf_qa_traffic: "1" });
    return Promise.all(sess.sent.map(payloadOf)).then(sessTexts => {
      const sessBodies = sessTexts.map(t => JSON.parse(t));
      if (!sessBodies[0].qa || sessBodies[0].qa_source !== "session") {
        console.error("session qa not isolated", sessBodies[0]);
        process.exit(9);
      }
      const wd = run("", { webdriver: true }, {});
      return Promise.all(wd.sent.map(payloadOf)).then(wdTexts => {
        const wdBodies = wdTexts.map(t => JSON.parse(t));
        if (!wdBodies[0].qa || wdBodies[0].qa_source !== "webdriver") {
          console.error("webdriver qa not isolated", wdBodies[0]);
          process.exit(10);
        }
        console.log("ok");
      });
    });
  });
}).catch(err => { console.error(err); process.exit(11); });
"""
        proc = subprocess.run(
            ["node", "-e", script, str(ROOT / "static" / "track.js")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("ok", proc.stdout)
        public_js = (ROOT / "public" / "assets" / "track.js").read_text(encoding="utf-8")
        self.assertIn("article_tool_cta", public_js)
        self.assertIn("X-QA-Traffic", public_js)
        self.assertIn("tmf_qa_traffic", public_js)


class CacheHttpTests(unittest.TestCase):
    events_dir = None
    port = None
    httpd = None
    thread = None
    tmp_files = None

    @classmethod
    def setUpClass(cls):
        import serve

        cls._tmpdir = tempfile.TemporaryDirectory(dir="/tmp")
        cls.events_dir = cls._tmpdir.name
        os.environ["EINVOICE_EVENTS_DIR"] = cls.events_dir
        cls.port = _free_port()
        server_cls = getattr(serve, "QuietThreadingHTTPServer", ThreadingHTTPServer)
        cls.httpd = server_cls(("127.0.0.1", cls.port), serve.Handler)
        cls.httpd.daemon_threads = True
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        deadline = time.time() + 3
        while time.time() < deadline:
            try:
                conn = HTTPConnection("127.0.0.1", cls.port, timeout=0.3)
                conn.request("GET", "/")
                conn.getresponse().read()
                conn.close()
                break
            except OSError:
                time.sleep(0.05)
        else:
            raise RuntimeError("serve.Handler did not start")
        assets = ROOT / "public" / "assets"
        cls.tmp_files = []
        for name, size in (("qa-cache-511.txt", 511), ("qa-cache-512.txt", 512)):
            path = assets / name
            path.write_bytes(b"a" * size)
            cls.tmp_files.append(path)

    @classmethod
    def tearDownClass(cls):
        if cls.httpd is not None:
            cls.httpd.shutdown()
            cls.httpd.server_close()
        cls._tmpdir.cleanup()
        os.environ.pop("EINVOICE_EVENTS_DIR", None)
        for path in cls.tmp_files or []:
            try:
                path.unlink()
            except OSError:
                pass

    def request(self, method, path, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "headers": resp.headers,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def request_header_lines(self, method, path, header_lines):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.putrequest(method, path, skip_accept_encoding=True)
        for name, value in header_lines:
            conn.putheader(name, value)
        conn.endheaders()
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "headers": resp.headers,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def test_public_cache_control_and_weak_etag(self):
        home = self.request("GET", "/")
        self.assertEqual(home["status"], 200)
        self.assertEqual(_header_values(home, "Cache-Control"), ["public, max-age=300, stale-while-revalidate=60"])
        etag = _header_values(home, "ETag")
        self.assertEqual(len(etag), 1)
        self.assertRegex(etag[0], r'^W/"\d+-\d+-\d+"$')
        asset = self.request("GET", "/assets/style.css")
        self.assertEqual(_header_values(asset, "Cache-Control"), ["public, max-age=86400"])
        self.assertTrue(_header_values(asset, "ETag")[0].startswith('W/"'))
        head = self.request("HEAD", "/")
        self.assertEqual(head["status"], 200)
        self.assertEqual(head["body"], b"")
        self.assertEqual(_header_values(head, "ETag"), etag)
        self.assertEqual(_header_values(head, "Content-Length"), _header_values(home, "Content-Length"))

    def test_if_none_match_304(self):
        first = self.request("GET", "/assets/style.css")
        etag = _header_values(first, "ETag")[0]
        opaque = etag[2:]
        cases = [
            etag,
            opaque,
            " %s " % etag,
            '"other", %s' % etag,
            "*",
            'W/"nope", %s' % opaque,
        ]
        for inm in cases:
            resp = self.request("GET", "/assets/style.css", headers={"If-None-Match": inm})
            self.assertEqual(resp["status"], 304, inm)
            self.assertEqual(resp["body"], b"")
            self.assertEqual(_header_values(resp, "ETag"), [etag])
            self.assertEqual(_header_values(resp, "Cache-Control"), ["public, max-age=86400"])
            self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])
        miss = self.request("GET", "/assets/style.css", headers={"If-None-Match": 'W/"0-0"'})
        self.assertEqual(miss["status"], 200)
        head = self.request("HEAD", "/assets/style.css", headers={"If-None-Match": etag})
        self.assertEqual(head["status"], 304)
        self.assertEqual(head["body"], b"")

    def test_gzip_and_boundaries(self):
        html = self.request("GET", "/", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(html["status"], 200)
        self.assertEqual(_header_values(html, "Content-Encoding"), ["gzip"])
        self.assertEqual(_header_values(html, "Vary"), ["Accept-Encoding"])
        raw = gzip.decompress(html["body"])
        self.assertIn(b"<!doctype html>", raw.lower())
        self.assertEqual(int(_header_values(html, "Content-Length")[0]), len(html["body"]))
        head = self.request("HEAD", "/", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(head["body"], b"")
        self.assertEqual(_header_values(head, "Content-Encoding"), ["gzip"])
        self.assertEqual(_header_values(head, "Content-Length"), _header_values(html, "Content-Length"))

        ident = self.request("GET", "/", headers={"Accept-Encoding": "gzip;q=0, identity;q=1"})
        self.assertEqual(_header_values(ident, "Content-Encoding"), [])
        self.assertEqual(_header_values(ident, "Vary"), ["Accept-Encoding"])

        small = self.request("GET", "/assets/qa-cache-511.txt", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(small["status"], 200)
        self.assertEqual(_header_values(small, "Content-Encoding"), [])
        self.assertEqual(small["body"], b"a" * 511)
        self.assertEqual(_header_values(small, "Vary"), ["Accept-Encoding"])

        big = self.request("GET", "/assets/qa-cache-512.txt", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(_header_values(big, "Content-Encoding"), ["gzip"])
        self.assertEqual(gzip.decompress(big["body"]), b"a" * 512)

        ranged = self.request(
            "GET",
            "/assets/qa-cache-512.txt",
            headers={"Accept-Encoding": "gzip", "Range": "bytes=0-10"},
        )
        self.assertEqual(_header_values(ranged, "Content-Encoding"), [])
        self.assertEqual(ranged["body"], b"a" * 512)

        inm = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "gzip", "If-None-Match": _header_values(self.request("GET", "/"), "ETag")[0]},
        )
        self.assertEqual(inm["status"], 304)
        self.assertEqual(_header_values(inm, "Content-Encoding"), [])
        self.assertEqual(_header_values(inm, "Vary"), ["Accept-Encoding"])

    def test_sensitive_paths_and_set_cookie_no_store(self):
        import serve

        for path in (
            "/api/events",
            "/api/no-such",
            "/_member",
            "/member/../api/events",
        ):
            resp = self.request("GET", path)
            self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"], path)
            self.assertEqual(_header_values(resp, "X-Robots-Tag"), ["noindex, nofollow"], path)

        captured = {}

        def fake_proxy(handler, parsed):
            resp = FakeProxyResp(
                200,
                [
                    ("Cache-Control", "public, max-age=999"),
                    ("cache-control", "max-age=1"),
                    ("X-Robots-Tag", "index"),
                    ("Set-Cookie", "sid=one; Path=/"),
                    ("Set-Cookie", "sid2=two; Path=/"),
                    ("Content-Type", "text/plain; charset=utf-8"),
                ],
                b"member-ok",
            )
            captured["path"] = parsed.path
            handler._send_proxy_response(parsed.path or "/", resp, b"member-ok")

        for path in ("/member", "/member/login", "/_member/member.js"):
            with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
                resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(resp["body"], b"member-ok")
            self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"], path)
            self.assertEqual(_header_values(resp, "X-Robots-Tag"), ["noindex, nofollow"], path)
            self.assertEqual(_header_values(resp, "Set-Cookie"), ["sid=one; Path=/", "sid2=two; Path=/"])

        def cookie_on_public(handler, parsed):
            resp = FakeProxyResp(
                200,
                [
                    ("Cache-Control", "public, max-age=30"),
                    ("Set-Cookie", "tmp=1; Path=/"),
                    ("Content-Type", "text/plain"),
                ],
                b"cookie",
            )
            handler._send_proxy_response("/tools/", resp, b"cookie")

        with patch.object(serve.Handler, "_proxy_to_auth", cookie_on_public):
            # Force proxy handler by calling a real proxy path; response helper still applies Set-Cookie rule.
            resp = self.request("GET", "/member")
        self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"])
        self.assertEqual(_header_values(resp, "Set-Cookie"), ["tmp=1; Path=/"])

        self.assertTrue(serve._is_sensitive_path("/api/events"))
        self.assertTrue(serve._is_sensitive_path("/member"))
        self.assertTrue(serve._is_sensitive_path("/_member/"))
        self.assertTrue(serve.accepts_gzip("deflate, gzip;q=0.5"))
        self.assertFalse(serve.accepts_gzip("gzip;q=0"))
        self.assertTrue(serve.if_none_match_hits('W/"1-2", "x"', 'W/"1-2"'))
        self.assertFalse(serve.is_compressible_type("image/png"))
        self.assertTrue(serve.is_compressible_type("text/html; charset=utf-8"))

    def test_dotdot_and_member_prefix_paths_are_sensitive(self):
        import serve

        for path in (
            "/api/../public",
            "/api/../index.html",
            "/member/../index.html",
            "/member-login",
            "/_member.js",
            "/member",
            "/_member",
        ):
            self.assertTrue(serve._is_sensitive_path(path), path)
            resp = self.request("GET", path)
            self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"], path)
            self.assertEqual(_header_values(resp, "X-Robots-Tag"), ["noindex, nofollow"], path)

        public = self.request("GET", "/")
        self.assertEqual(
            _header_values(public, "Cache-Control"),
            ["public, max-age=300, stale-while-revalidate=60"],
        )
        self.assertEqual(_header_values(public, "X-Robots-Tag"), [])

    def test_percent_encoded_sensitive_prefixes_force_no_store(self):
        import serve

        for path in (
            "/%6dember/../index.html",
            "/%61pi/../index.html",
        ):
            self.assertTrue(serve._is_sensitive_path(path), path)
            resp = self.request("GET", path)
            self.assertEqual(_header_values(resp, "Cache-Control"), ["no-store"], path)
            self.assertEqual(_header_values(resp, "X-Robots-Tag"), ["noindex, nofollow"], path)

    def test_range_with_identity_rejected_returns_406(self):
        headers = {"Accept-Encoding": "gzip, identity;q=0", "Range": "bytes=0-10"}
        resp = self.request("GET", "/", headers=headers)
        self.assertEqual(resp["status"], 406)
        self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])
        self.assertNotIn("gzip", _header_values(resp, "Content-Encoding"))

        star = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "gzip, *;q=0", "Range": "bytes=0-10"},
        )
        self.assertEqual(star["status"], 406)
        self.assertEqual(_header_values(star, "Vary"), ["Accept-Encoding"])

        allowed = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "gzip", "Range": "bytes=0-10"},
        )
        self.assertEqual(allowed["status"], 200)
        self.assertEqual(_header_values(allowed, "Content-Encoding"), [])

    def test_accept_encoding_star_without_explicit_gzip_returns_gzip_200(self):
        resp = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "*;q=1, identity;q=0"},
        )
        self.assertEqual(resp["status"], 200)
        self.assertNotEqual(resp["status"], 406)
        self.assertEqual(_header_values(resp, "Content-Encoding"), ["gzip"])
        self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])
        raw = gzip.decompress(resp["body"])
        self.assertIn(b"<!doctype html>", raw.lower())

        star_only = self.request("GET", "/", headers={"Accept-Encoding": "*"})
        self.assertEqual(star_only["status"], 200)
        self.assertEqual(_header_values(star_only, "Content-Encoding"), ["gzip"])

        gzip_q0 = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "gzip;q=0, *;q=1, identity;q=0"},
        )
        self.assertEqual(gzip_q0["status"], 406)

        import serve

        self.assertTrue(serve.accepts_gzip("*;q=1, identity;q=0"))
        self.assertTrue(serve.accepts_gzip("*"))
        self.assertTrue(serve.accepts_gzip("x-gzip"))
        self.assertFalse(serve.accepts_gzip("gzip;q=0"))
        self.assertFalse(serve.accepts_gzip("gzip;q=0, *;q=1"))

    def test_head_range_ignored_returns_gzip_200_when_identity_rejected(self):
        headers = {"Accept-Encoding": "gzip, identity;q=0", "Range": "bytes=0-10"}
        get_resp = self.request("GET", "/", headers=headers)
        self.assertEqual(get_resp["status"], 406)

        head = self.request("HEAD", "/", headers=headers)
        self.assertEqual(head["status"], 200)
        self.assertNotEqual(head["status"], 406)
        self.assertEqual(head["body"], b"")
        self.assertEqual(_header_values(head, "Content-Encoding"), ["gzip"])
        self.assertEqual(_header_values(head, "Vary"), ["Accept-Encoding"])
        gzipped = self.request("GET", "/", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(
            _header_values(head, "Content-Length"),
            _header_values(gzipped, "Content-Length"),
        )

    def test_incompressible_resource_sends_vary_accept_encoding(self):
        for path in ("/favicon.ico", "/apple-touch-icon.png", "/assets/favicon.ico"):
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Content-Encoding"), [], path)
            self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"], path)
            self.assertTrue(resp["body"], path)
            etag = _header_values(resp, "ETag")
            if etag:
                cached = self.request("GET", path, headers={"If-None-Match": etag[0]})
                self.assertEqual(cached["status"], 304, path)
                self.assertEqual(_header_values(cached, "Vary"), ["Accept-Encoding"], path)

    def test_identity_rejected_without_gzip_returns_406(self):
        small = self.request(
            "GET",
            "/assets/qa-cache-511.txt",
            headers={"Accept-Encoding": "identity;q=0"},
        )
        self.assertEqual(small["status"], 406)
        self.assertEqual(_header_values(small, "Vary"), ["Accept-Encoding"])
        self.assertEqual(_header_values(small, "Content-Encoding"), [])

        no_range = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "identity;q=0"},
        )
        self.assertEqual(no_range["status"], 406)
        self.assertEqual(_header_values(no_range, "Vary"), ["Accept-Encoding"])
        self.assertEqual(_header_values(no_range, "Content-Encoding"), [])

        star = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "*;q=0"},
        )
        self.assertEqual(star["status"], 406)
        self.assertEqual(_header_values(star, "Vary"), ["Accept-Encoding"])

        head = self.request(
            "HEAD",
            "/assets/qa-cache-511.txt",
            headers={"Accept-Encoding": "identity;q=0"},
        )
        self.assertEqual(head["status"], 406)
        self.assertEqual(head["body"], b"")
        self.assertEqual(_header_values(head, "Vary"), ["Accept-Encoding"])

    def test_406_cache_control_is_no_store(self):
        resp = self.request(
            "GET",
            "/",
            headers={"Accept-Encoding": "gzip, identity;q=0", "Range": "bytes=0-10"},
        )
        self.assertEqual(resp["status"], 406)
        cache_control = _header_values(resp, "Cache-Control")
        self.assertEqual(cache_control, ["no-store"])
        self.assertNotIn("public", " ".join(cache_control).lower())
        self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])

    def test_multiline_accept_encoding_identity_rejected_returns_406(self):
        resp = self.request_header_lines(
            "GET",
            "/",
            [
                ("Accept-Encoding", "br"),
                ("Accept-Encoding", "identity;q=0"),
            ],
        )
        self.assertEqual(resp["status"], 406)
        self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])

    def test_matching_etag_with_identity_rejected_returns_406_not_304(self):
        first = self.request("GET", "/")
        etag = _header_values(first, "ETag")[0]
        resp = self.request(
            "GET",
            "/",
            headers={
                "Accept-Encoding": "gzip, identity;q=0",
                "If-None-Match": etag,
                "Range": "bytes=0-10",
            },
        )
        self.assertEqual(resp["status"], 406)
        self.assertNotEqual(resp["status"], 304)
        self.assertEqual(_header_values(resp, "Vary"), ["Accept-Encoding"])
        self.assertEqual(_header_values(resp, "Content-Encoding"), [])

    def test_if_modified_since_304_and_if_none_match_precedence(self):
        first = self.request("GET", "/assets/style.css")
        self.assertEqual(first["status"], 200)
        last_modified = _header_values(first, "Last-Modified")
        self.assertEqual(len(last_modified), 1, "200 responses must send Last-Modified")
        etag = _header_values(first, "ETag")[0]
        ims = last_modified[0]

        not_modified = self.request(
            "GET",
            "/assets/style.css",
            headers={"If-Modified-Since": ims},
        )
        self.assertEqual(not_modified["status"], 304)
        self.assertEqual(not_modified["body"], b"")
        self.assertEqual(_header_values(not_modified, "ETag"), [etag])
        self.assertEqual(_header_values(not_modified, "Last-Modified"), [ims])
        self.assertEqual(_header_values(not_modified, "Cache-Control"), ["public, max-age=86400"])
        self.assertEqual(_header_values(not_modified, "Vary"), ["Accept-Encoding"])

        head = self.request(
            "HEAD",
            "/assets/style.css",
            headers={"If-Modified-Since": ims},
        )
        self.assertEqual(head["status"], 304)
        self.assertEqual(head["body"], b"")
        self.assertEqual(_header_values(head, "ETag"), [etag])
        self.assertEqual(_header_values(head, "Last-Modified"), [ims])

        stale = self.request(
            "GET",
            "/assets/style.css",
            headers={"If-Modified-Since": "Thu, 01 Jan 1970 00:00:00 GMT"},
        )
        self.assertEqual(stale["status"], 200)
        self.assertTrue(stale["body"])
        self.assertEqual(_header_values(stale, "Last-Modified"), [ims])

        invalid = self.request(
            "GET",
            "/assets/style.css",
            headers={"If-Modified-Since": "not-a-date"},
        )
        self.assertEqual(invalid["status"], 200)
        self.assertTrue(invalid["body"])
        self.assertEqual(_header_values(invalid, "Last-Modified"), [ims])

        inm_miss_wins = self.request(
            "GET",
            "/assets/style.css",
            headers={
                "If-None-Match": 'W/"0-0"',
                "If-Modified-Since": ims,
            },
        )
        self.assertEqual(inm_miss_wins["status"], 200)
        self.assertTrue(inm_miss_wins["body"])

        inm_hit = self.request(
            "GET",
            "/assets/style.css",
            headers={
                "If-None-Match": etag,
                "If-Modified-Since": "Thu, 01 Jan 1970 00:00:00 GMT",
            },
        )
        self.assertEqual(inm_hit["status"], 304)
        self.assertEqual(inm_hit["body"], b"")
        self.assertEqual(_header_values(inm_hit, "ETag"), [etag])
        self.assertEqual(_header_values(inm_hit, "Last-Modified"), [ims])

    def test_tool_entry_multi_paragraph_does_not_keep_280px_flex_basis(self):
        css = (ROOT / "static" / "style.css").read_text(encoding="utf-8")
        base = re.search(r"\.tool-entry p\{([^}]+)\}", css)
        self.assertIsNotNone(base, "expected .tool-entry p rule")
        multi = re.search(r"\.tool-entry-multi\{([^}]+)\}", css)
        self.assertIsNotNone(multi, "expected .tool-entry-multi rule")
        self.assertIn("flex-direction:column", multi.group(1).replace(" ", ""))
        override = re.search(r"\.tool-entry-multi p\{([^}]+)\}", css)
        self.assertIsNotNone(
            override,
            ".tool-entry-multi p must override flex-basis so column layout does not keep 280px height",
        )
        rule = re.sub(r"\s+", " ", override.group(1)).strip()
        compact = rule.replace(" ", "")
        self.assertNotIn("280px", compact)
        self.assertTrue(
            "flex:0 0 auto" in rule or "flex-basis:auto" in compact,
            rule,
        )
        self.assertIn("width:100%", compact)


if __name__ == "__main__":
    unittest.main()
