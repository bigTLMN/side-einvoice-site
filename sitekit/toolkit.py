# -*- coding: utf-8 -*-
"""開發工具共用元件（建置期產生 HTML；互動由 static/tool-ui.js 依 data-* 屬性掛上）。

元件：Tool Layout、Input Panel、Output Panel、Key Input、Copy Button、Reset Button、
Load Test Example、Validation Message、Step-by-step Calculation、Privacy Notice、
Related Articles、Official Documentation Links。
所有使用者輸入都只在瀏覽器端處理，這裡產生的是靜態外殼與說明文字。
"""
import html

PRIVACY_TEXT = "本工具供 API 開發與測試使用，請優先使用測試環境金鑰及虛構交易資料。運算於瀏覽器本機完成，工具不會上傳或持久化保存您的輸入內容。"

# 降低瀏覽器與密碼管理工具自動填入、拼字檢查上傳的屬性
NOFILL = ('autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" '
          'data-1p-ignore="true" data-lpignore="true" data-bwignore="true" data-form-type="other"')


def esc(s):
    return html.escape(s, quote=True)


def key_input(fid, label, hint, bytes_meter=False, bytes_need=16):
    """Key Input：預設空白、遮蔽，使用者可切換顯示。bytes_meter 時以 data-keyneed 標示預期位元組長度。"""
    meter = ('<span class="tk-meter" data-keymeter="%s" data-keyneed="%d" aria-live="polite"></span>'
             % (fid, int(bytes_need))) if bytes_meter else ""
    return ('<div class="tk-field tk-key"><div class="tk-lrow"><label class="tk-lbl" for="{id}">{label}</label>{meter}</div>'
            '<div class="tk-key-row"><input id="{id}" class="tk-input tk-mono" type="password" data-sensitive-input {nofill} aria-describedby="{id}-hint">'
            '<button type="button" class="tk-btn tk-reveal" data-reveal="{id}" aria-pressed="false" aria-controls="{id}" aria-label="顯示 {label}">顯示</button></div>'
            '<p class="tk-hint" id="{id}-hint">{hint}</p></div>').format(id=fid, label=esc(label), hint=hint, nofill=NOFILL, meter=meter)


def textarea(fid, label, hint, rows=8, placeholder="", hidden_label=False):
    lab = '<label class="tk-lbl%s" for="%s">%s</label>' % (" sr-only" if hidden_label else "", fid, esc(label))
    return ('%s<textarea id="%s" class="tk-input tk-mono tk-ta" rows="%d" data-sensitive-input %s aria-describedby="%s-hint" placeholder="%s"></textarea>'
            '<p class="tk-hint" id="%s-hint">%s</p>') % (lab, fid, rows, NOFILL, fid, esc(placeholder), fid, hint)


def copy_button(target, label="複製", sensitive=False, extra=""):
    """Copy Button：sensitive=True 時複製後顯示剪貼簿警告。"""
    return '<button type="button" class="tk-btn" data-copy="%s"%s%s>%s</button>' % (
        target, ' data-sensitive="1"' if sensitive else "", extra, esc(label))


def reset_button():
    return '<button type="button" class="btn btn-ghost btn-sm" data-reset>清除全部</button>'


def example_button(label="載入官方測試範例"):
    return '<button type="button" class="btn btn-ghost btn-sm" data-example>%s</button>' % esc(label)


def jump_result_button(label="查看結果"):
    """窄螢幕成功運算後顯示：聚焦結果面板標題，不在運算當下強制捲動。"""
    return ('<button type="button" class="tk-btn tk-jump" data-jump-result hidden>%s</button>' % esc(label))


def example_note(text):
    """Load Test Example 的標示：載入後顯示「公開測試資料」說明。"""
    return '<p class="tk-example" data-example-note hidden><span class="tk-tag">公開測試資料</span>%s</p>' % text


def messages():
    """Validation Message：錯誤用 role=alert，警告用 polite live region。"""
    return ('<div class="tk-msgs tk-errs" data-errors role="alert" aria-atomic="true"></div>'
            '<div class="tk-msgs tk-warns" data-warnings aria-live="polite"></div>')


def seg(name, label, options):
    items = "".join('<label class="tk-seg-o"><input type="radio" name="%s" value="%s"%s><span>%s</span></label>' % (
        name, v, " checked" if i == 0 else "", esc(t)) for i, (v, t) in enumerate(options))
    return '<div class="tk-seg" role="radiogroup" aria-label="%s">%s</div>' % (esc(label), items)


def input_panel(pid, title, head_extra, body):
    return ('<section class="tk-panel tk-in" aria-labelledby="%s"><div class="tk-panel-hd"><h2 class="tk-panel-t" id="%s">%s</h2>%s</div>%s</section>') % (
        pid, pid, esc(title), head_extra, body)


def output_panel(pid, title, empty_text, body, footer=""):
    return ('<section class="tk-panel tk-out" aria-labelledby="%s" data-out-panel>'
            '<div class="tk-panel-hd"><h2 class="tk-panel-t" id="%s" data-result-heading tabindex="-1">%s</h2></div>'
            '<p class="tk-empty" data-empty>%s</p><div class="tk-result" data-result hidden>%s</div>%s</section>') % (
        pid, pid, esc(title), empty_text, body, footer)


def steps_block(title="逐步計算", sensitive=True):
    """Step-by-step Calculation：含金鑰的步驟預設遮蔽；整體以 details 收合，新結果預設收合。"""
    reveal = ('<button type="button" class="tk-btn" data-reveal-steps aria-expanded="false">顯示含金鑰的中間結果</button>' if sensitive else "")
    confirm = ('<div class="tk-confirm" data-confirm hidden role="group" aria-labelledby="tk-confirm-t"><p id="tk-confirm-t">下列中間結果含有 HashKey 與 HashIV。請確認螢幕周圍沒有其他人，也不要截圖或貼到公開的地方。</p>'
               '<div class="tk-row"><button type="button" class="btn btn-primary btn-sm" data-confirm-yes>我了解，顯示</button><button type="button" class="btn btn-ghost btn-sm" data-confirm-no>取消</button></div></div>') if sensitive else ""
    return ('<details class="tk-steps-wrap" data-steps-wrap>'
            '<summary class="tk-steps-sum"><span class="tk-sub">%s</span><span class="tk-steps-hint">點擊展開中間步驟</span></summary>'
            '<div class="tk-steps-hd">%s</div>%s<ol class="tk-steps" data-steps></ol></details>') % (
        esc(title), reveal, confirm)


def nocrypto(title=None, body=None, error=True):
    title = title or "無法使用此工具"
    body = body or "這個瀏覽器沒有提供 Web Crypto API（SubtleCrypto），或頁面不是透過 HTTPS 開啟，因此無法在本機計算。請改用新版的 Chrome、Edge、Firefox 或 Safari，並以 https 開啟本頁。本工具不會改用伺服器計算。"
    cls = "callout callout-error tk-nocrypto" if error else "callout callout-warning tk-nocrypto"
    return ('<div class="%s" data-nocrypto hidden role="alert"><div class="callout-bd"><p class="callout-t">%s</p>'
            '<p>%s</p></div></div>') % (cls, title, body)


def noscript():
    return '<noscript><p class="callout callout-warning tk-noscript">此工具需要啟用 JavaScript 才能在瀏覽器本機計算；下方的說明文字不需要 JavaScript 也能閱讀。</p></noscript>'


def privacy_notice(extra_items=(), compute_note=None):
    """Privacy Notice：固定聲明＋實際做法清單。"""
    items = [compute_note or "所有計算都在這個分頁內以瀏覽器內建的 Web Crypto API 執行，計算時不會發出網路請求。",
             "不使用 Cookie、localStorage、sessionStorage、IndexedDB 保存金鑰或交易內容；離開、重新整理或按上一頁返回時會清空欄位。",
             "金鑰欄位預設遮蔽並關閉自動填入與拼字檢查；含金鑰的中間結果需要再次確認才會顯示。",
             "「清除全部」會清空欄位與結果，並釋放本頁程式持有的資料參照；瀏覽器記憶體何時回收由瀏覽器決定，無法保證立即抹除。",
             "請勿輸入正式環境金鑰或真實客戶資料；複製到剪貼簿的內容不在本工具控制範圍內，用完請自行清除。"] + list(extra_items)
    return ('<aside class="tk-privacy" aria-labelledby="tk-privacy-h"><p class="tk-privacy-h" id="tk-privacy-h">資料隱私</p><p class="tk-privacy-lead">%s</p>'
            '<details class="tk-privacy-more"><summary>本工具如何處理你的輸入</summary><ul>%s</ul></details></aside>') % (
        PRIVACY_TEXT, "".join("<li>%s</li>" % esc(x) for x in items))


def related_articles(arts, aurl, heading="相關技術教學", hid="tk-rel-h"):
    """Related Articles：arts 為文章 dict 清單。"""
    if not arts:
        return ""
    li = "".join('<li><a href="%s"><span class="tk-rel-t">%s</span><span class="tk-rel-d">%s</span></a></li>' % (
        aurl(a), esc(a["title"]), esc(a["description"])) for a in arts)
    return '<section class="tk-related" aria-labelledby="%s"><h2 class="tk-h2" id="%s">%s</h2><ul class="tk-rel-list">%s</ul></section>' % (hid, hid, esc(heading), li)


def official_docs(docs, heading="官方技術文件", hid="tk-docs-h"):
    """Official Documentation Links：docs 為 (標題, 網址, 說明) 清單。"""
    li = "".join('<li><a href="%s" target="_blank" rel="noopener noreferrer">%s</a><span class="tk-doc-u">%s</span>%s</li>' % (
        esc(u), esc(t), esc(u.replace("https://", "")), ('<span class="tk-doc-d">%s</span>' % esc(d)) if d else "") for t, u, d in docs)
    return '<section class="tk-docs" aria-labelledby="%s"><h2 class="tk-h2" id="%s">%s</h2><ul class="tk-doc-list">%s</ul></section>' % (hid, hid, esc(heading), li)


def tool_layout(crumbs_html, title, lead, chips, widget, docs_html, aside_html="", compact=False, page_class=""):
    """Tool Layout：麵包屑、精簡標題、隱私聲明、輸入／輸出雙欄、說明文件。不放大型 Hero。"""
    chip = "".join('<span class="chip">%s</span>' % esc(c) for c in chips)
    wrap_cls = "wrap tk-page" + ((" " + page_class) if page_class else "")
    if compact:
        lead_html = ('<p class="tk-lead">%s</p>' % lead) if lead else ""
        chip_html = ('<div class="tk-chips">%s</div>' % chip) if chips else ""
        header = '<header class="tk-hd"><h1>%s</h1>%s%s</header>' % (esc(title), lead_html, chip_html)
    else:
        header = ('<header class="tk-hd"><h1>%s</h1><p class="tk-lead">%s</p><div class="tk-chips">%s</div></header>'
                  % (esc(title), lead, chip))
    return ('<div class="%s"><nav class="crumbs" aria-label="麵包屑"><ol>%s</ol></nav>'
            '%s%s%s<div class="tk-docwrap"><div class="tk-doc content">%s</div>%s</div></div>') % (
        wrap_cls, crumbs_html, header, noscript(), widget, docs_html, aside_html)
