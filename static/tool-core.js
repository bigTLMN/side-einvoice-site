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
    return { ok: true, text: fmtNode(r.root, indent || "", 0) };
  }

  return {
    hasWebCrypto: hasWebCrypto, ecpayUrlEncode: ecpayUrlEncode, invoiceUrlEncode: invoiceUrlEncode, urlDecode: urlDecode,
    percentCase: percentCase, parseJson: parseJson, paramsFromJson: paramsFromJson, paramsFromForm: paramsFromForm,
    paramsFromRows: paramsFromRows, checkParams: checkParams, checkMacValue: checkMacValue, compareCheckMac: compareCheckMac,
    keyInfo: keyInfo, keyErrors: keyErrors, aesEncrypt: aesEncrypt, aesDecrypt: aesDecrypt, b64decodeStrict: b64decodeStrict,
    b64encode: b64encode, formatJson: formatJson, MASK: MASK, wellFormed: wellFormed
  };
});
