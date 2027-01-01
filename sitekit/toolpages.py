# -*- coding: utf-8 -*-
"""工具互動區塊（用 sitekit.toolkit 的共用元件組成）。"""
from sitekit.icons import icon
from sitekit.toolkit import (esc, NOFILL, PRIVACY_TEXT, copy_button, example_button, example_note, input_panel,
                             jump_result_button, messages, nocrypto, output_panel,
                             reset_button, seg, steps_block, textarea)


def _fmt_tabs(prefix, label="交易參數輸入格式"):
    return ('<div class="tk-tabs" role="tablist" aria-label="%s">'
            '<button type="button" role="tab" id="%s-tab-json" aria-controls="%s-p-json" aria-selected="true" data-fmt="json">JSON</button>'
            '<button type="button" role="tab" id="%s-tab-table" aria-controls="%s-p-table" aria-selected="false" tabindex="-1" data-fmt="table">Key / Value 表格</button>'
            '<button type="button" role="tab" id="%s-tab-form" aria-controls="%s-p-form" aria-selected="false" tabindex="-1" data-fmt="form">表單字串</button></div>'
            % (label, prefix, prefix, prefix, prefix, prefix, prefix))


def _fmt_panels(prefix, json_hint, json_ph, form_hint, form_ph):
    p_json = '<div class="tk-tabp" role="tabpanel" id="%s-p-json" aria-labelledby="%s-tab-json">%s</div>' % (
        prefix, prefix, textarea("%s-json" % prefix, "JSON 交易參數", json_hint, rows=9, placeholder=json_ph, hidden_label=True))
    p_table = ('<div class="tk-tabp" role="tabpanel" id="%s-p-table" aria-labelledby="%s-tab-table" hidden>'
               '<div class="tk-kv-wrap"><table class="tk-kv"><caption class="sr-only">Key / Value 交易參數</caption><thead><tr><th scope="col">參數名稱</th><th scope="col">值</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
               '<tbody data-rows></tbody></table></div>'
               '<div class="tk-row"><button type="button" class="tk-btn" data-add-row>新增一列</button></div>'
               '<p class="tk-hint">值會原樣計算，不會刪除空白；名稱與值都空白的列會略過。</p></div>' % (prefix, prefix))
    p_form = '<div class="tk-tabp" role="tabpanel" id="%s-p-form" aria-labelledby="%s-tab-form" hidden>%s</div>' % (
        prefix, prefix, textarea("%s-form" % prefix, "application/x-www-form-urlencoded 表單字串", form_hint,
                                 rows=7, placeholder=form_ph, hidden_label=True))
    return p_json + p_table + p_form


def _cmv_key(fid, label, hint):
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label></div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, eye=icon("eye", size=22))


def _cmv_copy(target):
    return ('<button type="button" class="tk-btn" data-copy="%s">%s<span data-btn-label>複製</span></button>'
            % (target, icon("copy", size=22)))


def _cmv_privacy():
    items = [
        "計算都在這個分頁內於本機完成，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "MD5 檢查碼以本機純 JavaScript 計算；SHA-256 使用瀏覽器 Web Crypto。兩者都不會發出網路請求。",
    ]
    chevron = ('<svg class="cmv-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="cmv-privacy"><details class="cmv-privacy-more">'
            '<summary class="cmv-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=22), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def cmv_widget():
    fmt_tabs = (
        '<div class="tk-tabs" role="tablist" aria-label="交易參數輸入格式">'
        '<button type="button" role="tab" id="cmv-tab-json" aria-controls="cmv-p-json" aria-selected="true" data-fmt="json">JSON</button>'
        '<button type="button" role="tab" id="cmv-tab-table" aria-controls="cmv-p-table" aria-selected="false" tabindex="-1" data-fmt="table">Key / Value 表格</button>'
        '<button type="button" role="tab" id="cmv-tab-form" aria-controls="cmv-p-form" aria-selected="false" tabindex="-1" data-fmt="form">表單字串</button>'
        '<button type="button" role="tab" id="cmv-tab-lines" aria-controls="cmv-p-lines" aria-selected="false" tabindex="-1" data-fmt="lines">逐行 key=value</button></div>'
    )
    panels = _fmt_panels(
        "cmv",
        "最外層為物件，每個鍵是一個參數。值請用字串（例如 \"TotalAmount\": \"30000\"），數值會依原文計算並提出警告。",
        '{"MerchantID": "...", "MerchantTradeNo": "..."}',
        "例如綠界 POST 到 ReturnURL 的原始內容：<code>MerchantID=...&amp;RtnCode=1&amp;...</code>。每個名稱與值會先 URL Decode（+ 視為空白）再計算。開頭的 <code>?</code> 會略過。若改成一行一個 <code>key=value</code>，也會自動辨識。",
        "MerchantID=...&MerchantTradeNo=...&TotalAmount=...")
    panels += (
        '<div class="tk-tabp" role="tabpanel" id="cmv-p-lines" aria-labelledby="cmv-tab-lines" hidden>'
        + textarea("cmv-lines", "逐行 key=value 參數",
                   "一行一個參數，格式為 <code>名稱=值</code>，每一行只以第一個 <code>=</code> 分隔。值會原樣計算（含前後空白與 <code>&amp;</code>），不會 URL Decode。開頭的 <code>?</code> 會略過。完全空白的行會略過。",
                   rows=8, placeholder="MerchantID=...\nMerchantTradeNo=...", hidden_label=True)
        + "</div>"
    )
    verify = ('<div class="tk-field" data-verify-only hidden><label class="tk-lbl" for="cmv-supplied">待驗證的 CheckMacValue</label>'
              '<input id="cmv-supplied" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="cmv-supplied-hint">'
              '<p class="tk-hint" id="cmv-supplied-hint">留空時，若交易參數裡有 CheckMacValue，會使用那個值比對。SHA256 應為 64 碼，MD5 應為 32 碼。</p></div>') % NOFILL
    enc = seg("cmv-encrypt", "EncryptType", [("sha256", "SHA256"), ("md5", "MD5")])
    body = ("".join([
        '<div class="tk-field"><div class="tk-lbl">EncryptType</div>', enc,
        '<p class="tk-hint">預設 SHA256，對應全方位金流目前使用的檢查碼。MD5 用於綠界物流等仍採 MD5 的 API。</p></div>',
        _cmv_key("cmv-key", "HashKey", "HashKey。預設遮蔽，請優先使用測試環境金鑰。"),
        _cmv_key("cmv-iv", "HashIV", "HashIV。"),
        '<div class="tk-field"><div class="tk-lbl" id="cmv-fmt-l">交易參數</div>', fmt_tabs, panels, "</div>",
        verify,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>計算 CheckMacValue</span></button>'
        % (icon("hash", size=22).replace("<svg ", '<svg data-run-icon="calc" ', 1),
           icon("check", size=22).replace("<svg ", '<svg data-run-icon="verify" hidden ', 1)),
        example_button(),
        '<button type="button" class="btn btn-ghost btn-sm" data-example-md5>載入 MD5 測試範例</button>',
        reset_button(), jump_result_button(), "</div>",
        example_note("綠界「檢查碼機制說明」文件中的全方位金流範例（特店編號 3002607，HashKey／HashIV 為<strong>綠界公開測試用金鑰</strong>），不是正式商店資料。"),
        '<p class="tk-example" data-example-note-md5 hidden><span class="tk-tag">公開測試資料</span>'
        '綠界物流整合 API 附錄檢查碼機制的 MD5 範例（特店編號 2000933，HashKey／HashIV 為<strong>綠界公開測試用金鑰</strong>），不是正式商店資料。</p>',
        messages()]))
    result = ("".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="cmv-result-l">CheckMacValue（本機計算）</span>', _cmv_copy("cmv-result"), '</div>',
        '<output id="cmv-result" class="tk-val tk-mono" aria-labelledby="cmv-result-l"></output></div>',
        '<p class="tk-hint" data-cmv-algo hidden></p>',
        '<div class="tk-outrow" data-verify-out hidden><div class="tk-lrow"><span class="tk-lbl" id="cmv-sup-l">待驗證的值</span></div>',
        '<output id="cmv-supplied-out" class="tk-val tk-mono" aria-labelledby="cmv-sup-l"></output></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        '<div class="tk-hints" data-hints hidden><p class="tk-sub">常見的不一致原因（本工具只能比對結果，無法從檢查碼反推是哪一項）</p><ul>',
        '<li>計算時漏算或多算參數，或計算後又修改了參數值（例如金額、商品名稱）。</li>',
        '<li>把 CheckMacValue 本身也放進計算。</li>',
        '<li>參數名稱沒有依字母順序（不分大小寫）排序。</li>',
        '<li>URL Encode 規則不同：空白要變成 +，且 - _ . ! * ( ) 不編碼（.NET 編碼規則）。</li>',
        '<li>雜湊前沒有轉小寫，或雜湊後沒有轉大寫。</li>',
        '<li>選錯 SHA256／MD5，或 HashKey／HashIV 與環境不符（測試金鑰對正式環境，或用了其他特店的金鑰）。</li>',
        '<li>驗證綠界通知時只挑部分參數計算；應以收到的完整參數（CheckMacValue 除外）重新計算。</li></ul></div>',
        steps_block()]))
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>檢查碼一致，只代表這組參數與金鑰算出的檢查碼相同。它不代表付款成功，也沒有驗證訂單狀態、交易金額或資料來源；'
              '請另外確認 RtnCode、比對訂單金額，並可用查詢訂單 API 再次確認。全方位金流目前使用 SHA256；MD5 用於綠界物流等仍採 MD5 的 API。</p>')
    widget = '<div class="tk" data-tool="cmv">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(
            "SHA256 無法計算",
            "此瀏覽器無法使用 Web Crypto，SHA256 無法計算；可改用 MD5。請改用新版的 Chrome、Edge、Firefox 或 Safari，並以 https 開啟本頁，即可使用 SHA256。本工具不會改用伺服器計算。",
            error=False,
        ),
        input_panel("cmv-in-h", "輸入", seg("cmv-mode", "模式", [("calc", "計算"), ("verify", "驗證")]), body),
        output_panel("cmv-out-h", "結果", "計算後，檢查碼會顯示在這裡。", result, footer))
    return _cmv_privacy() + widget


def _inv_field(fid, label, hint="", inputmode=""):
    extra = (' inputmode="%s"' % inputmode) if inputmode else ""
    hint_html = ('<p class="tk-hint" id="%s-hint">%s</p>' % (fid, hint)) if hint else ""
    described = (' aria-describedby="%s-hint"' % fid) if hint else ""
    return ('<div class="tk-field"><label class="tk-lbl" for="%s">%s</label>'
            '<input id="%s" class="tk-input tk-mono" type="text" data-sensitive-input %s%s%s>%s</div>'
            % (fid, label, fid, NOFILL, extra, described, hint_html))


def _ip_privacy():
    items = [
        "本工具只在這個分頁組出 JSON，不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "只在瀏覽器組出 JSON，不做 AES，也不呼叫綠界主機。",
        "不會把輸入寫入 Cookie 或本機儲存。",
    ]
    chevron = ('<svg class="ip-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="ip-privacy">'
            '<details class="ip-privacy-more">'
            '<summary class="ip-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def invpayload_widget():
    tabs = (
        '<div class="tk-tabs" role="tablist" aria-label="發票作業">'
        '<button type="button" role="tab" id="ip-tab-issue" aria-controls="ip-p-issue" aria-selected="true" data-ip-kind="issue">開立 Issue</button>'
        '<button type="button" role="tab" id="ip-tab-invalid" aria-controls="ip-p-invalid" aria-selected="false" tabindex="-1" data-ip-kind="invalid">作廢 Invalid</button>'
        '<button type="button" role="tab" id="ip-tab-allowance" aria-controls="ip-p-allowance" aria-selected="false" tabindex="-1" data-ip-kind="allowance">折讓 Allowance</button></div>'
    )
    items_issue = (
        '<div class="tk-field"><div class="tk-lrow"><span class="tk-lbl">Items 商品明細</span>'
        '<button type="button" class="tk-btn tk-btn-sm" data-ip-add-item="issue">新增一列</button></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv tk-items tk-items-inv"><caption class="sr-only">開立商品明細</caption>'
        '<thead><tr><th scope="col">ItemSeq</th><th scope="col">ItemName</th><th scope="col">ItemCount</th>'
        '<th scope="col">ItemWord</th><th scope="col">ItemPrice</th><th scope="col">ItemTaxType</th>'
        '<th scope="col">ItemAmount</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
        '<tbody data-ip-items="issue"></tbody></table></div></div>'
    )
    items_allow = (
        '<div class="tk-field"><div class="tk-lrow"><span class="tk-lbl">Items 商品明細</span>'
        '<button type="button" class="tk-btn tk-btn-sm" data-ip-add-item="allowance">新增一列</button></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv tk-items tk-items-inv"><caption class="sr-only">折讓商品明細</caption>'
        '<thead><tr><th scope="col">ItemSeq</th><th scope="col">ItemName</th><th scope="col">ItemCount</th>'
        '<th scope="col">ItemWord</th><th scope="col">ItemPrice</th><th scope="col">ItemTaxType</th>'
        '<th scope="col">ItemAmount</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
        '<tbody data-ip-items="allowance"></tbody></table></div></div>'
    )
    issue = "".join([
        '<div class="tk-tabp" role="tabpanel" id="ip-p-issue" aria-labelledby="ip-tab-issue">',
        '<p class="tk-hint">MerchantID 會同時寫入外層 Request 與 Data。RqHeader.Timestamp 使用瀏覽器本機 Unix 秒。</p>',
        _inv_field("ip-mid", "MerchantID（外層與 Data）", "特店編號，String(10)。"),
        _inv_field("ip-relate", "RelateNumber", "特店自訂編號，不可重複。"),
        '<div class="tk-grid-2">',
        _inv_field("ip-custid", "CustomerID"),
        _inv_field("ip-cid", "CustomerIdentifier", "統一編號須為 8 碼數字。"),
        "</div>",
        _inv_field("ip-cname", "CustomerName"),
        _inv_field("ip-caddr", "CustomerAddr"),
        '<div class="tk-grid-2">',
        _inv_field("ip-cphone", "CustomerPhone"),
        _inv_field("ip-cemail", "CustomerEmail"),
        "</div>",
        '<div class="tk-grid-2">',
        '<div class="tk-field"><label class="tk-lbl" for="ip-print">Print</label>'
        '<select id="ip-print" class="tk-input"><option value="1">1 列印</option><option value="0">0 不列印</option></select></div>',
        '<div class="tk-field"><label class="tk-lbl" for="ip-donation">Donation</label>'
        '<select id="ip-donation" class="tk-input"><option value="0">0 不捐贈</option><option value="1">1 捐贈</option></select></div>',
        "</div>",
        _inv_field("ip-love", "LoveCode", "Donation=1 時需 3～7 碼數字。"),
        '<div class="tk-grid-2">',
        '<div class="tk-field"><label class="tk-lbl" for="ip-carrier">CarrierType</label>'
        '<select id="ip-carrier" class="tk-input"><option value="">空白：無載具</option>'
        '<option value="1">1 綠界電子發票載具</option><option value="2">2 自然人憑證</option>'
        '<option value="3">3 手機條碼</option></select></div>',
        _inv_field("ip-carnum", "CarrierNum", "手機條碼為 / 開頭共 8 碼；自然人憑證為 2 大寫英文 + 14 數字。"),
        "</div>",
        '<div class="tk-grid-2">',
        '<div class="tk-field"><label class="tk-lbl" for="ip-tax">TaxType</label>'
        '<select id="ip-tax" class="tk-input"><option value="1">1 應稅</option><option value="2">2 零稅率</option>'
        '<option value="3">3 免稅</option><option value="9">9 混稅</option></select></div>',
        '<div class="tk-field"><label class="tk-lbl" for="ip-clearance">ClearanceMark</label>'
        '<select id="ip-clearance" class="tk-input" aria-describedby="ip-clearance-hint">'
        '<option value="">空白：不帶此欄位</option>'
        '<option value="1">1 非經海關出口</option>'
        '<option value="2">2 經海關出口</option></select>'
        '<p class="tk-hint" id="ip-clearance-hint">課稅類別 TaxType=2（零稅率）時必填；TaxType=9 且明細含 ItemTaxType=2 時亦應填寫。未選則輸出不含此欄位。</p></div>',
        "</div>",
        _inv_field("ip-sales", "SalesAmount", "發票總金額（含稅），應等於明細 ItemAmount 加總。", "decimal"),
        _inv_field("ip-remark", "InvoiceRemark"),
        '<div class="tk-grid-2">',
        '<div class="tk-field"><label class="tk-lbl" for="ip-invtype">InvType</label>'
        '<select id="ip-invtype" class="tk-input"><option value="07">07 一般稅額</option><option value="08">08 特種稅額</option></select></div>',
        '<div class="tk-field"><label class="tk-lbl" for="ip-vat">vat</label>'
        '<select id="ip-vat" class="tk-input"><option value="1">1 含稅</option><option value="0">0 未稅</option></select></div>',
        "</div>",
        items_issue,
        "</div>",
    ])
    invalid = "".join([
        '<div class="tk-tabp" role="tabpanel" id="ip-p-invalid" aria-labelledby="ip-tab-invalid" hidden>',
        _inv_field("ip-inv-mid", "MerchantID（外層與 Data）"),
        _inv_field("ip-inv-no", "InvoiceNo", "格式為 2 碼英文 + 8 碼數字。"),
        _inv_field("ip-inv-date", "InvoiceDate", "建議 yyyy-MM-dd。"),
        _inv_field("ip-inv-reason", "Reason", "作廢原因，官方上限 20 字。"),
        "</div>",
    ])
    allowance = "".join([
        '<div class="tk-tabp" role="tabpanel" id="ip-p-allowance" aria-labelledby="ip-tab-allowance" hidden>',
        _inv_field("ip-alw-mid", "MerchantID（外層與 Data）"),
        _inv_field("ip-alw-no", "InvoiceNo", "格式為 2 碼英文 + 8 碼數字。"),
        _inv_field("ip-alw-date", "InvoiceDate", "建議 yyyy-MM-dd。"),
        '<div class="tk-field"><label class="tk-lbl" for="ip-alw-notify">AllowanceNotify</label>'
        '<select id="ip-alw-notify" class="tk-input"><option value="S">S 簡訊</option><option value="E">E 電子郵件</option>'
        '<option value="A">A 皆通知</option><option value="N" selected>N 皆不通知</option></select></div>',
        _inv_field("ip-alw-name", "CustomerName"),
        _inv_field("ip-alw-mail", "NotifyMail"),
        _inv_field("ip-alw-phone", "NotifyPhone"),
        _inv_field("ip-alw-amt", "AllowanceAmount", "應等於明細 ItemAmount 加總。", "decimal"),
        items_allow,
        "</div>",
    ])
    body = "".join([
        tabs, issue, invalid, allowance,
        '<label class="tk-check"><input type="checkbox" id="ip-data-only"> <span>只顯示 Data JSON（不含外層 MerchantID／RqHeader）</span></label>',
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>產生 JSON</span></button>'
        % icon("code", size=20),
        example_button("載入範例"), reset_button(), jump_result_button(), "</div>",
        example_note("以下為虛構測試資料（特店編號 2000132），不是真實買受人資料。本工具只產生 JSON，不做 AES 加密。"),
        messages(),
    ])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="ip-json-l">JSON 預覽</span>',
        copy_button("ip-json", "複製 JSON"),
        '<button type="button" class="tk-btn" data-ip-download>下載 JSON</button></div>',
        '<pre id="ip-json" class="tk-pre tk-pre-tall" tabindex="0" aria-labelledby="ip-json-l"></pre></div>',
        '<div class="tk-notes" data-notes hidden></div>',
    ])
    footer = (
        '<p class="tk-disclaimer"><strong>注意：</strong>本工具只組出綠界 B2C 電子發票 Data 的 JSON，不會做 AES 加密、也不會呼叫綠界。'
        '加密請用 <a href="/tools/ecpay-invoice-aes/">電子發票 AES 工具</a>；含加密的開立封包請用'
        '<a href="/tools/ecpay-invoice-request/">電子發票 API 封包產生器</a>。警告不會阻擋輸出，實際是否被接受仍以官方文件與測試環境為準。</p>'
    )
    widget = '<div class="tk" data-tool="invpayload"><div class="tk-grid">%s%s</div></div>' % (
        input_panel("ip-in-h", "輸入", "", body),
        output_panel("ip-out-h", "結果", "填寫欄位後會即時顯示格式化 JSON；警告不會阻擋輸出。", result, footer))
    return _ip_privacy() + widget


def _aes_key(fid, label, hint):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="16" aria-live="polite"></span>' % fid)
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _aes_privacy():
    items = [
        "計算都在這個分頁的瀏覽器內完成，計算時不會發出網路請求，也不會上傳輸入內容。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
    ]
    chevron = ('<svg class="aes-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="aes-privacy">'
            '<details class="aes-privacy-more">'
            '<summary class="aes-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def aes_widget():
    enc = ('<div data-enc-only>%s<div class="tk-row tk-row-tight"><button type="button" class="tk-btn" data-json-format>格式化 JSON</button>'
           '<button type="button" class="tk-btn" data-json-compact>壓縮 JSON</button><span class="tk-hint tk-inline">只有按下時才會改寫輸入框；加密使用輸入框中的原文。</span></div></div>') % textarea(
        "aes-plain", "JSON Data 明文", "要放進 Data 的 JSON 原文。工具不會自動排序欄位、改寫數字或調整空白。", rows=9,
        placeholder='{"MerchantID": "...", "RelateNumber": "..."}')
    dec = '<div data-dec-only hidden>%s</div>' % textarea(
        "aes-data", "Data 密文（Base64）", "綠界回應或你送出的 Data 欄位值（標準 Base64）。", rows=6, placeholder="Base64 字串")
    case = ('<fieldset class="tk-field tk-case" data-enc-only><legend class="tk-lbl">URL Encode 百分比編碼的英文字母</legend>'
            '<div class="tk-seg" role="radiogroup" aria-label="百分比編碼大小寫">'
            '<label class="tk-seg-o"><input type="radio" name="aes-case" value="upper" checked><span>大寫（%7B）</span></label>'
            '<label class="tk-seg-o"><input type="radio" name="aes-case" value="lower"><span>小寫（%7b）</span></label></div>'
            '<p class="tk-hint">官方文件兩種都提供了測試向量，密文會不同，但綠界解密後的 JSON 相同。這個選項只改變 %XX 中的十六進位字母，不會改動 JSON 內容裡的英文字母。</p></fieldset>')
    body = "".join([
        _aes_key("aes-key", "HashKey", "電子發票的 HashKey，必須剛好 16 個位元組（AES-128 金鑰）。"),
        _aes_key("aes-iv", "HashIV", "電子發票的 HashIV，必須剛好 16 個位元組（CBC 初始向量）。"),
        enc, dec, case,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>加密</span></button>'
        % (icon("lock", size=20).replace("<svg ", '<svg data-run-icon="enc" ', 1),
           icon("unlock", size=20).replace("<svg ", '<svg data-run-icon="dec" hidden ', 1)),
        example_button(), reset_button(), jump_result_button(), "</div>",
        example_note("綠界「參數加密方式說明」文件中的 B2C 電子發票範例（特店編號 2000132，HashKey／HashIV 為官方公開的測試金鑰），與金流的測試金鑰不同，不是正式商店資料。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block(sensitive=False)])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>AES-CBC 只提供加密，不提供完整性驗證。能成功解密，不代表資料沒有被竄改，也不代表來自綠界；'
              '請搭配 HTTPS、回應中的 RtnCode 與後續查詢 API 確認結果。</p>')
    widget = '<div class="tk" data-tool="aes">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("aes-in-h", "輸入", seg("aes-mode", "模式", [("enc", "加密"), ("dec", "解密")]), body),
        output_panel("aes-out-h", "結果", "輸入 HashKey、HashIV 與 JSON 明文（或密文）後執行，結果與中間值會顯示在這裡。", result, footer))
    return _aes_privacy() + widget


def _ti_key(fid, label, hint, bytes_need):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="%d" aria-live="polite"></span>'
             % (fid, int(bytes_need)))
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _ti_copy(target, sensitive=False):
    extra = ' data-sensitive="1"' if sensitive else ""
    return ('<button type="button" class="tk-btn" data-copy="%s"%s>%s<span data-btn-label>複製</span></button>'
            % (target, extra, icon("copy", size=20)))


def _ti_privacy():
    items = [
        "計算都在這個分頁的瀏覽器內完成，計算時不會發出網路請求，也不會上傳輸入內容。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "本工具僅實作藍新 MPG 幕前支付文件版本 MPG_1.1.1（程式版本 1.6）的 TradeInfo 規格，其他藍新產品線請以官方文件為準。",
    ]
    chevron = ('<svg class="ti-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="ti-privacy">'
            '<details class="ti-privacy-more">'
            '<summary class="ti-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def tradeinfo_widget():
    fmt_tabs = _fmt_tabs("ti", "TradeInfo 參數輸入格式")
    panels = _fmt_panels(
        "ti",
        "最外層為物件。藍新 MPG 以 PHP http_build_query 風格組查詢字串（保留欄位順序，不做綠界式排序）。",
        '{"MerchantID":"3430112","RespondType":"JSON","TimeStamp":"1485232229"}',
        "以 <code>key=value&amp;...</code> 組成；每個名稱與值會先 URL Decode 再加密。",
        "MerchantID=3430112&RespondType=JSON&TimeStamp=1485232229")
    enc_opts = ('<div class="tk-field" data-enc-only><label class="tk-check"><input type="checkbox" id="ti-with-sha" checked>'
                '<span>同時計算 TradeSha</span></label>'
                '<p class="tk-hint">勾選時會用加密後的 TradeInfo 本機計算 TradeSha；詳細步驟也可到'
                '<a href="/tools/newebpay-tradesha/">TradeSha 計算器</a>。</p></div>')
    dec = '<div data-dec-only hidden>%s</div>' % textarea(
        "ti-hex", "TradeInfo 密文（小寫十六進位）", "藍新回傳或你產生的 TradeInfo Hex 字串。空白與換行會被忽略。",
        rows=6, placeholder="ff91c8aa01379e4d...")
    body = "".join([
        _ti_key("ti-key", "HashKey", "藍新 MPG HashKey，必須剛好 32 個 UTF-8 位元組（AES-256）。", 32),
        _ti_key("ti-iv", "HashIV", "藍新 MPG HashIV，必須剛好 16 個 UTF-8 位元組。", 16),
        '<div class="tk-field" data-enc-only><div class="tk-lbl">交易參數</div>', fmt_tabs, panels, "</div>",
        enc_opts, dec,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>加密 TradeInfo</span></button>'
        % (icon("lock", size=20).replace("<svg ", '<svg data-run-icon="enc" ', 1),
           icon("unlock", size=20).replace("<svg ", '<svg data-run-icon="dec" hidden ', 1)),
        example_button("載入官方 MPG 範例"), reset_button(), jump_result_button(), "</div>",
        example_note("藍新金流 MPG 技術串接手冊（文件版本 MPG_1.1.1、程式版本 1.6）公開範例："
                     "HashKey／HashIV 為文件中的測試字串，MerchantID 3430112，不是正式商店資料。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow" data-enc-out><div class="tk-lrow"><span class="tk-lbl" id="ti-info-l">TradeInfo（小寫 Hex）</span>',
        _ti_copy("ti-info", sensitive=True), '</div>',
        '<output id="ti-info" class="tk-val tk-mono" aria-labelledby="ti-info-l"></output></div>',
        '<div class="tk-outrow" data-sha-out hidden><div class="tk-lrow"><span class="tk-lbl" id="ti-sha-l">TradeSha（大寫）</span>',
        _ti_copy("ti-sha"), '</div>',
        '<output id="ti-sha" class="tk-val tk-mono" aria-labelledby="ti-sha-l"></output></div>',
        '<div class="tk-outrow" data-dec-out hidden><div class="tk-lrow"><span class="tk-lbl" id="ti-plain-l">解密原文</span>',
        _ti_copy("ti-plain", sensitive=True), '</div>',
        '<output id="ti-plain" class="tk-val tk-mono" aria-labelledby="ti-plain-l"></output></div>',
        '<div class="tk-outrow" data-dec-table hidden><div class="tk-lrow"><span class="tk-lbl">解析後的參數</span></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv"><thead><tr><th scope="col">名稱</th><th scope="col">值</th></tr></thead>'
        '<tbody data-dec-rows></tbody></table></div></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block()])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>AES 加密或解密成功，只代表密文與金鑰可對應，不代表交易完整或未被竄改，也不代表付款成功。'
              '請另以 TradeSha 驗證完整性，並依藍新通知狀態與查詢 API 確認結果。本工具僅對照 MPG 幕前支付（MPG_1.1.1／程式 1.6），不涵蓋全部藍新 API。</p>')
    widget = '<div class="tk" data-tool="tradeinfo">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("ti-in-h", "輸入", seg("ti-mode", "模式", [("enc", "加密"), ("dec", "解密")]), body),
        output_panel("ti-out-h", "結果", "輸入 HashKey、HashIV 與參數（或密文）後執行，TradeInfo 與步驟會顯示在這裡。", result, footer))
    return _ti_privacy() + widget


def _ts_key(fid, label, hint, bytes_need):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="%d" aria-live="polite"></span>'
             % (fid, int(bytes_need)))
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _ts_copy(target, sensitive=False):
    extra = ' data-sensitive="1"' if sensitive else ""
    return ('<button type="button" class="tk-btn" data-copy="%s"%s>%s<span data-btn-label>複製</span></button>'
            % (target, extra, icon("copy", size=20)))


def _ts_privacy():
    items = [
        "計算都在這個分頁的瀏覽器內完成，計算時不會發出網路請求，也不會上傳輸入內容。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "本工具僅對照藍新 MPG 幕前支付 MPG_1.1.1／程式 1.6 的 TradeSha 計算方式。",
    ]
    chevron = ('<svg class="ts-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="ts-privacy">'
            '<details class="ts-privacy-more">'
            '<summary class="ts-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def tradesha_widget():
    verify = ('<div class="tk-field" data-verify-only hidden><label class="tk-lbl" for="ts-supplied">待驗證的 TradeSha</label>'
              '<input id="ts-supplied" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="ts-supplied-hint">'
              '<p class="tk-hint" id="ts-supplied-hint">通常為 64 字元大寫十六進位。</p></div>') % NOFILL
    body = "".join([
        _ts_key("ts-key", "HashKey", "藍新 MPG HashKey（32 位元組）。", 32),
        _ts_key("ts-iv", "HashIV", "藍新 MPG HashIV（16 位元組）。", 16),
        '<div class="tk-field"><label class="tk-lbl" for="ts-info">TradeInfo</label>'
        '<textarea id="ts-info" class="tk-input tk-mono tk-ta" rows="6" data-sensitive-input %s aria-describedby="ts-info-hint" '
        'placeholder="ff91c8aa01379e4d..."></textarea>'
        '<p class="tk-hint" id="ts-info-hint">請貼上完整 TradeInfo 字串（大小寫依原文計算，不會自動改寫）。'
        '若還沒有密文，可先用<a href="/tools/newebpay-tradeinfo/">TradeInfo 加解密工具</a>產生。</p></div>' % NOFILL,
        verify,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>計算 TradeSha</span></button>'
        % (icon("hash", size=20).replace("<svg ", '<svg data-run-icon="calc" ', 1),
           icon("check", size=20).replace("<svg ", '<svg data-run-icon="verify" hidden ', 1)),
        example_button("載入官方 MPG 範例"), reset_button(), jump_result_button(), "</div>",
        example_note("藍新 MPG_1.1.1 公開範例：預期 TradeSha 為 "
                     "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="ts-result-l">TradeSha（本機計算）</span>',
        _ts_copy("ts-result"), '</div>',
        '<output id="ts-result" class="tk-val tk-mono" aria-labelledby="ts-result-l"></output></div>',
        '<div class="tk-outrow" data-verify-out hidden><div class="tk-lrow"><span class="tk-lbl" id="ts-sup-l">待驗證的值</span></div>',
        '<output id="ts-supplied-out" class="tk-val tk-mono" aria-labelledby="ts-sup-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="ts-comb-l">組合字串（金鑰已遮蔽）</span>',
        _ts_copy("ts-combined", sensitive=True), '</div>',
        '<output id="ts-combined" class="tk-val tk-mono" aria-labelledby="ts-comb-l"></output></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block()])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>TradeSha 一致，只代表 HashKey、TradeInfo、HashIV 的組合與雜湊相符。'
              '它不代表付款成功，也沒有驗證訂單金額或商店端業務狀態；請另確認 Status／訂單內容與查詢結果。</p>')
    widget = '<div class="tk" data-tool="tradesha">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("ts-in-h", "輸入", seg("ts-mode", "模式", [("calc", "計算"), ("verify", "驗證")]), body),
        output_panel("ts-out-h", "結果", "輸入金鑰與 TradeInfo 後執行，TradeSha 會顯示在這裡。", result, footer))
    return _ts_privacy() + widget


def _ir_key(fid, label, hint):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="16" aria-live="polite"></span>' % fid)
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _ir_copy(target, sensitive=False):
    extra = ' data-sensitive="1"' if sensitive else ""
    return ('<button type="button" class="tk-btn" data-copy="%s"%s>%s<span data-btn-label>複製</span></button>'
            % (target, extra, icon("copy", size=20)))


def _ir_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "不會呼叫綠界 API；請自行用你的後端或 API 測試工具送出。",
    ]
    chevron = ('<svg class="ir-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="ir-privacy">'
            '<details class="ir-privacy-more">'
            '<summary class="ir-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def invoice_req_widget():
    presets = ('<div class="tk-field"><label class="tk-lbl" for="inv-preset">發票情境預設</label>'
               '<select id="inv-preset" class="tk-input" aria-describedby="inv-preset-hint">'
               '<option value="plain">一般列印（Print=1）</option>'
               '<option value="donation">捐贈碼</option>'
               '<option value="company">公司統編</option>'
               '<option value="carrier">手機條碼載具</option></select>'
               '<p class="tk-hint" id="inv-preset-hint">選擇後會填入測試用欄位草稿；產生前請再檢查金額與商品列。</p></div>')
    env = ('<fieldset class="tk-field"><legend class="tk-lbl">環境（只顯示 Endpoint，不會送出）</legend>'
           '<div class="tk-seg" role="radiogroup" aria-label="環境">'
           '<label class="tk-seg-o"><input type="radio" name="inv-env" value="stage" checked><span>測試 stage</span></label>'
           '<label class="tk-seg-o"><input type="radio" name="inv-env" value="prod"><span>正式 prod</span></label></div>'
           '<p class="tk-endpoint" data-endpoint aria-live="polite"></p></fieldset>')
    items = ('<div class="tk-field"><div class="tk-lrow"><span class="tk-lbl">商品明細</span>'
             '<button type="button" class="tk-btn tk-btn-sm" data-add-item>新增商品</button></div>'
             '<div class="tk-kv-wrap"><table class="tk-kv tk-items"><caption class="sr-only">發票商品</caption>'
             '<thead><tr><th scope="col">品名</th><th scope="col">數量</th><th scope="col">單位</th>'
             '<th scope="col">單價</th><th scope="col">小計</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
             '<tbody data-items></tbody></table></div></div>')
    body = "".join([
        '<div class="tk-field"><label class="tk-lbl" for="inv-mid">MerchantID</label>'
        '<input id="inv-mid" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="inv-mid-hint">'
        '<p class="tk-hint" id="inv-mid-hint">電子發票特店編號（與金流特店可能不同）。</p></div>' % NOFILL,
        _ir_key("inv-key", "HashKey", "電子發票 HashKey，必須剛好 16 位元組。"),
        _ir_key("inv-iv", "HashIV", "電子發票 HashIV，必須剛好 16 位元組。"),
        env, presets,
        '<div class="tk-field"><label class="tk-lbl" for="inv-relate">RelateNumber（自訂編號）</label>'
        '<input id="inv-relate" class="tk-input tk-mono" type="text" data-sensitive-input %s></div>' % NOFILL,
        '<div class="tk-grid-2">'
        '<div class="tk-field"><label class="tk-lbl" for="inv-sales">SalesAmount</label>'
        '<input id="inv-sales" class="tk-input tk-mono" type="text" inputmode="numeric" data-sensitive-input %s></div>'
        '<div class="tk-field"><label class="tk-lbl" for="inv-tax">TaxType</label>'
        '<select id="inv-tax" class="tk-input"><option value="1">1 應稅</option><option value="2">2 零稅率</option>'
        '<option value="3">3 免稅</option><option value="9">9 混稅</option></select></div></div>' % NOFILL,
        items,
        '<div class="tk-field"><label class="tk-lbl" for="inv-json">Data JSON（可手動微調）</label>'
        '<textarea id="inv-json" class="tk-input tk-mono tk-ta" rows="10" data-sensitive-input %s '
        'aria-describedby="inv-json-hint"></textarea>'
        '<p class="tk-hint" id="inv-json-hint">產生封包時以此文字為準。可用下方按鈕從表單同步草稿，或直接貼上完整 Data。</p>'
        '<div class="tk-row"><button type="button" class="tk-btn" data-sync-json>由表單同步到 JSON</button>'
        '<button type="button" class="tk-btn" data-json-format>格式化 JSON</button></div></div>' % NOFILL,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>產生開立封包</span></button>'
        % icon("lock", size=20),
        example_button(), reset_button(), jump_result_button(), "</div>",
        example_note("綠界 B2C 電子發票公開測試特店 2000132（HashKey／HashIV 為官方測試金鑰）。本工具只產生本機封包，不會呼叫綠界主機。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-coverage" data-coverage hidden></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-ep-l">Endpoint</span></div>'
        '<output id="inv-endpoint" class="tk-val tk-mono" aria-labelledby="inv-ep-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-ct-l">Content-Type</span></div>'
        '<output id="inv-ct" class="tk-val tk-mono" aria-labelledby="inv-ct-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-dj-l">Data JSON（加密前）</span>',
        _ir_copy("inv-data-json", sensitive=True), '</div>',
        '<pre id="inv-data-json" class="tk-pre" tabindex="0" aria-labelledby="inv-dj-l"></pre></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-enc-l">URL Encode 後</span>',
        _ir_copy("inv-encoded", sensitive=True), '</div>',
        '<pre id="inv-encoded" class="tk-pre" tabindex="0" aria-labelledby="inv-enc-l"></pre></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-aes-l">AES Data（Base64）</span>',
        _ir_copy("inv-aes", sensitive=True), '</div>',
        '<output id="inv-aes" class="tk-val tk-mono" aria-labelledby="inv-aes-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="inv-req-l">完整 Request JSON</span>',
        _ir_copy("inv-request", sensitive=True), '</div>',
        '<pre id="inv-request" class="tk-pre" tabindex="0" aria-labelledby="inv-req-l"></pre></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block()])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>本工具只在瀏覽器產生 B2C「一般開立發票」（Issue）第一版封包，沒有送出按鈕，也不會呼叫綠界。'
              '本機欄位檢查通過不代表綠界伺服器一定接受；正式上線前請以官方文件與測試環境實測為準。'
              'AES 成功不代表完整性已驗證。</p>')
    widget = '<div class="tk" data-tool="invreq">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("inv-in-h", "輸入", "", body),
        output_panel("inv-out-h", "結果", "填入特店與發票資料後按「產生開立封包」，Endpoint 與 Request 會顯示在這裡。", result, footer))
    return _ir_privacy() + widget


def _wh_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "不會自動抓取網址內容，也不提供公開的 Webhook 接收端點。",
        "輸出一律以文字節點顯示，不會把 Payload 當成 HTML 執行。",
    ]
    chevron = ('<svg class="wh-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="wh-privacy">'
            '<details class="wh-privacy-more">'
            '<summary class="wh-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def webhook_widget():
    body = "".join([
        '<div class="tk-field">%s</div>' % textarea(
            "wh-body", "Webhook／通知原文",
            "貼上金流或發票服務商 POST 到你伺服器的 body。不會向任何網址抓取內容，也不會建立公開接收端點。",
            rows=10, placeholder="RtnCode=1&MerchantID=... 或 {\"Status\":\"SUCCESS\",...}"),
        seg("wh-fmt", "格式", [("auto", "自動偵測"), ("form", "表單字串"), ("json", "JSON"), ("raw", "原始文字")]),
        '<details class="tk-opt"><summary>選用：本機驗證金鑰（選填）</summary>'
        '<p class="tk-hint">有金鑰時可嘗試驗證綠界 CheckMacValue，或解密／驗證藍新 TradeInfo／TradeSha；沒有金鑰則顯示「尚未驗證」。</p>'
        '<div class="tk-field"><label class="tk-lbl" for="wh-key">HashKey（選填）</label>'
        '<input id="wh-key" class="tk-input tk-mono" type="password" data-sensitive-input %s></div>'
        '<div class="tk-field"><label class="tk-lbl" for="wh-iv">HashIV（選填）</label>'
        '<input id="wh-iv" class="tk-input tk-mono" type="password" data-sensitive-input %s></div></details>' % (NOFILL, NOFILL),
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>解析 Payload</span></button>'
        % icon("webhook", size=20),
        reset_button(), jump_result_button(), "</div>",
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="wh-fmt-l">偵測格式</span></div>'
        '<output id="wh-format" class="tk-val" aria-labelledby="wh-fmt-l"></output></div>',
        '<div class="tk-outrow" data-hl-wrap hidden><div class="tk-lrow"><span class="tk-lbl">重要欄位</span></div>'
        '<ul class="tk-hl" data-highlights></ul></div>',
        '<div class="tk-outrow" data-table-wrap hidden><div class="tk-lrow"><span class="tk-lbl">參數表</span>'
        '<button type="button" class="tk-btn tk-btn-sm" data-fmt-json>格式化 JSON</button></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv"><thead><tr><th scope="col">名稱</th><th scope="col">值</th>'
        '<th scope="col">URL Decode</th></tr></thead><tbody data-wh-rows></tbody></table></div></div>',
        '<div class="tk-outrow" data-raw-wrap hidden><div class="tk-lrow"><span class="tk-lbl" id="wh-raw-l">原始文字</span>',
        copy_button("wh-raw", sensitive=True), '</div>',
        '<pre id="wh-raw" class="tk-pre" tabindex="0" aria-labelledby="wh-raw-l"></pre></div>',
        '<div class="tk-verify" data-wh-verify hidden></div>',
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>本工具只在瀏覽器解析與（選填）本機比對簽章，不會代你接收 Webhook，也不會自動向任何 URL 取值。'
              '即使檢查碼或 TradeSha 一致，仍須在你的伺服器端完成完整驗證與業務邏輯；請勿把瀏覽器工具當成正式驗證流程。</p>')
    widget = '<div class="tk" data-tool="webhook"><div class="tk-grid">%s%s</div></div>' % (
        input_panel("wh-in-h", "輸入", "", body),
        output_panel("wh-out-h", "結果", "貼上通知原文後按「解析」，欄位表與重點會顯示在這裡。", result, footer))
    return _wh_privacy() + widget


def errcodes_widget(link_labels=None):
    """link_labels：{"tools": {slug: 名稱}, "articles": {slug: 標題}}，供錯誤卡片的相關連結顯示描述性文字。"""
    import html
    import json
    labels_attr = html.escape(json.dumps(link_labels or {"tools": {}, "articles": {}}, ensure_ascii=False,
                                         separators=(",", ":")), quote=True)
    body = "".join([
        '<div class="tk-field"><label class="tk-lbl" for="err-q">搜尋代碼、官方訊息或中文關鍵字</label>',
        '<input id="err-q" class="tk-input" type="search" data-err-q placeholder="例如 10100058、付款失敗、字軌" ',
        'autocomplete="off" spellcheck="false"></div>',
        '<div class="tk-err-filters">',
        '<label class="tk-filter-l" for="err-provider">服務商'
        '<select id="err-provider" class="tk-input" data-err-provider>'
        '<option value="">全部服務商</option>'
        '<option value="ecpay">綠界 ECPay</option>'
        '<option value="newebpay">藍新 NewebPay</option></select></label>',
        '<label class="tk-filter-l" for="err-product">產品／API'
        '<select id="err-product" class="tk-input" data-err-product>'
        '<option value="">全部產品</option>'
        '<option value="all_in_one">綠界 · 全方位金流</option>'
        '<option value="b2c_invoice">綠界 · B2C 電子發票</option>'
        '<option value="logistics">綠界 · 物流</option>'
        '<option value="mpg">藍新 · MPG</option></select></label></div>',
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>查詢</span></button>'
        % icon("search", size=20),
        '<button type="button" class="btn btn-ghost btn-sm" data-reset>清除搜尋</button>',
        jump_result_button("查看結果"), "</div>",
        messages(),
        '<p class="tk-hint" data-err-status aria-live="polite">知識庫載入後即可搜尋；搜尋文字不會送出網路請求。</p>'])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<p class="tk-err-meta" data-err-meta hidden></p>',
        '<div class="tk-err-list" data-err-list hidden></div>',
        '<div class="tk-err-empty" data-err-empty hidden>',
        '<p><strong>目前知識庫查無符合的錯誤代碼。</strong></p>',
        '<p>請調整關鍵字或篩選條件。本站只收錄可自公開官方文件驗證的代碼；綠界完整交易狀態／發票錯誤表需登入廠商後台查詢；藍新僅收錄 MPG 幕前支付章節，其他代碼請查官方手冊。</p>',
        '<ul class="tk-err-official">',
        '<li><a href="https://developers.ecpay.com.tw/" target="_blank" rel="noopener noreferrer">綠界開發者文件</a></li>',
        '<li><a href="https://www.newebpay.com/website/Page/content/download_api" target="_blank" rel="noopener noreferrer">藍新 API 文件下載區</a></li>',
        '</ul></div>',
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>官方訊息與本站補充說明已分開標示。'
              '排查步驟若標「（建議）」則為實務延伸，非官方逐步指令原文。正式串接請以服務商後台／最新文件為準。</p>')
    widget = '<div class="tk" data-tool="errcodes" data-link-labels="%s"><div class="tk-grid">%s%s</div></div>' % (
        labels_attr,
        input_panel("err-in-h", "查詢", "", body),
        output_panel("err-out-h", "結果", "輸入代碼或關鍵字後按「查詢」。知識庫為同源靜態資料，搜尋只在瀏覽器本機進行。", result, footer))
    return _err_privacy() + widget


def _err_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "知識庫為建置時內嵌的同源靜態 JSON；頁面載入後才會抓取一次，搜尋關鍵字不會送出網路請求。",
        "不會把查詢字串寫入 URL、Cookie 或本機儲存。",
    ]
    chevron = ('<svg class="err-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="err-privacy">'
            '<details class="err-privacy-more">'
            '<summary class="err-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def _jf_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "JSON 不會上傳或持久化；離開頁面會清空。",
        "不使用 eval，也不會把內容當成 HTML／腳本執行。",
    ]
    chevron = ('<svg class="jf-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="jf-privacy">'
            '<details class="jf-privacy-more">'
            '<summary class="jf-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def jsonfmt_widget():
    body = "".join([
        textarea("jf-in", "JSON 原文", "貼上要格式化或驗證的 JSON。運算在瀏覽器本機完成，不會上傳。",
                 rows=12, placeholder='{"MerchantID":"2000132","Amt":100}'),
        seg("jf-indent", "縮排", [("2", "2 空白"), ("4", "4 空白")]),
        '<div class="tk-actions">'
        '<button type="button" class="btn btn-primary" data-run data-jf-mode="pretty">%s<span data-run-label>格式化</span></button>'
        % icon("code", size=20),
        '<button type="button" class="btn btn-ghost btn-sm" data-jf-minify>壓縮（Minify）</button>'
        '<button type="button" class="btn btn-ghost btn-sm" data-jf-validate>只驗證</button>',
        example_button("載入測試範例"), reset_button(), jump_result_button(), "</div>",
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="jf-stats-l">統計</span></div>'
        '<output id="jf-stats" class="tk-val" aria-labelledby="jf-stats-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="jf-out-l">輸出</span>',
        copy_button("jf-out", "複製輸出"), '</div>',
        '<pre id="jf-out" class="tk-pre tk-pre-tall" tabindex="0" aria-labelledby="jf-out-l"></pre></div>',
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>本工具以保留原始 token 的方式格式化（含長整數原文），'
              '不會用 JSON.parse→stringify 默默改寫數字。若偵測到重複鍵名或會被 JavaScript Number 改寫的數字，會顯示警告；'
              '若數字可能被其他程式改寫，會顯示警告。非法 JSON 不會自動修正。</p>')
    widget = '<div class="tk" data-tool="jsonfmt"><div class="tk-grid">%s%s</div></div>' % (
        input_panel("jf-in-h", "輸入", "", body),
        output_panel("jf-out-h", "結果", "貼上 JSON 後按「格式化」或「壓縮」。", result, footer))
    return _jf_privacy() + widget


def _uc_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "轉換只在瀏覽器本機執行；不會自動 fetch 輸入中的 URL。",
        "輸入與結果不會寫入本機儲存或送出伺服器。",
    ]
    chevron = ('<svg class="uc-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="uc-privacy">'
            '<details class="uc-privacy-more">'
            '<summary class="uc-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def urlcodec_widget():
    body = "".join([
        seg("uc-dir", "方向", [("encode", "Encode"), ("decode", "Decode")]),
        seg("uc-mode", "編碼規格", [
            ("uri", "URI Component"),
            ("form", "Form URL Encoding"),
            ("ecpay", "綠界 CheckMacValue Encode"),
            ("invoice", "綠界電子發票 Encode"),
        ]),
        '<div class="tk-field" data-uc-case-wrap hidden>'
        '<div class="tk-seg" role="radiogroup" aria-label="百分比編碼大小寫">'
        '<label class="tk-seg-o"><input type="radio" name="uc-case" value="upper" checked><span>%XX 大寫</span></label>'
        '<label class="tk-seg-o"><input type="radio" name="uc-case" value="lower"><span>%xx 小寫</span></label>'
        '</div><p class="tk-hint">只改百分比編碼的十六進位字母，不改原文英文字母。</p></div>',
        textarea("uc-in", "輸入文字", "貼上要編碼或解碼的文字。不會自動存取輸入中的網址。",
                 rows=8, placeholder="促銷方案 A+B 測試"),
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>轉換</span></button>'
        % icon("link", size=20),
        example_button("載入測試範例"), reset_button(), jump_result_button(), "</div>",
        messages(),
        '<aside class="tk-uc-note" aria-labelledby="uc-note-h">'
        '<p class="tk-sub" id="uc-note-h">規格差異（請先選對模式）</p>'
        '<ul class="tk-uc-list">'
        '<li><strong>URI Component</strong>：等同 <code>encodeURIComponent</code>／<code>decodeURIComponent</code>。</li>'
        '<li><strong>Form</strong>：<code>application/x-www-form-urlencoded</code>，空白編成 <code>+</code>。</li>'
        '<li><strong>綠界 CheckMacValue</strong>：只做 .NET URL Encode 階段；完整檢查碼另需排序、轉小寫、SHA-256，轉小寫步驟不可逆。</li>'
        '<li><strong>電子發票</strong>：PHP <code>urlencode</code> 風格，可選 %XX 大小寫。</li>'
        '</ul></aside>'])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="uc-mode-l">使用模式</span></div>'
        '<output id="uc-mode-out" class="tk-val" aria-labelledby="uc-mode-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="uc-out-l">結果</span>',
        copy_button("uc-out", "複製結果"), '</div>',
        '<pre id="uc-out" class="tk-pre tk-pre-tall" tabindex="0" aria-labelledby="uc-out-l"></pre></div>',
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>綠界 CheckMacValue 的「整串轉小寫」會讓大小寫資訊不可逆；'
              '本工具的 Decode 只能還原 URL Encode 階段，不能宣稱還原完整檢查碼計算前的全部原文語意。'
              '非法百分比編碼會顯示錯誤，不會默默忽略。</p>')
    widget = '<div class="tk" data-tool="urlcodec"><div class="tk-grid">%s%s</div></div>' % (
        input_panel("uc-in-h", "輸入", "", body),
        output_panel("uc-out-h", "結果", "選擇規格與方向後按「轉換」。", result, footer))
    return _uc_privacy() + widget



def _mode_tabs(prefix, label, items):
    btns = "".join(
        '<button type="button" role="tab" id="%s-tab-%s" aria-controls="%s-p-%s" aria-selected="%s" tabindex="%s" data-mode="%s">%s</button>'
        % (prefix, k, prefix, k, "true" if i == 0 else "false", "0" if i == 0 else "-1", k, esc(t))
        for i, (k, t) in enumerate(items))
    return '<div class="tk-tabs" role="tablist" aria-label="%s" data-mode-tabs>%s</div>' % (esc(label), btns)


def _taxid_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "本工具的驗證完全以 JavaScript 在瀏覽器內完成，不使用 Web Crypto，也不會把輸入送到伺服器。",
    ]
    chevron = ('<svg class="taxid-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="taxid-privacy">'
            '<details class="taxid-privacy-more">'
            '<summary class="taxid-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def taxid_widget():
    type_opts = [("auto", "自動判定"), ("taxid", "統一編號"), ("mobile", "手機條碼載具"),
                 ("citizen", "自然人憑證條碼"), ("donation", "捐贈碼（愛心碼）")]
    sel = ('<div class="tk-field"><label class="tk-lbl" for="twid-type">驗證類型</label>'
           '<select id="twid-type" class="tk-input">%s</select>'
           '<p class="tk-hint" id="twid-type-hint">自動判定會依開頭字元、長度與字元種類推測類型；也可指定類型，只依該類型的規則檢查。</p></div>'
           % "".join('<option value="%s">%s</option>' % (v, esc(t)) for v, t in type_opts))
    single = (
        '<div class="tk-tabp" role="tabpanel" id="twid-p-single" aria-labelledby="twid-tab-single" data-single-panel>'
        '<div class="tk-field"><label class="tk-lbl" for="twid-single">要驗證的編號或條碼</label>'
        '<input id="twid-single" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="twid-single-hint" placeholder="例如 04595257 或 /ABC1234">'
        '<p class="tk-hint" id="twid-single-hint">輸入後立即驗證。前後空白不會自動去除，會視為格式錯誤。</p></div>'
        '<div class="tk-row tk-samples" role="group" aria-label="單筆範例">'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="04595257">合法統編 04595257</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="04595252">新制才合法 04595252</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="12345670">第 7 碼為 7 特例 12345670</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="12345678">不合法統編 12345678</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="/AB12+-.">手機條碼 /AB12+-.</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="AB12345678901234">自然人憑證</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="168">愛心碼 168</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-sample="/ab12+-.">小寫手機條碼（不合法）</button>'
        '</div></div>' % NOFILL)
    batch = (
        '<div class="tk-tabp" role="tabpanel" id="twid-p-batch" aria-labelledby="twid-tab-batch" data-batch-panel hidden>'
        '%s'
        '<div class="tk-row tk-samples" role="group" aria-label="批次範例">'
        '<button type="button" class="tk-btn tk-btn-sm" data-batch-sample="mixed">載入混合範例</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-batch-sample="invalid">載入錯誤範例</button>'
        '</div></div>' % textarea(
            "twid-batch", "批次清單（每行一筆）", "空白行會略過。輸入後即時統計通過與不通過筆數，並可匯出 CSV。",
            rows=9, placeholder="04595257\n/AB12+-.\nAB12345678901234\n168"))
    body = "".join([
        _mode_tabs("twid", "驗證模式", [("single", "單筆驗證"), ("batch", "批次驗證")]),
        sel, single, batch,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s<span data-run-label>驗證</span></button>'
        % icon("check", size=20),
        reset_button(), jump_result_button(), "</div>",
        example_note("範例號碼只用來示範檢查規則，不代表該號碼的登記、歸戶或捐贈受理狀態。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div data-single-out>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="twid-type-l">判定類型</span></div>'
        '<output id="twid-type-out" class="tk-val" aria-labelledby="twid-type-l"></output></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="twid-reason-l">說明</span></div>'
        '<output id="twid-reason" class="tk-val" aria-labelledby="twid-reason-l"></output></div>',
        '<div class="tk-outrow" data-breakdown hidden><div class="tk-lrow"><span class="tk-lbl">統一編號逐位加權拆解</span></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv" data-bd-table><caption class="sr-only">統一編號逐位加權拆解</caption>'
        '<thead><tr><th scope="col">位置</th><th scope="col">數字</th><th scope="col">權重</th><th scope="col">乘積</th><th scope="col">各位相加</th></tr></thead>'
        '<tbody data-bd-rows></tbody><tfoot data-bd-foot></tfoot></table></div>'
        '<div class="tk-notes" data-bd-notes></div></div>',
        '</div>',
        '<div data-batch-out hidden>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="twid-stats-l">批次統計</span>'
        '<button type="button" class="tk-btn" data-csv>匯出 CSV</button></div>'
        '<output id="twid-stats" class="tk-val" aria-labelledby="twid-stats-l" aria-live="polite"></output></div>',
        '<div class="tk-kv-wrap"><table class="tk-kv" data-batch-table><caption class="sr-only">批次驗證結果</caption>'
        '<thead><tr><th scope="col">行號</th><th scope="col">輸入內容</th><th scope="col">判定類型</th><th scope="col">結果</th><th scope="col">說明</th></tr></thead>'
        '<tbody data-batch-rows></tbody></table></div>',
        '<p class="tk-hint" data-csv-note hidden>CSV 為 UTF-8（含 BOM），可用 Excel 直接開啟；以 =、+、-、@ 開頭的內容會加上單引號，避免被當成公式。</p>',
        '</div>',
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>本工具只檢查格式與統一編號檢查碼，不會查詢財政部、電子發票整合服務平台或任何資料庫。'
              '通過不代表統編存在、載具已歸戶或捐贈碼仍受理捐贈。</p>')
    widget = '<div class="tk" data-tool="taxid"><div class="tk-grid">%s%s</div></div>' % (
        input_panel("twid-in-h", "輸入", "", body),
        output_panel("twid-out-h", "驗證結果", "輸入編號或條碼後，判定類型、結果與逐位拆解會顯示在這裡。", result, footer))
    return _taxid_privacy() + widget


def _np_key(fid, label, hint, bytes_need):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="%d" aria-live="polite"></span>'
             % (fid, int(bytes_need)))
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _np_copy(target, sensitive=False):
    extra = ' data-sensitive="1"' if sensitive else ""
    return ('<button type="button" class="tk-btn" data-copy="%s"%s>%s<span data-btn-label>複製</span></button>'
            % (target, extra, icon("copy", size=20)))


def _np_privacy():
    items = [
        "計算都在這個分頁內於本機完成，計算時不會發出網路請求，也不會上傳輸入內容。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
        "本工具僅實作藍新 MPG 幕前支付的 TradeInfo（AES-256-CBC）與 TradeSha（SHA-256）規格，其他藍新產品線請以官方文件為準。",
    ]
    chevron = ('<svg class="np-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="np-privacy">'
            '<p class="np-privacy-warn">請勿輸入正式環境金鑰或真實客戶資料。</p>'
            '<details class="np-privacy-more">'
            '<summary class="np-privacy-line">%s<span>僅於本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def newebmpg_widget():
    fmt_tabs = _fmt_tabs("np", "TradeInfo 參數輸入格式")
    panels = _fmt_panels(
        "np",
        "最外層為物件。藍新 MPG 以 PHP http_build_query 風格組查詢字串（保留欄位順序，不做綠界式排序）。",
        '{"MerchantID":"MS127874575","RespondType":"String","TimeStamp":"1695795410"}',
        "以 <code>key=value&amp;...</code> 組成；每個名稱與值會先 URL Decode 再加密。",
        "MerchantID=MS127874575&RespondType=String&TimeStamp=1695795410")
    dec = ('<div data-dec-only hidden>%s'
           '<div class="tk-field"><label class="tk-lbl" for="np-sha-in">預期的 TradeSha（選填）</label>'
           '<input id="np-sha-in" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="np-sha-in-hint" placeholder="64 碼大寫十六進位">'
           '<p class="tk-hint" id="np-sha-in-hint">留空時只解密並顯示本機重算的 TradeSha，結果標示為「未提供」。</p></div></div>'
           % (textarea("np-hex", "TradeInfo 密文（十六進位）", "藍新回傳或你產生的 TradeInfo Hex 字串。空白與換行會被忽略。",
                       rows=6, placeholder="f79eac33c4f3245d..."), NOFILL))
    body = "".join([
        _np_key("np-key", "HashKey", "藍新 MPG HashKey，必須剛好 32 個 UTF-8 位元組（AES-256）。", 32),
        _np_key("np-iv", "HashIV", "藍新 MPG HashIV，必須剛好 16 個 UTF-8 位元組。", 16),
        '<div class="tk-field" data-enc-only><div class="tk-lbl">交易參數</div>', fmt_tabs, panels, "</div>",
        dec,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>加密並計算 TradeSha</span></button>'
        % (icon("lock", size=20).replace("<svg ", '<svg data-run-icon="enc" ', 1),
           icon("unlock", size=20).replace("<svg ", '<svg data-run-icon="dec" hidden ', 1)),
        example_button("載入官方手冊範例"), reset_button(), jump_result_button(), "</div>",
        example_note("公開範例用測試金鑰，請勿貼入正式環境密鑰。範例取自藍新金流 MPG 技術手冊的公開測試資料"
                     "（HashKey／HashIV 為文件中的測試字串），不是正式商店資料。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow" data-enc-out><div class="tk-lrow"><span class="tk-lbl" id="np-query-l">URL 編碼查詢字串（加密前明文）</span>',
        _np_copy("np-query", sensitive=True), '</div>',
        '<output id="np-query" class="tk-val tk-mono" aria-labelledby="np-query-l"></output></div>',
        '<div class="tk-outrow" data-enc-out><div class="tk-lrow"><span class="tk-lbl" id="np-info-l">TradeInfo（小寫 Hex）</span>',
        _np_copy("np-info", sensitive=True), '</div>',
        '<output id="np-info" class="tk-val tk-mono" aria-labelledby="np-info-l"></output></div>',
        '<div class="tk-outrow" data-sha-out><div class="tk-lrow"><span class="tk-lbl" id="np-sha-l">TradeSha（大寫）</span>',
        _np_copy("np-sha"), '</div>',
        '<output id="np-sha" class="tk-val tk-mono" aria-labelledby="np-sha-l"></output></div>',
        '<div class="tk-outrow" data-dec-out hidden><div class="tk-lrow"><span class="tk-lbl" id="np-plain-l">解密原文</span>',
        _np_copy("np-plain", sensitive=True), '</div>',
        '<output id="np-plain" class="tk-val tk-mono" aria-labelledby="np-plain-l"></output></div>',
        '<div class="tk-outrow" data-dec-table hidden><div class="tk-lrow"><span class="tk-lbl">解析後的參數（已 URL Decode）</span></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv"><thead><tr><th scope="col">名稱</th><th scope="col">值</th></tr></thead>'
        '<tbody data-dec-rows></tbody></table></div></div>',
        '<div class="tk-outrow" data-dec-sha hidden><div class="tk-lrow"><span class="tk-lbl" id="np-dsha-l">本機重算的 TradeSha</span>',
        _np_copy("np-dsha"), '</div>',
        '<output id="np-dsha" class="tk-val tk-mono" aria-labelledby="np-dsha-l"></output>'
        '<p class="tk-hint" data-sha-status></p></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block()])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>AES 解密成功只代表密文與金鑰可對應，不代表資料未被竄改。'
              '請以 TradeSha 驗證完整性，並依藍新通知的 Status、金額與查詢 API 確認交易結果。</p>')
    widget = '<div class="tk" data-tool="newebmpg">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("np-in-h", "輸入", seg("np-mode", "模式", [("enc", "加密"), ("dec", "解密與驗簽")]), body),
        output_panel("np-out-h", "結果", "輸入 HashKey、HashIV 與參數（或 TradeInfo 密文）後執行，TradeInfo、TradeSha 與步驟會顯示在這裡。", result, footer))
    return _np_privacy() + widget


def _mode_tabs30(prefix, label, items):
    btns = "".join(
        '<button type="button" role="tab" id="%s-tab-%s" aria-controls="%s-p-%s" aria-selected="%s" tabindex="%s" data-vmode="%s">%s</button>'
        % (prefix, k, prefix, k, "true" if i == 0 else "false", "0" if i == 0 else "-1", k, esc(t))
        for i, (k, t) in enumerate(items))
    return '<div class="tk-tabs" role="tablist" aria-label="%s" data-vmode-tabs>%s</div>' % (esc(label), btns)


def _eci_key(fid, label, hint):
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="16" aria-live="polite"></span>' % fid)
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">'
            '{eye}<span data-reveal-label>顯示</span></button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(
        id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter, eye=icon("eye", size=20))


def _eci_copy(target, sensitive=False):
    extra = ' data-sensitive="1"' if sensitive else ""
    return ('<button type="button" class="tk-btn" data-copy="%s"%s>%s<span data-btn-label>複製</span></button>'
            % (target, extra, icon("copy", size=20)))


def _eci_privacy():
    items = [
        "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
        "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
        "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
        "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
        "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。",
    ]
    chevron = ('<svg class="eci-privacy-chevron" viewBox="0 0 24 24" width="16" height="16" '
               'aria-hidden="true" focusable="false">'
               '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" '
               'stroke-linecap="round" stroke-linejoin="round"/></svg>')
    return ('<aside class="eci-privacy">'
            '<details class="eci-privacy-more">'
            '<summary class="eci-privacy-line">%s<span>僅在本機運算，不上傳資料</span>%s</summary>'
            '<p>%s</p><ul>%s</ul></details></aside>'
            % (icon("shield", size=20), chevron, esc(PRIVACY_TEXT), "".join("<li>%s</li>" % esc(x) for x in items)))


def ecinv_widget():
    enc = ('<div data-enc-only>%s<div class="tk-row tk-row-tight"><button type="button" class="tk-btn" data-json-format>格式化 JSON</button>'
           '<button type="button" class="tk-btn" data-json-compact>壓縮 JSON</button><span class="tk-hint tk-inline">只有按下時才會改寫輸入框；加密使用輸入框中的原文。</span></div></div>') % textarea(
        "eci-plain", "JSON Data 明文", "要放進 Data 的 JSON 原文。工具會先檢查 JSON 語法，但不會自動排序欄位、改寫數字或調整空白。", rows=9,
        placeholder='{"MerchantID": "2000132", "RelateNumber": "...", "Items": [...]}')
    dec = '<div data-dec-only hidden>%s</div>' % textarea(
        "eci-data", "Data 密文（Base64）", "綠界回應或你送出的 Data 欄位值（標準 Base64）。空白與換行會被忽略。", rows=6, placeholder="Base64 字串")
    case = ('<fieldset class="tk-field tk-case" data-enc-only><legend class="tk-lbl">步驟 ① URL Encode 百分比編碼的英文字母</legend>'
            '<div class="tk-seg" role="radiogroup" aria-label="百分比編碼大小寫">'
            '<label class="tk-seg-o"><input type="radio" name="eci-case" value="upper" checked><span>大寫（%7B）</span></label>'
            '<label class="tk-seg-o"><input type="radio" name="eci-case" value="lower"><span>小寫（%7b）</span></label></div>'
            '<p class="tk-hint">綠界官方文件兩種大小寫都提供了測試向量，密文不同但解密後的 JSON 相同。這個選項只改變 %XX 中的十六進位字母。</p></fieldset>')
    body = "".join([
        _eci_key("eci-key", "HashKey", "綠界電子發票的 HashKey，必須剛好 16 個 ASCII 字元（AES-128 金鑰）。"),
        _eci_key("eci-iv", "HashIV", "綠界電子發票的 HashIV，必須剛好 16 個 ASCII 字元（CBC 初始向量）。"),
        enc, dec, case,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run>%s%s<span data-run-label>加密</span></button>'
        % (icon("lock", size=20).replace("<svg ", '<svg data-run-icon="enc" ', 1),
           icon("unlock", size=20).replace("<svg ", '<svg data-run-icon="dec" hidden ', 1)),
        example_button("載入公開測試範例"), reset_button(), jump_result_button(), "</div>",
        example_note("公開測試用金鑰，請勿貼入正式環境密鑰。範例使用綠界「參數加密方式說明」文件公開的 B2C 電子發票測試 HashKey／HashIV，"
                     "JSON 內容為示範用的開立發票資料（含中文品名與特殊符號），不是真實交易資料。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow" data-step1-out hidden><div class="tk-lrow"><span class="tk-lbl" id="eci-s1-l">步驟 ① URL Encode 結果</span>',
        _eci_copy("eci-s1", sensitive=True), '</div>',
        '<output id="eci-s1" class="tk-val tk-mono" aria-labelledby="eci-s1-l"></output></div>',
        '<div class="tk-outrow" data-step2-out hidden><div class="tk-lrow"><span class="tk-lbl" id="eci-s2-l">步驟 ② Data（AES-128-CBC-PKCS7 ＋ Base64）</span>',
        _eci_copy("eci-s2", sensitive=True), '</div>',
        '<output id="eci-s2" class="tk-val tk-mono" aria-labelledby="eci-s2-l"></output></div>',
        '<div class="tk-outrow" data-dec-pretty hidden><div class="tk-lrow"><span class="tk-lbl" id="eci-pretty-l">解密還原的 JSON（格式化）</span>',
        _eci_copy("eci-pretty", sensitive=True), '</div>',
        '<pre id="eci-pretty" class="tk-pre" tabindex="0" role="region" aria-labelledby="eci-pretty-l"></pre></div>',
        '<div class="tk-outrow" data-dec-raw hidden><div class="tk-lrow"><span class="tk-lbl" id="eci-raw-l">URL Decode 後的原始文字</span>',
        _eci_copy("eci-raw", sensitive=True), '</div>',
        '<pre id="eci-raw" class="tk-pre" tabindex="0" role="region" aria-labelledby="eci-raw-l"></pre></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        steps_block(sensitive=False)])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>AES-CBC 只提供加密，不提供完整性驗證。能成功解密，不代表資料沒有被竄改，也不代表來自綠界；'
              '請搭配 HTTPS、回應中的 TransCode／RtnCode 與查詢 API 確認結果。</p>')
    widget = '<div class="tk" data-tool="ecinv">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("eci-in-h", "輸入", seg("eci-mode", "模式", [("enc", "加密"), ("dec", "解密")]), body),
        output_panel("eci-out-h", "結果", "輸入 HashKey、HashIV 與 JSON 明文（或 Data 密文）後執行，步驟 ①、步驟 ② 與解密結果會顯示在這裡。", result, footer))
    return _eci_privacy() + widget


def _vat_num(fid, label, hint, ph=""):
    return ('<div class="tk-field"><label class="tk-lbl" for="%s">%s</label>'
            '<input id="%s" class="tk-input tk-mono" type="text" inputmode="decimal" %s aria-describedby="%s-hint" placeholder="%s">'
            '<p class="tk-hint" id="%s-hint">%s</p></div>') % (fid, esc(label), fid, NOFILL, fid, esc(ph), fid, hint)


def vat_widget():
    single = (
        '<div class="tk-tabp" role="tabpanel" id="vat-p-single" aria-labelledby="vat-tab-single" data-vpanel="single">'
        + seg("vat-single-mode", "換算方向", [("untaxed", "未稅 → 含稅"), ("taxed", "含稅 → 未稅")])
        + _vat_num("vat-amount", "金額（新台幣元）", "可含千分位逗號，最多兩位小數。", "例如 1000")
        + "</div>")
    allow = (
        '<div class="tk-tabp" role="tabpanel" id="vat-p-allow" aria-labelledby="vat-tab-allow" data-vpanel="allow" hidden>'
        + seg("vat-allow-mode", "折讓金額基準", [("taxed", "含稅折讓金額"), ("untaxed", "未稅折讓金額")])
        + _vat_num("vat-allow", "折讓金額（新台幣元）", "輸入退貨或折讓金額後試算未稅金額與 5% 稅額。", "例如 525")
        + "</div>")
    order = (
        '<div class="tk-tabp" role="tabpanel" id="vat-p-order" aria-labelledby="vat-tab-order" data-vpanel="order" hidden>'
        + seg("vat-order-mode", "品項單價的預設基準", [("untaxed", "未稅"), ("taxed", "含稅")])
        + '<div class="tk-kv-wrap"><table class="tk-kv" data-vat-table><caption class="sr-only">品項明細</caption>'
        '<thead><tr><th scope="col">品名</th><th scope="col">數量</th><th scope="col">單價</th><th scope="col">基準</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
        '<tbody data-vat-rows></tbody></table></div>'
        '<div class="tk-row tk-row-tight"><button type="button" class="tk-btn" data-vat-add>新增品項</button>'
        '<span class="tk-hint tk-inline">空白列會略過；數量空白視為 1。每列可個別選擇含稅或未稅。</span></div>'
        + _vat_num("vat-discount", "整單折扣金額（選填）", "依各品項金額比例分攤；尾差依下方設定歸屬。折扣一律依品項預設基準，即使各列改選含稅或未稅也一樣。", "例如 100")
        + '<div class="tk-field"><label class="tk-lbl" for="vat-remainder">折扣分攤尾差歸屬</label>'
        '<select id="vat-remainder" class="tk-input"><option value="last">最後一筆品項</option><option value="largest">金額最大的品項</option></select></div>'
        "</div>")
    samples = "".join([
        '<div class="tk-row tk-samples" role="group" aria-label="單筆範例" data-vsamples="single">'
        '<button type="button" class="tk-btn tk-btn-sm" data-single-sample="untaxed:1000">未稅 1,000</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-single-sample="untaxed:10">未稅 10（0.5 進位）</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-single-sample="taxed:1050">含稅 1,050</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-single-sample="taxed:100">含稅 100</button>'
        "</div>",
        '<div class="tk-row tk-samples" role="group" aria-label="折讓範例" data-vsamples="allow" hidden>'
        '<button type="button" class="tk-btn tk-btn-sm" data-allow-sample="taxed:525">含稅折讓 525</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-allow-sample="untaxed:500">未稅折讓 500</button>'
        "</div>",
        '<div class="tk-row tk-samples" role="group" aria-label="多品項範例" data-vsamples="order" hidden>'
        '<button type="button" class="tk-btn tk-btn-sm" data-order-sample="diff">含 1 元尾差＋整單折扣範例</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-order-sample="basic">一般多品項範例</button>'
        '<button type="button" class="tk-btn tk-btn-sm" data-order-sample="mixed">含稅／未稅混合範例</button>'
        "</div>",
    ])
    body = "".join([
        _mode_tabs30("vat", "試算模式", [("single", "含稅換算"), ("allow", "折讓試算"), ("order", "多品項")]),
        single, allow, order,
        '<div class="tk-actions vat-actions"><button type="button" class="btn btn-primary" data-run>',
        icon("calculator", size=20),
        '<span data-run-label>試算</span></button>',
        reset_button(), jump_result_button(), "</div>",
        samples,
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="vat-kpis" data-vat-simple>',
        '<div class="vat-kpi vat-kpi-taxed"><span class="vat-kpi-l" id="vat-g-l">含稅金額</span>'
        '<output id="vat-g" class="vat-kpi-n" aria-labelledby="vat-g-l"></output></div>',
        '<div class="vat-kpi"><span class="vat-kpi-l" id="vat-u-l">未稅金額</span>'
        '<output id="vat-u" class="vat-kpi-n vat-kpi-n-sm" aria-labelledby="vat-u-l"></output></div>',
        '<div class="vat-kpi"><span class="vat-kpi-l" id="vat-t-l">營業稅 5%</span>'
        '<output id="vat-t" class="vat-kpi-n vat-kpi-n-sm" aria-labelledby="vat-t-l"></output></div>',
        "</div>",
        '<div data-vat-order-out hidden>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl">品項明細與分攤結果</span>'
        '<button type="button" class="tk-btn" data-csv>匯出 CSV</button></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv" data-vat-result><caption class="sr-only">品項明細與分攤結果</caption>'
        '<thead><tr><th scope="col">項次</th><th scope="col">品名</th><th scope="col">金額（折扣基準）</th><th scope="col">分攤折扣（折扣基準）</th><th scope="col">折扣後（折扣基準）</th>'
        '<th scope="col">未稅</th><th scope="col">稅額</th><th scope="col">含稅</th></tr></thead>'
        '<tbody data-vat-out-rows></tbody><tfoot data-vat-out-foot></tfoot></table></div>'
        '<p class="tk-hint">CSV 為 UTF-8（含 BOM），可用 Excel 直接開啟；以 =、+、-、@ 開頭的內容會加上單引號，避免被當成公式。</p></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="vat-cmp-l">逐筆四捨五入加總 vs 總額回推</span></div>'
        '<div class="tk-kv-wrap"><table class="tk-kv" data-vat-cmp><caption class="sr-only">尾差比較</caption>'
        '<thead><tr><th scope="col">計算方式</th><th scope="col">未稅金額</th><th scope="col">稅額</th><th scope="col">含稅金額</th></tr></thead>'
        '<tbody data-vat-cmp-rows></tbody></table></div>'
        '<div class="tk-verdict" data-vat-diff role="status"></div>'
        '<p class="tk-hint" data-vat-rem></p></div>',
        "</div>",
        '<div class="tk-notes" data-notes hidden></div>'])
    footer = ('<details class="vat-notes"><summary>進位與申報說明'
              '<svg class="vat-notes-chevron" viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false">'
              '<path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
              '</summary>'
              '<p>本工具依一般 5% 營業稅與四捨五入到整數元的方式試算，僅供開發與對帳參考。'
              '實際申報、發票記載方式與進位規則，請以財政部規定、會計師意見與你使用的加值中心規格為準。</p></details>')
    privacy = '<p class="vat-privacy">%s<span>僅在本機計算</span></p>' % icon("shield", size=18)
    widget = '<div class="tk" data-tool="vat">%s<div class="tk-grid">%s%s</div></div>' % (
        privacy,
        input_panel("vat-in-h", "輸入", "", body),
        output_panel("vat-out-h", "試算結果", "輸入金額後，含稅金額、未稅金額與稅額會顯示在這裡。", result, footer))
    return widget
