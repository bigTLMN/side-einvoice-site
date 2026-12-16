/* 開發工具互動層：只用 textContent／createElement 輸出，不把字串當成 HTML 插入。
   不發出網路請求、不寫入任何儲存空間、不在 console 輸出內容。 */
(function () {
  "use strict";
  var C = window.ToolCore;
  if (!C) return;
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function clear(node) { while (node && node.firstChild) node.removeChild(node.firstChild); }

  /* ---------- Validation Message ---------- */
  var FIELD_RULES = [[/^(請輸入 )?HashKey/, "key"], [/^(請輸入 )?HashIV/, "iv"], [/^(JSON|參數|表格|第 \d+ 段|表單|沒有可計算|沒有輸入 JSON|明文)/, "params"], [/^(密文|Base64|沒有輸入 Data)/, "data"]];
  function setMsgs(tool, errors, warnings) {
    var eBox = $("[data-errors]", tool.root), wBox = $("[data-warnings]", tool.root);
    clear(eBox); clear(wBox);
    tool.fields().forEach(function (f) { if (f) { f.removeAttribute("aria-invalid"); } });
    (errors || []).forEach(function (m) {
      var p = el("p", "tk-msg tk-msg-err"); p.appendChild(el("strong", null, "錯誤：")); p.appendChild(document.createTextNode(m)); eBox.appendChild(p);
      FIELD_RULES.forEach(function (r) { if (r[0].test(m)) { var f = tool.field(r[1]); if (f) { f.setAttribute("aria-invalid", "true"); } } });
    });
    (warnings || []).forEach(function (m) {
      var p = el("p", "tk-msg tk-msg-warn"); p.appendChild(el("strong", null, "提醒：")); p.appendChild(document.createTextNode(m)); wBox.appendChild(p);
    });
  }

  /* ---------- Copy Button 與剪貼簿警告 ---------- */
  function writeClipboard(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (ok, bad) {
      var t = el("textarea"); t.value = text; t.setAttribute("readonly", ""); t.className = "tk-offscreen";
      document.body.appendChild(t); t.select();
      var done = false; try { done = document.execCommand("copy"); } catch (e) {}
      t.value = ""; document.body.removeChild(t);
      if (done) ok(); else bad(new Error("copy"));
    });
  }
  function clipWarn(tool, show) {
    var box = $("[data-clipwarn]", tool.root);
    if (!box) {
      box = el("div", "tk-clip"); box.setAttribute("data-clipwarn", ""); box.setAttribute("role", "status");
      box.appendChild(el("p", null, "剪貼簿目前含有交易資料或金鑰。貼上到需要的地方後，建議清除剪貼簿；剪貼簿內容不在本工具的控制範圍內。"));
      var b = el("button", "tk-btn", "清除剪貼簿"); b.type = "button";
      b.addEventListener("click", function () {
        writeClipboard(" ").then(function () { box.hidden = true; flash(b, "已清除"); }, function () { flash(b, "無法清除，請手動複製其他文字覆蓋"); });
      });
      box.appendChild(b);
      var anchor = $("[data-warnings]", tool.root); anchor.parentNode.insertBefore(box, anchor.nextSibling);
    }
    box.hidden = !show;
  }
  function flash(btn, text) {
    var old = btn.getAttribute("data-label") || btn.textContent;
    btn.setAttribute("data-label", old); btn.textContent = text; btn.classList.add("is-done");
    clearTimeout(btn._t); btn._t = setTimeout(function () { btn.textContent = old; btn.classList.remove("is-done"); }, 1600);
  }
  function doCopy(tool, btn, text, sensitive) {
    if (!text) { flash(btn, "沒有內容"); return; }
    writeClipboard(text).then(function () { flash(btn, "已複製"); if (sensitive) clipWarn(tool, true); },
      function () { flash(btn, "複製失敗"); });
  }

  /* ---------- Key Input：顯示／遮蔽、位元組計數 ---------- */
  function setupKeys(tool) {
    $$("[data-reveal]", tool.root).forEach(function (b) {
      var inp = document.getElementById(b.getAttribute("data-reveal"));
      b.addEventListener("click", function () {
        var show = inp.type === "password";
        inp.type = show ? "text" : "password";
        b.setAttribute("aria-pressed", show ? "true" : "false"); b.textContent = show ? "隱藏" : "顯示";
      });
    });
    $$("[data-keymeter]", tool.root).forEach(function (m) {
      var inp = document.getElementById(m.getAttribute("data-keymeter"));
      var upd = function () {
        if (!inp.value) { m.textContent = ""; m.className = "tk-meter"; return; }
        var k = C.keyInfo(inp.value);
        m.textContent = k.bytes + " / 16 位元組"; m.className = "tk-meter " + (k.bytes === 16 ? "is-ok" : "is-bad");
      };
      inp.addEventListener("input", upd); m._upd = upd;
    });
  }
  function maskKeys(tool) {
    $$("[data-reveal]", tool.root).forEach(function (b) {
      var inp = document.getElementById(b.getAttribute("data-reveal"));
      inp.type = "password"; b.setAttribute("aria-pressed", "false"); b.textContent = "顯示";
    });
  }

  /* ---------- Step-by-step Calculation ---------- */
  function renderSteps(tool) {
    var ol = $("[data-steps]", tool.root); clear(ol);
    (tool.steps || []).forEach(function (s, i) {
      var li = el("li", "tk-step" + (s.masked ? " is-masked" : ""));
      var hd = el("div", "tk-step-hd");
      hd.appendChild(el("span", "tk-step-n", String(i + 1)));
      var h = el("h4", "tk-step-t", s.title); hd.appendChild(h);
      if (s.masked) hd.appendChild(el("span", "tk-tag tk-tag-warn", tool.revealed ? "含金鑰・已顯示" : "含金鑰・已遮蔽"));
      if (s.value != null) {
        var b = el("button", "tk-btn tk-btn-sm", "複製"); b.type = "button";
        var locked = s.masked && !tool.revealed;
        b.disabled = locked;
        b.setAttribute("aria-label", "複製步驟 " + (i + 1) + "：" + s.title + (locked ? "（需先顯示含金鑰的中間結果）" : ""));
        b.addEventListener("click", function () { doCopy(tool, b, (tool.steps && tool.steps[i]) ? tool.steps[i].value : "", !!s.sensitive); });
        hd.appendChild(b);
      }
      li.appendChild(hd);
      if (s.desc) li.appendChild(el("p", "tk-step-d", s.desc));
      if (s.value != null) {
        var pre = el("pre", "tk-pre", s.masked && !tool.revealed ? s.maskedValue : s.value);
        pre.tabIndex = 0; pre.setAttribute("role", "region"); pre.setAttribute("aria-label", "步驟 " + (i + 1) + " 內容");
        li.appendChild(pre);
      }
      if (s.extra) li.appendChild(s.extra);
      ol.appendChild(li);
    });
    var rb = $("[data-reveal-steps]", tool.root);
    if (rb) {
      var any = (tool.steps || []).some(function (s) { return s.masked; });
      rb.hidden = !any; rb.textContent = tool.revealed ? "重新遮蔽含金鑰的中間結果" : "顯示含金鑰的中間結果";
      rb.setAttribute("aria-expanded", tool.revealed ? "true" : "false");
    }
  }
  function setupReveal(tool) {
    var rb = $("[data-reveal-steps]", tool.root), box = $("[data-confirm]", tool.root);
    if (!rb) return;
    rb.addEventListener("click", function () {
      if (tool.revealed) { tool.revealed = false; renderSteps(tool); return; }
      box.hidden = false; $("[data-confirm-yes]", box).focus();
    });
    $("[data-confirm-yes]", box).addEventListener("click", function () { box.hidden = true; tool.revealed = true; renderSteps(tool); rb.focus(); });
    $("[data-confirm-no]", box).addEventListener("click", function () { box.hidden = true; rb.focus(); });
  }

  function showResult(tool, on) {
    $("[data-empty]", tool.root).hidden = on; $("[data-result]", tool.root).hidden = !on;
  }
  function verdict(tool, kind, text) {
    var v = $("[data-verdict]", tool.root);
    if (!kind) { v.hidden = true; v.textContent = ""; v.className = "tk-verdict"; return; }
    v.hidden = false; v.className = "tk-verdict is-" + kind; v.textContent = text;
  }
  function notes(tool, list) {
    var n = $("[data-notes]", tool.root); clear(n);
    if (!list || !list.length) { n.hidden = true; return; }
    list.forEach(function (t) { n.appendChild(el("p", null, t)); });
    n.hidden = false;
  }

  /* ---------- 共用：模式、清除、範例 ---------- */
  function modeOf(tool) { var r = $("input[type=radio][name$='-mode']:checked", tool.root); return r ? r.value : ""; }
  function resetOutput(tool) {
    tool.steps = null; tool.revealed = false; tool.last = null;
    setMsgs(tool, [], []); verdict(tool, null); notes(tool, []);
    var c = $("[data-confirm]", tool.root); if (c) c.hidden = true;
    $$("output", tool.root).forEach(function (o) { o.textContent = ""; });
    var hints = $("[data-hints]", tool.root); if (hints) hints.hidden = true;
    var vo = $("[data-verify-out]", tool.root); if (vo) vo.hidden = true;
    renderSteps(tool); showResult(tool, false);
  }
  function resetAll(tool) {
    $$("input[type=text], input[type=password], textarea", tool.root).forEach(function (i) { i.value = ""; i.removeAttribute("aria-invalid"); });
    maskKeys(tool);
    $$("[data-keymeter]", tool.root).forEach(function (m) { if (m._upd) m._upd(); });
    if (tool.resetExtra) tool.resetExtra();
    var note = $("[data-example-note]", tool.root); if (note) note.hidden = true;
    resetOutput(tool);
  }

  /* ---------- CheckMacValue 工具 ---------- */
  var CMV_EX = {
    key: "pwFHCqoQZGmho4w6", iv: "EkRm7iFT261dpevs",
    params: [["TradeDesc", "促銷方案"], ["PaymentType", "aio"], ["MerchantTradeDate", "2023/03/12 15:30:23"], ["MerchantTradeNo", "ecpay20230312153023"],
      ["MerchantID", "3002607"], ["ReturnURL", "https://www.ecpay.com.tw/receive.php"], ["ItemName", "Apple iphone 15"], ["TotalAmount", "30000"],
      ["ChoosePayment", "ALL"], ["EncryptType", "1"]],
    mac: "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840"
  };
  function initCmv(root) {
    var tool = { root: root, steps: null, revealed: false };
    var rows = $("[data-rows]", root), fmt = "json";
    tool.field = function (k) { return { key: $("#cmv-key"), iv: $("#cmv-iv"), params: fmt === "json" ? $("#cmv-json") : fmt === "form" ? $("#cmv-form") : $(".tk-kv", root) }[k] || null; };
    tool.fields = function () { return [$("#cmv-key"), $("#cmv-iv"), $("#cmv-json"), $("#cmv-form"), $(".tk-kv", root), $("#cmv-supplied")]; };
    function addRow(k, v) {
      var tr = el("tr"), n = rows.children.length + 1;
      var td1 = el("td"), td2 = el("td"), td3 = el("td");
      var a = el("input", "tk-input tk-mono"), b = el("input", "tk-input tk-mono");
      [a, b].forEach(function (x) {
        x.type = "text"; x.setAttribute("autocomplete", "off"); x.setAttribute("autocapitalize", "off"); x.setAttribute("autocorrect", "off");
        x.spellcheck = false; x.setAttribute("data-1p-ignore", "true"); x.setAttribute("data-lpignore", "true"); x.setAttribute("data-bwignore", "true");
        x.setAttribute("data-form-type", "other"); x.setAttribute("data-sensitive-input", "");
      });
      a.setAttribute("data-k", ""); b.setAttribute("data-v", "");
      a.value = k || ""; b.value = v || "";
      var del = el("button", "tk-btn tk-btn-sm tk-del", "刪除"); del.type = "button";
      del.addEventListener("click", function () { tr.parentNode.removeChild(tr); relabel(); if (!rows.children.length) addRow(); });
      td1.appendChild(a); td2.appendChild(b); td3.appendChild(del);
      tr.appendChild(td1); tr.appendChild(td2); tr.appendChild(td3); rows.appendChild(tr); relabel();
      return a;
    }
    function relabel() {
      $$("tr", rows).forEach(function (tr, i) {
        $("[data-k]", tr).setAttribute("aria-label", "第 " + (i + 1) + " 列參數名稱");
        $("[data-v]", tr).setAttribute("aria-label", "第 " + (i + 1) + " 列值");
        $(".tk-del", tr).setAttribute("aria-label", "刪除第 " + (i + 1) + " 列");
      });
    }
    function setRows(list) { clear(rows); (list.length ? list : [["", ""], ["", ""], ["", ""]]).forEach(function (p) { addRow(p[0], p[1]); }); }
    tool.resetExtra = function () { setRows([]); };
    $("[data-add-row]", root).addEventListener("click", function () { addRow().focus(); });
    // 輸入格式分頁（方向鍵切換）
    var tabs = $$("[role=tab]", root);
    function selectTab(t, focus) {
      fmt = t.getAttribute("data-fmt");
      tabs.forEach(function (x) {
        var on = x === t; x.setAttribute("aria-selected", on ? "true" : "false"); x.tabIndex = on ? 0 : -1;
        document.getElementById(x.getAttribute("aria-controls")).hidden = !on;
      });
      if (focus) t.focus();
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { selectTab(t); });
      t.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
        if (j === null) return; e.preventDefault(); selectTab(tabs[(j + tabs.length) % tabs.length], true);
      });
    });
    function applyMode() {
      var verify = modeOf(tool) === "verify";
      $$("[data-verify-only]", root).forEach(function (x) { x.hidden = !verify; });
      $("[data-run-label]", root).textContent = verify ? "驗證 CheckMacValue" : "計算 CheckMacValue";
      resetOutput(tool);
    }
    $$("input[name=cmv-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $("[data-example]", root).addEventListener("click", function () {
      $("#cmv-key").value = CMV_EX.key; $("#cmv-iv").value = CMV_EX.iv;
      var o = {}; CMV_EX.params.forEach(function (p) { o[p[0]] = p[1]; });
      $("#cmv-json").value = JSON.stringify(o, null, 2);
      setRows(CMV_EX.params);
      $("#cmv-form").value = CMV_EX.params.map(function (p) { return C.invoiceUrlEncode(p[0], true) + "=" + C.invoiceUrlEncode(p[1], true); }).join("&");
      if (modeOf(tool) === "verify") $("#cmv-supplied").value = CMV_EX.mac;
      $("[data-example-note]", root).hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#cmv-key").focus(); });
    $("[data-copy=cmv-result]", root).addEventListener("click", function (e) { doCopy(tool, e.currentTarget, $("#cmv-result").textContent, false); });
    async function run() {
      resetOutput(tool);
      var parsed;
      if (fmt === "json") parsed = C.paramsFromJson($("#cmv-json").value);
      else if (fmt === "form") parsed = C.paramsFromForm($("#cmv-form").value);
      else parsed = C.paramsFromRows($$("tr", rows).map(function (tr) { return { key: $("[data-k]", tr).value, value: $("[data-v]", tr).value }; }));
      if (parsed.errors.length) { setMsgs(tool, parsed.errors.concat(!$("#cmv-key").value ? ["請輸入 HashKey。"] : [], !$("#cmv-iv").value ? ["請輸入 HashIV。"] : []), parsed.warnings); return; }
      var r;
      try { r = await C.checkMacValue(parsed.params, $("#cmv-key").value, $("#cmv-iv").value); }
      catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法計算。" : "計算時發生未預期的錯誤。"], []); return; }
      var warns = parsed.warnings.concat(r.warnings || []);
      if (!r.ok) { setMsgs(tool, r.errors, warns); return; }
      var verify = modeOf(tool) === "verify", cmp = null, supplied = $("#cmv-supplied").value;
      if (verify) {
        var inParam = r.excluded.filter(function (p) { return p.key.toLowerCase() === "checkmacvalue"; })[0];
        if (!supplied.trim() && inParam) { supplied = inParam.value; warns.push("待驗證欄位是空的，已使用交易參數中的 CheckMacValue 比對。"); }
        else if (supplied.trim() && inParam && inParam.value.trim().toUpperCase() !== supplied.trim().toUpperCase()) warns.push("交易參數中的 CheckMacValue 與待驗證欄位不同，已使用待驗證欄位的值比對。");
        cmp = C.compareCheckMac(r.checkMacValue, supplied);
        if (cmp.status === "empty") { setMsgs(tool, ["請輸入待驗證的 CheckMacValue，或在交易參數中包含 CheckMacValue。"], warns); return; }
      } else if (r.excluded.length) warns.push("交易參數中的 CheckMacValue 不參與計算，已排除。");
      setMsgs(tool, [], warns);
      tool.last = r;
      var lines = function (ps) { return ps.map(function (p) { return p.key + "=" + p.value; }).join("\n"); };
      tool.steps = [
        { title: "原始參數", desc: "依輸入順序列出 " + r.original.length + " 個參數" + (r.excluded.length ? "（已排除 CheckMacValue）" : "") + "，值未做任何修改。", value: lines(r.original), sensitive: true },
        { title: "依參數名稱排序", desc: "依參數名稱的英文字母 A→Z 排序（不分大小寫），以 & 串接。", value: r.joined, sensitive: true },
        { title: "前面加 HashKey、後面加 HashIV", value: r.combined, maskedValue: r.combinedMasked, masked: true, sensitive: true },
        { title: "URL Encode（綠界 .NET 編碼規則）", desc: "UTF-8 逐位元組編碼；空白轉 +；英數字與 - _ . ! * ( ) 不編碼。", value: r.encoded, maskedValue: r.encodedMasked, masked: true, sensitive: true },
        { title: "整串轉小寫", value: r.lowered, maskedValue: r.loweredMasked, masked: true, sensitive: true },
        { title: "SHA-256 雜湊（十六進位）", desc: "以 Web Crypto SubtleCrypto.digest 計算。", value: r.hashLower },
        { title: "轉大寫，得到 CheckMacValue", value: r.checkMacValue }
      ];
      $("#cmv-result").textContent = r.checkMacValue;
      if (verify) {
        $("#cmv-supplied-out").textContent = cmp.supplied; $("[data-verify-out]", root).hidden = false;
        if (cmp.status === "match") verdict(tool, "ok", "一致：本機重新計算的 CheckMacValue 與待驗證的值相同。這不代表付款成功，也沒有驗證訂單狀態、金額或來源。");
        else { verdict(tool, "bad", "不一致：本機重新計算的 CheckMacValue 與待驗證的值不同。"); $("[data-hints]", root).hidden = false; }
        notes(tool, cmp.notes);
      } else verdict(tool, "ok", "計算完成。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool);
    return tool;
  }

  /* ---------- AES 工具 ---------- */
  var AES_EX = {
    key: "ejCk326UnaZWKisg", iv: "q9jcZX8Ib9LM8wYk", plain: '{"Name":"Test","ID":"A123456789"}',
    upper: "uvI4yrErM37XNQkXGAgRgJAgHn2t72jahaMZzYhWL1HmvH4WV18VJDP2i9pTbC+tby5nxVExLLFyAkbjbS2Dvg==",
    lower: "ZD/z07UvdmL3aYz0tsVo+bFXF5VldNcns6ezyfea777KOmLiizrUNDYe+v1bh2QTT4AySf1NICgXxWXB6f7c6A=="
  };
  var CASE_TXT = { upper: "大寫（例如 %7B）", lower: "小寫（例如 %7b）", mixed: "大小寫混用", none: "沒有百分比編碼" };
  function initAes(root) {
    var tool = { root: root, steps: null, revealed: false };
    tool.field = function (k) { return { key: $("#aes-key"), iv: $("#aes-iv"), params: $("#aes-plain"), data: $("#aes-data") }[k] || null; };
    tool.fields = function () { return [$("#aes-key"), $("#aes-iv"), $("#aes-plain"), $("#aes-data")]; };
    function upper() { var r = $("input[name=aes-case]:checked", root); return !r || r.value === "upper"; }
    function applyMode() {
      var dec = modeOf(tool) === "dec";
      $$("[data-enc-only]", root).forEach(function (x) { x.hidden = dec; });
      $$("[data-dec-only]", root).forEach(function (x) { x.hidden = !dec; });
      $("[data-run-label]", root).textContent = dec ? "解密" : "加密";
      resetOutput(tool);
    }
    $$("input[name=aes-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    tool.resetExtra = function () {};
    function fmtBtn(indent) {
      return function () {
        var ta = $("#aes-plain"), f = C.formatJson(ta.value, indent);
        if (!f.ok) { setMsgs(tool, [f.error], []); return; }
        ta.value = f.text; setMsgs(tool, [], [indent ? "已依你的要求格式化 JSON（鍵的順序與數值原文不變）。加密會使用目前輸入框中的文字。" : "已依你的要求壓縮 JSON（鍵的順序與數值原文不變）。加密會使用目前輸入框中的文字。"]);
      };
    }
    $("[data-json-format]", root).addEventListener("click", fmtBtn("  "));
    $("[data-json-compact]", root).addEventListener("click", fmtBtn(""));
    $("[data-example]", root).addEventListener("click", function () {
      $("#aes-key").value = AES_EX.key; $("#aes-iv").value = AES_EX.iv;
      $$("[data-keymeter]", root).forEach(function (m) { if (m._upd) m._upd(); });
      if (modeOf(tool) === "dec") $("#aes-data").value = upper() ? AES_EX.upper : AES_EX.lower;
      else $("#aes-plain").value = AES_EX.plain;
      $("[data-example-note]", root).hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#aes-key").focus(); });
    async function run() {
      resetOutput(tool);
      var dec = modeOf(tool) === "dec", r;
      try {
        r = dec ? await C.aesDecrypt($("#aes-data").value, $("#aes-key").value, $("#aes-iv").value)
          : await C.aesEncrypt($("#aes-plain").value, $("#aes-key").value, $("#aes-iv").value, upper());
      } catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
      if (!dec) {
        if (!r.ok) { setMsgs(tool, r.errors, r.warnings); return; }
        setMsgs(tool, [], r.warnings);
        tool.steps = [
          { title: "JSON 格式檢查", desc: "有效的 JSON（最外層：" + (r.jsonRootType === "object" ? "物件" : r.jsonRootType === "array" ? "陣列" : "純值") + "）。加密使用輸入框中的原文，未重新排序或改寫。" },
          { title: "URL Encode（百分比編碼為" + (upper() ? "大寫" : "小寫") + "）", desc: "UTF-8 逐位元組編碼；空白轉 +；英數字與 - _ . 不編碼。共 " + r.encodedBytes + " 個位元組。", value: r.encoded, sensitive: true },
          { title: "AES-128-CBC 加密（PKCS7 填充）", desc: "以 Web Crypto SubtleCrypto.encrypt 執行，填充由 Web Crypto 處理一次。" + r.encodedBytes + " 位元組 → 密文 " + r.cipherBytes + " 位元組。" },
          { title: "Base64 編碼，得到 Data", value: r.data }
        ];
        verdict(tool, "ok", "加密完成。Data 密文在步驟 4，可直接複製。");
        renderSteps(tool); showResult(tool, true); return;
      }
      var st = r.steps || {};
      var steps = [];
      if (st.cipherBytes != null) steps.push({ title: "Base64 解碼", desc: "得到 " + st.cipherBytes + " 位元組的密文。" });
      if (st.plainBytes != null) steps.push({ title: "AES-128-CBC 解密並移除 PKCS7 填充", desc: "以 Web Crypto SubtleCrypto.decrypt 執行，得到 " + st.plainBytes + " 位元組。" });
      if (st.urlEncoded != null) steps.push({ title: "解密結果（URL Encode 後的文字）", desc: "百分比編碼：" + CASE_TXT[st.percentCase] + "。", value: st.urlEncoded, sensitive: true });
      if (!r.ok) {
        setMsgs(tool, r.errors, r.warnings);
        if (steps.length) { tool.steps = steps; verdict(tool, "bad", "解密沒有完成，已列出完成的步驟。"); renderSteps(tool); showResult(tool, true); }
        return;
      }
      setMsgs(tool, [], r.warnings);
      steps.push({ title: "URL Decode 後的原始文字", desc: "這是解密出的原文，未經格式化。", value: r.text, sensitive: true });
      var extra = null;
      if (r.json) {
        extra = el("div", "tk-row");
        var fb = el("button", "tk-btn", "格式化顯示 JSON"); fb.type = "button"; fb.setAttribute("aria-expanded", "false");
        fb.addEventListener("click", function () {
          if (tool.steps.length > steps.length) { tool.steps.pop(); renderSteps(tool); return; }
          var f = C.formatJson(r.text, "  ");
          tool.steps.push({ title: "格式化後的 JSON（僅供閱讀）", desc: "鍵的順序與數值原文不變；原始文字仍以上一步為準。", value: f.text, sensitive: true });
          renderSteps(tool);
        });
        extra.appendChild(fb);
      }
      steps.push({ title: "JSON 檢查", desc: r.json ? "結果是有效的 JSON。" : r.jsonError + " 上一步顯示的是實際解密出的文字，本工具不會改寫成 JSON。", extra: extra });
      tool.steps = steps;
      if (r.json) verdict(tool, "ok", "解密完成，結果是有效的 JSON。成功解密不代表資料完整或來源已驗證。");
      else verdict(tool, "warn", "解密完成，但結果不是有效的 JSON。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool);
    return tool;
  }

  /* ---------- 啟動與生命週期 ---------- */
  var tools = [];
  $$("[data-tool]").forEach(function (root) {
    var kind = root.getAttribute("data-tool");
    var t = kind === "cmv" ? initCmv(root) : kind === "aes" ? initAes(root) : null;
    if (!t) return;
    tools.push(t);
    if (!C.hasWebCrypto()) {
      $("[data-nocrypto]", root).hidden = false;
      $$("[data-run], [data-example]", root).forEach(function (b) { b.disabled = true; });
    }
    // Ctrl/⌘ + Enter 執行
    root.addEventListener("keydown", function (e) { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); t.run(); } });
    resetAll(t);
  });
  function wipe() { tools.forEach(resetAll); }
  // 離開頁面時清空；從 BFCache 返回時再清一次（瀏覽器可能保留整個頁面狀態）
  window.addEventListener("pagehide", wipe);
  window.addEventListener("pageshow", function (e) { if (e.persisted) wipe(); });
  window.ToolUI = { wipe: wipe };
})();
