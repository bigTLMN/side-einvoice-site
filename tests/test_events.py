#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Event ingest, classification, log, summary CLI, and build wiring."""
from __future__ import annotations

import io
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PUBLIC_HEADERS = {
    "User-Agent": BROWSER_UA,
    "CF-Connecting-IP": "203.0.113.10",
    "Content-Type": "application/json",
}
ALLOWED_LOG_KEYS = {
    "ts",
    "event",
    "target",
    "path",
    "referrer_host",
    "traffic",
    "traffic_type",
    "is_internal",
    "internal_reason",
    "qa_source",
}
QA_SOURCE_ALLOWLIST = {"qa_param", "session", "stored", "webdriver", "headless_ua"}
PII_LOG_KEYS = {
    "ua",
    "user_agent",
    "user-agent",
    "ip",
    "client_ip",
    "peer",
    "cookie",
    "cookies",
    "query",
    "query_string",
    "email",
}
CSP_HOME = (
    "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
    "form-action 'none'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; "
    "connect-src 'self' https://cloudflareinsights.com; worker-src 'none'; "
    "manifest-src 'self'; media-src 'none'"
)
CSP_TOOLS = (
    "default-src 'self'; base-uri 'none'; object-src 'none'; frame-ancestors 'none'; "
    "form-action 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; "
    "connect-src 'self' https://cloudflareinsights.com; worker-src 'none'; "
    "manifest-src 'self'; media-src 'none'"
)


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _utc_today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _ensure_public_build():
    """CI 與乾淨 checkout 沒有 public/；事件測試需要先產出靜態站。"""
    marker = ROOT / "public" / "index.html"
    if marker.is_file() and (ROOT / "public" / "sitemap.xml").is_file():
        return
    proc = subprocess.run(
        [sys.executable, str(ROOT / "build.py")],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout + proc.stderr)


class _FakeHeaderMap:
    """Minimal header mapping for mocked upstream proxy responses."""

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


class EventServerMixin:
    events_dir = None
    port = None
    httpd = None
    thread = None

    @classmethod
    def _start_server(cls, events_dir):
        import serve

        _ensure_public_build()
        cls.events_dir = events_dir
        os.environ["EINVOICE_EVENTS_DIR"] = events_dir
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
                return
            except OSError:
                time.sleep(0.05)
        raise RuntimeError("serve.Handler did not start")

    @classmethod
    def _stop_server(cls):
        if cls.httpd is not None:
            cls.httpd.shutdown()
            cls.httpd.server_close()
            cls.httpd = None

    def conn(self):
        return HTTPConnection("127.0.0.1", self.port, timeout=5)

    def request(self, method, path, body=None, headers=None, skip_host=False):
        conn = self.conn()
        hdrs = dict(headers or {})
        payload = body
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "reason": resp.reason,
            "headers": resp.headers,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def post_event(self, payload, headers=None, content_type="application/json"):
        hdrs = dict(PUBLIC_HEADERS)
        hdrs["Content-Type"] = content_type
        if headers:
            hdrs.update(headers)
        body = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
        return self.request("POST", "/api/events", body=body, headers=hdrs)

    def today_log(self):
        return Path(self.events_dir) / (_utc_today() + ".jsonl")

    def read_events(self):
        path = self.today_log()
        if not path.is_file():
            return []
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows

    def assert_api_headers(self, resp, expect_allow=None):
        cache = [v for k, v in resp["raw_headers"] if k.lower() == "cache-control"]
        robots = [v for k, v in resp["raw_headers"] if k.lower() == "x-robots-tag"]
        self.assertEqual(cache, ["no-store"])
        self.assertEqual(robots, ["noindex, nofollow"])
        if expect_allow is not None:
            allow = [v for k, v in resp["raw_headers"] if k.lower() == "allow"]
            self.assertEqual(allow, [expect_allow])

    def raw_request(self, raw_bytes, timeout=5):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        try:
            sock.sendall(raw_bytes)
            chunks = []
            while True:
                buf = sock.recv(4096)
                if not buf:
                    break
                chunks.append(buf)
                if b"\r\n\r\n" in b"".join(chunks) and (
                    b"Content-Length: 0" in b"".join(chunks)
                    or b"content-length: 0" in b"".join(chunks).lower()
                    or len(b"".join(chunks)) > 32
                ):
                    # best-effort: wait a little for remaining body
                    sock.settimeout(0.2)
                    try:
                        while True:
                            more = sock.recv(4096)
                            if not more:
                                break
                            chunks.append(more)
                    except socket.timeout:
                        pass
                    break
            return b"".join(chunks)
        finally:
            sock.close()


class EventsHttpTests(EventServerMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # USB fuseblk ignores Unix mode bits; permission checks need a POSIX fs.
        cls._tmpdir = tempfile.TemporaryDirectory(dir="/tmp")
        cls._start_server(cls._tmpdir.name)

    @classmethod
    def tearDownClass(cls):
        cls._stop_server()
        cls._tmpdir.cleanup()
        os.environ.pop("EINVOICE_EVENTS_DIR", None)

    def setUp(self):
        try:
            import events_ingest

            events_ingest.reset_for_tests()
        except ImportError:
            pass
        log = self.today_log()
        if log.exists():
            log.unlink()

    def test_valid_json_and_text_plain_return_204(self):
        payload = {"event": "hero_cta_click", "target": "tools", "path": "/"}
        for ctype in (
            "application/json",
            "application/json; charset=utf-8",
            "text/plain",
            "text/plain;charset=UTF-8",
        ):
            resp = self.post_event(payload, content_type=ctype)
            self.assertEqual(resp["status"], 204, ctype)
            self.assertEqual(resp["body"], b"")
            cl = [v for k, v in resp["raw_headers"] if k.lower() == "content-length"]
            self.assertEqual(cl, [], ctype)
            self.assert_api_headers(resp)
        events = self.read_events()
        self.assertGreaterEqual(len(events), 4)
        self.assertEqual(events[-1]["event"], "hero_cta_click")
        self.assertEqual(events[-1]["target"], "tools")
        self.assertEqual(events[-1]["path"], "/")
        self.assertEqual(events[-1]["traffic"], "public")
        self.assertFalse(events[-1]["is_internal"])

    def test_query_string_on_events_path_is_accepted_and_ignored(self):
        resp = self.post_event(
            {"event": "tool_view", "target": "json-formatter", "path": "/tools/json-formatter/"},
        )
        # path with query on the request URL
        body = json.dumps({"event": "tool_view", "target": "json-formatter", "path": "/tools/json-formatter/?x=1"})
        resp = self.request(
            "POST",
            "/api/events?utm=1",
            body=body,
            headers=PUBLIC_HEADERS,
        )
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["path"], "/tools/json-formatter/")
        dumped = json.dumps(row)
        self.assertNotIn("utm", dumped)
        self.assertNotIn("?x=1", dumped)

    def test_methods_other_than_post_are_405(self):
        for method in ("GET", "HEAD", "PUT", "PATCH", "DELETE", "OPTIONS"):
            resp = self.request(method, "/api/events", headers={"User-Agent": BROWSER_UA})
            self.assertEqual(resp["status"], 405, method)
            self.assert_api_headers(resp, expect_allow="POST")
            cl = [v for k, v in resp["raw_headers"] if k.lower() == "content-length"]
            self.assertEqual(len(cl), 1, method)
            if method != "HEAD":
                self.assertEqual(cl, [str(len(resp["body"]))], method)

    def test_missing_content_length_is_411(self):
        raw = (
            b"POST /api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/json\r\n"
            b"Connection: close\r\n"
            b"\r\n"
        )
        data = self.raw_request(raw)
        header_blob = data.split(b"\r\n\r\n", 1)[0]
        self.assertIn(b"411", header_blob.split(b"\r\n", 1)[0])
        self.assertIn(b"Content-Length:", header_blob)
        self.assertEqual(header_blob.lower().count(b"cache-control:"), 1)
        self.assertEqual(header_blob.lower().count(b"x-robots-tag:"), 1)
        self.assertIn(b"Cache-Control: no-store", header_blob)
        self.assertIn(b"X-Robots-Tag: noindex, nofollow", header_blob)

    def test_transfer_encoding_is_400(self):
        raw = (
            b"POST /api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/json\r\n"
            b"Transfer-Encoding: chunked\r\n"
            b"Connection: close\r\n"
            b"\r\n"
            b"2\r\n{}\r\n0\r\n\r\n"
        )
        data = self.raw_request(raw)
        self.assertTrue(data.split(b"\r\n", 1)[0].endswith(b"400") or b" 400 " in data.split(b"\r\n", 1)[0])

    def test_invalid_content_length_is_400(self):
        raw = (
            b"POST /api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: abc\r\n"
            b"Connection: close\r\n"
            b"\r\n"
        )
        data = self.raw_request(raw)
        self.assertIn(b" 400 ", data.split(b"\r\n", 1)[0] + b" ")

    def test_payload_over_2048_is_413(self):
        body = b'{"event":"tool_view","pad":"' + (b"a" * 2049) + b'"}'
        self.assertGreater(len(body), 2048)
        resp = self.post_event(body)
        self.assertEqual(resp["status"], 413)
        self.assert_api_headers(resp)
        cl = [v for k, v in resp["raw_headers"] if k.lower() == "content-length"]
        self.assertEqual(cl, [str(len(resp["body"]))])
        self.assertEqual(self.read_events(), [])

    def test_wrong_content_type_is_415(self):
        resp = self.post_event(
            {"event": "tool_view", "target": "json-formatter", "path": "/"},
            content_type="application/xml",
        )
        self.assertEqual(resp["status"], 415)
        self.assert_api_headers(resp)
        cl = [v for k, v in resp["raw_headers"] if k.lower() == "content-length"]
        self.assertEqual(cl, [str(len(resp["body"]))])

    def test_bad_json_array_unknown_event_illegal_target_are_400(self):
        cases = [
            b"{",
            b"[]",
            b'"hero_cta_click"',
            json.dumps({"event": "not_a_real_event", "path": "/"}),
            json.dumps({"event": "hero_cta_click", "target": "Tools", "path": "/"}),
            json.dumps({"event": "hero_cta_click", "target": "-bad", "path": "/"}),
            json.dumps({"event": "hero_cta_click", "target": "a" * 65, "path": "/"}),
        ]
        for body in cases:
            resp = self.post_event(body)
            self.assertEqual(resp["status"], 400, body)
            self.assert_api_headers(resp)
            cl = [v for k, v in resp["raw_headers"] if k.lower() == "content-length"]
            self.assertEqual(cl, [str(len(resp["body"]))], body)
        self.assertEqual(self.read_events(), [])

    def test_extra_pii_fields_are_not_written(self):
        payload = {
            "event": "contact_click",
            "target": "email",
            "path": "/services/?email=secret@example.com#x",
            "referrer_host": "https://News.Example.COM/path?q=1",
            "ip": "198.51.100.9",
            "cookie": "tmf_member=abc",
            "email": "secret@example.com",
            "input": "typed-secret",
            "hash_key": "HASHKEY",
            "tax_id": "12345678",
        }
        resp = self.post_event(payload)
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertTrue(set(row) <= ALLOWED_LOG_KEYS)
        blob = json.dumps(row)
        for leaked in (
            "198.51.100.9",
            "tmf_member",
            "secret@example.com",
            "typed-secret",
            "HASHKEY",
            "12345678",
            "News.Example.COM/path",
        ):
            self.assertNotIn(leaked, blob)
        self.assertEqual(row["path"], "/services/")
        self.assertEqual(row.get("referrer_host"), "news.example.com")
        self.assertNotIn("203.0.113.10", blob)

    def test_invalid_path_normalizes_to_other(self):
        # Unknown or unsafe paths are stored as "/other".
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "not-a-path"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["path"], "/other")
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/ok/" + ("a" * 250)})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["path"], "/other")

    def test_unknown_path_is_stored_as_other(self):
        for path in ("/0912345678", "/404.html", "/no-such-page/", "/articles/x/"):
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": path})
            self.assertEqual(resp["status"], 204, path)
            self.assertEqual(self.read_events()[-1]["path"], "/other", path)
            self.assertNotIn("0912345678", json.dumps(self.read_events()[-1]))

    def test_real_page_path_is_kept(self):
        cases = (
            ("/", "/"),
            ("/services/", "/services/"),
            ("/services", "/services/"),
            ("/tools/json-formatter/", "/tools/json-formatter/"),
            ("/tools/json-formatter", "/tools/json-formatter/"),
            ("/about/", "/about/"),
        )
        for raw, expected in cases:
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": raw})
            self.assertEqual(resp["status"], 204, raw)
            self.assertEqual(self.read_events()[-1]["path"], expected, raw)

    def test_missing_path_is_stored_as_other(self):
        resp = self.post_event({"event": "tool_view", "target": "json-formatter"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["path"], "/other")
        self.assertNotEqual(self.read_events()[-1]["path"], "/")

        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": None})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["path"], "/other")

    def test_referrer_unparseable_is_dropped(self):
        resp = self.post_event(
            {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": "not a host!!"}
        )
        self.assertEqual(resp["status"], 204)
        self.assertNotIn("referrer_host", self.read_events()[-1])

    def test_classification_matrix(self):
        payload = {"event": "tool_view", "target": "cmv", "path": "/tools/ecpay-checkmacvalue/"}

        resp = self.post_event(payload, headers={"X-Internal-Test": "1"})
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "internal")
        self.assertTrue(row["is_internal"])
        self.assertEqual(row["internal_reason"], "explicit_test")

        resp = self.post_event(dict(payload, internal=True))
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "internal")
        self.assertEqual(row["internal_reason"], "client_flag")

        resp = self.post_event(payload, headers={"User-Agent": "curl/8.5.0"})
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "bot")
        self.assertTrue(row["is_internal"])
        self.assertEqual(row["internal_reason"], "bot_ua")

        hdrs = {"User-Agent": BROWSER_UA, "Content-Type": "application/json"}
        resp = self.request("POST", "/api/events", body=json.dumps(payload), headers=hdrs)
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "internal")
        self.assertTrue(row["is_internal"])
        self.assertEqual(row["internal_reason"], "loopback")

        resp = self.post_event(payload)  # CF + browser UA + loopback peer
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "public")
        self.assertFalse(row["is_internal"])
        self.assertIsNone(row["internal_reason"])

        resp = self.post_event(payload, headers={"Cookie": "tmf_member=only-cookie"})
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "public")
        self.assertFalse(row["is_internal"])
        self.assertNotIn("tmf_member", json.dumps(row))
        self.assertNotIn("only-cookie", json.dumps(row))

    def test_bot_ua_does_not_match_normal_chrome(self):
        import events_ingest

        traffic, is_internal, reason = events_ingest.classify_traffic(
            headers={"User-Agent": BROWSER_UA, "CF-Connecting-IP": "198.51.100.1"},
            peer="127.0.0.1",
            client_internal=False,
        )
        self.assertEqual(traffic, "public")
        self.assertFalse(is_internal)
        self.assertIsNone(reason)

        traffic, is_internal, reason = events_ingest.classify_traffic(
            headers={"User-Agent": BROWSER_UA},
            peer="192.168.1.20",
            client_internal=False,
        )
        self.assertEqual((traffic, is_internal, reason), ("internal", True, "lan"))

        traffic, is_internal, reason = events_ingest.classify_traffic(
            headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
            peer="127.0.0.1",
            client_internal=False,
        )
        self.assertEqual(traffic, "bot")

    def test_log_permissions_and_utc_filename(self):
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        directory = Path(self.events_dir)
        log = self.today_log()
        self.assertTrue(log.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(directory.stat().st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(log.stat().st_mode), 0o600)
        row = self.read_events()[-1]
        self.assertRegex(row["ts"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_write_failure_still_returns_204(self):
        import events_ingest

        def boom(*_a, **_k):
            raise OSError("disk full")

        with patch.object(events_ingest, "append_event", side_effect=boom):
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(resp["body"], b"")

    def test_other_api_paths_still_404(self):
        for path in ("/api/events/", "/api/events/summary", "/api/foo", "/api", "/api/unknown"):
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 404, path)
            self.assertEqual(resp["body"], b"Not Found")
            self.assert_api_headers(resp)
            resp = self.request(
                "POST",
                path,
                body=b"{}",
                headers={"Content-Type": "application/json", "Content-Length": "2"},
            )
            self.assertEqual(resp["status"], 404, path)

    def test_csp_headers_unchanged(self):
        home = self.request("GET", "/")
        self.assertEqual(home["status"], 200)
        csp = [v for k, v in home["raw_headers"] if k.lower() == "content-security-policy"]
        self.assertEqual(csp, [CSP_HOME])
        tools = self.request("GET", "/tools/")
        self.assertEqual(tools["status"], 200)
        csp = [v for k, v in tools["raw_headers"] if k.lower() == "content-security-policy"]
        self.assertEqual(csp, [CSP_TOOLS])

    def test_wave2_paths_still_classified_as_proxy(self):
        import serve

        for path in (
            "/member",
            "/member/",
            "/member/login",
            "/_member/member.js",
            "/api/auth/session",
            "/api/member/profile",
            "/api/billing/checkout",
        ):
            self.assertTrue(serve._is_proxy_path(path), path)
        self.assertFalse(serve._is_proxy_path("/api/events"))
        self.assertFalse(serve._is_api_path("/member"))

        called = {"n": 0}

        def fake_proxy(self, parsed):
            called["n"] += 1
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()

        with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
            resp = self.request("GET", "/member")
        self.assertEqual(called["n"], 1)
        self.assertEqual(resp["status"], 204)

    def test_daily_cap_skips_write_but_returns_204(self):
        import events_ingest

        log = self.today_log()
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "wb") as f:
            f.write(b"x" * (events_ingest.MAX_DAILY_BYTES))
        os.chmod(log, 0o600)
        before = log.stat().st_size
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(log.stat().st_size, before)

    def test_rate_limit_drops_write_but_returns_204(self):
        import events_ingest

        events_ingest.reset_for_tests()
        payload = {"event": "tool_view", "target": "json-formatter", "path": "/"}
        with patch.object(events_ingest, "RATE_LIMIT_PER_MIN", 3):
            results = [self.post_event(payload) for _ in range(5)]
        statuses = [item["status"] for item in results]
        self.assertEqual(statuses, [204, 204, 204, 429, 429])
        for item in results[3:]:
            retry = [v for k, v in item["raw_headers"] if k.lower() == "retry-after"]
            self.assertEqual(retry, ["60"])
            self.assert_api_headers(item)
        self.assertEqual(len(self.read_events()), 3)

    def _install_fake_upstream(self, fake_resp):
        import serve

        class FakeHTTPSConnection:
            def __init__(self, *args, **kwargs):
                self.resp = fake_resp

            def request(self, *args, **kwargs):
                return None

            def getresponse(self):
                return self.resp

            def close(self):
                return None

        return patch.object(serve.http.client, "HTTPSConnection", FakeHTTPSConnection)

    def test_proxy_declared_content_length_over_cap_returns_502_without_reading(self):
        import serve

        cap = 64

        class FakeResp:
            status = 200
            reason = "OK"
            version = 11

            def __init__(self):
                self.read_calls = []
                self.headers = _FakeHeaderMap(
                    [("Content-Type", "text/plain"), ("Content-Length", str(cap + 1))]
                )

            def getheaders(self):
                return list(self.headers.items())

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, n=-1):
                self.read_calls.append(n)
                raise AssertionError("upstream body must not be read when Content-Length exceeds cap")

        fake = FakeResp()
        with patch.object(serve, "MAX_PROXY_RESPONSE_BODY", cap):
            with self._install_fake_upstream(fake):
                resp = self.request("GET", "/member")
        self.assertEqual(resp["status"], 502)
        self.assertEqual(fake.read_calls, [])
        self.assertNotIn(b"x" * 8, resp["body"])

    def test_proxy_streamed_body_over_cap_returns_502_and_stops_at_cap_plus_one(self):
        import serve

        cap = 64
        oversized = b"A" * (cap + 40)

        class FakeResp:
            status = 200
            reason = "OK"
            version = 11

            def __init__(self):
                self.read_calls = []
                self._buf = oversized
                # Missing Content-Length so the handler must bound the stream read.
                self.headers = _FakeHeaderMap([("Content-Type", "text/plain")])

            def getheaders(self):
                return list(self.headers.items())

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, n=-1):
                self.read_calls.append(n)
                if n is None or n < 0:
                    data = self._buf
                    self._buf = b""
                    return data
                data = self._buf[:n]
                self._buf = self._buf[n:]
                return data

        fake = FakeResp()
        with patch.object(serve, "MAX_PROXY_RESPONSE_BODY", cap):
            with self._install_fake_upstream(fake):
                resp = self.request("GET", "/member")
        self.assertEqual(resp["status"], 502)
        self.assertEqual(fake.read_calls, [cap + 1])
        self.assertNotIn(b"A" * 8, resp["body"])
        self.assertLess(len(resp["body"]), cap)

        # Understated Content-Length must also stop at cap+1.
        class FakeUnderstated(FakeResp):
            def __init__(self):
                super().__init__()
                self.headers = _FakeHeaderMap(
                    [("Content-Type", "text/plain"), ("Content-Length", "10")]
                )

        fake2 = FakeUnderstated()
        with patch.object(serve, "MAX_PROXY_RESPONSE_BODY", cap):
            with self._install_fake_upstream(fake2):
                resp2 = self.request("GET", "/member")
        self.assertEqual(resp2["status"], 502)
        self.assertEqual(fake2.read_calls, [cap + 1])
        self.assertNotIn(b"A" * 8, resp2["body"])

    def test_proxy_body_exactly_at_cap_succeeds(self):
        import serve

        cap = 64
        body = b"B" * cap

        class FakeResp:
            status = 200
            reason = "OK"
            version = 11

            def __init__(self):
                self.read_calls = []
                self._buf = body
                self.headers = _FakeHeaderMap(
                    [("Content-Type", "text/plain"), ("Content-Length", str(cap))]
                )

            def getheaders(self):
                return list(self.headers.items())

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, n=-1):
                self.read_calls.append(n)
                if n is None or n < 0:
                    data = self._buf
                    self._buf = b""
                    return data
                data = self._buf[:n]
                self._buf = self._buf[n:]
                return data

        fake = FakeResp()
        with patch.object(serve, "MAX_PROXY_RESPONSE_BODY", cap):
            with self._install_fake_upstream(fake):
                resp = self.request("GET", "/member")
        self.assertEqual(resp["status"], 200)
        self.assertEqual(resp["body"], body)
        self.assertTrue(fake.read_calls)
        self.assertEqual(fake.read_calls[0], cap + 1)

    def test_proxy_truncated_content_length_returns_502(self):
        """Upstream disconnect before Content-Length must not be forwarded."""

        truncated = b"T" * 40

        class FakeResp:
            status = 200
            reason = "OK"
            version = 11
            length = 60

            def __init__(self):
                self.read_calls = []
                self._chunks = [truncated, b""]
                self.headers = _FakeHeaderMap(
                    [("Content-Type", "application/json"), ("Content-Length", "100")]
                )

            def getheaders(self):
                return list(self.headers.items())

            def getheader(self, name, default=None):
                return self.headers.get(name, default)

            def read(self, n=-1):
                self.read_calls.append(n)
                if self._chunks:
                    return self._chunks.pop(0)
                return b""

        fake = FakeResp()
        with self._install_fake_upstream(fake):
            resp = self.request("GET", "/api/member/profile")
        self.assertEqual(resp["status"], 502)
        self.assertIn(b"Bad Gateway", resp["body"])
        self.assertNotEqual(resp["body"], truncated)
        self.assertNotIn(truncated, resp["body"])

    def test_proxy_request_body_limits_and_malformed_length(self):
        import serve

        raw_over = (
            b"POST /member HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/octet-stream\r\n"
            + ("Content-Length: %d\r\n" % (serve.MAX_PROXY_BODY + 1)).encode("ascii")
            + b"Connection: close\r\n"
            b"\r\n"
        )
        data = self.raw_request(raw_over)
        self.assertIn(b" 413 ", data.split(b"\r\n", 1)[0] + b" ")

        raw_neg = (
            b"POST /member HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Length: -1\r\n"
            b"Connection: close\r\n"
            b"\r\n"
        )
        data = self.raw_request(raw_neg)
        self.assertIn(b" 400 ", data.split(b"\r\n", 1)[0] + b" ")

        raw_dup = (
            b"POST /member HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Length: 2\r\n"
            b"Content-Length: 2\r\n"
            b"Connection: close\r\n"
            b"\r\n"
            b"{}"
        )
        data = self.raw_request(raw_dup)
        self.assertIn(b" 400 ", data.split(b"\r\n", 1)[0] + b" ")

        raw_te = (
            b"POST /member HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Transfer-Encoding: chunked\r\n"
            b"Connection: close\r\n"
            b"\r\n"
            b"2\r\n{}\r\n0\r\n\r\n"
        )
        data = self.raw_request(raw_te)
        first = data.split(b"\r\n", 1)[0]
        self.assertTrue(b" 400 " in first + b" " or b" 411 " in first + b" ")

        raw_events_neg = (
            b"POST /api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: -8\r\n"
            b"Connection: close\r\n"
            b"\r\n"
        )
        data = self.raw_request(raw_events_neg)
        self.assertIn(b" 400 ", data.split(b"\r\n", 1)[0] + b" ")

        raw_events_dup = (
            b"POST /api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"Content-Type: application/json\r\n"
            b"Content-Length: 2\r\n"
            b"Content-Length: 2\r\n"
            b"Connection: close\r\n"
            b"\r\n"
            b"{}"
        )
        data = self.raw_request(raw_events_dup)
        self.assertIn(b" 400 ", data.split(b"\r\n", 1)[0] + b" ")

    def test_non_public_rate_limit_does_not_block_public(self):
        import events_ingest

        events_ingest.reset_for_tests()
        payload = {"event": "tool_view", "target": "json-formatter", "path": "/"}
        qa_headers = {"X-QA-Traffic": "1"}
        internal_headers = {"X-Internal-Test": "1"}
        bot_headers = {"User-Agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"}
        with patch.object(events_ingest, "RATE_LIMIT_PER_MIN", 3):
            qa_status = [
                self.post_event(payload, headers=qa_headers)["status"] for _ in range(4)
            ]
            internal_status = [
                self.post_event(payload, headers=internal_headers)["status"]
                for _ in range(4)
            ]
            bot_status = [
                self.post_event(payload, headers=bot_headers)["status"] for _ in range(4)
            ]
            public_status = [self.post_event(payload)["status"] for _ in range(3)]
        self.assertEqual(qa_status, [204, 204, 204, 429])
        self.assertEqual(internal_status, [204, 204, 204, 429])
        self.assertEqual(bot_status, [204, 204, 204, 429])
        self.assertEqual(public_status, [204, 204, 204])
        rows = self.read_events()
        self.assertEqual(len(rows), 12)
        self.assertEqual(sum(1 for row in rows if row.get("traffic_type") == "public"), 3)
        stats = events_ingest.get_drop_stats()
        self.assertEqual(stats["rate_limited"], 3)
        self.assertEqual(stats["rate_limited_qa"], 1)
        self.assertEqual(stats["rate_limited_internal"], 1)
        self.assertEqual(stats["rate_limited_bot"], 1)
        self.assertEqual(stats.get("rate_limited_public", 0), 0)

    def test_non_whitelist_target_is_400_and_not_written(self):
        cases = [
            {"event": "tool_use", "target": "12345678", "path": "/tools/taiwan-taxid-carrier/"},
            {"event": "tool_view", "target": "0912345678", "path": "/"},
            {"event": "contact_click", "target": "0912345678", "path": "/services/"},
            {"event": "hero_cta_click", "target": "json-formatter", "path": "/"},
            {"event": "template_download", "target": "tools", "path": "/"},
            {"event": "starter_kit_click", "target": "email", "path": "/"},
            {"event": "service_cta_click", "target": "code_copy", "path": "/"},
            {"event": "contact_click", "target": "line-id", "path": "/"},
        ]
        for payload in cases:
            resp = self.post_event(payload)
            self.assertEqual(resp["status"], 400, payload)
            self.assert_api_headers(resp)
        self.assertEqual(self.read_events(), [])

        allowed = [
            {"event": "hero_cta_click", "target": "tools", "path": "/"},
            {"event": "tool_use", "target": "taiwan-taxid-carrier", "path": "/tools/taiwan-taxid-carrier/"},
            {"event": "tool_view", "target": "cmv", "path": "/tools/ecpay-checkmacvalue/"},
            {"event": "template_download", "target": "code_copy", "path": "/articles/x/"},
            {"event": "starter_kit_click", "target": "starter_kit_anchor", "path": "/"},
            {"event": "service_cta_click", "target": "offers_anchor", "path": "/services/"},
            {"event": "contact_click", "target": "inquiry_mail", "path": "/services/"},
            {"event": "tool_view", "target": "json-formatter", "path": "/"},
        ]
        for payload in allowed:
            resp = self.post_event(payload)
            self.assertEqual(resp["status"], 204, payload)
        rows = self.read_events()
        self.assertEqual(len(rows), len(allowed))
        self.assertEqual(rows[-1]["target"], "json-formatter")

    def test_referrer_host_ip_or_numeric_is_dropped(self):
        cases = [
            "8.8.8.8",
            "127.0.0.1",
            "http://1.1.1.1/path",
            "2001:db8::1",
            "[2001:db8::1]",
            "::1",
            "12345678",
            "42",
        ]
        for host in cases:
            resp = self.post_event(
                {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": host}
            )
            self.assertEqual(resp["status"], 204, host)
            row = self.read_events()[-1]
            self.assertNotIn("referrer_host", row, host)
            dumped = json.dumps({k: v for k, v in row.items() if k != "ts"})
            self.assertNotIn(host.strip("[]"), dumped, host)

        resp = self.post_event(
            {
                "event": "tool_view",
                "target": "json-formatter",
                "path": "/",
                "referrer_host": "news.example.com",
            }
        )
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1].get("referrer_host"), "news.example.com")

    def test_referrer_host_nonstandard_ipv4_is_dropped(self):
        cases = [
            "127.1",
            "0177.0.0.1",
            "0x7f000001",
            "2130706433",
            "0x7f.1",
            "http://127.1/path",
            "0x7f.0x0.0x0.0x1",
        ]
        for host in cases:
            resp = self.post_event(
                {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": host}
            )
            self.assertEqual(resp["status"], 204, host)
            row = self.read_events()[-1]
            self.assertNotIn("referrer_host", row, host)
            dumped = json.dumps(row)
            self.assertNotIn("127.1", dumped, host)
            self.assertNotIn("0177.0.0.1", dumped, host)
            self.assertNotIn("0x7f000001", dumped, host)
            self.assertNotIn("2130706433", dumped, host)
            self.assertNotIn("0x7f.1", dumped, host)

        resp = self.post_event(
            {
                "event": "tool_view",
                "target": "json-formatter",
                "path": "/",
                "referrer_host": "news.example.com",
            }
        )
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1].get("referrer_host"), "news.example.com")

    def test_referrer_host_empty_hex_or_all_numeric_labels_dropped(self):
        cases = [
            "127.0.0.0x",
            "0x",
            "http://127.0.0.0x/path",
            "1.2.3.0x",
            "0.0.0.0x",
            "0x7f.0x0.0x0.0x",
            "0x.0x.0x",
        ]
        for host in cases:
            resp = self.post_event(
                {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": host}
            )
            self.assertEqual(resp["status"], 204, host)
            row = self.read_events()[-1]
            self.assertNotIn("referrer_host", row, host)
            dumped = json.dumps(row)
            self.assertNotIn("127.0.0.0x", dumped, host)
            self.assertNotIn('"0x"', dumped, host)

        resp = self.post_event(
            {
                "event": "tool_view",
                "target": "json-formatter",
                "path": "/",
                "referrer_host": "news.example.com",
            }
        )
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1].get("referrer_host"), "news.example.com")

    def test_referrer_host_any_numeric_or_hex_label_is_dropped(self):
        dropped = [
            "127.0.0.1.nip.io",
            "http://127.0.0.1.nip.io/path",
            "foo.123.bar.com",
            "8.8.8.8.example.com",
            "0x7f.example.com",
            "0x.example.com",
        ]
        for host in dropped:
            resp = self.post_event(
                {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": host}
            )
            self.assertEqual(resp["status"], 204, host)
            row = self.read_events()[-1]
            self.assertNotIn("referrer_host", row, host)

        for host in ("news.example.com", "www.google.com", "news2.example.com"):
            resp = self.post_event(
                {
                    "event": "tool_view",
                    "target": "json-formatter",
                    "path": "/",
                    "referrer_host": host,
                }
            )
            self.assertEqual(resp["status"], 204, host)
            self.assertEqual(self.read_events()[-1].get("referrer_host"), host, host)

    def test_referrer_host_embedded_ipv4_form_is_dropped(self):
        dropped = [
            "192-168-1-1.sslip.io",
            "http://192-168-1-1.sslip.io/path",
            "ip-203-0-113-42.example.com",
            "10-0-0-1.nip.io",
            "192.168.1.1.sslip.io",
            "host-1.2.3.4.example.com",
            "192-168.1-1.example.com",
        ]
        for host in dropped:
            resp = self.post_event(
                {"event": "tool_view", "target": "json-formatter", "path": "/", "referrer_host": host}
            )
            self.assertEqual(resp["status"], 204, host)
            row = self.read_events()[-1]
            self.assertNotIn("referrer_host", row, host)
            dumped = json.dumps(row)
            self.assertNotIn("192-168-1-1", dumped, host)
            self.assertNotIn("203-0-113-42", dumped, host)

        for host in ("news.example.com", "www.google.com", "news2.example.com"):
            resp = self.post_event(
                {
                    "event": "tool_view",
                    "target": "json-formatter",
                    "path": "/",
                    "referrer_host": host,
                }
            )
            self.assertEqual(resp["status"], 204, host)
            self.assertEqual(self.read_events()[-1].get("referrer_host"), host, host)

    def test_omitted_null_empty_or_unknown_target_is_400(self):
        cases = [
            {"event": "tool_view", "path": "/"},
            {"event": "tool_view", "target": None, "path": "/"},
            {"event": "tool_view", "target": "", "path": "/"},
            {"event": "hero_cta_click", "path": "/"},
            {"event": "hero_cta_click", "target": None, "path": "/"},
            {"event": "hero_cta_click", "target": "", "path": "/"},
            {"event": "hero_cta_click", "target": "json-formatter", "path": "/"},
        ]
        for payload in cases:
            resp = self.post_event(payload)
            self.assertEqual(resp["status"], 400, payload)
            self.assert_api_headers(resp)
        self.assertEqual(self.read_events(), [])

        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["target"], "json-formatter")

    def test_named_crawler_uas_are_bot_and_chrome_is_public(self):
        import events_ingest

        bot_uas = (
            "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
            "Mozilla/5.0 (compatible; AhrefsBot/7.0; +http://ahrefs.com/robot/)",
            "Mozilla/5.0 (compatible; Discordbot/2.0; +https://discordapp.com)",
        )
        for ua in bot_uas:
            traffic, is_internal, reason = events_ingest.classify_traffic(
                headers={"User-Agent": ua, "CF-Connecting-IP": "198.51.100.1"},
                peer="127.0.0.1",
                client_internal=False,
            )
            self.assertEqual((traffic, is_internal, reason), ("bot", True, "bot_ua"), ua)
            self.assertTrue(events_ingest.is_bot_ua(ua), ua)

        browser_uas = (
            BROWSER_UA,
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
        )
        for ua in browser_uas:
            self.assertFalse(events_ingest.is_bot_ua(ua), ua)
            traffic, is_internal, reason = events_ingest.classify_traffic(
                headers={"User-Agent": ua, "CF-Connecting-IP": "198.51.100.1"},
                peer="127.0.0.1",
                client_internal=False,
            )
            self.assertEqual((traffic, is_internal, reason), ("public", False, None), ua)

    def test_event_array_or_object_is_400_and_connection_stays_up(self):
        for event in (["tool_view"], {"name": "tool_view"}, 1, True, None):
            resp = self.post_event({"event": event, "path": "/"})
            self.assertEqual(resp["status"], 400, event)
            self.assert_api_headers(resp)
        self.assertEqual(self.read_events(), [])
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)

    def test_deeply_nested_json_is_400_and_not_written(self):
        import events_ingest

        nested = "[" * 990 + "]" * 990
        body = '{"event":"tool_view","target":"json-formatter","path":"/","x":' + nested + "}"
        self.assertLessEqual(len(body.encode("utf-8")), events_ingest.MAX_BODY_BYTES)
        resp = self.post_event(body)
        self.assertEqual(resp["status"], 400)
        self.assert_api_headers(resp)
        self.assertEqual(self.read_events(), [])

        def boom(*_a, **_k):
            raise RecursionError("maximum recursion depth exceeded while decoding a JSON object")

        with patch.object(events_ingest.json, "loads", side_effect=boom):
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 400)
        self.assertEqual(self.read_events(), [])

        follow = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(follow["status"], 204)

    def test_parse_exceptions_in_handler_return_400(self):
        import events_ingest

        def boom(*_a, **_k):
            raise RuntimeError("parse exploded")

        with patch.object(events_ingest, "parse_event_body", side_effect=boom):
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 400)
        self.assertEqual(resp["body"], b"Bad Request")
        self.assertEqual(self.read_events(), [])
        follow = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(follow["status"], 204)

    def test_raw_double_slash_api_events_does_not_write(self):
        body = json.dumps({"event": "tool_view", "path": "/", "target": "json-formatter"}).encode("utf-8")
        raw = (
            b"POST //api/events HTTP/1.1\r\n"
            b"Host: 127.0.0.1\r\n"
            b"User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            b"(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36\r\n"
            b"CF-Connecting-IP: 203.0.113.10\r\n"
            b"Content-Type: application/json\r\n"
            + ("Content-Length: %d\r\n" % len(body)).encode("ascii")
            + b"Connection: close\r\n"
            b"\r\n"
            + body
        )
        data = self.raw_request(raw)
        status_line = data.split(b"\r\n", 1)[0]
        self.assertNotIn(b" 204 ", status_line + b" ")
        self.assertEqual(self.read_events(), [])

        for target in (
            "/api/events/",
            "/./api/events",
            "/api/%65vents",
            "http://127.0.0.1/api/events",
        ):
            raw = (
                ("POST %s HTTP/1.1\r\n" % target).encode("ascii")
                + b"Host: 127.0.0.1\r\n"
                b"User-Agent: Mozilla/5.0 Chrome/131.0.0.0 Safari/537.36\r\n"
                b"CF-Connecting-IP: 203.0.113.10\r\n"
                b"Content-Type: application/json\r\n"
                + ("Content-Length: %d\r\n" % len(body)).encode("ascii")
                + b"Connection: close\r\n"
                b"\r\n"
                + body
            )
            self.raw_request(raw)
            self.assertEqual(self.read_events(), [], target)

    def test_trace_and_connect_api_events_are_405(self):
        for method in (b"TRACE", b"CONNECT"):
            raw = (
                method
                + b" /api/events HTTP/1.1\r\n"
                b"Host: 127.0.0.1\r\n"
                b"Connection: close\r\n"
                b"\r\n"
            )
            data = self.raw_request(raw)
            header_blob = data.split(b"\r\n\r\n", 1)[0]
            status_line = header_blob.split(b"\r\n", 1)[0]
            self.assertIn(b" 405 ", status_line + b" ", method)
            self.assertIn(b"Allow: POST", header_blob)
            self.assertIn(b"Cache-Control: no-store", header_blob)
            self.assertIn(b"X-Robots-Tag: noindex, nofollow", header_blob)
        self.assertEqual(self.read_events(), [])

        other = self.raw_request(
            b"TRACE / HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n"
        )
        self.assertIn(b" 501 ", other.split(b"\r\n", 1)[0] + b" ")

    def test_nan_and_infinity_json_are_400_and_not_written(self):
        cases = [
            b'{"event":"tool_view","target":"json-formatter","path":"/","x":NaN}',
            b'{"event":"tool_view","target":"json-formatter","path":"/","x":Infinity}',
            b'{"event":"tool_view","target":"json-formatter","path":"/","x":-Infinity}',
        ]
        for body in cases:
            resp = self.post_event(body)
            self.assertEqual(resp["status"], 400, body)
            self.assert_api_headers(resp)
        self.assertEqual(self.read_events(), [])
        follow = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(follow["status"], 204)

    def test_events_body_read_connection_reset_is_silent(self):
        import serve

        self.assertEqual(type(self.httpd).__name__, "QuietThreadingHTTPServer")
        stderr = io.StringIO()
        escaped = []
        orig_handle = serve.Handler._handle_events

        def handle_with_reset(handler):
            real_rfile = handler.rfile

            class ResetReader:
                def read(self, n=-1):
                    raise ConnectionResetError("simulated client reset")

                def readline(self, *args, **kwargs):
                    return real_rfile.readline(*args, **kwargs)

                def __getattr__(self, name):
                    return getattr(real_rfile, name)

            handler.rfile = ResetReader()
            try:
                return orig_handle(handler)
            except Exception as exc:
                escaped.append(exc)
                raise

        with patch.object(serve.Handler, "_handle_events", handle_with_reset):
            with patch("sys.stderr", stderr):
                try:
                    self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
                except Exception:
                    pass
                time.sleep(0.15)

        self.assertEqual(escaped, [])
        err = stderr.getvalue()
        self.assertNotIn("Exception occurred", err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("ConnectionResetError", err)
        self.assertNotIn("127.0.0.1", err)
        self.assertNotIn(str(self.port), err)

        follow = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(follow["status"], 204)

    def test_server_handle_error_does_not_print_client_address(self):
        stderr = io.StringIO()
        try:
            raise RuntimeError("probe")
        except RuntimeError:
            with patch("sys.stderr", stderr):
                self.httpd.handle_error(None, ("198.51.100.88", 43210))
        err = stderr.getvalue()
        self.assertEqual(err, "")
        self.assertNotIn("198.51.100.88", err)
        self.assertNotIn("43210", err)
        self.assertNotIn("Exception occurred", err)
        self.assertNotIn("Traceback", err)

        called = {"n": 0}

        def fake_proxy(handler, parsed):
            called["n"] += 1
            handler.send_response(204)
            handler.send_header("Content-Length", "0")
            handler.end_headers()

        import serve

        with patch.object(serve.Handler, "_proxy_to_auth", fake_proxy):
            resp = self.request("GET", "/member")
        self.assertEqual(called["n"], 1)
        self.assertEqual(resp["status"], 204)

    def test_server_handle_error_records_sanitized_stats(self):
        stderr = io.StringIO()
        secret = "leak-me-disk-full-token"
        client = ("198.51.100.88", 43210)
        before = self.httpd.get_error_stats()
        try:
            raise ValueError(secret)
        except ValueError:
            with patch("sys.stderr", stderr):
                self.httpd.handle_error(None, client)
        err = stderr.getvalue()
        self.assertEqual(err, "")
        stats = self.httpd.get_error_stats()
        self.assertEqual(stats["count"], before["count"] + 1)
        self.assertTrue(stats["recent"])
        rec = stats["recent"][-1]
        self.assertEqual(set(rec.keys()), {"ts", "type"})
        self.assertEqual(rec["type"], "ValueError")
        self.assertRegex(rec["ts"], r"^\d{4}-\d{2}-\d{2}T")
        blob = json.dumps(stats)
        self.assertNotIn(secret, blob)
        self.assertNotIn("198.51.100.88", blob)
        self.assertNotIn("43210", blob)
        self.assertNotIn("Traceback", blob)
        self.assertNotIn("Cookie", blob)
        self.assertNotIn(secret, err)
        self.assertNotIn("198.51.100.88", err)
        self.assertNotIn("43210", err)

    def test_expired_event_logs_are_removed_on_write(self):
        import events_ingest

        events_ingest.reset_for_tests()
        directory = Path(self.events_dir)
        directory.mkdir(parents=True, exist_ok=True)
        today = datetime.now(timezone.utc).date()
        expired = (today - timedelta(days=91)).isoformat()
        keep_edge = (today - timedelta(days=90)).isoformat()
        recent = (today - timedelta(days=1)).isoformat()
        expired_path = directory / (expired + ".jsonl")
        edge_path = directory / (keep_edge + ".jsonl")
        recent_path = directory / (recent + ".jsonl")
        other_txt = directory / "notes.txt"
        other_bak = directory / (expired + ".jsonl.bak")
        other_name = directory / "events.jsonl"
        expired_path.write_text("{}\n", encoding="utf-8")
        edge_path.write_text("{}\n", encoding="utf-8")
        recent_path.write_text("{}\n", encoding="utf-8")
        other_txt.write_text("keep-me", encoding="utf-8")
        other_bak.write_text("keep-bak", encoding="utf-8")
        other_name.write_text("keep-name", encoding="utf-8")

        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertFalse(expired_path.exists())
        self.assertTrue(edge_path.is_file())
        self.assertTrue(recent_path.is_file())
        self.assertTrue(other_txt.is_file())
        self.assertEqual(other_txt.read_text(encoding="utf-8"), "keep-me")
        self.assertTrue(other_bak.is_file())
        self.assertTrue(other_name.is_file())
        self.assertTrue(self.today_log().is_file())

        expired_path.write_text("{}\n", encoding="utf-8")
        resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertTrue(expired_path.is_file(), "cleanup should run at most once per UTC day")

        for path in (expired_path, edge_path, recent_path, other_txt, other_bak, other_name):
            if path.exists():
                path.unlink()

    def test_cleanup_failure_still_returns_204(self):
        import events_ingest

        events_ingest.reset_for_tests()

        def boom(*_a, **_k):
            raise OSError("cleanup exploded")

        with patch.object(events_ingest.os, "listdir", side_effect=boom):
            resp = self.post_event({"event": "tool_view", "target": "json-formatter", "path": "/"})
        self.assertEqual(resp["status"], 204)
        self.assertEqual(self.read_events()[-1]["target"], "json-formatter")


class EventsSummaryCliTests(unittest.TestCase):
    def test_summary_separates_traffic_and_skips_bad_lines(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            day = "2026-12-25"
            path = Path(tmp) / (day + ".jsonl")
            rows = [
                {
                    "ts": "2026-12-25T01:00:00Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": "public",
                    "is_internal": False,
                    "internal_reason": None,
                },
                {
                    "ts": "2026-12-25T01:00:01Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": "internal",
                    "is_internal": True,
                    "internal_reason": "loopback",
                },
                {
                    "ts": "2026-12-25T01:00:02Z",
                    "event": "tool_use",
                    "target": "json-formatter",
                    "path": "/tools/json-formatter/",
                    "traffic": "bot",
                    "is_internal": True,
                    "internal_reason": "bot_ua",
                },
            ]
            with open(path, "w", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row) + "\n")
                f.write("not-json\n")
                f.write("{}\n")
            env = os.environ.copy()
            env["EINVOICE_EVENTS_DIR"] = tmp
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "events_summary.py"), "--summary", "--date", day, "--json"],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["totals"]["public"], 1)
            self.assertEqual(data["totals"]["internal"], 1)
            self.assertEqual(data["totals"]["bot"], 1)
            self.assertEqual(data["bad_lines"], 2)
            self.assertEqual(data["by_traffic"]["public"]["by_event"]["hero_cta_click"], 1)
            self.assertEqual(data["by_traffic"]["public"]["by_event_target"]["hero_cta_click\ttools"], 1)

    def test_missing_file_reports_zero(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            env = os.environ.copy()
            env["EINVOICE_EVENTS_DIR"] = tmp
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "events_summary.py"), "--summary", "--date", "2020-01-01", "--json"],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            # Spec now requires a qa total, including when the log file is missing.
            self.assertEqual(data["totals"], {"public": 0, "qa": 0, "internal": 0, "bot": 0})
            self.assertEqual(data.get("count", 0), 0)


class EventsBuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _ensure_public_build()

    def test_public_has_track_js_and_no_event_logs(self):
        public = ROOT / "public"
        self.assertTrue((public / "assets" / "track.js").is_file())
        events_public = public / "data" / "events"
        self.assertFalse(events_public.exists())
        html_files = list(public.rglob("*.html"))
        self.assertGreaterEqual(len(html_files), 30)
        for path in html_files:
            text = path.read_text(encoding="utf-8")
            self.assertIn("/assets/track.js", text, str(path))
            self.assertNotIn("data/events", text, str(path))

    def test_sitemap_line_and_no_d_label(self):
        sitemap = (ROOT / "public" / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(sitemap.count("<url>"), 40)
        public_text = []
        for path in (ROOT / "public").rglob("*"):
            if path.suffix in {".html", ".xml", ".txt", ".js", ".json"}:
                public_text.append(path.read_text(encoding="utf-8", errors="replace"))
        blob = "\n".join(public_text)
        self.assertIn("@583fspad", blob)
        self.assertNotIn("D補充說明", blob)

    def test_ecpay_logistics_seo_title_description_and_sitemap(self):
        html_path = ROOT / "public" / "articles" / "ecpay-logistics-cvs-tutorial" / "index.html"
        html = html_path.read_text(encoding="utf-8")
        title = "綠界物流超商取貨教學｜7-ELEVEN／全家貨態代碼、電子地圖與 API 串接"
        description = (
            "綠界物流超商取貨（7-ELEVEN、全家、萊爾富 B2C／C2C）串接教學："
            "整理常用貨態代碼（RtnCode）對照表、門市電子地圖（/Express/map）、"
            "建單（/Express/Create）、MD5 CheckMacValue 與 ServerReplyURL 通知驗證，"
            "附 Node.js、Python 範例。"
        )
        self.assertIn("<title>%s｜台灣發票金流串接筆記</title>" % title, html)
        self.assertIn('<meta name="description" content="%s">' % description, html)
        self.assertIn(
            '<link rel="canonical" href="https://einvoice.tmfdesk.com/articles/ecpay-logistics-cvs-tutorial/">',
            html,
        )
        self.assertIn("@583fspad", html)
        ld_blocks = []
        marker = '<script type="application/ld+json">'
        rest = html
        while marker in rest:
            rest = rest.split(marker, 1)[1]
            block, rest = rest.split("</script>", 1)
            ld_blocks.append(json.loads(block))
        self.assertGreaterEqual(len(ld_blocks), 2)
        types = {item.get("@type") for item in ld_blocks}
        self.assertIn("TechArticle", types)
        self.assertIn("BreadcrumbList", types)
        article = next(item for item in ld_blocks if item.get("@type") == "TechArticle")
        self.assertEqual(
            article.get("mainEntityOfPage"),
            "https://einvoice.tmfdesk.com/articles/ecpay-logistics-cvs-tutorial/",
        )
        sitemap = (ROOT / "public" / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(sitemap.count("<loc>"), 40)

    def test_track_js_does_not_read_field_values(self):
        for path in (ROOT / "static" / "track.js", ROOT / "public" / "assets" / "track.js"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(".value", text, str(path))
            self.assertNotIn("toolHasText", text, str(path))
            self.assertIn("LIVE_DEBOUNCE_MS", text)
            self.assertIn('kind !== "taxid" && kind !== "vat"', text)

    def test_track_js_sendbeacon_has_own_try_catch(self):
        text = (ROOT / "static" / "track.js").read_text(encoding="utf-8")
        send_fn = text.split("function send(", 1)[1].split("function recordToolUse", 1)[0]
        call = 'navigator.sendBeacon("/api/events"'
        self.assertIn(call, send_fn)
        beacon_idx = send_fn.index(call)
        before = send_fn[:beacon_idx]
        after = send_fn[beacon_idx:]
        self.assertIn("try", before)
        self.assertRegex(before[before.rfind("try"):], r"try\s*\{")
        self.assertRegex(after, r"catch\s*\(")
        self.assertLess(after.index("catch"), after.index("fetch("))
        self.assertIn("fetch(", send_fn)
        self.assertIn("target: target", send_fn)
        self.assertNotIn("if (target) payload.target = target;", send_fn)

        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const fetches = [];
const listeners = [];
const document = {
  referrer: "",
  addEventListener(type, fn) { if (type === "click") listeners.push(fn); },
  querySelector() { return { getAttribute() { return "json-formatter"; } }; }
};
const windowObj = {
  location: { pathname: "/tools/json-formatter/", href: "https://einvoice.tmfdesk.com/tools/json-formatter/", search: "", origin: "https://einvoice.tmfdesk.com" },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
};
const context = {
  document,
  window: windowObj,
  location: windowObj.location,
  localStorage: windowObj.localStorage,
  navigator: { sendBeacon() { throw new Error("beacon exploded"); } },
  fetch(url, opts) { fetches.push({ url, opts }); return Promise.resolve(); },
  Blob,
  URL,
  Date,
  JSON,
  decodeURIComponent,
  encodeURIComponent,
  setTimeout,
  clearTimeout
};
context.window = context;
context.document = document;
vm.createContext(context);
vm.runInContext(src, context);
if (!fetches.length) { console.error("fetch fallback missing"); process.exit(2); }
const body = JSON.parse(fetches[0].opts.body);
if (!Object.prototype.hasOwnProperty.call(body, "target") || body.target === "" || body.target == null) {
  console.error("missing or empty target sent", body);
  process.exit(3);
}
if (body.target !== "json-formatter") {
  console.error("unexpected target", body);
  process.exit(4);
}
if (fetches[0].opts.keepalive !== true) {
  console.error("keepalive missing", fetches[0].opts);
  process.exit(5);
}
console.log("ok");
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

    def test_track_js_does_not_parse_mailto_body(self):
        for path in (ROOT / "static" / "track.js", ROOT / "public" / "assets" / "track.js"):
            text = path.read_text(encoding="utf-8")
            lowered = text.lower()
            self.assertNotIn('get("body")', lowered, str(path))
            self.assertNotIn("get('body')", lowered, str(path))
            self.assertNotIn("searchparams", lowered, str(path))
            self.assertIn("data-inq-mail", text, str(path))
            self.assertIn("inquiry_mail", text, str(path))
            # Must not scan the whole mailto href (body lives after '?').
            self.assertNotIn('indexOf("starter%20kit")', text, str(path))
            self.assertNotIn("indexOf('starter%20kit')", text, str(path))

    def test_track_js_inq_mail_click_records_inquiry_mail(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const sent = [];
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
  const compound = sel.split(/(?=[.#\[])/);
  return compound.every(bit => !bit || matchOne(el, bit) || (bit[0] !== "." && bit[0] !== "#" && bit[0] !== "[" && el.tagName === bit.toUpperCase()));
}
function el(tag, attrs, parent) {
  const node = {
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    attrs: Object.assign({}, attrs || {}),
    parentElement: parent || null,
    children: [],
    getAttribute(name) { return this.attrs[name] != null ? String(this.attrs[name]) : null; },
    closest(sel) {
      let n = this;
      while (n) {
        if (matches(n, sel)) return n;
        n = n.parentElement;
      }
      return null;
    },
    contains(other) {
      let n = other;
      while (n) {
        if (n === this) return true;
        n = n.parentElement;
      }
      return false;
    }
  };
  if (parent) parent.children.push(node);
  return node;
}
const listeners = [];
const document = {
  referrer: "",
  addEventListener(type, fn) { if (type === "click") listeners.push(fn); },
  querySelector() { return null; }
};
const windowObj = {
  location: { pathname: "/services/", href: "https://einvoice.tmfdesk.com/services/", search: "", origin: "https://einvoice.tmfdesk.com" },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
};
const context = {
  document,
  window: windowObj,
  location: windowObj.location,
  localStorage: windowObj.localStorage,
  navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
  Blob,
  URL,
  Date,
  JSON,
  decodeURIComponent,
  encodeURIComponent,
  setTimeout,
  clearTimeout
};
context.window = context;
context.document = document;
vm.createContext(context);
vm.runInContext(src, context);
function click(target) {
  const ev = { target, key: "" };
  listeners.forEach(fn => fn(ev));
}
const secret = "USER-NOTE-SECRET-0912345678";
const mail = el("a", {
  href: "mailto:yixin0279@gmail.com?subject=" + encodeURIComponent("串接服務詢問") + "&body=" + encodeURIComponent("Starter Kit " + secret),
  "data-inq-mail": ""
});
click(mail);
if (!sent.length) { console.error("no beacon"); process.exit(2); }
Promise.resolve(sent[0].blob.text ? sent[0].blob.text() : sent[0].blob).then(text => {
  const payload = JSON.parse(String(text));
  if (payload.event !== "contact_click" || payload.target !== "inquiry_mail") {
    console.error("unexpected payload", payload);
    process.exit(3);
  }
  if (JSON.stringify(payload).indexOf(secret) >= 0) {
    console.error("secret leaked", payload);
    process.exit(4);
  }
  sent.length = 0;
  const kit = el("a", {
    href: "mailto:yixin0279@gmail.com?subject=%E9%A0%90%E8%B3%BC%EF%BC%9A%E9%9B%BB%E5%AD%90%E7%99%BC%E7%A5%A8%20Starter%20Kit"
  }, el("section", { id: "starter-kit" }));
  click(kit);
  if (!sent.length) { console.error("no starter kit beacon"); process.exit(5); }
  return sent[0].blob.text();
}).then(text => {
  const payload = JSON.parse(String(text));
  if (payload.event !== "starter_kit_click" || payload.target !== "starter_kit_mailto") {
    console.error("unexpected starter payload", payload);
    process.exit(6);
  }
  console.log("ok");
}).catch(err => { console.error(err); process.exit(7); });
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

    def test_track_js_skips_non_allowlisted_tool_targets(self):
        for path in (ROOT / "static" / "track.js", ROOT / "public" / "assets" / "track.js"):
            text = path.read_text(encoding="utf-8")
            self.assertIn("ecpay-checkmacvalue", text, str(path))
            self.assertIn("taiwan-vat-calculator", text, str(path))
            self.assertIn('"cmv"', text, str(path))
            self.assertIn('"vat"', text, str(path))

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
  const compound = sel.split(/(?=[.#\[])/);
  return compound.every(bit => !bit || matchOne(el, bit) || (bit[0] !== "." && bit[0] !== "#" && bit[0] !== "[" && el.tagName === bit.toUpperCase()));
}
function el(tag, attrs, parent) {
  const node = {
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    attrs: Object.assign({}, attrs || {}),
    parentElement: parent || null,
    children: [],
    getAttribute(name) { return this.attrs[name] != null ? String(this.attrs[name]) : null; },
    closest(sel) {
      let n = this;
      while (n) {
        if (matches(n, sel)) return n;
        n = n.parentElement;
      }
      return null;
    },
    contains(other) {
      let n = other;
      while (n) {
        if (n === this) return true;
        n = n.parentElement;
      }
      return false;
    }
  };
  if (parent) parent.children.push(node);
  return node;
}

function runCase(pathname, dataTool) {
  const sent = [];
  const listeners = { click: [] };
  const toolEl = dataTool ? el("div", { "data-tool": dataTool, "data-run": "" }) : null;
  const runBtn = toolEl ? el("button", { "data-run": "" }, toolEl) : null;
  const document = {
    referrer: "",
    addEventListener(type, fn) { if (type === "click") listeners.click.push(fn); },
    querySelector(sel) { return sel === "[data-tool]" ? toolEl : null; }
  };
  const windowObj = {
    location: { pathname, href: "https://einvoice.tmfdesk.com" + pathname, search: "", origin: "https://einvoice.tmfdesk.com" },
    localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
  };
  const context = {
    document,
    window: windowObj,
    location: windowObj.location,
    localStorage: windowObj.localStorage,
    navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
    Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  if (runBtn) listeners.click.forEach(fn => fn({ target: runBtn, key: "" }));
  return sent;
}

function payloadOf(item) {
  return item.blob.text ? item.blob.text() : Promise.resolve(String(item.blob));
}

(async function () {
  const badPath = await Promise.all(runCase("/tools/not-a-real-tool/", "evil-tool").map(payloadOf));
  if (badPath.length) {
    console.error("non-allowlisted path/data-tool sent", badPath);
    process.exit(2);
  }
  const badCode = await Promise.all(runCase("/", "0912345678").map(payloadOf));
  if (badCode.length) {
    console.error("non-allowlisted data-tool sent", badCode);
    process.exit(3);
  }
  const good = runCase("/tools/json-formatter/", "jsonfmt");
  if (!good.length) {
    console.error("allowlisted tool did not send");
    process.exit(4);
  }
  const payloads = await Promise.all(good.map(payloadOf));
  const parsed = payloads.map(text => JSON.parse(String(text)));
  if (!parsed.some(p => p.event === "tool_view" && p.target === "json-formatter")) {
    console.error("missing allowlisted tool_view", parsed);
    process.exit(5);
  }
  if (!parsed.some(p => p.event === "tool_use" && p.target === "json-formatter")) {
    console.error("missing allowlisted tool_use", parsed);
    process.exit(6);
  }
  if (parsed.some(p => (p.event === "tool_view" || p.event === "tool_use") && p.target === "not-a-real-tool")) {
    console.error("bad target leaked", parsed);
    process.exit(7);
  }
  const codeOnly = runCase("/", "cmv");
  const codePayloads = await Promise.all(codeOnly.map(payloadOf));
  const codeParsed = codePayloads.map(text => JSON.parse(String(text)));
  if (!codeParsed.some(p => p.event === "tool_view" && p.target === "cmv")) {
    console.error("allowlisted data-tool fallback missing", codeParsed);
    process.exit(8);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(9); });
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

    def test_track_js_live_tools_listen_input_not_change(self):
        text = (ROOT / "static" / "track.js").read_text(encoding="utf-8")
        self.assertIn('d.addEventListener("input", onLiveInput, true);', text)
        self.assertNotIn('d.addEventListener("change", onLiveInput, true);', text)

        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const sent = [];
const listeners = {};
let now = 1000000;
const timers = [];
function setTimeoutFake(fn, ms) {
  const id = timers.length + 1;
  timers.push({ id, fn, at: now + (ms || 0) });
  return id;
}
function clearTimeoutFake(id) {
  const i = timers.findIndex(t => t.id === id);
  if (i >= 0) timers.splice(i, 1);
}
function advance(ms) {
  now += ms;
  const due = timers.filter(t => t.at <= now).sort((a, b) => a.at - b.at);
  for (let i = timers.length - 1; i >= 0; i--) {
    if (timers[i].at <= now) timers.splice(i, 1);
  }
  due.forEach(t => t.fn());
}
function matches(el, sel) {
  if (!el || el.nodeType !== 1) return false;
  return sel.split(",").map(s => s.trim()).some(part => matchOne(el, part));
}
function matchOne(el, sel) {
  const attr = /^\[([^=\]]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]+)))?\]$/.exec(sel);
  if (attr) {
    const name = attr[1];
    if (el.attrs[name] == null) return false;
    const want = attr[2] || attr[3] || attr[4];
    return want == null || String(el.attrs[name]) === want;
  }
  return el.tagName === String(sel).toUpperCase();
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
const toolEl = el("div", { "data-tool": "taxid" });
const inputEl = el("input", { id: "twid-single" }, toolEl);
const document = {
  referrer: "",
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  querySelector(sel) { return sel === "[data-tool]" ? toolEl : null; }
};
const windowObj = {
  location: { pathname: "/tools/taiwan-taxid-carrier/", href: "https://einvoice.tmfdesk.com/tools/taiwan-taxid-carrier/", search: "", origin: "https://einvoice.tmfdesk.com" },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
};
const context = {
  document,
  window: windowObj,
  location: windowObj.location,
  localStorage: windowObj.localStorage,
  navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
  Blob, URL, Date: { now() { return now; } }, JSON,
  decodeURIComponent, encodeURIComponent,
  setTimeout: setTimeoutFake, clearTimeout: clearTimeoutFake
};
context.window = context;
context.document = document;
vm.createContext(context);
vm.runInContext(src, context);
if ((listeners.change || []).length) {
  console.error("live tracker still listens to change", listeners.change.length);
  process.exit(2);
}
(listeners.input || []).forEach(fn => fn({ target: inputEl, type: "input" }));
advance(1500);
(async function () {
  const afterInput = await Promise.all(sent.map(item => item.blob.text()));
  const uses = afterInput.map(t => JSON.parse(String(t))).filter(p => p.event === "tool_use");
  if (uses.length !== 1) {
    console.error("expected one tool_use after input debounce", uses);
    process.exit(3);
  }
  advance(2100);
  (listeners.change || []).forEach(fn => fn({ target: inputEl, type: "change" }));
  advance(1500);
  const afterChange = await Promise.all(sent.map(item => item.blob.text()));
  const uses2 = afterChange.map(t => JSON.parse(String(t))).filter(p => p.event === "tool_use");
  if (uses2.length !== 1) {
    console.error("change after blur duplicated tool_use", uses2);
    process.exit(4);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(5); });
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

    def test_track_js_records_plain_enter_on_errcodes_search_input(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const sent = [];
const listeners = {};
let now = 2000000;
function matches(el, sel) {
  if (!el || el.nodeType !== 1) return false;
  return sel.split(",").map(s => s.trim()).some(part => matchOne(el, part));
}
function matchOne(el, sel) {
  const attr = /^\[([^=\]]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]+)))?\]$/.exec(sel);
  if (attr) {
    const name = attr[1];
    if (el.attrs[name] == null) return false;
    const want = attr[2] || attr[3] || attr[4];
    return want == null || String(el.attrs[name]) === want;
  }
  return el.tagName === String(sel).toUpperCase();
}
function el(tag, attrs, parent) {
  return {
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
    },
    contains(other) {
      let n = other;
      while (n) {
        if (n === this) return true;
        n = n.parentElement;
      }
      return false;
    }
  };
}
const toolEl = el("div", { "data-tool": "errcodes" });
const inputEl = el("input", { id: "err-q", type: "search" }, toolEl);
const areaEl = el("textarea", { id: "json-in" }, toolEl);
const document = {
  referrer: "",
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  querySelector(sel) { return sel === "[data-tool]" ? toolEl : null; }
};
const windowObj = {
  location: { pathname: "/tools/api-error-codes/", href: "https://einvoice.tmfdesk.com/tools/api-error-codes/", search: "", origin: "https://einvoice.tmfdesk.com" },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
};
const context = {
  document,
  window: windowObj,
  location: windowObj.location,
  localStorage: windowObj.localStorage,
  navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
  Blob, URL, Date: { now() { return now; } }, JSON,
  decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
};
context.window = context;
context.document = document;
vm.createContext(context);
vm.runInContext(src, context);
function key(target, extra) {
  const ev = Object.assign({ target, key: "Enter", ctrlKey: false, metaKey: false, shiftKey: false }, extra || {});
  (listeners.keydown || []).forEach(fn => fn(ev));
}
function uses() {
  return Promise.all(sent.map(item => item.blob.text())).then(texts => texts.map(t => JSON.parse(String(t))).filter(p => p.event === "tool_use"));
}
(async function () {
  sent.length = 0;
  key(areaEl);
  if ((await uses()).length) {
    console.error("textarea Enter recorded tool_use");
    process.exit(2);
  }
  key(inputEl, { shiftKey: true });
  if ((await uses()).length) {
    console.error("Shift+Enter on input recorded tool_use");
    process.exit(3);
  }
  key(inputEl);
  let got = await uses();
  if (got.length !== 1 || got[0].target !== "api-error-codes") {
    console.error("plain Enter on tool input did not record", got);
    process.exit(4);
  }
  key(inputEl);
  got = await uses();
  if (got.length !== 1) {
    console.error("same-tool 2s cooldown missed", got);
    process.exit(5);
  }
  now += 2100;
  key(areaEl, { ctrlKey: true });
  got = await uses();
  if (got.length !== 2) {
    console.error("Ctrl+Enter on textarea should still record", got);
    process.exit(6);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(7); });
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

    def test_track_js_plain_enter_only_records_errcodes_search(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const sent = [];
const listeners = {};
let now = 3000000;
function matches(el, sel) {
  if (!el || el.nodeType !== 1) return false;
  return sel.split(",").map(s => s.trim()).some(part => matchOne(el, part));
}
function matchOne(el, sel) {
  const attr = /^\[([^=\]]+)(?:=(?:"([^"]*)"|'([^']*)'|([^\]]+)))?\]$/.exec(sel);
  if (attr) {
    const name = attr[1];
    if (el.attrs[name] == null) return false;
    const want = attr[2] || attr[3] || attr[4];
    return want == null || String(el.attrs[name]) === want;
  }
  return el.tagName === String(sel).toUpperCase();
}
function el(tag, attrs, parent) {
  return {
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    id: (attrs && attrs.id) || "",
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
}
const errTool = el("div", { "data-tool": "errcodes" });
const errInput = el("input", { id: "err-q", type: "search" }, errTool);
const taxidTool = el("div", { "data-tool": "taxid" });
const taxidInput = el("input", { id: "twid-single" }, taxidTool);
const jsonTool = el("div", { "data-tool": "jsonfmt" });
const jsonInput = el("input", { id: "json-q" }, jsonTool);
const jsonArea = el("textarea", { id: "json-in" }, jsonTool);
const document = {
  referrer: "",
  addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
  querySelector(sel) { return sel === "[data-tool]" ? errTool : null; }
};
const windowObj = {
  location: { pathname: "/tools/api-error-codes/", href: "https://einvoice.tmfdesk.com/tools/api-error-codes/", search: "", origin: "https://einvoice.tmfdesk.com" },
  localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
};
const context = {
  document,
  window: windowObj,
  location: windowObj.location,
  localStorage: windowObj.localStorage,
  navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
  Blob, URL, Date: { now() { return now; } }, JSON,
  decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
};
context.window = context;
context.document = document;
vm.createContext(context);
vm.runInContext(src, context);
function key(target, extra) {
  const ev = Object.assign({ target, key: "Enter", ctrlKey: false, metaKey: false, shiftKey: false }, extra || {});
  (listeners.keydown || []).forEach(fn => fn(ev));
}
function uses() {
  return Promise.all(sent.map(item => item.blob.text())).then(texts => texts.map(t => JSON.parse(String(t))).filter(p => p.event === "tool_use"));
}
(async function () {
  sent.length = 0;
  key(taxidInput);
  key(jsonInput);
  key(jsonArea);
  if ((await uses()).length) {
    console.error("plain Enter on non-errcodes tool recorded tool_use", await uses());
    process.exit(2);
  }
  key(errInput);
  let got = await uses();
  if (got.length !== 1 || got[0].target !== "api-error-codes") {
    console.error("plain Enter on #err-q did not record", got);
    process.exit(3);
  }
  now += 2100;
  key(taxidInput, { ctrlKey: true });
  got = await uses();
  if (got.length !== 2) {
    console.error("Ctrl+Enter on other tool input should record", got);
    process.exit(4);
  }
  now += 2100;
  key(jsonArea, { metaKey: true });
  got = await uses();
  if (got.length !== 3) {
    console.error("Meta+Enter on textarea should still record", got);
    process.exit(5);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(6); });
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

    def test_track_js_allowlist_rejects_inherited_object_keys(self):
        text = (ROOT / "static" / "track.js").read_text(encoding="utf-8")
        self.assertTrue(
            "Object.create(null)" in text
            or "Object.prototype.hasOwnProperty.call" in text,
            "allowlist must not use inherited object property lookup",
        )
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");

function matches(el, sel) {
  if (!el || el.nodeType !== 1) return false;
  return sel.split(",").map(s => s.trim()).some(part => matchOne(el, part));
}
function matchOne(el, sel) {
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
    },
    contains(other) {
      let n = other;
      while (n) {
        if (n === this) return true;
        n = n.parentElement;
      }
      return false;
    }
  };
  return node;
}

function runCase(pathname, dataTool) {
  const sent = [];
  const listeners = { click: [] };
  const toolEl = dataTool ? el("div", { "data-tool": dataTool }) : null;
  const runBtn = toolEl ? el("button", { "data-run": "" }, toolEl) : null;
  const document = {
    referrer: "",
    addEventListener(type, fn) { if (type === "click") listeners.click.push(fn); },
    querySelector(sel) { return sel === "[data-tool]" ? toolEl : null; }
  };
  const windowObj = {
    location: { pathname, href: "https://einvoice.tmfdesk.com" + pathname, search: "", origin: "https://einvoice.tmfdesk.com" },
    localStorage: { getItem() { return null; }, setItem() {}, removeItem() {} }
  };
  const context = {
    document, window: windowObj, location: windowObj.location, localStorage: windowObj.localStorage,
    navigator: { sendBeacon(url, blob) { sent.push({ url, blob }); return true; } },
    Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  if (runBtn) listeners.click.forEach(fn => fn({ target: runBtn, key: "" }));
  return sent;
}

(async function () {
  for (const bad of ["constructor", "toString", "valueOf", "hasOwnProperty"]) {
    const sent = runCase("/tools/" + bad + "/", bad);
    const payloads = await Promise.all(sent.map(item => item.blob.text()));
    const parsed = payloads.map(text => JSON.parse(String(text)));
    if (parsed.some(p => p.event === "tool_view" || p.event === "tool_use")) {
      console.error("inherited key accepted", bad, parsed);
      process.exit(2);
    }
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(3); });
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


def _assert_no_pii(test, row):
    test.assertTrue(set(row) <= ALLOWED_LOG_KEYS, row)
    lowered = {str(k).lower() for k in row}
    test.assertFalse(lowered & PII_LOG_KEYS, row)
    blob = json.dumps(row)
    test.assertNotIn("203.0.113.10", blob)
    test.assertNotIn(BROWSER_UA, blob)
    test.assertNotIn("curl/8.5.0", blob)


class EventsQaIsolationTests(EventServerMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmpdir = tempfile.TemporaryDirectory(dir="/tmp")
        cls._start_server(cls._tmpdir.name)

    @classmethod
    def tearDownClass(cls):
        cls._stop_server()
        cls._tmpdir.cleanup()
        os.environ.pop("EINVOICE_EVENTS_DIR", None)

    def setUp(self):
        import events_ingest

        events_ingest.reset_for_tests()
        log = self.today_log()
        if log.exists():
            log.unlink()

    def test_x_qa_traffic_header_variants_mark_qa(self):
        payload = {"event": "tool_view", "target": "json-formatter", "path": "/"}
        cases = (
            {"X-QA-Traffic": "1"},
            {"X-QA-Traffic": "true"},
            {"X-QA-Traffic": "TRUE"},
            {"X-QA-Traffic": " True "},
            {"x-qa-traffic": "1"},
            {"X-Qa-Traffic": "  True"},
        )
        for headers in cases:
            resp = self.post_event(payload, headers=headers)
            self.assertEqual(resp["status"], 204, headers)
            row = self.read_events()[-1]
            self.assertEqual(row["traffic_type"], "qa", headers)
            self.assertEqual(row["traffic"], "internal", headers)
            self.assertTrue(row["is_internal"], headers)
            self.assertEqual(row["internal_reason"], "qa_header", headers)
            _assert_no_pii(self, row)

    def test_payload_qa_true_marks_qa_and_keeps_allowlisted_source(self):
        resp = self.post_event(
            {
                "event": "tool_view",
                "target": "json-formatter",
                "path": "/",
                "qa": True,
                "internal": True,
                "qa_source": "session",
            }
        )
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic_type"], "qa")
        self.assertEqual(row["traffic"], "internal")
        self.assertTrue(row["is_internal"])
        self.assertEqual(row["internal_reason"], "qa_client")
        self.assertEqual(row.get("qa_source"), "session")
        _assert_no_pii(self, row)

        resp = self.post_event(
            {
                "event": "tool_view",
                "target": "json-formatter",
                "path": "/",
                "qa": True,
                "qa_source": "not-allowed",
                "user_agent": BROWSER_UA,
            }
        )
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic_type"], "qa")
        self.assertNotIn("qa_source", row)
        self.assertNotIn("user_agent", row)
        _assert_no_pii(self, row)

    def test_qa_and_other_bot_user_agents_set_traffic_type(self):
        payload = {"event": "tool_view", "target": "cmv", "path": "/"}
        qa_uas = (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 Playwright",
            "Mozilla/5.0 Puppeteer",
            "curl/8.5.0",
        )
        for ua in qa_uas:
            resp = self.post_event(payload, headers={"User-Agent": ua})
            self.assertEqual(resp["status"], 204, ua)
            row = self.read_events()[-1]
            self.assertEqual(row["traffic_type"], "qa", ua)
            self.assertEqual(row["traffic"], "bot", ua)
            self.assertTrue(row["is_internal"], ua)
            self.assertEqual(row["internal_reason"], "bot_ua", ua)
            _assert_no_pii(self, row)

        resp = self.post_event(
            payload,
            headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
        )
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic_type"], "bot")
        self.assertEqual(row["traffic"], "bot")
        self.assertTrue(row["is_internal"])
        _assert_no_pii(self, row)

    def test_real_visitor_is_public_and_not_internal(self):
        resp = self.post_event({"event": "hero_cta_click", "target": "tools", "path": "/"})
        self.assertEqual(resp["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic"], "public")
        self.assertEqual(row["traffic_type"], "public")
        self.assertFalse(row["is_internal"])
        self.assertIsNone(row["internal_reason"])
        self.assertEqual((row["traffic_type"] == "public"), (row["is_internal"] is False))
        _assert_no_pii(self, row)

    def test_classify_traffic_remains_three_tuple_and_adds_type(self):
        import events_ingest

        traffic, is_internal, reason = events_ingest.classify_traffic(
            headers={"User-Agent": "curl/8.5.0", "CF-Connecting-IP": "198.51.100.1"},
            peer="203.0.113.9",
            client_internal=False,
        )
        self.assertEqual((traffic, is_internal, reason), ("bot", True, "bot_ua"))

        details = events_ingest.classify_traffic_details(
            headers={"User-Agent": "curl/8.5.0", "CF-Connecting-IP": "198.51.100.1"},
            peer="203.0.113.9",
            client_internal=False,
        )
        self.assertEqual(details[0], "bot")
        self.assertEqual(details[3], "qa")

        details = events_ingest.classify_traffic_details(
            headers={"User-Agent": BROWSER_UA, "CF-Connecting-IP": "198.51.100.1", "X-QA-Traffic": "true"},
            peer="203.0.113.9",
        )
        self.assertEqual(details[3], "qa")
        self.assertTrue(details[1])

        parsed = events_ingest.parse_event_body(
            json.dumps(
                {
                    "event": "tool_view",
                    "target": "json-formatter",
                    "path": "/",
                    "qa": True,
                    "qa_source": "webdriver",
                    "ua": "secret-ua",
                }
            ).encode("utf-8")
        )
        self.assertTrue(parsed["qa"])
        self.assertEqual(parsed["qa_source"], "webdriver")
        self.assertNotIn("ua", parsed)

    def test_non_public_rows_are_internal_and_public_is_not(self):
        payload = {"event": "tool_view", "target": "json-formatter", "path": "/"}
        cases = (
            ({}, None, "public", False),
            ({"X-Internal-Test": "1"}, None, "internal", True),
            ({"X-QA-Traffic": "1"}, None, "qa", True),
            ({"User-Agent": "curl/8.5.0"}, None, "qa", True),
            ({"User-Agent": "Googlebot/2.1"}, None, "bot", True),
        )
        for headers, body_extra, expect_type, expect_internal in cases:
            body = dict(payload)
            if body_extra:
                body.update(body_extra)
            resp = self.post_event(body, headers=headers)
            self.assertEqual(resp["status"], 204, headers)
            row = self.read_events()[-1]
            self.assertEqual(row["traffic_type"], expect_type, headers)
            self.assertEqual(row["is_internal"], expect_internal, headers)
            self.assertEqual(row["traffic_type"] == "public", row["is_internal"] is False, headers)

    def test_curl_user_agent_variants_are_qa_and_internal(self):
        payload = {"event": "tool_view", "target": "json-formatter", "path": "/"}
        for ua in ("curl", "curl 8.5.0", "CURL/8"):
            resp = self.post_event(payload, headers={"User-Agent": ua})
            self.assertEqual(resp["status"], 204, ua)
            row = self.read_events()[-1]
            self.assertEqual(row["traffic_type"], "qa", ua)
            self.assertTrue(row["is_internal"], ua)
            self.assertNotEqual(row["traffic"], "public", ua)
            self.assertEqual(row["traffic_type"] == "public", row["is_internal"] is False, ua)
            _assert_no_pii(self, row)
        curl_slash = self.post_event(payload, headers={"User-Agent": "curl/8.5.0"})
        self.assertEqual(curl_slash["status"], 204)
        row = self.read_events()[-1]
        self.assertEqual(row["traffic_type"], "qa")
        self.assertEqual(row["traffic"], "bot")
        self.assertTrue(row["is_internal"])
        self.assertEqual(row["traffic_type"] == "public", row["is_internal"] is False)


class EventsQaSummaryTests(unittest.TestCase):
    def test_summary_prefers_traffic_type_and_excludes_qa_from_public(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            day = "2026-12-24"
            path = Path(tmp) / (day + ".jsonl")
            rows = [
                {
                    "ts": "2026-12-24T01:00:00Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": "public",
                    "traffic_type": "public",
                    "is_internal": False,
                    "internal_reason": None,
                },
                {
                    "ts": "2026-12-24T01:00:01Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": "internal",
                    "traffic_type": "qa",
                    "is_internal": True,
                    "internal_reason": "qa_client",
                },
                {
                    "ts": "2026-12-24T01:00:02Z",
                    "event": "tool_use",
                    "target": "json-formatter",
                    "path": "/tools/json-formatter/",
                    "traffic": "bot",
                    "is_internal": True,
                    "internal_reason": "bot_ua",
                },
                {
                    "ts": "2026-12-24T01:00:03Z",
                    "event": "contact_click",
                    "target": "line",
                    "path": "/services/",
                    "traffic": "public",
                    "is_internal": True,
                    "internal_reason": "client_flag",
                },
                {
                    "ts": "2026-12-24T01:00:04Z",
                    "event": "tool_view",
                    "target": "cmv",
                    "path": "/",
                    "traffic": "mystery",
                    "traffic_type": "unknown",
                    "is_internal": False,
                },
            ]
            with open(path, "w", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row) + "\n")
            env = os.environ.copy()
            env["EINVOICE_EVENTS_DIR"] = tmp
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "events_summary.py"), "--summary", "--date", day, "--json"],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["totals"]["public"], 1)
            self.assertEqual(data["totals"]["qa"], 1)
            self.assertEqual(data["totals"]["internal"], 1)
            self.assertEqual(data["totals"]["bot"], 1)
            self.assertEqual(data["bad_lines"], 1)
            self.assertEqual(data["by_traffic"]["public"]["by_event"]["hero_cta_click"], 1)
            self.assertNotIn("contact_click", data["by_traffic"]["public"]["by_event"])

            text_proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "events_summary.py"), "--summary", "--date", day],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(text_proc.returncode, 0, text_proc.stderr)
            text = text_proc.stdout
            self.assertIn("public 1", text)
            self.assertIn("qa 1", text)
            self.assertIn("internal 1", text)
            self.assertIn("bot 1", text)
            self.assertRegex(text, r"(?i)excluded")

    def test_summary_survives_unhashable_traffic_fields(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
            day = "2026-12-25"
            path = Path(tmp) / (day + ".jsonl")
            rows = [
                {
                    "ts": "2026-12-25T01:00:00Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": "public",
                    "traffic_type": "public",
                    "is_internal": False,
                },
                {
                    "ts": "2026-12-25T01:00:01Z",
                    "event": "tool_view",
                    "target": "json-formatter",
                    "path": "/",
                    "traffic": "internal",
                    "traffic_type": "qa",
                    "is_internal": True,
                },
                {
                    "ts": "2026-12-25T01:00:02Z",
                    "event": "tool_use",
                    "target": "json-formatter",
                    "path": "/tools/json-formatter/",
                    "traffic": "public",
                    "traffic_type": [],
                    "is_internal": False,
                },
                {
                    "ts": "2026-12-25T01:00:03Z",
                    "event": "contact_click",
                    "target": "line",
                    "path": "/services/",
                    "traffic": "bot",
                    "traffic_type": {},
                    "is_internal": True,
                },
                {
                    "ts": "2026-12-25T01:00:04Z",
                    "event": "tool_view",
                    "target": "cmv",
                    "path": "/",
                    "traffic": [],
                    "is_internal": False,
                },
                {
                    "ts": "2026-12-25T01:00:05Z",
                    "event": "hero_cta_click",
                    "target": "tools",
                    "path": "/",
                    "traffic": [],
                    "traffic_type": [],
                    "is_internal": False,
                },
            ]
            with open(path, "w", encoding="utf-8") as f:
                for row in rows:
                    f.write(json.dumps(row) + "\n")
            env = os.environ.copy()
            env["EINVOICE_EVENTS_DIR"] = tmp
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "events_summary.py"), "--summary", "--date", day, "--json"],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data["totals"]["public"], 2)
            self.assertEqual(data["totals"]["qa"], 1)
            self.assertEqual(data["totals"]["internal"], 0)
            self.assertEqual(data["totals"]["bot"], 1)
            self.assertEqual(data["count"], 4)
            self.assertEqual(data["bad_lines"], 2)
            self.assertEqual(data["by_traffic"]["public"]["by_event"]["hero_cta_click"], 1)
            self.assertEqual(data["by_traffic"]["public"]["by_event"]["tool_use"], 1)
            self.assertEqual(data["by_traffic"]["qa"]["by_event"]["tool_view"], 1)
            self.assertEqual(data["by_traffic"]["bot"]["by_event"]["contact_click"], 1)


class EventsQaTrackJsTests(unittest.TestCase):
    def _run_track(self, script):
        proc = subprocess.run(
            ["node", "-e", script, str(ROOT / "static" / "track.js")],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr + proc.stdout)
        self.assertIn("ok", proc.stdout)

    def test_qa_and_internal_query_flags_persist_and_clear(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");

function memoryStorage(seed) {
  const data = Object.assign({}, seed || {});
  return {
    data,
    getItem(k) { return Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null; },
    setItem(k, v) { data[k] = String(v); },
    removeItem(k) { delete data[k]; }
  };
}

function load(search, local, session, extraNav) {
  const sent = [];
  const consoleErrors = [];
  const localStorage = local;
  const sessionStorage = session;
  const document = {
    referrer: "",
    addEventListener() {},
    querySelector() { return { getAttribute() { return "json-formatter"; } }; }
  };
  const windowObj = {
    location: {
      pathname: "/tools/json-formatter/",
      href: "https://einvoice.tmfdesk.com/tools/json-formatter/" + search,
      search: search,
      origin: "https://einvoice.tmfdesk.com"
    },
    localStorage,
    sessionStorage
  };
  const navigator = Object.assign({
    userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    webdriver: false,
    sendBeacon(url, blob) { sent.push({ url, blob }); return true; }
  }, extraNav || {});
  const context = {
    document, window: windowObj, location: windowObj.location,
    localStorage, sessionStorage, navigator, Blob, URL, Date, JSON,
    decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout,
    console: { error() { consoleErrors.push(Array.prototype.slice.call(arguments)); }, log() {}, warn() {} }
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  return { sent, consoleErrors, localStorage, sessionStorage };
}

function payloadOf(item) {
  return item.blob.text ? item.blob.text() : Promise.resolve(String(item.blob));
}

(async function () {
  const local = memoryStorage();
  const session = memoryStorage();
  let loaded = load("?qa=1", local, session);
  if (loaded.consoleErrors.length) { console.error("console error on qa=1", loaded.consoleErrors); process.exit(2); }
  if (session.getItem("tmf_qa_traffic") !== "1") { console.error("qa=1 did not set sessionStorage"); process.exit(3); }
  let payloads = await Promise.all(loaded.sent.map(payloadOf));
  let parsed = payloads.map(t => JSON.parse(String(t)));
  if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
    console.error("qa=1 payload missing flags", parsed); process.exit(4);
  }
  if (parsed.some(p => p.qa_source && ["qa_param","session","stored","webdriver","headless_ua"].indexOf(p.qa_source) < 0)) {
    console.error("qa_source not allowlisted", parsed); process.exit(5);
  }
  if (parsed.some(p => JSON.stringify(p).toLowerCase().indexOf("mozilla") >= 0)) {
    console.error("raw UA leaked", parsed); process.exit(6);
  }

  loaded = load("", local, session);
  payloads = await Promise.all(loaded.sent.map(payloadOf));
  parsed = payloads.map(t => JSON.parse(String(t)));
  if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
    console.error("sessionStorage did not persist QA across navigation", parsed); process.exit(7);
  }

  loaded = load("?qa=0", local, session);
  if (session.getItem("tmf_qa_traffic") === "1") { console.error("qa=0 did not clear sessionStorage"); process.exit(8); }
  payloads = await Promise.all(loaded.sent.map(payloadOf));
  parsed = payloads.map(t => JSON.parse(String(t)));
  if (parsed.some(p => p.qa === true || p.internal === true)) {
    console.error("qa=0 still marked QA", parsed); process.exit(9);
  }

  loaded = load("?internal=1", local, session);
  if (local.getItem("tmf_internal") !== "1") { console.error("internal=1 did not set localStorage"); process.exit(10); }
  if (session.getItem("tmf_qa_traffic") !== "1") { console.error("internal=1 did not set sessionStorage"); process.exit(11); }
  payloads = await Promise.all(loaded.sent.map(payloadOf));
  parsed = payloads.map(t => JSON.parse(String(t)));
  if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
    console.error("internal=1 payload missing flags", parsed); process.exit(12);
  }

  loaded = load("", local, session);
  payloads = await Promise.all(loaded.sent.map(payloadOf));
  parsed = payloads.map(t => JSON.parse(String(t)));
  if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
    console.error("internal session did not persist", parsed); process.exit(13);
  }

  loaded = load("?internal=0", local, session);
  if (local.getItem("tmf_internal") === "1") { console.error("internal=0 did not clear localStorage"); process.exit(14); }
  if (session.getItem("tmf_qa_traffic") === "1") { console.error("internal=0 did not clear sessionStorage"); process.exit(15); }

  local.setItem("tmf_internal", "1");
  loaded = load("", local, session);
  payloads = await Promise.all(loaded.sent.map(payloadOf));
  parsed = payloads.map(t => JSON.parse(String(t)));
  if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
    console.error("localStorage tmf_internal no longer marks traffic", parsed); process.exit(16);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(17); });
"""
        self._run_track(script)

    def test_storage_throwing_does_not_break_tracking(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");
const sent = [];
function boomStorage() {
  return {
    getItem() { throw new Error("privacy"); },
    setItem() { throw new Error("privacy"); },
    removeItem() { throw new Error("privacy"); }
  };
}
const document = {
  referrer: "",
  addEventListener() {},
  querySelector() { return { getAttribute() { return "json-formatter"; } }; }
};
const windowObj = {
  location: {
    pathname: "/tools/json-formatter/",
    href: "https://einvoice.tmfdesk.com/tools/json-formatter/?qa=1",
    search: "?qa=1",
    origin: "https://einvoice.tmfdesk.com"
  },
  localStorage: boomStorage(),
  sessionStorage: boomStorage()
};
const context = {
  document, window: windowObj, location: windowObj.location,
  localStorage: windowObj.localStorage, sessionStorage: windowObj.sessionStorage,
  navigator: {
    userAgent: "Mozilla/5.0 Chrome/131.0.0.0 Safari/537.36",
    sendBeacon(url, blob) { sent.push({ url, blob }); return true; }
  },
  Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout,
  console: { error() { console.error("tracker logged"); process.exit(2); }, log() {}, warn() {} }
};
context.window = context;
context.document = document;
vm.createContext(context);
try { vm.runInContext(src, context); } catch (e) { console.error("threw", e); process.exit(3); }
if (!sent.length) { console.error("privacy mode blocked event send"); process.exit(4); }
console.log("ok");
"""
        self._run_track(script)

    def test_webdriver_and_headless_user_agents_mark_qa(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");

function memoryStorage() {
  const data = {};
  return {
    getItem(k) { return Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null; },
    setItem(k, v) { data[k] = String(v); },
    removeItem(k) { delete data[k]; }
  };
}

function load(nav) {
  const sent = [];
  const document = {
    referrer: "",
    addEventListener() {},
    querySelector() { return { getAttribute() { return "json-formatter"; } }; }
  };
  const windowObj = {
    location: {
      pathname: "/tools/json-formatter/",
      href: "https://einvoice.tmfdesk.com/tools/json-formatter/",
      search: "",
      origin: "https://einvoice.tmfdesk.com"
    },
    localStorage: memoryStorage(),
    sessionStorage: memoryStorage()
  };
  const context = {
    document, window: windowObj, location: windowObj.location,
    localStorage: windowObj.localStorage, sessionStorage: windowObj.sessionStorage,
    navigator: Object.assign({ sendBeacon(url, blob) { sent.push({ url, blob }); return true; } }, nav),
    Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  return sent;
}

function payloadOf(item) {
  return item.blob.text ? item.blob.text() : Promise.resolve(String(item.blob));
}

(async function () {
  const cases = [
    { webdriver: true, userAgent: "Mozilla/5.0 Chrome/131.0.0.0 Safari/537.36" },
    { userAgent: "Mozilla/5.0 HeadlessChrome/120.0.0.0" },
    { userAgent: "Mozilla/5.0 Playwright" },
    { userAgent: "Mozilla/5.0 Puppeteer" },
    { userAgent: "curl/8.5.0" }
  ];
  for (const nav of cases) {
    const sent = load(nav);
    const payloads = await Promise.all(sent.map(payloadOf));
    const parsed = payloads.map(t => JSON.parse(String(t)));
    if (!parsed.length || parsed.some(p => p.qa !== true || p.internal !== true)) {
      console.error("client QA detection failed", nav, parsed); process.exit(2);
    }
    if (parsed.some(p => p.userAgent || p.ua)) {
      console.error("raw UA field sent", parsed); process.exit(3);
    }
  }
  const normal = load({ userAgent: "Mozilla/5.0 Chrome/131.0.0.0 Safari/537.36", webdriver: false });
  const payloads = await Promise.all(normal.map(payloadOf));
  const parsed = payloads.map(t => JSON.parse(String(t)));
  if (parsed.some(p => p.qa === true || p.internal === true)) {
    console.error("normal browser marked QA", parsed); process.exit(4);
  }
  console.log("ok");
})().catch(err => { console.error(err); process.exit(5); });
"""
        self._run_track(script)

    def test_fetch_fallback_sends_qa_header_only_when_qa(self):
        script = r"""
const fs = require("fs");
const vm = require("vm");
const src = fs.readFileSync(process.argv[1], "utf8");

function memoryStorage(seed) {
  const data = Object.assign({}, seed || {});
  return {
    getItem(k) { return Object.prototype.hasOwnProperty.call(data, k) ? data[k] : null; },
    setItem(k, v) { data[k] = String(v); },
    removeItem(k) { delete data[k]; }
  };
}

function load(search, sessionSeed) {
  const fetches = [];
  const document = {
    referrer: "",
    addEventListener() {},
    querySelector() { return { getAttribute() { return "json-formatter"; } }; }
  };
  const windowObj = {
    location: {
      pathname: "/tools/json-formatter/",
      href: "https://einvoice.tmfdesk.com/tools/json-formatter/" + search,
      search: search,
      origin: "https://einvoice.tmfdesk.com"
    },
    localStorage: memoryStorage(),
    sessionStorage: memoryStorage(sessionSeed)
  };
  const context = {
    document, window: windowObj, location: windowObj.location,
    localStorage: windowObj.localStorage, sessionStorage: windowObj.sessionStorage,
    navigator: {
      userAgent: "Mozilla/5.0 Chrome/131.0.0.0 Safari/537.36",
      sendBeacon() { return false; }
    },
    fetch(url, opts) { fetches.push({ url, opts }); return Promise.resolve(); },
    Blob, URL, Date, JSON, decodeURIComponent, encodeURIComponent, setTimeout, clearTimeout
  };
  context.window = context;
  context.document = document;
  vm.createContext(context);
  vm.runInContext(src, context);
  return fetches;
}

const qaFetches = load("?qa=1");
if (!qaFetches.length) { console.error("QA fetch fallback missing"); process.exit(2); }
const qaHeaders = qaFetches[0].opts.headers || {};
if (qaHeaders["X-QA-Traffic"] !== "1" && qaHeaders["x-qa-traffic"] !== "1") {
  console.error("QA fetch missing X-QA-Traffic", qaHeaders); process.exit(3);
}
const qaBody = JSON.parse(qaFetches[0].opts.body);
if (qaBody.qa !== true || qaBody.internal !== true) {
  console.error("QA fetch payload missing flags", qaBody); process.exit(4);
}

const publicFetches = load("");
if (!publicFetches.length) { console.error("public fetch fallback missing"); process.exit(5); }
const publicHeaders = publicFetches[0].opts.headers || {};
if (publicHeaders["X-QA-Traffic"] || publicHeaders["x-qa-traffic"]) {
  console.error("public fetch sent QA header", publicHeaders); process.exit(6);
}
const publicBody = JSON.parse(publicFetches[0].opts.body);
if (publicBody.qa === true || publicBody.internal === true) {
  console.error("public fetch marked QA", publicBody); process.exit(7);
}
console.log("ok");
"""
        self._run_track(script)


if __name__ == "__main__":
    unittest.main(verbosity=2)
