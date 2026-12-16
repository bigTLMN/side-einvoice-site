#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""台灣發票金流串接筆記 - 靜態網站產生器

用法：
    python build.py            # 產生 public/
    python build.py --check    # 只做內容檢查（簡體字、必要欄位），不輸出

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
"""
import html
import json
import os
import re
import shutil
import sys
from datetime import date

import markdown

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
OUT = os.path.join(ROOT, "public")
STATIC = os.path.join(ROOT, "static")

with open(os.path.join(ROOT, "site.json"), encoding="utf-8") as f:
    SITE = json.load(f)
BASE = SITE["base_url"].rstrip("/")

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


def md_to_html(body):
    md = markdown.Markdown(
        extensions=["extra", "toc", "sane_lists"],
        extension_configs={"toc": {"permalink": False, "toc_depth": "2-3"}},
    )
    out = md.convert(body)
    return out, md.toc


def layout(title, description, path, body, og_type="website", extra_head=""):
    url = BASE + path
    full_title = title if title == SITE["name"] else "%s｜%s" % (title, SITE["name"])
    nav = []
    for href, label in SITE["nav"]:
        cur = ' aria-current="page"' if (href == "/" and path == "/") or (href != "/" and path.startswith(href)) else ""
        nav.append('<a href="%s"%s>%s</a>' % (href, cur, esc(label)))
    return """<!doctype html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{ft}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="{ogt}">
<meta property="og:title" content="{ft}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}">
<meta property="og:site_name" content="{site}">
<meta property="og:locale" content="zh_TW">
<meta name="twitter:card" content="summary">
<link rel="stylesheet" href="/assets/style.css?v={ver}">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{site}" href="/feed.xml">
{extra}
</head>
<body>
<header class="site-header"><div class="wrap">
<a class="brand" href="/">{site}</a>
<nav class="nav">{nav}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="site-footer"><div class="wrap">
<p>{site}：專注台灣電子發票、金流、物流的串接與維護。</p>
<p>聯絡我們｜Email：<!--email_off--><a href="mailto:yixin0279@gmail.com">yixin0279@gmail.com</a><!--/email_off-->｜LINE 官方帳號：<a href="https://line.me/R/ti/p/@583fspad" target="_blank" rel="noopener">@583fspad</a>（<a href="https://line.me/R/ti/p/@583fspad" target="_blank" rel="noopener">點此加好友</a>）</p>
<p class="muted">本站文章僅供技術參考，不構成法律或稅務意見。API 規格以各服務商官方文件為準。</p>
<p class="muted">© {year} {site}</p>
</div></footer>
</body>
</html>
""".format(ft=esc(full_title), desc=esc(description), url=esc(url), ogt=og_type,
           site=esc(SITE["name"]), nav="".join(nav), body=body, year=date.today().year,
           extra=extra_head, ver=SITE.get("asset_version", "1"))


def write(path, content):
    target = os.path.join(OUT, path.strip("/"), "index.html") if not path.endswith((".xml", ".txt", ".html")) else os.path.join(OUT, path.strip("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def article_card(a):
    tags = "".join('<span class="tag">%s</span>' % esc(t) for t in a["tags"])
    return ('<li class="card"><a href="/articles/{slug}/"><h3>{t}</h3></a>'
            '<p>{d}</p><p class="meta">{date} {tags}</p></li>').format(
        slug=a["slug"], t=esc(a["title"]), d=esc(a["description"]), date=a["date"], tags=tags)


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
        articles.append(meta)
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
    articles.sort(key=lambda a: (a["date"], a["slug"]), reverse=True)
    if check_only:
        print("CHECK OK: %d 篇文章、%d 個頁面" % (len(articles), len(pages)))
        return

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(STATIC, os.path.join(OUT, "assets"))

    latest = "".join(article_card(a) for a in articles[:6])
    pagemeta = SITE["pages"]
    # 首頁
    home = pages["home"].replace("{{latest_articles}}", '<ul class="cards">%s</ul>' % latest)
    write("/", layout(SITE["name"], SITE["description"], "/", home))
    for key in ("services", "about"):
        pm = pagemeta[key]
        write(pm["path"], layout(pm["title"], pm["description"], pm["path"], pages[key]))
    # 文章列表
    lst = '<h1>教學文章</h1><p class="lead">%s</p><ul class="cards">%s</ul>' % (
        esc(pagemeta["articles"]["description"]), "".join(article_card(a) for a in articles))
    write("/articles/", layout(pagemeta["articles"]["title"], pagemeta["articles"]["description"], "/articles/", lst))
    # 文章頁
    for a in articles:
        content, toc = md_to_html(a["body"])
        path = "/articles/%s/" % a["slug"]
        tags = "".join('<span class="tag">%s</span>' % esc(t) for t in a["tags"])
        ld = {
            "@context": "https://schema.org", "@type": "TechArticle",
            "headline": a["title"], "description": a["description"],
            "datePublished": a["date"], "dateModified": a["updated"],
            "inLanguage": "zh-Hant-TW", "mainEntityOfPage": BASE + path,
            "author": {"@type": "Organization", "name": SITE["name"]},
            "publisher": {"@type": "Organization", "name": SITE["name"]},
        }
        extra = ('<meta property="article:published_time" content="%s">\n'
                 '<meta property="article:modified_time" content="%s">\n'
                 '<script type="application/ld+json">%s</script>') % (
            a["date"], a["updated"], json.dumps(ld, ensure_ascii=False))
        body = """<article class="post">
<p class="breadcrumb"><a href="/">首頁</a> › <a href="/articles/">教學文章</a></p>
<h1>{t}</h1>
<p class="meta">發布：{d}　更新：{u} {tags}</p>
{toc}
<div class="content">{c}</div>
<aside class="disclaimer"><strong>免責聲明：</strong>本文為一般技術整理，不構成法律、稅務或會計意見。API 欄位與規則可能隨服務商更新而改變，正式上線前請以官方最新文件及實際測試結果為準；稅務問題請洽所轄國稅局或會計師。</aside>
<aside class="cta"><h2>卡在串接？</h2><p>如果你的網站需要代為串接電子發票、金流或物流，或是既有串接需要維護，歡迎參考<a href="/services/">服務說明</a>，或直接聯絡我們：</p>
<p>Email：<!--email_off--><a href="mailto:yixin0279@gmail.com">yixin0279@gmail.com</a><!--/email_off--><br>LINE 官方帳號：<a href="https://line.me/R/ti/p/@583fspad" target="_blank" rel="noopener">@583fspad</a>（<a href="https://line.me/R/ti/p/@583fspad" target="_blank" rel="noopener">點此加好友</a>）</p></aside>
</article>""".format(t=esc(a["title"]), d=a["date"], u=a["updated"], tags=tags,
                     toc=('<nav class="toc"><p>目錄</p>%s</nav>' % toc) if "<li>" in toc else "", c=content)
        write(path, layout(a["title"], a["description"], path, body, og_type="article", extra_head=extra))
    # 404
    write("404.html", layout("找不到頁面", "找不到這個頁面", "/404.html",
                             '<h1>找不到頁面</h1><p>這個網址不存在，請回到<a href="/">首頁</a>或看看<a href="/articles/">教學文章</a>。</p>'))
    # sitemap
    urls = [("/", articles[0]["updated"] if articles else str(date.today()))]
    urls += [(pagemeta[k]["path"], str(date.today())) for k in ("services", "about", "articles")]
    urls += [("/articles/%s/" % a["slug"], a["updated"]) for a in articles]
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
    print("BUILD OK: %d 篇文章 -> %s" % (len(articles), OUT))


if __name__ == "__main__":
    main()
