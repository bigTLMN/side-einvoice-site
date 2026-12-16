# -*- coding: utf-8 -*-
"""兩個 Phase 5A 工具的互動區塊（用 sitekit.toolkit 的共用元件組成）。"""
from sitekit.toolkit import (NOFILL, copy_button, example_button, example_note, input_panel, key_input, messages,
                             nocrypto, output_panel, privacy_notice, reset_button, seg, steps_block, textarea)


def cmv_widget():
    fmt_tabs = ('<div class="tk-tabs" role="tablist" aria-label="交易參數輸入格式">'
                '<button type="button" role="tab" id="cmv-tab-json" aria-controls="cmv-p-json" aria-selected="true" data-fmt="json">JSON</button>'
                '<button type="button" role="tab" id="cmv-tab-table" aria-controls="cmv-p-table" aria-selected="false" tabindex="-1" data-fmt="table">Key / Value 表格</button>'
                '<button type="button" role="tab" id="cmv-tab-form" aria-controls="cmv-p-form" aria-selected="false" tabindex="-1" data-fmt="form">表單字串</button></div>')
    p_json = '<div class="tk-tabp" role="tabpanel" id="cmv-p-json" aria-labelledby="cmv-tab-json">%s</div>' % textarea(
        "cmv-json", "JSON 交易參數", "最外層為物件，每個鍵是一個參數。值請用字串（例如 \"TotalAmount\": \"30000\"），數值會依原文計算並提出警告。",
        rows=9, placeholder='{"MerchantID": "...", "MerchantTradeNo": "..."}', hidden_label=True)
    p_table = ('<div class="tk-tabp" role="tabpanel" id="cmv-p-table" aria-labelledby="cmv-tab-table" hidden>'
               '<div class="tk-kv-wrap"><table class="tk-kv"><caption class="sr-only">Key / Value 交易參數</caption><thead><tr><th scope="col">參數名稱</th><th scope="col">值</th><th scope="col"><span class="sr-only">刪除</span></th></tr></thead>'
               '<tbody data-rows></tbody></table></div>'
               '<div class="tk-row"><button type="button" class="tk-btn" data-add-row>新增一列</button></div>'
               '<p class="tk-hint">值會原樣計算，不會刪除空白；名稱與值都空白的列會略過。</p></div>')
    p_form = '<div class="tk-tabp" role="tabpanel" id="cmv-p-form" aria-labelledby="cmv-tab-form" hidden>%s</div>' % textarea(
        "cmv-form", "application/x-www-form-urlencoded 表單字串",
        "例如綠界 POST 到 ReturnURL 的原始內容：<code>MerchantID=...&amp;RtnCode=1&amp;...</code>。每個名稱與值會先 URL Decode（+ 視為空白）再計算。",
        rows=7, placeholder="MerchantID=...&MerchantTradeNo=...&TotalAmount=...", hidden_label=True)
    verify = ('<div class="tk-field" data-verify-only hidden><label class="tk-lbl" for="cmv-supplied">待驗證的 CheckMacValue</label>'
              '<input id="cmv-supplied" class="tk-input tk-mono" type="text" data-sensitive-input %s aria-describedby="cmv-supplied-hint">'
              '<p class="tk-hint" id="cmv-supplied-hint">留空時，若交易參數裡有 CheckMacValue，會使用那個值比對。</p></div>') % NOFILL
    body = ("".join([
        key_input("cmv-key", "HashKey", "全方位金流的 HashKey。預設遮蔽，請優先使用測試環境金鑰。"),
        key_input("cmv-iv", "HashIV", "全方位金流的 HashIV。"),
        '<div class="tk-field"><div class="tk-lbl" id="cmv-fmt-l">交易參數</div>', fmt_tabs, p_json, p_table, p_form, "</div>",
        verify,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run><span data-run-label>計算 CheckMacValue</span></button>',
        example_button(), reset_button(), "</div>",
        example_note("綠界「檢查碼機制說明」文件中的全方位金流範例（特店編號 3002607，HashKey／HashIV 為官方公開的測試金鑰），不是正式商店資料。"),
        messages()]))
    result = ("".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-outrow"><div class="tk-lrow"><span class="tk-lbl" id="cmv-result-l">CheckMacValue（本機計算）</span>', copy_button("cmv-result"), '</div>',
        '<output id="cmv-result" class="tk-val tk-mono" aria-labelledby="cmv-result-l"></output></div>',
        '<div class="tk-outrow" data-verify-out hidden><div class="tk-lrow"><span class="tk-lbl" id="cmv-sup-l">待驗證的值</span></div>',
        '<output id="cmv-supplied-out" class="tk-val tk-mono" aria-labelledby="cmv-sup-l"></output></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        '<div class="tk-hints" data-hints hidden><p class="tk-sub">常見的不一致原因（本工具只能比對結果，無法從檢查碼反推是哪一項）</p><ul>',
        '<li>計算時漏算或多算參數，或計算後又修改了參數值（例如金額、商品名稱）。</li>',
        '<li>把 CheckMacValue 本身也放進計算。</li>',
        '<li>參數名稱沒有依字母順序（不分大小寫）排序。</li>',
        '<li>URL Encode 規則不同：空白要變成 +，且 - _ . ! * ( ) 不編碼（.NET 編碼規則）。</li>',
        '<li>雜湊前沒有轉小寫，或雜湊後沒有轉大寫。</li>',
        '<li>HashKey／HashIV 與環境不符（測試金鑰對正式環境，或用了其他特店的金鑰）。</li>',
        '<li>驗證綠界通知時只挑部分參數計算；應以收到的完整參數（CheckMacValue 除外）重新計算。</li></ul></div>',
        steps_block()]))
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>檢查碼一致，只代表這組參數與金鑰算出的檢查碼相同。它不代表付款成功，也沒有驗證訂單狀態、交易金額或資料來源；'
              '請另外確認 RtnCode、比對訂單金額，並可用查詢訂單 API 再次確認。</p>')
    widget = '<div class="tk" data-tool="cmv">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("cmv-in-h", "輸入", seg("cmv-mode", "模式", [("calc", "計算"), ("verify", "驗證")]), body),
        output_panel("cmv-out-h", "結果", "輸入金鑰與交易參數後按「計算」，CheckMacValue 與每一步的中間結果會顯示在這裡。", result, footer))
    return privacy_notice() + widget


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
        key_input("aes-key", "HashKey", "電子發票的 HashKey，必須剛好 16 個位元組（AES-128 金鑰）。", bytes_meter=True),
        key_input("aes-iv", "HashIV", "電子發票的 HashIV，必須剛好 16 個位元組（CBC 初始向量）。", bytes_meter=True),
        enc, dec, case,
        '<div class="tk-actions"><button type="button" class="btn btn-primary" data-run><span data-run-label>加密</span></button>',
        example_button(), reset_button(), "</div>",
        example_note("綠界「參數加密方式說明」文件中的 B2C 電子發票範例（特店編號 2000132，HashKey／HashIV 為官方公開的測試金鑰），與金流的測試金鑰不同，不是正式商店資料。"),
        messages()])
    result = "".join([
        '<div class="tk-verdict" data-verdict hidden role="status"></div>',
        '<div class="tk-notes" data-notes hidden></div>',
        '<ol class="tk-steps" data-steps></ol>'])
    footer = ('<p class="tk-disclaimer"><strong>注意：</strong>AES-CBC 只提供加密，不提供完整性驗證。能成功解密，不代表資料沒有被竄改，也不代表來自綠界；'
              '請搭配 HTTPS、回應中的 RtnCode 與後續查詢 API 確認結果。</p>')
    widget = '<div class="tk" data-tool="aes">%s<div class="tk-grid">%s%s</div></div>' % (
        nocrypto(),
        input_panel("aes-in-h", "輸入", seg("aes-mode", "模式", [("enc", "加密"), ("dec", "解密")]), body),
        output_panel("aes-out-h", "結果", "輸入 HashKey、HashIV 與 JSON 明文（或密文）後執行，結果與中間值會顯示在這裡。", result, footer))
    return privacy_notice() + widget
