#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""驗證 iPhone 主畫面圖示與 favicon（static/ 來源與建置後 public/）。

用法：python3 tools/verify_app_icons.py   （請先執行 build.py）
全部通過印出 PASS；否則列出錯誤並以非零狀態結束。
"""
import json
import os
import re
import struct
import sys
from html.parser import HTMLParser

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")
PUBLIC = os.path.join(ROOT, "public")
PNG_SIG = b"\x89PNG\r\n\x1a\n"
ICO_SIZES = {16, 32, 48}
with open(os.path.join(ROOT, "site.json"), encoding="utf-8") as _sf:
    TOUCH_HREF = "/apple-touch-icon.png?v=" + str(json.load(_sf).get("asset_version", "1"))

errors = []


def fail(msg):
    errors.append(msg)


def ihdr(data):
    """回傳 (width, height, bit_depth, color_type)；不是合法 PNG 回傳 None。"""
    if data[:8] != PNG_SIG or len(data) < 33 or data[12:16] != b"IHDR":
        return None
    w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
    return w, h, depth, ctype


def check_png(path, size, opaque):
    label = os.path.relpath(path, ROOT)
    if not os.path.isfile(path):
        fail("%s：檔案不存在" % label)
        return
    with open(path, "rb") as f:
        data = f.read()
    hdr = ihdr(data)
    if hdr is None:
        fail("%s：不是 PNG" % label)
        return
    w, h, depth, ctype = hdr
    if (w, h) != (size, size):
        fail("%s：尺寸 %dx%d，應為 %dx%d" % (label, w, h, size, size))
    if depth != 8 or ctype != 6:
        fail("%s：bit depth=%d color type=%d，應為 8-bit RGBA（8/6）" % (label, depth, ctype))
    if opaque:
        with Image.open(path) as im:
            lo, hi = im.convert("RGBA").getchannel("A").getextrema()
        if lo != 255:
            fail("%s：有非不透明像素（alpha 最小值 %d）" % (label, lo))


def check_ico(path):
    label = os.path.relpath(path, ROOT)
    if not os.path.isfile(path):
        fail("%s：檔案不存在" % label)
        return
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 6:
        fail("%s：檔案過短" % label)
        return
    reserved, typ, count = struct.unpack("<HHH", data[:6])
    if reserved != 0 or typ != 1:
        fail("%s：ICONDIR 不正確（reserved=%d type=%d）" % (label, reserved, typ))
        return
    if len(data) < 6 + 16 * count:
        fail("%s：ICONDIRENTRY 不完整" % label)
        return
    seen = set()
    for i in range(count):
        bw, bh, _, _, _, _, size, off = struct.unpack("<BBBBHHII", data[6 + 16 * i:22 + 16 * i])
        dim_w, dim_h = bw or 256, bh or 256
        frame = data[off:off + size]
        if off + size > len(data):
            fail("%s：影格 %d 超出檔案範圍" % (label, i))
            continue
        hdr = ihdr(frame)
        if hdr is None:
            fail("%s：影格 %d（%dx%d）不是 PNG（可能為 BMP）" % (label, i, dim_w, dim_h))
            continue
        w, h, depth, ctype = hdr
        if (w, h) != (dim_w, dim_h):
            fail("%s：影格 %d 目錄寫 %dx%d，PNG 實際 %dx%d" % (label, i, dim_w, dim_h, w, h))
        if depth != 8 or ctype != 6:
            fail("%s：影格 %d（%dx%d）bit depth=%d color type=%d，應為 8/6" % (label, i, w, h, depth, ctype))
        seen.add(w)
    if seen != ICO_SIZES:
        fail("%s：影格尺寸 %s，應為 %s" % (label, sorted(seen), sorted(ICO_SIZES)))


class HeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_head = False
        self.done = False
        self.links = []
        self.metas = []

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        if tag == "head":
            self.in_head = True
        elif self.in_head and tag == "link":
            self.links.append(dict(attrs))
        elif self.in_head and tag == "meta":
            self.metas.append(dict(attrs))

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
            self.done = True


def check_html(path):
    label = os.path.relpath(path, ROOT)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if not re.search(r"<head[\s>]", text, re.I):
        fail("%s：找不到 <head>" % label)
        return
    p = HeadParser()
    p.feed(text)
    touch = [l for l in p.links if (l.get("rel") or "").lower().split() == ["apple-touch-icon"]]
    if not any(l.get("href") == TOUCH_HREF and l.get("sizes") == "180x180" for l in touch):
        fail("%s：<head> 缺少 apple-touch-icon（href=%s sizes=180x180）" % (label, TOUCH_HREF))
    if not any(m.get("name") == "apple-mobile-web-app-title" and (m.get("content") or "").strip() for m in p.metas):
        fail("%s：<head> 缺少 apple-mobile-web-app-title" % label)


def main():
    for base in (STATIC, PUBLIC):
        check_png(os.path.join(base, "apple-touch-icon.png"), 180, opaque=True)
        check_png(os.path.join(base, "favicon-32x32.png"), 32, opaque=False)
        check_ico(os.path.join(base, "favicon.ico"))

    pages = 0
    if os.path.isdir(PUBLIC):
        for dp, _, fs in os.walk(PUBLIC):
            for fn in fs:
                if fn.endswith(".html"):
                    check_html(os.path.join(dp, fn))
                    pages += 1
    if pages == 0:
        fail("public/ 內找不到任何 HTML（請先執行 build.py）")

    if errors:
        for e in errors:
            print("FAIL:", e)
        print("共 %d 項錯誤" % len(errors))
        sys.exit(1)
    print("檢查 %d 個 HTML 頁面、static/ 與 public/ 根目錄各 3 個圖示檔" % pages)
    print("PASS")


if __name__ == "__main__":
    main()
