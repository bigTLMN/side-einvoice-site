#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清除正式站未版本化圖示在 Cloudflare 的舊快取。

來源站已對這些網址送 no-store 與 includeSubDomains，但邊緣若仍保存舊的
max-age=86400 物件，HIT 會繼續吐出過期標頭。部署成功後應清掉這些鍵，
並確認正式站回應已換成新標頭。缺少清除權杖時不可假裝成功。

環境變數（擇一即可）：
  CLOUDFLARE_API_TOKEN 或 CF_API_TOKEN
  CLOUDFLARE_ZONE_ID 或 CF_ZONE_ID（省略時以 tmfdesk.com 查 zone）

用法：
  python3 tools/purge_cdn_cache.py
  python3 tools/purge_cdn_cache.py --dry-run
  python3 tools/purge_cdn_cache.py --verify
  python3 tools/purge_cdn_cache.py --verify-only
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://einvoice.tmfdesk.com"
ZONE_NAME = "tmfdesk.com"
API = "https://api.cloudflare.com/client/v4"
HSTS = "max-age=31536000; includeSubDomains"
ENV_FILES = (
    os.path.join(ROOT, ".cloudflare.env"),
    os.path.join(os.path.expanduser("~"), ".config", "einvoice", "cloudflare.env"),
)
PURGE_PATHS = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
    "/assets/favicon.ico",
    "/assets/favicon-32x32.png",
    "/assets/og.png",
    "/apple-touch-icon.png",
    "/icon-192.png",
    "/icon-512.png",
    "/favicon.ico",
    "/favicon-32x32.png",
    "/og.png",
)
VERIFY_PATHS = (
    "/assets/apple-touch-icon.png",
    "/assets/icon-192.png",
    "/assets/icon-512.png",
    "/assets/favicon.svg",
)
LIVE_UA = "einvoice-cdn-purge/1.0"


def purge_urls():
    return [BASE + path for path in PURGE_PATHS]


def verify_urls():
    return [BASE + path for path in VERIFY_PATHS]


def _load_env_files():
    for path in ENV_FILES:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as fh:
                lines = fh.readlines()
        except OSError:
            continue
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("'").strip('"')
            if key and key not in os.environ:
                os.environ[key] = value


def _env_first(*names):
    for name in names:
        value = os.environ.get(name)
        if value and str(value).strip():
            return str(value).strip()
    return ""


def _request_json(url, token, payload=None, method=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method=method or ("POST" if data is not None else "GET"),
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
    return json.loads(raw.decode("utf-8"))


def resolve_zone_id(token):
    zone_id = _env_first("CLOUDFLARE_ZONE_ID", "CF_ZONE_ID")
    if zone_id:
        return zone_id
    query = urllib.parse.urlencode({"name": ZONE_NAME})
    data = _request_json(API + "/zones?" + query, token)
    results = data.get("result") or []
    if not data.get("success") or not results:
        raise RuntimeError("找不到 Cloudflare zone：" + ZONE_NAME)
    return results[0]["id"]


def purge(token, zone_id, urls):
    return _request_json(
        API + "/zones/" + zone_id + "/purge_cache",
        token,
        payload={"files": list(urls)},
        method="POST",
    )


def _header(resp, name):
    headers = getattr(resp, "headers", None)
    if headers is not None:
        value = headers.get(name)
        if value:
            return value
        value = headers.get(name.lower())
        if value:
            return value
    getter = getattr(resp, "getheader", None)
    if getter:
        return getter(name) or getter(name.lower()) or ""
    return ""


def inspect_live_headers(url):
    req = urllib.request.Request(url, headers={"User-Agent": LIVE_UA})
    with urllib.request.urlopen(req, timeout=30) as resp:
        resp.read()
        return {
            "hsts": _header(resp, "Strict-Transport-Security"),
            "cache": _header(resp, "Cache-Control"),
            "etag": _header(resp, "ETag"),
            "cf": _header(resp, "CF-Cache-Status"),
        }


def live_headers_ok(info):
    hsts = info.get("hsts") or ""
    cache = (info.get("cache") or "").lower()
    if HSTS not in hsts:
        return False
    if "max-age=86400" in cache:
        return False
    if "no-store" not in cache and "must-revalidate" not in cache:
        return False
    return True


def verify_live_icons(attempts=5, pause=2):
    last_problems = []
    for attempt in range(attempts):
        problems = []
        for url in verify_urls():
            try:
                info = inspect_live_headers(url)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
                problems.append("%s 讀取失敗：%s" % (url, exc))
                continue
            if not live_headers_ok(info):
                problems.append(
                    "%s 仍是舊快取 hsts=%s cache=%s etag=%s cf=%s"
                    % (url, info.get("hsts"), info.get("cache"), info.get("etag"), info.get("cf"))
                )
        if not problems:
            return []
        last_problems = problems
        if attempt + 1 < attempts:
            time.sleep(pause)
    return last_problems


def _purge_with_token(token):
    zone_id = resolve_zone_id(token)
    result = purge(token, zone_id, purge_urls())
    if not result.get("success"):
        raise RuntimeError(json.dumps(result, ensure_ascii=False))
    print("已清除 %d 個圖示快取鍵" % len(purge_urls()))
    return 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    urls = purge_urls()
    if "--dry-run" in argv:
        print(json.dumps({"files": urls}, ensure_ascii=False, indent=2))
        return 0
    verify_only = "--verify-only" in argv
    verify = verify_only or "--verify" in argv
    if not verify_only:
        _load_env_files()
        token = _env_first("CLOUDFLARE_API_TOKEN", "CF_API_TOKEN")
        if not token:
            print("CDN 清除失敗：未設定 CLOUDFLARE_API_TOKEN 或 CF_API_TOKEN", file=sys.stderr)
            if not verify:
                return 1
        else:
            try:
                _purge_with_token(token)
            except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, ValueError, KeyError) as exc:
                print("CDN 清除失敗：" + str(exc), file=sys.stderr)
                if not verify:
                    return 1
    if verify:
        problems = verify_live_icons()
        if problems:
            for item in problems:
                print(item, file=sys.stderr)
            print("正式站未版本化圖示仍帶舊的 HSTS／快取標頭", file=sys.stderr)
            return 1
        print("正式站未版本化圖示標頭已更新")
    return 0


if __name__ == "__main__":
    sys.exit(main())
