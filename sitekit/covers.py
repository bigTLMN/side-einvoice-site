# -*- coding: utf-8 -*-
"""依文章主題產生一致設計語言的 SVG 封面（不使用圖庫照片）。

motif：invoice（發票文件與資料傳輸）、card（信用卡與付款流程）、hash（雜湊與簽章驗證）、
lock（AES 加解密）、webhook（伺服器之間的事件傳輸）、faq（除錯與常見問題）、
truck（物流）、guide（流程整理）。
"""
import zlib

LABEL = {
    "invoice": "E-INVOICE", "card": "PAYMENT", "hash": "SIGNATURE", "lock": "ENCRYPTION",
    "webhook": "WEBHOOK", "faq": "TROUBLESHOOT", "truck": "LOGISTICS", "guide": "GUIDE",
}

L = 'stroke="#5EEAD4" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"'
S = 'stroke="#94A3B8" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"'
T = 'font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="15" fill="#94A3B8"'


def _motif(m):
    if m == "invoice":
        return ('<rect x="236" y="74" width="132" height="176" rx="8" %s/>'
                '<path d="M260 112h84M260 136h84M260 160h56" %s/>'
                '<rect x="260" y="190" width="30" height="30" rx="3" %s/><path d="M300 198h44M300 212h30" %s/>'
                '<path d="M392 162h70" %s stroke-dasharray="6 8"/><path d="m452 152 12 10-12 10" %s/>'
                '<rect x="478" y="126" width="74" height="72" rx="10" %s/><path d="M496 154h38M496 170h26" %s/>' % (L, S, L, S, L, L, S, S))
    if m == "card":
        return ('<rect x="200" y="92" width="190" height="122" rx="14" %s/><path d="M200 128h190" %s/>'
                '<rect x="222" y="150" width="34" height="24" rx="4" %s/><path d="M222 192h70" %s/>'
                '<path d="M410 153h60" %s stroke-dasharray="6 8"/><path d="m460 143 12 10-12 10" %s/>'
                '<circle cx="512" cy="153" r="30" %s/><path d="m498 154 10 10 19-21" %s/>' % (L, S, L, S, L, L, S, L))
    if m == "hash":
        return ('<rect x="150" y="110" width="150" height="90" rx="8" %s/>'
                '<text x="166" y="142" %s>key=value</text><text x="166" y="170" %s>&amp;HashKey</text>'
                '<path d="M312 155h44" %s/><path d="m346 145 12 10-12 10" %s/>'
                '<rect x="368" y="122" width="96" height="66" rx="8" %s/><text x="384" y="161" font-family="ui-monospace,Menlo,monospace" font-size="16" fill="#5EEAD4">SHA256</text>'
                '<path d="M476 155h30" %s/><path d="m496 145 12 10-12 10" %s/>'
                '<text x="516" y="150" %s>9F2C</text><text x="516" y="172" %s>A81E</text>' % (S, T, T, L, L, L, L, L, T, T))
    if m == "lock":
        return ('<text x="150" y="160" %s>{ "Data" }</text>'
                '<path d="M262 155h50" %s stroke-dasharray="6 8"/><path d="m302 145 12 10-12 10" %s/>'
                '<rect x="330" y="128" width="72" height="62" rx="8" %s/><path d="M346 128v-14a20 20 0 0 1 40 0v14" %s/>'
                '<path d="M366 152v14" %s/>'
                '<path d="M418 155h50" %s stroke-dasharray="6 8"/><path d="m458 145 12 10-12 10" %s/>'
                '<text x="482" y="150" %s>U2FsdG</text><text x="482" y="172" %s>Vk...==</text>' % (T, L, L, L, L, L, L, L, T, T))
    if m == "webhook":
        return ('<rect x="168" y="96" width="120" height="132" rx="10" %s/><path d="M190 130h76M190 160h76M190 190h40" %s/>'
                '<rect x="430" y="96" width="120" height="132" rx="10" %s/><path d="M452 130h76M452 160h76M452 190h40" %s/>'
                '<path d="M300 140h116" %s stroke-dasharray="6 8"/><path d="m406 130 12 10-12 10" %s/>'
                '<path d="M416 186H300" %s stroke-dasharray="4 8"/><path d="m310 176-12 10 12 10" %s/>'
                '<text x="334" y="128" %s>POST</text><text x="338" y="214" %s>200</text>' % (S, S, L, S, L, L, S, S, T, T))
    if m == "faq":
        return ('<rect x="170" y="84" width="300" height="160" rx="10" %s/><path d="M170 112h300" %s/>'
                '<circle cx="190" cy="98" r="4" fill="#94A3B8"/><circle cx="206" cy="98" r="4" fill="#94A3B8"/>'
                '<path d="M194 142l14 10-14 10" %s/><path d="M222 162h60" %s/><path d="M194 198h170M194 222h110" %s/>'
                '<circle cx="520" cy="164" r="34" %s/><path d="M509 154a11 11 0 1 1 15 10c-3 1.5-4 3-4 6" %s/><path d="M520 182h.01" %s/>' % (S, S, L, L, S, L, L, L))
    if m == "truck":
        return ('<path d="M190 112h170v100H190zM360 140h62l40 40v32H360z" %s/>'
                '<circle cx="236" cy="222" r="16" %s/><circle cx="410" cy="222" r="16" %s/><path d="M212 140h60M212 166h100" %s/>' % (L, L, L, S))
    # guide
    return ('<circle cx="190" cy="162" r="18" %s/><circle cx="300" cy="162" r="18" %s/><circle cx="410" cy="162" r="18" %s/><circle cx="520" cy="162" r="18" %s/>'
            '<path d="M208 162h74M318 162h74M428 162h74" %s stroke-dasharray="5 7"/>'
            '<path d="m182 162 6 6 10-12M292 162l6 6 10-12" %s/><path d="M404 162h12M514 162h12" %s/>' % (L, L, S, S, S, L, S))


def cover_svg(motif, uid, title=""):
    """回傳 inline SVG。uid 用來產生不重複的 gradient id，並決定細微的色相差異。"""
    h = zlib.crc32(uid.encode("utf-8"))
    gid = "cg%x" % (h & 0xFFFFFF)
    glow_x = 120 + (h % 400)
    return ('<svg class="cover-svg" viewBox="0 0 640 320" preserveAspectRatio="xMidYMid slice" role="img" aria-label="%s 主題封面：%s" focusable="false">'
            '<defs><linearGradient id="%s" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#101B2D"/><stop offset="1" stop-color="#0B2A33"/></linearGradient>'
            '<radialGradient id="%sg" cx="%d" cy="40" r="260" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#14B8A6" stop-opacity=".28"/><stop offset="1" stop-color="#14B8A6" stop-opacity="0"/></radialGradient>'
            '<pattern id="%sp" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0v32" fill="none" stroke="#ffffff" stroke-opacity=".05"/></pattern></defs>'
            '<rect width="640" height="320" fill="url(#%s)"/><rect width="640" height="320" fill="url(#%sp)"/><rect width="640" height="320" fill="url(#%sg)"/>'
            '%s'
            '<text x="28" y="292" font-family="ui-monospace,SFMono-Regular,Menlo,Consolas,monospace" font-size="14" letter-spacing="2" fill="#5EEAD4">%s</text>'
            '</svg>') % (LABEL.get(motif, "GUIDE"), title.replace('"', "'").replace("<", "").replace("&", "&amp;"), gid, gid, glow_x, gid, gid, gid, gid, _motif(motif), LABEL.get(motif, "GUIDE"))
