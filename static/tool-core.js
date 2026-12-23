/* 開發工具核心演算法（瀏覽器與 Node 共用；不含 DOM）
   - 只使用原生 Web Crypto（SubtleCrypto.digest / importKey / encrypt / decrypt），不自行實作 AES 或 SHA-256。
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
  function paramsFromForm(text) {
    var res = { params: [], errors: [], warnings: [] };
    var t = text;
    var trimmed = t.replace(/^[\s]+|[\s]+$/g, "");
    if (trimmed !== t) { res.warnings.push("已忽略表單字串最前面或最後面的空白、換行（URL 編碼後的值不會含有原始空白）。"); t = trimmed; }
    if (t.charAt(0) === "?") { res.warnings.push("已忽略開頭的 ?（網址查詢字串的分隔符號，不屬於參數）。"); t = t.slice(1); }
    if (!t) { res.errors.push("沒有輸入表單字串。"); return res; }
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

  /* ---------- CheckMacValue 計算 ---------- */
  var MASK = "●●●●●●●●";
  function cmpKey(a, b) { var x = a.toLowerCase(), y = b.toLowerCase(); return x < y ? -1 : x > y ? 1 : 0; }
  // 共用檢查：重複名稱、CheckMacValue、空白、型別
  function checkParams(params) {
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
    if (et && et.value !== "1") warnings.push("EncryptType 不是 1。本工具只計算 SHA-256（EncryptType=1）的檢查碼。");
    if (!kept.length && !errors.length) errors.push("沒有可計算的參數。");
    return { errors: errors, warnings: warnings, kept: kept, excluded: excluded };
  }
  async function checkMacValue(params, hashKey, hashIV) {
    var s = subtle(); if (!s) throw err("NO_WEBCRYPTO", "此瀏覽器不支援 Web Crypto API。");
    var chk = checkParams(params);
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
    var digest = new Uint8Array(await s.digest("SHA-256", utf8(lowered)));
    var hashLower = hex(digest, false);
    // 遮蔽版本：依相同結構組出，金鑰位置改成 ●（不用字串取代，避免金鑰剛好出現在參數值時漏遮）
    var encMid = ecpayUrlEncode("&" + joined + "&HashIV=");
    var combinedMasked = "HashKey=" + MASK + "&" + joined + "&HashIV=" + MASK;
    var encodedMasked = ecpayUrlEncode("HashKey=") + MASK + encMid + MASK;
    var loweredMasked = ecpayUrlEncode("HashKey=").toLowerCase() + MASK + encMid.toLowerCase() + MASK;
    return {
      ok: true, errors: [], warnings: warnings,
      original: chk.kept.map(function (p) { return { key: p.key, value: p.value }; }),
      excluded: chk.excluded.map(function (p) { return { key: p.key, value: p.value }; }),
      sorted: sorted.map(function (p) { return { key: p.key, value: p.value }; }),
      joined: joined, combined: combined, encoded: encoded, lowered: lowered,
      combinedMasked: combinedMasked, encodedMasked: encodedMasked, loweredMasked: loweredMasked,
      hashLower: hashLower, checkMacValue: hashLower.toUpperCase()
    };
  }
  function compareCheckMac(computed, supplied) {
    var s = String(supplied == null ? "" : supplied);
    var t = s.trim();
    var notes = [];
    if (t !== s) notes.push("待驗證值前後有空白，比對時已忽略。");
    if (!t) return { status: "empty", notes: ["沒有輸入待驗證的 CheckMacValue。"] };
    if (!/^[0-9A-Fa-f]+$/.test(t)) notes.push("待驗證值含有十六進位以外的字元，可能複製時多了其他文字或被編碼。");
    else if (t.length !== 64) notes.push("待驗證值長度是 " + t.length + " 個字元；SHA-256 檢查碼應為 64 個十六進位字元" + (t.length === 32 ? "（32 個字元通常是 MD5 檢查碼，例如 EncryptType=0 的舊規格）" : "") + "。");
    var match = t.toUpperCase() === computed.toUpperCase();
    if (match && t !== computed.toUpperCase()) notes.push("內容一致，但待驗證值不是全大寫；綠界規格的 CheckMacValue 為大寫。");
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
     輸入最多兩位小數；稅額四捨五入到整數元。 */
  var VAT_MAX_CENTS = 1e13; // 1,000 億元
  function vatParseAmount(s, label) {
    var t = String(s == null ? "" : s).trim().replace(/[,，]/g, "");
    if (t === "") return { ok: false, empty: true, msg: "請輸入" + label + "。" };
    if (!/^\d+(\.\d{1,2})?$/.test(t)) return { ok: false, msg: label + "必須是 0 以上的數字，最多兩位小數（可含千分位逗號）。" };
    var p = t.split("."), cents = Number(p[0]) * 100 + (p[1] ? Number((p[1] + "0").slice(0, 2)) : 0);
    if (!(cents <= VAT_MAX_CENTS)) return { ok: false, msg: label + "超過可計算的上限（1,000 億元）。" };
    return { ok: true, cents: cents, text: t };
  }
  // 非負整數 a/b 的四捨五入（b > 0）
  function vatDivRound(a, b) { return Math.floor((2 * a + b) / (2 * b)); }
  function vatFromUntaxedCents(u) { var tax = vatDivRound(u * 5, 10000) * 100; return { untaxed: u, tax: tax, taxed: u + tax }; }
  function vatFromTaxedCents(t) { var u = vatDivRound(t * 100, 10500) * 100; return { untaxed: u, tax: t - u, taxed: t }; }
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
    var t = String(s == null ? "" : s).trim().replace(/[,，]/g, "");
    if (t === "") return { ok: false, msg: "數量不可空白。" };
    if (!/^\d+(\.\d{1,3})?$/.test(t)) return { ok: false, msg: "數量必須是 0 以上的數字，最多三位小數。" };
    var p = t.split(".");
    return { ok: true, milli: Number(p[0]) * 1000 + (p[1] ? Number((p[1] + "00").slice(0, 3)) : 0) };
  }
  /* 多品項：rows = [{name, qty, price, tax}]，tax 為 "untaxed"／"taxed"（省略時用 opts.mode）。
     opts: { mode: "untaxed"|"taxed", discount: 整單折扣金額（與品項金額同一含稅／未稅基準；混合基準時須指定 discountBasis）,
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
      var gross = vatDivRound(q.milli * p.cents, 1000);
      if (gross > VAT_MAX_CENTS) { errors.push("第 " + n + " 列：數量 × 單價超過可計算的上限。"); return; }
      var basis = row.tax === "taxed" || row.tax === "untaxed" ? row.tax : mode;
      items.push({ index: n, name: name, qty: qtyS === "" ? "1" : qtyS, price: p.cents, gross: gross, basis: basis, rounded: gross !== Math.round(q.milli * p.cents / 1000) ? false : (q.milli * p.cents) % 1000 !== 0 });
    });
    if (!items.length && !errors.length) errors.push("請至少輸入一筆品項（品名、數量或單價）。");
    var bases = {}; items.forEach(function (it) { bases[it.basis] = 1; });
    var mixed = !!(bases.untaxed && bases.taxed);
    var discStr = String(opts.discount == null ? "" : opts.discount).trim();
    var disc = 0, discBasis = mixed ? (opts.discountBasis === "taxed" ? "taxed" : "untaxed") : (bases.taxed ? "taxed" : "untaxed");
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
    // 折扣分攤：先把各列金額換算到折扣基準
    var weights = items.map(function (it) {
      if (it.basis === discBasis) return it.gross;
      return it.basis === "untaxed" ? vatFromUntaxedCents(it.gross).taxed : vatFromTaxedCents(it.gross).untaxed;
    });
    var wTotal = weights.reduce(function (a, b) { return a + b; }, 0);
    if (disc > 0 && wTotal <= 0) return { ok: false, errors: ["品項金額合計為 0，無法分攤整單折扣。"], warnings: warnings };
    if (disc > wTotal) return { ok: false, errors: ["整單折扣金額（" + vatFmt(disc) + "）大於品項金額合計（" + vatFmt(wTotal) + "）。"], warnings: warnings };
    var shares = weights.map(function (w) { return wTotal ? Math.floor(disc * w / wTotal) : 0; });
    // 分攤以「元」為單位：先取整數元
    shares = shares.map(function (c) { return Math.floor(c / 100) * 100; });
    var allocated = shares.reduce(function (a, b) { return a + b; }, 0);
    var remainder = disc - allocated;
    var target = -1;
    if (remainder > 0) {
      if (remTo === "last") target = items.length - 1;
      else { target = 0; for (var k = 1; k < weights.length; k++) if (weights[k] > weights[target]) target = k; }
      shares[target] += remainder;
    }
    items.forEach(function (it, i) {
      var shareBasis = shares[i];
      // 把分攤額換回該列本身的基準
      var share = shareBasis;
      if (it.basis !== discBasis) share = it.basis === "untaxed" ? vatFromTaxedCents(shareBasis).untaxed : vatFromUntaxedCents(shareBasis).taxed;
      if (share > it.gross) share = it.gross;
      it.discountShare = share;
      it.discountShareBasis = shareBasis;
      it.net = it.gross - share;
      var r = it.basis === "taxed" ? vatFromTaxedCents(it.net) : vatFromUntaxedCents(it.net);
      it.untaxed = r.untaxed; it.tax = r.tax; it.taxed = r.taxed;
      it.remainderTarget = i === target;
    });
    var sum = { gross: 0, discount: 0, net: 0, untaxed: 0, tax: 0, taxed: 0 };
    items.forEach(function (it) { sum.gross += it.gross; sum.discount += it.discountShare; sum.net += it.net; sum.untaxed += it.untaxed; sum.tax += it.tax; sum.taxed += it.taxed; });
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
    var lines = [["項次", "品名", "數量", "單價", "金額基準", "金額", "分攤折扣", "折扣後金額", "未稅金額", "稅額", "含稅金額", "備註"].join(",")];
    o.items.forEach(function (it) {
      lines.push([it.index, vatCsvCell(it.name), vatCsvCell(it.qty), vatCsvNum(it.price), it.basis === "taxed" ? "含稅" : "未稅",
        vatCsvNum(it.gross), vatCsvNum(it.discountShare), vatCsvNum(it.net), vatCsvNum(it.untaxed), vatCsvNum(it.tax), vatCsvNum(it.taxed),
        it.remainderTarget ? "折扣分攤尾差 " + vatFmt(o.remainder) + " 元歸此列" : ""].map(function (x, i) { return i === 1 || i === 2 ? x : vatCsvCell(x); }).join(","));
    });
    var s = o.sum;
    lines.push(["", "逐筆四捨五入加總", "", "", "", vatCsvNum(s.gross), vatCsvNum(s.discount), vatCsvNum(s.net), vatCsvNum(s.untaxed), vatCsvNum(s.tax), vatCsvNum(s.taxed), ""].join(","));
    lines.push(["", "總額回推（由含稅總額）", "", "", "", "", "", "", vatCsvNum(o.back.untaxed), vatCsvNum(o.back.tax), vatCsvNum(s.taxed), o.hasDiff ? "與逐筆加總有尾差" : "與逐筆加總一致"].join(","));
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
    padPkcs7Custom: padPkcs7Custom, stripPkcs7Custom: stripPkcs7Custom, unixTimestampNow: unixTimestampNow,
    validateInvoiceData: validateInvoiceData, buildInvoiceIssueRequest: buildInvoiceIssueRequest, INV_ENDPOINTS: INV_ENDPOINTS,
    ecInvEncrypt: ecInvEncrypt, ecInvDecrypt: ecInvDecrypt, ecInvKeyErrors: ecInvKeyErrors, ecInvAsciiInfo: ecInvAsciiInfo,
    vatParseAmount: vatParseAmount, vatSingle: vatSingle, vatAllowance: vatAllowance, vatOrder: vatOrder,
    vatOrderCsv: vatOrderCsv, vatCsvCell: vatCsvCell, vatFmt: vatFmt,
    detectPayloadFormat: detectPayloadFormat, parseWebhookPayload: parseWebhookPayload, hex: hex
  };
});
