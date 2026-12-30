# -*- coding: utf-8 -*-
"""綠界 ECPay vs 藍新 NewebPay 金流手續費比較＋互動手續費試算（/compare/ecpay-vs-newebpay/）。

費率只收錄 2026-12-28 在官方公開頁面實際核對到的數字：
- 綠界科技 費用說明：https://www.ecpay.com.tw/Business/payment_fees
  「一般賣家」線上金流每筆費用為未稅，最終結算需加收 5% 營業稅；信用卡訂單處理費每筆 1 元（含稅）。
  「特約賣家」另有系統設定費與金流服務費，信用卡費率為區間，實際依風險評估議定。
- 綠界 金物流代收結算及撥款：https://support.ecpay.com.tw/4809/
- 綠界 2026/11/01 起 ATM 金流手續費計算規則調整公告：
  https://www.ecpay.com.tw/Announcement/DetailAnnouncement?nID=6300
- 藍新金流 費率一覽表：https://www.newebpay.com/website/Page/content/service_fare （皆為含稅金額）
- 藍新金流 平台產品使用規範：https://www.newebpay.com/website/Page/content/product_use_rule （手續費四捨五入規則）
- 藍新金流 LINE Pay：https://www.newebpay.com/website/Page/content/line_pay （未列出費率）
官方頁面沒有公開的項目，一律標示「依官方核定／專案報價」，不推測數字。
互動試算在 static/gateway-compare.js，瀏覽器本機運算。
"""

PATH = "/compare/ecpay-vs-newebpay/"
TITLE = "綠界 ECPay vs 藍新 NewebPay 手續費比較與試算"
H1 = "綠界 ECPay vs 藍新 NewebPay 金流手續費比較＋手續費試算"
DESCRIPTION = (
    "比較綠界 ECPay 與藍新 NewebPay 的信用卡、ATM、超商代碼、超商條碼與行動支付公開手續費，"
    "輸入月交易額與筆數即可試算兩家估算手續費與差額。費率查詢日期：2026-12-28，實際以官方最新公告為準。"
)
UPDATED = "2026-12-28"
BASELINE = "2026-12-28"

SRC_ECPAY = "https://www.ecpay.com.tw/Business/payment_fees"
SRC_ECPAY_SETTLE = "https://support.ecpay.com.tw/4809/"
SRC_ECPAY_ATM = "https://www.ecpay.com.tw/Announcement/DetailAnnouncement?nID=6300"
SRC_NEWEB = "https://www.newebpay.com/website/Page/content/service_fare"
SRC_NEWEB_RULE = "https://www.newebpay.com/website/Page/content/product_use_rule"
SRC_NEWEB_LINEPAY = "https://www.newebpay.com/website/Page/content/line_pay"

QUOTE = "依官方核定／專案報價"

FAQ = [
    ("綠界的 2.75% 和藍新的 2.8%，哪一個比較便宜？",
     "不能只看這兩個數字。綠界費用說明的「一般賣家」國內信用卡 2.75% 是未稅價，最終結算需加收 5% 營業稅，換算含稅約 2.8875%，"
     "而且信用卡訂單每筆另收 1 元處理費（含稅）；藍新費率一覽表的國內信用卡一次付清 2.8% 已是含稅金額。"
     "實際差額會隨平均每筆金額、最低手續費與付款方式組合改變，可用本頁試算器代入自己的月交易額與筆數。"),
    ("試算結果就是實際要付的手續費嗎？",
     "不是。試算假設每月各筆訂單金額相同，並依兩家官方公開的費率與捨入規則估算；綠界信用卡是當日加總後四捨五入，"
     "特約賣家費率、優惠費率、退款、提領手續費與其他加購項目都可能讓實際金額不同，實際以官方最新公告、合約與後台帳單為準。"),
    ("綠界特約賣家的費率可以直接拿來比較嗎？",
     "只能看區間。綠界特約賣家國內信用卡公告為 1.85%～2.75%（未稅），並註明每筆實際費率將依風險評估後議定；"
     "特約賣家另有系統設定費 5,000 元與依合約年限收取的金流服務費（皆未稅）。試算器選擇「特約賣家」時會以區間呈現，不代表你會取得的費率。"),
    ("藍新的 LINE Pay 手續費是多少？",
     "藍新費率一覽表與 LINE Pay 服務頁在 2026-12-28 都沒有列出 LINE Pay 的手續費率，因此本頁標示為依官方核定／專案報價，請向藍新確認。"),
    ("兩家的年費或系統設定費怎麼算？",
     "綠界費用說明只在「特約賣家」列出系統設定費與金流服務費，「一般賣家」沒有列出年費或設定費；"
     "藍新費率一覽表沒有列出年費或設定費。沒有公開的項目本頁不推測，請依官方核定或向服務商確認。"),
    ("選金流時，和電子發票串接有什麼關係？",
     "金流手續費只是其中一項成本。若網站也要開立電子發票，還要比較加值中心的方案費用與 API 串接方式；"
     "本站另有電子發票加值中心費率比較與月張數試算器，以及綠界、藍新的檢查碼與加解密工具可以搭配使用。"),
]


def _ext(url, text):
    return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (url, text)


def body():
    faq = "".join("<dt>%s</dt><dd>%s</dd>" % (q, a) for q, a in FAQ)
    presets = "".join(
        '<button type="button" class="fc-chip" data-gw-preset="%d,%d">月交易 %s 元／%s 筆</button>'
        % (a, c, format(a, ","), format(c, ","))
        for a, c in ((30000, 60), (100000, 100), (300000, 200), (1000000, 500))
    )
    mix_fields = "".join(
        '<label class="gw-mix-l" for="gw-mix-%s"><span>%s</span>'
        '<span class="fc-input-row"><input id="gw-mix-%s" class="fc-input gw-mix-in" type="text" inputmode="decimal" '
        'autocomplete="off" value="%s" aria-describedby="gw-error"><span class="fc-unit">%%</span></span></label>' % (k, label, k, v)
        for k, label, v in (
            ("credit", "國內信用卡", "60"),
            ("atm", "ATM", "20"),
            ("cvs_code", "超商代碼", "10"),
            ("cvs_barcode", "超商條碼", "10"),
        )
    )
    return """<section class="page-hero"><div class="wrap">
<nav class="crumbs" aria-label="麵包屑"><ol><li><a href="/">首頁</a></li><li><a href="/compare/ecpay-vs-newebpay/" aria-current="page">綠界 vs 藍新手續費比較</a></li></ol></nav>
<p class="eyebrow">金流服務商選型</p>
<h1>%(h1)s</h1>
<p class="lead">整理綠界 ECPay 與藍新 NewebPay 官方公開的收款手續費，涵蓋信用卡、ATM 虛擬帳號、超商代碼、超商條碼、行動支付、年費與提領手續費；輸入每月交易額與交易筆數，即可估算兩家的手續費與差額。</p>
<p class="fc-disclaimer gw-baseline"><strong>費率查詢日期：%(baseline)s</strong>　以下費率皆於當日在兩家官方公開頁面核對；實際費率、撥款天期與收款額度可能依商店條件調整，以官方最新公告與合約為準。</p>
</div></section>

<div class="wrap page fc-page gw-page">
<section class="fc-sec" id="summary" aria-labelledby="summary-h">
<h2 id="summary-h" class="sec-h">先看結論</h2>
<ul class="gw-tldr">
<li><b>稅別不同，不能直接比百分比。</b>綠界「一般賣家」的線上金流費用是未稅價，結算另加 5%% 營業稅；藍新費率一覽表標示皆為含稅金額。</li>
<li><b>綠界信用卡另有每筆 1 元處理費（含稅）。</b>綠界註明信用卡訂單服務費為信用卡訂單處理費＋每筆手續費。</li>
<li><b>小額訂單要看最低手續費與固定費用。</b>例如綠界 ATM 每筆最低收取 15 元（未稅），藍新智慧 ATM 2.0 單筆收費下限 10 元（含稅）；超商代碼綠界 31 元（未稅）、藍新 28 元（含稅）。</li>
<li><b>沒有公開的費率不推測。</b>例如藍新 LINE Pay、綠界一般賣家的國外卡與分期，本頁標示「%(quote)s」。</li>
</ul>
</section>

<section class="fc-sec" id="calculator" aria-labelledby="calc-h" data-gw-calc>
<h2 id="calc-h" class="sec-h">金流手續費試算</h2>
<div class="fc-controls gw-controls">
<div class="fc-field">
<label class="fc-lbl" for="gw-amount">每月交易額</label>
<div class="fc-input-row"><input id="gw-amount" class="fc-input" type="text" inputmode="decimal" autocomplete="off" value="100000" aria-describedby="gw-error"><span class="fc-unit">元／月</span></div>
<label class="fc-lbl gw-lbl-2" for="gw-count">每月交易筆數</label>
<div class="fc-input-row"><input id="gw-count" class="fc-input" type="text" inputmode="numeric" autocomplete="off" value="100" aria-describedby="gw-error"><span class="fc-unit">筆／月</span></div>
<p class="fc-error" id="gw-error" role="alert" hidden></p>
<span class="fc-lbl gw-lbl-2" id="gw-preset-h">快速情境</span>
<div class="fc-chips" role="group" aria-labelledby="gw-preset-h">%(presets)s</div>
</div>
<div class="fc-field">
<label class="fc-lbl" for="gw-method">付款方式</label>
<select id="gw-method" class="fc-input gw-select">
<option value="credit">國內信用卡（一次付清）</option>
<option value="atm">ATM（虛擬帳號／轉帳）</option>
<option value="cvs_code">超商代碼</option>
<option value="cvs_barcode">超商條碼</option>
<option value="applepay">Apple Pay</option>
<option value="mix">混合情境（自訂比例）</option>
</select>
<div class="gw-mix" id="gw-mix" hidden role="group" aria-describedby="gw-error">
<p class="fc-hint">依「筆數」比例分配，合計需為 100%%。</p>
<div class="gw-mix-grid">%(mix_fields)s</div>
</div>
<div id="gw-atm-wrap" hidden>
<label class="fc-lbl gw-lbl-2" for="gw-atm">藍新 ATM 類型</label>
<select id="gw-atm" class="fc-input gw-select">
<option value="smart">智慧 ATM 2.0（虛擬帳號）：1.0%%，單筆下限 10 元</option>
<option value="transfer">ATM 轉帳／WebATM：1.0%%，單筆上限 20 元</option>
</select>
</div>
<label class="fc-lbl gw-lbl-2" for="gw-tier">綠界賣家身分</label>
<select id="gw-tier" class="fc-input gw-select">
<option value="general">一般賣家（公開固定費率）</option>
<option value="contract">特約賣家（國內信用卡 1.85%%～2.75%% 未稅，依議定）</option>
</select>
<p class="fc-hint">藍新個人會員與企業會員在費率一覽表適用同一張公開費率表（30 日交易額度不同），因此不另分費率。</p>
</div>
</div>
<noscript><p class="callout callout-warning">試算器需要啟用 JavaScript 才能即時計算；下方「公開手續費對照表」不需要 JavaScript 也能閱讀。</p></noscript>
<p class="fc-summary" id="gw-summary" aria-live="polite">每月交易額 100,000 元、100 筆（平均每筆約 1,000 元），付款方式：國內信用卡（一次付清）。</p>
<div class="fc-results gw-results" id="gw-results">
<article class="fc-card" data-gw-provider="ecpay"><div class="fc-card-hd"><h3>綠界 ECPay</h3><span class="gw-tier" data-gw-out="ecpay-tier">一般賣家</span></div>
<p class="fc-plan">估算每月手續費（含稅）</p><p class="fc-fee"><span data-gw-out="ecpay-monthly">2,988</span> <small>元／月</small></p>
<ul class="fc-notes"><li>估算每年：<span data-gw-out="ecpay-annual">35,856</span> 元</li><li>有效費率：<span data-gw-out="ecpay-rate">2.99%%</span></li></ul></article>
<article class="fc-card" data-gw-provider="newebpay"><div class="fc-card-hd"><h3>藍新 NewebPay</h3></div>
<p class="fc-plan">估算每月手續費（含稅）</p><p class="fc-fee"><span data-gw-out="neweb-monthly">2,800</span> <small>元／月</small></p>
<ul class="fc-notes"><li>估算每年：<span data-gw-out="neweb-annual">33,600</span> 元</li><li>有效費率：<span data-gw-out="neweb-rate">2.80%%</span></li></ul></article>
<article class="fc-card gw-diff" data-gw-provider="diff"><div class="fc-card-hd"><h3>兩家差額</h3></div>
<p class="fc-plan">每月差額</p><p class="fc-fee"><span data-gw-out="diff-monthly">188</span> <small>元／月</small></p>
<ul class="fc-notes"><li>每年差額：<span data-gw-out="diff-annual">2,256</span> 元</li></ul>
<p class="gw-diff-text" data-gw-out="diff">此情境下藍新估算較低：每月少約 188 元，每年少約 2,256 元。</p></article>
</div>
<div class="table-wrap gw-breakdown" data-gw-breakdown><table><thead><tr><th>付款方式</th><th>筆數比例</th><th>筆數</th><th>綠界估算（元／月）</th><th>藍新估算（元／月）</th></tr></thead><tbody>
<tr><td>國內信用卡（一次付清）</td><td>100%%</td><td>100</td><td>2,988</td><td>2,800</td></tr>
</tbody></table></div>
<div class="gw-formula" aria-labelledby="gw-formula-h">
<h3 id="gw-formula-h">計算方式與假設</h3>
<ul>
<li>平均每筆金額＝每月交易額 ÷ 每月交易筆數；混合情境依筆數比例分配，筆數以整數分配且合計等於總筆數。</li>
<li>綠界（一般賣家）：先把未稅費率乘以 1.05 換成含稅。信用卡與 Apple Pay 每筆＝訂單金額 × 含稅費率（計至小數點後 3 位），未達最低 5 元（未稅，含稅 5.25 元）則以最低手續費計，全部加總後四捨五入至整數，再加每筆 1 元處理費。ATM 每筆依含稅費率計算後四捨五入至整數（2026/11/01 起的規則），未達最低 15 元（未稅，含稅 15.75 元）則以最低手續費計。超商代碼、超商條碼每筆固定 31 元、16 元（未稅）× 1.05。</li>
<li>藍新：信用卡、Apple Pay、ATM 每筆＝訂單金額 × 含稅費率，小數點以下四捨五入，不足 1 元以 1 元計；智慧 ATM 2.0 套用單筆下限 10 元，ATM 轉帳／WebATM 套用單筆上限 20 元。超商代碼、條碼每筆固定 28 元、20 元。</li>
<li>有效費率＝估算每月手續費 ÷ 每月交易額。年費、系統設定費、提領手續費、退款與物流費用不列入試算。</li>
<li>試算屬估算值，費率查詢日期：%(baseline)s，實際以官方最新公告、合約與後台帳單為準。</li>
</ul>
</div>
</section>

<section class="fc-sec" id="rates" aria-labelledby="rates-h">
<h2 id="rates-h" class="sec-h">公開手續費對照表</h2>
<p>費率查詢日期：%(baseline)s。綠界欄位以費用說明「一般賣家」為主，並標示原公告的未稅價與換算後的含稅金額；藍新欄位為費率一覽表的含稅金額。</p>
<div class="table-wrap gw-table"><table><thead><tr><th>項目</th><th>綠界 ECPay（一般賣家）</th><th>藍新 NewebPay</th></tr></thead><tbody>
<tr><th scope="row">費用是否含稅</th><td>線上金流每筆費用為未稅，最終結算需加收 5%% 營業稅</td><td>皆為含稅金額</td></tr>
<tr><th scope="row">國內信用卡（一次付清）</th><td>2.75%%（未稅），每筆最低收取 5 元；另收信用卡訂單處理費每筆 1 元（含稅）</td><td>2.8%%</td></tr>
<tr><th scope="row">國外信用卡</th><td>限特約賣家（特約：3.5%%～3.8%%，依議定）</td><td>3.5%%</td></tr>
<tr><th scope="row">信用卡分期</th><td>限特約賣家（特約：3%%～12%%，依議定）</td><td>3 期 3.0%%、6 期 3.5%%、12 期 7.0%%、18 期 9.0%%、24 期 12.0%%、30 期 15.0%%</td></tr>
<tr><th scope="row">銀聯卡</th><td>限特約賣家（特約：1.85%%～2.95%%，依議定）</td><td>2.8%%</td></tr>
<tr><th scope="row">Apple Pay</th><td>2.75%%（未稅），每筆最低收取 5 元；屬信用卡訂單，另收處理費每筆 1 元（含稅）</td><td>2.8%%（Apple Pay／Google Pay／Samsung Pay、玉山 Wallet）</td></tr>
<tr><th scope="row">Google Pay／Samsung Pay</th><td>一般賣家費用表未列出，%(quote)s</td><td>2.8%%</td></tr>
<tr><th scope="row">ATM 虛擬帳號</th><td>ATM 虛擬帳號：1%%（未稅），每筆最低收取 15 元</td><td>智慧 ATM 2.0：1.0%%，單筆收費下限 10 元</td></tr>
<tr><th scope="row">WebATM／ATM 轉帳</th><td>WebATM：1%%（未稅），每筆最低收取 15 元</td><td>ATM 轉帳、WebATM：1.0%%，單筆收費上限 20 元</td></tr>
<tr><th scope="row">超商代碼</th><td>31 元（未稅）</td><td>28 元</td></tr>
<tr><th scope="row">超商條碼</th><td>16 元（未稅）</td><td>20 元</td></tr>
<tr><th scope="row">台灣 Pay</th><td>一般賣家費用表未列出，%(quote)s</td><td>1.5%%</td></tr>
<tr><th scope="row">LINE Pay</th><td>一般賣家費用表未列出，%(quote)s</td><td>費率一覽表與 LINE Pay 服務頁未列出，%(quote)s</td></tr>
<tr><th scope="row">街口支付／iPASS MONEY</th><td>限特約賣家（特約：由街口支付／iPASS MONEY 收費）</td><td>費率一覽表未列出，%(quote)s</td></tr>
<tr><th scope="row">其他</th><td>TWQR 行動支付、微信支付：由歐付寶收費</td><td>BitoPro 2%%；AFTEE 一般支付 2.6%%；TWQR 依簡單付官網公告</td></tr>
<tr><th scope="row">系統設定費／年費</th><td>一般賣家費用表未列出；特約賣家：系統設定費 5,000 元（單次），金流服務費 13,000 元／1 年、22,100 元／2 年、27,300 元／3 年（皆未稅）</td><td>費率一覽表未列出，%(quote)s</td></tr>
<tr><th scope="row">提領手續費</th><td>跨行提領手續費 15 元（永豐帳戶不限次 0 元）</td><td>NT$10／筆，每月前 5 次免手續費</td></tr>
<tr><th scope="row">收款額度（官方標示）</th><td>一般賣家 30 日收款額度：個人 20 萬元，商務 50 萬元；特約賣家依議定</td><td>交易額度：個人會員 20 萬，企業會員 60 萬</td></tr>
<tr><th scope="row">撥款</th><td>一般賣家金流代收款項於付款後 10 日內撥款；特約賣家依議定</td><td>信用卡：交易請款日＋10 日；虛擬帳號：付款日＋7 日；超商代碼、條碼：付款日＋10 日</td></tr>
</tbody></table></div>
<p class="gw-sources">官方來源：%(s_ecpay)s、%(s_ecpay_settle)s、%(s_ecpay_atm)s、%(s_neweb)s、%(s_neweb_rule)s、%(s_neweb_linepay)s。費率查詢日期：%(baseline)s。</p>
<p>藍新費率一覽表註明：手續費率、撥款天期及收款額度，將依「商店營運規模與資質」彈性優惠調整。綠界特約賣家註明：線上金流每筆實際費率將依風險評估後議定。</p>
</section>

<section class="fc-sec" id="choose" aria-labelledby="choose-h">
<h2 id="choose-h" class="sec-h">怎麼選：適合誰與電子發票串接考量</h2>
<div class="gw-choose">
<div><h3>先用自己的交易結構試算</h3><p>信用卡占比高、客單價較高的商店，稅別與每筆處理費的影響較明顯；小額、多筆或超商付款占比高的商店，最低手續費與固定費用的影響較大。建議把實際的月交易額、筆數與付款方式比例代入上方試算器。</p></div>
<div><h3>確認需要的收款方式</h3><p>綠界一般賣家的國外信用卡、分期、銀聯卡、街口支付等標示為限特約賣家；若需要這些方式，需比較特約賣家的設定費、金流服務費與議定費率。藍新公開列出國外卡、分期與台灣 Pay 等費率，但仍可能依商店條件調整。</p></div>
<div><h3>一起看撥款與提領</h3><p>兩家的撥款天期與提領手續費不同，會影響現金流。若每月提領次數多，可把提領手續費一併納入考量。</p></div>
<div><h3>與電子發票串接一起規劃</h3><p>自架網站常同時串接金流與電子發票。金流選定後，可用 <a href="/pricing-calculator/">電子發票加值中心費率比較試算</a> 比較發票方案，並用 <a href="/tools/">免費開發者工具</a> 核對綠界 CheckMacValue、藍新 TradeInfo／TradeSha 等檢查碼與加密封包。</p></div>
</div>
</section>

<section class="fc-sec" id="faq" aria-labelledby="faq-h">
<h2 id="faq-h" class="sec-h">常見問題</h2>
<dl class="fc-faq">%(faq)s</dl>
</section>

<section class="fc-sec fc-next" id="next" aria-labelledby="next-h">
<h2 id="next-h" class="sec-h">比較完手續費之後</h2>
<ul>
<li>準備串接綠界：<a href="/articles/ecpay-checkmacvalue-guide/">綠界 CheckMacValue 檢查碼教學</a></li>
<li>準備串接藍新：<a href="/articles/newebpay-mpg-tutorial/">藍新 MPG 串接教學</a></li>
<li>比較電子發票加值中心：<a href="/pricing-calculator/">電子發票加值中心費率比較與月張數試算器</a></li>
<li>先用工具核對：<a href="/tools/">免費開發者工具</a></li>
<li>需要代為串接或維護：<a href="/services/">串接服務</a></li>
</ul>
<p class="muted">本站為獨立技術整理，與綠界科技、藍新金流沒有合作或代理關係。服務商名稱與商標屬各公司所有。</p>
</section>
</div>
""" % {
        "h1": H1,
        "baseline": BASELINE,
        "quote": QUOTE,
        "presets": presets,
        "mix_fields": mix_fields,
        "faq": faq,
        "s_ecpay": _ext(SRC_ECPAY, "綠界費用說明"),
        "s_ecpay_settle": _ext(SRC_ECPAY_SETTLE, "綠界金物流代收結算及撥款"),
        "s_ecpay_atm": _ext(SRC_ECPAY_ATM, "綠界 ATM 手續費計算規則調整公告"),
        "s_neweb": _ext(SRC_NEWEB, "藍新費率一覽表"),
        "s_neweb_rule": _ext(SRC_NEWEB_RULE, "藍新平台產品使用規範"),
        "s_neweb_linepay": _ext(SRC_NEWEB_LINEPAY, "藍新 LINE Pay 服務頁"),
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


def article_ld(base, site_name):
    org = {"@type": "Organization", "name": site_name, "url": base + "/"}
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": H1,
        "description": DESCRIPTION,
        "url": base + PATH,
        "mainEntityOfPage": {"@type": "WebPage", "@id": base + PATH},
        "image": base + "/og.png?v=23",
        "inLanguage": "zh-Hant-TW",
        "datePublished": UPDATED,
        "dateModified": UPDATED,
        "author": org,
        "publisher": org,
        "about": ["綠界 ECPay", "藍新 NewebPay", "金流手續費"],
    }
