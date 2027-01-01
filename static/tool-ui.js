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
  function narrow() { return window.innerWidth < 900; }

  /* ---------- Validation Message ---------- */
  var FIELD_RULES = [[/^(請輸入 )?HashKey/, "key"], [/^(請輸入 )?HashIV/, "iv"], [/^(JSON|參數|表格|第 \d+ 段|表單|沒有可計算|沒有輸入 JSON|明文|TradeInfo|Payload)/, "params"], [/^(密文|Base64|沒有輸入 Data)/, "data"]];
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
    var lab = btn.querySelector("[data-btn-label]");
    if (lab) {
      var oldLab = btn.getAttribute("data-label") || lab.textContent;
      btn.setAttribute("data-label", oldLab); lab.textContent = text; btn.classList.add("is-done");
      clearTimeout(btn._t); btn._t = setTimeout(function () { lab.textContent = oldLab; btn.classList.remove("is-done"); }, 1600);
      return;
    }
    var old = btn.getAttribute("data-label") || btn.textContent;
    btn.setAttribute("data-label", old); btn.textContent = text; btn.classList.add("is-done");
    clearTimeout(btn._t); btn._t = setTimeout(function () { btn.textContent = old; btn.classList.remove("is-done"); }, 1600);
  }
  function doCopy(tool, btn, text, sensitive) {
    if (!text) { flash(btn, "沒有內容"); return; }
    writeClipboard(text).then(function () { flash(btn, "已複製"); if (sensitive) clipWarn(tool, true); },
      function () { flash(btn, "複製失敗"); });
  }
  function bindCopy(tool, sel, getText, sensitive) {
    var b = $(sel, tool.root);
    if (!b) return;
    b.addEventListener("click", function (e) { doCopy(tool, e.currentTarget, typeof getText === "function" ? getText() : getText, !!sensitive); });
  }

  /* ---------- Key Input：顯示／遮蔽、位元組計數（data-keyneed，預設 16） ---------- */
  function syncRevealName(b, show) {
    var current = b.getAttribute("aria-label");
    if (!current) return;
    var rest = current.replace(/^(顯示|隱藏)\s*/, "");
    if (rest === current) return;
    b.setAttribute("aria-label", (show ? "隱藏 " : "顯示 ") + rest);
  }
  function setupKeys(tool) {
    $$("[data-reveal]", tool.root).forEach(function (b) {
      var inp = document.getElementById(b.getAttribute("data-reveal"));
      b.addEventListener("click", function () {
        var show = inp.type === "password";
        inp.type = show ? "text" : "password";
        b.setAttribute("aria-pressed", show ? "true" : "false");
        var revealLab = b.querySelector("[data-reveal-label]");
        if (revealLab) revealLab.textContent = show ? "隱藏" : "顯示";
        else b.textContent = show ? "隱藏" : "顯示";
        syncRevealName(b, show);
      });
    });
    $$("[data-keymeter]", tool.root).forEach(function (m) {
      var inp = document.getElementById(m.getAttribute("data-keymeter"));
      var need = parseInt(m.getAttribute("data-keyneed") || "16", 10) || 16;
      var upd = function () {
        if (!inp.value) { m.textContent = ""; m.className = "tk-meter"; return; }
        var k = C.keyInfoBytes ? C.keyInfoBytes(inp.value, need) : C.keyInfo(inp.value);
        m.textContent = k.bytes + " / " + need + " 位元組";
        m.className = "tk-meter " + (k.bytes === need ? "is-ok" : "is-bad");
      };
      inp.addEventListener("input", upd); m._upd = upd;
    });
  }
  function maskKeys(tool) {
    $$("[data-reveal]", tool.root).forEach(function (b) {
      var inp = document.getElementById(b.getAttribute("data-reveal"));
      inp.type = "password"; b.setAttribute("aria-pressed", "false");
      var resetLab = b.querySelector("[data-reveal-label]");
      if (resetLab) resetLab.textContent = "顯示";
      else b.textContent = "顯示";
      syncRevealName(b, false);
    });
  }
  function refreshMeters(tool) {
    $$("[data-keymeter]", tool.root).forEach(function (m) { if (m._upd) m._upd(); });
  }

  /* ---------- Step-by-step Calculation ---------- */
  function renderSteps(tool) {
    var ol = $("[data-steps]", tool.root); if (!ol) return; clear(ol);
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
  function collapseSteps(tool) {
    var wrap = $("[data-steps-wrap]", tool.root);
    if (wrap) wrap.open = false;
  }
  function setupReveal(tool) {
    var rb = $("[data-reveal-steps]", tool.root), box = $("[data-confirm]", tool.root);
    if (!rb) return;
    rb.addEventListener("click", function () {
      if (tool.revealed) { tool.revealed = false; renderSteps(tool); return; }
      if (box) { box.hidden = false; $("[data-confirm-yes]", box).focus(); }
      else { tool.revealed = true; renderSteps(tool); }
    });
    if (!box) return;
    $("[data-confirm-yes]", box).addEventListener("click", function () { box.hidden = true; tool.revealed = true; renderSteps(tool); rb.focus(); });
    $("[data-confirm-no]", box).addEventListener("click", function () { box.hidden = true; rb.focus(); });
  }

  function showResult(tool, on) {
    $("[data-empty]", tool.root).hidden = on; $("[data-result]", tool.root).hidden = !on;
    var jump = $("[data-jump-result]", tool.root);
    if (jump) {
      jump.hidden = !(on && narrow());
    }
    if (on) collapseSteps(tool);
  }
  function setupJump(tool) {
    var jump = $("[data-jump-result]", tool.root);
    if (!jump) return;
    jump.addEventListener("click", function () {
      var h = $("[data-result-heading]", tool.root) || $("[data-out-panel] .tk-panel-t", tool.root);
      if (!h) return;
      try { h.focus({ preventScroll: true }); } catch (e) { try { h.focus(); } catch (e2) {} }
      try { h.scrollIntoView({ block: "nearest", behavior: "smooth" }); } catch (e3) {}
    });
  }
  function verdict(tool, kind, text) {
    var v = $("[data-verdict]", tool.root);
    if (!kind) { v.hidden = true; v.textContent = ""; v.className = "tk-verdict"; return; }
    v.hidden = false; v.className = "tk-verdict is-" + kind; v.textContent = text;
  }
  function notes(tool, list) {
    var n = $("[data-notes]", tool.root); if (!n) return; clear(n);
    if (!list || !list.length) { n.hidden = true; return; }
    list.forEach(function (t) { n.appendChild(el("p", null, t)); });
    n.hidden = false;
  }

  /* ---------- 共用：模式、清除、範例、分頁 ---------- */
  function modeOf(tool) { var r = $("input[type=radio][name$='-mode']:checked", tool.root); return r ? r.value : ""; }
  function resetOutput(tool) {
    if (tool.invalidateRun) tool.invalidateRun();
    tool.steps = null; tool.revealed = false; tool.last = null;
    setMsgs(tool, [], []); verdict(tool, null); notes(tool, []);
    var c = $("[data-confirm]", tool.root); if (c) c.hidden = true;
    $$("output", tool.root).forEach(function (o) { o.textContent = ""; });
    $$("pre.tk-pre[id]", tool.root).forEach(function (o) { if (o.id) o.textContent = ""; });
    $$("[data-dec-rows]", tool.root).forEach(function (tb) { clear(tb); });
    $$("[data-dec-table]", tool.root).forEach(function (box) { box.hidden = true; });
    var hints = $("[data-hints]", tool.root); if (hints) hints.hidden = true;
    var vo = $("[data-verify-out]", tool.root); if (vo) vo.hidden = true;
    var jump = $("[data-jump-result]", tool.root); if (jump) jump.hidden = true;
    var cov = $("[data-coverage]", tool.root); if (cov) { clear(cov); cov.hidden = true; }
    renderSteps(tool); showResult(tool, false);
  }
  function resetAll(tool) {
    $$("input[type=text], input[type=password], input[type=search], textarea", tool.root).forEach(function (i) { i.value = ""; i.removeAttribute("aria-invalid"); });
    maskKeys(tool);
    refreshMeters(tool);
    if (tool.resetExtra) tool.resetExtra();
    var note = $("[data-example-note]", tool.root); if (note) note.hidden = true;
    resetOutput(tool);
    if (tool.afterReset) tool.afterReset();
  }
  function setupFmtTabs(root, onChange) {
    var tabs = $$("[role=tab]", root), fmt = "json";
    function selectTab(t, focus) {
      fmt = t.getAttribute("data-fmt");
      tabs.forEach(function (x) {
        var on = x === t; x.setAttribute("aria-selected", on ? "true" : "false"); x.tabIndex = on ? 0 : -1;
        var p = document.getElementById(x.getAttribute("aria-controls")); if (p) p.hidden = !on;
      });
      if (focus) t.focus();
      if (onChange) onChange(fmt);
    }
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { selectTab(t); });
      t.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
        if (j === null) return; e.preventDefault(); selectTab(tabs[(j + tabs.length) % tabs.length], true);
      });
    });
    return function () { return fmt; };
  }
  function setupKvRows(root) {
    var rows = $("[data-rows]", root);
    function relabel() {
      $$("tr", rows).forEach(function (tr, i) {
        $("[data-k]", tr).setAttribute("aria-label", "第 " + (i + 1) + " 列參數名稱");
        $("[data-v]", tr).setAttribute("aria-label", "第 " + (i + 1) + " 列值");
        $(".tk-del", tr).setAttribute("aria-label", "刪除第 " + (i + 1) + " 列");
      });
    }
    function addRow(k, v) {
      var tr = el("tr");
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
    function setRows(list) { clear(rows); (list.length ? list : [["", ""], ["", ""], ["", ""]]).forEach(function (p) { addRow(p[0], p[1]); }); }
    var addBtn = $("[data-add-row]", root);
    if (addBtn) addBtn.addEventListener("click", function () { addRow().focus(); });
    return { rows: rows, addRow: addRow, setRows: setRows };
  }

  /* ---------- CheckMacValue 工具 ---------- */
  var CMV_EX = {
    key: "pwFHCqoQZGmho4w6", iv: "EkRm7iFT261dpevs",
    params: [["TradeDesc", "促銷方案"], ["PaymentType", "aio"], ["MerchantTradeDate", "2023/03/12 15:30:23"], ["MerchantTradeNo", "ecpay20230312153023"],
      ["MerchantID", "3002607"], ["ReturnURL", "https://www.ecpay.com.tw/receive.php"], ["ItemName", "Apple iphone 15"], ["TotalAmount", "30000"],
      ["ChoosePayment", "ALL"], ["EncryptType", "1"]],
    mac: "6C51C9E6888DE861FD62FB1DD17029FC742634498FD813DC43D4243B5685B840"
  };
  var CMV_MD5_EX = {
    key: "XBERn1YOvpM9nfZc", iv: "h1ONHk4P4yqbl5LK",
    params: [["MerchantID", "2000933"], ["MerchantTradeNo", "A20130312153023"], ["MerchantTradeDate", "2013/03/12 15:30:23"],
      ["LogisticsType", "CVS"], ["LogisticsSubType", "FAMIC2C"], ["GoodsAmount", "1000"], ["IsCollection", "N"],
      ["ServerReplyURL", "https://www.ecpay.com.tw/ServerReplyURL"], ["SenderName", "寄件者姓名"],
      ["ReceiverName", "收件者姓名"], ["ReceiverStoreID", "001779"]],
    mac: "692FD6E2CDB539CCDB7206C76DC239AD"
  };
  function initCmv(root) {
    var tool = { root: root, steps: null, revealed: false };
    var kv = setupKvRows(root);
    var runGen = 0;
    function bumpGen() { runGen++; }
    function stale(gen) { return gen !== runGen; }
    // 切換交易參數輸入分頁時，清除舊結果並使進行中的非同步驗算失效，避免舊分頁的結果顯示在新分頁。
    var getFmt = setupFmtTabs(root, function () { resetOutput(tool); });
    tool.invalidateRun = bumpGen;
    var noCrypto = !C.hasWebCrypto();
    var SHA256_UNAVAILABLE = "此瀏覽器無法使用 Web Crypto，SHA256 無法計算；可改用 MD5";
    function defaultEncrypt() { return noCrypto ? "md5" : "sha256"; }
    function encryptType() {
      var r = $("input[name=cmv-encrypt]:checked", root);
      return r && r.value === "md5" ? "md5" : "sha256";
    }
    function setEncrypt(v) {
      if (noCrypto && v === "sha256") v = "md5";
      var elx = $("input[name=cmv-encrypt][value=" + v + "]", root);
      if (elx) elx.checked = true;
    }
    function fillExample(ex) {
      $("#cmv-key").value = ex.key; $("#cmv-iv").value = ex.iv;
      var o = {}; ex.params.forEach(function (p) { o[p[0]] = p[1]; });
      $("#cmv-json").value = JSON.stringify(o, null, 2);
      kv.setRows(ex.params);
      $("#cmv-form").value = ex.params.map(function (p) { return C.invoiceUrlEncode(p[0], true) + "=" + C.invoiceUrlEncode(p[1], true); }).join("&");
      if ($("#cmv-lines")) $("#cmv-lines").value = ex.params.map(function (p) { return p[0] + "=" + p[1]; }).join("\n");
      $("#cmv-supplied").value = ex.mac;
    }
    tool.field = function (k) {
      var fmt = getFmt();
      return { key: $("#cmv-key"), iv: $("#cmv-iv"), params: fmt === "json" ? $("#cmv-json") : fmt === "form" ? $("#cmv-form") : fmt === "lines" ? $("#cmv-lines") : $(".tk-kv", root) }[k] || null;
    };
    tool.fields = function () { return [$("#cmv-key"), $("#cmv-iv"), $("#cmv-json"), $("#cmv-form"), $("#cmv-lines"), $(".tk-kv", root), $("#cmv-supplied")]; };
    tool.resetExtra = function () {
      kv.setRows([]);
      setEncrypt(defaultEncrypt());
      var n1 = $("[data-example-note]", root), n2 = $("[data-example-note-md5]", root);
      if (n1) n1.hidden = true; if (n2) n2.hidden = true;
      var algo = $("[data-cmv-algo]", root); if (algo) { algo.hidden = true; algo.textContent = ""; }
    };
    function applyMode() {
      var verify = modeOf(tool) === "verify";
      $$("[data-verify-only]", root).forEach(function (x) { x.hidden = !verify; });
      $("[data-run-label]", root).textContent = verify ? "驗證 CheckMacValue" : "計算 CheckMacValue";
      var calcIcon = $("[data-run-icon=calc]", root), verifyIcon = $("[data-run-icon=verify]", root);
      if (calcIcon) { if (verify) calcIcon.setAttribute("hidden", ""); else calcIcon.removeAttribute("hidden"); }
      if (verifyIcon) { if (verify) verifyIcon.removeAttribute("hidden"); else verifyIcon.setAttribute("hidden", ""); }
      resetOutput(tool);
    }
    $$("input[name=cmv-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $$("input[name=cmv-encrypt]", root).forEach(function (r) { r.addEventListener("change", function () {
      if (noCrypto && r.value === "sha256") {
        setEncrypt("md5");
        resetOutput(tool);
        setMsgs(tool, [SHA256_UNAVAILABLE], []);
        return;
      }
      resetOutput(tool);
    }); });
    if (noCrypto) {
      var shaRadio = $("input[name=cmv-encrypt][value=sha256]", root);
      if (shaRadio) shaRadio.disabled = true;
      setEncrypt("md5");
      var shaEx = $("[data-example]", root);
      if (shaEx) shaEx.disabled = true;
    }
    $("[data-example]", root).addEventListener("click", function () {
      if (noCrypto) { setMsgs(tool, [SHA256_UNAVAILABLE], []); return; }
      setEncrypt("sha256");
      fillExample(CMV_EX);
      $("[data-example-note]", root).hidden = false;
      var md5n = $("[data-example-note-md5]", root); if (md5n) md5n.hidden = true;
      resetOutput(tool);
    });
    var md5Btn = $("[data-example-md5]", root);
    if (md5Btn) md5Btn.addEventListener("click", function () {
      setEncrypt("md5");
      fillExample(CMV_MD5_EX);
      var n1 = $("[data-example-note]", root); if (n1) n1.hidden = true;
      var n2 = $("[data-example-note-md5]", root); if (n2) n2.hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#cmv-key").focus(); });
    bindCopy(tool, "[data-copy=cmv-result]", function () { return $("#cmv-result").textContent; }, false);
    async function run() {
      bumpGen();
      resetOutput(tool);
      var gen = runGen;
      var fmt = getFmt(), parsed, algo = encryptType();
      if (fmt === "json") parsed = C.paramsFromJson($("#cmv-json").value);
      else if (fmt === "form") parsed = C.paramsFromForm($("#cmv-form").value);
      else if (fmt === "lines") parsed = C.paramsFromLines($("#cmv-lines").value, false);
      else parsed = C.paramsFromRows($$("tr", kv.rows).map(function (tr) { return { key: $("[data-k]", tr).value, value: $("[data-v]", tr).value }; }));
      if (parsed.errors.length) { setMsgs(tool, parsed.errors.concat(!$("#cmv-key").value ? ["請輸入 HashKey。"] : [], !$("#cmv-iv").value ? ["請輸入 HashIV。"] : []), parsed.warnings); return; }
      if (algo === "sha256" && noCrypto) { setMsgs(tool, [SHA256_UNAVAILABLE], []); return; }
      var r;
      try { r = await C.checkMacValue(parsed.params, $("#cmv-key").value, $("#cmv-iv").value, algo); }
      catch (e) {
        if (stale(gen)) return;
        setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? SHA256_UNAVAILABLE : "計算時發生未預期的錯誤。"], []); return;
      }
      if (stale(gen)) return;
      var warns = parsed.warnings.concat(r.warnings || []);
      if (!r.ok) { setMsgs(tool, r.errors, warns); return; }
      var verify = modeOf(tool) === "verify", cmp = null, supplied = $("#cmv-supplied").value;
      if (verify) {
        var inParam = r.excluded.filter(function (p) { return p.key.toLowerCase() === "checkmacvalue"; })[0];
        if (!supplied.trim() && inParam) { supplied = inParam.value; warns.push("待驗證欄位是空的，已使用交易參數中的 CheckMacValue 比對。"); }
        else if (supplied.trim() && inParam && inParam.value.trim().toUpperCase() !== supplied.trim().toUpperCase()) warns.push("交易參數中的 CheckMacValue 與待驗證欄位不同，已使用待驗證欄位的值比對。");
        cmp = C.compareCheckMac(r.checkMacValue, supplied, algo);
        if (cmp.status === "empty") { setMsgs(tool, ["請輸入待驗證的 CheckMacValue，或在交易參數中包含 CheckMacValue。"], warns); return; }
      } else if (r.excluded.length) warns.push("交易參數中的 CheckMacValue 不參與計算，已排除。");
      setMsgs(tool, [], warns);
      tool.last = r;
      var hashName = r.hashAlgo || (algo === "md5" ? "MD5" : "SHA256");
      var lines = function (ps) { return ps.map(function (p) { return p.key + "=" + p.value; }).join("\n"); };
      tool.steps = [
        { title: "原始參數", desc: "依輸入順序列出 " + r.original.length + " 個參數" + (r.excluded.length ? "（已排除 CheckMacValue）" : "") + "，值未做任何修改。", value: lines(r.original), sensitive: true },
        { title: "① 排序後參數字串", desc: "依參數名稱的英文字母 A→Z 排序（不分大小寫），以 & 串接。", value: r.joined, sensitive: true },
        { title: "② 加上 HashKey/HashIV 的原字串", value: r.combined, maskedValue: r.combinedMasked, masked: true, sensitive: true },
        { title: "URL Encode（綠界 .NET 編碼規則）", desc: "UTF-8 逐位元組編碼；空白轉 +；英數字與 - _ . ! * ( ) 不編碼。", value: r.encoded, maskedValue: r.encodedMasked, masked: true, sensitive: true },
        { title: "③ 綠界 .NET 相容 URL encode 後轉小寫的字串", value: r.lowered, maskedValue: r.loweredMasked, masked: true, sensitive: true },
        { title: hashName + " 雜湊（十六進位）", desc: algo === "md5" ? "以本機純 JavaScript MD5 計算。" : "以 Web Crypto SubtleCrypto.digest 計算。", value: r.hashLower },
        { title: "④ 最終大寫 CheckMacValue（" + hashName + "）", value: r.checkMacValue }
      ];
      $("#cmv-result").textContent = r.checkMacValue;
      var algoBox = $("[data-cmv-algo]", root);
      if (algoBox) { algoBox.hidden = false; algoBox.textContent = "本次使用 " + hashName + "。全方位金流目前使用 SHA256；MD5 用於綠界物流等仍採 MD5 的 API。"; }
      if (verify) {
        $("#cmv-supplied-out").textContent = cmp.supplied; $("[data-verify-out]", root).hidden = false;
        if (cmp.status === "match") verdict(tool, "ok", "一致：本機重新計算的 CheckMacValue 與待驗證的值相同。這不代表付款成功，也沒有驗證訂單狀態、金額或來源。");
        else { verdict(tool, "bad", "不一致：本機重新計算的 CheckMacValue 與待驗證的值不同。"); $("[data-hints]", root).hidden = false; }
        notes(tool, cmp.notes);
      } else verdict(tool, "ok", "計算完成（" + hashName + "）。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    root.addEventListener("input", bumpGen);
    root.addEventListener("change", bumpGen);
    root.addEventListener("click", function (e) {
      if (e.target.closest("[data-add-row], .tk-del")) bumpGen();
    });
    setupKeys(tool); setupReveal(tool); setupJump(tool);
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
      var encIcon = $("[data-run-icon=enc]", root), decIcon = $("[data-run-icon=dec]", root);
      if (encIcon) { if (dec) encIcon.setAttribute("hidden", ""); else encIcon.removeAttribute("hidden"); }
      if (decIcon) { if (dec) decIcon.removeAttribute("hidden"); else decIcon.setAttribute("hidden", ""); }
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
      $("#aes-key").value = AES_EX.key; $("#aes-iv").value = AES_EX.iv; refreshMeters(tool);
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
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    return tool;
  }

  /* ---------- 藍新 TradeInfo ---------- */
  var TI_EX = {
    key: "12345678901234567890123456789012", iv: "1234567890123456",
    params: [
      ["MerchantID", "3430112"], ["RespondType", "JSON"], ["TimeStamp", "1485232229"], ["Version", "1.4"],
      ["MerchantOrderNo", "S_1485232229"], ["Amt", "40"], ["ItemDesc", "UnitTest"]
    ],
    tradeInfo: "ff91c8aa01379e4de621a44e5f11f72e4d25bdb1a18242db6cef9ef07d80b0165e476fd1d9acaa53170272c82d122961e1a0700a7427cfa1cf90db7f6d6593bbc93102a4d4b9b66d9974c13c31a7ab4bba1d4e0790f0cbbbd7ad64c6d3c8012a601ceaa808bff70f94a8efa5a4f984b9d41304ffd879612177c622f75f4214fa",
    tradeSha: "EA0A6CC37F40C1EA5692E7CBB8AE097653DF3E91365E6A9CD7E91312413C7BB8"
  };
  function initTradeInfo(root) {
    var tool = { root: root, steps: null, revealed: false };
    var kv = setupKvRows(root), getFmt = setupFmtTabs(root);
    tool.field = function (k) { return { key: $("#ti-key"), iv: $("#ti-iv"), params: $("#ti-json"), data: $("#ti-hex") }[k] || null; };
    tool.fields = function () { return [$("#ti-key"), $("#ti-iv"), $("#ti-json"), $("#ti-form"), $("#ti-hex")]; };
    tool.resetExtra = function () { kv.setRows([]); };
    function applyMode() {
      var dec = modeOf(tool) === "dec";
      $$("[data-enc-only]", root).forEach(function (x) { x.hidden = dec; });
      $$("[data-dec-only]", root).forEach(function (x) { x.hidden = !dec; });
      $("[data-run-label]", root).textContent = dec ? "解密 TradeInfo" : "加密 TradeInfo";
      var encIcon = $("[data-run-icon=enc]", root), decIcon = $("[data-run-icon=dec]", root);
      if (encIcon) { if (dec) encIcon.setAttribute("hidden", ""); else encIcon.removeAttribute("hidden"); }
      if (decIcon) { if (dec) decIcon.removeAttribute("hidden"); else decIcon.setAttribute("hidden", ""); }
      resetOutput(tool);
    }
    $$("input[name=ti-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $("[data-example]", root).addEventListener("click", function () {
      $("#ti-key").value = TI_EX.key; $("#ti-iv").value = TI_EX.iv; refreshMeters(tool);
      var o = {}; TI_EX.params.forEach(function (p) { o[p[0]] = p[1]; });
      $("#ti-json").value = JSON.stringify(o, null, 2);
      kv.setRows(TI_EX.params);
      $("#ti-form").value = TI_EX.params.map(function (p) { return C.invoiceUrlEncode(p[0], true) + "=" + C.invoiceUrlEncode(p[1], true); }).join("&");
      $("#ti-hex").value = TI_EX.tradeInfo;
      $("[data-example-note]", root).hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#ti-key").focus(); });
    bindCopy(tool, "[data-copy=ti-info]", function () { return $("#ti-info").textContent; }, true);
    bindCopy(tool, "[data-copy=ti-sha]", function () { return $("#ti-sha").textContent; }, false);
    bindCopy(tool, "[data-copy=ti-plain]", function () { return $("#ti-plain").textContent; }, true);
    async function run() {
      resetOutput(tool);
      $$("[data-enc-out],[data-sha-out],[data-dec-out],[data-dec-table]", root).forEach(function (x) { x.hidden = true; });
      var dec = modeOf(tool) === "dec";
      if (!dec) {
        var fmt = getFmt(), parsed;
        if (fmt === "json") parsed = C.paramsFromJson($("#ti-json").value);
        else if (fmt === "form") parsed = C.paramsFromForm($("#ti-form").value);
        else parsed = C.paramsFromRows($$("tr", kv.rows).map(function (tr) { return { key: $("[data-k]", tr).value, value: $("[data-v]", tr).value }; }));
        if (parsed.errors.length) { setMsgs(tool, parsed.errors, parsed.warnings); return; }
        var r;
        try { r = await C.tradeInfoEncrypt(parsed.params, $("#ti-key").value, $("#ti-iv").value); }
        catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
        if (!r.ok) { setMsgs(tool, r.errors, parsed.warnings.concat(r.warnings || [])); return; }
        var warns = parsed.warnings.concat(r.warnings || []);
        var sha = null;
        if ($("#ti-with-sha") && $("#ti-with-sha").checked) {
          try { sha = await C.tradeSha(r.tradeInfo, $("#ti-key").value, $("#ti-iv").value); }
          catch (e2) { setMsgs(tool, ["TradeInfo 已算出，但 TradeSha 計算失敗。"], warns); return; }
          if (!sha.ok) { setMsgs(tool, sha.errors, warns.concat(sha.warnings || [])); return; }
          warns = warns.concat(sha.warnings || []);
        }
        setMsgs(tool, [], warns);
        $("#ti-info").textContent = r.tradeInfo; $("[data-enc-out]", root).hidden = false;
        if (sha) { $("#ti-sha").textContent = sha.tradeSha; $("[data-sha-out]", root).hidden = false; }
        var lines = function (ps) { return ps.map(function (p) { return p.key + "=" + p.value; }).join("\n"); };
        tool.steps = [
          { title: "原始參數", desc: "依輸入順序列出 " + r.original.length + " 個參數，值未做任何修改。", value: lines(r.original), sensitive: true },
          { title: "組查詢字串", desc: "PHP http_build_query 風格，保留輸入順序。", value: r.query, sensitive: true },
          { title: "AES-256-CBC 加密", desc: "明文 " + r.queryBytes + " 位元組 → 填充後 " + r.paddedBytes + " → 密文 " + r.cipherBytes + " 位元組（對齊官方 ZERO_PADDING）。" },
          { title: "轉小寫十六進位，得到 TradeInfo", value: r.tradeInfo, sensitive: true }
        ];
        if (sha) {
          tool.steps.push({ title: "TradeSha 組合字串", desc: "HashKey={key}&{TradeInfo}&HashIV={iv}（金鑰已遮蔽）。", value: sha.combinedMasked, sensitive: true });
          tool.steps.push({ title: "TradeSha 結果（大寫）", value: sha.tradeSha });
        }
        verdict(tool, "ok", "加密完成。AES 成功不代表完整性已驗證" + (sha ? "；下方 TradeSha 可供對照。" : "，建議另算 TradeSha。"));
        renderSteps(tool); showResult(tool, true); return;
      }
      var d;
      try { d = await C.tradeInfoDecrypt($("#ti-hex").value, $("#ti-key").value, $("#ti-iv").value); }
      catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
      if (!d.ok) { setMsgs(tool, d.errors, d.warnings); return; }
      setMsgs(tool, [], d.warnings);
      $("#ti-plain").textContent = d.text; $("[data-dec-out]", root).hidden = false;
      var tbody = $("[data-dec-rows]", root); clear(tbody);
      if (d.form && d.form.length) {
        d.form.forEach(function (p) {
          var tr = el("tr"); tr.appendChild(el("td", null, p.key)); tr.appendChild(el("td", "tk-mono", p.value)); tbody.appendChild(tr);
        });
        $("[data-dec-table]", root).hidden = false;
      } else if (d.json) {
        var f = C.formatJson(d.text, "  ");
        var tr = el("tr"); tr.appendChild(el("td", null, "(JSON)")); tr.appendChild(el("td", "tk-mono", f.ok ? f.text : d.text)); tbody.appendChild(tr);
        $("[data-dec-table]", root).hidden = false;
      }
      var st = d.steps || {};
      tool.steps = [];
      if (st.cipherBytes != null) tool.steps.push({ title: "Hex 解碼", desc: "密文 " + st.cipherBytes + " 位元組。" });
      if (st.paddedBytes != null) tool.steps.push({ title: "AES-256-CBC 解密", desc: "含填充 " + st.paddedBytes + " 位元組。" });
      if (st.plainBytes != null) tool.steps.push({ title: "移除 32-byte 填充", desc: "得到 " + st.plainBytes + " 位元組明文。" });
      tool.steps.push({ title: "解密原文", value: d.text, sensitive: true });
      verdict(tool, "ok", "解密完成。成功解密不代表資料未被竄改；請另驗 TradeSha。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    return tool;
  }

  /* ---------- 藍新 TradeSha ---------- */
  function initTradeSha(root) {
    var tool = { root: root, steps: null, revealed: false };
    tool.field = function (k) { return { key: $("#ts-key"), iv: $("#ts-iv"), params: $("#ts-info") }[k] || null; };
    tool.fields = function () { return [$("#ts-key"), $("#ts-iv"), $("#ts-info"), $("#ts-supplied")]; };
    tool.resetExtra = function () {};
    function applyMode() {
      var verify = modeOf(tool) === "verify";
      $$("[data-verify-only]", root).forEach(function (x) { x.hidden = !verify; });
      $("[data-run-label]", root).textContent = verify ? "驗證 TradeSha" : "計算 TradeSha";
      var calcIcon = $("[data-run-icon=calc]", root), verifyIcon = $("[data-run-icon=verify]", root);
      if (calcIcon) { if (verify) calcIcon.setAttribute("hidden", ""); else calcIcon.removeAttribute("hidden"); }
      if (verifyIcon) { if (verify) verifyIcon.removeAttribute("hidden"); else verifyIcon.setAttribute("hidden", ""); }
      resetOutput(tool);
    }
    $$("input[name=ts-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $("[data-example]", root).addEventListener("click", function () {
      $("#ts-key").value = TI_EX.key; $("#ts-iv").value = TI_EX.iv; refreshMeters(tool);
      $("#ts-info").value = TI_EX.tradeInfo;
      if (modeOf(tool) === "verify") $("#ts-supplied").value = TI_EX.tradeSha;
      $("[data-example-note]", root).hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#ts-key").focus(); });
    bindCopy(tool, "[data-copy=ts-result]", function () { return $("#ts-result").textContent; }, false);
    bindCopy(tool, "[data-copy=ts-combined]", function () { return tool.last ? tool.last.combined : $("#ts-combined").textContent; }, true);
    async function run() {
      resetOutput(tool);
      var r;
      try { r = await C.tradeSha($("#ts-info").value, $("#ts-key").value, $("#ts-iv").value); }
      catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法計算。" : "計算時發生未預期的錯誤。"], []); return; }
      if (!r.ok) { setMsgs(tool, r.errors, r.warnings); return; }
      var verify = modeOf(tool) === "verify", warns = r.warnings || [], cmp = null;
      if (verify) {
        cmp = C.compareTradeSha(r.tradeSha, $("#ts-supplied").value);
        if (cmp.status === "empty") { setMsgs(tool, ["請輸入待驗證的 TradeSha。"], warns); return; }
      }
      setMsgs(tool, [], warns);
      tool.last = r;
      $("#ts-result").textContent = r.tradeSha;
      $("#ts-combined").textContent = r.combinedMasked;
      tool.steps = [
        { title: "組合字串", desc: "HashKey={key}&{TradeInfo}&HashIV={iv}（不做排序或整串 URL Encode）。", value: r.combined, maskedValue: r.combinedMasked, masked: true, sensitive: true },
        { title: "SHA-256 後轉大寫", value: r.tradeSha }
      ];
      if (verify) {
        $("#ts-supplied-out").textContent = cmp.supplied; $("[data-verify-out]", root).hidden = false;
        if (cmp.status === "match") {
          verdict(tool, "ok", "一致：本機重新計算的 TradeSha 與待驗證的值相同。這不代表付款成功。");
          notes(tool, cmp.notes);
        } else {
          verdict(tool, "bad", "不一致：本機重新計算的 TradeSha 與待驗證的值不同。");
          notes(tool, (cmp.notes || []).concat([
            "請確認 TradeInfo 大小寫與空白未改寫、HashKey／HashIV 與環境相符。",
            "TradeSha 不做綠界式排序或整串 URL Encode；組合字串為 HashKey={key}&{TradeInfo}&HashIV={iv}。"
          ]));
        }
      } else verdict(tool, "ok", "計算完成。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    return tool;
  }

  /* ---------- 綠界發票封包 ---------- */
  var INV_EX = { mid: "2000132", key: "ejCk326UnaZWKisg", iv: "q9jcZX8Ib9LM8wYk" };
  function initInvReq(root) {
    var tool = { root: root, steps: null, revealed: false };
    var items = $("[data-items]", root);
    tool.field = function (k) { return { key: $("#inv-key"), iv: $("#inv-iv"), params: $("#inv-json") }[k] || null; };
    tool.fields = function () { return [$("#inv-mid"), $("#inv-key"), $("#inv-iv"), $("#inv-json"), $("#inv-relate"), $("#inv-sales")]; };
    function addItem(it) {
      it = it || {};
      var tr = el("tr");
      function cell(name, val, ph) {
        var td = el("td"); var inp = el("input", "tk-input tk-mono");
        inp.type = "text"; inp.value = val == null ? "" : String(val); inp.placeholder = ph || "";
        inp.setAttribute("data-" + name, ""); inp.setAttribute("data-sensitive-input", "");
        inp.setAttribute("autocomplete", "off"); inp.spellcheck = false;
        td.appendChild(inp); return td;
      }
      tr.appendChild(cell("name", it.ItemName, "品名"));
      tr.appendChild(cell("count", it.ItemCount, "1"));
      tr.appendChild(cell("word", it.ItemWord, "式"));
      tr.appendChild(cell("price", it.ItemPrice, "50"));
      tr.appendChild(cell("amount", it.ItemAmount, "50"));
      var td = el("td"); var del = el("button", "tk-btn tk-btn-sm tk-del", "刪除"); del.type = "button";
      del.addEventListener("click", function () { tr.parentNode.removeChild(tr); if (!items.children.length) addItem(); });
      td.appendChild(del); tr.appendChild(td); items.appendChild(tr);
    }
    function readItems() {
      return $$("tr", items).map(function (tr) {
        return {
          ItemName: $("[data-name]", tr).value,
          ItemCount: $("[data-count]", tr).value,
          ItemWord: $("[data-word]", tr).value,
          ItemPrice: $("[data-price]", tr).value,
          ItemAmount: $("[data-amount]", tr).value
        };
      }).filter(function (x) { return x.ItemName || x.ItemCount || x.ItemPrice || x.ItemAmount; });
    }
    function presetObj(kind) {
      var mid = $("#inv-mid").value || INV_EX.mid;
      var rel = $("#inv-relate").value || ("TEST" + C.unixTimestampNow());
      var sales = $("#inv-sales").value || "50";
      var tax = $("#inv-tax").value || "1";
      var base = {
        MerchantID: mid, RelateNumber: rel, CustomerID: "", CustomerIdentifier: "", CustomerName: "測試",
        CustomerAddr: "台北市測試路 1 號", CustomerPhone: "0912345678", CustomerEmail: "test@example.com",
        ClearanceMark: "", Print: "1", Donation: "0", LoveCode: "", CarrierType: "", CarrierNum: "",
        TaxType: tax, SalesAmount: sales, InvoiceRemark: "", InvType: "07", vat: "1",
        Items: readItems().length ? readItems() : [{ ItemName: "測試商品", ItemCount: "1", ItemWord: "式", ItemPrice: sales, ItemAmount: sales, ItemTaxType: "" }]
      };
      if (kind === "donation") {
        base.Print = "0"; base.Donation = "1"; base.LoveCode = "168001"; base.CustomerName = ""; base.CustomerAddr = "";
      } else if (kind === "company") {
        base.CustomerIdentifier = "12345678"; base.CustomerName = "測試股份有限公司"; base.Print = "1"; base.Donation = "0";
      } else if (kind === "carrier") {
        base.Print = "0"; base.Donation = "0"; base.CarrierType = "3"; base.CarrierNum = "/AB12345"; base.CustomerName = ""; base.CustomerAddr = "";
      }
      return base;
    }
    function syncJson() {
      var o = presetObj($("#inv-preset").value);
      $("#inv-json").value = JSON.stringify(o, null, 2);
    }
    function updateEndpoint() {
      var env = ($("input[name=inv-env]:checked", root) || {}).value || "stage";
      var ep = (C.INV_ENDPOINTS && C.INV_ENDPOINTS[env]) || "";
      var box = $("[data-endpoint]", root); if (box) box.textContent = "Endpoint：" + ep;
    }
    $("[data-add-item]", root).addEventListener("click", function () { addItem(); });
    $("[data-sync-json]", root).addEventListener("click", syncJson);
    $("[data-json-format]", root).addEventListener("click", function () {
      var f = C.formatJson($("#inv-json").value, "  ");
      if (!f.ok) { setMsgs(tool, [f.error], []); return; }
      $("#inv-json").value = f.text; setMsgs(tool, [], ["已格式化 JSON。"]);
    });
    $$("input[name=inv-env]", root).forEach(function (r) { r.addEventListener("change", updateEndpoint); });
    $("#inv-preset").addEventListener("change", function () { syncJson(); });
    tool.resetExtra = function () {
      clear(items); addItem({ ItemName: "測試商品", ItemCount: "1", ItemWord: "式", ItemPrice: "50", ItemAmount: "50" });
      $("#inv-tax").value = "1";
      var st = $("input[name=inv-env][value=stage]", root); if (st) st.checked = true;
      updateEndpoint();
    };
    $("[data-example]", root).addEventListener("click", function () {
      $("#inv-mid").value = INV_EX.mid; $("#inv-key").value = INV_EX.key; $("#inv-iv").value = INV_EX.iv; refreshMeters(tool);
      $("#inv-relate").value = "TEST" + C.unixTimestampNow(); $("#inv-sales").value = "50";
      clear(items); addItem({ ItemName: "測試商品", ItemCount: "1", ItemWord: "式", ItemPrice: "50", ItemAmount: "50" });
      $("#inv-preset").value = "plain"; syncJson();
      $("[data-example-note]", root).hidden = false; resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#inv-mid").focus(); });
    ["inv-data-json", "inv-encoded", "inv-aes", "inv-request"].forEach(function (id) {
      bindCopy(tool, "[data-copy=" + id + "]", function () { return document.getElementById(id).textContent; }, true);
    });
    async function run() {
      resetOutput(tool);
      if (!$("#inv-json").value.trim()) syncJson();
      var env = ($("input[name=inv-env]:checked", root) || {}).value || "stage";
      var r;
      try {
        r = await C.buildInvoiceIssueRequest({
          merchantId: $("#inv-mid").value, hashKey: $("#inv-key").value, hashIV: $("#inv-iv").value,
          dataJson: $("#inv-json").value, env: env, urlEncodeUpper: true
        });
      } catch (e) { setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
      var cov = $("[data-coverage]", root);
      if (cov) {
        clear(cov);
        var box = el("div", "tk-cov");
        box.appendChild(el("p", "tk-sub", "本機檢查範圍"));
        var ul1 = el("ul"); (r.covered || []).forEach(function (t) { ul1.appendChild(el("li", null, "已涵蓋：" + t)); }); box.appendChild(ul1);
        var ul2 = el("ul"); (r.uncovered || []).forEach(function (t) { ul2.appendChild(el("li", null, "未涵蓋：" + t)); }); box.appendChild(ul2);
        cov.appendChild(box); cov.hidden = false;
      }
      if (!r.ok) { setMsgs(tool, r.errors, r.warnings); return; }
      setMsgs(tool, [], r.warnings);
      $("#inv-endpoint").textContent = r.endpoint;
      $("#inv-ct").textContent = r.contentType;
      $("#inv-data-json").textContent = r.dataJson;
      $("#inv-encoded").textContent = r.encoded;
      $("#inv-aes").textContent = r.dataCipher;
      $("#inv-request").textContent = C.formatJson(r.requestJson, "  ").ok ? C.formatJson(r.requestJson, "  ").text : r.requestJson;
      tool.steps = [
        { title: "Timestamp", desc: "Unix 秒（瀏覽器本機時間），未加 GMT+8 偏移。", value: String(r.timestamp) },
        { title: "Data JSON", value: r.dataJson, sensitive: true },
        { title: "URL Encode 後", value: r.encoded, sensitive: true },
        { title: "AES Data（Base64）", value: r.dataCipher, sensitive: true },
        { title: "完整 Request", value: r.requestJson, sensitive: true }
      ];
      verdict(tool, "ok", "封包已產生（未送出）。請複製到你的後端或 API 測試工具；本機通過不代表綠界一定接受。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    tool.resetExtra();
    return tool;
  }

  /* ---------- Webhook Inspector ---------- */
  function initWebhook(root) {
    var tool = { root: root, steps: null, revealed: false, last: null };
    tool.field = function (k) { return { key: $("#wh-key"), iv: $("#wh-iv"), params: $("#wh-body") }[k] || null; };
    tool.fields = function () { return [$("#wh-body"), $("#wh-key"), $("#wh-iv")]; };
    tool.resetExtra = function () {
      $$("[data-hl-wrap],[data-table-wrap],[data-raw-wrap],[data-wh-verify]", root).forEach(function (x) { x.hidden = true; });
      clear($("[data-highlights]", root)); clear($("[data-wh-rows]", root)); clear($("[data-wh-verify]", root));
    };
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#wh-body").focus(); });
    bindCopy(tool, "[data-copy=wh-raw]", function () { return $("#wh-raw").textContent; }, true);
    $("[data-fmt-json]", root).addEventListener("click", function () {
      if (!tool.last || !tool.last.jsonText) { flash($("[data-fmt-json]", root), "沒有 JSON"); return; }
      var f = C.formatJson(tool.last.jsonText, "  ");
      if (!f.ok) { setMsgs(tool, [f.error], []); return; }
      $("#wh-raw").textContent = f.text; $("[data-raw-wrap]", root).hidden = false;
      flash($("[data-fmt-json]", root), "已格式化");
    });
    async function run() {
      resetOutput(tool); tool.resetExtra();
      var hint = ($("input[name=wh-fmt]:checked", root) || {}).value || "auto";
      var parsed = C.parseWebhookPayload($("#wh-body").value, hint);
      if (!parsed.ok) { setMsgs(tool, parsed.errors, parsed.warnings); return; }
      setMsgs(tool, [], parsed.warnings);
      tool.last = parsed;
      $("#wh-format").textContent = (parsed.detect && parsed.detect.detail ? parsed.detect.detail + " → " : "") + parsed.format +
        (parsed.providerGuess ? "（推測：" + (parsed.providerGuess === "ecpay" ? "綠界" : "藍新") + "）" : "");
      var hl = $("[data-highlights]", root); clear(hl);
      if (parsed.highlights && parsed.highlights.length) {
        parsed.highlights.forEach(function (h) {
          var li = el("li", "tk-hl-item");
          li.appendChild(el("span", "tk-hl-k", h.key));
          li.appendChild(el("span", "tk-hl-l", h.label));
          li.appendChild(el("span", "tk-hl-v tk-mono", h.value));
          hl.appendChild(li);
        });
        $("[data-hl-wrap]", root).hidden = false;
      }
      var tbody = $("[data-wh-rows]", root); clear(tbody);
      if (parsed.params && parsed.params.length) {
        parsed.params.forEach(function (p) {
          var tr = el("tr");
          if (parsed.highlights && parsed.highlights.some(function (h) { return h.key === p.key; })) tr.className = "is-hl";
          tr.appendChild(el("td", null, p.key));
          tr.appendChild(el("td", "tk-mono", p.value));
          var decoded = p.value;
          try { decoded = C.urlDecode(String(p.value)); } catch (e) {}
          tr.appendChild(el("td", "tk-mono", decoded));
          tbody.appendChild(tr);
        });
        $("[data-table-wrap]", root).hidden = false;
      }
      $("#wh-raw").textContent = parsed.raw;
      $("[data-raw-wrap]", root).hidden = false;

      var vbox = $("[data-wh-verify]", root); clear(vbox); vbox.hidden = false;
      var key = $("#wh-key").value, iv = $("#wh-iv").value;
      var title = el("p", "tk-sub", "本機驗證");
      vbox.appendChild(title);
      if (!key || !iv) {
        vbox.appendChild(el("p", "tk-verify-pending", "尚未驗證（未提供 HashKey／HashIV）。解析結果仍可供人工核對欄位。"));
      } else if (parsed.providerGuess === "ecpay" || (parsed.params && parsed.params.some(function (p) { return p.key === "CheckMacValue"; }))) {
        try {
          var params = (parsed.params || []).map(function (p) { return { key: p.key, value: String(p.value) }; });
          var mac = await C.checkMacValue(params, key, iv);
          if (!mac.ok) vbox.appendChild(el("p", null, "CheckMacValue 無法計算：" + (mac.errors || []).join(" ")));
          else {
            var supplied = "";
            params.forEach(function (p) { if (p.key.toLowerCase() === "checkmacvalue") supplied = p.value; });
            var cmp = C.compareCheckMac(mac.checkMacValue, supplied);
            var line = el("p", null, cmp.status === "match" ? "綠界 CheckMacValue：一致（仍須在伺服器端完整驗證）。" : cmp.status === "empty" ? "綠界 CheckMacValue：Payload 沒有檢查碼欄位。" : "綠界 CheckMacValue：不一致。");
            vbox.appendChild(line);
            vbox.appendChild(el("p", "tk-mono", "本機計算：" + mac.checkMacValue));
          }
        } catch (e) { vbox.appendChild(el("p", null, "CheckMacValue 驗證時發生錯誤。")); }
      } else if (parsed.providerGuess === "newebpay" || (parsed.params && parsed.params.some(function (p) { return p.key === "TradeInfo" || p.key === "TradeSha"; }))) {
        var info = "", sha = "";
        (parsed.params || []).forEach(function (p) {
          if (p.key === "TradeInfo") info = String(p.value);
          if (p.key === "TradeSha") sha = String(p.value);
        });
        if (sha && info) {
          try {
            var ts = await C.tradeSha(info, key, iv);
            if (!ts.ok) vbox.appendChild(el("p", null, "TradeSha 無法計算：" + (ts.errors || []).join(" ")));
            else {
              var c2 = C.compareTradeSha(ts.tradeSha, sha);
              vbox.appendChild(el("p", null, c2.status === "match" ? "藍新 TradeSha：一致（仍須在伺服器端完整驗證）。" : "藍新 TradeSha：不一致。"));
              vbox.appendChild(el("p", "tk-mono", "本機計算：" + ts.tradeSha));
            }
          } catch (e2) { vbox.appendChild(el("p", null, "TradeSha 驗證時發生錯誤。")); }
        } else vbox.appendChild(el("p", "tk-verify-pending", "尚未驗證（缺少 TradeInfo 或 TradeSha 欄位）。"));
        if (info) {
          try {
            var dec = await C.tradeInfoDecrypt(info, key, iv);
            if (dec.ok) {
              vbox.appendChild(el("p", null, "TradeInfo 解密成功（不代表完整性已單獨成立）。"));
              var pre = el("pre", "tk-pre", dec.text); pre.tabIndex = 0; vbox.appendChild(pre);
            } else vbox.appendChild(el("p", null, "TradeInfo 解密失敗：" + (dec.errors || []).join(" ")));
          } catch (e3) { vbox.appendChild(el("p", null, "TradeInfo 解密時發生錯誤。")); }
        }
      } else {
        vbox.appendChild(el("p", "tk-verify-pending", "尚未驗證（無法判斷服務商或缺少簽章欄位）。"));
      }
      verdict(tool, "ok", "解析完成。請在伺服器端完成正式驗證與業務處理。");
      showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupJump(tool);
    return tool;
  }

  /* ---------- API 錯誤代碼查詢 ---------- */
  var ERR_PROVIDER = { ecpay: "綠界", newebpay: "藍新" };
  var ERR_PRODUCT = {
    all_in_one: "全方位金流", b2c_invoice: "B2C 電子發票",
    logistics: "物流", mpg: "MPG 幕前支付"
  };
  var ERR_SCOPE = {
    http_status: "HTTP 狀態", transport: "傳輸層",
    transaction_status: "交易狀態", logistics_status: "物流狀態",
    success: "成功回應碼", business_error: "業務錯誤", tax_id_verification: "統編驗證"
  };
  // 於腳本執行當下讀取自己的 ?v=（build 的 asset_version），供知識庫 JSON 做版本化請求
  var ASSET_V = (function () {
    try {
      var s = document.currentScript, m = s && s.src ? /[?&]v=([\w.-]+)/.exec(s.src) : null;
      return m ? m[1] : "";
    } catch (e) { return ""; }
  })();
  function initErrcodes(root) {
    var tool = { root: root, steps: null, revealed: false, kb: null, loading: false };
    // 工具／文章名稱由 build 寫在 data-link-labels（JSON），避免資料檔與站台標題各存一份
    var LINK_LABELS = { tools: {}, articles: {} };
    try {
      var rawLabels = JSON.parse(root.getAttribute("data-link-labels") || "{}");
      if (rawLabels && typeof rawLabels === "object") {
        LINK_LABELS.tools = rawLabels.tools || {}; LINK_LABELS.articles = rawLabels.articles || {};
      }
    } catch (ex) { /* 沒有標籤時退回 slug */ }
    tool.field = function (k) { return { params: $("#err-q") }[k] || null; };
    tool.fields = function () { return [$("#err-q")]; };
    tool.resetExtra = function () {
      var list = $("[data-err-list]", root), empty = $("[data-err-empty]", root), meta = $("[data-err-meta]", root);
      if (list) { clear(list); list.hidden = true; }
      if (empty) empty.hidden = true;
      if (meta) { meta.hidden = true; meta.textContent = ""; }
      var st = $("[data-err-status]", root);
      if (st) st.textContent = tool.kb ? ("知識庫已載入 " + tool.kb.entries.length + " 筆；搜尋不會送出網路請求。") : "正在載入知識庫…";
    };
    function markText(text, term) {
      var frag = document.createDocumentFragment();
      if (!term) { frag.appendChild(document.createTextNode(text)); return frag; }
      var src = String(text), lower = src.toLowerCase(), q = term.toLowerCase(), from = 0;
      for (;;) {
        var i = lower.indexOf(q, from);
        if (i < 0) { frag.appendChild(document.createTextNode(src.slice(from))); break; }
        if (i > from) frag.appendChild(document.createTextNode(src.slice(from, i)));
        var mark = el("mark", "tk-err-mark", src.slice(i, i + q.length));
        frag.appendChild(mark);
        from = i + q.length;
      }
      return frag;
    }
    function hay(e) {
      return [
        e.code, e.official_message, e.explanation_zh_tw,
        (e.possible_causes || []).join(" "), (e.troubleshooting_steps || []).join(" "),
        e.provider, e.product, e.api_scope, e.source_document || ""
      ].join("\n").toLowerCase();
    }
    function renderCard(e, term, exact) {
      var card = el("article", "tk-err-card" + (exact ? " is-exact" : ""));
      var code = el("p", "tk-err-code"); code.appendChild(markText(e.code, term)); card.appendChild(code);
      var msg = el("p", "tk-err-msg");
      msg.appendChild(el("strong", null, "官方訊息："));
      msg.appendChild(markText(e.official_message || "", term));
      card.appendChild(msg);
      card.appendChild(el("p", "tk-err-meta2",
        (ERR_PROVIDER[e.provider] || e.provider) + " · " + (ERR_PRODUCT[e.product] || e.product) +
        " · " + (ERR_SCOPE[e.api_scope] || e.api_scope) +
        (e.verified_at ? " · 查閱 " + e.verified_at : "")));
      var exp = el("div", "tk-err-sec");
      exp.appendChild(el("h3", null, "說明"));
      var ep = el("p"); ep.appendChild(markText(e.explanation_zh_tw || "", term)); exp.appendChild(ep);
      card.appendChild(exp);
      if (e.possible_causes && e.possible_causes.length) {
        var c = el("div", "tk-err-sec"); c.appendChild(el("h3", null, "可能原因"));
        var ul = el("ul"); e.possible_causes.forEach(function (x) { ul.appendChild(el("li", null, x)); });
        c.appendChild(ul); card.appendChild(c);
      }
      if (e.troubleshooting_steps && e.troubleshooting_steps.length) {
        var s = el("div", "tk-err-sec"); s.appendChild(el("h3", null, "排查建議"));
        var ol = el("ul"); e.troubleshooting_steps.forEach(function (x) { ol.appendChild(el("li", null, x)); });
        s.appendChild(ol); card.appendChild(s);
      }
      if (e.source_url) {
        var src = el("div", "tk-err-sec");
        src.appendChild(el("h3", null, "官方來源"));
        var a = el("a", null, e.source_document || e.source_url);
        a.href = e.source_url; a.target = "_blank"; a.rel = "noopener noreferrer";
        src.appendChild(a);
        if (e.source_version) src.appendChild(el("p", null, "版本：" + e.source_version));
        card.appendChild(src);
      }
      var acts = el("div", "tk-err-actions");
      var copyBtn = el("button", "tk-btn tk-btn-sm", "複製此筆"); copyBtn.type = "button";
      copyBtn.addEventListener("click", function () {
        var lines = [
          "代碼：" + e.code,
          "官方訊息：" + (e.official_message || ""),
          "說明：" + (e.explanation_zh_tw || ""),
          "來源：" + (e.source_url || "")
        ];
        doCopy(tool, copyBtn, lines.join("\n"), false);
      });
      acts.appendChild(copyBtn);
      // 連結文字帶上工具／文章名稱與代碼脈絡，不用籠統的「相關工具」「相關教學」
      (e.related_tools || []).forEach(function (slug) {
        var name = LINK_LABELS.tools[slug] || slug;
        var link = el("a", "btn btn-ghost btn-sm", "工具：" + name);
        link.href = "/tools/" + slug + "/";
        link.title = "開啟工具：" + name + "（錯誤代碼 " + e.code + " 的相關工具）";
        acts.appendChild(link);
      });
      (e.related_articles || []).forEach(function (slug) {
        var name = LINK_LABELS.articles[slug] || slug;
        var link = el("a", "btn btn-ghost btn-sm", "教學：" + name);
        link.href = "/articles/" + slug + "/";
        link.title = "閱讀文章：" + name + "（錯誤代碼 " + e.code + " 的相關教學）";
        acts.appendChild(link);
      });
      card.appendChild(acts);
      return card;
    }
    function search() {
      resetOutput(tool);
      var list = $("[data-err-list]", root), empty = $("[data-err-empty]", root), meta = $("[data-err-meta]", root);
      clear(list); list.hidden = true; empty.hidden = true; meta.hidden = true;
      if (!tool.kb) {
        setMsgs(tool, ["知識庫尚未載入完成，請稍後再試。"], []);
        return;
      }
      var term = ($("#err-q").value || "").trim();
      var prov = ($("[data-err-provider]", root) || {}).value || "";
      var prod = ($("[data-err-product]", root) || {}).value || "";
      var q = term.toLowerCase();
      var hits = [];
      tool.kb.entries.forEach(function (e) {
        if (prov && e.provider !== prov) return;
        if (prod && e.product !== prod) return;
        var exact = term && String(e.code).toLowerCase() === q;
        var soft = !term || hay(e).indexOf(q) >= 0;
        if (!soft) return;
        hits.push({ e: e, exact: !!exact, rank: exact ? 0 : 1 });
      });
      hits.sort(function (a, b) {
        if (a.rank !== b.rank) return a.rank - b.rank;
        return String(a.e.code).localeCompare(String(b.e.code), "en");
      });
      if (!hits.length) {
        empty.hidden = false;
        verdict(tool, "warn", "目前知識庫查無符合的錯誤代碼。");
        showResult(tool, true);
        return;
      }
      meta.hidden = false;
      meta.textContent = "找到 " + hits.length + " 筆" + (term ? "（精確代碼優先）" : "") + "；搜尋僅在本機比對。";
      hits.slice(0, 50).forEach(function (h) { list.appendChild(renderCard(h.e, term, h.exact)); });
      list.hidden = false;
      if (hits.length > 50) setMsgs(tool, [], ["結果超過 50 筆，僅顯示前 50 筆；請加上更精確的代碼或篩選。"]);
      else setMsgs(tool, [], []);
      verdict(tool, "ok", "查詢完成。");
      showResult(tool, true);
    }
    tool.run = search;
    $("[data-run]", root).addEventListener("click", search);
    $("[data-reset]", root).addEventListener("click", function () {
      $("#err-q").value = "";
      var p1 = $("[data-err-provider]", root), p2 = $("[data-err-product]", root);
      if (p1) p1.value = ""; if (p2) p2.value = "";
      resetAll(tool); $("#err-q").focus();
    });
    $("#err-q").addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); search(); }
    });
    setupJump(tool);
    // 頁面載入後抓取同源靜態知識庫；之後搜尋不再發網路請求
    tool.loading = true;
    var st = $("[data-err-status]", root);
    if (st) st.textContent = "正在載入知識庫…";
    // ?v= 取自本腳本的 asset_version；cache:"no-cache" 每次向伺服器驗證（ETag／Last-Modified），資料更新不會被舊快取卡住
    fetch("/data/api-error-codes.json" + (ASSET_V ? "?v=" + encodeURIComponent(ASSET_V) : ""), { credentials: "same-origin", cache: "no-cache" })
      .then(function (r) {
        if (!r.ok) throw new Error("load");
        return r.json();
      })
      .then(function (data) {
        if (!data || !Array.isArray(data.entries)) throw new Error("shape");
        tool.kb = data;
        tool.loading = false;
        if (st) st.textContent = "知識庫已載入 " + data.entries.length + " 筆；搜尋不會送出網路請求。";
      })
      .catch(function () {
        tool.loading = false;
        if (st) st.textContent = "知識庫載入失敗。請重新整理頁面；若持續失敗請回報。";
        setMsgs(tool, ["無法載入錯誤代碼知識庫（同源靜態檔）。"], []);
      });
    return tool;
  }

  /* ---------- JSON Formatter ---------- */
  function initJsonfmt(root) {
    var tool = { root: root, steps: null, revealed: false, ackLossy: false };
    tool.field = function (k) { return { params: $("#jf-in") }[k] || null; };
    tool.fields = function () { return [$("#jf-in")]; };
    function indentStr() {
      var r = $("input[name=jf-indent]:checked", root);
      return r && r.value === "4" ? "    " : "  ";
    }
    function utf8Bytes(s) {
      try { return new TextEncoder().encode(s).length; } catch (e) { return s.length; }
    }
    function stats(src, out) {
      return "輸入 " + src.length + " 字元／" + utf8Bytes(src) + " 位元組" +
        (out != null ? " → 輸出 " + out.length + " 字元／" + utf8Bytes(out) + " 位元組" : "");
    }
    function warnFrom(f) {
      var w = [];
      if (f.dupKeys && f.dupKeys.length) w.push("偵測到重複鍵名：" + f.dupKeys.slice(0, 8).join("、") + (f.dupKeys.length > 8 ? "…" : "") + "。輸出依原文保留，但許多解析器只取最後一個。");
      if (f.lossyNumbers && f.lossyNumbers.length) w.push("部分數字無法被 JavaScript Number 無損表示（路徑：" + f.lossyNumbers.slice(0, 6).join("、") + (f.lossyNumbers.length > 6 ? "…" : "") + "）。輸出仍保留原文 token。下游程式可能改寫長整數，識別碼建議以字串傳遞。");
      if (f.loneSurrogates && f.loneSurrogates.length) w.push("含有未成對的代理字元，UTF-8 轉換可能有損。");
      return w;
    }
    function runMode(mode) {
      resetOutput(tool);
      var src = $("#jf-in").value;
      if (!src.trim()) { setMsgs(tool, ["請輸入 JSON。"], []); return; }
      if (src.length > (C.JSON_MAX_CHARS || 524288)) {
        setMsgs(tool, ["輸入超過 " + (C.JSON_MAX_CHARS || 524288) + " 字元上限。"], []);
        return;
      }
      if (mode === "validate") {
        var p = C.parseJson(src);
        if (!p.ok) {
          setMsgs(tool, ["JSON 語法錯誤：第 " + p.error.line + " 行第 " + p.error.col + " 個字附近，" + p.error.msg + "。"], []);
          return;
        }
        $("#jf-stats").textContent = stats(src);
        $("#jf-out").textContent = "語法有效。";
        setMsgs(tool, [], warnFrom(p));
        verdict(tool, "ok", "JSON 語法有效。");
        showResult(tool, true);
        return;
      }
      var indent = mode === "minify" ? "" : indentStr();
      var f = mode === "minify" ? C.minifyJson(src) : C.formatJson(src, indent);
      if (!f.ok) { setMsgs(tool, [f.error], []); return; }
      var w = warnFrom(f);
      if (f.lossyNumbers && f.lossyNumbers.length && !tool.ackLossy && mode !== "minify") {
        w.push("已用原文 token 格式化。若你了解有損風險並希望隱藏此提示，可再按一次「格式化」。");
        tool.ackLossy = true;
      }
      $("#jf-stats").textContent = stats(src, f.text);
      $("#jf-out").textContent = f.text;
      setMsgs(tool, [], w);
      verdict(tool, "ok", mode === "minify" ? "已壓縮。" : "已格式化（保留原始數字 token）。");
      showResult(tool, true);
    }
    tool.run = function () { runMode("pretty"); };
    $("[data-run]", root).addEventListener("click", function () { runMode("pretty"); });
    $("[data-jf-minify]", root).addEventListener("click", function () { runMode("minify"); });
    $("[data-jf-validate]", root).addEventListener("click", function () { runMode("validate"); });
    $("[data-example]", root).addEventListener("click", function () {
      $("#jf-in").value = '{\n  "MerchantID": "2000132",\n  "Amt": 100,\n  "ItemDesc": "測試商品",\n  "big": 9007199254740993,\n  "note": "重複鍵示範"\n}';
      tool.ackLossy = false;
      $("[data-example-note]", root) && ($("[data-example-note]", root).hidden = false);
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { tool.ackLossy = false; resetAll(tool); $("#jf-in").focus(); });
    bindCopy(tool, "[data-copy=jf-out]", function () { return $("#jf-out").textContent; }, false);
    $("#jf-in").addEventListener("input", function () { tool.ackLossy = false; resetOutput(tool); });
    setupJump(tool);
    return tool;
  }

  /* ---------- URL Encode／Decode ---------- */
  function initUrlcodec(root) {
    var tool = { root: root, steps: null, revealed: false };
    tool.field = function (k) { return { params: $("#uc-in") }[k] || null; };
    tool.fields = function () { return [$("#uc-in")]; };
    function modeOf() { var r = $("input[name=uc-mode]:checked", root); return r ? r.value : "uri"; }
    function dirOf() { var r = $("input[name=uc-dir]:checked", root); return r ? r.value : "encode"; }
    function syncCase() {
      var wrap = $("[data-uc-case-wrap]", root);
      if (wrap) wrap.hidden = modeOf() !== "invoice";
    }
    $$("input[name=uc-mode]", root).forEach(function (r) { r.addEventListener("change", syncCase); });
    syncCase();
    var MODE_LABEL = {
      uri: "URI Component（encodeURIComponent）",
      form: "Form URL Encoding（application/x-www-form-urlencoded）",
      ecpay: "綠界 CheckMacValue URL Encode 階段",
      invoice: "綠界電子發票百分比編碼"
    };
    function run() {
      resetOutput(tool);
      var mode = modeOf(), dir = dirOf();
      var upper = true;
      var c = $("input[name=uc-case]:checked", root);
      if (c) upper = c.value !== "lower";
      var r = C.urlCodecTransform(mode, dir, $("#uc-in").value, { upper: upper });
      if (!r.ok) { setMsgs(tool, r.errors, r.warnings); return; }
      $("#uc-mode-out").textContent = (dir === "decode" ? "Decode · " : "Encode · ") + (MODE_LABEL[mode] || mode);
      $("#uc-out").textContent = r.text;
      setMsgs(tool, [], r.warnings);
      verdict(tool, "ok", "轉換完成。");
      showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    $("[data-example]", root).addEventListener("click", function () {
      $("#uc-in").value = "促銷方案 A+B 測試 100% #/?&=() 😀";
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#uc-in").focus(); });
    bindCopy(tool, "[data-copy=uc-out]", function () { return $("#uc-out").textContent; }, false);
    setupJump(tool);
    return tool;
  }

  /* ---------- 電子發票 JSON Payload ---------- */
  function downloadText(filename, text) {
    var blob = new Blob([text], { type: "application/json;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = el("a"); a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }
  function initInvPayload(root) {
    var tool = { root: root, steps: null, revealed: false, lastJson: "" };
    var kind = "issue";
    tool.field = function (k) { return { params: $("#ip-mid") }[k] || null; };
    tool.fields = function () { return $$("input, textarea, select", root); };
    function itemsBody(k) { return $("[data-ip-items='" + k + "']", root); }
    function addItem(k, it) {
      it = it || {};
      var tbody = itemsBody(k); if (!tbody) return;
      var tr = el("tr");
      function cell(name, val, ph) {
        var td = el("td"); var inp = el("input", "tk-input tk-mono");
        inp.type = "text"; inp.value = val == null ? "" : String(val); inp.placeholder = ph || "";
        inp.setAttribute("data-" + name, ""); inp.setAttribute("data-sensitive-input", "");
        inp.setAttribute("autocomplete", "off"); inp.spellcheck = false;
        inp.addEventListener("input", preview);
        td.appendChild(inp); return td;
      }
      tr.appendChild(cell("seq", it.ItemSeq, String(tbody.children.length + 1)));
      tr.appendChild(cell("name", it.ItemName, "品名"));
      tr.appendChild(cell("count", it.ItemCount, "1"));
      tr.appendChild(cell("word", it.ItemWord, "式"));
      tr.appendChild(cell("price", it.ItemPrice, "100"));
      tr.appendChild(cell("tax", it.ItemTaxType, "1"));
      tr.appendChild(cell("amount", it.ItemAmount, "100"));
      var td = el("td"); var del = el("button", "tk-btn tk-btn-sm tk-del", "刪除"); del.type = "button";
      del.addEventListener("click", function () { tr.parentNode.removeChild(tr); if (!tbody.children.length) addItem(k); preview(); });
      td.appendChild(del); tr.appendChild(td); tbody.appendChild(tr);
    }
    function readItems(k) {
      var tbody = itemsBody(k); if (!tbody) return [];
      return $$("tr", tbody).map(function (tr) {
        return {
          ItemSeq: $("[data-seq]", tr).value,
          ItemName: $("[data-name]", tr).value,
          ItemCount: $("[data-count]", tr).value,
          ItemWord: $("[data-word]", tr).value,
          ItemPrice: $("[data-price]", tr).value,
          ItemTaxType: $("[data-tax]", tr).value,
          ItemAmount: $("[data-amount]", tr).value
        };
      }).filter(function (x) {
        return x.ItemSeq || x.ItemName || x.ItemCount || x.ItemWord || x.ItemPrice || x.ItemTaxType || x.ItemAmount;
      });
    }
    function collect() {
      var dataOnly = $("#ip-data-only") && $("#ip-data-only").checked;
      if (kind === "issue") {
        return {
          kind: "issue", dataOnly: dataOnly, merchantId: $("#ip-mid").value,
          RelateNumber: $("#ip-relate").value, CustomerID: $("#ip-custid").value,
          CustomerIdentifier: $("#ip-cid").value, CustomerName: $("#ip-cname").value,
          CustomerAddr: $("#ip-caddr").value, CustomerPhone: $("#ip-cphone").value,
          CustomerEmail: $("#ip-cemail").value, Print: $("#ip-print").value,
          Donation: $("#ip-donation").value, LoveCode: $("#ip-love").value,
          CarrierType: $("#ip-carrier").value, CarrierNum: $("#ip-carnum").value,
          TaxType: $("#ip-tax").value, ClearanceMark: $("#ip-clearance") ? $("#ip-clearance").value : "",
          SalesAmount: $("#ip-sales").value,
          InvoiceRemark: $("#ip-remark").value, InvType: $("#ip-invtype").value,
          vat: $("#ip-vat").value, items: readItems("issue")
        };
      }
      if (kind === "invalid") {
        return {
          kind: "invalid", dataOnly: dataOnly, merchantId: $("#ip-inv-mid").value,
          InvoiceNo: $("#ip-inv-no").value, InvoiceDate: $("#ip-inv-date").value, Reason: $("#ip-inv-reason").value
        };
      }
      return {
        kind: "allowance", dataOnly: dataOnly, merchantId: $("#ip-alw-mid").value,
        InvoiceNo: $("#ip-alw-no").value, InvoiceDate: $("#ip-alw-date").value,
        AllowanceNotify: $("#ip-alw-notify").value, CustomerName: $("#ip-alw-name").value,
        NotifyMail: $("#ip-alw-mail").value, NotifyPhone: $("#ip-alw-phone").value,
        AllowanceAmount: $("#ip-alw-amt").value, items: readItems("allowance")
      };
    }
    function preview() {
      var collected = collect();
      var r = C.buildEinvoicePayload(collected);
      var warns = (r.warnings || []).slice();
      (collected.items || []).forEach(function (it, i) {
        if (!String(it.ItemName == null ? "" : it.ItemName).trim()) warns.push("第 " + (i + 1) + " 筆明細缺少品名。");
      });
      tool.lastJson = r.json;
      var pre = $("#ip-json"); if (pre) pre.textContent = r.json;
      setMsgs(tool, [], warns);
      if (warns.length) verdict(tool, "warn", "已產生 JSON，但有格式警告。警告不會阻擋輸出。");
      else verdict(tool, "ok", "已產生 JSON（未加密、未送出）。");
      showResult(tool, true);
    }
    function selectKind(next, focus) {
      kind = next;
      var active = null;
      $$("[data-ip-kind]", root).forEach(function (t) {
        var on = t.getAttribute("data-ip-kind") === kind;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var p = document.getElementById(t.getAttribute("aria-controls"));
        if (p) p.hidden = !on;
        if (on) active = t;
      });
      if (focus && active) active.focus();
      preview();
    }
    var kindTabs = $$("[data-ip-kind]", root);
    kindTabs.forEach(function (t, i) {
      t.addEventListener("click", function () { selectKind(t.getAttribute("data-ip-kind")); });
      t.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? kindTabs.length - 1 : null;
        if (j === null) return; e.preventDefault();
        var next = kindTabs[(j + kindTabs.length) % kindTabs.length];
        selectKind(next.getAttribute("data-ip-kind"), true);
      });
    });
    $$("[data-ip-add-item]", root).forEach(function (b) {
      b.addEventListener("click", function () { addItem(b.getAttribute("data-ip-add-item")); preview(); });
    });
    $$("input, select, textarea", root).forEach(function (inp) {
      inp.addEventListener("input", preview);
      inp.addEventListener("change", preview);
    });
    function loadExample() {
      if (kind === "issue") {
        $("#ip-mid").value = "2000132";
        $("#ip-relate").value = "TESTORDER20261224";
        $("#ip-custid").value = ""; $("#ip-cid").value = "";
        $("#ip-cname").value = "測試買受人"; $("#ip-caddr").value = "台北市測試路 1 號";
        $("#ip-cphone").value = "0912345678"; $("#ip-cemail").value = "buyer@example.com";
        $("#ip-print").value = "0"; $("#ip-donation").value = "0"; $("#ip-love").value = "";
        $("#ip-carrier").value = "3"; $("#ip-carnum").value = "/AB12345";
        $("#ip-tax").value = "1"; $("#ip-clearance").value = ""; $("#ip-sales").value = "100";
        $("#ip-remark").value = ""; $("#ip-invtype").value = "07"; $("#ip-vat").value = "1";
        var tb = itemsBody("issue"); clear(tb);
        addItem("issue", { ItemSeq: 1, ItemName: "測試商品", ItemCount: 1, ItemWord: "式", ItemPrice: 100, ItemTaxType: "1", ItemAmount: 100 });
      } else if (kind === "invalid") {
        $("#ip-inv-mid").value = "2000132";
        $("#ip-inv-no").value = "AA12345678";
        $("#ip-inv-date").value = "2026-12-16";
        $("#ip-inv-reason").value = "訂單取消";
      } else {
        $("#ip-alw-mid").value = "2000132";
        $("#ip-alw-no").value = "AA12345678";
        $("#ip-alw-date").value = "2026-12-16";
        $("#ip-alw-notify").value = "N";
        $("#ip-alw-name").value = "測試買受人";
        $("#ip-alw-mail").value = ""; $("#ip-alw-phone").value = "";
        $("#ip-alw-amt").value = "30";
        var ta = itemsBody("allowance"); clear(ta);
        addItem("allowance", { ItemSeq: 1, ItemName: "測試商品", ItemCount: 1, ItemWord: "式", ItemPrice: 30, ItemTaxType: "1", ItemAmount: 30 });
      }
      var note = $("[data-example-note]", root); if (note) note.hidden = false;
      preview();
    }
    tool.resetExtra = function () {
      kind = "issue";
      ["ip-print", "ip-donation", "ip-tax", "ip-clearance", "ip-invtype", "ip-vat", "ip-carrier", "ip-alw-notify"].forEach(function (id) {
        var s = document.getElementById(id); if (!s) return;
        if (id === "ip-print" || id === "ip-vat") s.value = "1";
        else if (id === "ip-donation") s.value = "0";
        else if (id === "ip-tax") s.value = "1";
        else if (id === "ip-clearance") s.value = "";
        else if (id === "ip-invtype") s.value = "07";
        else if (id === "ip-carrier") s.value = "";
        else if (id === "ip-alw-notify") s.value = "N";
      });
      var cb = $("#ip-data-only"); if (cb) cb.checked = false;
      ["issue", "allowance"].forEach(function (k) {
        var tb = itemsBody(k); if (!tb) return; clear(tb); addItem(k);
      });
      $$("[data-ip-kind]", root).forEach(function (t) {
        var on = t.getAttribute("data-ip-kind") === "issue";
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var p = document.getElementById(t.getAttribute("aria-controls"));
        if (p) p.hidden = !on;
      });
      tool.lastJson = "";
    };
    $("[data-example]", root).addEventListener("click", loadExample);
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); preview(); $("#ip-mid").focus(); });
    $("[data-run]", root).addEventListener("click", preview);
    bindCopy(tool, "[data-copy=ip-json]", function () { return $("#ip-json").textContent; }, true);
    var dl = $("[data-ip-download]", root);
    if (dl) dl.addEventListener("click", function () {
      var text = $("#ip-json").textContent;
      if (!text) { flash(dl, "沒有內容"); return; }
      downloadText("einvoice-" + kind + ".json", text);
      flash(dl, "已下載");
    });
    tool.run = preview;
    tool.afterReset = preview;
    setupJump(tool);
    ["issue", "allowance"].forEach(function (k) {
      var tb = itemsBody(k);
      if (tb && !tb.children.length) addItem(k);
    });
    preview();
    return tool;
  }

  /* ---------- 工具首頁篩選 ---------- */
  /* ---------- 台灣統一編號／手機條碼／自然人憑證／愛心碼驗證器 ---------- */
  var TWID_BATCH_EX = {
    mixed: [
      "04595257", "04595252", "12345675", "12345670", "12345678",
      "/AB12+-.", "/ab12+-.", "AB12345678901234", "168", "12"
    ].join("\n"),
    invalid: [
      "12345678", " 04595257", "0459525A", "/ab12+-.", "/AB12+-",
      "ab12345678901234", "AB1234567890123", "12", "123456789"
    ].join("\n")
  };
  function initTaxId(root) {
    var tool = { root: root, steps: null, revealed: false, lastBatch: null };
    var mode = "single";
    var modeTabs = $$("[data-mode-tabs] [role=tab]", root);
    tool.field = function (k) { return { params: mode === "single" ? $("#twid-single") : $("#twid-batch") }[k] || null; };
    tool.fields = function () { return [$("#twid-single"), $("#twid-batch"), $("#twid-type")]; };
    function setMode(next, focus) {
      mode = next === "batch" ? "batch" : "single";
      modeTabs.forEach(function (t) {
        var on = t.getAttribute("data-mode") === mode;
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        var p = document.getElementById(t.getAttribute("aria-controls"));
        if (p) p.hidden = !on;
      });
      if (focus) {
        var active = modeTabs.filter(function (t) { return t.getAttribute("data-mode") === mode; })[0];
        if (active) active.focus();
      }
      $("[data-single-out]", root).hidden = mode !== "single";
      $("[data-batch-out]", root).hidden = mode !== "batch";
      run(true);
    }
    modeTabs.forEach(function (t, i) {
      t.addEventListener("click", function () { setMode(t.getAttribute("data-mode")); });
      t.addEventListener("keydown", function (e) {
        var j = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? modeTabs.length - 1 : null;
        if (j === null) return;
        e.preventDefault();
        setMode(modeTabs[(j + modeTabs.length) % modeTabs.length].getAttribute("data-mode"), true);
      });
    });
    tool.resetExtra = function () {
      tool.lastBatch = null;
      $("#twid-type").value = "auto";
      var bd = $("[data-breakdown]", root); if (bd) bd.hidden = true;
      var cn = $("[data-csv-note]", root); if (cn) cn.hidden = true;
      clear($("[data-bd-rows]", root));
      clear($("[data-bd-foot]", root));
      clear($("[data-bd-notes]", root));
      clear($("[data-batch-rows]", root));
    };
    function renderBreakdown(b) {
      var box = $("[data-breakdown]", root);
      var tbody = $("[data-bd-rows]", root), tfoot = $("[data-bd-foot]", root), nbox = $("[data-bd-notes]", root);
      clear(tbody); clear(tfoot); clear(nbox);
      if (!b) { box.hidden = true; return; }
      b.rows.forEach(function (r) {
        var tr = el("tr");
        if (r.pos === 7 && b.seventhIs7) tr.className = "is-hl";
        tr.appendChild(el("td", null, String(r.pos)));
        tr.appendChild(el("td", "tk-mono", String(r.digit)));
        tr.appendChild(el("td", "tk-mono", String(r.weight)));
        tr.appendChild(el("td", "tk-mono", String(r.product)));
        tr.appendChild(el("td", "tk-mono", r.twoDigit ? (Math.floor(r.product / 10) + "+" + (r.product % 10) + "=" + r.contrib) : String(r.contrib)));
        tbody.appendChild(tr);
      });
      var ftr = el("tr");
      var ftd = el("td", null, "加權總和"); ftd.colSpan = 4;
      ftr.appendChild(ftd);
      ftr.appendChild(el("td", "tk-mono", String(b.sum)));
      tfoot.appendChild(ftr);
      nbox.appendChild(el("p", null, "新制（112 年 4 月起，可被 5 整除" + (b.seventhIs7 ? "；第 7 碼為 7 時總和或總和＋1 可被 5 整除" : "") + "）：" + (b.valid2023 ? "通過" : "不通過") + "（" + b.sum + " mod 5 = " + (b.sum % 5) + (b.seventhIs7 ? "；(" + b.sum + "+1) mod 5 = " + ((b.sum + 1) % 5) : "") + "）。"));
      nbox.appendChild(el("p", null, "舊制對照（112 年 4 月前，可被 10 整除）：" + (b.validLegacy ? "通過" : "不通過") + "。"));
      box.hidden = false;
    }
    function run(silentEmpty) {
      resetOutput(tool);
      var type = $("#twid-type").value;
      if (mode === "single") {
        $("[data-single-out]", root).hidden = false;
        $("[data-batch-out]", root).hidden = true;
        var v = $("#twid-single").value;
        if (v === "") {
          if (!silentEmpty) setMsgs(tool, ["請輸入要驗證的編號或條碼。"], []);
          return;
        }
        var r = C.twIdValidate(v, type);
        $("#twid-type-out").textContent = r.typeLabel || "無法判定";
        $("#twid-reason").textContent = r.reason;
        renderBreakdown(r.breakdown);
        notes(tool, r.notes);
        verdict(tool, r.valid ? "ok" : "bad", (r.valid ? "通過：" : "不通過：") + (r.typeLabel || "格式不符"));
        showResult(tool, true);
        return;
      }
      $("[data-single-out]", root).hidden = true;
      $("[data-batch-out]", root).hidden = false;
      var raw = $("#twid-batch").value;
      var b = C.twIdBatch(raw, type);
      tool.lastBatch = b;
      if (!b.total) {
        if (!silentEmpty) setMsgs(tool, ["請至少輸入一筆非空白資料（每行一筆）。"], []);
        return;
      }
      $("#twid-stats").textContent = "共 " + b.total + " 筆 · 通過 " + b.pass + " 筆 · 不通過 " + b.fail + " 筆" + (b.blank ? "（已略過 " + b.blank + " 行空白）" : "");
      var tbody = $("[data-batch-rows]", root); clear(tbody);
      b.rows.forEach(function (row) {
        var tr = el("tr");
        tr.appendChild(el("td", "tk-mono", String(row.line)));
        tr.appendChild(el("td", "tk-mono", row.input));
        tr.appendChild(el("td", null, row.typeLabel || "無法判定"));
        tr.appendChild(el("td", row.valid ? "tk-ok" : "tk-bad", row.valid ? "通過" : "不通過"));
        tr.appendChild(el("td", null, row.reason));
        tbody.appendChild(tr);
      });
      var cn = $("[data-csv-note]", root); if (cn) cn.hidden = false;
      verdict(tool, b.fail === 0 ? "ok" : (b.pass === 0 ? "bad" : "warn"),
        "批次完成：共 " + b.total + " 筆，通過 " + b.pass + " 筆，不通過 " + b.fail + " 筆。");
      showResult(tool, true);
    }
    $("#twid-single").addEventListener("input", function () { run(true); });
    $("#twid-batch").addEventListener("input", function () { run(true); });
    $("#twid-type").addEventListener("change", function () { run(true); });
    $$("[data-sample]", root).forEach(function (btn) {
      btn.addEventListener("click", function () {
        $("#twid-type").value = "auto";
        $("#twid-single").value = btn.getAttribute("data-sample");
        $("[data-example-note]", root).hidden = false;
        setMode("single");
      });
    });
    $$("[data-batch-sample]", root).forEach(function (btn) {
      btn.addEventListener("click", function () {
        var k = btn.getAttribute("data-batch-sample");
        $("#twid-type").value = "auto";
        $("#twid-batch").value = TWID_BATCH_EX[k] || TWID_BATCH_EX.mixed;
        $("[data-example-note]", root).hidden = false;
        setMode("batch");
      });
    });
    $("[data-csv]", root).addEventListener("click", function () {
      if (!tool.lastBatch || !tool.lastBatch.total) return;
      var csv = C.twIdBatchCsv(tool.lastBatch);
      var blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      var url = URL.createObjectURL(blob);
      var a = el("a");
      a.href = url;
      a.download = "taiwan-taxid-carrier-results.csv";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); (mode === "single" ? $("#twid-single") : $("#twid-batch")).focus(); });
    $("[data-run]", root).addEventListener("click", function () { run(false); });
    tool.run = function () { run(false); };
    setupJump(tool);
    return tool;
  }

  /* ---------- 藍新 MPG TradeInfo 加解密＋TradeSha 驗簽合併工具 ---------- */
  var NP_EX = {
    key: "Fs5cX1TGqYM2PpdbE14a9H83YQSQF5jn",
    iv: "C6AcmfqJILwgnhIP",
    params: [
      ["MerchantID", "MS127874575"], ["RespondType", "String"], ["TimeStamp", "1695795410"], ["Version", "2.0"],
      ["MerchantOrderNo", "Vanespl_ec_1695795410"], ["Amt", "30"], ["ItemDesc", "test"],
      ["NotifyURL", "https://webhook.site/d4db5ad1-2278-466a-9d66-78585c0dbadb"]
    ],
    tradeInfo: "f79eac33c4f3245d58f17b544c5d38b09457a6d77e77bae6f10fcc7236fe153ccef1a80001c0746afc063a7570f80ad970d8a32c72332c9ec5547410188007876bdca2bafa52d07d31b6b183f2204d6e4feee6d245e286ab198cf95422ad5843c7696fc943cbb65979ad207607d4b5d97dac4a90ccd5e7a37adb7d7062e838be09d94e8c5dfa145c048e17feabe58c2e310792f0f50f5af32961ffb07ff6649ae1021ad558242551de5f09316e3182e198775e5d1ad5b66a70be290004de750fa85d86b0c2f087b40005d89e048be2ab6fd83f1c522494c093426a10a1f73fe4",
    tradeSha: "84E4D9F96537E029F8450BE1E759080F9AF6995921B7F6F9AAFDDD2C36E7B287"
  };
  function initNewebMpg(root) {
    var tool = { root: root, steps: null, revealed: false, gen: 0 };
    var kv = setupKvRows(root);
    var getFmt = setupFmtTabs(root, function () { tool.gen++; resetOutput(tool); });
    tool.field = function (k) { return { key: $("#np-key"), iv: $("#np-iv"), params: $("#np-json"), data: $("#np-hex") }[k] || null; };
    tool.fields = function () { return [$("#np-key"), $("#np-iv"), $("#np-json"), $("#np-form"), $("#np-hex"), $("#np-sha-in")]; };
    tool.resetExtra = function () {
      tool.gen++;
      kv.setRows([]);
      var decRows = $("[data-dec-rows]", root);
      if (decRows) clear(decRows);
      var decTable = $("[data-dec-table]", root);
      if (decTable) decTable.hidden = true;
    };
    function applyMode() {
      tool.gen++;
      var dec = modeOf(tool) === "dec";
      $$("[data-enc-only]", root).forEach(function (x) { x.hidden = dec; });
      $$("[data-dec-only]", root).forEach(function (x) { x.hidden = !dec; });
      $("[data-run-label]", root).textContent = dec ? "解密並驗證 TradeSha" : "加密並計算 TradeSha";
      var encIcon = $("[data-run-icon=enc]", root), decIcon = $("[data-run-icon=dec]", root);
      if (encIcon) { if (dec) encIcon.setAttribute("hidden", ""); else encIcon.removeAttribute("hidden"); }
      if (decIcon) { if (dec) decIcon.removeAttribute("hidden"); else decIcon.setAttribute("hidden", ""); }
      resetOutput(tool);
    }
    $$("input[name=np-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $("[data-example]", root).addEventListener("click", function () {
      tool.gen++;
      $("#np-key").value = NP_EX.key; $("#np-iv").value = NP_EX.iv; refreshMeters(tool);
      var o = {}; NP_EX.params.forEach(function (p) { o[p[0]] = p[1]; });
      $("#np-json").value = JSON.stringify(o, null, 2);
      kv.setRows(NP_EX.params);
      $("#np-form").value = NP_EX.params.map(function (p) { return C.invoiceUrlEncode(p[0], true) + "=" + C.invoiceUrlEncode(p[1], true); }).join("&");
      $("#np-hex").value = NP_EX.tradeInfo;
      $("#np-sha-in").value = NP_EX.tradeSha;
      $("[data-example-note]", root).hidden = false;
      resetOutput(tool);
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#np-key").focus(); });
    bindCopy(tool, "[data-copy=np-query]", function () { return $("#np-query").textContent; }, true);
    bindCopy(tool, "[data-copy=np-info]", function () { return $("#np-info").textContent; }, true);
    bindCopy(tool, "[data-copy=np-sha]", function () { return $("#np-sha").textContent; }, false);
    bindCopy(tool, "[data-copy=np-plain]", function () { return $("#np-plain").textContent; }, true);
    bindCopy(tool, "[data-copy=np-dsha]", function () { return $("#np-dsha").textContent; }, false);
    async function run() {
      var tok = ++tool.gen;
      resetOutput(tool);
      $$("[data-enc-out],[data-sha-out],[data-dec-out],[data-dec-table],[data-dec-sha]", root).forEach(function (x) { x.hidden = true; });
      var dec = modeOf(tool) === "dec";
      if (!dec) {
        var fmt = getFmt(), parsed;
        if (fmt === "json") parsed = C.paramsFromJson($("#np-json").value);
        else if (fmt === "form") parsed = C.paramsFromForm($("#np-form").value);
        else parsed = C.paramsFromRows($$("tr", kv.rows).map(function (tr) { return { key: $("[data-k]", tr).value, value: $("[data-v]", tr).value }; }));
        if (parsed.errors.length) { setMsgs(tool, parsed.errors, parsed.warnings); return; }
        var r;
        try { r = await C.newebMpgEncrypt(parsed.params, $("#np-key").value, $("#np-iv").value); }
        catch (e) { if (tok !== tool.gen) return; setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
        if (tok !== tool.gen) return;
        var warns = parsed.warnings.concat(r.warnings || []);
        if (!r.ok) { setMsgs(tool, r.errors, warns); return; }
        setMsgs(tool, [], warns);
        $("#np-query").textContent = r.query;
        $("#np-info").textContent = r.tradeInfo;
        $("#np-sha").textContent = r.tradeSha;
        $$("[data-enc-out],[data-sha-out]", root).forEach(function (x) { x.hidden = false; });
        var lines = function (ps) { return ps.map(function (p) { return p.key + "=" + p.value; }).join("\n"); };
        tool.steps = [
          { title: "原始參數", desc: "依輸入順序列出 " + r.original.length + " 個參數。", value: lines(r.original), sensitive: true },
          { title: "URL 編碼查詢字串", desc: "PHP http_build_query 風格，保留輸入順序。", value: r.query, sensitive: true },
          { title: "AES-256-CBC 加密", desc: "明文 " + r.queryBytes + " 位元組 → 填充後 " + r.paddedBytes + " → 密文 " + r.cipherBytes + " 位元組。" },
          { title: "TradeInfo（小寫 Hex）", value: r.tradeInfo, sensitive: true },
          { title: "TradeSha 組合字串", desc: "HashKey={key}&{TradeInfo}&HashIV={iv}（金鑰已遮蔽）。", value: r.shaCombinedMasked, sensitive: true },
          { title: "TradeSha（大寫 SHA-256）", value: r.tradeSha }
        ];
        verdict(tool, "ok", "加密與 TradeSha 計算完成。");
        renderSteps(tool); showResult(tool, true); return;
      }
      var res;
      try { res = await C.newebMpgDecryptVerify($("#np-hex").value, $("#np-key").value, $("#np-iv").value, $("#np-sha-in").value); }
      catch (e) { if (tok !== tool.gen) return; setMsgs(tool, [e && e.code === "NO_WEBCRYPTO" ? "此瀏覽器不支援 Web Crypto API，無法執行。" : "執行時發生未預期的錯誤。"], []); return; }
      if (tok !== tool.gen) return;
      if (!res.ok) { setMsgs(tool, res.errors, res.warnings); return; }
      var d = res.decrypt;
      setMsgs(tool, [], res.warnings);
      $("#np-plain").textContent = d.text; $("[data-dec-out]", root).hidden = false;
      var tbody = $("[data-dec-rows]", root); clear(tbody);
      if (d.form && d.form.length) {
        d.form.forEach(function (p) {
          var tr = el("tr"); tr.appendChild(el("td", null, p.key)); tr.appendChild(el("td", "tk-mono", p.value)); tbody.appendChild(tr);
        });
        $("[data-dec-table]", root).hidden = false;
      } else if (d.json) {
        var f = C.formatJson(d.text, "  ");
        var tr = el("tr"); tr.appendChild(el("td", null, "(JSON)")); tr.appendChild(el("td", "tk-mono", f.ok ? f.text : d.text)); tbody.appendChild(tr);
        $("[data-dec-table]", root).hidden = false;
      }
      if (res.computedSha) {
        $("#np-dsha").textContent = res.computedSha;
        var stText = res.shaStatus === "match" ? "TradeSha 驗證結果：一致。"
          : res.shaStatus === "mismatch" ? "TradeSha 驗證結果：不一致（請檢查金鑰、密文或來源是否遭竄改）。"
          : "TradeSha 驗證結果：未提供預期 TradeSha，僅顯示本機重算值。";
        $("[data-sha-status]", root).textContent = stText;
        $("[data-dec-sha]", root).hidden = false;
      }
      notes(tool, res.shaNotes);
      var st = d.steps || {};
      tool.steps = [];
      if (st.cipherBytes != null) tool.steps.push({ title: "Hex 解碼", desc: "密文 " + st.cipherBytes + " 位元組。" });
      if (st.paddedBytes != null) tool.steps.push({ title: "AES-256-CBC 解密", desc: "含填充 " + st.paddedBytes + " 位元組。" });
      if (st.plainBytes != null) tool.steps.push({ title: "移除填充", desc: "得到 " + st.plainBytes + " 位元組明文。" });
      tool.steps.push({ title: "解密原文", value: d.text, sensitive: true });
      if (res.computedSha) {
        tool.steps.push({ title: "TradeSha 組合字串", value: res.shaCombinedMasked, sensitive: true });
        tool.steps.push({ title: "本機重算的 TradeSha", value: res.computedSha });
      }
      if (res.shaStatus === "match") verdict(tool, "ok", "解密完成，且 TradeSha 驗證一致。");
      else if (res.shaStatus === "mismatch") verdict(tool, "bad", "解密完成，但 TradeSha 驗證不一致！");
      else verdict(tool, "warn", "解密完成（未提供 TradeSha，尚未驗證完整性）。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    return tool;
  }

  function initToolsHub(root) {
    var q = $("[data-tool-search]", root);
    var fp = $("[data-filter-provider]", root);
    var fu = $("[data-filter-purpose]", root);
    var count = $("[data-hub-count]", root);
    var empty = $("[data-hub-empty]", root);
    var items = $$(".tk-hub-item", root);
    function purposeMatch(li, purpose) {
      if (!purpose) return true;
      var p = li.getAttribute("data-purpose") || "";
      if (p) return p === purpose;
      // 僅在缺少 data-purpose 時才回退文字比對，避免 category=debug 誤中格式化／統編等工具
      var text = " " + (li.getAttribute("data-text") || "") + " ";
      return text.indexOf(" " + purpose + " ") >= 0;
    }
    function apply() {
      var term = (q && q.value || "").trim().toLowerCase();
      var prov = fp ? fp.value : "";
      var purpose = fu ? fu.value : "";
      var n = 0;
      items.forEach(function (li) {
        var ok = true;
        if (term && (li.getAttribute("data-text") || "").indexOf(term) < 0) ok = false;
        if (prov === "__none__") { if (li.getAttribute("data-provider")) ok = false; }
        else if (prov && li.getAttribute("data-provider") !== prov) ok = false;
        if (!purposeMatch(li, purpose)) ok = false;
        li.hidden = !ok; if (ok) n++;
      });
      $$(".tk-hub-cat", root).forEach(function (sec) {
        var any = $$(".tk-hub-item", sec).some(function (li) { return !li.hidden; });
        sec.hidden = !any;
      });
      if (count) count.textContent = "顯示 " + n + "／" + items.length + " 個工具";
      if (empty) empty.hidden = n > 0;
    }
    if (q) q.addEventListener("input", apply);
    if (fp) fp.addEventListener("change", apply);
    if (fu) fu.addEventListener("change", apply);
    apply();
  }

  /* ---------- 綠界電子發票 Data 加解密除錯器（DB-30） ---------- */
  var ECI_EX = {
    key: "ejCk326UnaZWKisg", iv: "q9jcZX8Ib9LM8wYk",
    plain: JSON.stringify({
      MerchantID: "2000132", RelateNumber: "DEMO-2026-0001", CustomerName: "測試買受人",
      SalesAmount: 735, TaxType: "1", InvType: "07",
      Items: [
        { ItemSeq: 1, ItemName: "台灣高山茶（禮盒）", ItemCount: 1, ItemWord: "盒", ItemPrice: 630, ItemAmount: 630 },
        { ItemSeq: 2, ItemName: "手工餅乾 A+B! *特價* (50%) ~組合~ '經典'&限定/款", ItemCount: 1, ItemWord: "包", ItemPrice: 105, ItemAmount: 105 }
      ]
    }, null, 2)
  };
  function initEcInv(root) {
    var tool = { root: root, steps: null, revealed: false, gen: 0, lastData: "" };
    tool.field = function (k) { return { key: $("#eci-key"), iv: $("#eci-iv"), params: $("#eci-plain"), data: $("#eci-data") }[k] || null; };
    tool.fields = function () { return [$("#eci-key"), $("#eci-iv"), $("#eci-plain"), $("#eci-data")]; };
    function upper() { var r = $("input[name=eci-case]:checked", root); return !r || r.value === "upper"; }
    function hideOut() {
      $$("[data-step1-out],[data-step2-out],[data-dec-pretty],[data-dec-raw]", root).forEach(function (x) { x.hidden = true; });
    }
    function invalidate() { tool.gen++; resetOutput(tool); hideOut(); }
    tool.resetExtra = function () { tool.gen++; tool.lastData = ""; hideOut(); };
    function applyMode() {
      var dec = modeOf(tool) === "dec";
      $$("[data-enc-only]", root).forEach(function (x) { x.hidden = dec; });
      $$("[data-dec-only]", root).forEach(function (x) { x.hidden = !dec; });
      $("[data-run-label]", root).textContent = dec ? "解密" : "加密";
      var encIcon = $("[data-run-icon=enc]", root), decIcon = $("[data-run-icon=dec]", root);
      if (encIcon) { if (dec) encIcon.setAttribute("hidden", ""); else encIcon.removeAttribute("hidden"); }
      if (decIcon) { if (dec) decIcon.removeAttribute("hidden"); else decIcon.setAttribute("hidden", ""); }
      if (dec && tool.lastData && !$("#eci-data").value) $("#eci-data").value = tool.lastData;
      invalidate();
    }
    $$("input[name=eci-mode]", root).forEach(function (r) { r.addEventListener("change", applyMode); });
    $$("input[name=eci-case]", root).forEach(function (r) { r.addEventListener("change", invalidate); });
    tool.fields().forEach(function (f) { if (f) f.addEventListener("input", invalidate); });
    function fmtBtn(indent) {
      return function () {
        var ta = $("#eci-plain"), f = C.formatJson(ta.value, indent);
        if (!f.ok) { setMsgs(tool, [f.error], []); return; }
        ta.value = f.text; invalidate();
      };
    }
    var jf = $("[data-json-format]", root), jc = $("[data-json-compact]", root);
    if (jf) jf.addEventListener("click", fmtBtn("  "));
    if (jc) jc.addEventListener("click", fmtBtn(""));
    $("[data-example]", root).addEventListener("click", function () {
      $("#eci-key").value = ECI_EX.key; $("#eci-iv").value = ECI_EX.iv; refreshMeters(tool);
      $("#eci-plain").value = ECI_EX.plain;
      $("[data-example-note]", root).hidden = false;
      invalidate();
      var tok = tool.gen;
      $("#eci-data").value = "";
      if (!C.hasWebCrypto()) return;
      // 先用範例明文算出 Data，解密模式即可直接執行；期間若使用者改動輸入則不覆寫
      C.ecInvEncrypt(ECI_EX.plain, ECI_EX.key, ECI_EX.iv, upper()).then(function (r) {
        if (!r.ok) return;
        tool.lastData = r.data;
        if (tok === tool.gen && modeOf(tool) === "dec") $("#eci-data").value = r.data;
      });
    });
    $("[data-reset]", root).addEventListener("click", function () { resetAll(tool); $("#eci-key").focus(); });
    bindCopy(tool, "[data-copy=eci-s1]", function () { return $("#eci-s1").textContent; }, true);
    bindCopy(tool, "[data-copy=eci-s2]", function () { return $("#eci-s2").textContent; }, true);
    bindCopy(tool, "[data-copy=eci-pretty]", function () { return $("#eci-pretty").textContent; }, true);
    bindCopy(tool, "[data-copy=eci-raw]", function () { return $("#eci-raw").textContent; }, true);
    var CASE_TXT2 = { upper: "大寫（例如 %7B）", lower: "小寫（例如 %7b）", mixed: "大小寫混用", none: "沒有百分比編碼" };
    async function run() {
      var tok = ++tool.gen;
      resetOutput(tool); hideOut();
      var dec = modeOf(tool) === "dec";
      if (!C.hasWebCrypto()) { setMsgs(tool, ["此瀏覽器不支援 Web Crypto API，無法執行加解密。"], []); return; }
      if (!dec) {
        var r;
        try { r = await C.ecInvEncrypt($("#eci-plain").value, $("#eci-key").value, $("#eci-iv").value, upper()); }
        catch (e) { if (tok !== tool.gen) return; setMsgs(tool, ["執行時發生未預期的錯誤。"], []); return; }
        if (tok !== tool.gen) return;
        if (!r.ok) { setMsgs(tool, r.errors, r.warnings); return; }
        setMsgs(tool, [], r.warnings);
        tool.lastData = r.data;
        $("#eci-s1").textContent = r.encoded; $("#eci-s2").textContent = r.data;
        $("[data-step1-out]", root).hidden = false; $("[data-step2-out]", root).hidden = false;
        tool.steps = [
          { title: "JSON 語法檢查", desc: "有效的 JSON（最外層：" + (r.jsonRootType === "object" ? "物件" : r.jsonRootType === "array" ? "陣列" : "純值") + "），共 " + r.plainBytes + " 個 UTF-8 位元組。加密使用輸入框原文。" },
          { title: "步驟 ① URL Encode（百分比編碼為" + (upper() ? "大寫" : "小寫") + "）", desc: "綠界電子發票 Data 規格（PHP urlencode 規則）：UTF-8 逐位元組編碼；空白轉 +；英數字與 - _ . 不編碼；其餘（含 ! * ( ) ' ~ 與中文）轉成 %XX。共 " + r.encodedBytes + " 個位元組。", value: r.encoded, sensitive: true },
          { title: "步驟 ② AES-128-CBC 加密（PKCS7 填充）", desc: "以 Web Crypto SubtleCrypto.encrypt 執行。" + r.encodedBytes + " 位元組 → 補上 " + r.padBytes + " 個填充位元組 → 密文 " + r.cipherBytes + " 位元組。" },
          { title: "步驟 ② Base64 編碼，得到 Data", desc: "標準 Base64（使用 + 與 /）。", value: r.data, sensitive: true }
        ];
        verdict(tool, "ok", "加密完成。步驟 ① 為 URL Encode 結果，步驟 ② 的 Data 可直接複製。");
        renderSteps(tool); showResult(tool, true); return;
      }
      var d;
      try { d = await C.ecInvDecrypt($("#eci-data").value, $("#eci-key").value, $("#eci-iv").value); }
      catch (e) { if (tok !== tool.gen) return; setMsgs(tool, ["執行時發生未預期的錯誤。"], []); return; }
      if (tok !== tool.gen) return;
      var st = d.steps || {}, steps = [];
      if (st.cipherBytes != null) steps.push({ title: "Base64 解碼", desc: "得到 " + st.cipherBytes + " 位元組的密文。" });
      if (st.plainBytes != null) steps.push({ title: "AES-128-CBC 解密並移除 PKCS7 填充", desc: "以 Web Crypto SubtleCrypto.decrypt 執行，得到 " + st.plainBytes + " 位元組。" });
      if (st.urlEncoded != null) steps.push({ title: "解密結果（URL Encode 後的文字）", desc: "百分比編碼：" + CASE_TXT2[st.percentCase] + "。", value: st.urlEncoded, sensitive: true });
      if (!d.ok) {
        setMsgs(tool, d.errors, d.warnings);
        if (steps.length) { tool.steps = steps; verdict(tool, "bad", "解密沒有完成，已列出完成的步驟。"); renderSteps(tool); showResult(tool, true); }
        return;
      }
      setMsgs(tool, [], d.warnings);
      $("#eci-raw").textContent = d.text; $("[data-dec-raw]", root).hidden = false;
      steps.push({ title: "URL Decode 後的原始文字", desc: "這是解密出的原文，未經格式化。", value: d.text, sensitive: true });
      if (d.json && d.pretty) {
        $("#eci-pretty").textContent = d.pretty; $("[data-dec-pretty]", root).hidden = false;
        steps.push({ title: "格式化後的 JSON（僅供閱讀）", desc: "鍵的順序與數值原文不變。", value: d.pretty, sensitive: true });
      }
      steps.push({ title: "JSON 檢查", desc: d.json ? "結果是有效的 JSON。" : d.jsonError + " 上方「URL Decode 後的原始文字」顯示的是實際解密出的內容。" });
      tool.steps = steps;
      if (d.json) verdict(tool, "ok", "解密完成，結果是有效的 JSON。成功解密不代表資料完整或來源已驗證。");
      else verdict(tool, "warn", "解密完成，但結果不是有效的 JSON；請查看 URL Decode 後的原始文字。");
      renderSteps(tool); showResult(tool, true);
    }
    tool.run = run;
    $("[data-run]", root).addEventListener("click", run);
    setupKeys(tool); setupReveal(tool); setupJump(tool);
    applyMode();
    return tool;
  }

  /* ---------- 台灣 5% 營業稅試算器（DB-30） ---------- */
  var VAT_ORDER_EX = {
    diff: { mode: "untaxed", discount: "5", rows: [["筆記本", "1", "30", ""], ["原子筆", "1", "30", ""], ["資料夾", "1", "30", ""]] },
    basic: { mode: "untaxed", discount: "", rows: [["台灣高山茶禮盒", "2", "630", ""], ["手工餅乾", "3", "105", ""], ["運費", "1", "80", ""]] },
    mixed: { mode: "untaxed", discount: "50", rows: [["未稅品項 A", "1", "300", "untaxed"], ["含稅品項 B", "2", "210", "taxed"], ["含稅品項 C", "1", "99", "taxed"]] }
  };
  function initVat(root) {
    var tool = { root: root, steps: null, revealed: false, lastOrder: null, mode: "single" };
    tool.field = function (k) { return { amount: $("#vat-amount"), allow: $("#vat-allow"), discount: $("#vat-discount") }[k] || null; };
    tool.fields = function () { return [$("#vat-amount"), $("#vat-allow"), $("#vat-discount")]; };
    var rowsBox = $("[data-vat-rows]", root);
    function radio(name, fallback) { var r = $("input[name=" + name + "]:checked", root); return r ? r.value : fallback; }
    function setRadio(name, v) { var r = $("input[name=" + name + "][value=" + v + "]", root); if (r) r.checked = true; }
    function addRow(v) {
      v = v || ["", "", "", ""];
      var tr = el("tr");
      var fields = [["name", "品名", "text"], ["qty", "數量", "decimal"], ["price", "單價", "decimal"]];
      fields.forEach(function (f, i) {
        var td = el("td"), inp = el("input", "tk-input" + (i ? " tk-mono" : ""));
        inp.type = "text"; if (i) inp.setAttribute("inputmode", f[2]);
        inp.setAttribute("data-f", f[0]); inp.setAttribute("aria-label", f[1]); inp.setAttribute("autocomplete", "off");
        inp.value = v[i] || "";
        inp.addEventListener("input", function () { run(true); });
        td.appendChild(inp); tr.appendChild(td);
      });
      var td4 = el("td"), sel = el("select", "tk-input");
      sel.setAttribute("data-f", "tax"); sel.setAttribute("aria-label", "此列基準");
      [["", "依預設"], ["untaxed", "未稅"], ["taxed", "含稅"]].forEach(function (o) { var op = el("option", null, o[1]); op.value = o[0]; sel.appendChild(op); });
      sel.value = v[3] || "";
      sel.addEventListener("change", function () { run(true); });
      td4.appendChild(sel); tr.appendChild(td4);
      var td5 = el("td"), del = el("button", "tk-btn tk-btn-sm", "刪除"); del.type = "button";
      del.setAttribute("aria-label", "刪除此列");
      del.addEventListener("click", function () { rowsBox.removeChild(tr); if (!rowsBox.children.length) addRow(); run(true); });
      td5.appendChild(del); tr.appendChild(td5);
      rowsBox.appendChild(tr);
    }
    function setRows(list) { clear(rowsBox); (list && list.length ? list : [["", "", "", ""]]).forEach(addRow); }
    function readRows() {
      return $$("tr", rowsBox).map(function (tr) {
        return { name: $("[data-f=name]", tr).value, qty: $("[data-f=qty]", tr).value, price: $("[data-f=price]", tr).value, tax: $("[data-f=tax]", tr).value };
      });
    }
    function setMode(m) {
      tool.mode = m;
      $$("[data-vmode]", root).forEach(function (b) {
        var on = b.getAttribute("data-vmode") === m;
        b.setAttribute("aria-selected", on ? "true" : "false"); b.tabIndex = on ? 0 : -1;
      });
      $$("[data-vpanel]", root).forEach(function (p) { p.hidden = p.getAttribute("data-vpanel") !== m; });
      $$("[data-vsamples]", root).forEach(function (p) { p.hidden = p.getAttribute("data-vsamples") !== m; });
      run(true);
    }
    $$("[data-vmode]", root).forEach(function (b, i, all) {
      b.addEventListener("click", function () { setMode(b.getAttribute("data-vmode")); });
      b.addEventListener("keydown", function (e) {
        var d = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
        if (!d) return;
        e.preventDefault();
        var nb = all[(i + d + all.length) % all.length];
        setMode(nb.getAttribute("data-vmode")); nb.focus();
      });
    });
    function fmt(c) { return C.vatFmt(c) + " 元"; }
    function showPanels(kind) {
      $("[data-vat-simple]", root).hidden = false;
      $("[data-vat-order-out]", root).hidden = kind !== "order";
    }
    function cell(tr, text, tag) { var td = el(tag || "td", null, text); tr.appendChild(td); return td; }
    function renderSimple(r, labels) {
      showPanels("simple");
      $("#vat-u-l").textContent = labels[0]; $("#vat-t-l").textContent = labels[1]; $("#vat-g-l").textContent = labels[2];
      $("#vat-u").textContent = fmt(r.untaxed); $("#vat-t").textContent = fmt(r.tax); $("#vat-g").textContent = fmt(r.taxed);
    }
    function run(silent) {
      var m = tool.mode;
      resetOutput(tool);
      tool.lastOrder = null;
      if (m === "single" || m === "allow") {
        var isAllow = m === "allow";
        var inp = isAllow ? $("#vat-allow") : $("#vat-amount");
        var mode = isAllow ? radio("vat-allow-mode", "taxed") : radio("vat-single-mode", "untaxed");
        if (!inp.value.trim()) { showResult(tool, false); return; }
        var r = isAllow ? C.vatAllowance(inp.value, mode) : C.vatSingle(inp.value, mode);
        if (!r.ok) { setMsgs(tool, r.errors, []); return; }
        setMsgs(tool, [], []);
        renderSimple(r, isAllow ? ["折讓未稅金額", "折讓稅額 5%", "折讓含稅金額"] : ["未稅金額", "營業稅 5%", "含稅金額"]);
        var how = r.mode === "taxed"
          ? (r.taxFirst
            ? "含稅 " + C.vatFmt(r.input) + "（含稅金額含小數，稅額四捨五入到整數元）→ 稅額 = 四捨五入(" + C.vatFmt(r.input) + " × 0.05 ÷ 1.05) = " + C.vatFmt(r.tax) + "；未稅 = 含稅 − 稅額 = " + C.vatFmt(r.untaxed) + "。"
            : "含稅 " + C.vatFmt(r.input) + " → 未稅 = 四捨五入(" + C.vatFmt(r.input) + " ÷ 1.05) = " + C.vatFmt(r.untaxed) + "；稅額 = 含稅 − 未稅 = " + C.vatFmt(r.tax) + "。")
          : "未稅 " + C.vatFmt(r.input) + " → 稅額 = 四捨五入(" + C.vatFmt(r.input) + " × 0.05) = " + C.vatFmt(r.tax) + "；含稅 = 未稅 ＋ 稅額 = " + C.vatFmt(r.taxed) + "。";
        verdict(tool, "ok", isAllow ? "折讓試算完成。" : "換算完成。");
        notes(tool, [how]);
        showResult(tool, true); return;
      }
      var rows = readRows();
      var any = rows.some(function (x) { return x.name.trim() || x.qty.trim() || x.price.trim(); });
      if (!any) { showResult(tool, false); return; }
      var orderMode = radio("vat-order-mode", "untaxed");
      var o = C.vatOrder(rows, { mode: orderMode, discount: $("#vat-discount").value, discountBasis: orderMode, remainderTo: $("#vat-remainder").value });
      if (!o.ok) { setMsgs(tool, o.errors, o.warnings); return; }
      setMsgs(tool, [], o.warnings);
      tool.lastOrder = o;
      renderSimple({ untaxed: o.sum.untaxed, tax: o.sum.tax, taxed: o.sum.taxed }, ["未稅合計", "稅額合計", "含稅合計"]);
      showPanels("order");
      var tb = $("[data-vat-out-rows]", root), tf = $("[data-vat-out-foot]", root);
      clear(tb); clear(tf);
      var basisLabel = o.discountBasis === "taxed" ? "含稅" : "未稅";
      var heads = $$("[data-vat-result] thead th", root);
      if (heads.length >= 5) {
        heads[2].textContent = "金額（" + basisLabel + "基準）";
        heads[3].textContent = "分攤折扣（" + basisLabel + "基準）";
        heads[4].textContent = "折扣後（" + basisLabel + "基準）";
      }
      o.items.forEach(function (it) {
        var tr = el("tr", it.remainderTarget ? "is-hl" : "");
        cell(tr, String(it.index)); cell(tr, (it.name || "（未填品名）") + (it.basis === "taxed" ? "（含稅）" : "（未稅）"));
        cell(tr, C.vatFmt(it.grossBasis)); cell(tr, C.vatFmt(it.discountShareBasis) + (it.remainderTarget ? "（含尾差）" : ""));
        cell(tr, C.vatFmt(it.netBasis)); cell(tr, C.vatFmt(it.untaxed)); cell(tr, C.vatFmt(it.tax)); cell(tr, C.vatFmt(it.taxed));
        tb.appendChild(tr);
      });
      var s = o.sum, tr2 = el("tr");
      cell(tr2, "", "th"); cell(tr2, "逐筆四捨五入加總", "th");
      [s.gross, s.discount, s.net, s.untaxed, s.tax, s.taxed].forEach(function (x) { cell(tr2, C.vatFmt(x)); });
      tf.appendChild(tr2);
      var cb = $("[data-vat-cmp-rows]", root); clear(cb);
      var ra = el("tr"); cell(ra, "逐筆四捨五入後加總"); cell(ra, C.vatFmt(s.untaxed)); cell(ra, C.vatFmt(s.tax)); cell(ra, C.vatFmt(s.taxed)); cb.appendChild(ra);
      var rb = el("tr"); cell(rb, "由含稅總額回推"); cell(rb, C.vatFmt(o.back.untaxed)); cell(rb, C.vatFmt(o.back.tax)); cell(rb, C.vatFmt(s.taxed)); cb.appendChild(rb);
      var rc = el("tr"); cell(rc, "由未稅總額推算"); cell(rc, C.vatFmt(s.untaxed)); cell(rc, C.vatFmt(o.byUntaxed.tax)); cell(rc, C.vatFmt(o.byUntaxed.taxed)); cb.appendChild(rc);
      var dv = $("[data-vat-diff]", root);
      if (o.hasDiff) {
        dv.className = "tk-verdict is-warn";
        dv.textContent = "⚠ 有尾差：逐筆四捨五入加總與總額回推不一致（未稅差 " + C.vatFmt(o.diff.untaxed) + " 元、稅額差 " + C.vatFmt(o.diff.tax) +
          " 元、由未稅總額推算的含稅差 " + C.vatFmt(o.diff.taxedFromUntaxed) + " 元）。請確認你的系統是逐筆計算還是以總額計算。";
      } else {
        dv.className = "tk-verdict is-ok";
        dv.textContent = "逐筆四捨五入加總與總額回推一致，沒有尾差。";
      }
      var rem = $("[data-vat-rem]", root);
      rem.textContent = o.discount
        ? "整單折扣 " + C.vatFmt(o.discount) + " 元（" + (o.discountBasis === "taxed" ? "含稅" : "未稅") + "基準）已依各品項金額比例分攤" +
          (o.remainder ? (o.remainderRedistributed ? "；分攤尾差 " + C.vatFmt(o.remainder) + " 元因部分品項可分攤金額不足，已改分到仍可分攤的品項（已標示）。" : "；分攤尾差 " + C.vatFmt(o.remainder) + " 元歸第 " + o.remainderIndex + " 列（" + (o.remainderTo === "largest" ? "金額最大的品項" : "最後一筆品項") + "，已標示）。") : "，沒有分攤尾差。")
        : "";
      verdict(tool, o.hasDiff ? "warn" : "ok", "共 " + o.items.length + " 筆品項。折扣後未稅合計 " + C.vatFmt(s.untaxed) + " 元、稅額合計 " + C.vatFmt(s.tax) + " 元、含稅合計 " + C.vatFmt(s.taxed) + " 元。" + (o.hasDiff ? "注意：有尾差，詳見下方比較。" : ""));
      showResult(tool, true);
    }
    ["#vat-amount", "#vat-allow", "#vat-discount"].forEach(function (s) { $(s, root).addEventListener("input", function () { run(true); }); });
    $$("input[name=vat-single-mode], input[name=vat-allow-mode], input[name=vat-order-mode]", root).forEach(function (r) { r.addEventListener("change", function () { run(true); }); });
    $("#vat-remainder", root).addEventListener("change", function () { run(true); });
    $("[data-vat-add]", root).addEventListener("click", function () { addRow(); var last = rowsBox.lastChild; if (last) $("[data-f=name]", last).focus(); });
    $$("[data-single-sample]", root).forEach(function (b) {
      b.addEventListener("click", function () {
        var p = b.getAttribute("data-single-sample").split(":");
        setRadio("vat-single-mode", p[0]); $("#vat-amount").value = p[1]; tool.mode = "single"; setMode("single");
      });
    });
    $$("[data-allow-sample]", root).forEach(function (b) {
      b.addEventListener("click", function () {
        var p = b.getAttribute("data-allow-sample").split(":");
        setRadio("vat-allow-mode", p[0]); $("#vat-allow").value = p[1]; setMode("allow");
      });
    });
    $$("[data-order-sample]", root).forEach(function (b) {
      b.addEventListener("click", function () {
        var ex = VAT_ORDER_EX[b.getAttribute("data-order-sample")] || VAT_ORDER_EX.basic;
        setRadio("vat-order-mode", ex.mode); $("#vat-discount").value = ex.discount; $("#vat-remainder").value = "last";
        setRows(ex.rows); setMode("order");
      });
    });
    $("[data-csv]", root).addEventListener("click", function () {
      if (!tool.lastOrder) return;
      var blob = new Blob([C.vatOrderCsv(tool.lastOrder)], { type: "text/csv;charset=utf-8" });
      var url = URL.createObjectURL(blob), a = el("a");
      a.href = url; a.download = "taiwan-vat-calculator.csv";
      document.body.appendChild(a); a.click(); document.body.removeChild(a);
      setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    });
    $("[data-reset]", root).addEventListener("click", function () {
      resetAll(tool);
      setRadio("vat-single-mode", "untaxed"); setRadio("vat-allow-mode", "taxed"); setRadio("vat-order-mode", "untaxed");
      $("#vat-remainder").value = "last";
      setRows([]); setMode("single"); $("#vat-amount").focus();
    });
    $("[data-run]", root).addEventListener("click", function () { run(false); });
    tool.run = function () { run(false); };
    tool.resetExtra = function () { tool.lastOrder = null; };
    setupJump(tool);
    setRows([]);
    return tool;
  }

  /* ---------- 啟動與生命週期 ---------- */
  var tools = [];
  var INIT = {
    cmv: initCmv, aes: initAes, tradeinfo: initTradeInfo, tradesha: initTradeSha,
    invreq: initInvReq, webhook: initWebhook,
    errcodes: initErrcodes, jsonfmt: initJsonfmt, urlcodec: initUrlcodec,
    invpayload: initInvPayload,
    taxid: initTaxId, newebmpg: initNewebMpg,
    ecinv: initEcInv, vat: initVat
  };
  var NEEDS_CRYPTO = { aes: 1, tradeinfo: 1, tradesha: 1, invreq: 1, webhook: 1, newebmpg: 1, ecinv: 1 };
  $$("[data-tool]").forEach(function (root) {
    var kind = root.getAttribute("data-tool");
    var fn = INIT[kind];
    if (!fn) return;
    var t = fn(root);
    if (!t) return;
    tools.push(t);
    if (!C.hasWebCrypto()) {
      if (kind === "cmv") {
        var ncCmv = $("[data-nocrypto]", root);
        if (ncCmv) ncCmv.hidden = false;
      } else if (NEEDS_CRYPTO[kind]) {
        var nc = $("[data-nocrypto]", root);
        if (nc) nc.hidden = false;
        $$("[data-run], [data-example]", root).forEach(function (b) { b.disabled = true; });
      }
    }
    root.addEventListener("keydown", function (e) { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); t.run(); } });
    resetAll(t);
  });
  var hub = $("[data-tools-hub]");
  if (hub) initToolsHub(hub);
  function wipe() { tools.forEach(resetAll); }
  window.addEventListener("pagehide", wipe);
  window.addEventListener("pageshow", function (e) { if (e.persisted) wipe(); });
  window.ToolUI = { wipe: wipe };
})();
