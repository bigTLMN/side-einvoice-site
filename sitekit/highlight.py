# -*- coding: utf-8 -*-
"""極簡的建置期語法高亮。

只在既有文字外面包 <span class="tok-*">，不改動任何字元；
輸出的純文字（textContent）與原始程式碼完全相同。
"""
import html
import re

LANG_LABEL = {
    "js": "JavaScript", "javascript": "JavaScript", "node": "Node.js", "ts": "TypeScript",
    "python": "Python", "py": "Python", "php": "PHP", "json": "JSON", "bash": "Shell",
    "sh": "Shell", "shell": "Shell", "powershell": "PowerShell", "html": "HTML",
    "xml": "XML", "sql": "SQL", "text": "純文字", "": "程式碼",
}

KW = {
    "js": "const let var function return if else for while do switch case break continue new try catch finally throw "
          "async await class extends import export from default typeof instanceof in of this null undefined true false",
    "python": "def return if elif else for while in not and or is import from as class try except finally raise with "
              "lambda pass break continue yield None True False global nonlocal async await",
    "php": "function return if else elseif foreach for while as echo new class public private protected static "
           "array null true false try catch throw use namespace require require_once include fn match",
    "bash": "if then else fi for do done while case esac function export echo cd",
}
ALIAS = {"javascript": "js", "node": "js", "ts": "js", "py": "python", "sh": "bash", "shell": "bash"}


def _pattern(lang):
    parts = []
    if lang in ("js", "php"):
        parts.append(r"(?P<com>//[^\n]*|/\*[\s\S]*?\*/)")
    if lang in ("python", "bash", "php"):
        parts.append(r"(?P<hcom>#[^\n]*)")
    if lang == "python":
        parts.append(r"(?P<str3>'''[\s\S]*?'''|\"\"\"[\s\S]*?\"\"\")")
    if lang == "json":
        parts.append(r"(?P<key>\"(?:\\.|[^\"\\\n])*\"(?=\s*:))")
    parts.append(r"(?P<str>\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'" + (r"|`(?:\\.|[^`\\])*`" if lang == "js" else "") + ")")
    if lang == "php":
        parts.append(r"(?P<var>\$[A-Za-z_]\w*)")
    parts.append(r"(?P<num>\b\d+(?:\.\d+)?\b)")
    if lang == "json":
        parts.append(r"(?P<kw>\b(?:true|false|null)\b)")
    else:
        parts.append(r"(?P<ident>[A-Za-z_]\w*)(?P<call>(?=\s*\())?")
    return re.compile("|".join(parts))


def highlight(code, lang):
    """code 為原始（未跳脫）文字，回傳已跳脫且包好 span 的 HTML（每行一個 .line）。"""
    lang = ALIAS.get(lang, lang)
    tokens = []
    if lang in ("js", "python", "php", "json", "bash"):
        kws = set(KW.get(lang, "").split())
        pat = _pattern(lang)
        pos = 0
        for m in pat.finditer(code):
            if m.start() > pos:
                tokens.append((None, code[pos:m.start()]))
            g = m.lastgroup
            if m.group("ident") if "ident" in pat.groupindex else None:
                ident = m.group("ident")
                if ident in kws:
                    cls = "kw"
                elif m.group("call") is not None:
                    cls = "fn"
                else:
                    cls = None
                tokens.append((cls, ident))
            else:
                cls = {"com": "com", "hcom": "com", "str3": "str", "str": "str", "key": "key",
                       "num": "num", "kw": "kw", "var": "var"}[g]
                tokens.append((cls, m.group(0)))
            pos = m.end()
        if pos < len(code):
            tokens.append((None, code[pos:]))
    else:
        tokens = [(None, code)]
    lines = [[]]
    for cls, text in tokens:
        for i, seg in enumerate(text.split("\n")):
            if i > 0:
                lines.append([])
            if seg:
                e = html.escape(seg, quote=False)
                lines[-1].append('<span class="tok-%s">%s</span>' % (cls, e) if cls else e)
    if len(lines) > 1 and not lines[-1]:
        lines.pop()
    return "\n".join('<span class="line">%s</span>' % "".join(l) for l in lines)
