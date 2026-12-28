# -*- coding: utf-8 -*-
"""電子發票加值中心「費率比較＋月發票張數試算器」頁（/pricing-calculator/）。

費率只收錄 2026-12-28 在各服務商官方網站實際核對到的公開方案：
- ezPay 電子發票：https://cinv.ezpay.com.tw/（公告皆已含稅）
- 綠界 ECPay 電子發票：https://www.ecpay.com.tw/Business/invoice_fee（公告為未稅價，結算另加 5% 營業稅）
- 光貿 Amego 電子發票：https://invoice.amego.tw/plan 、https://invoice.amego.tw/info_detail?mid=27（含稅）
- 財政部電子發票整合服務平台（基準）：財政部臺北國稅局宣導文件標示（免費）
互動試算在 static/fee-calculator.js，瀏覽器本機運算。
"""

PATH = "/pricing-calculator/"
TITLE = "電子發票加值中心費率比較與月張數試算器"
H1 = "電子發票加值中心費率比較＋月發票張數試算器"
DESCRIPTION = (
    "輸入每月開立張數與 B2C、B2B、API 串接需求，即時比較 ezPay、綠界 ECPay、光貿 Amego 電子發票加值中心的公開費率與估算月費。"
    "參考公開費率，查詢基準日 2026-12-28，實際以各家官網最新公告為準。"
)
UPDATED = "2026-12-28"
BASELINE = "2026-12-28"

SRC_EZPAY = "https://cinv.ezpay.com.tw/"
SRC_ECPAY = "https://www.ecpay.com.tw/Business/invoice_fee"
SRC_ECPAY_INTRO = "https://www.ecpay.com.tw/Business/invoice"
SRC_AMEGO = "https://invoice.amego.tw/plan"
SRC_AMEGO_PAY = "https://invoice.amego.tw/info_detail?mid=27"
SRC_MOF = "https://www.einvoice.nat.gov.tw/"
SRC_MOF_DOC = "https://www.ntbt.gov.tw/download/16579090af30000067fadb986e57e4ae"

FAQ = [
    ("試算結果就是實際要付的費用嗎？",
     "不是。試算只依各服務商官網在 2026-12-28 公開的方案換算，屬於參考公開費率；優惠期限、合約條件、簡訊通知或超商列印等加購項目都可能影響實際費用，實際以各家官網最新公告與合約為準。"),
    ("為什麼綠界的金額要另外換算含稅？",
     "綠界電子發票費用說明頁註明牌價皆為未稅價，最終結算需加收 5% 營業稅；ezPay 與光貿公告的金額已含稅。為了在同一個基準比較，本頁把綠界牌價乘以 1.05 換算為含稅金額，並同時列出未稅牌價。"),
    ("年費方案怎麼換算成每月費用？",
     "ezPay 年費制與綠界依合約年限收取的系統服務費，都以年費除以 12 換算為月均金額。綠界的張數級距以年計算，本頁以每月張數乘以 12 估算年張數，假設各月用量相近。"),
    ("B2B 或 API 串接會比較貴嗎？",
     "本次核對的三家公開費率頁都沒有另外列出 B2B 或 API 串接的加價，因此試算不因需求選項改變金額。API 開通條件、B2B 交換或存證是否包含在方案內，請向各服務商確認。"),
    ("財政部電子發票整合服務平台也列入比較嗎？",
     "列為基準參考。財政部臺北國稅局的宣導文件將電子發票整合服務平台標示為免費，但營業人需自行完成憑證、字軌與平台操作，和加值中心提供的服務不同，因此不列入月費排序。"),
]


def _ext(url, text):
    return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (url, text)


def body():
    faq = "".join("<dt>%s</dt><dd>%s</dd>" % (q, a) for q, a in FAQ)
    presets = "".join(
        '<button type="button" class="fc-chip" data-fc-preset="%d" aria-pressed="false">%s 張</button>' % (n, format(n, ","))
        for n in (50, 300, 1000, 3000, 10000)
    )
    return """<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li><li><a href="/pricing-calculator/" aria-current="page">費率比較試算</a></li></ol></nav>
<p class="eyebrow">電子發票加值中心選型</p>
<h1>%(h1)s</h1>
<p class="lead">輸入每月預計開立的發票張數，並勾選 B2C、B2B 或 API 串接需求，即可比較 ezPay、綠界 ECPay、光貿 Amego 三家電子發票加值中心的公開方案與估算月費，協助中小企業與電商挑選合適方案。</p>
<p class="fc-disclaimer"><strong>參考公開費率／實際以各家官網最新公告為準</strong>　查詢基準日：%(baseline)s</p>
</div></section>

<div class="wrap page fc-page">
<section class="fc-sec" id="calculator" aria-labelledby="calc-h" data-fee-calc>
<h2 id="calc-h" class="sec-h">月發票張數試算</h2>
<div class="fc-controls">
<div class="fc-field">
<label class="fc-lbl" for="fc-volume">每月開立張數</label>
<div class="fc-input-row"><input id="fc-volume" class="fc-input" type="text" inputmode="numeric" autocomplete="off" value="300" aria-describedby="fc-volume-hint fc-error"><span class="fc-unit">張／月</span></div>
<p class="fc-hint" id="fc-volume-hint">可直接輸入整數，或使用下方快速選項與拉桿。</p>
<p class="fc-error" id="fc-error" role="alert" hidden></p>
</div>
<div class="fc-field">
<span class="fc-lbl" id="fc-preset-h">快速選擇</span>
<div class="fc-chips" role="group" aria-labelledby="fc-preset-h">%(presets)s</div>
<label class="fc-lbl fc-range-lbl" for="fc-range">拉桿調整（0～10,000 張）</label>
<input id="fc-range" class="fc-range" type="range" min="0" max="10000" step="10" value="300">
</div>
<fieldset class="fc-field fc-needs">
<legend class="fc-lbl">需求（可複選）</legend>
<label class="fc-check"><input type="checkbox" name="fc-need" value="b2c" checked><span>B2C（一般消費者／載具）</span></label>
<label class="fc-check"><input type="checkbox" name="fc-need" value="b2b"><span>B2B（公司統編／交換存證）</span></label>
<label class="fc-check"><input type="checkbox" name="fc-need" value="api"><span>API 串接（電商／ERP 自動開立）</span></label>
</fieldset>
</div>
<noscript><p class="callout callout-warning">試算器需要啟用 JavaScript 才能即時計算；下方「公開費率一覽」不需要 JavaScript 也能閱讀。</p></noscript>
<p class="fc-summary" id="fc-summary" aria-live="polite">每月 300 張的估算結果如下。</p>
<div class="fc-results" id="fc-results">
<article class="fc-card" data-fc-provider="ezpay"><div class="fc-card-hd"><h3>ezPay 電子發票</h3></div><p class="fc-plan">精算型（計費制）</p><p class="fc-fee">360 <small>元／月</small></p><ul class="fc-notes"><li>以「精算型」12,000 元購買 10,000 張（平均每張 1.2 元，無使用期限），依每月張數攤提估算。</li></ul></article>
<article class="fc-card" data-fc-provider="ecpay"><div class="fc-card-hd"><h3>綠界 ECPay 電子發票</h3></div><p class="fc-plan">續約牌價 5,000 張／年</p><p class="fc-fee">315 <small>元／月</small></p><ul class="fc-notes"><li>續約系統服務費 3,600 元／年（未稅），含稅 3,780 元，÷ 12 換算月均。</li></ul></article>
<article class="fc-card" data-fc-provider="amego"><div class="fc-card-hd"><h3>光貿 Amego 電子發票</h3></div><p class="fc-plan">每月 51 張以上（不限張數）</p><p class="fc-fee">199 <small>元／月</small></p><ul class="fc-notes"><li>月費 199 元（含稅）。</li></ul></article>
</div>
<p class="fc-sortnote">「公開費率估算最低」以含稅月均金額比較：ezPay 取公開方案中最省的組合；綠界以續約牌價換算，新用戶優惠另外列出；不含首次系統設定費與加購項目。</p>
<div class="fc-guide" aria-labelledby="fc-guide-h"><h3 id="fc-guide-h">依你的需求看下一步</h3><div id="fc-guide"><ul><li>選定加值中心後，可用 <a href="/tools/">免費開發者工具</a> 核對檢查碼與發票封包；需要代為串接可看 <a href="/services/">串接服務</a>。</li></ul></div></div>
</section>

<section class="fc-sec" id="rates" aria-labelledby="rates-h">
<h2 id="rates-h" class="sec-h">公開費率一覽</h2>
<p>以下整理各官方頁面在 %(baseline)s 公告的方案。標示含稅或未稅依各官網原文。</p>
<h3>ezPay 電子發票（官網公告皆已含稅）</h3>
<div class="table-wrap"><table><thead><tr><th>方案</th><th>費用</th><th>張數</th></tr></thead><tbody>
<tr><td>系統設定費</td><td>3,000 元</td><td>首次申請收取，續用不需再繳</td></tr>
<tr><td>基本型（年費制）</td><td>6,000 元／年</td><td>每月 500 張（含）以內</td></tr>
<tr><td>菁英型（年費制）</td><td>12,000 元／年</td><td>每月 3,000 張（含）以內</td></tr>
<tr><td>尊榮型（年費制）</td><td>18,000 元／年</td><td>無發票開立數限制</td></tr>
<tr><td>加購方案 A</td><td>300 元</td><td>150 張，不可跨月使用</td></tr>
<tr><td>加購方案 B</td><td>600 元</td><td>500 張，不可跨月使用</td></tr>
<tr><td>微量型（計費制）</td><td>4,500 元</td><td>總計 3,000 張，無使用期限，平均每張 1.5 元</td></tr>
<tr><td>精算型（計費制）</td><td>12,000 元</td><td>總計 10,000 張，無使用期限，平均每張 1.2 元</td></tr>
</tbody></table></div>
<p>來源：%(src_ezpay)s</p>
<h3>綠界 ECPay 電子發票（官網公告為未稅價，結算另加 5%% 營業稅）</h3>
<div class="table-wrap"><table><thead><tr><th>項目</th><th>新用戶</th><th>續約用戶</th></tr></thead><tbody>
<tr><td>系統設定費（單次）</td><td>3,600 元</td><td>0 元</td></tr>
<tr><td>系統服務費（依合約年限收取）</td><td>20,000 張／年：優惠價 0 元（原價 6,000 元，申辦期間至 2026/12/31 止）</td><td>5,000 張／年：3,600 元<br>20,000 張／年：6,000 元<br>120,000 張／年：12,000 元<br>120,000 張以上／年：請洽詢業務</td></tr>
<tr><td>通知消費者（每封）</td><td>E-mail 0 元；簡訊 1.5 元</td><td>E-mail 0 元；簡訊 1.5 元</td></tr>
</tbody></table></div>
<p>來源：%(src_ecpay)s</p>
<h3>光貿 Amego 電子發票（含稅）</h3>
<div class="table-wrap"><table><thead><tr><th>每月開立張數</th><th>月費</th></tr></thead><tbody>
<tr><td>0 張</td><td>0 元，不需繳費</td></tr>
<tr><td>50 張以內</td><td>99 元</td></tr>
<tr><td>51 張以上（不限張數）</td><td>199 元</td></tr>
</tbody></table></div>
<p>統編首次開通可享三個月免費使用。方案頁寫明上述月費適用於「今年度申請並開通」的公司；當月已開立後作廢仍計入張數。來源：%(src_amego)s、%(src_amego_pay)s</p>
<h3>基準參考：財政部電子發票整合服務平台</h3>
<p>財政部臺北國稅局的宣導文件（標示 108.01）將%(src_mof)s標示為免費，並說明 B2B 於平台開立的程序。營業人需自行處理憑證、字軌與平台操作，和加值中心的服務不同，因此不列入月費排序。B2C 開立方式與是否需要 Turnkey，請依財政部最新說明。</p>
<h3>未列入金額比較的服務商</h3>
<p>鯨躍、關網等加值中心，本次沒有在其官網核對到可直接試算的公開方案級距，因此不列入金額比較，費用請依官網公告或專案報價。</p>
</section>

<section class="fc-sec" id="faq" aria-labelledby="faq-h">
<h2 id="faq-h" class="sec-h">常見問題</h2>
<dl class="fc-faq">%(faq)s</dl>
</section>

<section class="fc-sec fc-next" id="next" aria-labelledby="next-h">
<h2 id="next-h" class="sec-h">比較完費率之後</h2>
<ul>
<li>了解各家 API 風格與 B2C／B2B 差異：<a href="/articles/ecpay-vs-ezpay-vs-tradevan/">綠界 vs 藍新 ezPay vs 關貿電子發票評比</a></li>
<li>準備串接：<a href="/articles/ecpay-einvoice-api-tutorial/">綠界電子發票 API 教學</a>、<a href="/articles/ezpay-einvoice-api-tutorial/">ezPay 電子發票 API 教學</a></li>
<li>先用工具核對：<a href="/tools/">免費開發者工具</a></li>
<li>需要代為串接或維護：<a href="/services/">串接服務</a></li>
</ul>
<p class="muted">本站為獨立技術整理，與上述服務商沒有合作或代理關係。服務商名稱與商標屬各公司所有。</p>
</section>
</div>
""" % {
        "h1": H1,
        "baseline": BASELINE,
        "presets": presets,
        "faq": faq,
        "src_ezpay": _ext(SRC_EZPAY, "ezPay 電子發票官網"),
        "src_ecpay": _ext(SRC_ECPAY, "綠界電子發票費用說明"),
        "src_amego": _ext(SRC_AMEGO, "光貿方案介紹"),
        "src_amego_pay": _ext(SRC_AMEGO_PAY, "光貿月費繳費說明"),
        "src_mof": _ext(SRC_MOF, "財政部電子發票整合服務平台"),
    }


def faq_ld():
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in FAQ
        ],
    }


def app_ld(base):
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": H1,
        "description": DESCRIPTION,
        "url": base + PATH,
        "applicationCategory": "BusinessApplication",
        "operatingSystem": "Any",
        "inLanguage": "zh-Hant-TW",
        "isAccessibleForFree": True,
        "dateModified": UPDATED,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "TWD"},
    }
