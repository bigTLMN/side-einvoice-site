#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清除正式站未版本化圖示在 Cloudflare 的舊快取。

來源站已對這些網址送 no-store 與 includeSubDomains，但邊緣若仍保存舊的
max-age=86400 物件，HIT 會繼續吐出過期標頭。部署成功後應清掉這些鍵。

環境變數（擇一即可）：
  CLOUDFLARE_API_TOKEN 或 CF_API_TOKEN
  CLOUDFLARE_ZONE_ID 或 CF_ZONE_ID（省略時以 tmfdesk.com 查 zone）

用法：
  python3 tools/purge_cdn_cache.py
  python3 tools/purge_cdn_cache.py --dry-run
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://einvoice.tmfdesk.com"
ZONE_NAME = "tmfdesk.com"
API = "https://api.cloudflare.com/client/v4"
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


def purge_urls():
    return [BASE + path for path in PURGE_PATHS]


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


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    urls = purge_urls()
    if "--dry-run" in argv:
        print(json.dumps({"files": urls}, ensure_ascii=False, indent=2))
        return 0
    _load_env_files()
    token = _env_first("CLOUDFLARE_API_TOKEN", "CF_API_TOKEN")
    if not token:
        print("略過 CDN 清除：未設定 CLOUDFLARE_API_TOKEN 或 CF_API_TOKEN")
        return 0
    try:
        zone_id = resolve_zone_id(token)
        result = purge(token, zone_id, urls)
    except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, ValueError, KeyError) as exc:
        print("CDN 清除失敗：" + str(exc), file=sys.stderr)
        return 1
    if not result.get("success"):
        print("CDN 清除失敗：" + json.dumps(result, ensure_ascii=False), file=sys.stderr)
        return 1
    print("已清除 %d 個圖示快取鍵" % len(urls))
    return 0


if __name__ == "__main__":
    sys.exit(main())
