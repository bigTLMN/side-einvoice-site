#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""由原始方形圖示產生 iPhone 主畫面圖示與 favicon（輸出到 static/）。

用法：python3 tools/make_app_icons.py [原始圖路徑]
預設原始圖：/home/tedliu/ai-bridge/outputs/images/einvoice_icon_raw.png

輸出：
  static/apple-touch-icon.png  180x180 RGBA，完全不透明、滿版
  static/favicon-32x32.png     32x32 RGBA
  static/favicon.ico           16/32/48 三個影格，每個影格皆為 8-bit RGBA PNG
"""
import io
import os
import struct
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC = os.path.join(ROOT, "static")
DEFAULT_SRC = "/home/tedliu/ai-bridge/outputs/images/einvoice_icon_raw.png"
ICO_SIZES = (16, 32, 48)
# 邊緣若有與底色差異過大的雜訊（白邊、細線），最多往內裁掉這個比例
MAX_TRIM_RATIO = 0.04
EDGE_TOLERANCE = 40


def _median_color(pixels):
    chans = list(zip(*pixels))
    return tuple(sorted(c)[len(c) // 2] for c in chans)


def _is_clean_line(pixels, bg):
    """整條邊線的像素有 98% 以上接近底色才算乾淨。"""
    ok = sum(1 for p in pixels if max(abs(p[i] - bg[i]) for i in range(3)) <= EDGE_TOLERANCE)
    return ok >= len(pixels) * 0.98


def load_full_bleed(path):
    """讀入原始圖，壓平到不透明 RGB，裁掉邊緣雜訊並取正方形。"""
    rgba = Image.open(path).convert("RGBA")
    w, h = rgba.size
    px = rgba.load()
    # 以距邊緣約 2% 處一圈的不透明像素中位數當作底色
    m = max(1, min(w, h) // 50)
    ring = [px[x, m] for x in range(m, w - m)] + [px[x, h - 1 - m] for x in range(m, w - m)]
    ring += [px[m, y] for y in range(m, h - m)] + [px[w - 1 - m, y] for y in range(m, h - m)]
    ring = [p[:3] for p in ring if p[3] == 255] or [(0, 0, 0)]
    bg = _median_color(ring)

    # 透明區一律壓到底色，避免輸出出現透明或白邊
    im = Image.new("RGB", (w, h), bg)
    im.paste(rgba, mask=rgba.getchannel("A"))
    px = im.load()

    max_trim = int(min(w, h) * MAX_TRIM_RATIO)
    left, top, right, bottom = 0, 0, w, h
    while left < max_trim and not _is_clean_line([px[left, y] for y in range(h)], bg):
        left += 1
    while w - right < max_trim and not _is_clean_line([px[right - 1, y] for y in range(h)], bg):
        right -= 1
    while top < max_trim and not _is_clean_line([px[x, top] for x in range(w)], bg):
        top += 1
    while h - bottom < max_trim and not _is_clean_line([px[x, bottom - 1] for x in range(w)], bg):
        bottom -= 1

    side = min(right - left, bottom - top)
    cx, cy = (left + right) // 2, (top + bottom) // 2
    box = (cx - side // 2, cy - side // 2, cx - side // 2 + side, cy - side // 2 + side)
    if box != (0, 0, w, h):
        print("裁切邊緣：%r -> %r" % ((0, 0, w, h), box))
    return im.crop(box)


def render(src, size):
    """Lanczos 縮放後轉為 8-bit RGBA，alpha 全為 255。"""
    out = src.resize((size, size), Image.Resampling.LANCZOS).convert("RGBA")
    out.putalpha(255)
    return out


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()
    # IHDR：bit depth 在 offset 24、color type 在 offset 25
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[24] != 8 or data[25] != 6:
        raise SystemExit("PNG 不是 8-bit RGBA：depth=%d type=%d" % (data[24], data[25]))
    return data


def build_ico(frames):
    """frames: [(size, png_bytes)]，自行組 ICONDIR + ICONDIRENTRY，每筆指向 PNG。"""
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = len(header) + 16 * len(frames)
    entries, blobs = [], []
    for size, data in frames:
        dim = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(data), offset))
        blobs.append(data)
        offset += len(data)
    return header + b"".join(entries) + b"".join(blobs)


def main():
    src_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SRC
    if not os.path.isfile(src_path):
        raise SystemExit("找不到原始圖：%s" % src_path)
    src = load_full_bleed(src_path)
    os.makedirs(STATIC, exist_ok=True)

    outputs = {
        "apple-touch-icon.png": png_bytes(render(src, 180)),
        "favicon-32x32.png": png_bytes(render(src, 32)),
        "favicon.ico": build_ico([(s, png_bytes(render(src, s))) for s in ICO_SIZES]),
    }
    for name, data in outputs.items():
        with open(os.path.join(STATIC, name), "wb") as f:
            f.write(data)
        print("寫入 static/%s（%d bytes）" % (name, len(data)))


if __name__ == "__main__":
    main()
