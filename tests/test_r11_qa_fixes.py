#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""第 11 輪 QA：未版本化圖示 CDN 舊快取不得在清除被略過時仍宣告成功。"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import purge_cdn_cache  # noqa: E402

HSTS = "max-age=31536000; includeSubDomains"
BARE_ASSET_IMAGES = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
)
DEPLOY_SCRIPT = ROOT / "deploy.sh"
WORKER_SCRIPT = ROOT / "workers" / "bare-asset-icons.js"


class _FakeResp:
    def __init__(self, payload, status=200, headers=None):
        if isinstance(payload, bytes):
            self._payload = payload
        else:
            self._payload = json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = headers or {}

    def read(self):
        return self._payload

    def getheader(self, name, default=None):
        for key, value in self.headers.items():
            if key.lower() == name.lower():
                return value
        return default

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _stale_headers():
    return {
        "Strict-Transport-Security": "max-age=31536000",
        "Cache-Control": "public, max-age=86400",
        "CF-Cache-Status": "HIT",
        "ETag": 'W/"16720-1798556425939326915"',
    }


def _fresh_headers():
    return {
        "Strict-Transport-Security": HSTS,
        "Cache-Control": "no-store",
        "CDN-Cache-Control": "no-store",
        "CF-Cache-Status": "BYPASS",
        "ETag": 'W/"16720-1798556425939326915-6"',
    }


class CdnPurgeR11Tests(unittest.TestCase):
    def test_missing_credentials_do_not_count_as_successful_purge(self):
        env = {
            "CLOUDFLARE_API_TOKEN": "",
            "CF_API_TOKEN": "",
            "CLOUDFLARE_ZONE_ID": "",
            "CF_ZONE_ID": "",
        }
        with patch.dict("os.environ", env, clear=False):
            with patch.object(purge_cdn_cache, "_load_env_files", lambda: None):
                rc = purge_cdn_cache.main([])
        self.assertNotEqual(rc, 0)

    def test_verify_fails_when_bare_asset_headers_are_still_stale(self):
        def fake_urlopen(req, timeout=0):
            return _FakeResp(b"icon", headers=_stale_headers())

        with patch("urllib.request.urlopen", fake_urlopen):
            with patch.object(purge_cdn_cache.time, "sleep", lambda *_: None):
                rc = purge_cdn_cache.main(["--verify-only"])
        self.assertNotEqual(rc, 0)

    def test_verify_passes_when_bare_asset_headers_match_origin_policy(self):
        def fake_urlopen(req, timeout=0):
            return _FakeResp(b"icon", headers=_fresh_headers())

        with patch("urllib.request.urlopen", fake_urlopen):
            rc = purge_cdn_cache.main(["--verify-only"])
        self.assertEqual(rc, 0)

    def test_deploy_verifies_live_icon_headers_after_purge(self):
        text = DEPLOY_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("purge_cdn_cache.py", text)
        self.assertIn("--verify", text)
        self.assertLess(text.find("purge_cdn_cache.py"), text.rfind("--verify") + 1)

    def test_worker_covers_the_four_bare_asset_image_paths(self):
        self.assertTrue(WORKER_SCRIPT.is_file(), "缺少 workers/bare-asset-icons.js")
        text = WORKER_SCRIPT.read_text(encoding="utf-8")
        for path in BARE_ASSET_IMAGES:
            self.assertIn(path, text, path)
        self.assertIn("includeSubDomains", text)


if __name__ == "__main__":
    unittest.main()
