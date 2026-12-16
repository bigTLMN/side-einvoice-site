# -*- coding: utf-8 -*-
"""技術插圖系統（Phase 2）：依主題配色、具實際技術意義的 SVG 封面。

每張插圖共用同一套語言：640x320 畫布、12px 圓角面板、1.5px 中性線條、2px 主題色線條、
柔和投影與淡格線。顏色全部由 CSS 變數控制（.cv-<tone>），淺色／深色模式各有一組色值，
主品牌色仍是翡翠綠，主題色只用在插圖。

motif → tone：invoice/guide → einv（翡翠綠）、card → pay（科技藍）、truck → logi（低飽和紫）、
hash/lock → sec（琥珀）、webhook → hook（青）、faq → dbg（珊瑚紅）。
"""
import random
import zlib

LABEL = {
    "invoice": "E-INVOICE", "card": "PAYMENT", "hash": "SIGNATURE", "lock": "ENCRYPTION",
    "webhook": "WEBHOOK", "invapi": "E-INVOICE API", "faq": "TROUBLESHOOT", "truck": "LOGISTICS", "guide": "GUIDE",
}
TONE = {"invoice": "einv", "invapi": "einv", "guide": "einv", "card": "pay", "truck": "logi", "hash": "sec", "lock": "sec",
        "webhook": "hook", "faq": "dbg"}
TOPIC_MOTIF = {"einvoice": "invoice", "payment": "card", "logistics": "truck", "security": "hash",
               "webhook": "webhook", "debug": "faq"}


def tone_of(motif):
    return TONE.get(motif, "einv")


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def panel(x, y, w, h, r=12, extra=""):
    """投影 + 面板：所有插圖共用的表面。"""
    return ('<rect class="cv-sh" x="%d" y="%d" width="%d" height="%d" rx="%d"/>'
            '<rect class="cv-pn" x="%d" y="%d" width="%d" height="%d" rx="%d"%s/>') % (x, y + 6, w, h, r, x, y, w, h, r, extra)


def t(x, y, s, cls="cv-t", size=12, weight=None, anchor=None):
    a = ' font-size="%s"' % size
    if weight:
        a += ' font-weight="%s"' % weight
    if anchor:
        a += ' text-anchor="%s"' % anchor
    return '<text class="%s" x="%s" y="%s"%s>%s</text>' % (cls, x, y, a, _esc(s))


def bar(x, y, w, h=6, cls="cv-bar"):
    return '<rect class="%s" x="%d" y="%d" width="%d" height="%d" rx="%g"/>' % (cls, x, y, w, h, h / 2.0)


def check(cx, cy, r=9, cls="cv-af"):
    return ('<circle class="%s" cx="%s" cy="%s" r="%s"/><path class="cv-ck" d="m%s %s %s %s %s -%s"/>' % (
        cls, cx, cy, r, cx - r * .42, cy, r * .3, r * .3, r * .55, r * .6))


def arrow(x1, y, x2, dashed=True, cls="cv-a"):
    d = ' stroke-dasharray="5 7"' if dashed else ""
    return ('<path class="%s" d="M%d %dH%d"%s/><path class="%s" d="m%d %d 9 8-9 8"/>' % (
        cls, x1, y, x2 - 4, d, cls, x2 - 10, y - 8))


def dots(points, cls="cv-af"):
    return "".join('<circle class="%s" cx="%s" cy="%s" r="%s" opacity="%s"/>' % (cls, x, y, r, o) for x, y, r, o in points)


def qr(x, y, seed, cell=5, n=11):
    """簡化 QR：三個定位角 + 決定性隨機資料點，用單一 path 輸出。"""
    rnd = random.Random(seed)
    d = []
    for i in range(n):
        for j in range(n):
            corner = (i < 3 and j < 3) or (i < 3 and j >= n - 3) or (i >= n - 3 and j < 3)
            if corner:
                continue
            if rnd.random() < .48:
                d.append("M%d %dh%dv%dh-%dz" % (x + j * cell, y + i * cell, cell, cell, cell))
    fin = ""
    for (fi, fj) in ((0, 0), (0, n - 3), (n - 3, 0)):
        fx, fy = x + fj * cell, y + fi * cell
        fin += '<rect class="cv-qrf" x="%g" y="%g" width="%d" height="%d" rx="1.5"/><rect class="cv-ink" x="%g" y="%g" width="%d" height="%d"/>' % (
            fx + .75, fy + .75, cell * 3 - 1.5, cell * 3 - 1.5, fx + cell, fy + cell, cell, cell)
    return '<path class="cv-ink" d="%s"/>%s' % ("".join(d), fin)


def barcode(x, y, w, h, seed):
    rnd = random.Random(seed)
    d, cx = [], x
    while cx < x + w - 3:
        bw = rnd.choice((1, 1, 2, 3))
        d.append("M%d %dh%dv%dh-%dz" % (cx, y, bw, h, bw))
        cx += bw + rnd.choice((1, 2, 2, 3))
    return '<path class="cv-ink" d="%s"/>' % "".join(d)


def _chip(x, y, w, label, h=22):
    """獨立的狀態標籤（彼此不連線）。"""
    return ('<rect class="cv-sub" x="%g" y="%g" width="%g" height="%g" rx="%g"/>' % (x, y, w, h, h / 2.0) +
            t(x + w / 2.0, y + h / 2.0 + 4, label, "cv-tk cv-zh", 11, 600, "middle"))


def _motif(m, h):
    if m == "invoice":
        # 電子發票證明聯（示意）：期別、字軌號碼、一維條碼、左右兩個 QR Code；條碼與 QR 為裝飾用示意。
        return (panel(104, 34, 206, 256) +
                '<path class="cv-as" d="M116 34h182a12 12 0 0 1 12 12v26H104V46a12 12 0 0 1 12-12z"/>' +
                t(207, 60, "電子發票證明聯", "cv-ta cv-zh", 13, 700, "middle") +
                t(207, 94, "115年11-12月", "cv-tk cv-zh", 12, 600, "middle") +
                t(207, 120, "AB-12345678", "cv-tk", 17, 700, "middle") +
                barcode(122, 134, 170, 24, h) +
                qr(122, 172, h + 1) + qr(234, 172, h + 2) +
                t(207, 246, "條碼／QR 為示意", "cv-t cv-zh", 9, None, "middle") +
                bar(150, 258, 114, 5) + bar(168, 270, 78, 5) +
                arrow(322, 150, 378) + dots([(338, 150, 3, .5), (352, 150, 3, .85)]) +
                panel(386, 60, 190, 80) +
                t(404, 86, "手機條碼載具", "cv-t cv-zh", 11) +
                t(404, 118, "/AB1+C.D", "cv-tk", 20, 700) +
                '<rect class="cv-as" x="526" y="74" width="34" height="20" rx="6"/>' + t(543, 88, "B2C", "cv-ta", 10, 700, "middle") +
                # 三種狀態各自獨立列出（不用流程線串接），不暗示固定順序
                panel(386, 156, 190, 116) +
                t(402, 176, "狀態示意", "cv-t cv-zh", 10, 600) +
                '<rect class="cv-as" x="402" y="186" width="50" height="22" rx="11"/>' + t(427, 201, "已開立", "cv-ta cv-zh", 11, 700, "middle") +
                _chip(402, 216, 62, "已上傳") + _chip(470, 216, 90, "已歸戶載具"))
    if m == "invapi":
        req = [("POST", " /issue", "cv-ta"), ("Content-Type", ": json", "cv-t"), ("Data", ": AES(…)", "cv-tk")]
        code = "".join(t(84, 108 + i * 24, a, cls or "cv-t", 12, 700 if i == 0 else None) + t(84 + len(a) * 7.4, 108 + i * 24, b, "cv-tk", 12) for i, (a, b, cls) in enumerate(req) if a)
        return (panel(62, 50, 250, 220) + '<path class="cv-div" d="M62 80h250"/>' +
                dots([(82, 65, 4, .35), (96, 65, 4, .35), (110, 65, 4, .35)], "cv-ink") + t(294, 69, "request", "cv-t", 10, None, "end") +
                '<rect class="cv-hl" x="74" y="168" width="226" height="56" rx="6"/>' + code +
                t(84, 190, "merchant_id", "cv-t", 11) + t(84, 210, "header · data", "cv-t", 11) +
                bar(196, 186, 92, 5, "cv-af") + bar(196, 206, 64, 5, "cv-af") +
                arrow(322, 160, 368) + dots([(336, 160, 3, .5), (350, 160, 3, .85)]) +
                panel(378, 62, 200, 196) +
                '<path class="cv-as" d="M390 62h176a12 12 0 0 1 12 12v22H378V74a12 12 0 0 1 12-12z"/>' +
                t(396, 84, "Response", "cv-ta", 11, 700) + t(560, 84, "200", "cv-ta", 11, 700, "end") +
                t(396, 120, "InvoiceNo", "cv-t", 11) + t(396, 142, "AB-12345678", "cv-tk", 16, 700) +
                t(396, 172, "RandomNumber", "cv-t", 11) + t(560, 172, "4821", "cv-tk", 12, 600, "end") +
                '<path class="cv-div" d="M394 188h168"/>' +
                check(408, 218, 10) + t(426, 222, "發票已開立", "cv-ta cv-zh", 13, 700) +
                t(396, 246, "示意資料", "cv-t cv-zh", 10))
    if m == "card":
        return (panel(112, 92, 226, 142, 16) +
                '<rect class="cv-sh" x="86" y="80" width="226" height="142" rx="16"/>'
                '<rect x="86" y="74" width="226" height="142" rx="16" fill="url(#cv%xc)"/>' % h +
                '<rect x="108" y="112" width="36" height="27" rx="5" fill="#fff" fill-opacity=".72"/>'
                '<path d="M120 112v27M108 125h36" stroke="#000" stroke-opacity=".12"/>'
                '<path d="M160 118a10 10 0 0 1 0 15M167 113a17 17 0 0 1 0 25" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="2" stroke-linecap="round"/>' +
                t(108, 172, "•••• •••• •••• ••••", "cv-tc", 15, 600) +
                t(108, 198, "示意", "cv-tc cv-o cv-zh", 10) +
                '<circle cx="270" cy="192" r="11" fill="#fff" fill-opacity=".35"/><circle cx="284" cy="192" r="11" fill="#fff" fill-opacity=".55"/>' +
                arrow(346, 154, 388) + dots([(360, 154, 3, .5), (372, 154, 3, .85)]) +
                panel(396, 50, 186, 222) +
                t(414, 78, "交易明細", "cv-tk cv-zh", 12, 700) + t(564, 78, "TXN", "cv-t", 10, None, "end") +
                '<path class="cv-div" d="M396 92h186"/>' +
                t(414, 116, "訂單", "cv-t cv-zh", 11) + t(564, 116, "SHOP-0001", "cv-tk", 12, 600, "end") +
                t(414, 142, "金額", "cv-t cv-zh", 11) + t(564, 142, "NT$ 1,280", "cv-tk", 14, 700, "end") +
                t(414, 168, "方式", "cv-t cv-zh", 11) + t(564, 168, "信用卡", "cv-tk cv-zh", 12, 600, "end") +
                '<rect class="cv-as" x="410" y="194" width="158" height="58" rx="10"/>' +
                check(434, 223, 11) + t(454, 219, "付款成功", "cv-ta cv-zh", 14, 700) + t(454, 237, "paid · 200 OK", "cv-ta cv-o", 10))
    if m == "truck":
        return (panel(64, 42, 340, 236) +
                '<path class="cv-grd" d="M64 102h340M64 162h340M64 222h340M144 42v236M234 42v236M324 42v236"/>' +
                '<path class="cv-a cv-w3" d="M110 236C170 236 160 156 236 156"/>' +
                '<path class="cv-a cv-w3" d="M236 156C306 156 300 86 356 86" stroke-dasharray="6 7"/>' +
                '<circle class="cv-af" cx="110" cy="236" r="8"/><circle class="cv-af" cx="236" cy="156" r="8"/>' +
                '<circle class="cv-pn cv-ring2" cx="356" cy="86" r="9"/><circle class="cv-af" cx="356" cy="86" r="3.5"/>' +
                '<circle class="cv-halo" cx="236" cy="156" r="16"/>' +
                t(124, 262, "倉庫出貨", "cv-tk cv-zh", 11, 600) + t(250, 182, "轉運中心", "cv-tk cv-zh", 11, 600) +
                t(300, 70, "超商門市", "cv-tk cv-zh", 11, 600) +
                panel(424, 58, 158, 204) +
                '<path class="cv-as cv-a1" d="M503 80l34 17-34 17-34-17z"/>'
                '<path class="cv-pn cv-a1" d="M469 97l34 17v38l-34-17z"/><path class="cv-pn cv-a1" d="M537 97l-34 17v38l34-17z"/>'
                '<path class="cv-a1" d="M486 88.5l34 17v12"/>' +
                '<rect class="cv-as" x="442" y="170" width="64" height="22" rx="11"/>' + t(474, 185, "配送中", "cv-ta cv-zh", 11, 700, "middle") +
                bar(442, 208, 122) + bar(442, 208, 82, 6, "cv-af") +
                t(442, 238, "2 / 3 節點", "cv-t cv-zh", 11) + t(564, 238, "ETA", "cv-t", 10, None, "end"))
    if m == "hash":
        lines = [("params", " = sort(fields)"), ("raw", " = encode(params, key)"), ("sign", " = sha256(raw)"), ("ok", " = sign == received")]
        code = "".join(t(84, 112 + i * 30, str(i + 1), "cv-t cv-o", 11) + t(108, 112 + i * 30, a, "cv-ta", 13, 600) +
                       t(108 + len(a) * 8, 112 + i * 30, b, "cv-tk", 13) for i, (a, b) in enumerate(lines))
        return (panel(60, 50, 316, 220) + '<path class="cv-div" d="M60 80h316"/>' +
                dots([(80, 65, 4, .35), (94, 65, 4, .35), (108, 65, 4, .35)], "cv-ink") + t(356, 69, "signature.py", "cv-t", 10, None, "end") +
                '<rect class="cv-hl" x="72" y="186" width="292" height="26" rx="5"/>' + code +
                arrow(386, 160, 424) +
                '<path class="cv-as cv-a1 cv-w2" d="M496 76l52 20v40c0 34-22 60-52 72-30-12-52-38-52-72V96z"/>' +
                '<path class="cv-a cv-w3" d="m476 140 14 14 28-30"/>' +
                panel(430, 226, 150, 34, 10) + t(505, 248, "9F2C…A81E", "cv-tk", 12, 600, "middle") +
                t(360, 258, "示意", "cv-t cv-zh", 10, None, "end"))
    if m == "lock":
        return (panel(62, 78, 176, 160) +
                t(80, 110, "{", "cv-tk", 14) + t(94, 136, '"amount": 1280,', "cv-tk", 12) + t(94, 160, '"buyer": "…",', "cv-tk", 12) +
                t(94, 184, '"carrier": "…"', "cv-tk", 12) + t(80, 210, "}", "cv-tk", 14) +
                arrow(248, 158, 284) +
                '<path class="cv-a cv-w3" d="M302 140v-14a20 20 0 0 1 40 0v14"/>' +
                '<rect class="cv-as cv-a1 cv-w2" x="290" y="140" width="64" height="54" rx="10"/>' +
                '<circle class="cv-af" cx="322" cy="162" r="5"/><path class="cv-a cv-w2" d="M322 166v10"/>' +
                t(322, 222, "AES-128", "cv-ta", 11, 700, "middle") +
                arrow(362, 158, 398) +
                panel(406, 78, 176, 160) +
                t(424, 112, "U2FsdGVkX19v", "cv-ta", 13, 600) + t(424, 138, "A0q3LmRk8pZt", "cv-ta cv-o", 13) +
                t(424, 164, "Wq7nE2xY…", "cv-ta cv-o2", 13) + bar(424, 190, 110) + t(424, 222, "加密封包", "cv-t cv-zh", 11))
    if m == "webhook":
        def rack(x, label):
            s = panel(x, 66, 168, 188) + t(x + 18, 92, label, "cv-tk cv-zh", 12, 700)
            for i in range(3):
                y = 110 + i * 42
                s += '<rect class="cv-sub" x="%d" y="%d" width="132" height="30" rx="6"/>' % (x + 18, y)
                s += bar(x + 30, y + 12, 64) + '<circle class="cv-af" cx="%d" cy="%d" r="3.5"/>' % (x + 136, y + 15)
            return s
        return (rack(62, "金流端") + rack(410, "你的伺服器") +
                '<rect class="cv-as" x="262" y="96" width="116" height="24" rx="12"/>' + t(320, 112, "POST 付款通知", "cv-ta cv-zh", 11, 700, "middle") +
                arrow(240, 138, 400, False) + dots([(276, 138, 3.5, .45), (300, 138, 3.5, .7), (324, 138, 3.5, 1)]) +
                '<path class="cv-ln" d="M404 196H244" stroke-dasharray="5 7"/><path class="cv-ln" d="m252 188-9 8 9 8"/>' +
                '<rect class="cv-pn" x="286" y="208" width="68" height="24" rx="12"/>' + t(320, 224, "200 OK", "cv-tk", 11, 700, "middle"))
    if m == "faq":
        return (panel(64, 46, 376, 228) + '<path class="cv-div" d="M64 76h376"/>' +
                dots([(84, 61, 4, .35), (98, 61, 4, .35), (112, 61, 4, .35)], "cv-ink") +
                t(84, 108, "$ curl -X POST /api/invoice", "cv-tk", 12) +
                t(84, 136, "HTTP/1.1 403 Forbidden", "cv-ta", 12, 700) +
                t(84, 164, "error: signature mismatch", "cv-ta cv-o", 12) +
                t(84, 192, "# 檢查參數排序與 URL 編碼", "cv-t cv-zh", 12) +
                t(422, 258, "示意輸出", "cv-t cv-zh", 10, None, "end") + t(84, 220, "$ retry → 200 OK", "cv-tk", 12) + '<rect class="cv-af" x="210" y="209" width="8" height="15"/>' +
                '<circle class="cv-as cv-a1 cv-w2" cx="510" cy="150" r="52"/><path class="cv-a cv-w3" d="m548 188 30 30"/>' +
                '<path class="cv-a cv-w2" d="M496 132h28M496 150h20M496 168h28"/>' + check(530, 168, 9))
    # guide：步驟清單
    s = '<path class="cv-ln" d="M120 104H520"/>'
    for i, (lab, st) in enumerate([("申請", 2), ("測試", 2), ("串接", 1), ("上線", 0)]):
        x = 120 + i * 133
        if st == 2:
            s += check(x, 104, 13)
        elif st == 1:
            s += '<circle class="cv-pn cv-ring2" cx="%d" cy="104" r="13"/><circle class="cv-af" cx="%d" cy="104" r="5"/>' % (x, x)
        else:
            s += '<circle class="cv-pn" cx="%d" cy="104" r="12"/>' % x
        s += panel(x - 52, 140, 104, 120, 10) + t(x, 166, lab, "cv-tk cv-zh", 13, 700, "middle")
        s += bar(x - 36, 184, 72) + bar(x - 36, 198, 52) + bar(x - 36, 212, 62)
        if st:
            s += bar(x - 36, 236, 72 if st == 2 else 40, 6, "cv-af")
        else:
            s += bar(x - 36, 236, 72, 6)
    return s



def _bento_invoice(h):
    """首頁主要分類：寬幅構圖（viewBox 820x320），左右留白小，縮短容器高度後元件仍清楚。"""
    inv = (panel(40, 22, 280, 276) +
           '<path class="cv-as" d="M52 22h256a12 12 0 0 1 12 12v30H40V34a12 12 0 0 1 12-12z"/>' +
           t(180, 50, "電子發票證明聯", "cv-ta cv-zh", 15, 700, "middle") +
           t(180, 90, "115年11-12月", "cv-tk cv-zh", 13, 600, "middle") +
           t(180, 120, "AB-12345678", "cv-tk", 20, 700, "middle") +
           barcode(70, 134, 220, 28, h) +
           qr(70, 176, h + 1, 6) + qr(224, 176, h + 2, 6) +
           t(180, 270, "條碼／QR 為示意", "cv-t cv-zh", 10, None, "middle") +
           bar(136, 280, 88, 5))
    car = (panel(470, 22, 310, 124) +
           t(492, 54, "手機條碼載具", "cv-t cv-zh", 12) +
           t(492, 104, "/AB1+C.D", "cv-tk", 26, 700) +
           barcode(648, 70, 110, 50, h + 3) +
           t(758, 136, "條碼示意", "cv-t cv-zh", 9, None, "end"))
    st = (panel(470, 164, 310, 134) +
          t(492, 192, "狀態示意", "cv-t cv-zh", 11, 600) +
          '<rect class="cv-as" x="492" y="206" width="62" height="26" rx="13"/>' + t(523, 224, "已開立", "cv-ta cv-zh", 12, 700, "middle") +
          _chip(492, 246, 74, "已上傳", 26) + _chip(576, 246, 104, "已歸戶載具", 26))
    arr = arrow(352, 160, 438) + dots([(372, 160, 3.5, .5), (396, 160, 3.5, .85)])
    return inv + arr + car + st


def _bento_card(h):
    """首頁主要分類：金流，viewBox 640x320，內容放大並收緊上下留白。"""
    card = (panel(96, 56, 262, 164, 16) +
            '<rect class="cv-sh" x="64" y="42" width="262" height="164" rx="16"/>'
            '<rect x="64" y="34" width="262" height="164" rx="16" fill="url(#cv%xc)"/>' % h +
            '<rect x="88" y="72" width="42" height="31" rx="6" fill="#fff" fill-opacity=".72"/>'
            '<path d="M102 72v31M88 87h42" stroke="#000" stroke-opacity=".12"/>'
            '<path d="M148 78a11 11 0 0 1 0 17M156 72a19 19 0 0 1 0 29" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="2.2" stroke-linecap="round"/>' +
            t(88, 148, "•••• •••• •••• ••••", "cv-tc", 17, 600) +
            t(88, 178, "示意", "cv-tc cv-o cv-zh", 11) +
            '<circle cx="282" cy="170" r="12" fill="#fff" fill-opacity=".35"/><circle cx="298" cy="170" r="12" fill="#fff" fill-opacity=".55"/>')
    arr = arrow(366, 120, 414) + dots([(380, 120, 3.5, .5), (394, 120, 3.5, .85)])
    tx = (panel(424, 22, 186, 276) +
          t(442, 54, "交易明細", "cv-tk cv-zh", 13, 700) + t(592, 54, "TXN", "cv-t", 10, None, "end") +
          '<path class="cv-div" d="M424 70h186"/>' +
          t(442, 102, "訂單", "cv-t cv-zh", 12) + t(592, 102, "SHOP-0001", "cv-tk", 13, 600, "end") +
          t(442, 134, "金額", "cv-t cv-zh", 12) + t(592, 134, "NT$ 1,280", "cv-tk", 15, 700, "end") +
          t(442, 166, "方式", "cv-t cv-zh", 12) + t(592, 166, "信用卡", "cv-tk cv-zh", 13, 600, "end") +
          '<rect class="cv-as" x="438" y="196" width="158" height="76" rx="10"/>' +
          check(462, 234, 12) + t(484, 230, "付款成功", "cv-ta cv-zh", 15, 700) + t(484, 252, "paid · 200 OK", "cv-ta cv-o", 11))
    return card + arr + tx


BENTO_VB = {"invoice": "0 0 820 320", "card": "0 0 640 320"}


def cover_svg(motif, uid, title="", bento=False):
    """回傳 inline SVG；配色由 CSS（.cv-<tone>）決定，淺色／深色模式各自調整。"""
    h = zlib.crc32(uid.encode("utf-8")) & 0xFFFFFF
    tone = tone_of(motif)
    lab = LABEL.get(motif, "GUIDE")
    gx = 380 + (h % 200)
    if bento and motif in BENTO_VB:
        # 主要分類卡片：meet（完整顯示、不裁切、不拉伸），容器比例與 viewBox 接近
        body = _bento_invoice(h) if motif == "invoice" else _bento_card(h)
        vb = BENTO_VB[motif]
        vw = vb.split()[2]
        return ('<svg class="cover-svg cv-%s cv-bento" viewBox="%s" preserveAspectRatio="xMidYMid meet" role="img" aria-label="%s 主題插圖（示意）：%s" focusable="false">'
                '<defs><linearGradient id="cv%xb" x1="0" y1="0" x2="1" y2="1"><stop class="cv-s1" offset="0"/><stop class="cv-s2" offset="1"/></linearGradient>'
                '<linearGradient id="cv%xc" x1="0" y1="0" x2="1" y2="1"><stop class="cv-c1" offset="0"/><stop class="cv-c2" offset="1"/></linearGradient>'
                '<radialGradient id="cv%xg" cx="%d" cy="20" r="300" gradientUnits="userSpaceOnUse"><stop class="cv-g" offset="0"/><stop class="cv-g0" offset="1"/></radialGradient>'
                '<pattern id="cv%xp" width="32" height="32" patternUnits="userSpaceOnUse"><path class="cv-gp" d="M32 0H0v32"/></pattern></defs>'
                '<rect width="%s" height="320" fill="url(#cv%xb)"/><rect width="%s" height="320" fill="url(#cv%xp)"/><rect width="%s" height="320" fill="url(#cv%xg)"/>'
                '%s%s</svg>') % (tone, vb, lab, _esc(title.replace('"', "'")), h, h, h, gx, h, int(vw), h, int(vw), h, int(vw), h, body,
                                 t(30, 302, lab, "cv-lab", 12, 700))
    return ('<svg class="cover-svg cv-%s" viewBox="0 0 640 320" preserveAspectRatio="xMidYMid slice" role="img" aria-label="%s 主題插圖：%s" focusable="false">'
            '<defs><linearGradient id="cv%xb" x1="0" y1="0" x2="1" y2="1"><stop class="cv-s1" offset="0"/><stop class="cv-s2" offset="1"/></linearGradient>'
            '<linearGradient id="cv%xc" x1="0" y1="0" x2="1" y2="1"><stop class="cv-c1" offset="0"/><stop class="cv-c2" offset="1"/></linearGradient>'
            '<radialGradient id="cv%xg" cx="%d" cy="20" r="300" gradientUnits="userSpaceOnUse"><stop class="cv-g" offset="0"/><stop class="cv-g0" offset="1"/></radialGradient>'
            '<pattern id="cv%xp" width="32" height="32" patternUnits="userSpaceOnUse"><path class="cv-gp" d="M32 0H0v32"/></pattern></defs>'
            '<rect width="640" height="320" fill="url(#cv%xb)"/><rect width="640" height="320" fill="url(#cv%xp)"/><rect width="640" height="320" fill="url(#cv%xg)"/>'
            '%s%s</svg>') % (tone, lab, _esc(title.replace('"', "'")), h, h, h, gx, h, h, h, h, _motif(motif, h),
                             t(30, 300, lab, "cv-lab", 12, 700))

MINI_VIS = {
    # 物流配送：配送節點與路線
    "logistics": '<path class="cv-a" d="M10 25C26 25 24 13 40 13" stroke-dasharray="4 4"/><path class="cv-a" d="M40 13c14 0 14 11 28 11" stroke-dasharray="4 4" opacity=".55"/>'
                 '<circle class="cv-af" cx="10" cy="25" r="4"/><circle class="cv-af" cx="40" cy="13" r="4"/><circle class="cv-pn cv-ring2" cx="70" cy="24" r="4.5"/>',
    # API 安全：SHA256 程式碼示意
    "security": '<rect class="cv-pn" x="1" y="3" width="78" height="30" rx="6"/>'
                '<circle class="cv-bar" cx="8" cy="9" r="1.8"/><circle class="cv-bar" cx="13.5" cy="9" r="1.8"/><circle class="cv-bar" cx="19" cy="9" r="1.8"/>'
                '<path class="cv-div" d="M1 14h78"/>'
                '<text class="cv-ta" x="8" y="26" font-size="9.5" font-weight="600">sha256</text><text class="cv-tk" x="45" y="26" font-size="9.5">(raw)</text>',
    # Webhook：Request / Response 資料流
    "webhook": '<rect class="cv-pn" x="1" y="5" width="18" height="26" rx="4"/><rect class="cv-pn" x="61" y="5" width="18" height="26" rx="4"/>'
               '<path class="cv-a" d="M23 12h30"/><path class="cv-a" d="m49 8.5 4 3.5-4 3.5"/><text class="cv-ta" x="38" y="9" font-size="7.5" font-weight="700" text-anchor="middle">POST</text>'
               '<path class="cv-ln" d="M57 25H27" stroke-dasharray="3 3"/><path class="cv-ln" d="m31 21.5-4 3.5 4 3.5"/><text class="cv-t" x="42" y="34.5" font-size="7.5" font-weight="600" text-anchor="middle">200</text>',
    # 常見錯誤：錯誤訊息及驗證結果
    "debug": '<rect class="cv-pn" x="1" y="3" width="78" height="30" rx="6"/>'
             '<circle cx="10" cy="12" r="4" fill="none" stroke="var(--a)" stroke-width="1.6"/><path d="m8.4 10.4 3.2 3.2m0-3.2-3.2 3.2" stroke="var(--a)" stroke-width="1.5" stroke-linecap="round"/>'
             '<text class="cv-ta" x="18" y="15" font-size="8.5" font-weight="700">403</text><rect class="cv-bar" x="36" y="9" width="34" height="5" rx="2.5"/>'
             '<path class="cv-div" d="M1 20h78"/>' + check(10, 27, 4) + '<rect class="cv-bar" x="18" y="24.5" width="26" height="5" rx="2.5"/><text class="cv-tk" x="72" y="30" font-size="8" font-weight="600" text-anchor="end">200</text>',
}


def mini_vis(topic_id):
    body = MINI_VIS.get(topic_id)
    if not body:
        return ""
    tone = tone_of(TOPIC_MOTIF.get(topic_id, "guide"))
    return ('<svg class="bt-vis cover-svg cv-%s" viewBox="0 0 80 36" aria-hidden="true" focusable="false">%s</svg>') % (tone, body)
