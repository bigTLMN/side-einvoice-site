/* 開發工具核心演算法（瀏覽器與 Node 共用；不含 DOM）
   - SHA-256 與 AES 只使用原生 Web Crypto（SubtleCrypto.digest / importKey / encrypt / decrypt），不自行實作 AES 或 SHA-256。
   - MD5 因 Web Crypto 不提供，改以本機純 JavaScript 實作（零相依），僅供綠界物流等仍採 MD5 的 CheckMacValue。
   - 不記錄、不傳送任何輸入；錯誤訊息只描述位置、長度與原因，不回傳輸入內容。 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.ToolCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var enc = new TextEncoder();
  function subtle() {
    var c = (typeof globalThis !== "undefined" && globalThis.crypto) || null;
    return c && c.subtle ? c.subtle : null;
  }
  function hasWebCrypto() { return !!subtle(); }

  // 未成對的代理字元（lone surrogate）在 UTF-8 編碼時會被換成 U+FFFD，屬於有損轉換，必須擋下
  var LONE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(^|[^\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  function wellFormed(s) { return !LONE.test(s); }
  function utf8(s) { return enc.encode(s); }
  function hex(bytes, upper) {
    var h = "0123456789abcdef", o = "";
    for (var i = 0; i < bytes.length; i++) o += h[bytes[i] >> 4] + h[bytes[i] & 15];
    return upper ? o.toUpperCase() : o;
  }
  function isAlnum(b) { return (b >= 48 && b <= 57) || (b >= 65 && b <= 90) || (b >= 97 && b <= 122); }

  /* ---------- 綠界全方位金流 URLEncode（.NET 編碼，綠界附錄「URLEncode轉換表」） ----------
     逐一處理 UTF-8 位元組：英數字與 - _ . ! * ( ) 保留；空白轉 +；其他轉 %xx（小寫十六進位）。
     不使用 encodeURIComponent / URLSearchParams：前者不會把空白轉 +、會保留 ~ 與 '；後者會編碼 ! * ( )。 */
  var NET_SAFE = { 45: 1, 95: 1, 46: 1, 33: 1, 42: 1, 40: 1, 41: 1 };
  function ecpayUrlEncode(s) {
    var b = utf8(s), o = "";
    for (var i = 0; i < b.length; i++) {
      var c = b[i];
      if (isAlnum(c) || NET_SAFE[c]) o += String.fromCharCode(c);
      else if (c === 32) o += "+";
      else o += "%" + (c < 16 ? "0" : "") + c.toString(16);
    }
    return o;
  }

  /* ---------- 電子發票 Data 用的 URLEncode（PHP urlencode 規則） ----------
     英數字與 - _ . 保留；空白轉 +；其他位元組轉 %XX。upper=false 時只把 %XX 的十六進位字母改成小寫，
     不會改動原文中的英文字母。 */
  function invoiceUrlEncode(s, upper) {
    var b = utf8(s), o = "", H = upper ? "0123456789ABCDEF" : "0123456789abcdef";
    for (var i = 0; i < b.length; i++) {
      var c = b[i];
      if (isAlnum(c) || c === 45 || c === 95 || c === 46) o += String.fromCharCode(c);
      else if (c === 32) o += "+";
      else o += "%" + H[c >> 4] + H[c & 15];
    }
    return o;
  }

  function percentCase(s) {
    var up = /%[0-9][A-F]|%[A-F][0-9A-F]/.test(s), lo = /%[0-9][a-f]|%[a-f][0-9a-f]/.test(s);
    return up && lo ? "mixed" : up ? "upper" : lo ? "lower" : "none";
  }

  function err(code, msg, extra) { var e = new Error(msg); e.code = code; if (extra) for (var k in extra) e[k] = extra[k]; return e; }

  /* URL Decode：+ 轉空白、%XX 轉位元組，最後以 UTF-8（fatal）解碼。格式錯誤丟出錯誤（只回報位置）。 */
  function urlDecodeBytes(s) {
    var out = [];
    for (var i = 0; i < s.length; i++) {
      var ch = s.charCodeAt(i);
      if (ch === 37) {
        var h = s.substr(i + 1, 2);
        if (!/^[0-9A-Fa-f]{2}$/.test(h)) throw err("URL_DECODE", "第 " + (i + 1) + " 個字元的 % 後面不是兩位十六進位數字，無法 URL Decode。", { pos: i });
        out.push(parseInt(h, 16)); i += 2;
      } else if (ch === 43) out.push(32);
      else {
        var cp = s.codePointAt(i);
        if (cp > 0xffff) i++;
        var bb = utf8(String.fromCodePoint(cp));
        for (var j = 0; j < bb.length; j++) out.push(bb[j]);
      }
    }
    return new Uint8Array(out);
  }
  function utf8DecodeFatal(bytes, code, msg) {
    try { return new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(bytes); }
    catch (e) { throw err(code, msg); }
  }
  function urlDecode(s) {
    var bytes = urlDecodeBytes(s);
    return utf8DecodeFatal(bytes, "URL_DECODE_UTF8", "URL Decode 後的位元組不是有效的 UTF-8 文字。");
  }

  /* ---------- 嚴格 JSON 掃描器 ----------
     與 JSON.parse 相同的語法，但會：保留數值原文、偵測重複鍵、偵測 JavaScript 解析會改寫的數值、
     回報錯誤的行與欄（不回傳內容）。 */
  function parseJson(text) {
    var i = 0, n = text.length, dups = [], numWarn = [], loneSur = [];
    var NUM = /-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
    function fail(msg) { throw { jsonErr: true, msg: msg, pos: i }; }
    function ws() { while (i < n) { var c = text.charCodeAt(i); if (c === 32 || c === 9 || c === 10 || c === 13) i++; else break; } }
    function str() {
      var start = i; i++; var out = "";
      for (;;) {
        if (i >= n) { i = start; fail("字串缺少結尾的雙引號"); }
        var c = text.charCodeAt(i);
        if (c === 34) { i++; break; }
        if (c === 92) {
          var e = text[i + 1];
          var m = { '"': '"', "\\": "\\", "/": "/", b: "\b", f: "\f", n: "\n", r: "\r", t: "\t" };
          if (e !== undefined && Object.prototype.hasOwnProperty.call(m, e)) { out += m[e]; i += 2; continue; }
          if (e === "u") {
            var h = text.substr(i + 2, 4);
            if (!/^[0-9a-fA-F]{4}$/.test(h)) fail("\\u 跳脫序列必須接四位十六進位數字");
            out += String.fromCharCode(parseInt(h, 16)); i += 6; continue;
          }
          fail("無效的跳脫字元");
        }
        if (c < 32) fail("字串中有未跳脫的控制字元（例如換行）");
        out += text[i]; i++;
      }
      return { type: "string", value: out, raw: text.slice(start, i), pos: start };
    }
    function val(depth, path) {
      if (depth > 64) fail("巢狀層數超過 64 層");
      ws();
      if (i >= n) fail("資料不完整，缺少值");
      var c = text[i], start = i;
      if (c === "{") {
        i++; var members = [], seen = Object.create(null);
        ws();
        if (text[i] === "}") { i++; return { type: "object", members: members, pos: start }; }
        for (;;) {
          ws();
          if (text[i] !== '"') fail("物件的鍵必須是以雙引號包住的字串");
          var k = str();
          if (!wellFormed(k.value)) loneSur.push(path.concat(k.value).join("."));
          var kp = path.concat(k.value).join(".");
          if (seen[k.value]) dups.push(kp);
          seen[k.value] = 1;
          ws();
          if (text[i] !== ":") fail("鍵後面缺少冒號");
          i++;
          var v = val(depth + 1, path.concat(k.value));
          members.push({ key: k.value, keyRaw: k.raw, value: v });
          ws();
          if (text[i] === ",") { i++; continue; }
          if (text[i] === "}") { i++; break; }
          fail("物件成員之間缺少逗號或結尾的 }");
        }
        return { type: "object", members: members, pos: start };
      }
      if (c === "[") {
        i++; var items = [];
        ws();
        if (text[i] === "]") { i++; return { type: "array", items: items, pos: start }; }
        for (;;) {
          items.push(val(depth + 1, path.concat(String(items.length))));
          ws();
          if (text[i] === ",") { i++; continue; }
          if (text[i] === "]") { i++; break; }
          fail("陣列元素之間缺少逗號或結尾的 ]");
        }
        return { type: "array", items: items, pos: start };
      }
      if (c === '"') { var s = str(); if (!wellFormed(s.value)) loneSur.push(path.join(".") || "(根)"); return s; }
      if (c === "-" || (c >= "0" && c <= "9")) {
        NUM.lastIndex = i; var m = NUM.exec(text);
        if (!m) fail("數值格式錯誤");
        i += m[0].length;
        var raw = m[0], num = Number(raw);
        var lossy = !isFinite(num) || String(num) !== raw;
        // 整數超過 2^53 或寫法會被改寫（例如 1.0、1e3）時提出警告
        if (lossy) numWarn.push(path.join(".") || "(根)");
        return { type: "number", raw: raw, pos: start, lossy: lossy };
      }
      if (text.startsWith("true", i)) { i += 4; return { type: "boolean", raw: "true", pos: start }; }
      if (text.startsWith("false", i)) { i += 5; return { type: "boolean", raw: "false", pos: start }; }
      if (text.startsWith("null", i)) { i += 4; return { type: "null", raw: "null", pos: start }; }
      fail("無法辨識的值（JSON 的字串要用雙引號，且不能有註解或結尾逗號）");
    }
    try {
      if (!text.trim()) return { ok: false, error: { msg: "沒有輸入 JSON", line: 1, col: 1, pos: 0 } };
      var root = val(0, []);
      ws();
      if (i < n) fail("JSON 結尾之後還有多餘的內容");
      return { ok: true, root: root, dupKeys: dups, lossyNumbers: numWarn, loneSurrogates: loneSur };
    } catch (e) {
      if (!e || !e.jsonErr) throw e;
      var before = text.slice(0, e.pos).split("\n");
      return { ok: false, error: { msg: e.msg, pos: e.pos, line: before.length, col: before[before.length - 1].length + 1 } };
    }
  }
  function jsonErrorText(r) { return "JSON 語法錯誤：第 " + r.error.line + " 行第 " + r.error.col + " 個字附近，" + r.error.msg + "。"; }

  /* ---------- CheckMacValue：三種輸入格式轉成參數清單 ---------- */
  // 回傳 { params: [{key, value}], errors: [..], warnings: [..] }；錯誤與警告只引用參數名稱或位置
  function paramsFromJson(text) {
    var res = { params: [], errors: [], warnings: [] };
    var r = parseJson(text);
    if (!r.ok) { res.errors.push(jsonErrorText(r)); return res; }
    if (r.root.type !== "object") { res.errors.push("JSON 最外層必須是物件 { }，每個鍵就是一個交易參數。"); return res; }
    if (r.loneSurrogates.length) res.errors.push("JSON 含有未成對的 \\u 代理字元，無法無損轉成 UTF-8：" + r.loneSurrogates.join("、"));
    r.root.members.forEach(function (m) {
      var v = m.value;
      if (v.type === "string") res.params.push({ key: m.key, value: v.value });
      else if (v.type === "number") {
        res.params.push({ key: m.key, value: v.raw });
        res.warnings.push("參數 " + m.key + " 是 JSON 數值，已依原文 " + (v.raw.length > 24 ? "（" + v.raw.length + " 位）" : v.raw) + " 參與計算；建議改用字串，避免其他程式解析時改寫數值或去掉前導零。");
      } else res.errors.push("參數 " + m.key + " 的型別是 " + ({ object: "物件", array: "陣列", boolean: "布林值", "null": "null" })[v.type] + "，CheckMacValue 只接受字串或數值。請改成送出時的實際文字。");
    });
    return res;
  }
  function decodeFormPart(s, idx, what) {
    try { return { ok: true, v: urlDecode(s) }; }
    catch (e) { return { ok: false, msg: "第 " + idx + " 段參數的" + what + "無法 URL Decode：" + (e.code === "URL_DECODE" ? "有不完整的 % 編碼" : "解碼後不是有效的 UTF-8") + "。" }; }
  }
  function looksLikeLineParams(t) {
    if (t.indexOf("\n") < 0 && t.indexOf("\r") < 0) return false;
    var lines = t.split(/\r\n|\n|\r/).map(function (ln) { return ln.replace(/^\s+|\s+$/g, ""); }).filter(Boolean);
    if (lines.length < 2) return false;
    return lines.every(function (ln) { return ln.indexOf("=") >= 0; });
  }
  function paramsFromLines(text, decode) {
    var res = { params: [], errors: [], warnings: [] };
    var t = String(text == null ? "" : text);
    // decode=true：表單字串自動辨識換行，維持裁空白、以 & 拆段、URL Decode。
    // decode=false：#cmv-lines 逐行模式；每一行只以第一個 = 分隔，值原樣保留（含前後空白與 &）。
    if (decode) {
      var trimmed = t.replace(/^[\s]+|[\s]+$/g, "");
      if (trimmed !== t) { res.warnings.push("已忽略最前面或最後面的空白、換行。"); t = trimmed; }
    }
    if (t.charAt(0) === "?") { res.warnings.push("已忽略開頭的 ?（網址查詢字串的分隔符號，不屬於參數）。"); t = t.slice(1); }
    if (!t) { res.errors.push("沒有輸入逐行參數。"); return res; }
    var lines = t.split(/\r\n|\n|\r/), empty = 0;
    lines.forEach(function (line, i) {
      if (!decode) {
        if (!/^\s*$/.test(line)) {
          var eqLine = line.indexOf("=");
          if (eqLine < 0) { res.errors.push("第 " + (i + 1) + " 行沒有 =，無法分出參數名稱與值。"); return; }
          var keyLine = line.slice(0, eqLine), valLine = line.slice(eqLine + 1);
          if (!keyLine) { res.errors.push("第 " + (i + 1) + " 行沒有參數名稱。"); return; }
          res.params.push({ key: keyLine, value: valLine });
        } else empty++;
        return;
      }
      var p = line.replace(/^\s+|\s+$/g, "");
      if (!p) { empty++; return; }
      if (p.charAt(0) === "?") p = p.slice(1);
      var chunks = p.indexOf("&") >= 0 ? p.split("&") : [p];
      chunks.forEach(function (chunk, ci) {
        if (!chunk) return;
        var eq = chunk.indexOf("=");
        if (eq < 0) { res.errors.push("第 " + (i + 1) + " 行" + (chunks.length > 1 ? "第 " + (ci + 1) + " 段" : "") + "沒有 =，無法分出參數名稱與值。"); return; }
        var key = chunk.slice(0, eq), val = chunk.slice(eq + 1);
        var k = decodeFormPart(key, i + 1, "名稱"), v = decodeFormPart(val, i + 1, "值");
        if (!k.ok) { res.errors.push(k.msg); return; }
        if (!v.ok) { res.errors.push(v.msg); return; }
        key = k.v; val = v.v;
        if (!key) { res.errors.push("第 " + (i + 1) + " 行沒有參數名稱。"); return; }
        res.params.push({ key: key, value: val });
      });
    });
    if (empty) res.warnings.push("有 " + empty + " 個空白行，已略過。");
    if (!res.params.length && !res.errors.length) res.errors.push("沒有可解析的逐行參數。");
    return res;
  }
  function paramsFromForm(text) {
    var res = { params: [], errors: [], warnings: [] };
    var t = text;
    var trimmed = t.replace(/^[\s]+|[\s]+$/g, "");
    if (trimmed !== t) { res.warnings.push("已忽略表單字串最前面或最後面的空白、換行（URL 編碼後的值不會含有原始空白）。"); t = trimmed; }
    if (t.charAt(0) === "?") { res.warnings.push("已忽略開頭的 ?（網址查詢字串的分隔符號，不屬於參數）。"); t = t.slice(1); }
    if (!t) { res.errors.push("沒有輸入表單字串。"); return res; }
    if (looksLikeLineParams(t)) {
      var lined = paramsFromLines(t, true);
      lined.warnings.unshift("已依換行辨識為逐行 key=value；每個名稱與值仍會先 URL Decode（+ 視為空白）。");
      return lined;
    }
    if (/[\s]/.test(t)) res.warnings.push("表單字串中含有未編碼的空白或換行，已依原樣保留在值裡；正確的 application/x-www-form-urlencoded 會把空白編碼成 +。");
    var parts = t.split("&"), empty = 0;
    parts.forEach(function (p, i) {
      if (p === "") { empty++; return; }
      var eq = p.indexOf("=");
      if (eq < 0) { res.errors.push("第 " + (i + 1) + " 段沒有 =，無法分出參數名稱與值。"); return; }
      var k = decodeFormPart(p.slice(0, eq), i + 1, "名稱"), v = decodeFormPart(p.slice(eq + 1), i + 1, "值");
      if (!k.ok) { res.errors.push(k.msg); return; }
      if (!v.ok) { res.errors.push(v.msg); return; }
      res.params.push({ key: k.v, value: v.v });
    });
    if (empty) res.warnings.push("有 " + empty + " 個空白段落（連續的 & 或結尾的 &），已略過。");
    return res;
  }
  function paramsFromRows(rows) {
    var res = { params: [], errors: [], warnings: [] };
    rows.forEach(function (r, i) {
      if (r.key === "" && r.value === "") return;
      if (r.key === "") { res.errors.push("表格第 " + (i + 1) + " 列有值但沒有參數名稱。"); return; }
      res.params.push({ key: r.key, value: r.value });
    });
    return res;
  }

  /* ---------- MD5（RFC 1321；Web Crypto 不提供此演算法） ---------- */
  function md5Add(a, b) { return (a + b) | 0; }
  function md5Rol(n, c) { return (n << c) | (n >>> (32 - c)); }
  function md5Cmn(q, a, b, x, s, t) { return md5Add(md5Rol(md5Add(md5Add(a, q), md5Add(x, t)), s), b); }
  function md5Ff(a, b, c, d, x, s, t) { return md5Cmn((b & c) | ((~b) & d), a, b, x, s, t); }
  function md5Gg(a, b, c, d, x, s, t) { return md5Cmn((b & d) | (c & (~d)), a, b, x, s, t); }
  function md5Hh(a, b, c, d, x, s, t) { return md5Cmn(b ^ c ^ d, a, b, x, s, t); }
  function md5Ii(a, b, c, d, x, s, t) { return md5Cmn(c ^ (b | (~d)), a, b, x, s, t); }
  function md5Bytes(bytes) {
    var n = bytes.length;
    var total = (((n + 8) >> 6) + 1) * 64;
    var buf = new Uint8Array(total);
    buf.set(bytes);
    buf[n] = 0x80;
    var bits = n * 8;
    buf[total - 8] = bits & 0xff;
    buf[total - 7] = (bits >>> 8) & 0xff;
    buf[total - 6] = (bits >>> 16) & 0xff;
    buf[total - 5] = (bits >>> 24) & 0xff;
    buf[total - 4] = Math.floor(n / 0x20000000) & 0xff;
    buf[total - 3] = (Math.floor(n / 0x20000000) >>> 8) & 0xff;
    var a0 = 0x67452301, b0 = 0xefcdab89, c0 = 0x98badcfe, d0 = 0x10325476;
    for (var off = 0; off < total; off += 64) {
      var x = [];
      for (var i = 0; i < 16; i++) {
        var j = off + i * 4;
        x[i] = buf[j] | (buf[j + 1] << 8) | (buf[j + 2] << 16) | (buf[j + 3] << 24);
      }
      var a = a0, b = b0, c = c0, d = d0;
      a = md5Ff(a, b, c, d, x[0], 7, 0xd76aa478); d = md5Ff(d, a, b, c, x[1], 12, 0xe8c7b756);
      c = md5Ff(c, d, a, b, x[2], 17, 0x242070db); b = md5Ff(b, c, d, a, x[3], 22, 0xc1bdceee);
      a = md5Ff(a, b, c, d, x[4], 7, 0xf57c0faf); d = md5Ff(d, a, b, c, x[5], 12, 0x4787c62a);
      c = md5Ff(c, d, a, b, x[6], 17, 0xa8304613); b = md5Ff(b, c, d, a, x[7], 22, 0xfd469501);
      a = md5Ff(a, b, c, d, x[8], 7, 0x698098d8); d = md5Ff(d, a, b, c, x[9], 12, 0x8b44f7af);
      c = md5Ff(c, d, a, b, x[10], 17, 0xffff5bb1); b = md5Ff(b, c, d, a, x[11], 22, 0x895cd7be);
      a = md5Ff(a, b, c, d, x[12], 7, 0x6b901122); d = md5Ff(d, a, b, c, x[13], 12, 0xfd987193);
      c = md5Ff(c, d, a, b, x[14], 17, 0xa679438e); b = md5Ff(b, c, d, a, x[15], 22, 0x49b40821);
      a = md5Gg(a, b, c, d, x[1], 5, 0xf61e2562); d = md5Gg(d, a, b, c, x[6], 9, 0xc040b340);
      c = md5Gg(c, d, a, b, x[11], 14, 0x265e5a51); b = md5Gg(b, c, d, a, x[0], 20, 0xe9b6c7aa);
      a = md5Gg(a, b, c, d, x[5], 5, 0xd62f105d); d = md5Gg(d, a, b, c, x[10], 9, 0x02441453);
      c = md5Gg(c, d, a, b, x[15], 14, 0xd8a1e681); b = md5Gg(b, c, d, a, x[4], 20, 0xe7d3fbc8);
      a = md5Gg(a, b, c, d, x[9], 5, 0x21e1cde6); d = md5Gg(d, a, b, c, x[14], 9, 0xc33707d6);
      c = md5Gg(c, d, a, b, x[3], 14, 0xf4d50d87); b = md5Gg(b, c, d, a, x[8], 20, 0x455a14ed);
      a = md5Gg(a, b, c, d, x[13], 5, 0xa9e3e905); d = md5Gg(d, a, b, c, x[2], 9, 0xfcefa3f8);
      c = md5Gg(c, d, a, b, x[7], 14, 0x676f02d9); b = md5Gg(b, c, d, a, x[12], 20, 0x8d2a4c8a);
      a = md5Hh(a, b, c, d, x[5], 4, 0xfffa3942); d = md5Hh(d, a, b, c, x[8], 11, 0x8771f681);
      c = md5Hh(c, d, a, b, x[11], 16, 0x6d9d6122); b = md5Hh(b, c, d, a, x[14], 23, 0xfde5380c);
      a = md5Hh(a, b, c, d, x[1], 4, 0xa4beea44); d = md5Hh(d, a, b, c, x[4], 11, 0x4bdecfa9);
      c = md5Hh(c, d, a, b, x[7], 16, 0xf6bb4b60); b = md5Hh(b, c, d, a, x[10], 23, 0xbebfbc70);
      a = md5Hh(a, b, c, d, x[13], 4, 0x289b7ec6); d = md5Hh(d, a, b, c, x[0], 11, 0xeaa127fa);
      c = md5Hh(c, d, a, b, x[3], 16, 0xd4ef3085); b = md5Hh(b, c, d, a, x[6], 23, 0x04881d05);
      a = md5Hh(a, b, c, d, x[9], 4, 0xd9d4d039); d = md5Hh(d, a, b, c, x[12], 11, 0xe6db99e5);
      c = md5Hh(c, d, a, b, x[15], 16, 0x1fa27cf8); b = md5Hh(b, c, d, a, x[2], 23, 0xc4ac5665);
      a = md5Ii(a, b, c, d, x[0], 6, 0xf4292244); d = md5Ii(d, a, b, c, x[7], 10, 0x432aff97);
      c = md5Ii(c, d, a, b, x[14], 15, 0xab9423a7); b = md5Ii(b, c, d, a, x[5], 21, 0xfc93a039);
      a = md5Ii(a, b, c, d, x[12], 6, 0x655b59c3); d = md5Ii(d, a, b, c, x[3], 10, 0x8f0ccc92);
      c = md5Ii(c, d, a, b, x[10], 15, 0xffeff47d); b = md5Ii(b, c, d, a, x[1], 21, 0x85845dd1);
      a = md5Ii(a, b, c, d, x[8], 6, 0x6fa87e4f); d = md5Ii(d, a, b, c, x[15], 10, 0xfe2ce6e0);
      c = md5Ii(c, d, a, b, x[6], 15, 0xa3014314); b = md5Ii(b, c, d, a, x[13], 21, 0x4e0811a1);
      a = md5Ii(a, b, c, d, x[4], 6, 0xf7537e82); d = md5Ii(d, a, b, c, x[11], 10, 0xbd3af235);
      c = md5Ii(c, d, a, b, x[2], 15, 0x2ad7d2bb); b = md5Ii(b, c, d, a, x[9], 21, 0xeb86d391);
      a0 = md5Add(a0, a); b0 = md5Add(b0, b); c0 = md5Add(c0, c); d0 = md5Add(d0, d);
    }
    var out = new Uint8Array(16);
    [a0, b0, c0, d0].forEach(function (v, i) {
      out[i * 4] = v & 0xff; out[i * 4 + 1] = (v >>> 8) & 0xff;
      out[i * 4 + 2] = (v >>> 16) & 0xff; out[i * 4 + 3] = (v >>> 24) & 0xff;
    });
    return out;
  }
  function md5Hex(s) {
    if (s == null) s = "";
    if (!wellFormed(String(s))) throw err("MD5", "輸入含有未成對的代理字元，無法無損轉成 UTF-8。");
    return hex(md5Bytes(utf8(String(s))), false);
  }
  function normEncryptType(v) {
    var s = String(v == null || v === "" ? "sha256" : v).toLowerCase();
    if (s === "md5" || s === "0") return "md5";
    return "sha256";
  }

  /* ---------- CheckMacValue 計算 ---------- */
  var MASK = "●●●●●●●●";
  function cmpKey(a, b) { var x = a.toLowerCase(), y = b.toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; }
  // 共用檢查：重複名稱、CheckMacValue、空白、型別
  function checkParams(params, encryptType) {
    var algo = normEncryptType(encryptType);
    var errors = [], warnings = [], kept = [], excluded = [], seen = Object.create(null), seenCi = Object.create(null);
    params.forEach(function (p) {
      if (typeof p.key !== "string" || typeof p.value !== "string") { errors.push("參數名稱與值必須是文字。"); return; }
      if (!wellFormed(p.key) || !wellFormed(p.value)) { errors.push("參數 " + (wellFormed(p.key) ? p.key : "(名稱含無效字元)") + " 含有未成對的代理字元，無法無損轉成 UTF-8。"); return; }
      if (seen[p.key]) { errors.push("參數名稱 " + p.key + " 重複出現。綠界的參數名稱不會重複，本工具不會自動選擇其中一個值，請刪除多餘的那一筆。"); return; }
      var lk = p.key.toLowerCase();
      if (seenCi[lk]) { errors.push("參數名稱 " + p.key + " 與 " + seenCi[lk] + " 只差在大小寫。計算時名稱會轉成小寫，兩者無法區分，請確認實際送出的參數。"); return; }
      seen[p.key] = 1; seenCi[lk] = p.key;
      if (lk === "checkmacvalue") { excluded.push(p); return; }
      if (/^\s|\s$/.test(p.key)) warnings.push("參數名稱 " + JSON.stringify(p.key) + " 前後含有空白，已依原樣計算；綠界的參數名稱不含空白。");
      else if (/[^\x21-\x7e]/.test(p.key)) warnings.push("參數名稱 " + p.key + " 含有英數字以外的字元，請確認名稱是否正確。");
      if (/^\s|\s$/.test(p.value)) warnings.push("參數 " + p.key + " 的值前後含有空白，已依原樣計算（不會自動刪除）。");
      kept.push(p);
    });
    var et = kept.filter(function (p) { return p.key === "EncryptType"; })[0];
    if (et && algo === "sha256" && et.value !== "1") warnings.push("EncryptType 不是 1。SHA-256 檢查碼對應 EncryptType=1；若要計算物流等 MD5 檢查碼，請改選 MD5。");
    if (et && algo === "md5" && et.value === "1") warnings.push("EncryptType 是 1，但目前選擇 MD5。全方位金流目前使用 SHA256；MD5 用於綠界物流等仍採 MD5 的 API。");
    if (!kept.length && !errors.length) errors.push("沒有可計算的參數。");
    return { errors: errors, warnings: warnings, kept: kept, excluded: excluded };
  }
  async function checkMacValue(params, hashKey, hashIV, encryptType) {
    var algo = normEncryptType(encryptType);
    var s = subtle();
    if (algo === "sha256" && !s) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var chk = checkParams(params, algo);
    var errors = chk.errors.slice(), warnings = chk.warnings.slice();
    if (typeof hashKey !== "string" || hashKey === "") errors.push("請輸入 HashKey。");
    if (typeof hashIV !== "string" || hashIV === "") errors.push("請輸入 HashIV。");
    [["HashKey", hashKey], ["HashIV", hashIV]].forEach(function (x) {
      if (!x[1]) return;
      if (!wellFormed(x[1])) errors.push(x[0] + " 含有無效字元。");
      else if (/^\s|\s$/.test(x[1])) warnings.push(x[0] + " 前後含有空白，已依原樣使用（不會自動刪除）。");
      else if (x[1].length !== 16) warnings.push(x[0] + " 長度是 " + x[1].length + " 個字元；綠界提供的金鑰通常是 16 個字元，請確認是否複製完整。");
    });
    if (errors.length) return { ok: false, errors: errors, warnings: warnings };
    var sorted = chk.kept.slice().sort(function (a, b) { return cmpKey(a.key, b.key); });
    var joined = sorted.map(function (p) { return p.key + "=" + p.value; }).join("&");
    var combined = "HashKey=" + hashKey + "&" + joined + "&HashIV=" + hashIV;
    var encoded = ecpayUrlEncode(combined);
    var lowered = encoded.toLowerCase();
    var hashLower;
    if (algo === "md5") hashLower = md5Hex(lowered);
    else {
      var digest = new Uint8Array(await s.digest("SHA-256", utf8(lowered)));
      hashLower = hex(digest, false);
    }
    // 遮蔽版本：依相同結構組出，金鑰位置改成 ●（不用字串取代，避免金鑰剛好出現在參數值時漏遮）
    var encMid = ecpayUrlEncode("&" + joined + "&HashIV=");
    var combinedMasked = "HashKey=" + MASK + "&" + joined + "&HashIV=" + MASK;
    var encodedMasked = ecpayUrlEncode("HashKey=") + MASK + encMid + MASK;
    var loweredMasked = ecpayUrlEncode("HashKey=").toLowerCase() + MASK + encMid.toLowerCase() + MASK;
    return {
      ok: true, errors: [], warnings: warnings, encryptType: algo,
      hashAlgo: algo === "md5" ? "MD5" : "SHA256",
      original: chk.kept.map(function (p) { return { key: p.key, value: p.value }; }),
      excluded: chk.excluded.map(function (p) { return { key: p.key, value: p.value }; }),
      sorted: sorted.map(function (p) { return { key: p.key, value: p.value }; }),
      joined: joined, combined: combined, encoded: encoded, lowered: lowered,
      combinedMasked: combinedMasked, encodedMasked: encodedMasked, loweredMasked: loweredMasked,
      hashLower: hashLower, checkMacValue: hashLower.toUpperCase()
    };
  }
  function compareCheckMac(computed, supplied, encryptType) {
    // 未指定演算法時維持既有 SHA-256（64 字元）提示；CMV 畫面會傳入目前選擇的 SHA256／MD5。
    var algo = encryptType == null || encryptType === "" ? "sha256" : normEncryptType(encryptType);
    var expectLen = algo === "md5" ? 32 : 64;
    var algoName = algo === "md5" ? "MD5" : "SHA-256";
    var s = String(supplied == null ? "" : supplied);
    var t = s.trim();
    var notes = [];
    if (t !== s) notes.push("待驗證值前後有空白，比對時已忽略。");
    if (!t) return { status: "empty", notes: ["沒有輸入待驗證的 CheckMacValue。"] };
    if (!/^[0-9A-Fa-f]+$/.test(t)) notes.push("待驗證值含有十六進位以外的字元，可能複製時多了其他文字或被編碼。");
    else if (t.length !== expectLen) notes.push("待驗證值長度是 " + t.length + " 個字元；" + algoName + " 檢查碼應為 " + expectLen + " 個十六進位字元" + (algo !== "md5" && t.length === 32 ? "（32 個字元通常是 MD5 檢查碼，例如綠界物流等仍採 MD5 的 API）" : "") + (algo === "md5" && t.length === 64 ? "（64 個字元通常是 SHA-256 檢查碼；全方位金流目前使用 SHA256）" : "") + "。");
    var match = t.toUpperCase() === String(computed || "").toUpperCase();
    if (match && t !== String(computed || "").toUpperCase()) notes.push("內容一致，但待驗證值不是全大寫；綠界規格的 CheckMacValue 為大寫。");
    return { status: match ? "match" : "mismatch", notes: notes, supplied: t };
  }

  /* ---------- AES（綠界 B2C 電子發票 Data） ---------- */
  function keyInfo(s) { var b = s ? utf8(s).length : 0; return { chars: s ? Array.from(s).length : 0, bytes: b, ok: b === 16 && wellFormed(s || ""), ascii: !/[^\x20-\x7e]/.test(s || "") }; }
  function keyErrors(hashKey, hashIV) {
    var out = [];
    [["HashKey", hashKey], ["HashIV", hashIV]].forEach(function (x) {
      var v = x[1];
      if (!v) { out.push("請輸入 " + x[0] + "。"); return; }
      if (!wellFormed(v)) { out.push(x[0] + " 含有無效字元。"); return; }
      var k = keyInfo(v);
      if (k.bytes !== 16) out.push(x[0] + " 必須剛好是 16 個位元組（AES-128）；目前是 " + k.chars + " 個字元、" + k.bytes + " 個 UTF-8 位元組。本工具不會自動補齊或截斷。");
    });
    return out;
  }
  function keyWarnings(hashKey, hashIV) {
    var out = [];
    [["HashKey", hashKey], ["HashIV", hashIV]].forEach(function (x) {
      if (x[1] && keyInfo(x[1]).bytes === 16 && !keyInfo(x[1]).ascii) out.push(x[0] + " 含有非 ASCII 字元；綠界提供的金鑰是英數字，請確認是否輸入正確。");
      if (x[1] && /^\s|\s$/.test(x[1])) out.push(x[0] + " 前後含有空白，已依原樣使用。");
    });
    return out;
  }
  async function importAes(keyStr, usage) {
    return subtle().importKey("raw", utf8(keyStr), { name: "AES-CBC" }, false, [usage]);
  }
  function b64encode(bytes) {
    var s = "";
    for (var i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(s);
  }
  function b64decodeStrict(input) {
    var warnings = [];
    var t = input.replace(/[\t\n\r ]+/g, "");
    if (t !== input) warnings.push("已忽略密文中的空白與換行（Base64 本身不含空白）。");
    if (!t) throw err("B64_EMPTY", "沒有輸入 Data 密文。");
    if (/%[0-9A-Fa-f]{2}/.test(t)) throw err("B64_URLENC", "密文含有 %xx，看起來經過 URL Encode。請先還原成 Base64 再解密。");
    if (/[-_]/.test(t) && !/[+/]/.test(t)) throw err("B64_URLSAFE", "密文含有 - 或 _，看起來是 URL-safe Base64；綠界 Data 使用標準 Base64（+ 與 /）。");
    if (!/^[A-Za-z0-9+/]*={0,2}$/.test(t)) throw err("B64_CHARS", "密文含有 Base64 以外的字元，或 = 不在結尾。");
    if (t.length % 4 !== 0) throw err("B64_LEN", "Base64 長度是 " + t.length + " 個字元，不是 4 的倍數，可能複製不完整。");
    var bin;
    try { bin = atob(t); } catch (e) { throw err("B64_DECODE", "Base64 解碼失敗。"); }
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    if (b64encode(out) !== t) throw err("B64_NONCANON", "Base64 結尾的填充位元不正確，可能被修改或截斷。");
    return { bytes: out, warnings: warnings, normalized: t };
  }
  async function aesEncrypt(plain, hashKey, hashIV, upper) {
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = keyErrors(hashKey, hashIV), warnings = keyWarnings(hashKey, hashIV);
    var pj = parseJson(plain || "");
    if (!pj.ok) errors.push(jsonErrorText(pj));
    else {
      if (pj.root.type !== "object") warnings.push("JSON 最外層不是物件；綠界電子發票的 Data 是 JSON 物件。");
      if (pj.dupKeys.length) warnings.push("JSON 有重複的鍵：" + pj.dupKeys.join("、") + "。多數程式解析時只會保留最後一個值，請確認。");
      if (pj.lossyNumbers.length) warnings.push("下列欄位的數值在 JavaScript 等語言解析時會被改寫（例如超過 2^53 的整數、1.0、1e3）：" + pj.lossyNumbers.join("、") + "。本工具加密的是原文，未改寫；識別碼請用字串。");
      if (pj.loneSurrogates.length) errors.push("JSON 含有未成對的 \\u 代理字元，無法無損轉成 UTF-8。");
    }
    if (plain && !wellFormed(plain)) errors.push("明文含有無效字元，無法無損轉成 UTF-8。");
    if (errors.length) return { ok: false, errors: errors, warnings: warnings };
    var encoded = invoiceUrlEncode(plain, !!upper);
    var key = await importAes(hashKey, "encrypt");
    // Web Crypto 的 AES-CBC 會自動套用 PKCS#7 填充，這裡不再自行填充
    var ct = new Uint8Array(await subtle().encrypt({ name: "AES-CBC", iv: utf8(hashIV) }, key, utf8(encoded)));
    return { ok: true, errors: [], warnings: warnings, encoded: encoded, encodedBytes: utf8(encoded).length, cipherBytes: ct.length, data: b64encode(ct), jsonRootType: pj.root.type };
  }
  async function aesDecrypt(data, hashKey, hashIV) {
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = keyErrors(hashKey, hashIV), warnings = keyWarnings(hashKey, hashIV), steps = {};
    var dec;
    try { dec = b64decodeStrict(data || ""); warnings = warnings.concat(dec.warnings); }
    catch (e) { errors.push(e.message); }
    if (dec) {
      steps.cipherBytes = dec.bytes.length;
      if (dec.bytes.length === 0) errors.push("密文解碼後是空的。");
      else if (dec.bytes.length % 16 !== 0) errors.push("密文解碼後是 " + dec.bytes.length + " 個位元組，不是 16 的倍數；AES-CBC 密文長度一定是 16 的倍數，可能被截斷或不是本規格的密文。");
    }
    if (errors.length) return { ok: false, stage: "input", errors: errors, warnings: warnings, steps: steps };
    var key = await importAes(hashKey, "decrypt"), plainBytes;
    try {
      plainBytes = new Uint8Array(await subtle().decrypt({ name: "AES-CBC", iv: utf8(hashIV) }, key, dec.bytes));
    } catch (e) {
      return { ok: false, stage: "padding", steps: steps, warnings: warnings, errors: ["AES 解密失敗：PKCS#7 填充檢查不通過。可能原因包括 HashKey 不正確、密文損毀或被截斷、或這份資料不是以 AES-128-CBC／PKCS7 加密；Web Crypto 無法分辨是哪一種。"] };
    }
    steps.plainBytes = plainBytes.length;
    var urlText;
    try { urlText = utf8DecodeFatal(plainBytes, "AES_UTF8", ""); }
    catch (e) {
      return { ok: false, stage: "utf8", steps: steps, warnings: warnings, errors: ["AES 解密完成且填充正確，但結果不是有效的 UTF-8 文字。可能原因包括 HashIV 或 HashKey 不正確（IV 錯誤只會破壞前 16 個位元組）、或原始資料不是文字；無法從結果判定是哪一種。"] };
    }
    steps.urlEncoded = urlText;
    steps.percentCase = percentCase(urlText);
    if (/[^A-Za-z0-9\-_.!*()~'%+]/.test(urlText)) warnings.push("解密結果含有 URL Encode 後不應出現的字元（例如空白、引號或中文），原文可能沒有先 URL Encode；URL Decode 的結果可能與原文不同（例如 + 會變成空白）。");
    var text;
    try { text = urlDecode(urlText); }
    catch (e) { return { ok: false, stage: "urldecode", steps: steps, warnings: warnings, errors: [e.code === "URL_DECODE" ? "URL Decode 失敗：" + e.message : "URL Decode 失敗：解碼後的位元組不是有效的 UTF-8 文字。"] }; }
    var pj = parseJson(text);
    var res = { ok: true, stage: "done", errors: [], warnings: warnings, steps: steps, text: text, json: pj.ok, jsonError: pj.ok ? "" : jsonErrorText(pj) };
    if (pj.ok && pj.dupKeys.length) res.warnings.push("解密出的 JSON 有重複的鍵：" + pj.dupKeys.join("、") + "。");
    if (pj.ok && pj.lossyNumbers.length) res.warnings.push("解密出的 JSON 中，下列欄位的數值在 JavaScript 等語言解析時會被改寫：" + pj.lossyNumbers.join("、") + "。原始文字未改動。");
    return res;
  }

  /* ---------- 由使用者主動觸發的 JSON 格式化／壓縮（保留數值原文與鍵順序） ---------- */
  function fmtNode(node, indent, level) {
    var pad = indent ? "\n" + indent.repeat(level + 1) : "", end = indent ? "\n" + indent.repeat(level) : "", sep = indent ? ": " : ":";
    if (node.type === "object") {
      if (!node.members.length) return "{}";
      return "{" + node.members.map(function (m) { return pad + m.keyRaw + sep + fmtNode(m.value, indent, level + 1); }).join(",") + end + "}";
    }
    if (node.type === "array") {
      if (!node.items.length) return "[]";
      return "[" + node.items.map(function (v) { return pad + fmtNode(v, indent, level + 1); }).join(",") + end + "]";
    }
    return node.raw;
  }
  function formatJson(text, indent) {
    var r = parseJson(text);
    if (!r.ok) return { ok: false, error: jsonErrorText(r) };
    return {
      ok: true,
      text: fmtNode(r.root, indent == null ? "  " : indent, 0),
      dupKeys: r.dupKeys || [],
      lossyNumbers: r.lossyNumbers || [],
      loneSurrogates: r.loneSurrogates || []
    };
  }
  function minifyJson(text) {
    return formatJson(text, "");
  }

  /* ---------- URL Encode／Decode（多規格） ----------
     URI Component：encodeURIComponent／decodeURIComponent。
     Form：application/x-www-form-urlencoded（空白→+）。
     綠界／發票：重用 ecpayUrlEncode／invoiceUrlEncode；Decode 用 urlDecode。
     非法百分比編碼必須丟錯，不可默默吞掉。 */
  var JSON_MAX_CHARS = 512 * 1024;
  var URL_MAX_CHARS = 256 * 1024;
  function uriComponentEncode(s) {
    if (s == null) s = "";
    if (!wellFormed(s)) throw err("URI_ENCODE", "輸入含有未成對的代理字元，無法無損編碼。");
    return encodeURIComponent(s);
  }
  function uriComponentDecode(s) {
    if (s == null) s = "";
    try { return decodeURIComponent(s); }
    catch (e) { throw err("URI_DECODE", "含有不完整或非法的百分比編碼（例如 % 後面不是兩位十六進位），無法 Decode。"); }
  }
  function formUrlEncode(s) {
    if (s == null) s = "";
    if (!wellFormed(s)) throw err("FORM_ENCODE", "輸入含有未成對的代理字元，無法無損編碼。");
    // WHATWG application/x-www-form-urlencoded：只保留 A-Z a-z 0-9 * - . _；空白→+，其餘（含 ! ' ( ) ~）一律百分比編碼
    return encodeURIComponent(s).replace(/%20/g, "+").replace(/[!'()~]/g, function (c) {
      return "%" + c.charCodeAt(0).toString(16).toUpperCase();
    });
  }
  function formUrlDecode(s) {
    if (s == null) s = "";
    try { return decodeURIComponent(String(s).replace(/\+/g, "%20")); }
    catch (e) { throw err("FORM_DECODE", "含有不完整或非法的百分比編碼，無法 Decode。"); }
  }
  function urlCodecTransform(mode, direction, text, opts) {
    opts = opts || {};
    var t = text == null ? "" : String(text);
    if (t.length > URL_MAX_CHARS) {
      return { ok: false, errors: ["輸入超過 " + URL_MAX_CHARS + " 字元上限，請縮短後再試。"], warnings: [], text: "" };
    }
    var warnings = [];
    // 未成對的代理字元（lone surrogate）在 UTF-8 轉換時會被靜默換成 U+FFFD，所有模式、兩個方向一律拒絕
    if (!wellFormed(t)) {
      return { ok: false, errors: ["輸入含有未成對的代理字元（無效的 Unicode），無法無損轉換。"], warnings: [], text: "" };
    }
    try {
      var out = "";
      if (mode === "uri") {
        out = direction === "decode" ? uriComponentDecode(t) : uriComponentEncode(t);
      } else if (mode === "form") {
        out = direction === "decode" ? formUrlDecode(t) : formUrlEncode(t);
      } else if (mode === "ecpay") {
        if (direction === "decode") {
          out = urlDecode(t);
          warnings.push("此模式只解碼綠界 .NET URL Encode 階段的結果，不是完整 CheckMacValue 還原。完整演算法另含「整串轉小寫」等不可逆步驟。");
        } else {
          out = ecpayUrlEncode(t);
          warnings.push("此結果只是 CheckMacValue 計算中的 URL Encode 階段，不是完整檢查碼。完整流程還需參數排序、加 HashKey／HashIV、轉小寫與 SHA-256。");
        }
      } else if (mode === "invoice") {
        if (direction === "decode") out = urlDecode(t);
        else out = invoiceUrlEncode(t, opts.upper !== false);
      } else {
        return { ok: false, errors: ["未知的編碼模式。"], warnings: [], text: "" };
      }
      return { ok: true, text: out, errors: [], warnings: warnings };
    } catch (e) {
      return { ok: false, errors: [e && e.message ? e.message : "轉換失敗。"], warnings: warnings, text: "" };
    }
  }

  /* ---------- 藍新 MPG TradeInfo／TradeSha（AES-256-CBC、32-byte PKCS7 風格填充、Hex） ----------
     官方文件：MPG 技術串接手冊（文件版本 MPG_1.1.1，程式版本 1.6；查閱 2026-12-16）。
     與綠界電子發票差異：金鑰 32／16 位元組、密文為小寫十六進位、填充 blocksize=32、不做綠界 .NET 編碼規則。
     Web Crypto 的 AES-CBC 一律再套一層 16-byte PKCS7；加密後剝除最後區塊、解密前補上假填充區塊，以對齊官方 OPENSSL_ZERO_PADDING。 */
  function keyInfoBytes(s, need) {
    var b = s ? utf8(s).length : 0;
    return { chars: s ? Array.from(s).length : 0, bytes: b, ok: b === need && wellFormed(s || ""), ascii: !/[^\x20-\x7e]/.test(s || "") };
  }
  function newebKeyErrors(hashKey, hashIV) {
    var out = [];
    [["HashKey", hashKey, 32], ["HashIV", hashIV, 16]].forEach(function (x) {
      var v = x[1], need = x[2];
      if (!v) { out.push("請輸入 " + x[0] + "。"); return; }
      if (!wellFormed(v)) { out.push(x[0] + " 含有無效字元。"); return; }
      var k = keyInfoBytes(v, need);
      if (k.bytes !== need) out.push(x[0] + " 必須剛好是 " + need + " 個位元組（藍新 AES-256）；目前是 " + k.chars + " 個字元、" + k.bytes + " 個 UTF-8 位元組。本工具不會自動補齊或截斷。");
    });
    return out;
  }
  function newebKeyWarnings(hashKey, hashIV) {
    var out = [];
    [["HashKey", hashKey, 32], ["HashIV", hashIV, 16]].forEach(function (x) {
      if (x[1] && keyInfoBytes(x[1], x[2]).bytes === x[2] && !keyInfoBytes(x[1], x[2]).ascii) out.push(x[0] + " 含有非 ASCII 字元；藍新提供的金鑰是英數字，請確認是否輸入正確。");
      if (x[1] && /^\s|\s$/.test(x[1])) out.push(x[0] + " 前後含有空白，已依原樣使用。");
    });
    return out;
  }
  function padPkcs7Custom(bytes, blockSize) {
    var pad = blockSize - (bytes.length % blockSize);
    var out = new Uint8Array(bytes.length + pad);
    out.set(bytes);
    out.fill(pad, bytes.length);
    return out;
  }
  function stripPkcs7Custom(bytes, blockSize) {
    if (!bytes.length) throw err("PAD_EMPTY", "解密結果是空的，無法檢查填充。");
    var pad = bytes[bytes.length - 1];
    if (pad < 1 || pad > blockSize) throw err("PAD_RANGE", "填充長度是 " + pad + "，不在 1～" + blockSize + " 範圍內。");
    if (bytes.length < pad) throw err("PAD_LEN", "填充長度大於資料長度。");
    for (var i = 0; i < pad; i++) {
      if (bytes[bytes.length - 1 - i] !== pad) throw err("PAD_MISMATCH", "填充位元組不一致。");
    }
    return bytes.subarray(0, bytes.length - pad);
  }
  async function importAes256(keyStr, usage) {
    return subtle().importKey("raw", utf8(keyStr), { name: "AES-CBC" }, false, [usage]);
  }
  function hexDecodeStrict(input) {
    var warnings = [];
    var t = String(input || "").replace(/[\t\n\r ]+/g, "");
    if (t !== String(input || "")) warnings.push("已忽略密文中的空白與換行。");
    if (!t) throw err("HEX_EMPTY", "沒有輸入 TradeInfo 密文。");
    if (/[^0-9A-Fa-f]/.test(t)) throw err("HEX_CHARS", "密文含有十六進位以外的字元。");
    if (t.length % 2 !== 0) throw err("HEX_LEN_ODD", "十六進位密文長度是奇數，可能複製不完整。");
    var out = new Uint8Array(t.length / 2);
    for (var i = 0; i < out.length; i++) out[i] = parseInt(t.substr(i * 2, 2), 16);
    return { bytes: out, warnings: warnings, normalized: t.toLowerCase(), originalCase: t };
  }
  // PHP http_build_query 風格：鍵與值各自做 PHP urlencode（等同 invoiceUrlEncode 大寫 %XX），保留輸入順序，不重排。
  function buildPhpQuery(params) {
    return params.map(function (p) {
      return invoiceUrlEncode(p.key, true) + "=" + invoiceUrlEncode(p.value, true);
    }).join("&");
  }
  function paramsForNeweb(params) {
    var errors = [], warnings = [], kept = [], seen = Object.create(null);
    params.forEach(function (p) {
      if (typeof p.key !== "string" || typeof p.value !== "string") { errors.push("參數名稱與值必須是文字。"); return; }
      if (!wellFormed(p.key) || !wellFormed(p.value)) { errors.push("參數 " + (wellFormed(p.key) ? p.key : "(名稱含無效字元)") + " 含有未成對的代理字元。"); return; }
      if (seen[p.key]) { errors.push("參數名稱 " + p.key + " 重複出現。本工具不會自動選擇其中一個值。"); return; }
      seen[p.key] = 1;
      if (/^\s|\s$/.test(p.key)) warnings.push("參數名稱前後含有空白，已依原樣編碼。");
      if (/^\s|\s$/.test(p.value)) warnings.push("參數 " + p.key + " 的值前後含有空白，已依原樣編碼。");
      kept.push(p);
    });
    if (!kept.length && !errors.length) errors.push("沒有可加密的交易參數。");
    return { errors: errors, warnings: warnings, kept: kept };
  }
  async function tradeInfoEncrypt(params, hashKey, hashIV) {
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = newebKeyErrors(hashKey, hashIV), warnings = newebKeyWarnings(hashKey, hashIV);
    var chk = paramsForNeweb(params);
    errors = errors.concat(chk.errors); warnings = warnings.concat(chk.warnings);
    if (errors.length) return { ok: false, errors: errors, warnings: warnings };
    var query = buildPhpQuery(chk.kept);
    var padded = padPkcs7Custom(utf8(query), 32);
    var key = await importAes256(hashKey, "encrypt");
    var full = new Uint8Array(await subtle().encrypt({ name: "AES-CBC", iv: utf8(hashIV) }, key, padded));
    // 剝除 Web Crypto 自動追加的 16-byte PKCS7 區塊，對齊官方 ZERO_PADDING 輸出
    if (full.length < 16) return { ok: false, errors: ["AES 加密結果異常短。"], warnings: warnings };
    var ct = full.subarray(0, full.length - 16);
    return {
      ok: true, errors: [], warnings: warnings,
      original: chk.kept.map(function (p) { return { key: p.key, value: p.value }; }),
      query: query, queryBytes: utf8(query).length, paddedBytes: padded.length,
      cipherBytes: ct.length, tradeInfo: hex(ct, false)
    };
  }
  async function tradeInfoDecrypt(tradeInfoHex, hashKey, hashIV) {
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = newebKeyErrors(hashKey, hashIV), warnings = newebKeyWarnings(hashKey, hashIV), steps = {};
    var dec;
    try { dec = hexDecodeStrict(tradeInfoHex); warnings = warnings.concat(dec.warnings); }
    catch (e) { errors.push(e.message); }
    if (dec) {
      steps.cipherBytes = dec.bytes.length;
      if (dec.bytes.length === 0) errors.push("密文解碼後是空的。");
      else if (dec.bytes.length % 16 !== 0) errors.push("密文解碼後是 " + dec.bytes.length + " 個位元組，不是 16 的倍數；AES-CBC 密文長度一定是 16 的倍數。");
      if (dec.originalCase !== dec.normalized) warnings.push("密文含有大寫十六進位字母；藍新範例輸出為小寫，已依原樣解碼。");
    }
    if (errors.length) return { ok: false, stage: "input", errors: errors, warnings: warnings, steps: steps };
    var keyEnc = await importAes256(hashKey, "encrypt");
    var keyDec = await importAes256(hashKey, "decrypt");
    // 補上一個以最後密文區塊為 IV、內容為 16×0x10 的加密區塊，讓 Web Crypto 的 PKCS7 檢查通過
    var last = dec.bytes.subarray(dec.bytes.length - 16);
    var padPlain = new Uint8Array(16); padPlain.fill(16);
    var encPad = new Uint8Array(await subtle().encrypt({ name: "AES-CBC", iv: last }, keyEnc, padPlain));
    var full = new Uint8Array(dec.bytes.length + 16);
    full.set(dec.bytes); full.set(encPad.subarray(0, 16), dec.bytes.length);
    var plainPadded;
    try {
      plainPadded = new Uint8Array(await subtle().decrypt({ name: "AES-CBC", iv: utf8(hashIV) }, keyDec, full));
    } catch (e) {
      return { ok: false, stage: "aes", steps: steps, warnings: warnings, errors: ["AES 解密失敗。可能原因包括 HashKey／HashIV 不正確、密文損毀，或不是藍新 MPG AES-256-CBC 密文。"] };
    }
    steps.paddedBytes = plainPadded.length;
    var plainBytes;
    try { plainBytes = stripPkcs7Custom(plainPadded, 32); }
    catch (e) {
      return { ok: false, stage: "padding", steps: steps, warnings: warnings, errors: ["AES 解密完成，但 32-byte 填充檢查失敗：" + e.message] };
    }
    steps.plainBytes = plainBytes.length;
    var text;
    try { text = utf8DecodeFatal(plainBytes, "AES_UTF8", ""); }
    catch (e) {
      return { ok: false, stage: "utf8", steps: steps, warnings: warnings, errors: ["AES 解密與填充正確，但結果不是有效的 UTF-8 文字。"] };
    }
    steps.raw = text;
    // 回傳明文可能是 URL 編碼參數或 JSON；依實際內容判斷，不強制假設
    var asJson = parseJson(text);
    var asForm = null;
    if (!asJson.ok && text.indexOf("=") >= 0) {
      asForm = paramsFromForm(text);
    }
    var res = {
      ok: true, stage: "done", errors: [], warnings: warnings, steps: steps, text: text,
      json: asJson.ok, jsonError: asJson.ok ? "" : (asJson.error ? jsonErrorText(asJson) : ""),
      form: asForm && !asForm.errors.length ? asForm.params : null,
      formErrors: asForm ? asForm.errors : [], formWarnings: asForm ? asForm.warnings : []
    };
    if (asForm && asForm.warnings.length) res.warnings = res.warnings.concat(asForm.warnings);
    if (!asJson.ok && !(asForm && !asForm.errors.length)) {
      res.warnings.push("解密結果既不是有效 JSON，也無法完整解析成表單字串；已顯示原始文字。");
    }
    return res;
  }
  async function tradeSha(tradeInfo, hashKey, hashIV) {
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = newebKeyErrors(hashKey, hashIV), warnings = newebKeyWarnings(hashKey, hashIV);
    if (typeof tradeInfo !== "string" || tradeInfo === "") errors.push("請輸入 TradeInfo。");
    else if (!wellFormed(tradeInfo)) errors.push("TradeInfo 含有無效字元。");
    else if (/^\s|\s$/.test(tradeInfo)) warnings.push("TradeInfo 前後含有空白，已依原樣計算（不會自動刪除或改寫大小寫）。");
    if (errors.length) return { ok: false, errors: errors, warnings: warnings };
    // 保留 TradeInfo 原文；規格為 HashKey={key}&{TradeInfo}&HashIV={iv}，不做綠界式排序或整串 URL Encode／轉小寫
    var combined = "HashKey=" + hashKey + "&" + tradeInfo + "&HashIV=" + hashIV;
    var combinedMasked = "HashKey=" + MASK + "&" + tradeInfo + "&HashIV=" + MASK;
    var digest = new Uint8Array(await subtle().digest("SHA-256", utf8(combined)));
    var lower = hex(digest, false);
    return {
      ok: true, errors: [], warnings: warnings,
      tradeInfo: tradeInfo, combined: combined, combinedMasked: combinedMasked,
      hashLower: lower, tradeSha: lower.toUpperCase()
    };
  }
  function compareTradeSha(computed, supplied) {
    var s = String(supplied == null ? "" : supplied);
    var t = s.trim();
    var notes = [];
    if (t !== s) notes.push("待驗證值前後有空白，比對時已忽略。");
    if (!t) return { status: "empty", notes: ["沒有輸入待驗證的 TradeSha。"], supplied: t };
    if (!/^[0-9A-Fa-f]+$/.test(t)) notes.push("待驗證值含有十六進位以外的字元。");
    else if (t.length !== 64) notes.push("待驗證值長度是 " + t.length + " 個字元；SHA-256 應為 64 個十六進位字元。");
    var match = t.toUpperCase() === computed.toUpperCase();
    if (match && t !== computed.toUpperCase()) notes.push("內容一致，但待驗證值不是全大寫；藍新規格的 TradeSha 為大寫。");
    return { status: match ? "match" : "mismatch", notes: notes, supplied: t };
  }

  /* ---------- 綠界 B2C 一般開立發票 API 封包（本機產生，不送出） ---------- */
  var INV_ENDPOINTS = {
    stage: "https://einvoice-stage.ecpay.com.tw/B2CInvoice/Issue",
    prod: "https://einvoice.ecpay.com.tw/B2CInvoice/Issue"
  };
  function unixTimestampNow() {
    // Unix 秒；不得再加 GMT+8 偏移。官方「GMT+8」指主機時區校正後的當下時間，不是 timestamp+28800。
    return Math.floor(Date.now() / 1000);
  }
  function validateInvoiceData(dataObj) {
    var errors = [], warnings = [], covered = [], uncovered = [];
    covered.push("必填：MerchantID、RelateNumber、Print、Donation、TaxType、SalesAmount、InvType、Items");
    covered.push("商品：ItemName、ItemCount、ItemWord、ItemPrice、ItemAmount；混稅時 ItemTaxType");
    covered.push("情境限制：捐贈／統編／載具／列印互相牽制的基本規則");
    covered.push("統編長度 8 碼數字；手機條碼載具 / 開頭 8 碼；愛心碼 3～7 碼數字");
    uncovered.push("綠界伺服器端的統編／愛心碼／手機條碼即時驗證 API");
    uncovered.push("字軌配號、商品服務別、平台商 PlatformID 綁定");
    uncovered.push("特種稅額細項與混稅進階核定條件");
    uncovered.push("實際開立是否被綠界接受（本機格式通過≠伺服器一定接受）");
    if (!dataObj || typeof dataObj !== "object") { errors.push("Data 必須是物件。"); return { errors: errors, warnings: warnings, covered: covered, uncovered: uncovered }; }
    var mid = dataObj.MerchantID, rel = dataObj.RelateNumber;
    if (!mid) errors.push("缺少 MerchantID。");
    else if (String(mid).length > 10) errors.push("MerchantID 超過 10 字元。");
    if (!rel) errors.push("缺少 RelateNumber。");
    else if (String(rel).length > 50) errors.push("RelateNumber 超過 50 字元。");
    var print = String(dataObj.Print == null ? "" : dataObj.Print);
    var donation = String(dataObj.Donation == null ? "" : dataObj.Donation);
    var taxType = String(dataObj.TaxType == null ? "" : dataObj.TaxType);
    var invType = String(dataObj.InvType == null ? "" : dataObj.InvType);
    var carrier = dataObj.CarrierType == null ? "" : String(dataObj.CarrierType);
    var love = dataObj.LoveCode == null ? "" : String(dataObj.LoveCode);
    var cid = dataObj.CustomerIdentifier == null ? "" : String(dataObj.CustomerIdentifier);
    var cnum = dataObj.CarrierNum == null ? "" : String(dataObj.CarrierNum);
    if (print !== "0" && print !== "1") errors.push("Print 必須是 0 或 1。");
    if (donation !== "0" && donation !== "1") errors.push("Donation 必須是 0 或 1。");
    if (!taxType) errors.push("缺少 TaxType。");
    if (!invType) errors.push("缺少 InvType。");
    if (dataObj.SalesAmount == null || dataObj.SalesAmount === "") errors.push("缺少 SalesAmount。");
    else if (!/^-?\d+$/.test(String(dataObj.SalesAmount))) warnings.push("SalesAmount 應為整數；目前值可能無法被綠界接受。");
    if (cid) {
      if (!/^\d{8}$/.test(cid)) errors.push("CustomerIdentifier（統編）必須是 8 碼數字。");
      if (donation === "1") errors.push("有統編時 Donation 不可為 1。");
      if (print === "1" && carrier === "") { /* ok */ }
      else if (print === "1" && carrier && carrier !== "3") errors.push("有統編且 Print=1 時，若使用載具只能用手機條碼（CarrierType=3）。");
      if (print === "0" && carrier === "") errors.push("有統編且 Print=0 時，CarrierType 不可為空。");
    }
    if (donation === "1") {
      if (print !== "0") errors.push("Donation=1 時 Print 必須為 0。");
      if (!love) errors.push("Donation=1 時必須填 LoveCode。");
      else if (!/^\d{3,7}$/.test(love)) errors.push("LoveCode 必須是 3～7 碼數字。");
    }
    if (carrier === "2" && cnum && !/^[A-Z]{2}\d{14}$/.test(cnum)) errors.push("自然人憑證載具編號應為 2 碼大寫英文 + 14 碼數字。");
    if (carrier === "3" && cnum && !/^\/[0-9A-Z+\-.]{7}$/.test(cnum)) errors.push("手機條碼載具應為 / 開頭共 8 碼（0-9A-Z+-.）。");
    if (carrier === "" && cnum) warnings.push("CarrierType 為空時 CarrierNum 應為空字串。");
    if (taxType === "2" || taxType === "9") {
      if (!dataObj.ClearanceMark) warnings.push("TaxType 為零稅率或混稅時，ClearanceMark 通常必填。");
    }
    var items = dataObj.Items;
    if (!Array.isArray(items) || !items.length) errors.push("Items 必須是至少一筆的陣列。");
    else {
      if (items.length > 999) errors.push("Items 最多 999 筆。");
      var sum = 0, sumOk = true;
      items.forEach(function (it, i) {
        var n = i + 1;
        if (!it || typeof it !== "object") { errors.push("第 " + n + " 筆商品不是物件。"); return; }
        if (!it.ItemName) errors.push("第 " + n + " 筆缺少 ItemName。");
        if (it.ItemCount == null) errors.push("第 " + n + " 筆缺少 ItemCount。");
        if (!it.ItemWord) errors.push("第 " + n + " 筆缺少 ItemWord。");
        if (it.ItemPrice == null) errors.push("第 " + n + " 筆缺少 ItemPrice。");
        if (it.ItemAmount == null) errors.push("第 " + n + " 筆缺少 ItemAmount。");
        if (taxType === "9" && (it.ItemTaxType == null || it.ItemTaxType === "")) errors.push("混稅時第 " + n + " 筆必須有 ItemTaxType。");
        var amt = Number(it.ItemAmount);
        if (!isFinite(amt)) sumOk = false;
        else sum += amt;
      });
      if (sumOk && dataObj.SalesAmount != null && Math.round(sum) !== Number(dataObj.SalesAmount)) {
        warnings.push("商品 ItemAmount 加總（四捨五入後 " + Math.round(sum) + "）與 SalesAmount（" + dataObj.SalesAmount + "）不一致。");
      }
    }
    if (!dataObj.CustomerPhone && !dataObj.CustomerEmail) warnings.push("CustomerPhone 與 CustomerEmail 至少應有一個（官方：其中一方為空時另一方必填）。");
    if (print === "1") {
      if (!dataObj.CustomerName) warnings.push("Print=1 時 CustomerName 通常必填。");
      if (!dataObj.CustomerAddr) warnings.push("Print=1 時 CustomerAddr 通常必填。");
    }
    return { errors: errors, warnings: warnings, covered: covered, uncovered: uncovered };
  }
  async function buildInvoiceIssueRequest(opts) {
    // opts: { merchantId, hashKey, hashIV, dataObj|dataJson, env: 'stage'|'prod', timestamp?, urlEncodeUpper? }
    if (!subtle()) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var errors = [], warnings = [];
    var mid = opts.merchantId != null ? String(opts.merchantId) : "";
    if (!mid) errors.push("請輸入 MerchantID。");
    var dataObj = opts.dataObj;
    var dataJson = opts.dataJson;
    if (dataJson != null && dataObj == null) {
      var pj = parseJson(dataJson);
      if (!pj.ok) errors.push(jsonErrorText(pj));
      else if (pj.root.type !== "object") errors.push("Data JSON 最外層必須是物件。");
      else {
        // 保留數值原文：以 JSON.parse 會改寫大整數；此處用 members 重建時數值用 Number（封包顯示另附原始 JSON 字串）
        try { dataObj = JSON.parse(dataJson); } catch (e) { errors.push("Data JSON 無法解析。"); }
        if (pj.lossyNumbers.length) warnings.push("下列欄位的數值在 JavaScript 解析時會被改寫：" + pj.lossyNumbers.join("、") + "。送出時請以字串或確認綠界接受的寫法。");
        if (pj.dupKeys.length) warnings.push("Data JSON 有重複鍵：" + pj.dupKeys.join("、") + "。");
      }
    }
    if (!dataObj) errors.push("請提供發票 Data。");
    if (dataObj && mid && dataObj.MerchantID != null && String(dataObj.MerchantID) !== mid) {
      warnings.push("外層 MerchantID 與 Data.MerchantID 不同；已分別保留，請確認是否刻意為之。");
    }
    if (dataObj && mid && (dataObj.MerchantID == null || dataObj.MerchantID === "")) dataObj.MerchantID = mid;
    var v = dataObj ? validateInvoiceData(dataObj) : { errors: [], warnings: [], covered: [], uncovered: [] };
    errors = errors.concat(v.errors); warnings = warnings.concat(v.warnings);
    var ke = keyErrors(opts.hashKey, opts.hashIV);
    errors = errors.concat(ke); warnings = warnings.concat(keyWarnings(opts.hashKey, opts.hashIV));
    if (errors.length) return { ok: false, errors: errors, warnings: warnings, covered: v.covered, uncovered: v.uncovered };
    var rawJson = dataJson != null ? dataJson : JSON.stringify(dataObj);
    var upper = opts.urlEncodeUpper !== false;
    var enc = await aesEncrypt(rawJson, opts.hashKey, opts.hashIV, upper);
    if (!enc.ok) return { ok: false, errors: enc.errors, warnings: warnings.concat(enc.warnings), covered: v.covered, uncovered: v.uncovered };
    var ts = opts.timestamp != null ? Number(opts.timestamp) : unixTimestampNow();
    if (!isFinite(ts) || ts < 0) return { ok: false, errors: ["Timestamp 必須是非負數字（Unix 秒）。"], warnings: warnings, covered: v.covered, uncovered: v.uncovered };
    var env = opts.env === "prod" ? "prod" : "stage";
    var endpoint = INV_ENDPOINTS[env];
    var request = { MerchantID: mid, RqHeader: { Timestamp: ts }, Data: enc.data };
    return {
      ok: true, errors: [], warnings: warnings.concat(enc.warnings),
      covered: v.covered, uncovered: v.uncovered,
      dataJson: rawJson, encoded: enc.encoded, dataCipher: enc.data,
      merchantId: mid, rqHeader: { Timestamp: ts }, timestamp: ts,
      request: request, requestJson: JSON.stringify(request),
      contentType: "application/json", endpoint: endpoint, env: env
    };
  }

  /* ---------- Webhook Payload 解析（純前端；不執行／不渲染 HTML） ---------- */
  function detectPayloadFormat(text) {
    var t = String(text || "").replace(/^\uFEFF/, "").replace(/^[\s]+|[\s]+$/g, "");
    if (!t) return { format: "empty", detail: "沒有輸入" };
    if (t.charAt(0) === "{" || t.charAt(0) === "[") return { format: "json", detail: "看起來像 JSON" };
    if (t.indexOf("=") >= 0 && t.indexOf("&") >= 0) return { format: "form", detail: "看起來像 application/x-www-form-urlencoded" };
    if (t.indexOf("=") >= 0) return { format: "form", detail: "含有 =，嘗試以表單字串解析" };
    return { format: "raw", detail: "無法自動辨識" };
  }
  function parseWebhookPayload(text, formatHint) {
    var warnings = [], errors = [];
    var raw = String(text == null ? "" : text);
    if (raw.length > 500000) { errors.push("輸入超過 500,000 字元，已拒絕解析，避免瀏覽器卡住。"); return { ok: false, errors: errors, warnings: warnings }; }
    var det = detectPayloadFormat(raw);
    var format = formatHint && formatHint !== "auto" ? formatHint : det.format;
    if (format === "empty") return { ok: false, errors: ["沒有輸入 Payload。"], warnings: warnings, detect: det };
    var result = { ok: true, errors: errors, warnings: warnings, detect: det, format: format, raw: raw, params: null, jsonText: null, highlights: [], providerGuess: null };
    if (format === "json") {
      var pj = parseJson(raw);
      if (!pj.ok) { result.ok = false; result.errors.push(jsonErrorText(pj)); return result; }
      result.jsonText = raw;
      if (pj.root.type === "object") {
        result.params = pj.root.members.map(function (m) {
          var val = m.value.type === "string" || m.value.type === "number" || m.value.type === "boolean" || m.value.type === "null" ? m.value.raw : fmtNode(m.value, "  ", 0);
          return { key: m.key, value: m.value.type === "string" ? m.value.value : val, complex: m.value.type === "object" || m.value.type === "array" };
        });
        if (pj.dupKeys.length) result.warnings.push("JSON 有重複鍵：" + pj.dupKeys.join("、"));
      } else {
        result.warnings.push("JSON 最外層不是物件；已保留原始文字。");
      }
    } else if (format === "form") {
      var pf = paramsFromForm(raw);
      result.errors = result.errors.concat(pf.errors);
      result.warnings = result.warnings.concat(pf.warnings);
      if (pf.errors.length) { result.ok = false; return result; }
      result.params = pf.params.map(function (p) { return { key: p.key, value: p.value, complex: false }; });
      // 重複欄位：paramsFromForm 允許同名；另外檢查
      var seen = Object.create(null), dups = [];
      result.params.forEach(function (p) {
        if (seen[p.key]) dups.push(p.key); seen[p.key] = 1;
      });
      if (dups.length) result.warnings.push("出現重複參數名稱：" + dups.join("、") + "。金流通知通常不應重複；請勿自動取用其中一個。");
    } else {
      result.warnings.push("以原始文字顯示；未自動解析。");
    }
    // 標記重要欄位（依常見綠界／藍新回傳）
    var marks = {
      CheckMacValue: "綠界檢查碼", RtnCode: "綠界回傳代碼（1 常表示付款成功，仍須自行驗證）",
      RtnMsg: "綠界回傳訊息", TradeAmt: "綠界交易金額", MerchantTradeNo: "商店訂單編號",
      TradeNo: "綠界／金流交易編號", SimulatePaid: "綠界模擬付款註記",
      Status: "藍新狀態（SUCCESS 表示該次通知成功，仍須驗證）", MerchantID: "商店代號",
      TradeInfo: "藍新 AES 密文", TradeSha: "藍新 SHA256 簽章",
      MerchantOrderNo: "藍新商店訂單編號", Amt: "藍新金額",
      PaymentType: "支付方式", ReturnURL: "商店返回網址"
    };
    if (result.params) {
      result.params.forEach(function (p) {
        if (marks[p.key]) result.highlights.push({ key: p.key, label: marks[p.key], value: p.value });
      });
      var keys = result.params.map(function (p) { return p.key; });
      if (keys.indexOf("CheckMacValue") >= 0 || keys.indexOf("RtnCode") >= 0) result.providerGuess = "ecpay";
      else if (keys.indexOf("TradeInfo") >= 0 || keys.indexOf("TradeSha") >= 0) result.providerGuess = "newebpay";
    }
    return result;
  }

  /* ---------- 綠界 B2C 電子發票 Data JSON（純前端組字；不做 AES） ---------- */
  var INV_DEC = /^-?\d+(\.\d+)?$/;
  function invDecimalOk(v) {
    if (typeof v === "number") return isFinite(v);
    if (v == null || v === "") return false;
    var s = String(v);
    if (!s.trim() || !INV_DEC.test(s.trim())) return false;
    return isFinite(Number(s.trim()));
  }
  // 只接受一般十進位（可含負號與小數）；純空白視為格式錯誤。不符或轉型後非有限數時保留原字串並警告。
  function invDecimal(v, fallback, field, warnings) {
    if (v == null || v === "") return fallback;
    if (typeof v === "number" && isFinite(v)) return v;
    var s = String(v);
    if (!s.trim() || !INV_DEC.test(s.trim()) || !isFinite(Number(s.trim()))) {
      warnings.push(field + " 不是有效的數字");
      return s;
    }
    return Number(s.trim());
  }
  function invStr(v) { return v == null ? "" : String(v); }
  function invoiceNoOk(s) { return /^[A-Za-z]{2}\d{8}$/.test(String(s || "")); }
  function invoiceDateOk(s) { return /^\d{4}-\d{2}-\d{2}$/.test(String(s || "")) || /^\d{4}\/\d{2}\/\d{2}$/.test(String(s || "")); }
  function phoneBarcodeOk(s) { return /^\/[0-9A-Z+\-.]{7}$/.test(String(s || "")); }
  function citizenCertOk(s) { return /^[A-Z]{2}\d{14}$/.test(String(s || "")); }
  function carrierNumBlank(s) { return !String(s == null ? "" : s).trim(); }
  function sumItemAmount(items) {
    var sum = 0, ok = true;
    (items || []).forEach(function (it) {
      var amt = it && it.ItemAmount;
      if (!invDecimalOk(amt)) ok = false;
      else sum += typeof amt === "number" ? amt : Number(String(amt).trim());
    });
    return { sum: sum, ok: ok };
  }
  function warnInvoiceCommon(kind, mid, data, warnings) {
    if (mid && String(mid).length > 10) warnings.push("MerchantID 超過官方上限 10 字元。");
    var inv = data.InvoiceNo;
    if (kind !== "issue") {
      if (inv && !invoiceNoOk(inv)) warnings.push("InvoiceNo 建議為 2 碼英文加 8 碼數字（共 10 碼）。");
      if (data.InvoiceDate && !invoiceDateOk(data.InvoiceDate)) warnings.push("InvoiceDate 格式應為 yyyy-MM-dd（官方亦接受 yyyy/MM/dd）。");
    }
  }
  /* 明細 ItemSeq：空白時自動編號，取尚未被手動填寫序號使用的最小正整數（避免與手動序號重複）；手動填寫的序號若重複則提出警告。 */
  function assignItemSeqs(items, warnings) {
    var list = items || [];
    function isBlank(v) { return v == null || v === ""; }
    var used = {}, manual = [];
    list.forEach(function (it) {
      var v = it && it.ItemSeq;
      if (isBlank(v)) return;
      var ok = invDecimalOk(v);
      var n = ok ? (typeof v === "number" ? v : Number(String(v).trim())) : NaN;
      manual.push(ok ? n : null);
      if (ok) used[n] = (used[n] || 0) + 1;
    });
    var next = 1;
    var out = list.map(function (it, i) {
      var v = it && it.ItemSeq;
      if (!isBlank(v)) return invDecimal(v, v, "第 " + (i + 1) + " 筆 ItemSeq", warnings);
      while (used[next]) next++;
      used[next] = 1;
      return next++;
    });
    // 只回報手動填寫之間的重複（自動編號本身不會重複）
    var manualCount = {};
    manual.forEach(function (n) { if (n !== null) manualCount[n] = (manualCount[n] || 0) + 1; });
    var md = Object.keys(manualCount).filter(function (k) { return manualCount[k] > 1; });
    if (md.length) warnings.push("明細 ItemSeq 重複：" + md.join("、") + "，請確認每筆明細序號不重複。");
    return out;
  }

  function buildEinvoicePayload(opts) {
    opts = opts || {};
    var kind = opts.kind === "invalid" || opts.kind === "allowance" ? opts.kind : "issue";
    var mid = invStr(opts.merchantId).trim();
    var warnings = [];
    var data = {};
    var items = Array.isArray(opts.items) ? opts.items : [];
    if (!mid) warnings.push("尚未填寫 MerchantID。");
    if (kind === "issue") {
      data = {
        MerchantID: mid,
        RelateNumber: invStr(opts.RelateNumber),
        CustomerID: invStr(opts.CustomerID),
        CustomerIdentifier: invStr(opts.CustomerIdentifier),
        CustomerName: invStr(opts.CustomerName),
        CustomerAddr: invStr(opts.CustomerAddr),
        CustomerPhone: invStr(opts.CustomerPhone),
        CustomerEmail: invStr(opts.CustomerEmail),
        Print: invStr(opts.Print),
        Donation: invStr(opts.Donation),
        LoveCode: invStr(opts.LoveCode),
        CarrierType: invStr(opts.CarrierType),
        CarrierNum: invStr(opts.CarrierNum),
        TaxType: invStr(opts.TaxType)
      };
      var clearance = invStr(opts.ClearanceMark);
      if (clearance) data.ClearanceMark = clearance;
      data.SalesAmount = invDecimal(opts.SalesAmount, opts.SalesAmount === "" || opts.SalesAmount == null ? "" : opts.SalesAmount, "SalesAmount", warnings);
      data.InvoiceRemark = invStr(opts.InvoiceRemark);
      data.InvType = invStr(opts.InvType);
      data.vat = invStr(opts.vat);
      var issueSeqs = assignItemSeqs(items, warnings);
      data.Items = items.map(function (it, i) {
        return {
          ItemSeq: issueSeqs[i],
          ItemName: invStr(it.ItemName),
          ItemCount: invDecimal(it.ItemCount, it.ItemCount, "ItemCount", warnings),
          ItemWord: invStr(it.ItemWord),
          ItemPrice: invDecimal(it.ItemPrice, it.ItemPrice, "ItemPrice", warnings),
          ItemTaxType: invStr(it.ItemTaxType),
          ItemAmount: invDecimal(it.ItemAmount, it.ItemAmount, "ItemAmount", warnings)
        };
      });
      var print = data.Print, donation = data.Donation, carrier = data.CarrierType, cnum = data.CarrierNum;
      if ((carrier === "2" || carrier === "3") && carrierNumBlank(cnum)) {
        warnings.push("CarrierType=" + carrier + " 時 CarrierNum 為必填");
      }
      if (carrier === "3" && !carrierNumBlank(cnum) && !phoneBarcodeOk(cnum)) warnings.push("手機條碼載具 CarrierNum 應為 / 開頭共 8 碼，後面 7 碼為 0-9、A-Z、+、-、.");
      if (carrier === "2" && !carrierNumBlank(cnum) && !citizenCertOk(cnum)) warnings.push("自然人憑證載具應為 2 碼大寫英文加 14 碼數字。");
      if ((carrier || donation === "1") && print !== "0") warnings.push("有載具或捐贈時 Print 應為 0。");
      if (donation === "1") {
        if (!/^\d{3,7}$/.test(data.LoveCode)) warnings.push("Donation=1 時 LoveCode 需為 3～7 碼數字。");
      }
      if (data.CustomerIdentifier && !/^\d{8}$/.test(data.CustomerIdentifier)) warnings.push("CustomerIdentifier 需為 8 碼數字。");
      var sm = sumItemAmount(data.Items);
      if (sm.ok && data.SalesAmount !== "" && invDecimalOk(data.SalesAmount) && Math.round(sm.sum) !== Number(data.SalesAmount)) {
        warnings.push("SalesAmount 與明細 ItemAmount 加總不一致（加總 " + sm.sum + "）。");
      }
      if (data.TaxType === "2" && !clearance) {
        warnings.push("TaxType=2（零稅率）時，ClearanceMark 為必填：1 非經海關出口，2 經海關出口。");
      }
      if (data.TaxType === "9" && !clearance) {
        var hasZeroTax = data.Items.some(function (it) { return String(it.ItemTaxType) === "2"; });
        if (hasZeroTax) warnings.push("TaxType=9（混稅）且明細含 ItemTaxType=2（零稅率）時，ClearanceMark 應填寫：1 非經海關出口，2 經海關出口。");
      }
    } else if (kind === "invalid") {
      data = {
        MerchantID: mid,
        InvoiceNo: invStr(opts.InvoiceNo),
        InvoiceDate: invStr(opts.InvoiceDate),
        Reason: invStr(opts.Reason)
      };
      if (data.Reason && data.Reason.length > 20) warnings.push("作廢 Reason 超過官方上限 20 字。");
    } else {
      data = {
        MerchantID: mid,
        InvoiceNo: invStr(opts.InvoiceNo),
        InvoiceDate: invStr(opts.InvoiceDate),
        AllowanceNotify: invStr(opts.AllowanceNotify),
        CustomerName: invStr(opts.CustomerName),
        NotifyMail: invStr(opts.NotifyMail),
        NotifyPhone: invStr(opts.NotifyPhone),
        AllowanceAmount: invDecimal(opts.AllowanceAmount, opts.AllowanceAmount === "" || opts.AllowanceAmount == null ? "" : opts.AllowanceAmount, "AllowanceAmount", warnings),
        Items: (function () {
          var seqs = assignItemSeqs(items, warnings);
          return items.map(function (it, i) {
          return {
            ItemSeq: seqs[i],
            ItemName: invStr(it.ItemName),
            ItemCount: invDecimal(it.ItemCount, it.ItemCount, "ItemCount", warnings),
            ItemWord: invStr(it.ItemWord),
            ItemPrice: invDecimal(it.ItemPrice, it.ItemPrice, "ItemPrice", warnings),
            ItemTaxType: invStr(it.ItemTaxType),
            ItemAmount: invDecimal(it.ItemAmount, it.ItemAmount, "ItemAmount", warnings)
          };
          });
        })()
      };
      var am = sumItemAmount(data.Items);
      if (am.ok && data.AllowanceAmount !== "" && invDecimalOk(data.AllowanceAmount) && Math.round(am.sum) !== Number(data.AllowanceAmount)) {
        warnings.push("AllowanceAmount 與明細 ItemAmount 加總不一致（加總 " + am.sum + "）。");
      }
    }
    warnInvoiceCommon(kind, mid, data, warnings);
    var ts = opts.timestamp != null ? Number(opts.timestamp) : unixTimestampNow();
    var request = { MerchantID: mid, RqHeader: { Timestamp: ts }, Data: data };
    var dataOnly = !!opts.dataOnly;
    var payload = dataOnly ? data : request;
    return {
      ok: true, warnings: warnings, kind: kind, data: data, request: request,
      json: JSON.stringify(payload, null, 2),
      dataJson: JSON.stringify(data, null, 2),
      requestJson: JSON.stringify(request, null, 2)
    };
  }
  /* ---------- 台灣統一編號／手機條碼載具／自然人憑證條碼／捐贈碼 格式驗證（純本機，不查詢任何資料庫） ----------
     統一編號：權重 [1,2,1,2,1,2,4,1]，乘積為兩位數時十位＋個位。
     財政部 112 年 4 月（2023-04）起：加權總和可被 5 整除即合法；第 7 碼為 7 時，7×4＝28 → 2＋8＝10，
     舊有寫法把 10 視為 1（或 0），因此總和或（總和＋1）可被 5 整除皆合法。112 年 4 月前舊制為可被 10 整除。
     載具／條碼格式只檢查長度與字元集合；通過不等於該號碼存在、已歸戶或仍受理捐贈。 */
  var TW_TAXID_WEIGHTS = [1, 2, 1, 2, 1, 2, 4, 1];
  var TW_ID_TYPES = {
    taxid: { label: "統一編號", rule: "8 碼數字＋加權檢查碼（新制可被 5 整除）" },
    mobile: { label: "手機條碼載具", rule: "/ 開頭＋7 碼 0-9、A-Z、.、-、+" },
    citizen: { label: "自然人憑證條碼", rule: "2 碼大寫英文字母＋14 碼數字" },
    donation: { label: "捐贈碼（愛心碼）", rule: "3～7 碼數字" }
  };
  var TW_MOBILE_RE = /^\/[0-9A-Z.+-]{7}$/;
  var TW_CITIZEN_RE = /^[A-Z]{2}[0-9]{14}$/;
  var TW_DONATION_RE = /^[0-9]{3,7}$/;

  function twTaxIdBreakdown(value) {
    var rows = [], sum = 0;
    for (var i = 0; i < 8; i++) {
      var d = Number(value.charAt(i)), w = TW_TAXID_WEIGHTS[i], p = d * w;
      var c = Math.floor(p / 10) + (p % 10);
      sum += c;
      rows.push({ pos: i + 1, digit: d, weight: w, product: p, contrib: c, twoDigit: p >= 10 });
    }
    var seventh = value.charAt(6) === "7";
    var mod5 = sum % 5 === 0, mod5plus = (sum + 1) % 5 === 0;
    var mod10 = sum % 10 === 0, mod10plus = (sum + 1) % 10 === 0;
    var valid2023 = mod5 || (seventh && mod5plus);
    var validLegacy = mod10 || (seventh && mod10plus);
    return {
      rows: rows, sum: sum, seventhIs7: seventh,
      mod5: mod5, mod5plus: mod5plus, mod10: mod10, mod10plus: mod10plus,
      valid2023: valid2023, validLegacy: validLegacy,
      usedSeventhException: seventh && !mod5 && mod5plus,
      newOnly: valid2023 && !validLegacy
    };
  }

  function twIdGuessType(v) {
    if (v.charAt(0) === "/") return "mobile";
    if (/^[0-9]+$/.test(v)) return v.length === 8 ? "taxid" : (v.length >= 3 && v.length <= 7 ? "donation" : "");
    if (/^[A-Za-z]{2}/.test(v) || v.length >= 12) return "citizen";
    return "";
  }

  function twIdValidate(input, type) {
    var raw = input == null ? "" : String(input);
    var v = raw;
    var req = type && type !== "auto" ? type : "auto";
    if (!TW_ID_TYPES[req] && req !== "auto") req = "auto";
    var res = { input: raw, requestedType: req, type: "", typeLabel: "", valid: false, reason: "", breakdown: null, notes: [] };
    if (v === "") { res.reason = "沒有輸入內容。"; return res; }
    var t = req === "auto" ? twIdGuessType(v) : req;
    res.type = t;
    res.typeLabel = t ? TW_ID_TYPES[t].label : "無法判定";
    if (/\s/.test(v)) {
      res.reason = "含有空白（含前後空白、全形空白或換行）。本工具不會自動去除空白，請先刪除。";
      return res;
    }
    if (/[０-９Ａ-Ｚａ-ｚ／]/.test(v)) res.notes.push("含有全形字元；格式規則只接受半形字元。");
    if (!t) {
      res.reason = /^[0-9]+$/.test(v)
        ? "無法判定類型：純數字 " + Array.from(v).length + " 碼，不符合統一編號（8 碼）或捐贈碼（3～7 碼）。若是統一編號，請確認是否漏掉開頭的 0。"
        : "無法判定類型：不符合統一編號、手機條碼載具、自然人憑證條碼或捐贈碼的任何一種格式。";
      return res;
    }
    if (t === "taxid") {
      if (!/^[0-9]{8}$/.test(v)) {
        var n = Array.from(v).length;
        if (/^[0-9]+$/.test(v)) res.reason = "統一編號必須剛好 8 碼數字；目前是 " + n + " 碼。" + (n === 7 ? "若從 Excel 複製，可能是開頭的 0 被去掉。" : "");
        else res.reason = "統一編號只能是 8 碼半形數字，不可含英文字母、符號或其他字元（目前 " + n + " 個字元）。";
        return res;
      }
      var b = twTaxIdBreakdown(v);
      res.breakdown = b;
      if (b.valid2023) {
        res.valid = true;
        res.reason = b.usedSeventhException
          ? "加權總和 " + b.sum + " 不可被 5 整除，但第 7 碼為 7 且（" + b.sum + "＋1）＝" + (b.sum + 1) + " 可被 5 整除，依特例判定合法。"
          : "加權總和 " + b.sum + " 可被 5 整除，符合 112 年 4 月起的新制。";
        if (b.newOnly) res.notes.push("總和不可被 10 整除：112 年 4 月以前的舊制（可被 10 整除）會判定不合法；新制合法。");
      } else {
        res.reason = b.seventhIs7
          ? "加權總和 " + b.sum + " 不可被 5 整除，且第 7 碼為 7 時（" + b.sum + "＋1）＝" + (b.sum + 1) + " 也不可被 5 整除，檢查碼不符。"
          : "加權總和 " + b.sum + " 不可被 5 整除（第 7 碼不是 7，不適用特例），檢查碼不符。";
      }
      res.notes.push("檢查碼合法只代表格式正確，不代表該統編存在、仍在營業或可開立發票。");
      return res;
    }
    if (t === "mobile") {
      if (TW_MOBILE_RE.test(v)) { res.valid = true; res.reason = "符合手機條碼載具格式：/ 開頭，後接 7 碼。"; }
      else if (v.charAt(0) !== "/") res.reason = "手機條碼載具第 1 碼必須是半形 /（目前 " + Array.from(v).length + " 個字元）。";
      else if (Array.from(v).length !== 8) res.reason = "手機條碼載具必須是 / 加 7 碼，共 8 碼；目前是 " + Array.from(v).length + " 碼。";
      else if (/[a-z]/.test(v)) res.reason = "手機條碼載具不接受小寫英文字母，請改為大寫。";
      else res.reason = "手機條碼載具後 7 碼只能是 0-9、A-Z、.、-、+。";
      if (res.valid) res.notes.push("格式通過不代表此載具存在或已歸戶。");
      return res;
    }
    if (t === "citizen") {
      if (TW_CITIZEN_RE.test(v)) { res.valid = true; res.reason = "符合自然人憑證條碼格式：2 碼大寫英文字母＋14 碼數字。"; }
      else if (/^[a-zA-Z]{2}/.test(v) && /[a-z]/.test(v.slice(0, 2))) res.reason = "自然人憑證條碼前 2 碼必須是大寫英文字母。";
      else if (Array.from(v).length !== 16) res.reason = "自然人憑證條碼必須是 16 碼（2 碼大寫英文字母＋14 碼數字）；目前是 " + Array.from(v).length + " 碼。";
      else res.reason = "自然人憑證條碼格式為前 2 碼大寫英文字母、後 14 碼數字。";
      return res;
    }
    if (TW_DONATION_RE.test(v)) { res.valid = true; res.reason = "符合捐贈碼格式：3～7 碼數字。"; res.notes.push("格式通過不代表該捐贈碼目前仍受理捐贈。"); }
    else if (!/^[0-9]+$/.test(v)) res.reason = "捐贈碼只能是半形數字。";
    else res.reason = "捐贈碼必須是 3～7 碼數字；目前是 " + Array.from(v).length + " 碼。";
    return res;
  }

  function twIdBatch(text, type) {
    var lines = String(text == null ? "" : text).split(/\r\n|\r|\n/);
    var rows = [], blank = 0, pass = 0, fail = 0, byType = {};
    lines.forEach(function (line, i) {
      if (line.replace(/[\s\u3000]/g, "") === "") { blank++; return; }
      var r = twIdValidate(line, type);
      r.line = i + 1;
      rows.push(r);
      if (r.valid) pass++; else fail++;
      var k = r.typeLabel || "無法判定";
      byType[k] = byType[k] || { pass: 0, fail: 0 };
      byType[k][r.valid ? "pass" : "fail"]++;
    });
    return { rows: rows, total: rows.length, pass: pass, fail: fail, blank: blank, byType: byType };
  }

  function csvCell(s) {
    s = s == null ? "" : String(s);
    // 避免試算表把以 = + - @ 開頭的內容當成公式
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return /[",\r\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  function twIdBatchCsv(batch) {
    var out = ["行號,輸入內容,判定類型,結果,說明"];
    (batch && batch.rows ? batch.rows : []).forEach(function (r) {
      out.push([r.line, r.input, r.typeLabel || "無法判定", r.valid ? "通過" : "不通過", r.reason + (r.notes && r.notes.length ? " " + r.notes.join(" ") : "")].map(csvCell).join(","));
    });
    return "\uFEFF" + out.join("\r\n") + "\r\n";
  }

  /* ---------- 藍新 MPG TradeInfo＋TradeSha 合併加解密驗簽（沿用上方 tradeInfoEncrypt／Decrypt／tradeSha） ---------- */
  async function newebMpgEncrypt(params, hashKey, hashIV) {
    var r = await tradeInfoEncrypt(params, hashKey, hashIV);
    if (!r.ok) return r;
    var s = await tradeSha(r.tradeInfo, hashKey, hashIV);
    if (!s.ok) return { ok: false, errors: s.errors, warnings: r.warnings.concat(s.warnings || []) };
    r.tradeSha = s.tradeSha;
    r.shaCombinedMasked = s.combinedMasked;
    r.warnings = r.warnings.concat((s.warnings || []).filter(function (w) { return r.warnings.indexOf(w) < 0; }));
    return r;
  }
  async function newebMpgDecryptVerify(tradeInfoHex, hashKey, hashIV, expectedSha) {
    var keyErrs = newebKeyErrors(hashKey, hashIV);
    var sha = null, cmp = { status: "none", notes: [] };
    var hexNorm = null;
    try { hexNorm = hexDecodeStrict(tradeInfoHex).normalized; } catch (e) { hexNorm = null; }
    if (!keyErrs.length && hexNorm) {
      sha = await tradeSha(hexNorm, hashKey, hashIV);
      if (sha.ok && String(expectedSha == null ? "" : expectedSha).trim() !== "") cmp = compareTradeSha(sha.tradeSha, expectedSha);
    }
    var d = await tradeInfoDecrypt(tradeInfoHex, hashKey, hashIV);
    return {
      ok: d.ok, decrypt: d, computedSha: sha && sha.ok ? sha.tradeSha : "",
      shaCombinedMasked: sha && sha.ok ? sha.combinedMasked : "",
      shaStatus: cmp.status, shaNotes: cmp.notes || [], suppliedSha: cmp.supplied || "",
      errors: d.ok ? [] : d.errors, warnings: d.warnings || []
    };
  }
  /* ---------- 綠界電子發票 Data 加解密除錯器（DB-30） ----------
     沿用既有 aesEncrypt／aesDecrypt（PHP urlencode 規則的 URL Encode；AES-128-CBC；Web Crypto 處理 PKCS#7）。
     這裡只補上「逐步除錯」需要的中間值與結果整理，不另行實作 AES。 */
  function ecInvAsciiInfo(s) {
    var v = s || "", bytes = utf8(v).length;
    return { bytes: bytes, ascii: /^[\x20-\x7e]*$/.test(v), ok: bytes === 16 && wellFormed(v) };
  }
  function ecInvKeyErrors(hashKey, hashIV) {
    var out = keyErrors(hashKey, hashIV);
    [["HashKey", hashKey], ["HashIV", hashIV]].forEach(function (x) {
      var v = x[1];
      if (v && wellFormed(v) && utf8(v).length === 16 && !/^[\x20-\x7e]+$/.test(v)) {
        out.push(x[0] + " 含有非 ASCII 字元；綠界電子發票的 HashKey／HashIV 是 16 個 ASCII 字元，請確認是否輸入正確。");
      }
    });
    return out;
  }
  async function ecInvEncrypt(plain, hashKey, hashIV, upper) {
    var ke = ecInvKeyErrors(hashKey, hashIV);
    if (ke.length) return { ok: false, errors: ke, warnings: [] };
    var r = await aesEncrypt(plain || "", hashKey, hashIV, upper !== false);
    if (!r.ok) return r;
    r.upper = upper !== false;
    r.plainBytes = utf8(plain || "").length;
    r.padBytes = r.cipherBytes - r.encodedBytes;
    return r;
  }
  async function ecInvDecrypt(data, hashKey, hashIV) {
    var ke = ecInvKeyErrors(hashKey, hashIV);
    if (ke.length) return { ok: false, stage: "input", errors: ke, warnings: [], steps: {} };
    var r = await aesDecrypt(data || "", hashKey, hashIV);
    if (!r.ok) return r;
    r.pretty = "";
    if (r.json) { var f = formatJson(r.text, "  "); if (f.ok) r.pretty = f.text; }
    r.jsonRootType = r.json ? parseJson(r.text).root.type : "";
    return r;
  }

  /* ---------- 台灣 5% 營業稅試算（金額一律以「分」為單位的整數運算，避免浮點誤差） ----------
     未稅 → 稅額：Math.round(未稅 × 0.05)（四捨五入到整數元）；含稅 → 未稅：Math.round(含稅 ÷ 1.05)。
     輸入最多兩位小數；稅額四捨五入到整數元。含稅金額含小數時，先把稅額四捨五入到整數元再回推未稅。 */
  var VAT_MAX_CENTS = 1e13; // 1,000 億元
  var VAT_MAX_SAFE = 9007199254740991; // Number.MAX_SAFE_INTEGER
  function vatNormalizeGrouped(s, maxDecimals) {
    var t = String(s == null ? "" : s).trim().replace(/，/g, ",");
    if (t === "") return { empty: true, text: "" };
    var dec = maxDecimals > 0 ? "(?:\\.\\d{1," + maxDecimals + "})?" : "";
    var grouped = new RegExp("^\\d{1,3}(,\\d{3})+" + dec + "$");
    var plain = new RegExp("^\\d+" + dec + "$");
    if (!grouped.test(t) && !plain.test(t)) return { empty: false, text: null };
    return { empty: false, text: t.replace(/,/g, "") };
  }
  function vatParseAmount(s, label) {
    var g = vatNormalizeGrouped(s, 2);
    if (g.empty) return { ok: false, empty: true, msg: "請輸入" + label + "。" };
    var t = g.text;
    if (t == null || !/^\d+(\.\d{1,2})?$/.test(t)) return { ok: false, msg: label + "必須是 0 以上的數字，最多兩位小數；千分位須每三位一組，例如 1,000。" };
    var p = t.split("."), cents = Number(p[0]) * 100 + (p[1] ? Number((p[1] + "0").slice(0, 2)) : 0);
    if (!(cents <= VAT_MAX_CENTS)) return { ok: false, msg: label + "超過可計算的上限（1,000 億元）。" };
    return { ok: true, cents: cents, text: t };
  }
  // 非負整數 a/b 的四捨五入（b > 0）
  function vatDivRound(a, b) { return Math.floor((2 * a + b) / (2 * b)); }
  function vatFromUntaxedCents(u) { var tax = vatDivRound(u * 5, 10000) * 100; return { untaxed: u, tax: tax, taxed: u + tax }; }
  function vatFromTaxedCents(t) {
    // 含稅金額含小數時，依「稅額四捨五入到整數元」先算稅額，再以含稅減稅額回推未稅。
    if (t % 100) {
      var taxFrac = vatDivRound(t * 5, 10500) * 100;
      if (taxFrac > t) taxFrac = 0;
      return { untaxed: t - taxFrac, tax: taxFrac, taxed: t, taxFirst: true };
    }
    var u = vatDivRound(t * 100, 10500) * 100;
    // 未稅四捨五入到整數元若大於含稅，改以稅額整數元回推，避免負稅額。
    if (u > t) {
      var tax = vatDivRound(t * 5, 10500) * 100;
      if (tax > t) tax = 0;
      return { untaxed: t - tax, tax: tax, taxed: t, taxFirst: true };
    }
    return { untaxed: u, tax: t - u, taxed: t };
  }
  function vatWholeDollarCap(cents) { return cents > 0 ? Math.floor(cents / 100) * 100 : 0; }
  function vatRowWeight(it, discBasis) {
    if (it.basis === discBasis) return it.gross;
    return it.basis === "untaxed" ? vatFromUntaxedCents(it.gross).taxed : vatFromTaxedCents(it.gross).untaxed;
  }
  function vatApplyOrderShares(items, shares, discBasis, weights) {
    var convertError = "";
    items.forEach(function (it, i) {
      var shareBasis = shares[i];
      var share = shareBasis;
      // 分攤吃完整列折扣基準金額時，直接清掉該列原始含稅／未稅金額，避免獨立換算進位後超過原列金額。
      if (shareBasis > 0 && shareBasis === weights[i]) share = it.gross;
      else if (it.basis !== discBasis) share = it.basis === "untaxed" ? vatFromTaxedCents(shareBasis).untaxed : vatFromUntaxedCents(shareBasis).taxed;
      if (shareBasis > weights[i] || share > it.gross) convertError = "整單折扣分攤結果超過品項金額，已停止輸出以免金額短少。";
      it.discountShare = share;
      it.allocatedShareBasis = shareBasis;
      it.net = it.gross - share;
      var r = it.basis === "taxed" ? vatFromTaxedCents(it.net) : vatFromUntaxedCents(it.net);
      it.untaxed = r.untaxed; it.tax = r.tax; it.taxed = r.taxed;
      it.grossBasis = weights[i];
      it.netBasis = discBasis === "taxed" ? it.taxed : it.untaxed;
      it.discountShareBasis = it.grossBasis - it.netBasis;
    });
    return convertError;
  }
  function vatRemainderOrder(n, remTo, weights) {
    var order = [], i;
    if (remTo === "largest") {
      for (i = 0; i < n; i++) order.push(i);
      order.sort(function (a, b) {
        if (weights[b] !== weights[a]) return weights[b] - weights[a];
        return a - b;
      });
    } else {
      for (i = n - 1; i >= 0; i--) order.push(i);
    }
    return order;
  }
  function vatActualDiscountTotal(items) {
    return items.reduce(function (a, it) { return a + it.discountShareBasis; }, 0);
  }
  function vatReconcileActualDiscount(items, shares, weights, disc, discBasis, remTo) {
    var n = items.length, order = vatRemainderOrder(n, remTo, weights);
    var err = vatApplyOrderShares(items, shares, discBasis, weights);
    if (err) return { ok: false, error: err, shares: shares };
    var guard = 0, maxGuard = n * 80 + 120;
    while (guard++ < maxGuard) {
      var actual = vatActualDiscountTotal(items);
      var residual = disc - actual;
      if (residual === 0) return { ok: true, shares: shares };
      var moved = false, step = residual > 0 ? 100 : -100;
      for (var pass = 0; pass < 2 && !moved; pass++) {
        for (var k = 0; k < order.length; k++) {
          var i = order[k];
          var next = shares[i] + step;
          if (next < 0 || next > vatWholeDollarCap(weights[i])) continue;
          var trial = shares.slice();
          trial[i] = next;
          err = vatApplyOrderShares(items, trial, discBasis, weights);
          if (err) {
            vatApplyOrderShares(items, shares, discBasis, weights);
            continue;
          }
          var newActual = vatActualDiscountTotal(items);
          var newRes = disc - newActual;
          if (Math.abs(newRes) < Math.abs(residual) || (pass === 1 && newRes === residual)) {
            shares = trial;
            moved = true;
            break;
          }
          vatApplyOrderShares(items, shares, discBasis, weights);
        }
      }
      if (!moved) {
        return { ok: false, error: "整單折扣在含稅／未稅換算與四捨五入後無法對齊指定折扣金額，請調整折扣或品項金額。", shares: shares };
      }
    }
    return { ok: false, error: "整單折扣在含稅／未稅換算與四捨五入後無法對齊指定折扣金額，請調整折扣或品項金額。", shares: shares };
  }
  function vatAllocateDiscount(weights, disc, remTo) {
    var n = weights.length, i, shares = [], allocated = 0, leftover, order = [];
    var wTotal = weights.reduce(function (a, b) { return a + b; }, 0);
    for (i = 0; i < n; i++) {
      var raw = wTotal ? Math.floor(disc * weights[i] / wTotal) : 0;
      var share = Math.floor(raw / 100) * 100;
      var cap = vatWholeDollarCap(weights[i]);
      if (share > cap) share = cap;
      shares.push(share);
      allocated += share;
    }
    leftover = disc - allocated;
    var remainder = leftover;
    var initial = shares.slice();
    if (remTo === "largest") {
      for (i = 0; i < n; i++) order.push(i);
      order.sort(function (a, b) {
        if (weights[b] !== weights[a]) return weights[b] - weights[a];
        return a - b;
      });
    } else {
      for (i = n - 1; i >= 0; i--) order.push(i);
    }
    var target = remainder > 0 && order.length ? order[0] : -1;
    while (leftover >= 100) {
      var placed = false;
      for (var k = 0; k < order.length; k++) {
        i = order[k];
        if (vatWholeDollarCap(weights[i]) - shares[i] >= 100) {
          shares[i] += 100;
          leftover -= 100;
          placed = true;
          break;
        }
      }
      if (!placed) break;
    }
    if (leftover !== 0) return { ok: false };
    var basisTotal = shares.reduce(function (a, b) { return a + b; }, 0);
    if (basisTotal !== disc) return { ok: false };
    var redistributed = target >= 0 && remainder > 0 && shares[target] < initial[target] + remainder;
    return { ok: true, shares: shares, remainder: remainder, target: target, redistributed: redistributed, initial: initial };
  }
  function vatFmt(cents) {
    var neg = cents < 0; cents = Math.abs(cents);
    var y = Math.floor(cents / 100), f = cents % 100;
    var s = String(y).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
    if (f) s += "." + (f < 10 ? "0" : "") + f;
    return (neg ? "-" : "") + s;
  }
  function vatSingle(amount, mode) {
    var a = vatParseAmount(amount, mode === "taxed" ? "含稅金額" : "未稅金額");
    if (!a.ok) return { ok: false, errors: [a.msg] };
    var r = mode === "taxed" ? vatFromTaxedCents(a.cents) : vatFromUntaxedCents(a.cents);
    r.ok = true; r.mode = mode === "taxed" ? "taxed" : "untaxed"; r.input = a.cents;
    return r;
  }
  function vatAllowance(amount, mode) {
    var a = vatParseAmount(amount, mode === "untaxed" ? "未稅折讓金額" : "含稅折讓金額");
    if (!a.ok) return { ok: false, errors: [a.msg] };
    var r = mode === "untaxed" ? vatFromUntaxedCents(a.cents) : vatFromTaxedCents(a.cents);
    r.ok = true; r.mode = mode === "untaxed" ? "untaxed" : "taxed"; r.input = a.cents;
    return r;
  }
  function vatParseQty(s) {
    var g = vatNormalizeGrouped(s, 3);
    if (g.empty) return { ok: false, msg: "數量不可空白。" };
    var t = g.text;
    if (t == null || !/^\d+(\.\d{1,3})?$/.test(t)) return { ok: false, msg: "數量必須是 0 以上的數字，最多三位小數；千分位須每三位一組，例如 1,000。" };
    var p = t.split(".");
    var whole = Number(p[0]);
    var frac = p[1] ? Number((p[1] + "00").slice(0, 3)) : 0;
    var milli = whole * 1000 + frac;
    if (!isFinite(whole) || !isFinite(milli) || milli > VAT_MAX_SAFE) {
      return { ok: false, msg: "數量超過可計算的上限。" };
    }
    return { ok: true, milli: milli };
  }
  /* 多品項：rows = [{name, qty, price, tax}]，tax 為 "untaxed"／"taxed"（省略時用 opts.mode）。
     opts: { mode: "untaxed"|"taxed", discount: 整單折扣金額（依 discountBasis；未指定時混合基準用未稅、否則用品項基準）,
             discountBasis: "untaxed"|"taxed", remainderTo: "last"|"largest" } */
  function vatOrder(rows, opts) {
    opts = opts || {};
    var mode = opts.mode === "taxed" ? "taxed" : "untaxed";
    var remTo = opts.remainderTo === "largest" ? "largest" : "last";
    var errors = [], warnings = [], items = [];
    (rows || []).forEach(function (row, i) {
      var name = String(row.name == null ? "" : row.name);
      var qtyS = String(row.qty == null ? "" : row.qty).trim(), priceS = String(row.price == null ? "" : row.price).trim();
      if (!name.trim() && !qtyS && !priceS) return; // 空白列略過
      var n = i + 1, q = vatParseQty(qtyS === "" ? "1" : qtyS), p = vatParseAmount(priceS, "第 " + n + " 列單價");
      if (!q.ok) errors.push("第 " + n + " 列：" + q.msg);
      if (!p.ok) errors.push("第 " + n + " 列：" + p.msg);
      if (!q.ok || !p.ok) return;
      var product = q.milli * p.cents;
      if (!isFinite(q.milli) || !isFinite(p.cents) || !isFinite(product) || product > VAT_MAX_SAFE) {
        errors.push("第 " + n + " 列：數量或數量 × 單價超過可計算的上限。");
        return;
      }
      var gross = vatDivRound(product, 1000);
      if (!isFinite(gross) || gross > VAT_MAX_CENTS) { errors.push("第 " + n + " 列：數量 × 單價超過可計算的上限。"); return; }
      var basis = row.tax === "taxed" || row.tax === "untaxed" ? row.tax : mode;
      items.push({ index: n, name: name, qty: qtyS === "" ? "1" : qtyS, price: p.cents, gross: gross, basis: basis, rounded: gross !== Math.round(q.milli * p.cents / 1000) ? false : (q.milli * p.cents) % 1000 !== 0 });
    });
    if (!items.length && !errors.length) errors.push("請至少輸入一筆品項（品名、數量或單價）。");
    var bases = {}; items.forEach(function (it) { bases[it.basis] = 1; });
    var mixed = !!(bases.untaxed && bases.taxed);
    var discStr = String(opts.discount == null ? "" : opts.discount).trim();
    var disc = 0, discBasis;
    if (opts.discountBasis === "taxed" || opts.discountBasis === "untaxed") discBasis = opts.discountBasis;
    else discBasis = mixed ? "untaxed" : (bases.taxed ? "taxed" : "untaxed");
    if (discStr !== "") {
      var d = vatParseAmount(discStr, "整單折扣金額");
      if (!d.ok) errors.push(d.msg); else disc = d.cents;
      if (disc % 100) errors.push("整單折扣金額必須是整數元，才能依比例分攤成整數元。");
    }
    if (errors.length) return { ok: false, errors: errors, warnings: warnings };
    items.forEach(function (it) {
      if (it.rounded) warnings.push("第 " + it.index + " 列的數量 × 單價不是整數分，已四捨五入到分。");
      if (it.gross % 100) warnings.push("第 " + it.index + " 列金額含小數（非整數元）；稅額仍四捨五入到整數元。");
    });
    // 折扣分攤：先把各列金額換算到折扣基準，再依實際扣抵對齊指定折扣
    var weights = items.map(function (it) { return vatRowWeight(it, discBasis); });
    var wTotal = weights.reduce(function (a, b) { return a + b; }, 0);
    if (disc > 0 && wTotal <= 0) return { ok: false, errors: ["品項金額合計為 0，無法分攤整單折扣。"], warnings: warnings };
    if (disc > wTotal) return { ok: false, errors: ["整單折扣金額（" + vatFmt(disc) + "）大於品項金額合計（" + vatFmt(wTotal) + "）。"], warnings: warnings };
    var alloc = disc > 0 ? vatAllocateDiscount(weights, disc, remTo) : { ok: true, shares: weights.map(function () { return 0; }), remainder: 0, target: -1, redistributed: false, initial: [] };
    if (!alloc.ok) return { ok: false, errors: ["整單折扣無法在各品項可分攤的整數元金額內完成分攤，請調低折扣或調整品項金額。"], warnings: warnings };
    var shares = alloc.shares.slice(), remainder = alloc.remainder, target = alloc.target, redistributed = !!alloc.redistributed, initialShares = alloc.initial || [];
    var reconciled = disc > 0 ? vatReconcileActualDiscount(items, shares, weights, disc, discBasis, remTo) : { ok: true, shares: shares };
    if (!reconciled.ok) return { ok: false, errors: [reconciled.error], warnings: warnings };
    shares = reconciled.shares;
    var convertError = vatApplyOrderShares(items, shares, discBasis, weights);
    if (convertError) return { ok: false, errors: [convertError], warnings: warnings };
    items.forEach(function (it, i) {
      it.remainderTarget = redistributed ? (alloc.shares[i] > (initialShares[i] || 0)) : i === target;
    });
    var sum = { gross: 0, discount: 0, net: 0, untaxed: 0, tax: 0, taxed: 0 };
    items.forEach(function (it) { sum.gross += it.grossBasis; sum.discount += it.discountShareBasis; sum.net += it.netBasis; sum.untaxed += it.untaxed; sum.tax += it.tax; sum.taxed += it.taxed; });
    var basisAllocated = items.reduce(function (a, it) { return a + it.discountShareBasis; }, 0);
    if (basisAllocated !== disc) return { ok: false, errors: ["整單折扣分攤合計與折扣金額不一致，已停止輸出。"], warnings: warnings };
    // 總額回推：以折扣後含稅總額回推未稅與稅額
    var back = vatFromTaxedCents(sum.taxed);
    var byUntaxed = vatFromUntaxedCents(sum.untaxed);
    var diff = {
      untaxed: sum.untaxed - back.untaxed,
      tax: sum.tax - back.tax,
      taxedFromUntaxed: byUntaxed.taxed - sum.taxed
    };
    var hasDiff = diff.untaxed !== 0 || diff.tax !== 0 || diff.taxedFromUntaxed !== 0;
    return {
      ok: true, errors: [], warnings: warnings, mode: mode, mixed: mixed, items: items,
      discount: disc, discountBasis: discBasis, remainder: remainder, remainderTo: remTo,
      remainderRedistributed: redistributed,
      remainderIndex: target >= 0 ? items[target].index : 0,
      sum: sum, back: back, byUntaxed: byUntaxed, diff: diff, hasDiff: hasDiff
    };
  }
  function vatCsvCell(v) {
    var s = String(v == null ? "" : v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    if (/[",\r\n]/.test(s) || /^\s|\s$/.test(s)) s = '"' + s.replace(/"/g, '""') + '"';
    return s;
  }
  function vatCsvNum(c) { var s = (c / 100).toFixed(2); return s.replace(/\.00$/, "").replace(/(\.\d)0$/, "$1"); }
  function vatOrderCsv(o) {
    if (!o || !o.ok) return "";
    var s0 = o.sum || {};
    if (![s0.gross, s0.discount, s0.net, s0.untaxed, s0.tax, s0.taxed].every(function (n) { return isFinite(n); })) return "";
    var amountBasis = o.discountBasis === "taxed" ? "含稅" : "未稅";
    var lines = [["項次", "品名", "數量", "單價", "單價基準", "金額基準", "金額", "分攤折扣", "折扣後金額", "未稅金額", "稅額", "含稅金額", "備註"].join(",")];
    o.items.forEach(function (it) {
      lines.push([it.index, vatCsvCell(it.name), vatCsvCell(it.qty), vatCsvNum(it.price), it.basis === "taxed" ? "含稅" : "未稅", amountBasis,
        vatCsvNum(it.grossBasis), vatCsvNum(it.discountShareBasis), vatCsvNum(it.netBasis), vatCsvNum(it.untaxed), vatCsvNum(it.tax), vatCsvNum(it.taxed),
        it.remainderTarget ? (o.remainderRedistributed ? "折扣分攤尾差已改分至此列" : "折扣分攤尾差 " + vatFmt(o.remainder) + " 元歸此列") : ""].map(function (x, i) { return i === 1 || i === 2 ? x : vatCsvCell(x); }).join(","));
    });
    var s = o.sum;
    lines.push(["", "逐筆四捨五入加總", "", "", "", "", vatCsvNum(s.gross), vatCsvNum(s.discount), vatCsvNum(s.net), vatCsvNum(s.untaxed), vatCsvNum(s.tax), vatCsvNum(s.taxed), ""].join(","));
    lines.push(["", "總額回推（由含稅總額）", "", "", "", "", "", "", "", vatCsvNum(o.back.untaxed), vatCsvNum(o.back.tax), vatCsvNum(s.taxed), o.hasDiff ? "與逐筆加總有尾差" : "與逐筆加總一致"].join(","));
    return "\uFEFF" + lines.join("\r\n") + "\r\n";
  }

  return {
    hasWebCrypto: hasWebCrypto, ecpayUrlEncode: ecpayUrlEncode, invoiceUrlEncode: invoiceUrlEncode, urlDecode: urlDecode,
    percentCase: percentCase, parseJson: parseJson, paramsFromJson: paramsFromJson, paramsFromForm: paramsFromForm,
    paramsFromRows: paramsFromRows, checkParams: checkParams, checkMacValue: checkMacValue, compareCheckMac: compareCheckMac,
    keyInfo: keyInfo, keyInfoBytes: keyInfoBytes, keyErrors: keyErrors, aesEncrypt: aesEncrypt, aesDecrypt: aesDecrypt,
    b64decodeStrict: b64decodeStrict, b64encode: b64encode, formatJson: formatJson, minifyJson: minifyJson,
    uriComponentEncode: uriComponentEncode, uriComponentDecode: uriComponentDecode,
    formUrlEncode: formUrlEncode, formUrlDecode: formUrlDecode, urlCodecTransform: urlCodecTransform,
    JSON_MAX_CHARS: JSON_MAX_CHARS, URL_MAX_CHARS: URL_MAX_CHARS, MASK: MASK, wellFormed: wellFormed,
    newebKeyErrors: newebKeyErrors, tradeInfoEncrypt: tradeInfoEncrypt, tradeInfoDecrypt: tradeInfoDecrypt,
    tradeSha: tradeSha, compareTradeSha: compareTradeSha, buildPhpQuery: buildPhpQuery, hexDecodeStrict: hexDecodeStrict,
    twTaxIdBreakdown: twTaxIdBreakdown, twIdValidate: twIdValidate, twIdBatch: twIdBatch, twIdBatchCsv: twIdBatchCsv, csvCell: csvCell, TW_ID_TYPES: TW_ID_TYPES,
    newebMpgEncrypt: newebMpgEncrypt, newebMpgDecryptVerify: newebMpgDecryptVerify,
    padPkcs7Custom: padPkcs7Custom, stripPkcs7Custom: stripPkcs7Custom, unixTimestampNow: unixTimestampNow,
    validateInvoiceData: validateInvoiceData, buildInvoiceIssueRequest: buildInvoiceIssueRequest, INV_ENDPOINTS: INV_ENDPOINTS,
    detectPayloadFormat: detectPayloadFormat, parseWebhookPayload: parseWebhookPayload, hex: hex,
    md5Hex: md5Hex, md5Bytes: md5Bytes, paramsFromLines: paramsFromLines, looksLikeLineParams: looksLikeLineParams,
    normEncryptType: normEncryptType, buildEinvoicePayload: buildEinvoicePayload,
    ecInvEncrypt: ecInvEncrypt, ecInvDecrypt: ecInvDecrypt, ecInvKeyErrors: ecInvKeyErrors, ecInvAsciiInfo: ecInvAsciiInfo,
    vatParseAmount: vatParseAmount, vatSingle: vatSingle, vatAllowance: vatAllowance, vatOrder: vatOrder,
    vatOrderCsv: vatOrderCsv, vatCsvCell: vatCsvCell, vatFmt: vatFmt,
  };
});
