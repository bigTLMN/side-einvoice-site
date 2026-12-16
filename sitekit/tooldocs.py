# -*- coding: utf-8 -*-
"""工具頁可索引說明文字（靜態 HTML，不含使用者輸入）。"""
from sitekit.toolkit import esc


def cmv_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界<strong>全方位金流</strong>（AioCheckOut）官方檢查碼規格，在瀏覽器本機計算或驗證 SHA-256 的 CheckMacValue。第一版只支援 EncryptType=1 的 SHA-256 檢查碼，不涵蓋其他綠界產品線或 MD5（EncryptType=0）規格。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>雜湊：SHA-256（EncryptType=1）</li>
<li>URL Encode：綠界「.NET 編碼(ecpay)」規則（空白轉 <code>+</code>；<code>- _ . ! * ( )</code> 不編碼）</li>
<li>輸入格式：JSON 物件、Key／Value 表格、<code>application/x-www-form-urlencoded</code> 表單字串</li>
<li>模式：計算、驗證（本機重算後比對）</li>
</ul>
<p>不支援：自行呼叫綠界 API、自動組出可付款的表單、或把檢查碼當成付款成功的證明。</p>
</section>
<section id="steps" aria-labelledby="steps-h">
<h2 id="steps-h">官方計算步驟對照</h2>
<ol>
<li>排除 CheckMacValue 參數</li>
<li>其餘參數依名稱字母順序排序（不分大小寫），以 <code>&amp;</code> 串接</li>
<li>最前面加上 <code>HashKey=</code>，最後面加上 <code>&amp;HashIV=</code></li>
<li>依綠界 .NET 編碼規則做 URL Encode</li>
<li>整串轉小寫</li>
<li>SHA-256，再轉大寫十六進位，即為 CheckMacValue</li>
</ol>
<p>官方範例（公開測試特店 3002607）的預期檢查碼為 <code>6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840</code>。可用「載入官方測試範例」一鍵帶入。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>檢查碼對不上</dt>
<dd>先確認 URL Encode 是否符合 .NET 規則（空白為 <code>+</code>，且 <code>!</code> 等字元未被編碼）、是否誤把 CheckMacValue 算進去、參數值是否被框架裁切空白或截斷商品名稱。</dd>
<dt>驗證模式顯示一致，但訂單沒更新</dt>
<dd>檢查碼一致只代表參數與金鑰相符。仍需確認 <code>RtnCode</code>、金額與訂單狀態，必要時用查詢訂單 API。</dd>
<dt>JSON 裡的金額寫成數字</dt>
<dd>工具會依數字原文計算並提出警告；建議改成字串，避免其他語言解析時改寫數值或去掉前導零。</dd>
</dl>
</section>
""".strip()


def aes_docs():
    return """
<section id="about" aria-labelledby="about-h">
<h2 id="about-h">這個工具做什麼</h2>
<p>依綠界 <strong>B2C 電子發票</strong> Data 封包規格，在瀏覽器本機做 AES-128-CBC（PKCS7）加密與解密。第一版只處理 Data 字串本身，不會組出完整 API 請求，也不會呼叫綠界主機。</p>
</section>
<section id="scope" aria-labelledby="scope-h">
<h2 id="scope-h">實際支援範圍</h2>
<ul>
<li>演算法：AES-128、CBC、PKCS7（由 Web Crypto 處理填充，本工具不再自行填充）</li>
<li>流程（加密）：JSON 明文 → URL Encode → AES → Base64</li>
<li>流程（解密）：Base64 → AES → URL Decode → 文字（再檢查是否為 JSON）</li>
<li>URL Encode：百分比編碼可選大寫或小寫十六進位（只改 <code>%XX</code> 的字母，不改 JSON 內容的英文字母）</li>
</ul>
<p>HashKey、HashIV 必須剛好 16 個 UTF-8 位元組；長度不符時會拒絕計算，不會自動補齊或截斷。</p>
</section>
<section id="vectors" aria-labelledby="vectors-h">
<h2 id="vectors-h">官方測試向量</h2>
<p>公開測試特店 2000132，明文 <code>{"Name":"Test","ID":"A123456789"}</code>：</p>
<ul>
<li>百分比大寫 → 密文以 <code>uvI4yrErM37X...</code> 開頭</li>
<li>百分比小寫 → 密文以 <code>ZD/z07UvdmL3...</code> 開頭</li>
</ul>
<p>兩種密文解密後的 JSON 相同。請用「載入官方測試範例」驗證；金流與電子發票的測試金鑰不可混用。</p>
</section>
<section id="faq" aria-labelledby="faq-h">
<h2 id="faq-h">常見錯誤</h2>
<dl class="tk-faq">
<dt>解密失敗（填充錯誤）</dt>
<dd>可能是 HashKey／HashIV 錯誤、密文截斷，或資料不是本規格的 AES-128-CBC。Web Crypto 無法分辨是哪一種，本工具也不會斷定一定是金鑰錯誤。</dd>
<dt>解密成功但不是 JSON</dt>
<dd>會顯示實際文字並警告，不會偽造 JSON。</dd>
<dt>AES 解密成功就代表資料可信嗎？</dt>
<dd>不是。AES-CBC 不提供完整性驗證；請搭配 HTTPS、回應 <code>RtnCode</code> 與查詢 API。</dd>
</dl>
</section>
""".strip()


def index_body(tools, aurl_fn, articles_by_slug):
    """工具首頁：標題、用途、已完成工具、分類、隱私、相關教學。"""
    cards = []
    for t in tools:
        chips = "".join('<span class="chip">%s</span>' % esc(c) for c in t.get("chips", []))
        arts = []
        for slug in t.get("articles", []):
            a = articles_by_slug.get(slug)
            if a:
                arts.append('<a class="tk-tut" href="%s">相關教學</a>' % aurl_fn(a))
        cards.append(
            '<li><article class="tk-card"><p class="tk-cat">%s</p><h3><a href="/tools/%s/">%s</a></h3>'
            '<p>%s</p><div class="tk-chips">%s</div>'
            '<div class="tk-card-ft"><a class="btn btn-primary btn-sm" href="/tools/%s/">開啟工具</a>%s</div></article></li>'
            % (esc(t.get("category_label", "")), esc(t["slug"]), esc(t["title"]), esc(t["description"]),
               chips, esc(t["slug"]), "".join(arts))
        )
    privacy = (
        '<aside class="tk-privacy" aria-labelledby="tools-privacy-h">'
        '<p class="tk-privacy-h" id="tools-privacy-h">本機運算與資料隱私</p>'
        '<p class="tk-privacy-lead">本工具供 API 開發與測試使用，請優先使用測試環境金鑰及虛構交易資料。'
        '運算於瀏覽器本機完成，工具不會上傳或持久化保存您的輸入內容。</p>'
        '<ul><li>計算使用瀏覽器內建 Web Crypto API，不會把金鑰或交易資料送到伺服器。</li>'
        '<li>不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存敏感輸入。</li>'
        '<li>請勿輸入正式環境金鑰或真實客戶資料。</li></ul></aside>'
    )
    rel = []
    seen = set()
    for t in tools:
        for slug in t.get("articles", []):
            if slug in seen:
                continue
            a = articles_by_slug.get(slug)
            if not a:
                continue
            seen.add(slug)
            rel.append('<li><a href="%s"><span class="tk-rel-t">%s</span><span class="tk-rel-d">%s</span></a></li>'
                       % (aurl_fn(a), esc(a["title"]), esc(a["description"])))
    related = ""
    if rel:
        related = ('<section aria-labelledby="tools-rel-h"><h2 class="tk-sec-h" id="tools-rel-h">相關技術教學</h2>'
                   '<ul class="tk-rel-list">%s</ul></section>' % "".join(rel))
    return (
        '<div class="wrap tk-page">'
        '<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li>'
        '<li><a href="/tools/" aria-current="page">開發者工具</a></li></ol></nav>'
        '<header class="tk-hd"><h1>開發者工具箱</h1>'
        '<p class="tk-lead">台灣金流與電子發票串接常用的檢查碼、加解密輔助工具。'
        '全部在瀏覽器本機運算，方便對照官方規格與除錯。</p>'
        '<div class="tk-chips"><span class="chip">綠界 ECPay</span><span class="chip">本機運算</span>'
        '<span class="chip">不上傳資料</span></div></header>%s'
        '<h2 class="tk-sec-h">已完成的工具</h2>'
        '<ul class="tk-index-grid">%s</ul>'
        '<h2 class="tk-sec-h">服務商與分類</h2>'
        '<p>目前已上線的工具皆屬綠界（ECPay）：金流 CheckMacValue、B2C 電子發票 AES Data。'
        '其他服務商工具會在後續階段完成後再加入，此處不預告尚未驗收的項目。</p>'
        '%s</div>'
    ) % (privacy, "".join(cards), related)


def tool_aside(tool, arts, aurl_fn, docs_links):
    from sitekit.toolkit import official_docs, related_articles
    cta = (
        '<aside class="tk-cta" aria-labelledby="tk-cta-h"><h2 id="tk-cta-h">需要代為串接？</h2>'
        '<p>若網站需要代串電子發票或金流，可參考<a href="/services/">串接服務</a>說明。</p>'
        '<a class="btn btn-ghost btn-sm" href="/services/#contact">聯絡諮詢</a></aside>'
    )
    return '<aside class="tk-aside">%s%s%s</aside>' % (
        related_articles(arts, aurl_fn),
        official_docs(docs_links),
        cta,
    )
