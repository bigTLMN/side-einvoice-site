# -*- coding: utf-8 -*-
"""抓取公開 Atom／RSS／HTML 來源；fixture 模式只讀本機檔。"""
from __future__ import annotations

import html as html_lib
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET

ATOM_NS = {"a": "http://www.w3.org/2005/Atom"}


def _text(el):
    if el is None:
        return ""
    return "".join(el.itertext()).strip()


def _parse_date(value):
    if not value:
        return ""
    value = value.strip()
    try:
        if value.endswith("Z"):
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(value)
        return dt.date().isoformat()
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.date().isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    m = re.search(r"(20\d{2})[-/年](\d{1,2})[-/月](\d{1,2})", value)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return ""


def parse_atom(xml_text, source):
    root = ET.fromstring(xml_text)
    items = []
    entries = root.findall("a:entry", ATOM_NS)
    if not entries:
        entries = root.findall("entry")
    for entry in entries:
        title = _text(entry.find("a:title", ATOM_NS)) or _text(entry.find("title"))
        link = ""
        for ln in entry.findall("a:link", ATOM_NS) + entry.findall("link"):
            href = ln.attrib.get("href") or (ln.text or "")
            if href:
                link = href
                if ln.attrib.get("rel", "alternate") == "alternate":
                    break
        updated = (
            _text(entry.find("a:updated", ATOM_NS))
            or _text(entry.find("updated"))
            or _text(entry.find("a:published", ATOM_NS))
            or _text(entry.find("published"))
        )
        summary = (
            _text(entry.find("a:content", ATOM_NS))
            or _text(entry.find("a:summary", ATOM_NS))
            or _text(entry.find("content"))
            or _text(entry.find("summary"))
            or _text(entry.find("description"))
        )
        summary = html_lib.unescape(re.sub(r"<[^>]+>", " ", summary))
        summary = re.sub(r"\s+", " ", summary).strip()
        if not title or not link:
            continue
        items.append(_item(source, title, link, summary, _parse_date(updated)))
    if items:
        return items
    # RSS 2.0 fallback
    channel = root.find("channel")
    if channel is None:
        return []
    for entry in channel.findall("item"):
        title = _text(entry.find("title"))
        link = _text(entry.find("link"))
        summary = html_lib.unescape(re.sub(r"<[^>]+>", " ", _text(entry.find("description"))))
        published = _parse_date(_text(entry.find("pubDate")))
        if title and link:
            items.append(_item(source, title, link, summary, published))
    return items


def parse_html_listing(html_text, source):
    """從公開列表頁抽出帶日期的標題連結；抽不到就退回單筆頁面摘要。"""
    items = []
    # 財政部列表常見：日期 + 標題連結
    for m in re.finditer(
        r"(20\d{2}[-/年]\d{1,2}[-/月]\d{1,2}日?)\s*</[^>]+>\s*(?:<[^>]+>\s*)*<a[^>]+href=\"([^\"]+)\"[^>]*>(.*?)</a>",
        html_text,
        flags=re.S | re.I,
    ):
        title = html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(3))).strip()
        href = html_lib.unescape(m.group(2)).strip()
        if href.startswith("/"):
            href = urllib.request.urljoin(source["url"], href)
        if title and href.startswith("http"):
            items.append(_item(source, title, href, title, _parse_date(m.group(1))))
    if items:
        return items[:20]
    title_m = re.search(r"<title>(.*?)</title>", html_text, flags=re.S | re.I)
    title = html_lib.unescape(re.sub(r"<[^>]+>", "", title_m.group(1))).strip() if title_m else source["name"]
    text = html_lib.unescape(re.sub(r"<script[\s\S]*?</script>", " ", html_text, flags=re.I))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()[:800]
    return [_item(source, title or source["name"], source["url"], text, "")]


def _item(source, title, url, summary, published):
    return {
        "id": "%s:%s" % (source["id"], url),
        "source_id": source["id"],
        "source_name": source["name"],
        "title": title.strip(),
        "url": url.strip(),
        "summary": (summary or "").strip(),
        "published": published or "",
        "category": source.get("category") or "other",
        "provider": source.get("provider") or "",
        "profile": source.get("profile") or "auto",
    }


def fetch_url(url, user_agent, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    return raw.decode(charset, errors="replace")


def load_fixture(fixture_dir):
    path = os.path.join(fixture_dir, "items.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data["items"] if isinstance(data, dict) else data
    out = []
    for item in items:
        out.append({
            "id": item.get("id") or item["url"],
            "source_id": item.get("source_id") or "fixture",
            "source_name": item.get("source_name") or "fixture",
            "title": item["title"],
            "url": item["url"],
            "summary": item.get("summary") or "",
            "published": item.get("published") or "",
            "category": item.get("category") or "other",
            "provider": item.get("provider") or "",
            "profile": item.get("profile") or "taiwan-pay-invoice",
        })
    return out


def collect(sources, config, fixture_dir=None):
    if fixture_dir:
        return load_fixture(fixture_dir), []
    coll = config.get("collection") or {}
    ua = coll.get("user_agent") or "einvoice-tmfdesk-radar/1.0"
    timeout = int(coll.get("timeout_seconds") or 20)
    items, errors = [], []
    for source in sources:
        try:
            body = fetch_url(source["url"], ua, timeout)
            kind = source.get("type") or "atom"
            if kind in ("atom", "rss"):
                parsed = parse_atom(body, source)
            else:
                parsed = parse_html_listing(body, source)
            items.extend(parsed)
        except (urllib.error.URLError, TimeoutError, ET.ParseError, ValueError, OSError) as exc:
            errors.append({"source": source["id"], "error": str(exc)})
    return items, errors
