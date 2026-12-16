#!/usr/bin/env python3
"""SEO / 既有功能保護比對：python seo_diff.py OLD_PUBLIC NEW_PUBLIC
比對：URL 集合、title、description、canonical、OG/Twitter、article meta、JSON-LD、
robots.txt、sitemap URL 集合、feed.xml、站內連結（舊頁面的每個站內連結在新頁面仍存在）、
聯絡資訊（email_off 標記）、文章正文文字與程式碼逐字一致。"""
import json, os, re, sys
from bs4 import BeautifulSoup

old, new = sys.argv[1], sys.argv[2]
fails, warns, passes = [], [], []

def files(root):
    out = set()
    for dp, _, fs in os.walk(root):
        for f in fs:
            p = os.path.relpath(os.path.join(dp, f), root)
            if p.startswith("assets/"):
                continue
            out.add(p)
    return out

def soup(root, p):
    with open(os.path.join(root, p), encoding="utf-8") as f:
        t = f.read()
    return BeautifulSoup(t, "html.parser"), t

fo, fn = files(old), files(new)
missing = sorted(fo - fn)
(fails if missing else passes).append("URL/檔案集合：舊站 %d 個，新站 %d 個，缺少 %s" % (len(fo), len(fn), missing or "無"))
added = sorted(fn - fo)
if added:
    warns.append("新增檔案（非破壞性）：%s" % added)

def head_meta(s):
    d = {"title": s.title.string if s.title else None}
    m = s.find("meta", attrs={"name": "description"}); d["description"] = m["content"] if m else None
    l = s.find("link", rel="canonical"); d["canonical"] = l["href"] if l else None
    for m in s.find_all("meta"):
        k = m.get("property") or m.get("name")
        if k and (k.startswith("og:") or k.startswith("twitter:") or k.startswith("article:")):
            d[k] = m.get("content")
    l = s.find("link", rel="alternate"); d["rss"] = l["href"] if l else None
    d["lang"] = s.html.get("lang")
    d["robots_meta"] = (s.find("meta", attrs={"name": "robots"}) or {}).get("content") if s.find("meta", attrs={"name": "robots"}) else None
    return d

def jsonld(s):
    return [json.loads(x.string) for x in s.find_all("script", type="application/ld+json")]

def internal_links(s):
    out = set()
    for a in s.find_all("a", href=True):
        h = a["href"]
        if h.startswith("/") or h.startswith("https://einvoice.tmfdesk.com"):
            out.add(h)
        if h.startswith("mailto:") or "line.me" in h:
            out.add(h)
    return out

def norm(t):
    return re.sub(r"\s+", "", t)

html_pages = sorted(p for p in fo & fn if p.endswith(".html"))
meta_ok = ld_ok = link_ok = 0
for p in html_pages:
    so, to = soup(old, p); sn, tn = soup(new, p)
    mo, mn = head_meta(so), head_meta(sn)
    diff = {k: (mo.get(k), mn.get(k)) for k in mo if mo.get(k) != mn.get(k)}
    if diff:
        fails.append("%s meta 不同：%s" % (p, diff))
    else:
        meta_ok += 1
    lo, ln = jsonld(so), jsonld(sn)
    miss_ld = [x for x in lo if x not in ln]
    if miss_ld:
        fails.append("%s JSON-LD 遺失或改變：%s" % (p, miss_ld))
    else:
        ld_ok += 1
        extra = [x.get("@type") for x in ln if x not in lo]
        if extra:
            warns.append("%s 新增結構化資料：%s" % (p, extra))
    lko, lkn = internal_links(so), internal_links(sn)
    gone = sorted(lko - lkn)
    if gone:
        fails.append("%s 舊站內連結在新頁面消失：%s" % (p, gone))
    else:
        link_ok += 1
    if to.count("<!--email_off-->") and not tn.count("<!--email_off-->"):
        fails.append("%s email_off 標記消失" % p)
    ho = so.h1.get_text(" ", strip=True) if so.h1 else None
    hn = sn.h1.get_text(" ", strip=True) if sn.h1 else None
    if ho != hn:
        warns.append("%s H1 改變：「%s」→「%s」" % (p, ho, hn))
passes.append("head meta（title/description/canonical/OG/Twitter/article/RSS/lang）一致：%d/%d 頁" % (meta_ok, len(html_pages)))
passes.append("JSON-LD 保留：%d/%d 頁" % (ld_ok, len(html_pages)))
passes.append("舊站內連結（含 mailto/LINE）仍在同一頁：%d/%d 頁" % (link_ok, len(html_pages)))

# 文章正文：逐段文字 + 程式碼逐字比對
for p in sorted(x for x in html_pages if x.startswith("articles/") and x != "articles/index.html"):
    so, _ = soup(old, p); sn, _ = soup(new, p)
    co, cn = so.select_one(".content"), sn.select_one(".content")
    codes_o = [c.get_text() for c in co.find_all("code") if c.parent.name == "pre"]
    codes_n = [c.get_text() for c in cn.find_all("code") if c.parent.name == "pre"]
    code_eq = [a.rstrip("\n") for a in codes_o] == [b.rstrip("\n") for b in codes_n]
    for root_ in (co, cn):  # 兩邊都移除介面標籤（舊站若已是新版版型也一樣處理）
        for x in root_.select(".anchor, .code-hd, .callout-t, .callout-ic, .tablist"):
            x.decompose()
    for x in co.find_all("pre"):
        x.decompose()
    for x in cn.find_all("pre"):
        x.decompose()
    to_, tn_ = norm(co.get_text()), norm(cn.get_text())
    ok = code_eq and to_ == tn_
    (passes if ok else fails).append("%s 正文：文字%s（%d 字）、程式碼區塊%s（%d 段）" % (
        p, "一致" if to_ == tn_ else "不一致", len(to_), "逐字一致" if code_eq else "不一致", len(codes_o)))
    if to_ != tn_:
        i = next((i for i in range(min(len(to_), len(tn_))) if to_[i] != tn_[i]), min(len(to_), len(tn_)))
        fails.append("  差異位置 %d：舊「%s」新「%s」" % (i, to_[i-20:i+40], tn_[i-20:i+40]))

# 文章頁 HTML 是否逐位元組相同（只供參考）
same = [p for p in sorted(x for x in html_pages if x.startswith("articles/") and x != "articles/index.html")
        if open(os.path.join(old, p), "rb").read() == open(os.path.join(new, p), "rb").read()]
passes.append("文章頁 HTML 逐位元組相同：%d 頁 %s" % (len(same), same))

# 首頁／服務／關於：舊頁面每一段文字（p、li、h2、h3）在新頁面都還在
for p in ("index.html", "services/index.html", "about/index.html"):
    so, _ = soup(old, p); sn, _ = soup(new, p)
    ntext = norm(sn.select_one("main").get_text())
    blocks = [norm(x.get_text()) for x in so.select_one("main").find_all(["p", "li", "h2", "h3"])]
    blocks = [b for b in blocks if b and "{{" not in b]
    lost = [b for b in blocks if b not in ntext and not any(b.startswith(k) for k in ("看全部文章",))]
    (passes if not lost else warns).append("%s 舊頁面文字段落保留：%d/%d%s" % (p, len(blocks) - len(lost), len(blocks), ("，未保留：%s" % lost) if lost else ""))

for f in ("robots.txt", "feed.xml"):
    a = open(os.path.join(old, f), encoding="utf-8").read(); b = open(os.path.join(new, f), encoding="utf-8").read()
    (passes if a == b else fails).append("%s %s" % (f, "完全相同" if a == b else "不同"))
so = re.findall(r"<loc>(.*?)</loc>", open(os.path.join(old, "sitemap.xml"), encoding="utf-8").read())
sn = re.findall(r"<loc>(.*?)</loc>", open(os.path.join(new, "sitemap.xml"), encoding="utf-8").read())
(passes if so == sn else fails).append("sitemap.xml URL 清單：%s（%d 個）" % ("相同且順序一致" if so == sn else "不同 %s" % (set(so) ^ set(sn)), len(so)))

print("== PASS"); [print("  " + x) for x in passes]
print("== WARN（非破壞性，需人工確認）"); [print("  " + x) for x in warns]
print("== FAIL"); [print("  " + x) for x in fails] or print("  無")
sys.exit(1 if fails else 0)
