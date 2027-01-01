#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台灣發票金流串接筆記 - 靜態網站產生器

用法：
    python build.py            # 產生 public/
    python build.py --check    # 只做內容檢查（簡體字、必要欄位、學習路徑連結），不輸出

文章放在 content/articles/*.md，開頭用 front matter：
---
title: 文章標題
slug: url-slug
description: 搜尋結果摘要（約 80~120 字）
date: 2026-12-16
updated: 2026-12-16
tags: 綠界, 電子發票
draft: false
---

選填欄位（不填會依標題、摘要、標籤、小標自動判斷）：
topics: einvoice, payment      # 主題 id，見 site.json 的 topics
short: 導覽用的短標題
"""
import html
import json
import math
import os
import re
import shutil
import sys
from datetime import date

import markdown

from sitekit.covers import TOPIC_MOTIF, cover_svg, tone_of, mini_vis
from sitekit import feecalc
from sitekit import gatewaycompare
from sitekit.highlight import LANG_LABEL, highlight
from sitekit.icons import LOGO, icon, _P as ICON_PATHS
from sitekit import toolpages, tooldocs
from sitekit.toolkit import tool_layout
from sitekit import radar as radar_pages

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
OUT = os.path.join(ROOT, "public")
STATIC = os.path.join(ROOT, "static")
ROOT_ICON_FILES = ("apple-touch-icon.png", "favicon-32x32.png", "favicon.ico", "icon-192.png", "icon-512.png")

with open(os.path.join(ROOT, "site.json"), encoding="utf-8") as f:
    SITE = json.load(f)
BASE = SITE["base_url"].rstrip("/")
VER = SITE.get("asset_version", "1")
IMG_Q = "?v=" + VER
TOPICS = SITE.get("topics", [])
TOPIC = {t["id"]: t for t in TOPICS}
PROVIDERS = SITE.get("providers", [])
PROVIDER = {p["id"]: p for p in PROVIDERS}
LANGS = SITE.get("languages", {})
CONTACT = SITE["contact"]
PATH_LINKS = []  # 每一步學習路徑的第一個連結（側欄用）

# 常見「只在簡體中文出現」的字。出現就讓 build 失敗，避免發布簡體字。
SIMPLIFIED = set(
    "们这发么为说时会对点开关钱铁过还进运动产业实际现电话网络软件数据库设计应该问题订单"
    "页码务这条单价总额报税项目册账号务费购买卖头处理录码访问连线设备检测试验证书图标资讯"
    "讯号类别与从众优质专业经济农贸联系统计计划导汇显员务门户脑区县东西车马鸟鱼龙饭馆语言"
    "认识记读写给让请谢谢转换输入输出时间节点击简体国际务实现场边缘传递级织线组织纪约纳红"
    "缴纸细终给绍续绿编缘网罗义乐习书买亏亚产亲亿仅从仓们优伙传伤众伟体余侠侦侧侨债值倾假"
    "偿储儿党兰关兴兹养兽内冈册写军农冯冲决况冻净凉减凑凤凭凯击凿刍划刘则刚创删别刮制刹剀"
    "剂剐剑剧劝办务动励劲劳势勋匀华协单卖卢卤卫却厂厅历压厌厕厘县叁参双变叙叠叶号叹吓吕吗"
    "启吴呐呕员呛呜咏咙咛哑哗响哟唤啧啬啭喷团园围图圆圣场坏块坚坛坝坞坟坠垄垒垦垫埘堑墙壮"
    "声壳壶处备复够头夸夹夺奋奖妆妇妈娄娱婴孙宁宝实宠审宪宫宽宾对寻导寿将尔尘尝层属岁岂岗"
    "岛岭岳峡币帅师帐帘带帧帮库应庙庞废开异弃张弥弯弹强归录彻径忆忏忧怀态怂总恋恒恳恶恼悦"
    "悬惊惧惨惩惫惯愤愿戏战户执扩扫扬扰抚抛抢护报担拟拢拥拦拧拨择挂挚挛挡挤挥损捡换捣据掳"
    "掷掸掺揽搀搁搂搅携摄摆摇摊撑撵撷擞攒敌数斋斩断无旧时旷昙昼显晋晒晓晕暂术机杀杂权条来"
    "杨杰极构枢枣枪枫柜柠标栈栋栏树样桥档桨梦检棂椭楼榄槛欢欧歼殴毁毕气氢汇汉汤沟没沪泪泼"
    "泽洁浅浆浇浊测济浏浑浓涂涛涝润涩渊渍渐渔湾湿溃溅滚满滤滥滨滩潇潜澜灭灯灵灾灿炉点炼烁"
    "烂烛烟烦烧烫热焕爱爷牍牵犹狈独狭狮猎猪献环现琐电畅疗疮疯痒痴瘫皑盏监盖盘码础硕确碍礼"
    "祸禅离秃种积称稳穷窃窍窑竞笔笼筑筛筹签简粮紧纠红纤约级纪纬纯纲纳纵纷纸纹纺练组细织终"
    "绍经结绕绘给络绝统继绩绪续维综绿缆缓编缘缚缝缩缴罚罢罗羡习翘耸聋职聪肃肠肤肾肿胀胁胜"
    "胶脉脏脑脚脱脸腊腻舆舰艰艺节芜苍苏范茎荐荚荡荣药莱莲获莹萤营萧萨蓝蔼虏虑虚虫虽蚀蚁蛮"
    "衅补衬袄装裤见观规视览觉触誉计订认讨让训议讯记讲讳许论设访证评识诉诊词译试诗诚话诞询"
    "该详诫语误诱说请诸诺读课谁调谅谈谊谋谓谢谣谨谱贝负贡财责贤败账货质贩贪贫购贯贵贷贸费"
    "贺资赋赏赐赔赖赚赛赞赠赢赵赶趋跃践踊踪蹿躏躯车轨轩转轮软轰轴轻载较辅辆辈辉辑输辖辨边"
    "辽达迁过迈运还这进远违连迟适选逊递逻遗邓邮邻郑酱酿释针钓钙钟钢钥钦钩钮钱钳铁铃铅铜铭"
    "银铸链销锁锅锋错锡锦键锻镇镜长门闪闭问闯闲间闷闸闹闻阀阁阅队阳阴阵阶际陆陈陕险随隐隶"
    "难雏雾韦韩页顶项顺须顽顾顿颁颂预领颇频颗题颜额风飘飞饥饭饮饰饱饼馆首驱驳驻驾验骂骑骗"
    "骚骤髅鱼鲁鲜鸟鸡鸣鸭鸽鹅鹰麦黄齐齿龄龙龟"
) - set("余范冲据杰岳挂厘咏凉净痴制划值假伙系理目件烟涂气愿帘夸叙刹刮筑种痒脉荐虫赶踪辨首西入出言")


def parse_front_matter(text, path):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        raise SystemExit("缺少 front matter：" + path)
    meta = {}
    for line in m.group(1).splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    for key in ("title", "slug", "description", "date"):
        if not meta.get(key):
            raise SystemExit("front matter 缺少 %s：%s" % (key, path))
    if not re.match(r"^[a-z0-9-]+$", meta["slug"]):
        raise SystemExit("slug 只能用小寫英數與 -：" + path)
    meta["tags"] = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]
    meta["draft"] = meta.get("draft", "false").lower() == "true"
    meta.setdefault("updated", meta["date"])
    return meta, m.group(2)


def check_simplified(text, path):
    bad = sorted({c for c in text if c in SIMPLIFIED})
    if bad:
        raise SystemExit("發現簡體字 %s：%s" % ("".join(bad), path))



def esc(s):
    return html.escape(s, quote=True)


def dumps_ld(obj):
    """JSON-LD 安全序列化：避免 </script> 提前結束標籤。"""
    return json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")


def ld_script(obj):
    return '<script type="application/ld+json">%s</script>' % dumps_ld(obj)


def collection_page_ld(name, description, path, items):
    """CollectionPage + ItemList；items 為 (name, absolute_url) 清單。"""
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": name,
        "description": description,
        "url": BASE + path,
        "inLanguage": "zh-Hant-TW",
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(items),
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": item_name, "url": item_url}
                for i, (item_name, item_url) in enumerate(items)
            ],
        },
    }


def breadcrumb_ld(crumbs):
    """crumbs 為 (name, path) 清單，path 為站內相對路徑。"""
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": BASE + path}
            for i, (name, path) in enumerate(crumbs)
        ],
    }


def organization_ld():
    return {
        "@type": "Organization",
        "name": SITE["name"],
        "url": BASE + "/",
        "logo": BASE + "/icon-192.png",
    }


# ---------------------------------------------------------------- Markdown 與文件元件

def md_to_html(body):
    md = markdown.Markdown(
        extensions=["extra", "toc", "sane_lists"],
        extension_configs={"toc": {"permalink": False, "toc_depth": "2-3"}},
    )
    out = md.convert(body)
    return out, md.toc, md.toc_tokens


CALLOUT = {
    "NOTE": ("note", "說明", "info"), "TIP": ("tip", "提示", "tip"), "WARNING": ("warning", "注意", "warning"),
    "CAUTION": ("error", "錯誤", "error"), "ERROR": ("error", "錯誤", "error"), "SUCCESS": ("success", "成功", "success"),
}


def _callout(m):
    inner = m.group(1).strip()
    kind = None
    mm = re.match(r"<p>\[!(NOTE|TIP|WARNING|CAUTION|ERROR|SUCCESS)\]\s*", inner)
    if mm:
        kind = mm.group(1)
        inner = "<p>" + inner[mm.end():]
    elif re.search(r"只能|不可|不要|務必|注意", re.sub(r"<[^>]+>", "", inner)):
        kind = "WARNING"
    else:
        kind = "NOTE"
    cls, label, ic = CALLOUT[kind]
    return ('<div class="callout callout-%s" role="note"><div class="callout-ic">%s</div>'
            '<div class="callout-bd"><p class="callout-t">%s</p>%s</div></div>') % (cls, icon(ic), label, inner)


def _code(m):
    lang = (m.group(1) or "").lower()
    code = html.unescape(m.group(2))
    label = LANG_LABEL.get(lang, lang.upper() or "程式碼")
    lines = code.rstrip("\n").count("\n") + 1
    return ('<!--code--><div class="code" data-lang="%s"><div class="code-hd"><span class="code-lang">%s</span>'
            '<span class="code-act"><button type="button" class="code-btn" data-ln aria-pressed="false" title="顯示行號">%s<span>行號</span></button>'
            '<button type="button" class="code-btn" data-copy title="複製程式碼">%s<span class="code-copy-t">複製</span></button></span></div>'
            '<pre%s><code class="language-%s">%s</code></pre></div><!--/code-->') % (
        esc(lang or "text"), esc(label), icon("list"), icon("copy"),
        ' class="long"' if lines > 30 else "", esc(lang or "text"), highlight(code, lang))


def _tabs(m):
    blocks = re.findall(r"<!--code-->(.*?)<!--/code-->", m.group(0), re.S)
    langs = [re.search(r'data-lang="([^"]*)"', b).group(1) for b in blocks]
    if len(set(langs)) != len(langs):
        return m.group(0)
    tabs, panes = [], []
    for i, (b, lg) in enumerate(zip(blocks, langs)):
        lab = LANG_LABEL.get(lg, lg)
        tabs.append('<button type="button" role="tab" class="tab" aria-selected="%s" data-tab="%d">%s</button>' % (
            "true" if i == 0 else "false", i, esc(lab)))
        panes.append('<div role="tabpanel" class="tabpane"%s>%s</div>' % ("" if i == 0 else " hidden", b))
    return '<div class="code-tabs"><div class="tablist" role="tablist" aria-label="程式語言">%s</div>%s</div>' % (
        "".join(tabs), "".join(panes))


def _heading(m):
    tag, hid, inner = m.group(1), m.group(2), m.group(3)
    return '<%s id="%s">%s<a class="anchor" href="#%s" aria-label="連結到「%s」">%s</a></%s>' % (
        tag, hid, inner, hid, esc(re.sub(r"<[^>]+>", "", html.unescape(inner))), icon("hash"), tag)


def enhance(content):
    content = re.sub(r'<pre><code(?: class="language-([\w+-]+)")?>(.*?)</code></pre>', _code, content, flags=re.S)
    content = re.sub(r"(?:<!--code-->.*?<!--/code-->\s*){2,}", _tabs, content, flags=re.S)
    content = content.replace("<!--code-->", "").replace("<!--/code-->", "")
    content = re.sub(r"<blockquote>(.*?)</blockquote>", _callout, content, flags=re.S)
    content = re.sub(r"<table>(.*?)</table>",
                     r'<div class="table-wrap" tabindex="0" role="region" aria-label="表格，可橫向捲動"><table>\1</table></div>',
                     content, flags=re.S)
    content = re.sub(r'<(h[23]) id="([^"]+)">(.*?)</\1>', _heading, content, flags=re.S)
    content = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" rel="noopener"', content)
    return content


def plain(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


# ---------------------------------------------------------------- 文章 metadata

def classify(a):
    heads = " ".join(re.findall(r"^#{2,3}\s+(.+)$", a["body"], re.M))
    corpus = " ".join([a["title"], a["description"], " ".join(a["tags"]), heads])
    if a.get("topics"):
        topics = [t.strip() for t in a["topics"].split(",") if t.strip() in TOPIC]
    else:
        topics = [t["id"] for t in TOPICS if any(k.lower() in corpus.lower() for k in t["keywords"])]
    # 主分類：優先使用文章資料的 primary；否則取標題中最早出現的主題關鍵字；再否則取 topics 第一個
    def first_pos(tid):
        ps = [a["title"].lower().find(k.lower()) for k in TOPIC[tid]["keywords"]]
        ps = [p for p in ps if p >= 0]
        return min(ps) if ps else 10 ** 6
    fm_primary = (a.get("primary") or "").strip()
    if fm_primary in TOPIC:
        primary = fm_primary
    elif topics:
        primary = sorted(topics, key=lambda t: (first_pos(t), [x["id"] for x in TOPICS].index(t)))[0]
    else:
        primary = None
    pcorpus = " ".join([a["title"], a["description"], " ".join(a["tags"])]).lower()
    providers = [p["id"] for p in PROVIDERS if any(k.lower() in pcorpus for k in p["keywords"])]
    langs = []
    for lg in re.findall(r"^\s*```([\w+-]+)", a["body"], re.M):
        lab = LANGS.get(lg.lower())
        if lab and lab not in langs:
            langs.append(lab)
    text = re.sub(r"```.*?```", " ", a["body"], flags=re.S)
    cjk = len(re.findall(r"[\u3400-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z0-9_]+", text))
    a["minutes"] = max(1, int(math.ceil(cjk / 400.0 + words / 200.0)))
    a["topics_l"], a["primary"], a["providers"], a["langs"] = topics, primary, providers, langs
    short = a.get("short")
    if not short:
        t = a["title"]
        if "：" in t:
            short = t.split("：")[0]
        elif "？" in t:
            short = t.split("？")[0] + "？"
        else:
            short = t
    a["short"] = short
    motif = SITE.get("cover_overrides", {}).get(a["slug"])
    if not motif:
        rules = [("invapi", r"發票.*API|API.*發票"), ("hash", r"CheckMacValue|檢查碼"), ("lock", r"AES|加密"), ("webhook", r"Webhook|ReturnURL|回傳"),
                 ("faq", r"常見問題|FAQ|錯誤"), ("truck", r"^[^發]*物流"), ("card", r"金流|付款|信用卡"), ("invoice", r"發票")]
        motif = next((m for m, rx in rules if re.search(rx, a["title"], re.I)), "guide")
    a["motif"] = motif
    return a


def aurl(a):
    return "/articles/%s/" % a["slug"]


def article_primary(a):
    """每篇文章只歸入一個主分類：既有 primary，否則 data-topics 的第一個主題。"""
    p = a.get("primary")
    if p in TOPIC:
        return p
    topics = a.get("topics_l") or []
    return topics[0] if topics else None


def provider_badge(pid):
    p = PROVIDER[pid]
    lab = "%s %s" % (p["name"], p["en"]) if p["name"] != p["en"] else p["name"]
    return '<span class="badge">%s</span>' % esc(lab)


def badges(a, n=2):
    out = []
    if a["primary"]:
        out.append('<span class="badge badge-topic">%s</span>' % esc(TOPIC[a["primary"]]["name"]))
    for p in a["providers"][:1]:
        out.append(provider_badge(p))
    return "".join(out[:n])


def index_provider_ids(a):
    """索引卡片優先顯示標題對應的服務商；比較文列出標題命中的全部服務商。"""
    title = (a.get("title") or "").lower()
    hits = []
    for pid in a["providers"]:
        p = PROVIDER[pid]
        keys = [p["name"], p["en"]] + list(p.get("keywords") or [])
        if any(k and k.lower() in title for k in keys):
            hits.append(pid)
    return hits or list(a["providers"])


def index_badges(a):
    out = [provider_badge(pid) for pid in index_provider_ids(a)]
    if a["primary"]:
        out.append('<span class="badge badge-topic">%s%s</span>' % (
            icon(TOPIC[a["primary"]]["icon"]), esc(TOPIC[a["primary"]]["name"])))
    return "".join(out)


def meta_line(a):
    upd = a["updated"]
    return ('<span class="m">%s<time datetime="%s">%s</time></span><span class="m">%s約 %d 分鐘</span>' % (
        icon("calendar"), upd, upd.replace("-", "/"), icon("clock"), a["minutes"]))


def card(a, cls="acard", heading="h3", index=False):
    go = "閱讀教學" if index else "閱讀"
    badge_html = index_badges(a) if index else badges(a)
    return ('<li class="%s" data-topics="%s" data-providers="%s" data-langs="%s" data-date="%s" data-order="%d" '
            'data-text="%s"><a class="acard-link" href="%s"><div class="acard-cover">%s</div>'
            '<div class="acard-body"><div class="badges">%s</div><%s class="acard-t">%s</%s><p class="acard-d">%s</p>'
            '<div class="acard-meta">%s<span class="acard-go">%s%s</span></div></div></a></li>') % (
        cls, " ".join(a["topics_l"]), " ".join(a["providers"]), " ".join(a["langs"]), a["updated"], a["order"],
        esc(" ".join([a["title"], a["description"], " ".join(a["tags"])]).lower()), aurl(a),
        cover_svg(a["motif"], a["slug"], a["title"]), badge_html, heading, esc(a["title"]), heading,
        esc(a["description"]), meta_line(a), go, icon("arrow"))


# ---------------------------------------------------------------- 版面

def contact_email(cls=""):
    return '<!--email_off--><a%s href="mailto:%s">%s</a><!--/email_off-->' % (
        ' class="%s"' % cls if cls else "", CONTACT["email"], CONTACT["email"])


def live_tools():
    return [t for t in SITE.get("tools", []) if t.get("status") == "live"]


def home_tools_html():
    """首頁精選開發者工具（僅 live；不掛工具 JS／CSS）。"""
    by_slug = {t["slug"]: t for t in live_tools()}
    featured_slugs = [
        "ecpay-checkmacvalue",
        "ecpay-invoice-aes",
        "newebpay-tradeinfo",
        "api-error-codes",
    ]
    items = []
    for slug in featured_slugs:
        t = by_slug.get(slug)
        if not t:
            continue
        items.append(
            '<li class="home-tools-item">'
            '<a class="home-tools-link" href="/tools/%s/">'
            '<span class="home-tools-cat">%s</span>'
            '<span class="home-tools-title">%s</span>'
            '<span class="home-tools-desc">%s</span></a></li>'
            % (esc(t["slug"]), esc(t.get("category_label", "")),
               esc(t.get("short") or t["title"]), esc(t.get("description", "")))
        )
    if not items:
        return ""
    return (
        '<ul class="home-tools-list">%s</ul>'
        '<p class="home-tools-note">免費使用 · 無須註冊 · 瀏覽器本機運算</p>'
        '<p class="home-tools-more"><a class="link-arrow" href="/tools/">查看全部開發者工具'
        '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<path d="M5 12h14M13 6l6 6-6 6"/></svg></a></p>'
    ) % "".join(items)


def header_html(path):
    nav = []
    for href, label in SITE["nav"]:
        current = href == path or (href == "/radar/" and path.startswith("/radar/"))
        nav.append('<a href="%s"%s>%s</a>' % (href, ' aria-current="page"' if current else "", esc(label)))
    if live_tools():
        nav.append('<a href="/tools/"%s>開發者工具</a>' % (' aria-current="page"' if path.startswith("/tools/") else ""))
    mnav = "".join(nav) + '<a href="/about/"%s>關於與聯絡</a>' % (' aria-current="page"' if path == "/about/" else "")
    skip_href = "#main-title" if path == "/" else "#main"
    return """<a class="skip" href="{skip}">跳到主要內容</a>
<header class="hdr" data-hdr><div class="hdr-in">
<a class="brand" href="/">{logo}<span class="brand-name"><span class="brand-name-full">{site}</span><span class="brand-name-short">台灣發票筆記</span><span class="brand-name-xs">發票筆記</span></span></a>
<nav class="nav" aria-label="主選單">{nav}</nav>
<span data-tmf-member-slot></span>
<div class="hdr-act">
<button type="button" class="search-btn" data-search-open aria-label="搜尋教學文章（Ctrl+K）">{isearch}<span class="search-btn-t">搜尋教學</span><kbd data-kbd>Ctrl K</kbd></button>
<button type="button" class="icon-btn" data-theme-toggle aria-label="切換深色模式" title="切換深淺色模式">{isun}{imoon}</button>
<a class="btn btn-primary btn-sm hdr-cta" href="/services/#contact">諮詢串接</a>
<button type="button" class="icon-btn menu-btn" data-menu-toggle aria-expanded="false" aria-controls="mnav" aria-label="開啟選單">{imenu}{iclose}</button>
</div></div>
<div class="mnav" id="mnav" hidden><nav aria-label="行動版選單">{mnav}</nav><a class="btn btn-primary" href="/services/#contact">諮詢串接</a></div>
</header>""".format(skip=skip_href, logo=LOGO, site=esc(SITE["name"]), nav="".join(nav), mnav=mnav, isearch=icon("search"),
                    isun=icon("sun", "ic ic-sun"), imoon=icon("moon", "ic ic-moon"), imenu=icon("menu", "ic ic-menu"),
                    iclose=icon("close", "ic ic-close"))


def footer_html():
    topics = "".join('<li><a href="/articles/?topic=%s">%s</a></li>' % (t["id"], esc(t["name"])) for t in TOPICS)
    tools = live_tools()
    tool_items = "".join('<li><a href="/tools/%s/">%s</a></li>' % (t["slug"], esc(t.get("short") or t["title"])) for t in tools)
    tools_col = ""
    if tools:
        tools_col = ('<div class="ftr-col"><h2 class="ftr-h"><button type="button" class="ftr-tg" aria-expanded="true" '
                     'aria-controls="ftr-l-tools" disabled>開發者工具{ichev}</button></h2>'
                     '<ul id="ftr-l-tools"><li><a href="/tools/">工具首頁</a></li>{items}</ul></div>').format(
            ichev=icon("arrow", "ic ftr-chev"), items=tool_items)
    return """<footer class="ftr"><div class="wrap ftr-grid">
<div class="ftr-brand"><a class="brand" href="/">{logo}<span class="brand-name">{site}</span></a>
<p>{site}：專注台灣電子發票、金流、物流的串接與維護。整理各服務商官方文件中容易卡住的地方，也替自架網站代為串接。</p>
<p class="ftr-contact">{imail}{email}</p>
<p class="ftr-contact">{ichat}<a href="{line}" target="_blank" rel="noopener">LINE 官方帳號 {lineid}</a>（<a href="{line}" target="_blank" rel="noopener">點此加好友</a>）</p>
</div>
<div class="ftr-col"><h2 class="ftr-h"><button type="button" class="ftr-tg" aria-expanded="true" aria-controls="ftr-l1" disabled>技術教學{ichev}</button></h2><ul id="ftr-l1"><li><a href="/articles/">全部文章</a></li>{topics}</ul></div>
{tools_col}
<div class="ftr-col"><h2 class="ftr-h"><button type="button" class="ftr-tg" aria-expanded="true" aria-controls="ftr-l2" disabled>串接服務{ichev}</button></h2><ul id="ftr-l2"><li><a href="/services/">服務項目</a></li><li><a href="/services/#process">合作流程</a></li><li><a href="/services/#pricing">費用</a></li><li><a href="/pricing-calculator/">加值中心費率比較試算</a></li><li><a href="/compare/ecpay-vs-newebpay/">綠界 vs 藍新手續費比較</a></li><li><a href="/services/#contact">聯絡諮詢</a></li></ul></div>
<div class="ftr-col"><h2 class="ftr-h"><button type="button" class="ftr-tg" aria-expanded="true" aria-controls="ftr-l3" disabled>關於{ichev}</button></h2><ul id="ftr-l3"><li><a href="/about/">關於與聯絡</a></li><li><a href="/radar/">API 異動雷達</a></li><li><a href="/about/#principles">我們的原則</a></li><li><a href="/feed.xml">{irss}RSS 訂閱</a></li><li><a href="/radar/feed.xml">{irss}雷達 RSS</a></li><li><a href="/sitemap.xml">網站地圖</a></li></ul></div>
</div>
<div class="wrap ftr-bottom">
<p class="muted">本站文章僅供技術參考，不構成法律或稅務意見。API 規格以各服務商官方文件為準。服務商名稱與商標屬各公司所有，本站為獨立技術整理，與各服務商沒有合作或代理關係。</p>
<p class="muted">© {year} {site}</p>
</div></footer>""".format(logo=LOGO, site=esc(SITE["name"]), topics=topics, tools_col=tools_col, email=contact_email(), line=CONTACT["line_url"],
                         lineid=CONTACT["line_id"], imail=icon("mail"), ichat=icon("chat"), irss=icon("rss"), ichev=icon("arrow", "ic ftr-chev"),
                         year=date.today().year)


SEARCH_DIALOG = """<div class="sd" id="search" hidden>
<div class="sd-backdrop" data-search-close></div>
<div class="sd-panel" role="dialog" aria-modal="true" aria-label="搜尋教學文章">
<div class="sd-input">{isearch}<input id="sd-q" type="search" placeholder="搜尋文章、欄位或錯誤訊息，例如 CheckMacValue" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="sd-list" aria-autocomplete="list" aria-label="搜尋文章"><button type="button" class="sd-clear" data-search-clear aria-label="清除搜尋文字" hidden>{iclose}</button><button type="button" class="sd-esc" data-search-close aria-label="關閉搜尋"><span class="sd-esc-k">Esc</span><span class="sd-esc-m">關閉</span></button></div>
<ul class="sd-list" id="sd-list" role="listbox" aria-label="搜尋結果"></ul>
<div class="sd-ft"><span><kbd>↑</kbd><kbd>↓</kbd> 選擇</span><span><kbd>Enter</kbd> 開啟</span><span><kbd>Esc</kbd> 關閉</span></div>
</div></div>""".format(isearch=icon("search"), iclose=icon("close"))

THEME_JS = ("<script>(function(){try{var t=localStorage.getItem('theme');if(t!=='dark'&&t!=='light')"
            "t=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';"
            "document.documentElement.setAttribute('data-theme',t)}catch(e){}})()</script>")


# 工具頁較嚴格的 CSP（meta）：僅同源靜態資源；允許主題腳本的 inline；禁止 form 外送。
# frame-ancestors 只能由 HTTP 標頭送出（meta 會被忽略並產生 console 警告），見 serve.py。
TOOL_CSP = ("default-src 'self'; base-uri 'none'; object-src 'none'; "
            "form-action 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self' 'unsafe-inline'; connect-src 'self'; worker-src 'none'; "
            "manifest-src 'self'; media-src 'none'")


def layout(title, description, path, body, og_type="website", extra_head="", page="page", exact_title=False, robots=None, include_canonical=True):
    url = BASE + path
    # exact_title：首頁使用 site.json 的 home_title 完整標題，不再附加站名
    full_title = title if exact_title or title == SITE["name"] else "%s｜%s" % (title, SITE["name"])
    is_tool = page in ("tool", "tools")
    tool_assets = ""
    csp = ""
    robots_meta = '<meta name="robots" content="%s">\n' % robots if robots else ""
    canonical = '<link rel="canonical" href="%s">\n' % url if include_canonical else ""
    og_url = '<meta property="og:url" content="%s">\n' % url if include_canonical else ""
    if page in ("pricing-calculator", "gateway-compare"):
        tool_assets = '<link rel="stylesheet" href="/assets/fee-calculator.css?v={ver}">'.format(ver=VER)
    if page in ("radar", "radar-issue"):
        tool_assets = '<script src="/assets/radar.js?v={ver}" defer></script>'.format(ver=VER)
    if is_tool:
        tool_assets = (
            '<link rel="stylesheet" href="/assets/tools.css?v={ver}">\n'
            '<script src="/assets/tool-core.js?v={ver}" defer></script>\n'
            '<script src="/assets/tool-ui.js?v={ver}" defer></script>'
        ).format(ver=VER)
        csp = '<meta http-equiv="Content-Security-Policy" content="%s">\n' % TOOL_CSP
    return """<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ft}</title>
<meta name="description" content="{desc}">
{canonical}{robots_meta}<meta property="og:type" content="{ogt}">
<meta property="og:title" content="{ft}">
<meta property="og:description" content="{desc}">
{og_url}<meta property="og:site_name" content="{site}">
<meta property="og:locale" content="zh_TW">
<meta property="og:image" content="{base}/og.png{imgq}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{ft}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{base}/og.png{imgq}">
<meta name="twitter:image:alt" content="{ft}">
<meta name="twitter:title" content="{ft}">
<meta name="twitter:description" content="{desc}">
<meta name="theme-color" content="#F8FAFC" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0B1220" media="(prefers-color-scheme: dark)">
<meta name="color-scheme" content="light dark">
{csp}{theme}
<link rel="stylesheet" href="/assets/style.css?v={ver}">
<link rel="stylesheet" href="/_member/member.css?v=3">
<link rel="icon" href="/assets/favicon.svg{imgq}" type="image/svg+xml">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32x32.png{imgq}">
<link rel="icon" href="/favicon.ico{imgq}" sizes="any">
<link rel="apple-touch-icon" sizes="180x180" href="/apple-touch-icon.png{imgq}">
<link rel="manifest" href="/site.webmanifest">
<meta name="apple-mobile-web-app-title" content="發票筆記">
<link rel="alternate" type="application/rss+xml" title="{site}" href="/feed.xml">
<link rel="alternate" type="application/rss+xml" title="{site} API 異動雷達" href="/radar/feed.xml">
<script src="/assets/app.js?v={ver}" defer></script>
<script src="/assets/track.js?v={ver}" defer></script>
<script src="/_member/member.js?v=4" defer data-site="einvoice"></script>
{tool_assets}
{extra}
</head>
<body class="pg-{page}">
{header}
<main id="main" tabindex="-1">
{body}
</main>
{footer}
{search}
</body>
</html>
""".format(base=BASE, ft=esc(full_title), desc=esc(description), url=esc(url), ogt=og_type, site=esc(SITE["name"]),
           theme=THEME_JS, ver=VER, extra=extra_head, page=page, header=header_html(path), body=body,
           footer=footer_html(), search=SEARCH_DIALOG, csp=csp, tool_assets=tool_assets,
           canonical=canonical, robots_meta=robots_meta, og_url=og_url, imgq=IMG_Q)


def write(path, content):
    target = os.path.join(OUT, path.strip("/"), "index.html") if not path.endswith((".xml", ".txt", ".html", ".json")) else os.path.join(OUT, path.strip("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


# ---------------------------------------------------------------- 首頁區塊

def resolve_link(link, bys, heads):
    a = bys.get(link["slug"])
    if not a:
        raise SystemExit("學習路徑指向不存在的文章：%s" % link["slug"])
    href = aurl(a)
    label = link.get("label") or a["short"]
    if link.get("heading"):
        hid = next((h for h, t in heads[a["slug"]] if link["heading"] in t), None)
        if not hid:
            raise SystemExit("學習路徑找不到小標「%s」：%s" % (link["heading"], a["slug"]))
        href += "#" + hid
        label = link.get("label") or "%s：%s" % (a["short"].rstrip("？"), link["heading"])
    return href, label


def learning_path_html(bys, heads, compact=False):
    steps = []
    for i, st in enumerate(SITE.get("learning_path", [])):
        links = "".join('<li><a href="%s">%s<span>%s</span></a></li>' % (esc(h), icon("book"), esc(l))
                        for h, l in (resolve_link(x, bys, heads) for x in st["links"]))
        steps.append('<li class="lp-step"><div class="lp-node"><span>%02d</span></div><div class="lp-body"><h3>%s</h3><p>%s</p><ul class="lp-links">%s</ul></div></li>' % (
            i + 1, esc(st["title"]), esc(st["desc"]), links))
    return '<ol class="lp%s">%s</ol>' % (" lp-compact" if compact else "", "".join(steps))


def topic_path_html(tid, bys, heads):
    steps = []
    for i, st in enumerate(SITE.get("learning_path", [])):
        links = [(x, bys[x["slug"]]) for x in st["links"] if x["slug"] in bys and tid in bys[x["slug"]]["topics_l"]]
        if not links:
            continue
        lis = "".join('<li><a href="%s">%s<span>%s</span></a></li>' % (esc(h), icon("book"), esc(l))
                      for h, l in (resolve_link(x, bys, heads) for x, _ in links))
        steps.append('<li class="lp-step"><div class="lp-node"><span>%02d</span></div><div class="lp-body"><h3>%s</h3><p>%s</p><ul class="lp-links">%s</ul></div></li>' % (
            i + 1, esc(st["title"]), esc(st["desc"]), lis))
    return '<ol class="lp lp-compact">%s</ol>' % "".join(steps) if steps else ""


FLOW_NODES = [
    ("shop", "購物網站", "建立訂單", "cart"),
    ("pay", "金流 API", "建立交易、導向付款", "card"),
    ("paid", "付款成功", "交易授權完成", "success"),
    ("hook", "Webhook", "驗證簽章、更新訂單", "webhook"),
    ("inv", "電子發票開立", "加密後呼叫 API", "invoice"),
    ("log", "物流建立", "產生物流單號", "truck"),
]
FLOW_EDGES = [("e1", "shop", "pay"), ("e2", "pay", "paid"), ("e3", "paid", "hook"), ("f1", "hook", "inv"), ("f2", "hook", "log")]
FLOW_LAYOUT = {
    "d": {"vb": (600, 320), "nw": 162, "nh": 60,
          "pos": {"shop": (8, 20, 162), "pay": (219, 20, 162), "paid": (430, 20, 162), "hook": (430, 190, 162),
                  "inv": (8, 140, 162), "log": (8, 240, 162)},
          "edges": {"e1": "M170 50H219", "e2": "M381 50H430", "e3": "M511 80V190",
                    "f1": "M430 220H330C292 220 292 170 254 170H170", "f2": "M430 220H330C292 220 292 270 254 270H170"},
          "heads": {"e1": "m211 44 8 6-8 6", "e2": "m422 44 8 6-8 6", "e3": "m505 182 6 8 6-8",
                    "f1": "m178 164-8 6 8 6", "f2": "m178 264-8 6 8 6"},
          "labels": [(500, 128, "end", "Webhook POST"), (500, 144, "end", "付款結果通知"), (380, 244, "middle", "觸發後續作業")]},
    "m": {"vb": (340, 474), "nw": 200, "nh": 56,
          "pos": {"shop": (70, 8, 200), "pay": (70, 98, 200), "paid": (70, 188, 200), "hook": (70, 278, 200),
                  "inv": (4, 404, 160), "log": (176, 404, 160)},
          "edges": {"e1": "M170 64V98", "e2": "M170 154V188", "e3": "M170 244V278",
                    "f1": "M170 334V358Q170 370 158 370H96Q84 370 84 382V404",
                    "f2": "M170 334V358Q170 370 182 370H244Q256 370 256 382V404"},
          "heads": {"e1": "m164 90 6 8 6-8", "e2": "m164 180 6 8 6-8", "e3": "m164 270 6 8 6-8",
                    "f1": "m78 396 6 8 6-8", "f2": "m250 396 6 8 6-8"},
          "labels": [(180, 265, "start", "Webhook POST · 付款結果通知")]},
}


def _flow_svg(kind):
    L = FLOW_LAYOUT[kind]
    w, h = L["vb"]
    nh = L["nh"]
    edges = []
    for eid, a, b in FLOW_EDGES:
        d = L["edges"][eid]
        edges.append('<g class="fx-e" data-edge="%s" data-from="%s" data-to="%s" data-state="done"><path class="fx-eb" d="%s"/>'
                     '<path class="fx-eo" d="%s" pathLength="1"/><path class="fx-eh" d="%s"/></g>' % (eid, a, b, d, d, L["heads"][eid]))
    labels = "".join('<text class="fx-l" x="%d" y="%d" text-anchor="%s">%s</text>' % (x, y, an, esc(s)) for x, y, an, s in L["labels"])
    nodes = []
    for nid, title, sub, ic in FLOW_NODES:
        x, y, nw = L["pos"][nid]
        nodes.append(
            '<g class="fx-n" data-node="%s" data-state="done" transform="translate(%d %d)">'
            '<rect class="fx-ring" x="-4" y="-4" width="%d" height="%d" rx="15"/>'
            '<rect class="fx-nb" width="%d" height="%d" rx="12"/>'
            '<rect class="fx-ib" x="11" y="%d" width="32" height="32" rx="9"/>'
            '<svg class="fx-i" x="18" y="%d" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">%s</svg>'
            '<text class="fx-t" x="53" y="%d">%s</text><text class="fx-s" x="53" y="%d">%s</text>'
            '<circle class="fx-dot" cx="%d" cy="13" r="3.5"/></g>' % (
                nid, x, y, nw + 8, nh + 8, nw, nh, (nh - 32) // 2, (nh - 18) // 2, ICON_PATHS[ic],
                nh // 2 - 3, esc(title), nh // 2 + 14, esc(sub), nw - 13))
    return ('<svg class="fx-svg fx-%s" viewBox="0 0 %d %d" aria-hidden="true" focusable="false">'
            '<g class="fx-edges">%s</g>%s<g class="fx-pts"></g>%s</svg>') % (kind, w, h, "".join(edges), labels, "".join(nodes))


def hero_flow():
    req = ('<span class="tok-com">// 示意：你的伺服器收到付款結果通知</span>\n'
           '<span class="tok-kw">POST</span> /your-shop/webhooks/payment\n'
           '<span class="tok-key">X-Signature</span>: sha256=9f2c…a81e\n'
           '{ <span class="tok-key">"order_no"</span>: <span class="tok-str">"SHOP-0001"</span>, <span class="tok-key">"status"</span>: <span class="tok-str">"paid"</span>, <span class="tok-key">"amount"</span>: <span class="tok-num">1280</span> }')
    res = ('<span class="tok-num">200</span> OK\n'
           '{ <span class="tok-key">"invoice"</span>: <span class="tok-str">"issued"</span>, <span class="tok-key">"shipment"</span>: <span class="tok-str">"created"</span> }')
    return """<figure class="fx" data-flow aria-label="API 串接流程示意圖：購物網站建立訂單，呼叫金流 API，付款成功後金流端以 Webhook 通知你的伺服器，驗證簽章後再開立電子發票並建立物流單">
<div class="fx-hd"><span class="fx-title"><span class="fx-live" aria-hidden="true"></span>API 串接流程</span><span class="badge badge-demo">流程示意</span></div>
<div class="fx-graph">{d}{m}</div>
<button type="button" class="fx-code-tg" data-fx-code-toggle aria-expanded="false" aria-controls="fx-code">{icode}<span data-fx-code-label>查看請求／回應範例</span></button>
<div class="fx-code" id="fx-code">
<div class="fx-ch"><span class="fx-step" data-flow-step>步驟 6 / 6</span><span class="fx-ev" data-flow-ev>invoice.issued · shipment.created</span></div>
<div class="fx-io"><div><span class="fx-k">請求</span><pre data-flow-req>{req}</pre></div><div><span class="fx-k">回應</span><pre data-flow-res>{res}</pre></div></div>
</div>
<figcaption class="fx-note">示意流程與假資料：路徑、欄位與事件名稱僅供說明，不代表任何服務商的實際 API 規格。</figcaption>
</figure>""".format(d=_flow_svg("d"), m=_flow_svg("m"), req=req, res=res, icode=icon("code"))


def providers_html(articles):
    have, svc = [], []
    for p in PROVIDERS:
        n = sum(1 for a in articles if p["id"] in a["providers"])
        name = "%s <span>%s</span>" % (esc(p["name"]), esc(p["en"])) if p["name"] != p["en"] else esc(p["name"])
        if n:
            have.append(
                '<li><a class="pv-name pv-card" href="/articles/?provider=%s">'
                '<span class="pv-dot pv-dot-on" aria-hidden="true"></span>'
                '<span class="pv-card-name">%s</span>'
                '<small>%d 篇</small>%s</a></li>'
                % (p["id"], name, n, icon("arrow"))
            )
        else:
            svc.append('<li><span class="pv-name pv-soon">%s</span></li>' % name)
    out = '<div class="pv-grp"><p class="pv-k"><span class="pv-dot pv-dot-on" aria-hidden="true"></span>已有教學</p><ul class="pv-list">%s</ul></div>' % "".join(have)
    if svc:
        out += ('<div class="pv-grp"><p class="pv-k"><span class="pv-dot" aria-hidden="true"></span>可協助串接・教學整理中</p>'
                '<ul class="pv-list pv-list-svc">%s</ul></div>') % "".join(svc)
    return out


BENTO_FEATURE = ["einvoice", "payment"]


def bento_html(articles, heads):
    tiles, minor = [], []
    for t in TOPICS:
        # 首頁主題卡連到 /articles/?topic= 篩選頁，篇數與篩選器相同：依標籤命中（跨主題可重複）
        arts = [a for a in articles if t["id"] in a["topics_l"]]
        motif = TOPIC_MOTIF.get(t["id"], "guide")
        tone = tone_of(motif)
        more = ('<a class="bt-more" href="/articles/?topic=%s">查看 %d 篇%s</a>' % (t["id"], len(arts), icon("arrow"))) if arts else '<span class="bt-more bt-soon">教學整理中</span>'
        if t["id"] in BENTO_FEATURE:
            prev = "".join('<li><a href="%s">%s</a></li>' % (aurl(a), esc(a["short"])) for a in arts[:3])
            tiles.append('<article class="bt bt-feat tone-%s"><div class="bt-art">%s</div><div class="bt-body"><div class="bt-hd"><span class="bt-ic">%s</span><h3>%s</h3><span class="bt-n">%d 篇</span></div>'
                         '<p>%s</p><ul class="bt-list">%s</ul>%s</div></article>' % (
                             tone, cover_svg(motif, "bento-" + t["id"], t["name"], bento=True), icon(t["icon"]), esc(t["name"]), len(arts), esc(t["desc"]), prev, more))
        else:
            minor.append('<article class="bt bt-mini tone-%s"><div class="bt-hd"><span class="bt-ic">%s</span><h3>%s</h3><span class="bt-n">%d 篇</span></div>'
                         '<p>%s</p>%s%s</article>' % (tone, icon(t["icon"]), esc(t["name"]), len(arts), esc(t["desc"]), more, mini_vis(t["id"])))
    return '<div class="bento">%s<div class="bento-minor">%s</div></div>' % ("".join(tiles), "".join(minor))


def featured_html(articles, featured):
    rest = [a for a in articles if a is not featured][:3]
    big = ('<a class="ft-big" href="%s"><div class="ft-cover">%s</div><div class="ft-body"><div class="badges"><span class="badge badge-accent">精選</span>%s</div>'
           '<h3>%s</h3><p>%s</p><div class="acard-meta">%s<span class="acard-go">閱讀全文%s</span></div></div></a>') % (
        aurl(featured), cover_svg(featured["motif"], "ft-" + featured["slug"], featured["title"]), badges(featured),
        esc(featured["title"]), esc(featured["description"]), meta_line(featured), icon("arrow"))
    rows = "".join(('<li><a class="ft-row" href="%s"><div class="ft-thumb">%s</div><div><div class="badges">%s</div>'
                    '<h3>%s</h3><p class="ft-d">%s</p><div class="acard-meta">%s</div></div></a></li>') % (
        aurl(a), cover_svg(a["motif"], "th-" + a["slug"], a["title"]), badges(a, 1), esc(a["title"]), esc(a["description"]), meta_line(a)) for a in rest)
    return '<div class="ft">%s<ul class="ft-list">%s</ul></div>' % (big, rows)


# ---------------------------------------------------------------- 文章頁

def side_nav(articles, current):
    groups = []
    for t in TOPICS:
        arts = [a for a in articles if a["primary"] == t["id"]]
        if not arts:
            continue
        items = "".join('<li><a href="%s"%s>%s</a></li>' % (
            aurl(a), ' aria-current="page"' if a is current else "", esc(a["short"])) for a in arts)
        groups.append('<div class="sn-group" data-open="%s"><button type="button" class="sn-toggle" aria-expanded="%s">%s<span>%s</span>%s</button>'
                      '<ul class="sn-list"%s>%s</ul></div>' % (
                          "true", "true", icon(t["icon"]), esc(t["name"]), icon("arrow", "ic sn-chev"), "", items))
    return ('<div class="sn"><p class="sn-h">技術教學</p><a class="sn-all" href="/articles/">%s全部文章</a>%s'
            '<p class="sn-h">學習路徑</p><ol class="sn-path">%s</ol></div>') % (
        icon("layers"), "".join(groups),
        "".join('<li><a href="%s"><span>%02d</span>%s</a></li>' % (esc(PATH_LINKS[i]), i + 1, esc(s["title"])) for i, s in enumerate(SITE.get("learning_path", []))))


def toc_html(tokens):
    def walk(ts, depth):
        out = []
        for t in ts:
            sub = walk(t.get("children", []), depth + 1) if depth < 3 else ""
            out.append('<li><a href="#%s" data-toc="%s">%s</a>%s</li>' % (t["id"], t["id"], esc(plain(t["name"])), sub))
        return ('<ul>%s</ul>' % "".join(out)) if out else ""
    return walk(tokens, 2)


# ---------------------------------------------------------------- 先看結論與常見問題（SEO P0）

GUIDES_PATH = os.path.join(ROOT, "data", "article-guides.json")
TLDR_ID = "先看結論"
FAQ_ID = "常見問題"


def _norm_text(s):
    return re.sub(r"\s+", "", s.replace("**", "").replace("`", ""))


def visible_text(fragment):
    """取可見文字：行內標籤直接移除（不加空白），區塊結尾換成空白，結果與頁面顯示文字一致。"""
    fragment = re.sub(r'<a class="anchor".*?</a>', "", fragment, flags=re.S)
    fragment = re.sub(r"</?(?:strong|em|b|i|code|a|span|small|mark|kbd|sub|sup)(?:\s[^>]*)?/?>", "", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip()


def extract_content_faq(content):
    """從文章本文既有的「常見問題」段落取出 Q&A（### Q1：問題 + 其後內容），轉成純文字。"""
    m = re.search(r'<h2 id="([^"]+)">常見問題', content)
    if not m:
        return None, []
    start = m.end()
    nxt = re.search(r"<h2 ", content[start:])
    sec = content[start:start + nxt.start()] if nxt else content[start:]
    faq = []
    parts = re.split(r'<h3 id="[^"]+">(.*?)</h3>', sec, flags=re.S)
    for i in range(1, len(parts) - 1, 2):
        q = re.sub(r"^Q\d+\s*[：:]\s*", "", visible_text(parts[i]))
        a = visible_text(parts[i + 1])
        if q and a:
            faq.append((q, a))
    return m.group(1), faq


def load_guides(articles, rendered):
    """讀取 data/article-guides.json，回傳 slug -> {tldr, faq, faq_id, faq_existing}。
    rendered: slug -> 文章本文 HTML（enhance 後），用來擷取既有常見問題並驗證內容出自本文。"""
    if not os.path.isfile(GUIDES_PATH):
        return {}
    with open(GUIDES_PATH, encoding="utf-8") as f:
        raw = json.load(f)
    check_simplified(json.dumps(raw, ensure_ascii=False), GUIDES_PATH)
    bys = {a["slug"]: a for a in articles}
    out = {}
    for slug, g in raw.get("articles", {}).items():
        if slug not in bys:
            raise SystemExit("article-guides.json 指向不存在的文章：" + slug)
        tldr = [t.strip() for t in g.get("tldr", []) if t.strip()]
        if len(tldr) < 2:
            raise SystemExit("先看結論至少要 2 點：" + slug)
        existing = bool(g.get("faq_from_content"))
        if existing:
            faq_id, faq = extract_content_faq(rendered[slug])
            if not faq_id or len(faq) < 2:
                raise SystemExit("文章本文找不到既有常見問題：" + slug)
        else:
            faq_id = FAQ_ID
            faq = [(q.strip(), a.strip()) for q, a in g.get("faq", [])]
            if len(faq) < 2:
                raise SystemExit("常見問題至少要 2 題：" + slug)
            if re.search(r'<h2 id="[^"]+">常見問題', rendered[slug]):
                raise SystemExit("文章本文已有常見問題，請改用 faq_from_content：" + slug)
            # 防呆：答案中的英數識別字、數字都必須出現在文章本文
            body_txt = _norm_text(plain(rendered[slug]))
            for q, a in faq:
                for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_/\.\-]{2,}|\d[\d,\.]*", q + a):
                    if tok.strip(".") not in body_txt:
                        raise SystemExit("常見問題內容「%s」未出現在文章本文：%s" % (tok, slug))
        out[slug] = {"tldr": tldr, "faq": faq, "faq_id": faq_id, "faq_existing": existing}
    return out


def tldr_html(items):
    return ('<aside class="tldr" id="%s" aria-labelledby="tldr-h"><p class="tldr-h" id="tldr-h">%s先看結論</p>'
            '<ul>%s</ul></aside>') % (TLDR_ID, icon("check"), "".join("<li>%s</li>" % esc(x) for x in items))


def faq_html(faq):
    return ('<section class="article-faq" id="%s" aria-labelledby="article-faq-h"><h2 id="article-faq-h">常見問題</h2>%s</section>') % (
        FAQ_ID, "".join('<div class="faq-item"><h3 class="faq-q">%s</h3><p class="faq-a">%s</p></div>' % (esc(q), esc(a))
                       for q, a in faq))


def faq_ld(faq):
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}


def article_page(a, articles, i_order, guide=None):
    content, toc, tokens = md_to_html(a["body"])
    content = enhance(content)
    path = aurl(a)
    ld = {
        "@context": "https://schema.org", "@type": "TechArticle",
        "headline": a["title"], "description": a["description"],
        "datePublished": a["date"], "dateModified": a["updated"],
        "inLanguage": "zh-Hant-TW", "mainEntityOfPage": BASE + path,
        "author": {"@type": "Organization", "name": SITE["name"]},
        "publisher": {"@type": "Organization", "name": SITE["name"]},
        "image": BASE + "/og.png" + IMG_Q,
    }
    crumbs = [("首頁", "/"), ("教學文章", "/articles/")]
    if a["primary"]:
        crumbs.append((TOPIC[a["primary"]]["name"], "/articles/?topic=%s" % a["primary"]))
    bl = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": BASE + u} for i, (n, u) in enumerate(crumbs[:2])] + [
        {"@type": "ListItem", "position": 3, "name": a["title"], "item": BASE + path}]}
    extra = ('<meta property="article:published_time" content="%s">\n'
             '<meta property="article:modified_time" content="%s">\n'
             '%s\n'
             '%s') % (
        a["date"], a["updated"], ld_script(ld), ld_script(bl))
    if guide:
        extra += "\n" + ld_script(faq_ld(guide["faq"]))
    seq = sorted(articles, key=lambda x: x["order"])
    k = seq.index(a)
    prev_a = seq[k - 1] if k > 0 else None
    next_a = seq[k + 1] if k + 1 < len(seq) else None
    pager = '<nav class="pager" aria-label="上一篇與下一篇">%s%s</nav>' % (
        ('<a class="pg-prev" href="%s"><span class="pg-l">%s上一篇</span><span class="pg-t">%s</span></a>' % (aurl(prev_a), icon("arrow-left"), esc(prev_a["short"]))) if prev_a else "<span></span>",
        ('<a class="pg-next" href="%s"><span class="pg-l">下一篇%s</span><span class="pg-t">%s</span></a>' % (aurl(next_a), icon("arrow"), esc(next_a["short"]))) if next_a else "<span></span>")

    def score(b):
        return (len(set(a["topics_l"]) & set(b["topics_l"])) * 2 + len(set(a["providers"]) & set(b["providers"]))
                + len(set(a["tags"]) & set(b["tags"])))
    rel = sorted([b for b in articles if b is not a], key=lambda b: (-score(b), b["order"]))[:3]
    related = '<section class="related" aria-labelledby="rel-h"><h2 id="rel-h" class="sec-h">相關技術教學</h2><ul class="rel-list">%s</ul></section>' % "".join(
        '<li><a href="%s"><div class="badges">%s</div><span class="rel-t">%s</span><span class="acard-meta">%s</span></a></li>' % (
            aurl(b), badges(b, 1), esc(b["title"]), meta_line(b)) for b in rel)
    crumb_html = "".join(('<li><a href="%s">%s</a></li>' % (esc(u), esc(n))) for n, u in crumbs)
    langs = "".join('<span class="chip">%s%s</span>' % (icon("code"), esc(l)) for l in a["langs"])
    tags = "".join('<span class="tag">%s</span>' % esc(t) for t in a["tags"])
    toc_block = toc_html(tokens)
    if guide:
        tldr_li = '<li><a href="#%s" data-toc="%s">先看結論</a></li>' % (TLDR_ID, TLDR_ID)
        faq_li = "" if guide["faq_existing"] else '<li><a href="#%s" data-toc="%s">常見問題</a></li>' % (FAQ_ID, FAQ_ID)
        if toc_block.startswith("<ul>") and toc_block.endswith("</ul>"):
            toc_block = "<ul>" + tldr_li + toc_block[4:-5] + faq_li + "</ul>"
        else:
            toc_block = "<ul>%s%s</ul>" % (tldr_li, faq_li)
    learn = SITE.get("learn", {}).get(a["slug"], [])
    learn_html = ('<section class="learn" aria-labelledby="learn-h"><p class="learn-h" id="learn-h">%s本篇你將學會</p><ul>%s</ul></section>' % (
        icon("check"), "".join("<li>%s</li>" % esc(x) for x in learn))) if learn else ""
    lang_heads = []
    for t in tokens:
        mm = re.match(r"^(Python|Node\.js|PHP) 範例$", plain(t["name"]))
        if mm:
            lang_heads.append((mm.group(1), t["id"]))
    lang_html = ('<nav class="lang-jump" aria-label="範例程式語言"><span class="lang-jump-k">%s範例語言</span>%s</nav>' % (
        icon("code"), "".join('<a href="#%s">%s</a>' % (hid, esc(n)) for n, hid in lang_heads))) if len(lang_heads) >= 2 else ""
    matched_tools = [t for t in live_tools() if a["slug"] in t.get("articles", [])][:3]
    tool_entry = ""
    if len(matched_tools) == 1:
        t = matched_tools[0]
        tool_entry = (
            '<aside class="tool-entry" aria-label="相關開發者工具">'
            '<p>需要快速驗證時，可用本站<strong>%s</strong>（瀏覽器本機運算，不上傳金鑰）。</p>'
            '<a class="btn btn-primary btn-sm" href="/tools/%s/" data-track="article_tool_cta" data-tool="%s">開啟工具</a></aside>'
        ) % (esc(t["title"]), esc(t["slug"]), esc(t["slug"]))
    elif len(matched_tools) >= 2:
        items = "".join(
            '<li><span class="tool-entry-name">%s</span>'
            '<a class="btn btn-primary btn-sm" href="/tools/%s/" data-track="article_tool_cta" data-tool="%s">開啟工具</a></li>'
            % (esc(t["title"]), esc(t["slug"]), esc(t["slug"]))
            for t in matched_tools
        )
        tool_entry = (
            '<aside class="tool-entry tool-entry-multi" aria-label="相關開發者工具">'
            '<p>需要快速驗證時，可用下列本站工具（瀏覽器本機運算，不上傳金鑰）。</p>'
            '<ul class="tool-entry-list">%s</ul></aside>'
        ) % items
    body = """<div class="doc-bar"><button type="button" class="doc-bar-btn" data-drawer="doc-nav" aria-controls="doc-nav" aria-expanded="false">{ilayers}文章導覽</button><button type="button" class="doc-bar-btn" data-drawer="doc-toc" aria-controls="doc-toc" aria-expanded="false">{ilist}本頁目錄</button></div>
<div class="doc">
<aside class="doc-side drawer" id="doc-nav" aria-label="技術文件導覽"><div class="drawer-hd"><span>文章導覽</span><button type="button" class="icon-btn" data-drawer-close aria-label="關閉">{iclose}</button></div>{side}</aside>
<article class="post doc-main">
<nav class="crumbs" aria-label="麵包屑"><ol>{crumbs}</ol></nav>
<header class="post-hd">
<div class="badges">{badges}</div>
<h1>{t}</h1>
<p class="post-lead">{desc}</p>
<div class="post-meta"><span class="m">{ical}發布 <time datetime="{d}">{d}</time></span><span class="m">更新 <time datetime="{u}">{u}</time></span><span class="m">{iclock}約 {mins} 分鐘閱讀</span>{langs}</div>
<div class="tags">{tags}</div>
{learn}{langj}{tool_entry}</header>
{tldr}<div class="content">{c}</div>
{faqbody}<aside class="disclaimer"><strong>免責聲明：</strong>本文為一般技術整理，不構成法律、稅務或會計意見。API 欄位與規則可能隨服務商更新而改變，正式上線前請以官方最新文件及實際測試結果為準；稅務問題請洽所轄國稅局或會計師。</aside>
{pager}
{related}
<aside class="cta"><div class="cta-txt"><h2>卡在串接？</h2><p>如果你的網站需要代為串接電子發票、金流或物流，或是既有串接需要維護，歡迎參考<a href="/services/">服務說明</a>，或直接聯絡我們：</p></div>
<p class="cta-links"><span>{imail}Email：{email}</span><span>{ichat}LINE 官方帳號：<a href="{line}" target="_blank" rel="noopener">{lineid}</a>（<a href="{line}" target="_blank" rel="noopener">點此加好友</a>）</span></p></aside>
</article>
<aside class="doc-toc drawer" id="doc-toc" aria-label="本頁目錄"><div class="drawer-hd"><span>本頁目錄</span><button type="button" class="icon-btn" data-drawer-close aria-label="關閉">{iclose}</button></div><div class="toc"><p class="toc-h">本頁目錄</p>{toc}<a class="toc-top" href="#main">回到頂端</a></div></aside>
</div>
<div class="drawer-backdrop" data-drawer-close hidden></div>""".format(
        ilayers=icon("layers"), ilist=icon("list"), iclose=icon("close"), side=side_nav(articles, a), crumbs=crumb_html,
        badges=badges(a), t=esc(a["title"]), desc=esc(a["description"]), ical=icon("calendar"), iclock=icon("clock"),
        d=a["date"], u=a["updated"], mins=a["minutes"], langs=langs, tags=tags, c=content, pager=pager, related=related,
        imail=icon("mail"), ichat=icon("chat"), email=contact_email(), line=CONTACT["line_url"], lineid=CONTACT["line_id"],
        toc=toc_block, learn=learn_html, langj=lang_html, tool_entry=tool_entry,
        tldr=tldr_html(guide["tldr"]) if guide else "",
        faqbody=("" if guide["faq_existing"] else faq_html(guide["faq"])) if guide else "")
    return path, layout(a["title"], a["description"], path, body, og_type="article", extra_head=extra, page="article"), content


# ---------------------------------------------------------------- 文章列表

QUICK_TOPICS = ("einvoice", "payment", "logistics")  # 手機版常用分類；其餘分類在「更多篩選」面板
TOPIC_TITLE = {"einvoice": "電子發票串接教學", "payment": "金流支付串接教學", "logistics": "物流配送串接教學",
               "security": "API 安全與加密", "webhook": "Webhook 與回傳處理", "debug": "常見錯誤與除錯"}


def list_page(articles, featured, topic_paths, featured_slug=None):
    def prov_btn(v, lab, n):
        return ('<button type="button" class="fchip" data-filter="provider" data-value="%s" aria-pressed="false">'
                '<span class="fchip-t">%s</span>%s<span class="fchip-n">%d</span></button>' % (
                    esc(v), esc(lab), icon("check", "ic fchip-check"), n))
    def group(name, key, opts):
        if key == "provider":
            btns = "".join(prov_btn(v, lab, n) for v, lab, n in opts if n)
        else:
            btns = "".join('<button type="button" class="fchip" data-filter="%s" data-value="%s" aria-pressed="false"><span class="fchip-t">%s</span><span class="fchip-n">%d</span></button>' % (
                key, esc(v), esc(lab), n) for v, lab, n in opts if n)
        extra = " fgroup-provider" if key == "provider" else ""
        return ('<fieldset class="fgroup%s"><legend>%s</legend><div class="fchips">%s</div></fieldset>' % (extra, name, btns)) if btns else ""
    topic_opts = [(t["id"], t["name"], sum(1 for a in articles if t["id"] in a["topics_l"])) for t in TOPICS]
    prov_opts = [(p["id"], "%s %s" % (p["name"], p["en"]) if p["name"] != p["en"] else p["name"], sum(1 for a in articles if p["id"] in a["providers"])) for p in PROVIDERS]
    all_langs = []
    for a in articles:
        for l in a["langs"]:
            if l not in all_langs:
                all_langs.append(l)
    lang_opts = [(l, l, sum(1 for a in articles if l in a["langs"])) for l in all_langs]
    prov_grid = "".join(prov_btn(v, lab, n) for v, lab, n in prov_opts if n)
    pm = SITE["pages"]["articles"]
    def list_card(a):
        html = card(a, index=True)
        # 未篩選的靜態 HTML：精選已在 kb-feat-list 顯示，grid 內同篇先 hidden，避免無 JS 重複
        if featured_slug and a["slug"] == featured_slug:
            html = html.replace('<li class="acard"', '<li class="acard" hidden', 1)
        return html
    cards = "".join(list_card(a) for a in sorted(articles, key=lambda x: x["order"]))
    # 手機版常用分類 Quick Filters（只列出有文章的主分類）
    quick = "".join('<button type="button" class="fchip qchip" data-filter="topic" data-value="%s" aria-pressed="false">%s<span class="fchip-n">%d</span></button>' % (
        esc(v), esc(lab), n) for v, lab, n in topic_opts if n and v in QUICK_TOPICS)
    # 分類情境（沿用 ?topic= 路由；canonical 一律指向 /articles/）
    ctx = {t["id"]: {"title": TOPIC_TITLE.get(t["id"], t["name"]), "name": t["name"], "desc": t["desc"],
                     "count": sum(1 for a in articles if t["id"] in a["topics_l"]), "path": bool(topic_paths.get(t["id"]))} for t in TOPICS}
    tpls = "".join('<template id="kbp-%s">%s</template>' % (tid, h) for tid, h in topic_paths.items() if h)
    return """<section class="kb-hero"><div class="wrap">
<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li><li><a href="/articles/" aria-current="page">教學文章</a></li></ol></nav>
<div class="kb-title"><h1 id="kb-h1" data-default="教學文章">教學文章</h1><a class="kb-back" href="/articles/" data-kb-back hidden>{iback}全部文章</a></div>
<p class="lead" id="kb-lead" data-default="{desc}">{desc}</p>
<form class="kb-search" role="search" onsubmit="return false"><label class="sr-only" for="kb-q">搜尋文章</label>{isearch}<input id="kb-q" type="search" placeholder="搜尋標題、摘要或標籤" autocomplete="off"><button type="button" class="kb-k" data-search-open aria-label="開啟全站搜尋">全文搜尋 <kbd data-kbd>Ctrl K</kbd></button></form>
<div class="kb-prov" role="group" aria-label="依服務商篩選">{provgrid}</div>
<p class="kb-stats" id="kb-stats" data-default="{n} 篇教學 · {tn} 個技術主題 · 依官方文件整理並附參考資料">{n} 篇教學 · {tn} 個技術主題 · 依官方文件整理並附參考資料</p>
</div></section>
<div class="wrap kb">
<aside class="kb-filters" aria-label="篩選文章"><div class="kb-fhd"><span class="kb-ftitle">{ifilter}篩選</span><button type="button" class="kb-ftoggle" data-filter-toggle aria-expanded="false" aria-controls="kb-fpanel">{ifilter}<span class="kb-ftoggle-t">更多篩選</span><span class="kb-ftoggle-n" data-filter-n></span></button><button type="button" class="link-btn" data-filter-clear hidden>清除篩選</button></div><div class="kb-fpanel" id="kb-fpanel">{g2}{g1}{g3}</div><div class="kb-quick" role="group" aria-label="常用分類"><span class="kb-quick-k">常用分類</span>{quick}</div></aside>
<section class="kb-results" aria-label="文章列表">
<div class="kb-bar"><p class="kb-count" aria-live="polite">共 {n} 篇</p><div class="kb-tools"><div class="kb-view" role="group" aria-label="檢視模式"><button type="button" class="kb-vbtn" data-view="card" aria-pressed="true" title="卡片模式">{igrid}<span>卡片</span></button><button type="button" class="kb-vbtn" data-view="list" aria-pressed="false" title="緊湊列表模式">{ilist}<span>列表</span></button></div><label class="kb-sort">排序<select id="kb-sort"><option value="order">學習順序</option><option value="date">最近更新</option></select></label></div></div>
<div class="kb-featured" data-featured>{feat}</div>
<ul class="kb-grid">{cards}</ul>
<div class="kb-empty" hidden><p data-empty-msg>沒有符合條件的文章。</p><div class="kb-empty-act"><button type="button" class="btn btn-ghost" data-filter-clear>看全部文章</button><a class="btn btn-ghost" href="/services/">了解串接服務</a></div></div>
<div class="kb-more-wrap"><button type="button" class="btn btn-ghost" id="kb-more" hidden>載入更多</button></div>
</section>
</div>
<section class="wrap kb-path" aria-labelledby="kbp-h"><div class="sec-head"><p class="eyebrow" id="kbp-eyebrow" data-default="學習路徑">學習路徑</p><h2 id="kbp-h" class="sec-h" data-default="不知道從哪裡開始？照順序讀">不知道從哪裡開始？照順序讀</h2></div><div id="kbp-body">{path}</div><p class="kbp-all" data-kbp-all hidden><a class="link-arrow" href="/articles/">看完整學習路徑與全部文章{iarrow}</a></p>{tpls}</section>
<script type="application/json" id="kb-ctx-data">{ctx}</script>""".format(
        desc=esc(pm["description"]), isearch=icon("search"), n=len(articles), tn=sum(1 for t in topic_opts if t[2]),
        ifilter=icon("filter"), g2=group("服務商", "provider", prov_opts), g1=group("技術主題", "topic", topic_opts),
        g3=group("範例語言", "lang", lang_opts), feat=featured, cards=cards, path="{{path}}", quick=quick, provgrid=prov_grid,
        iback=icon("arrow-left"), igrid=icon("layers"), ilist=icon("list"), iarrow=icon("arrow"), tpls=tpls,
        ctx=json.dumps(ctx, ensure_ascii=False).replace("</", "<\\/"))


# ---------------------------------------------------------------- main

def main():
    check_only = "--check" in sys.argv
    articles = []
    adir = os.path.join(CONTENT, "articles")
    for name in sorted(os.listdir(adir)):
        if not name.endswith(".md"):
            continue
        p = os.path.join(adir, name)
        with open(p, encoding="utf-8") as f:
            text = f.read()
        check_simplified(text, p)
        meta, body = parse_front_matter(text, p)
        if meta["draft"]:
            continue
        meta["body"] = body
        articles.append(classify(meta))
    slugs = [a["slug"] for a in articles]
    if len(slugs) != len(set(slugs)):
        raise SystemExit("slug 重複")
    pages = {}
    pdir = os.path.join(CONTENT, "pages")
    for name in sorted(os.listdir(pdir)):
        if name.endswith(".html"):
            with open(os.path.join(pdir, name), encoding="utf-8") as f:
                t = f.read()
            check_simplified(t, name)
            pages[name[:-5]] = t
    for k in ("site.json",):
        with open(os.path.join(ROOT, k), encoding="utf-8") as f:
            check_simplified(f.read(), k)
    for name in sorted(os.listdir(STATIC)):
        if name.endswith((".js", ".css", ".svg")):
            with open(os.path.join(STATIC, name), encoding="utf-8") as f:
                check_simplified(f.read(), name)
    radar_issues = radar_pages.load_issues()
    for issue in radar_issues:
        check_simplified(json.dumps(issue, ensure_ascii=False), "radar:" + issue["slug"])
    articles.sort(key=lambda a: (a["date"], a["slug"]), reverse=True)
    # 閱讀順序：先依學習路徑，再依日期（新到舊）
    path_order = []
    for st in SITE.get("learning_path", []):
        for l in st["links"]:
            if l["slug"] not in path_order:
                path_order.append(l["slug"])
    for i, a in enumerate(sorted(articles, key=lambda a: (path_order.index(a["slug"]) if a["slug"] in path_order else 1000, articles.index(a)))):
        a["order"] = i
    bys = {a["slug"]: a for a in articles}
    heads = {}
    for a in articles:
        _, _, tokens = md_to_html(a["body"])
        flat = []

        def walk(ts):
            for t in ts:
                flat.append((t["id"], plain(t["name"])))
                walk(t.get("children", []))
        walk(tokens)
        heads[a["slug"]] = flat
    lp = learning_path_html(bys, heads)  # 同時驗證學習路徑連結都存在
    PATH_LINKS[:] = [resolve_link(st["links"][0], bys, heads)[0] for st in SITE.get("learning_path", [])]
    if check_only:
        print("CHECK OK: %d 篇文章、%d 個頁面、學習路徑 %d 步、雷達 %d 期" % (len(articles), len(pages), len(SITE.get("learning_path", [])), len(radar_issues)))
        return

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(STATIC, os.path.join(OUT, "assets"))
    # GB-118：1200x630 OG 分享圖（static/og.png）發佈到網站根目錄 /og.png
    og_src = os.path.join(STATIC, "og.png")
    if os.path.isfile(og_src):
        shutil.copy2(og_src, os.path.join(OUT, "og.png"))
    # iOS／瀏覽器會直接請求根目錄的這些圖示（由 tools/make_app_icons.py 產生）
    for fn in ROOT_ICON_FILES:
        src = os.path.join(STATIC, fn)
        if not os.path.isfile(src):
            raise SystemExit("缺少圖示 static/%s（請執行 tools/make_app_icons.py）" % fn)
        shutil.copy2(src, os.path.join(OUT, fn))
    manifest_src = os.path.join(STATIC, "site.webmanifest")
    if not os.path.isfile(manifest_src):
        raise SystemExit("缺少 static/site.webmanifest")
    with open(manifest_src, encoding="utf-8") as mf:
        manifest = json.load(mf)
    for icon_item in manifest.get("icons", []):
        src = icon_item.get("src") or ""
        if src.startswith("/") and "?v=" not in src:
            icon_item["src"] = src + IMG_Q
    with open(os.path.join(OUT, "site.webmanifest"), "w", encoding="utf-8", newline="\n") as mf:
        json.dump(manifest, mf, ensure_ascii=False, separators=(",", ":"))
    # 只發佈前端實際需要的資料檔（白名單）；研究筆記（*.md）與其他 data/ 檔案不得進入 public/
    PUBLIC_DATA_FILES = ("api-error-codes.json",)
    data_src = os.path.join(ROOT, "data")
    if os.path.isdir(data_src):
        data_out = os.path.join(OUT, "data")
        os.makedirs(data_out, exist_ok=True)
        for fn in PUBLIC_DATA_FILES:
            src = os.path.join(data_src, fn)
            if not os.path.isfile(src):
                raise SystemExit("缺少公開資料檔 data/%s" % fn)
            shutil.copy2(src, os.path.join(data_out, fn))

    feat_slug = next((s for s in SITE.get("featured", []) if s in bys), None)
    featured = bys[feat_slug] if feat_slug else (articles[0] if articles else None)
    pagemeta = SITE["pages"]
    by_order = sorted(articles, key=lambda x: x["order"])
    langs_all = []
    for a in by_order:
        for l in a["langs"]:
            if l not in langs_all:
                langs_all.append(l)
    # 首頁
    home = pages["home"]
    rep = {
        "{{hero_flow}}": hero_flow(),
        "{{providers}}": "".join(providers_html(articles)),
        "{{bento}}": bento_html(by_order, heads),
        "{{featured}}": featured_html(by_order, featured) if featured else "",
        "{{learning_path}}": lp,
        "{{article_count}}": str(len(articles)),
        "{{tool_count}}": str(len(live_tools())),
        "{{icon_code}}": icon("code"), "{{icon_layers}}": icon("layers2"), "{{icon_flask}}": icon("flask"),
        "{{icon_wrench}}": icon("wrench"), "{{icon_book}}": icon("book"), "{{icon_plug}}": icon("plug"),
        "{{icon_arrow}}": icon("arrow"),
        "{{languages}}": " · ".join(langs_all),
        "{{latest_articles}}": '<ul class="kb-grid">%s</ul>' % "".join(card(a) for a in articles[:6]),
        "{{home_tools}}": home_tools_html(),
        "{{home_radar}}": radar_pages.home_html(radar_issues),
        "{{email}}": contact_email(),
        "{{line_url}}": CONTACT["line_url"], "{{line_id}}": CONTACT["line_id"],
    }
    for k, v in rep.items():
        home = home.replace(k, v)
    home_ld = [
        {"@context": "https://schema.org", "@type": "WebSite", "name": SITE["name"], "url": BASE + "/",
         "description": SITE["description"], "inLanguage": "zh-Hant-TW",
         "publisher": {"@type": "Organization", "name": SITE["name"], "url": BASE + "/"}},
        {"@context": "https://schema.org", "@type": "Organization", "name": SITE["name"], "url": BASE + "/",
         "logo": BASE + "/icon-192.png"},
    ]
    home_extra = "\n".join(ld_script(x) for x in home_ld)
    write("/", layout(SITE.get("home_title") or SITE["name"], SITE["description"], "/", home,
                     extra_head=home_extra, page="home", exact_title=bool(SITE.get("home_title"))))
    for key in ("services", "about"):
        pm = pagemeta[key]
        pg = pages[key]
        for k, v in rep.items():
            pg = pg.replace(k, v)
        extra = ""
        if key == "about":
            extra = "\n".join((
                ld_script({
                    "@context": "https://schema.org",
                    "@type": "AboutPage",
                    "name": pm["title"],
                    "description": pm["description"],
                    "url": BASE + pm["path"],
                    "inLanguage": "zh-Hant-TW",
                    "isPartOf": {"@type": "WebSite", "name": SITE["name"], "url": BASE + "/"},
                }),
                ld_script(breadcrumb_ld([("首頁", "/"), ("關於與聯絡", "/about/")])),
            ))
        if key == "services":
            svc_ld = {
                "@context": "https://schema.org",
                "@type": "Service",
                "name": pm["title"],
                "description": (
                    "為 WordPress、WooCommerce、Laravel、Node.js、Next.js 等自架網站"
                    "代為串接台灣電子發票、金流與物流 API，並提供上線後的維護。"
                ),
                "url": BASE + pm["path"],
                "areaServed": "TW",
                "provider": organization_ld(),
                "serviceType": "台灣電子發票、金流、物流 API 串接與維護",
            }
            extra = "\n".join((
                ld_script(svc_ld),
                ld_script(breadcrumb_ld([("首頁", "/"), ("服務說明", "/services/")])),
            ))
        write(pm["path"], layout(pm["title"], pm["description"], pm["path"], pg, extra_head=extra, page=key))
    # 文章列表
    feat_html = ('<ul class="kb-feat-list">%s</ul>' % card(featured, "acard acard-feat", "h2", index=True)) if featured else ""
    topic_paths = {t["id"]: topic_path_html(t["id"], bys, heads) for t in TOPICS}
    lst = list_page(articles, feat_html, topic_paths, featured["slug"] if featured else None).replace("{{path}}", learning_path_html(bys, heads, compact=True))
    articles_extra = "\n".join((
        ld_script(collection_page_ld(
            pagemeta["articles"]["title"],
            pagemeta["articles"]["description"],
            "/articles/",
            [(a["title"], BASE + aurl(a)) for a in articles],
        )),
        ld_script(breadcrumb_ld([("首頁", "/"), ("教學文章", "/articles/")])),
    ))
    write("/articles/", layout(pagemeta["articles"]["title"], pagemeta["articles"]["description"], "/articles/", lst, extra_head=articles_extra, page="articles"))
    # 文章頁
    rendered = {}
    for a in articles:
        c0, _, _ = md_to_html(a["body"])
        rendered[a["slug"]] = enhance(c0)
    guides = load_guides(articles, rendered)
    index = []
    for a in articles:
        path, page_html, content = article_page(a, articles, a["order"], guides.get(a["slug"]))
        write(path, page_html)
        body_txt = plain(re.sub(r'<div class="code".*?</pre></div>', " ", content, flags=re.S))
        index.append({"t": a["title"], "u": path, "d": a["description"], "c": TOPIC[a["primary"]]["name"] if a["primary"] else "",
                      "k": " ".join(a["tags"] + [TOPIC[t]["name"] for t in a["topics_l"]] + [PROVIDER[p]["en"] for p in a["providers"]]),
                      "h": [[t, h] for h, t in heads[a["slug"]]], "b": body_txt[:6000]})
    for t in TOPICS:
        n = sum(1 for a in articles if t["id"] in a["topics_l"])
        if n:
            index.append({"x": "topic", "t": TOPIC_TITLE.get(t["id"], t["name"]), "n": t["name"], "u": "/articles/?topic=%s" % t["id"],
                          "d": t["desc"], "k": " ".join(t["keywords"]), "c": "%d 篇" % n})
    # 開發者工具頁（由 sitekit 產生；tool-*.js / tools.css 僅掛在工具頁）
    tools = live_tools()
    bys_tools = {a["slug"]: a for a in articles}
    if tools:
        widget_fn = {
            "cmv": toolpages.cmv_widget, "aes": toolpages.aes_widget,
            "tradeinfo": toolpages.tradeinfo_widget, "tradesha": toolpages.tradesha_widget,
            "invreq": toolpages.invoice_req_widget, "webhook": toolpages.webhook_widget,
            "errcodes": toolpages.errcodes_widget, "jsonfmt": toolpages.jsonfmt_widget,
            "urlcodec": toolpages.urlcodec_widget,
            "invpayload": toolpages.invpayload_widget,
            "taxid": toolpages.taxid_widget, "newebmpg": toolpages.newebmpg_widget,
            "ecinv": toolpages.ecinv_widget, "vat": toolpages.vat_widget,
        }
        docs_fn = {
            "cmv": tooldocs.cmv_docs, "aes": tooldocs.aes_docs,
            "tradeinfo": tooldocs.tradeinfo_docs, "tradesha": tooldocs.tradesha_docs,
            "invreq": tooldocs.invreq_docs, "webhook": tooldocs.webhook_docs,
            "errcodes": tooldocs.errcodes_docs, "jsonfmt": tooldocs.jsonfmt_docs,
            "urlcodec": tooldocs.urlcodec_docs, "invpayload": tooldocs.invpayload_docs,
            "taxid": tooldocs.taxid_docs, "newebmpg": tooldocs.newebmpg_docs,
            "ecinv": tooldocs.ecinv_docs, "vat": tooldocs.vat_docs,
        }
        faq_by_widget = {
            "cmv": [
                ("檢查碼對不上怎麼辦？", "確認 URL Encode 是否符合綠界 .NET 規則、是否誤把 CheckMacValue 算進去、參數值是否被裁切，以及 SHA256／MD5 是否選對。"),
                ("驗證一致代表付款成功嗎？", "不代表。檢查碼一致只表示參數與金鑰相符，仍須確認 RtnCode、金額與訂單狀態。"),
                ("全方位金流要用 MD5 嗎？", "不用。全方位金流目前使用 SHA256。MD5 檢查碼用於綠界物流等仍採 MD5 的 API。"),
            ],
            "aes": [
                ("HashKey 長度不對可以自動補齊嗎？", "不可以。必須剛好 16 個 UTF-8 位元組，工具不會自動補齊或截斷。"),
                ("解密成功就代表資料可信嗎？", "不代表。AES-CBC 不提供完整性驗證，請搭配 HTTPS、RtnCode 與查詢 API。"),
            ],
            "tradeinfo": [
                ("TradeInfo 與綠界 AES 可以共用實作嗎？", "不可以直接共用。藍新是 AES-256、Hex、32-byte 填充；綠界電子發票是 AES-128、Base64、標準 PKCS7。"),
                ("解密成功代表交易可信嗎？", "不代表。仍須以 TradeSha 驗證，並確認商店代號、金額與訂單狀態。"),
            ],
            "tradesha": [
                ("TradeSha 一致代表付款成功嗎？", "不代表。只表示簽章相符，仍須確認 Status、金額與訂單內容。"),
                ("TradeInfo 大小寫會影響結果嗎？", "會。本工具保留原文，不會自動改寫大小寫。"),
            ],
            "invreq": [
                ("這個工具會開立真實發票嗎？", "不會。只在瀏覽器產生測試用 Request，沒有送出按鈕，也不呼叫綠界。"),
                ("Timestamp 要加時區偏移嗎？", "不要。使用標準 Unix 秒即可，勿再加 28800。"),
            ],
            "webhook": [
                ("沒有金鑰時可以顯示驗證通過嗎？", "不可以。未提供金鑰時只顯示「尚未驗證」。"),
                ("工具會幫我接收 Webhook 嗎？", "不會。本工具是純前端解析輔助，不提供公開接收端點。"),
            ],
            "errcodes": [
                ("為什麼查不到某個代碼？", "知識庫只收錄可公開驗證的代碼；完整表可能需登入廠商後台。查無資料時請改查官方文件，本工具不會捏造答案。"),
                ("HTTP 200 代表交易成功嗎？", "不代表。HTTP 狀態、傳輸層與交易／業務代碼意義不同，請依各筆資料的範圍解讀。"),
            ],
            "jsonfmt": [
                ("格式化會改寫長整數嗎？", "不會用 JSON.parse→stringify 改寫；輸出保留數字原文。若數字無法被 JavaScript Number 無損表示，會顯示警告。"),
                ("重複鍵名怎麼處理？", "會警告並依原文保留；許多解析器只取最後一個，建議先修正來源。"),
            ],
            "taxid": [
                ("檢查碼通過代表統編存在嗎？", "不代表。本工具只檢查格式與統一編號檢查碼，不查詢任何登記資料。"),
                ("為什麼舊程式判定不合法？", "舊程式可能仍使用 112 年 4 月以前「可被 10 整除」的規則；新制為可被 5 整除，並保留第 7 碼為 7 的特例。"),
            ],
            "newebmpg": [
                ("TradeSha 不一致怎麼辦？", "確認 TradeInfo 大小寫與實際送出的字串完全一致，並確認 HashKey 為 32 位元組、HashIV 為 16 位元組。"),
                ("解密成功代表付款成功嗎？", "不代表。仍須驗證 TradeSha，並確認 Status、金額與訂單狀態。"),
            ],
            "ecinv": [
                ("輸入的金鑰會被上傳嗎？", "不會。加解密全部使用瀏覽器內建的 Web Crypto API 在本機完成，不會發出網路請求。"),
                ("百分比編碼要用大寫還是小寫？", "綠界官方文件兩種都提供了測試向量，解密後得到的 JSON 相同；請與你要對照的範例保持一致。"),
            ],
            "vat": [
                ("為什麼逐筆加總和總額回推會差 1 元？", "每一列各自四捨五入時，零頭會累積，和先加總再計算一次的結果可能不同；對帳時請先確認對方採用哪一種。"),
                ("折讓稅額怎麼算？", "可選擇輸入含稅或未稅的折讓金額，再依 5% 營業稅與四捨五入到整數元的規則換算。"),
            ],
            "urlcodec": [
                ("CheckMacValue 模式等於完整檢查碼嗎？", "不是。只做 URL Encode 階段；完整流程另含排序、轉小寫與 SHA-256。"),
                ("會自動開啟輸入裡的網址嗎？", "不會。請自行貼上要轉換的文字，工具不會 fetch 任何 URL。"),
            ],
            "invpayload": [
                ("這個工具會加密或送出到綠界嗎？", "不會。只組出 JSON。AES 請用電子發票 AES 工具，含加密的開立封包請用電子發票 API 封包產生器。"),
                ("出現警告還能下載 JSON 嗎？", "可以。警告用來提醒常見格式問題，不會阻擋輸出；是否被綠界接受仍以測試環境為準。"),
            ],
        }
        tools_by_slug = {x["slug"]: x for x in tools}
        for t in tools:
            path = "/tools/%s/" % t["slug"]
            arts = [bys_tools[s] for s in t.get("articles", []) if s in bys_tools]
            w = t.get("widget")
            docs_html = docs_fn.get(w, tooldocs.aes_docs)()
            if w == "errcodes":
                # 錯誤卡片的相關連結使用工具／文章名稱，不顯示籠統的「相關工具」
                widget = toolpages.errcodes_widget({
                    "tools": {x["slug"]: (x.get("short") or x["title"]) for x in tools},
                    "articles": {a["slug"]: a["title"] for a in articles},
                })
            else:
                widget = widget_fn.get(w, toolpages.aes_widget)()
            crumbs = ('<li><a href="/">首頁</a></li><li><a href="/tools/">開發者工具</a></li>'
                      '<li><a href="%s" aria-current="page">%s</a></li>' % (path, esc(t.get("short") or t["title"])))
            aside = tooldocs.tool_aside(t, arts, aurl, [(x[0], x[1], x[2]) for x in t.get("docs", [])], tools_by_slug, CONTACT)
            if w == "vat":
                body = tool_layout(crumbs, "台灣 5% 營業稅試算", "", [], widget, docs_html, aside,
                                   compact=True, page_class="tk-vat-page")
            elif w == "cmv":
                body = tool_layout(crumbs, "綠界檢查碼計算器", "", [], widget, docs_html, aside,
                                   compact=True, page_class="tk-cmv-page")
            elif w == "newebmpg":
                body = tool_layout(crumbs, "藍新 MPG 加解密與驗簽",
                                   "在瀏覽器本機加解密 TradeInfo，並計算與驗證 TradeSha。",
                                   [], widget, docs_html, aside,
                                   compact=True, page_class="tk-np-page")
            elif w == "aes":
                body = tool_layout(crumbs, "綠界電子發票 AES 加解密工具",
                                   "在瀏覽器本機加密或解密綠界電子發票 Data。",
                                   [], widget, docs_html, aside,
                                   compact=True, page_class="tk-aes-page")
            elif w == "tradeinfo":
                body = tool_layout(crumbs, "藍新金流 TradeInfo 加解密工具",
                                   "在瀏覽器本機加密或解密藍新 MPG TradeInfo。",
                                   [], widget, docs_html, aside,
                                   compact=True, page_class="tk-ti-page")
            elif w == "tradesha":
                body = tool_layout(crumbs, "藍新金流 TradeSha 計算器",
                                   "在瀏覽器本機計算或驗證藍新 MPG TradeSha。",
                                   [], widget, docs_html, aside,
                                   compact=True, page_class="tk-ts-page")
            elif w == "invreq":
                body = tool_layout(crumbs, "綠界電子發票 API 封包產生器",
                                   "在瀏覽器本機組出綠界電子發票開立封包。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-ir-page")
            elif w == "webhook":
                body = tool_layout(crumbs, "金流 Webhook Payload 檢視器",
                                   "在瀏覽器本機解析金流 Webhook 通知原文。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-wh-page")
            elif w == "taxid":
                body = tool_layout(crumbs, "台灣統一編號／手機條碼／自然人憑證／愛心碼驗證器",
                                   "在瀏覽器本機驗證統一編號、載具條碼與愛心碼。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-taxid-page")
            elif w == "jsonfmt":
                body = tool_layout(crumbs, "JSON 格式化與驗證工具",
                                   "在瀏覽器本機格式化、壓縮與驗證 JSON。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-jf-page")
            elif w == "urlcodec":
                body = tool_layout(crumbs, "URL Encode／Decode 編碼轉換工具",
                                   "在瀏覽器本機轉換 URL Encode／Decode。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-uc-page")
            elif w == "errcodes":
                body = tool_layout(crumbs, "台灣金流與電子發票 API 錯誤代碼查詢",
                                   "在瀏覽器本機查詢綠界與藍新 API 錯誤代碼。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-err-page")
            elif w == "invpayload":
                body = tool_layout(crumbs, "電子發票開立／作廢／折讓 JSON Payload 產生器",
                                   "在瀏覽器本機組出綠界電子發票開立、作廢與折讓 JSON。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-ip-page")
            elif w == "ecinv":
                body = tool_layout(crumbs, "綠界電子發票 Data 加解密除錯器（URL Encode＋AES-128-CBC）",
                                   "在瀏覽器本機逐步加密或解密綠界電子發票 Data。",
                                   t.get("chips", []), widget, docs_html, aside,
                                   compact=True, page_class="tk-eci-page")
            else:
                body = tool_layout(crumbs, t["title"], t["description"], t.get("chips", []), widget, docs_html, aside)
            check_simplified(body, t["slug"])
            ld = {
                "@context": "https://schema.org", "@type": "WebApplication",
                "name": t["title"], "description": t["description"], "url": BASE + path,
                "applicationCategory": "DeveloperApplication", "operatingSystem": "Any",
                "inLanguage": "zh-Hant-TW", "isAccessibleForFree": True,
                "offers": {"@type": "Offer", "price": "0", "priceCurrency": "TWD"},
            }
            bl = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "首頁", "item": BASE + "/"},
                {"@type": "ListItem", "position": 2, "name": "開發者工具", "item": BASE + "/tools/"},
                {"@type": "ListItem", "position": 3, "name": t["title"], "item": BASE + path},
            ]}
            faq_q = faq_by_widget.get(w, faq_by_widget["aes"])
            faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq_q]}
            extra = "\n".join(ld_script(x) for x in (ld, bl, faq))
            write(path, layout(t["title"], t["description"], path, body, extra_head=extra, page="tool"))
            prov = {"ecpay": "綠界", "newebpay": "藍新"}.get(t.get("provider") or "", "開發者工具")
            index.append({
                "x": "tool", "t": t["title"], "u": path, "d": t["description"],
                "c": t.get("category_label", "開發者工具"),
                # 只放該工具自己的名稱與標籤；不把其他工具的關鍵字塞進每一筆（避免搜尋結果失準）
                "k": " ".join([t["title"], t.get("short", ""), "開發者工具", prov, t.get("provider") or ""]
                              + t.get("chips", [])),
                "b": plain(docs_html)[:4000],
            })
        tools_meta = SITE["pages"].get("tools", {})
        idx_body = tooldocs.index_body(tools, aurl, bys_tools)
        check_simplified(idx_body, "tools-index")
        tools_extra = "\n".join((
            ld_script(collection_page_ld(
                tools_meta.get("title", "開發者工具"),
                tools_meta.get("description", ""),
                "/tools/",
                [(x["title"], BASE + "/tools/%s/" % x["slug"]) for x in tools],
            )),
            ld_script(breadcrumb_ld([("首頁", "/"), ("開發者工具", "/tools/")])),
        ))
        write("/tools/", layout(tools_meta.get("title", "開發者工具"), tools_meta.get("description", ""),
                                "/tools/", idx_body, extra_head=tools_extra, page="tools"))
        index.append({
            "x": "tool", "t": tools_meta.get("title", "開發者工具"), "u": "/tools/",
            "d": tools_meta.get("description", ""), "c": "開發者工具",
            "k": " ".join(["開發者工具", "綠界", "藍新"] + [x.get("short") or x["title"] for x in tools]), "b": "",
        })
    # 電子發票加值中心費率比較＋月發票張數試算器（P2）
    fc_body = feecalc.body()
    check_simplified(fc_body, "pricing-calculator")
    fc_extra = "\n".join((
        '<script src="/assets/fee-calculator.js?v=%s" defer></script>' % VER,
        ld_script(feecalc.app_ld(BASE)),
        ld_script(breadcrumb_ld([("首頁", "/"), ("費率比較試算", feecalc.PATH)])),
        ld_script(feecalc.faq_ld()),
    ))
    write(feecalc.PATH, layout(feecalc.TITLE, feecalc.DESCRIPTION, feecalc.PATH, fc_body,
                               extra_head=fc_extra, page="pricing-calculator"))
    index.append({
        "x": "tool", "t": feecalc.H1, "u": feecalc.PATH, "d": feecalc.DESCRIPTION,
        "c": "費率比較", "k": "電子發票 加值中心 費率 比較 試算 月費 方案 ezPay 綠界 光貿 Amego", "b": "",
    })
    # 綠界 ECPay vs 藍新 NewebPay 金流手續費比較＋手續費試算
    gw_body = gatewaycompare.body()
    check_simplified(gw_body, "gateway-compare")
    gw_extra = "\n".join((
        '<link rel="stylesheet" href="/assets/gateway-compare.css?v=%s">' % VER,
        '<script src="/assets/gateway-compare.js?v=%s" defer></script>' % VER,
        '<meta property="article:published_time" content="%s">' % gatewaycompare.UPDATED,
        '<meta property="article:modified_time" content="%s">' % gatewaycompare.UPDATED,
        ld_script(gatewaycompare.article_ld(BASE, SITE["name"])),
        ld_script(breadcrumb_ld([("首頁", "/"), ("綠界 vs 藍新手續費比較", gatewaycompare.PATH)])),
        ld_script(gatewaycompare.faq_ld()),
    ))
    write(gatewaycompare.PATH, layout(gatewaycompare.TITLE, gatewaycompare.DESCRIPTION, gatewaycompare.PATH, gw_body,
                                      og_type="article", extra_head=gw_extra, page="gateway-compare"))
    index.append({
        "x": "tool", "t": gatewaycompare.H1, "u": gatewaycompare.PATH, "d": gatewaycompare.DESCRIPTION,
        "c": "費率比較", "k": "綠界 ECPay 藍新 NewebPay 金流 手續費 費率 比較 試算 信用卡 ATM 超商代碼", "b": "",
    })
    # API 異動雷達
    radar_meta = SITE["pages"].get("radar") or {
        "path": radar_pages.PATH,
        "title": radar_pages.TITLE,
        "description": radar_pages.DESCRIPTION,
        "updated": radar_pages.UPDATED,
    }
    radar_index_body = radar_pages.index_body(radar_issues, CONTACT)
    check_simplified(radar_index_body, "radar-index")
    radar_index_extra = "\n".join((
        ld_script(collection_page_ld(
            radar_meta.get("title", radar_pages.TITLE),
            radar_meta.get("description", radar_pages.DESCRIPTION),
            radar_pages.PATH,
            [(issue["title"], BASE + radar_pages.issue_path(issue)) for issue in radar_issues],
        )),
        ld_script(breadcrumb_ld([("首頁", "/"), ("API 異動雷達", "/radar/")])),
    ))
    write(radar_pages.PATH, layout(
        radar_meta.get("title", radar_pages.TITLE),
        radar_meta.get("description", radar_pages.DESCRIPTION),
        radar_pages.PATH,
        radar_index_body,
        extra_head=radar_index_extra,
        page="radar",
    ))
    index.append({
        "x": "radar", "t": radar_pages.H1, "u": radar_pages.PATH,
        "d": radar_pages.DESCRIPTION, "c": "API 異動雷達",
        "k": "API 異動雷達 綠界 藍新 ezPay 財政部 SDK", "b": "",
    })
    for issue in radar_issues:
        path = radar_pages.issue_path(issue)
        body = radar_pages.issue_body(issue, radar_issues, CONTACT)
        check_simplified(body, issue["slug"])
        extra = "\n".join((
            '<meta property="article:published_time" content="%s">' % issue["date"],
            '<meta property="article:modified_time" content="%s">' % (issue.get("updated") or issue["date"]),
            ld_script(radar_pages.article_ld(issue, BASE)),
            ld_script(breadcrumb_ld([
                ("首頁", "/"),
                ("API 異動雷達", "/radar/"),
                (issue["title"], path),
            ])),
        ))
        write(path, layout(issue["title"], issue["description"], path, body, og_type="article", extra_head=extra, page="radar-issue"))
        index.append({
            "x": "radar", "t": issue["title"], "u": path, "d": issue["description"],
            "c": "API 異動雷達", "k": " ".join([issue["title"], "API 異動雷達"]), "b": "",
        })
    write("/assets/search.json", json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    # 404
    write("404.html", layout("找不到頁面", "找不到這個頁面", "/404.html",
                             '<div class="wrap page nf"><p class="eyebrow">404</p><h1>找不到頁面</h1><p>這個網址不存在，請回到<a href="/">首頁</a>或看看<a href="/articles/">教學文章</a>。</p></div>',
                             page="404", robots="noindex, nofollow", include_canonical=False))
    # sitemap
    urls = [("/", articles[0]["updated"] if articles else str(date.today()))]
    latest = max(a["updated"] for a in articles) if articles else str(date.today())
    urls += [(pagemeta[k]["path"], pagemeta[k].get("updated") or latest) for k in ("services", "about", "articles")]
    urls.append((feecalc.PATH, feecalc.UPDATED))
    urls.append((gatewaycompare.PATH, gatewaycompare.UPDATED))
    radar_updated = radar_issues[0]["updated"] if radar_issues else radar_pages.UPDATED
    urls.append((radar_pages.PATH, radar_updated))
    urls += [(radar_pages.issue_path(issue), issue.get("updated") or issue["date"]) for issue in radar_issues]
    urls += [("/articles/%s/" % a["slug"], a["updated"]) for a in articles]
    if tools:
        urls.append(("/tools/", SITE["pages"].get("tools", {}).get("updated") or str(date.today())))
        urls += [("/tools/%s/" % t["slug"], t.get("updated") or str(date.today())) for t in tools]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u, lm in urls:
        sm.append("  <url><loc>%s%s</loc><lastmod>%s</lastmod></url>" % (BASE, u, lm))
    sm.append("</urlset>")
    write("sitemap.xml", "\n".join(sm) + "\n")
    write("robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % BASE)
    # RSS
    items = []
    for a in articles[:20]:
        items.append("<item><title>%s</title><link>%s/articles/%s/</link><guid>%s/articles/%s/</guid><pubDate>%s</pubDate><description>%s</description></item>" % (
            esc(a["title"]), BASE, a["slug"], BASE, a["slug"], a["date"], esc(a["description"])))
    write("feed.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>%s</title><link>%s/</link><description>%s</description><language>zh-TW</language>%s</channel></rss>\n' % (
        esc(SITE["name"]), BASE, esc(SITE["description"]), "".join(items)))
    write("radar/feed.xml", radar_pages.rss_xml(radar_issues, BASE, SITE["name"]))
    # 輸出後再掃一次簡體字（模板文字也要檢查）
    for dp, _, fs in os.walk(OUT):
        for fn in fs:
            if fn.endswith((".html", ".xml", ".json")):
                with open(os.path.join(dp, fn), encoding="utf-8") as f:
                    check_simplified(f.read(), os.path.join(dp, fn))
    print("BUILD OK: %d 篇文章 -> %s" % (len(articles), OUT))


if __name__ == "__main__":
    main()
