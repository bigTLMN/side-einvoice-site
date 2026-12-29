#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 10 輪 QA：未版本化 /assets/ 圖示的 HSTS 與 CDN 舊快取清除。"""
from __future__ import annotations

import json
import socket
import sys
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import serve  # noqa: E402

HSTS = "max-age=31536000; includeSubDomains"
BARE_ASSET_IMAGES = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
)
PURGE_SCRIPT = ROOT / "tools" / "purge_cdn_cache.py"
DEPLOY_SCRIPT = ROOT / "deploy.sh"


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _header_values(resp, name):
    return [v for k, v in resp["raw_headers"] if k.lower() == name.lower()]


class BareAssetImageHstsR10Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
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

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def request(self, method, path, headers=None):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        result = {
            "status": resp.status,
            "body": data,
            "raw_headers": list(resp.getheaders()),
        }
        conn.close()
        return result

    def test_bare_asset_images_send_include_subdomains_and_no_store(self):
        self.assertEqual(serve.SITE_HSTS, HSTS)
        for path in BARE_ASSET_IMAGES:
            resp = self.request("GET", path)
            self.assertEqual(resp["status"], 200, path)
            self.assertEqual(_header_values(resp, "Strict-Transport-Security"), [HSTS], path)
            cache = ",".join(_header_values(resp, "Cache-Control")).lower()
            self.assertIn("no-store", cache, path)
            self.assertNotIn("max-age=86400", cache, path)
            self.assertIn("no-store", ",".join(_header_values(resp, "CDN-Cache-Control")).lower(), path)
            self.assertIn(
                "no-store",
                ",".join(_header_values(resp, "Cloudflare-CDN-Cache-Control")).lower(),
                path,
            )
            etag = _header_values(resp, "ETag")
            self.assertTrue(etag, path)
            self.assertIn(str(serve.STATIC_ETAG_GENERATION), etag[0], path)


class CdnPurgeR10Tests(unittest.TestCase):
    def test_purge_script_lists_the_four_bare_asset_image_urls(self):
        self.assertTrue(PURGE_SCRIPT.is_file(), "缺少 tools/purge_cdn_cache.py")
        sys.path.insert(0, str(ROOT / "tools"))
        import purge_cdn_cache  # noqa: E402

        urls = purge_cdn_cache.purge_urls()
        for path in BARE_ASSET_IMAGES:
            self.assertIn("https://einvoice.tmfdesk.com" + path, urls, path)
        blob = json.dumps(urls)
        self.assertNotIn("本文由 AI 協助生成", blob)

    def test_deploy_purges_cdn_after_origin_is_healthy(self):
        text = DEPLOY_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("purge_cdn_cache.py", text)
        self.assertLess(text.find("einvoice-site.service"), text.find("purge_cdn_cache.py"))
        self.assertNotIn("本文由 AI 協助生成", text)

    def test_purge_posts_exact_file_urls_when_credentials_exist(self):
        sys.path.insert(0, str(ROOT / "tools"))
        import purge_cdn_cache  # noqa: E402

        captured = {}

        def fake_urlopen(req, timeout=0):
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = json.loads(req.data.decode("utf-8"))

            class Resp:
                status = 200

                def read(self):
                    return b'{"success":true}'

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            return Resp()

        env = {
            "CLOUDFLARE_API_TOKEN": "test-token",
            "CLOUDFLARE_ZONE_ID": "zone123",
        }
        with patch.dict("os.environ", env, clear=False):
            with patch("urllib.request.urlopen", fake_urlopen):
                rc = purge_cdn_cache.main([])
        self.assertEqual(rc, 0)
        self.assertEqual(
            captured["url"],
            "https://api.cloudflare.com/client/v4/zones/zone123/purge_cache",
        )
        files = captured["body"]["files"]
        for path in BARE_ASSET_IMAGES:
            self.assertIn("https://einvoice.tmfdesk.com" + path, files, path)
        auth = captured["headers"].get("Authorization") or captured["headers"].get("authorization")
        self.assertEqual(auth, "Bearer test-token")


if __name__ == "__main__":
    unittest.main()
