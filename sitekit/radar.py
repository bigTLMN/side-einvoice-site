# -*- coding: utf-8 -*-
"""站內 /radar/ 情報頁：讀取 content/radar/issues/*.json 產生總覽、期別頁與 RSS。"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime, timezone
from email.utils import format_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ISSUES_DIR = os.path.join(ROOT, "content", "radar", "issues")
PATH = "/radar/"
FEED_PATH = "/radar/feed.xml"
TITLE = "API 異動雷達"
H1 = "金流與電子發票異動雷達"
DESCRIPTION = (
    "追蹤綠界、藍新、ezPay 與財政部電子發票的公開文件、SDK 發行與作業公告。"
    "每則都附官方來源，方便串接前核對版本、檢查碼、加解密與通知規則。"
)
UPDATED = "2026-12-28"

CATEGORY_LABEL = {
    "sdk": "SDK 發行",
    "docs": "官方文件",
    "regulation": "法規與平台公告",
    "payment": "金流",
    "einvoice": "電子發票",
    "other": "其他",
}
PROVIDER_LABEL = {
    "ecpay": "綠界",
    "newebpay": "藍新",
    "ezpay": "ezPay",
    "mof": "財政部",
    "amego": "光貿",
}


def esc(s):
    return html.escape(s or "", quote=True)


def load_issues():
    issues = []
    if not os.path.isdir(ISSUES_DIR):
        return issues
    for name in sorted(os.listdir(ISSUES_DIR)):
        if not name.endswith(".json"):
            continue
        path = os.path.join(ISSUES_DIR, name)
        with open(path, encoding="utf-8") as f:
            issue = json.load(f)
        slug = issue.get("slug") or name[:-5]
        if not re.match(r"^[a-z0-9-]+$", slug):
            raise SystemExit("雷達期別 slug 只能用小寫英數與 -：" + path)
        for key in ("title", "date", "description"):
            if not issue.get(key):
                raise SystemExit("雷達期別缺少 %s：%s" % (key, path))
        issue["slug"] = slug
        issue.setdefault("updated", issue["date"])
        issue.setdefault("items", [])
        issues.append(issue)
    issues.sort(key=lambda x: (x["date"], x["slug"]), reverse=True)
    slugs = [x["slug"] for x in issues]
    if len(slugs) != len(set(slugs)):
        raise SystemExit("雷達期別 slug 重複")
    return issues


def issue_path(issue):
    return "/radar/%s/" % issue["slug"]


def _item_card(item, heading="h3"):
    cat = item.get("category") or "other"
    provider = PROVIDER_LABEL.get(item.get("provider") or "", item.get("provider") or "")
    badges = ['<span class="badge badge-topic">%s</span>' % esc(CATEGORY_LABEL.get(cat, cat))]
    if provider:
        badges.append('<span class="badge">%s</span>' % esc(provider))
    if item.get("score") is not None:
        badges.append('<span class="badge">評分 %s</span>' % esc(str(item.get("score"))))
    published = item.get("published") or ""
    meta = ('<time datetime="%s">%s</time>' % (esc(published), esc(published.replace("-", "/")))) if published else "<span>來源未標日期</span>"
    related_links = [
        r for r in item.get("related") or []
        if r.get("href") and r.get("label")
    ]
    sources = "".join(
        '<li><a href="%s" rel="noopener" target="_blank">%s</a></li>'
        % (esc(s["url"]), esc(s.get("title") or s["url"]))
        for s in item.get("sources") or [{"title": item.get("source_name"), "url": item.get("url")}]
        if s.get("url")
    )
    history = "".join(
        "<li>%s　%s</li>" % (esc(h.get("issue_date") or ""), esc(h.get("title") or ""))
        for h in item.get("history") or []
        if h.get("title")
    )
    extra = ""
    if item.get("background"):
        extra += "<p><strong>背景：</strong>%s</p>" % esc(item["background"])
    if item.get("impact"):
        extra += "<p><strong>影響：</strong>%s</p>" % esc(item["impact"])
    if item.get("pitfall"):
        extra += "<p><strong>踩坑：</strong>%s</p>" % esc(item["pitfall"])
    if history:
        extra += '<div class="radar-hist"><p class="radar-k">歷史對照</p><ul>%s</ul></div>' % history
    if related_links:
        extra += '<p class="radar-rel">站內延伸：%s</p>' % " · ".join(
            '<a href="%s">%s</a>' % (esc(r["href"]), esc(r["label"]))
            for r in related_links
        )
    return (
        '<article class="radar-item" data-category="%s" data-provider="%s">'
        '<div class="badges">%s</div>'
        "<%s class=\"radar-item-t\"><a href=\"%s\" rel=\"noopener\" target=\"_blank\">%s</a></%s>"
        '<p class="radar-item-m">%s · %s</p>'
        "<p>%s</p>%s"
        '<div class="radar-src"><p class="radar-k">官方來源</p><ul>%s</ul></div>'
        "</article>"
    ) % (
        esc(cat),
        esc(item.get("provider") or ""),
        "".join(badges),
        heading,
        esc(item.get("url") or "#"),
        esc(item.get("title") or ""),
        heading,
        meta,
        esc(item.get("source_name") or "公開來源"),
        esc(item.get("summary") or ""),
        extra,
        sources,
    )


def home_html(issues):
    if not issues:
        return '<p class="sec-sub">目前尚無公開期別。</p>'
    latest = issues[0]
    items = (latest.get("items") or [])[:3]
    lis = "".join(
        '<li class="home-radar-item"><a href="%s"><span class="home-radar-k">%s</span>'
        '<span class="home-radar-t">%s</span></a></li>'
        % (
            esc(issue_path(latest)),
            esc(CATEGORY_LABEL.get(item.get("category") or "other", "情報")),
            esc(item.get("title") or ""),
        )
        for item in items
    )
    return (
        '<p class="home-radar-issue"><a href="%s">%s</a></p>'
        '<ul class="home-radar-list">%s</ul>'
        '<p class="home-tools-more"><a class="link-arrow" href="/radar/feed.xml">訂閱雷達 RSS'
        '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M5 12h14M13 6l6 6-6 6"/></svg></a></p>'
    ) % (esc(issue_path(latest)), esc(latest["title"]), lis)


def index_body(issues, contact):
    latest = issues[0] if issues else None
    filters = []
    cats = []
    if latest:
        for item in latest.get("items") or []:
            cat = item.get("category") or "other"
            if cat not in cats:
                cats.append(cat)
    for cat in cats:
        n = sum(1 for item in (latest.get("items") or []) if (item.get("category") or "other") == cat)
        filters.append(
            '<button type="button" class="fchip" data-radar-filter="%s" aria-pressed="false">%s<span class="fchip-n">%d</span></button>'
            % (esc(cat), esc(CATEGORY_LABEL.get(cat, cat)), n)
        )
    latest_html = ""
    if latest:
        cards = "".join(_item_card(item) for item in latest.get("items") or [])
        latest_html = (
            '<section class="radar-latest" aria-labelledby="radar-latest-h">'
            '<div class="sec-head sec-head-row"><div><p class="eyebrow">最新一期</p>'
            '<h2 id="radar-latest-h" class="sec-h">%s</h2>'
            '<p class="sec-sub">%s</p></div>'
            '<a class="link-arrow" href="%s">閱讀完整期別</a></div>'
            '<div class="radar-filters" role="group" aria-label="依分類篩選">'
            '<button type="button" class="fchip" data-radar-filter="" aria-pressed="true">全部</button>%s</div>'
            '<div class="radar-list">%s</div></section>'
        ) % (esc(latest["title"]), esc(latest["description"]), esc(issue_path(latest)), "".join(filters), cards)
    archive = "".join(
        '<li class="radar-arch-item"><a href="%s"><span class="radar-arch-d">%s</span>'
        "<strong>%s</strong><span>%s</span></a></li>"
        % (esc(issue_path(issue)), esc(issue["date"].replace("-", "/")), esc(issue["title"]), esc(issue["description"]))
        for issue in issues
    )
    email = contact.get("email") or ""
    line_url = contact.get("line_url") or ""
    line_id = contact.get("line_id") or ""
    return """<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li><li><a href="/radar/" aria-current="page">API 異動雷達</a></li></ol></nav>
<h1>%s</h1>
<p class="lead">追蹤綠界、藍新、ezPay 與財政部公開文件。<br>每則附官方來源，方便串接前核對版本。</p>
<p class="radar-hero-act"><a class="btn btn-primary" href="/radar/feed.xml"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 5a14 14 0 0 1 14 14M5 11a8 8 0 0 1 8 8"/><circle cx="6" cy="18" r="1.2"/></svg>訂閱 RSS</a>
<a class="btn btn-ghost" href="/tools/"><svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 6.5a4 4 0 0 0 5 5L12 19a2.1 2.1 0 0 1-3-3l7.5-7.5"/><path d="M14.5 6.5 17 4l3 3-2.5 2.5"/></svg>免費檢查工具</a></p>
</section>
<div class="wrap page radar-page">
%s
<section class="radar-value" aria-labelledby="radar-value-h">
<h2 id="radar-value-h" class="sec-h">這份雷達在幫你看什麼</h2>
<ul class="radar-points">
<li><strong>只收公開來源</strong><span>綠界、藍新、ezPay 官方文件與 GitHub Releases，以及財政部電子發票平台公告。</span></li>
<li><strong>先評分再刊登</strong><span>依 0 到 10 分規則過濾雜訊，同一主題只留一則，避免單一來源洗版。</span></li>
<li><strong>對回站內工具</strong><span>檢查碼、AES、TradeSha 與錯誤代碼，可直接用本站免費工具在瀏覽器核對。</span></li>
</ul>
<p class="radar-tools">常用入口：<a href="/tools/ecpay-checkmacvalue/">CheckMacValue 計算器</a>、<a href="/tools/ecpay-invoice-aes/">電子發票 AES 工具</a>、<a href="/tools/newebpay-mpg-crypto/">藍新 MPG 加解密</a>、<a href="/tools/api-error-codes/">API 錯誤代碼</a>、<a href="/articles/">技術教學</a>。</p>
</section>
<section class="radar-archive" aria-labelledby="radar-arch-h">
<h2 id="radar-arch-h" class="sec-h">歷史期別</h2>
<ul class="radar-arch">%s</ul>
</section>
<section class="radar-sub" aria-labelledby="radar-sub-h">
<h2 id="radar-sub-h" class="sec-h">訂閱與聯絡</h2>
<p>開發者可用 RSS 閱讀器訂閱 <a href="/radar/feed.xml">/radar/feed.xml</a>。若發現官方文件與本頁整理不一致，請來信 <a href="mailto:%s">%s</a>，或透過 <a href="%s" target="_blank" rel="noopener">LINE 官方帳號 %s</a> 告知。本頁不提供無法送出的訂閱表單。</p>
</section>
</div>""" % (
        esc(H1),
        latest_html,
        archive or "<li>目前尚無期別。</li>",
        esc(email),
        esc(email),
        esc(line_url),
        esc(line_id),
    )


def issue_body(issue, issues, contact):
    cards = "".join(_item_card(item, heading="h2") for item in issue.get("items") or [])
    others = [x for x in issues if x["slug"] != issue["slug"]]
    more = "".join(
        '<li><a href="%s">%s</a></li>' % (esc(issue_path(x)), esc(x["title"]))
        for x in others[:8]
    )
    email = contact.get("email") or ""
    return """<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li><li><a href="/radar/">API 異動雷達</a></li><li><a href="%s" aria-current="page">%s</a></li></ol></nav>
<p class="eyebrow">雷達期別</p>
<h1>%s</h1>
<p class="lead">%s</p>
<p class="radar-hero-act"><a class="btn btn-ghost" href="/radar/">回總覽</a>
<a class="btn btn-primary" href="/radar/feed.xml">訂閱 RSS</a></p>
</section>
<div class="wrap page radar-page">
<p class="radar-issue-meta">發布 <time datetime="%s">%s</time> · 共 %d 則 · 內容以官方來源為準</p>
<div class="radar-list">%s</div>
%s
<section class="radar-sub" aria-labelledby="radar-issue-sub-h">
<h2 id="radar-issue-sub-h" class="sec-h">訂閱與聯絡</h2>
<p>RSS：<a href="/radar/feed.xml">/radar/feed.xml</a>。聯絡 Email：<a href="mailto:%s">%s</a>。</p>
</section>
</div>""" % (
        esc(issue_path(issue)),
        esc(issue["title"]),
        esc(issue["title"]),
        esc(issue["description"]),
        esc(issue["date"]),
        esc(issue["date"].replace("-", "/")),
        len(issue.get("items") or []),
        cards,
        ('<section class="radar-archive" aria-labelledby="radar-more-h"><h2 id="radar-more-h" class="sec-h">其他期別</h2><ul class="radar-arch">%s</ul></section>' % more) if more else "",
        esc(email),
        esc(email),
    )


def article_ld(issue, base):
    path = issue_path(issue)
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": issue["title"],
        "description": issue["description"],
        "datePublished": issue["date"],
        "dateModified": issue.get("updated") or issue["date"],
        "inLanguage": "zh-Hant-TW",
        "mainEntityOfPage": base + path,
        "author": {"@type": "Organization", "name": "台灣發票金流串接筆記"},
        "publisher": {"@type": "Organization", "name": "台灣發票金流串接筆記"},
        "image": base + "/og.png?v=23",
    }


def rss_xml(issues, base, site_name):
    items = []
    for issue in issues[:20]:
        link = base + issue_path(issue)
        try:
            dt = datetime.strptime(issue["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
            pub = format_datetime(dt)
        except ValueError:
            pub = issue["date"]
        items.append(
            "<item><title>%s</title><link>%s</link><guid>%s</guid><pubDate>%s</pubDate><description>%s</description></item>"
            % (esc(issue["title"]), esc(link), esc(link), esc(pub), esc(issue["description"]))
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0"><channel>'
        "<title>%s API 異動雷達</title><link>%s/radar/</link>"
        "<description>%s</description><language>zh-TW</language>%s"
        "</channel></rss>\n"
        % (esc(site_name), esc(base), esc(DESCRIPTION), "".join(items))
    )
