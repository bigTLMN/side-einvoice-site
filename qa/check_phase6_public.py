#!/usr/bin/env python3
"""Gate the single planned Phase 6 article addition against clean Phase 5C public/.
Usage: python qa/check_phase6_public.py OLD_PUBLIC NEW_PUBLIC
Do not substitute the Phase 5C-specific allowlist for this content release.
"""
from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from bs4 import BeautifulSoup

SITE = "https://einvoice.tmfdesk.com"
ARTICLE = "/articles/newebpay-mpg-tutorial/"
NEW_FILE = ARTICLE.strip("/") + "/index.html"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def page(root, name):
    return BeautifulSoup((root / name).read_text(encoding="utf-8"), "html.parser")


def metadata(s):
    return {
        "title": s.title.get_text() if s.title else None,
        "lang": s.html.get("lang") if s.html else None,
        "canonical": [x.get("href") for x in s.select('link[rel="canonical"]')],
        "meta": sorted((str(x.get("name") or x.get("property")), str(x.get("content")))
                       for x in s.select("meta[name], meta[property]")),
        "jsonld": [json.loads(x.get_text()) for x in s.select('script[type="application/ld+json"]')],
    }


def urls(root):
    x = ET.parse(root / "sitemap.xml").getroot()
    if x.tag != "{" + NS["s"] + "}urlset":
        raise ValueError("expected sitemap namespace")
    vals = [e.findtext("s:loc", namespaces=NS) for e in x.findall("s:url", NS)]
    if not vals or any(not v or not v.startswith(SITE + "/") for v in vals) or len(vals) != len(set(vals)):
        raise ValueError("invalid sitemap URL collection")
    return set(vals)


def feed(root):
    channel = ET.parse(root / "feed.xml").getroot().find("channel")
    if channel is None:
        raise ValueError("missing feed channel")
    out = {}
    for item in channel.findall("item"):
        link = item.findtext("link")
        if not link or link in out or item.findtext("guid") != link:
            raise ValueError("invalid feed item")
        out[link] = {child.tag: child.text for child in item}
    return {e.tag: e.text for e in channel if e.tag != "item"}, out


def main(old, new):
    fails = []
    def check(label, ok):
        print("PASS" if ok else "FAIL", label)
        if not ok:
            fails.append(label)

    if not old.is_dir() or not new.is_dir():
        raise ValueError("missing public directory")
    before, after = files(old), files(new)
    check("all old output files and exactly one new article", bool(before) and after == before | {NEW_FILE} and NEW_FILE not in before)
    check("robots unchanged", (old / "robots.txt").read_bytes() == (new / "robots.txt").read_bytes())
    check("sitemap exact full-origin union", SITE + ARTICLE not in urls(old) and urls(new) == urls(old) | {SITE + ARTICLE})
    old_head, old_items = feed(old)
    new_head, new_items = feed(new)
    check("RSS existing items and channel unchanged, one article added",
          old_head == new_head and SITE + ARTICLE not in old_items and
          set(new_items) == set(old_items) | {SITE + ARTICLE} and
          all(new_items.get(k) == v for k, v in old_items.items()))
    for name in sorted(before & after):
        if name.endswith(".html"):
            orig, curr = page(old, name), page(new, name)
            check("existing SEO metadata unchanged: " + name, metadata(orig) == metadata(curr))
            if name.startswith("articles/") and name != "articles/index.html":
                a, b = orig.select_one(".content"), curr.select_one(".content")
                check("existing article HTML content unchanged: " + name,
                      a is not None and b is not None and str(a) == str(b))
        elif name not in {"sitemap.xml", "feed.xml", "assets/search.json"}:
            check("unchanged asset or other file: " + name,
                  (old / name).read_bytes() == (new / name).read_bytes())
    a = page(new, NEW_FILE)
    check("new article title and self-canonical", bool(a.title and a.title.get_text(strip=True)) and
          len(a.select("h1")) == 1 and metadata(a)["canonical"] == [SITE + ARTICLE])
    check("new article no noindex", all("noindex" not in (x.get("content") or "").lower()
          for x in a.select('meta[name="robots"]')))
    check("new article TechArticle schema", any(v.get("@type") == "TechArticle" for v in metadata(a)["jsonld"]))
    for slug in ("newebpay-tradeinfo", "newebpay-tradesha"):
        tool = "/tools/" + slug + "/"
        check("article links to " + slug, a.find("a", href=tool) is not None)
        check("tool links back to article: " + slug,
              page(new, tool.strip("/") + "/index.html").find("a", href=ARTICLE) is not None)
    for path in ("index.html", "articles/index.html"):
        check("new article discoverable: " + path, page(new, path).find("a", href=ARTICLE) is not None)
    old_index = json.loads((old / "assets/search.json").read_text(encoding="utf-8"))
    idx = json.loads((new / "assets/search.json").read_text(encoding="utf-8"))
    old_arts = {x["u"]: x for x in old_index if not x.get("x")}
    new_arts = {x["u"]: x for x in idx if not x.get("x")}
    check("search index preserves old articles and adds exactly one",
          set(new_arts) == set(old_arts) | {ARTICLE} and
          all(new_arts.get(k) == v for k, v in old_arts.items()))
    check("new article indexed with headings", bool(new_arts.get(ARTICLE, {}).get("h")))
    print("PHASE6_PUBLIC_RESULT", "FAIL" if fails else "PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python qa/check_phase6_public.py OLD_PUBLIC NEW_PUBLIC")
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
