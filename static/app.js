/* 台灣發票金流串接筆記：前端互動（無相依套件） */
(function () {
  "use strict";
  var d = document, root = d.documentElement;
  root.classList.add("js");
  var isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  function $(s, c) { return (c || d).querySelector(s); }
  function $$(s, c) { return Array.prototype.slice.call((c || d).querySelectorAll(s)); }
  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]; }); }
  var ICON_CHECK = '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>';

  function toast(msg) {
    var t = d.createElement("div");
    t.className = "toast"; t.setAttribute("role", "status");
    t.innerHTML = ICON_CHECK + esc(msg);
    d.body.appendChild(t);
    setTimeout(function () { t.remove(); }, 1800);
  }

  /* ---------- 深淺色模式 ---------- */
  function setTheme(t) {
    root.setAttribute("data-theme", t);
    try { localStorage.setItem("theme", t); } catch (e) {}
    $$("[data-theme-toggle]").forEach(function (b) {
      b.setAttribute("aria-label", t === "dark" ? "切換淺色模式" : "切換深色模式");
      b.setAttribute("aria-pressed", t === "dark" ? "true" : "false");
    });
  }
  setTheme(root.getAttribute("data-theme") === "dark" ? "dark" : "light");
  try { localStorage.removeItem("theme-unset"); } catch (e) {}
  $$("[data-theme-toggle]").forEach(function (b) {
    b.addEventListener("click", function () { setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark"); });
  });

  /* ---------- Header：捲動狀態、行動選單 ---------- */
  var hdr = $("[data-hdr]");
  function onScroll() { if (hdr) hdr.classList.toggle("is-scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
  var mbtn = $("[data-menu-toggle]"), mnav = $("#mnav");
  function menuIsOpen() { return !!(mbtn && mbtn.getAttribute("aria-expanded") === "true"); }
  function menuFocusables() {
    var items = [];
    if (mbtn) items.push(mbtn);
    if (mnav) $$("a, button", mnav).forEach(function (el) { if (!el.disabled) items.push(el); });
    return items;
  }
  function setMenuBackground(open) {
    ["main", ".ftr", ".skip"].forEach(function (sel) {
      var el = typeof sel === "string" && sel.charAt(0) === "." ? $(sel) : $(sel === "main" ? "#main" : sel);
      if (!el) return;
      if (open) { el.setAttribute("inert", ""); el.setAttribute("aria-hidden", "true"); }
      else { el.removeAttribute("inert"); el.removeAttribute("aria-hidden"); }
    });
    $$(".hdr .brand, .hdr .nav, .hdr [data-tmf-member-slot], .hdr .search-btn, .hdr [data-theme-toggle], .hdr .hdr-cta").forEach(function (el) {
      if (open) { el.setAttribute("inert", ""); }
      else { el.removeAttribute("inert"); }
    });
  }
  function closeMenu() {
    if (mbtn && mnav) {
      mbtn.setAttribute("aria-expanded", "false");
      mbtn.setAttribute("aria-label", "開啟選單");
      mnav.hidden = true;
      setMenuBackground(false);
    }
  }
  if (mbtn && mnav) {
    mbtn.addEventListener("click", function () {
      var open = mbtn.getAttribute("aria-expanded") !== "true";
      mbtn.setAttribute("aria-expanded", open ? "true" : "false");
      mbtn.setAttribute("aria-label", open ? "關閉選單" : "開啟選單");
      mnav.hidden = !open;
      setMenuBackground(open);
      if (open) { var f = $("a", mnav); if (f) f.focus(); }
    });
    d.addEventListener("keydown", function (e) {
      if (!menuIsOpen() || e.key !== "Tab") return;
      if (sd && !sd.hidden) return;
      var f = menuFocusables();
      if (!f.length) return;
      var i = f.indexOf(d.activeElement);
      if (e.shiftKey && (i <= 0)) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && (i === f.length - 1 || i < 0)) { e.preventDefault(); f[0].focus(); }
    });
    window.addEventListener("resize", function () {
      var layoutW = document.body.clientWidth || window.innerWidth;
      if (layoutW > 1100) closeMenu();
    });
  }
  $$("[data-kbd]").forEach(function (k) { k.textContent = isMac ? "⌘ K" : "Ctrl K"; });

  /* ---------- 全站搜尋（Ctrl/Cmd + K）：文章、章節、分類分組顯示 ---------- */
  var sd = $("#search"), q = $("#sd-q"), list = $("#sd-list"), sdClear = $("[data-search-clear]"), index = null, sel = 0, lastFocus = null, results = [], expanded = {};
  var SEC_SHOW = 3;
  function loadIndex() {
    if (index) return Promise.resolve(index);
    return fetch("/assets/search.json", { credentials: "same-origin" }).then(function (r) { return r.json(); }).then(function (j) { index = j; return j; });
  }
  function hl(text, terms) {
    var out = esc(text);
    terms.forEach(function (t) {
      if (!t) return;
      var re = new RegExp("(" + esc(t).replace(/[.*+?^$(){}|[\]\\]/g, "\\$&") + ")", "gi");
      out = out.replace(re, "<mark>$1</mark>");
    });
    return out;
  }
  function snippet(body, term) {
    var i = body.toLowerCase().indexOf(term.toLowerCase());
    if (i < 0) return "";
    var s = Math.max(0, i - 28);
    return (s > 0 ? "…" : "") + body.slice(s, i + 70) + "…";
  }
  function has(s, t) { return String(s || "").toLowerCase().indexOf(t) >= 0; }
  // 排序層級：1 精確標題 > 2 API 名稱與技術關鍵字 > 3 章節 > 4 一般正文
  var TECH = /^[a-z0-9_./|-]{3,}$/;
  function search(raw) {
    var phrase = raw.trim().toLowerCase(), terms = phrase.split(/\s+/).filter(Boolean);
    if (!index) return [];
    // 文章無 x；主題 x=topic；開發者工具 x=tool（不可與文章共用 a.h 章節邏輯）
    var arts = index.filter(function (a) { return !a.x; });
    var topics = index.filter(function (a) { return a.x === "topic"; });
    var tools = index.filter(function (a) { return a.x === "tool"; });
    if (!terms.length) {
      return arts.map(function (a) { return { a: a, href: a.u, title: a.t, cat: a.c, text: a.d, secs: [], tier: 0, score: 0 }; })
        .concat(tools.map(function (t) { return { tool: true, href: t.u, title: t.t, cat: t.c, text: t.d, secs: [], tier: 0, score: 0 }; }));
    }
    var out = [];
    arts.forEach(function (a) {
      var heads = a.h || [];
      var secHit = function (t) { return heads.some(function (h) { return has(h[0], t); }); };
      if (!terms.every(function (t) { return has(a.t, t) || has(a.d, t) || has(a.k, t) || has(a.b, t) || secHit(t); })) return;
      var tier = 4;
      if (has(a.t, phrase)) tier = 1;
      else if (terms.every(function (t) { return has(a.k, t) || (TECH.test(t) && (has(a.b, t) || secHit(t) || has(a.d, t))); })) tier = 2;
      else if (terms.some(secHit)) tier = 3;
      var score = 0;
      terms.forEach(function (t) { if (has(a.t, t)) score += 10; if (has(a.k, t)) score += 5; if (has(a.d, t)) score += 3; if (secHit(t)) score += 2; });
      var secs = [];
      heads.forEach(function (h) {
        var n = terms.filter(function (t) { return has(h[0], t); }).length;
        if (n) secs.push({ href: a.u + "#" + h[1], title: h[0], score: n * 10 + (h[0].toLowerCase() === phrase ? 50 : 0) + (has(h[0], phrase) ? 5 : 0) });
      });
      secs.sort(function (x, y) { return y.score - x.score; });
      var t0 = terms[0];
      var txt = has(a.t, t0) || has(a.d, t0) ? a.d : (snippet(a.b, t0) || a.d);
      out.push({ href: a.u, title: a.t, cat: a.c, text: txt, secs: secs, tier: tier, score: score });
    });
    tools.forEach(function (t) {
      if (!terms.every(function (term) { return has(t.t, term) || has(t.d, term) || has(t.k, term) || has(t.b, term); })) return;
      var tier = has(t.t, phrase) ? 1 : 2;
      var score = 0;
      terms.forEach(function (term) { if (has(t.t, term)) score += 10; if (has(t.k, term)) score += 5; if (has(t.d, term)) score += 3; });
      out.push({ tool: true, href: t.u, title: t.t, cat: t.c || "開發者工具", text: t.d, secs: [], tier: tier, score: score });
    });
    out.sort(function (x, y) { return x.tier - y.tier || y.score - x.score; });
    topics.forEach(function (c) {
      if (terms.every(function (t) { return has(c.t, t) || has(c.n, t) || has(c.d, t) || has(c.k, t); })) out.push({ topic: true, href: c.u, title: c.t, cat: c.c, text: c.d });
    });
    return out;
  }
  var TIER_LABEL = { 1: "標題符合", 2: "API／關鍵字", 3: "章節符合", 4: "內文符合" };
  var flat = [];
  function summarizeQuery(raw) {
    var s = String(raw == null ? "" : raw);
    return s.length > 48 ? s.slice(0, 48) + "…" : s;
  }
  function render() {
    var raw = q.value; var terms = raw.trim().split(/\s+/).filter(Boolean);
    if (sdClear) sdClear.hidden = !raw;
    results = search(raw); sel = 0; flat = [];
    if (!results.length) { list.innerHTML = '<li class="sd-empty" role="presentation">找不到「' + esc(summarizeQuery(raw)) + '」相關的內容，換個關鍵字試試。</li>'; q.removeAttribute("aria-activedescendant"); return; }
    var html = [], arts = results.filter(function (r) { return !r.topic && !r.tool; });
    var toolHits = results.filter(function (r) { return r.tool; });
    var cats = results.filter(function (r) { return r.topic; });
    function opt(kind, r, inner, extra) {
      var i = flat.length; flat.push({ kind: kind, r: r });
      return '<li class="sd-item sd-' + kind + '" role="option" id="sd-o' + i + '" aria-selected="false"' + (extra || "") + ">" + inner + "</li>";
    }
    if (arts.length) {
      html.push('<li class="sd-group" role="presentation">文章<span>' + arts.length + "</span></li>");
      arts.forEach(function (r, ai) {
        html.push(opt("art", r, '<a href="' + esc(r.href) + '" tabindex="-1"><span class="sd-cat">' + esc(r.cat || "") + (r.tier ? '<span class="sd-tier">' + TIER_LABEL[r.tier] + "</span>" : "") +
          '</span><span class="sd-t">' + hl(r.title, terms) + "</span>" + (r.text ? '<span class="sd-x">' + hl(r.text, terms) + "</span>" : "") + "</a>"));
        if (r.secs && r.secs.length) {
          var key = r.href, lim = expanded[key] ? r.secs.length : SEC_SHOW;
          r.secs.slice(0, lim).forEach(function (s) {
            html.push(opt("sec", s, '<a href="' + esc(s.href) + '" tabindex="-1"><span class="sd-sec-ic" aria-hidden="true">#</span><span class="sd-t">' + hl(s.title, terms) + '</span><span class="sr-only">（' + esc(r.title) + " 的章節）</span></a>"));
          });
          if (r.secs.length > SEC_SHOW && !expanded[key]) html.push(opt("more", { key: key }, '<button type="button" tabindex="-1" data-sd-more="' + esc(key) + '">再顯示 ' + (r.secs.length - SEC_SHOW) + " 個相關章節</button>"));
        }
      });
    }
    if (toolHits.length) {
      html.push('<li class="sd-group" role="presentation">開發者工具<span>' + toolHits.length + "</span></li>");
      toolHits.forEach(function (r) {
        html.push(opt("art", r, '<a href="' + esc(r.href) + '" tabindex="-1"><span class="sd-cat">' + esc(r.cat || "開發者工具") +
          '</span><span class="sd-t">' + hl(r.title, terms) + "</span>" + (r.text ? '<span class="sd-x">' + hl(r.text, terms) + "</span>" : "") + "</a>"));
      });
    }
    if (cats.length) {
      html.push('<li class="sd-group" role="presentation">分類<span>' + cats.length + "</span></li>");
      cats.forEach(function (r) { html.push(opt("cat", r, '<a href="' + esc(r.href) + '" tabindex="-1"><span class="sd-cat">分類 · ' + esc(r.cat) + '</span><span class="sd-t">' + hl(r.title, terms) + '</span><span class="sd-x">' + hl(r.text, terms) + "</span></a>")); });
    }
    list.innerHTML = html.join("");
    setSel(0);
  }
  function setSel(i) {
    var items = $$(".sd-item", list); if (!items.length) return;
    if (items[sel]) items[sel].setAttribute("aria-selected", "false");
    sel = (i + items.length) % items.length;
    items[sel].setAttribute("aria-selected", "true");
    q.setAttribute("aria-activedescendant", items[sel].id);
    items[sel].scrollIntoView({ block: "nearest" });
  }
  function move(n) { setSel(sel + n); }
  function expandMore(key) { expanded[key] = true; var keepSel = sel; render(); setSel(keepSel); }
  function activate(i) {
    var f = flat[i]; if (!f) return;
    if (f.kind === "more") { expandMore(f.r.key); return; }
    go(f.r.href);
  }
  function go(href) {
    var u = new URL(href, location.href);
    closeSearch(true);
    if (u.pathname === location.pathname && u.hash) {
      location.hash = u.hash;
      var t = d.getElementById(decodeURIComponent(u.hash.slice(1))); if (t) t.scrollIntoView();
    } else location.href = href;
  }
  function openSearch(prefill) {
    if (!sd) return;
    if (menuIsOpen()) { closeMenu(); lastFocus = mbtn; }
    else lastFocus = d.activeElement;
    sd.hidden = false; d.body.style.overflow = "hidden"; expanded = {};
    if (typeof prefill === "string") q.value = prefill;
    q.focus(); q.select();
    if (sdClear) sdClear.hidden = !q.value;
    loadIndex().then(render).catch(function () { list.innerHTML = '<li class="sd-empty">搜尋索引載入失敗，請重新整理頁面。</li>'; });
  }
  function closeSearch(navigating) {
    if (!sd || sd.hidden) return; sd.hidden = true; d.body.style.overflow = "";
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }
  $$("[data-search-open]").forEach(function (b) {
    b.addEventListener("click", function () { var kq = $("#kb-q"); openSearch(kq && b.closest(".kb-search") ? kq.value : undefined); });
  });
  $$("[data-search-close]").forEach(function (b) { b.addEventListener("click", function () { closeSearch(); }); });
  if (sdClear) sdClear.addEventListener("click", function () { q.value = ""; expanded = {}; render(); q.focus(); });
  if (list) list.addEventListener("click", function (e) {
    var m = e.target.closest("[data-sd-more]"); if (m) { e.preventDefault(); expandMore(m.getAttribute("data-sd-more")); q.focus(); return; }
    var a = e.target.closest("a"); if (a && list.contains(a)) { e.preventDefault(); go(a.getAttribute("href")); }
  });
  if (q) {
    q.addEventListener("input", function () { expanded = {}; if (index) render(); });
    q.addEventListener("keydown", function (e) {
      if (e.isComposing || e.keyCode === 229) return;
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter") { if (flat[sel]) { e.preventDefault(); activate(sel); } }
    });
  }
  // 焦點限制在搜尋對話框內（Tab 在輸入框、清除、關閉之間循環）
  if (sd) sd.addEventListener("keydown", function (e) {
    if (e.key !== "Tab") return;
    var f = $$("input, button:not([hidden]):not([tabindex='-1'])", $(".sd-panel", sd)).filter(function (x) { return x.offsetParent !== null; });
    if (!f.length) return;
    var i = f.indexOf(d.activeElement);
    if (e.shiftKey && (i <= 0)) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && (i === f.length - 1 || i < 0)) { e.preventDefault(); f[0].focus(); }
  });
  d.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) { e.preventDefault(); if (sd && sd.hidden) openSearch(); else closeSearch(); }
    else if (e.key === "/" && sd && sd.hidden && !/INPUT|TEXTAREA|SELECT/.test((d.activeElement || {}).tagName || "")) { e.preventDefault(); openSearch(); }
    else if (e.key === "Escape") { if (sd && !sd.hidden) { closeSearch(); return; } closeDrawers(); if (mbtn && mbtn.getAttribute("aria-expanded") === "true") { closeMenu(); mbtn.focus(); } }
  });

  /* ---------- 程式碼區塊：複製、行號、Tabs ---------- */
  $$(".code").forEach(function (c) {
    var copy = $("[data-copy]", c), ln = $("[data-ln]", c), code = $("code", c);
    if (copy) copy.addEventListener("click", function () {
      var text = code.textContent;
      var done = function () {
        copy.classList.add("is-done"); var t = $(".code-copy-t", copy); if (t) t.textContent = "已複製";
        toast("已複製到剪貼簿");
        setTimeout(function () { copy.classList.remove("is-done"); if (t) t.textContent = "複製"; }, 1600);
      };
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
      function fallback() {
        var ta = d.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
        d.body.appendChild(ta); ta.select(); try { d.execCommand("copy"); done(); } catch (e) {} ta.remove();
      }
    });
    if (ln) ln.addEventListener("click", function () {
      var on = !c.classList.contains("show-ln"); c.classList.toggle("show-ln", on); ln.setAttribute("aria-pressed", on ? "true" : "false");
    });
  });
  $$(".code-tabs").forEach(function (g) {
    var tabs = $$("[role=tab]", g), panes = $$("[role=tabpanel]", g);
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () {
        tabs.forEach(function (x, j) { x.setAttribute("aria-selected", i === j ? "true" : "false"); x.tabIndex = i === j ? 0 : -1; panes[j].hidden = i !== j; });
      });
      t.tabIndex = i === 0 ? 0 : -1;
      t.addEventListener("keydown", function (e) {
        var k = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0; if (!k) return;
        e.preventDefault(); var n = tabs[(i + k + tabs.length) % tabs.length]; n.click(); n.focus();
      });
    });
  });

  /* ---------- 左側導覽：展開收合 ---------- */
  $$(".sn-toggle").forEach(function (b) {
    b.addEventListener("click", function () {
      var open = b.getAttribute("aria-expanded") !== "true"; b.setAttribute("aria-expanded", open ? "true" : "false");
      var ul = b.nextElementSibling; if (ul) ul.hidden = !open;
    });
  });

  /* ---------- 行動版抽屜（文章導覽／本頁目錄） ---------- */
  var backdrop = $(".drawer-backdrop");
  function closeDrawers() {
    $$(".drawer.is-open").forEach(function (x) { x.classList.remove("is-open"); });
    $$("[data-drawer]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); });
    if (backdrop) backdrop.hidden = true;
  }
  $$("[data-drawer]").forEach(function (b) {
    b.addEventListener("click", function () {
      var el = d.getElementById(b.getAttribute("data-drawer")); if (!el) return;
      var open = !el.classList.contains("is-open"); closeDrawers();
      if (open) {
        el.classList.add("is-open"); b.setAttribute("aria-expanded", "true");
        if (backdrop && window.innerWidth < 900) backdrop.hidden = false;
        var f = $("a[aria-current], a.is-active, a", el); if (f) f.focus({ preventScroll: false });
      }
    });
  });
  $$("[data-drawer-close]").forEach(function (b) { b.addEventListener("click", closeDrawers); });
  $$(".drawer a").forEach(function (a) { a.addEventListener("click", function () { if (window.innerWidth < 1280) closeDrawers(); }); });

  /* ---------- 文章目錄 Scroll Spy ---------- */
  var tocLinks = $$("[data-toc]");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var heads = tocLinks.map(function (a) { return d.getElementById(a.getAttribute("data-toc")); }).filter(Boolean);
    var active = null;
    var setActive = function (id) {
      if (id === active) return; active = id;
      tocLinks.forEach(function (a) { var on = a.getAttribute("data-toc") === id; a.classList.toggle("is-active", on); if (on) a.setAttribute("aria-current", "location"); else a.removeAttribute("aria-current"); });
      var cur = $('.doc-toc [data-toc="' + id + '"]'); var box = $(".doc-toc");
      if (cur && box && box.scrollHeight > box.clientHeight) {
        var r = cur.getBoundingClientRect(), br = box.getBoundingClientRect();
        if (r.top < br.top + 40 || r.bottom > br.bottom - 40) box.scrollTop += r.top - br.top - box.clientHeight / 2;
      }
    };
    var spy = function () {
      var off = (hdr ? hdr.offsetHeight : 64) + 40, cur = heads[0];
      for (var i = 0; i < heads.length; i++) { if (heads[i].getBoundingClientRect().top - off <= 0) cur = heads[i]; else break; }
      if (cur) setActive(cur.id);
    };
    var ticking = false;
    window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(function () { spy(); ticking = false; }); } }, { passive: true });
    spy();
  }

  /* ---------- 文章列表：搜尋、篩選、排序、檢視模式、分類情境 ---------- */
  var grid = $(".kb-grid");
  if (grid && $("#kb-q")) {
    var cards = $$(".acard", grid), kq = $("#kb-q"), sortSel = $("#kb-sort"), more = $("#kb-more"), countEl = $(".kb-count"),
      empty = $(".kb-empty"), feat = $("[data-featured]"), clearBtns = $$("[data-filter-clear]"), PAGE = 8, shown = PAGE;
    var featLi = feat ? $(".acard", feat) : null, featHref = featLi ? $("a", featLi).getAttribute("href") : null;
    var state = { topic: "", provider: "", lang: "" };
    var CTX = {}; try { CTX = JSON.parse(($("#kb-ctx-data") || {}).textContent || "{}"); } catch (e) {}
    var params = new URLSearchParams(location.search);
    var topic = params.get("topic");
    if (topic && Object.prototype.hasOwnProperty.call(CTX, topic)) state.topic = topic;
    ["provider", "lang"].forEach(function (k) {
      var v = params.get(k);
      if (!v) return;
      var allowed = $$('.fchip[data-filter="' + k + '"]').some(function (b) { return b.getAttribute("data-value") === v; });
      if (allowed) state[k] = v;
    });
    if (params.get("q")) kq.value = params.get("q");
    if (params.get("sort") === "date") sortSel.value = "date";
    var h1 = $("#kb-h1"), lead = $("#kb-lead"), stats = $("#kb-stats"), back = $("[data-kb-back]"), kbpBody = $("#kbp-body"), kbpH = $("#kbp-h"), kbpEy = $("#kbp-eyebrow"), kbpAll = $("[data-kbp-all]");
    var defaultPath = kbpBody ? kbpBody.innerHTML : "", baseTitle = d.title, curCtx = null;
    function setCtx(tid) {
      var c = tid && CTX[tid] ? CTX[tid] : null, key = c ? tid : "";
      if (key === curCtx) return; curCtx = key;
      h1.textContent = c ? c.title : h1.getAttribute("data-default");
      lead.textContent = c ? c.desc : lead.getAttribute("data-default");
      stats.textContent = c ? (c.count ? c.count + " 篇" + c.name + "相關教學 · 依官方文件整理並附參考資料" : c.name + "的教學整理中，目前還沒有文章") : stats.getAttribute("data-default");
      back.hidden = !c;
      d.title = c ? baseTitle.replace(/^教學文章/, c.title) : baseTitle;
      if (kbpBody) {
        var tpl = c ? d.getElementById("kbp-" + tid) : null;
        kbpBody.innerHTML = c ? (tpl ? tpl.innerHTML : "") : defaultPath;
        kbpH.textContent = c ? (tpl ? c.name + "相關的學習步驟" : "從完整學習路徑開始") : kbpH.getAttribute("data-default");
        kbpEy.textContent = c ? "與「" + c.name + "」相關的學習路徑" : kbpEy.getAttribute("data-default");
        kbpAll.hidden = !c;
      }
    }
    function sync() {
      var p = new URLSearchParams();
      ["topic", "provider", "lang"].forEach(function (k) { if (state[k]) p.set(k, state[k]); });
      if (kq.value.trim()) p.set("q", kq.value.trim());
      if (sortSel.value !== "order") p.set("sort", sortSel.value);
      var s = p.toString(); history.replaceState(null, "", location.pathname + (s ? "?" + s : ""));
    }
    function apply(keepShown) {
      var terms = kq.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      var filtering = !!(state.topic || state.provider || state.lang || terms.length);
      $$(".fchip").forEach(function (b) { b.setAttribute("aria-pressed", state[b.getAttribute("data-filter")] === b.getAttribute("data-value") ? "true" : "false"); });
      clearBtns.forEach(function (b) { if (b.closest(".kb-fhd")) b.hidden = !filtering; });
      var nActive = ["lang"].filter(function (k) { return state[k]; }).length, nEl = $("[data-filter-n]");
      var provOnPage = $(".kb-prov") || window.matchMedia("(min-width:1101px)").matches;
      if (state.provider && !provOnPage) nActive += 1;
      if (nEl) nEl.textContent = nActive ? String(nActive) : "";
      var key = sortSel.value;
      cards.sort(function (a, b) {
        return key === "date" ? (b.getAttribute("data-date").localeCompare(a.getAttribute("data-date")) || (+a.getAttribute("data-order") - +b.getAttribute("data-order")))
          : (+a.getAttribute("data-order") - +b.getAttribute("data-order"));
      }).forEach(function (c) { grid.appendChild(c); });
      var match = cards.filter(function (c) {
        if (state.topic && (" " + c.getAttribute("data-topics") + " ").indexOf(" " + state.topic + " ") < 0) return false;
        if (state.provider && (" " + c.getAttribute("data-providers") + " ").indexOf(" " + state.provider + " ") < 0) return false;
        if (state.lang && (" " + c.getAttribute("data-langs") + " ").indexOf(" " + state.lang + " ") < 0) return false;
        var t = c.getAttribute("data-text"); return terms.every(function (x) { return t.indexOf(x) >= 0; });
      });
      // 精選文章：未篩選時獨立顯示一次，不重複出現在一般列表；篩選時併入結果列表
      if (feat) feat.hidden = filtering;
      var list2 = filtering ? match : match.filter(function (c) { return $("a", c).getAttribute("href") !== featHref; });
      if (!keepShown) shown = PAGE;
      cards.forEach(function (c) { c.hidden = true; });
      list2.slice(0, shown).forEach(function (c) { c.hidden = false; });
      more.hidden = list2.length <= shown;
      if (!more.hidden) more.textContent = "載入更多（還有 " + (list2.length - shown) + " 篇）";
      countEl.textContent = filtering ? "找到 " + match.length + " 篇" : "共 " + cards.length + " 篇";
      if (!filtering && !feat) countEl.textContent = "共 " + cards.length + " 篇";
      empty.hidden = match.length > 0;
      var em = $("[data-empty-msg]", empty);
      if (em) em.textContent = state.topic && CTX[state.topic] && !CTX[state.topic].count && !terms.length && !state.provider && !state.lang
        ? CTX[state.topic].name + "的教學還在整理中，目前沒有文章。可以先看其他教學，或參考串接服務。" : "沒有符合條件的文章。";
      setCtx(state.topic);
      sync();
    }
    $$(".fchip").forEach(function (b) {
      b.addEventListener("click", function () {
        var k = b.getAttribute("data-filter"), v = b.getAttribute("data-value");
        state[k] = state[k] === v ? "" : v; apply();
      });
    });
    clearBtns.forEach(function (b) { b.addEventListener("click", function () { state = { topic: "", provider: "", lang: "" }; kq.value = ""; apply(); kq.focus(); }); });
    if (back) back.addEventListener("click", function (e) { e.preventDefault(); state = { topic: "", provider: "", lang: "" }; kq.value = ""; apply(); h1.focus && h1.setAttribute("tabindex", "-1"); h1.focus(); });
    kq.addEventListener("input", function () { apply(); });
    var ft = $("[data-filter-toggle]"), fbox = $(".kb-filters");
    if (ft && fbox) ft.addEventListener("click", function () { var o = !fbox.classList.contains("is-open"); fbox.classList.toggle("is-open", o); ft.setAttribute("aria-expanded", o ? "true" : "false"); });
    sortSel.addEventListener("change", function () { apply(); });
    more.addEventListener("click", function () { shown += PAGE; apply(true); });
    // 檢視模式：卡片／緊湊列表（記住偏好）
    var vbtns = $$("[data-view]"), results = $(".kb-results");
    function setView(v, save) {
      if (v !== "list") v = "card";
      results.classList.toggle("is-list", v === "list");
      vbtns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-view") === v ? "true" : "false"); });
      if (save) try { localStorage.setItem("kb-view", v); } catch (e) {}
    }
    var savedView = null; try { savedView = localStorage.getItem("kb-view"); } catch (e) {}
    setView(savedView, false);
    vbtns.forEach(function (b) { b.addEventListener("click", function () { setView(b.getAttribute("data-view"), true); }); });
    apply();
  }

  /* ---------- 進場效果（尊重 prefers-reduced-motion） ---------- */
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduce && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -8% 0px" });
    $$(".bt, .ft-big, .ft-row, .lp-step, .process li").forEach(function (el) {
      if (el.getBoundingClientRect().top > window.innerHeight) { el.classList.add("reveal"); io.observe(el); }
    });
  }

  // ---------- Hero：API Integration Flow（依事件順序推進；前置事件未完成時後續節點不會亮起）
  (function () {
    var fig = $("[data-flow]");
    if (!fig) return;
    var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduce) { fig.setAttribute("data-flow-mode", "static"); return; } // 伺服器輸出的就是全部完成的靜態狀態
    var C = function (k, s) { return '<span class="tok-' + k + '">' + s + "</span>"; };
    var STEPS = {
      shop: ["1 / 6", "order.created", C("kw", "POST") + " /your-shop/api/orders\n{ " + C("key", '"items"') + ": " + C("num", "2") + ", " + C("key", '"amount"') + ": " + C("num", "1280") + " }",
        C("num", "201") + " Created\n{ " + C("key", '"order_no"') + ": " + C("str", '"SHOP-0001"') + " }"],
      pay: ["2 / 6", "payment.requested", C("com", "// 示意：建立交易後導向付款頁") + "\n" + C("kw", "POST") + " /your-shop/api/payments\n{ " + C("key", '"order_no"') + ": " + C("str", '"SHOP-0001"') + " }",
        C("num", "302") + " Found\n" + C("com", "→ 金流付款頁（示意）")],
      paid: ["3 / 6", "payment.succeeded", C("com", "// 消費者完成付款，金流端授權成功") + "\n{ " + C("key", '"order_no"') + ": " + C("str", '"SHOP-0001"') + ", " + C("key", '"status"') + ": " + C("str", '"paid"') + " }",
        C("com", "// 等待通知你的伺服器")],
      hook: ["4 / 6", "webhook.received → signature verified", C("kw", "POST") + " /your-shop/webhooks/payment\n" + C("key", "X-Signature") + ": sha256=9f2c…a81e\n{ " + C("key", '"order_no"') + ": " + C("str", '"SHOP-0001"') + ", " + C("key", '"status"') + ": " + C("str", '"paid"') + " }",
        C("num", "200") + " OK\n" + C("com", "// 簽章驗證通過，訂單改為已付款")],
      fan: ["5 / 6", "invoice.issue · shipment.create", C("kw", "POST") + " /your-shop/jobs/invoice\n" + C("kw", "POST") + " /your-shop/jobs/shipment\n{ " + C("key", '"order_no"') + ": " + C("str", '"SHOP-0001"') + " }",
        C("num", "202") + " Accepted\n" + C("com", "// 背景作業處理中")],
      done: ["6 / 6", "invoice.issued · shipment.created", null, null]
    };
    var elStep = $("[data-flow-step]", fig), elEv = $("[data-flow-ev]", fig), elReq = $("[data-flow-req]", fig), elRes = $("[data-flow-res]", fig);
    var finalReq = elReq.innerHTML, finalRes = elRes.innerHTML;
    function step(k) {
      var s = STEPS[k];
      elStep.textContent = "步驟 " + s[0]; elEv.textContent = s[1];
      elReq.innerHTML = s[2] === null ? finalReq : s[2]; elRes.innerHTML = s[3] === null ? finalRes : s[3];
    }
    function setNode(id, st) { $$('[data-node="' + id + '"]', fig).forEach(function (n) { n.setAttribute("data-state", st); }); }
    function setEdge(id, st) { $$('[data-edge="' + id + '"]', fig).forEach(function (n) { n.setAttribute("data-state", st); }); }
    // 粒子：沿著目前可見的 SVG 路徑移動
    var parts = [];
    function emit(id, dur) {
      $$('[data-edge="' + id + '"]', fig).forEach(function (g) {
        var svg = g.ownerSVGElement; if (!svg || !svg.getClientRects().length) return;
        var path = $(".fx-eb", g), layer = $(".fx-pts", svg), len = path.getTotalLength();
        for (var i = 0; i < 3; i++) {
          var halo = d.createElementNS("http://www.w3.org/2000/svg", "circle"), dot = d.createElementNS("http://www.w3.org/2000/svg", "circle");
          halo.setAttribute("r", "6"); halo.setAttribute("class", "fx-pth"); dot.setAttribute("r", "2.4"); dot.setAttribute("class", "fx-pt");
          layer.appendChild(halo); layer.appendChild(dot);
          parts.push({ path: path, len: len, els: [halo, dot], t0: performance.now() + i * 140, dur: dur });
        }
      });
    }
    var raf = 0;
    function tick(now) {
      parts = parts.filter(function (p) {
        var k = (now - p.t0) / p.dur;
        if (k >= 1) { p.els.forEach(function (e) { e.remove(); }); return false; }
        var q = Math.max(0, k), pt = p.path.getPointAtLength(q * p.len), op = k < 0 ? 0 : Math.min(1, Math.min(q * 5, (1 - q) * 5));
        p.els.forEach(function (e) { e.setAttribute("cx", pt.x); e.setAttribute("cy", pt.y); e.style.opacity = op; });
        return true;
      });
      raf = parts.length ? requestAnimationFrame(tick) : 0;
    }
    function particles(id, dur) { emit(id, dur); if (!raf) raf = requestAnimationFrame(tick); }
    var NODES = ["shop", "pay", "paid", "hook", "inv", "log"], EDGES = ["e1", "e2", "e3", "f1", "f2"];
    function reset() {
      fig.classList.add("is-reset");
      NODES.forEach(function (n) { setNode(n, "idle"); }); EDGES.forEach(function (e) { setEdge(e, "idle"); });
      fig.getBoundingClientRect(); fig.classList.remove("is-reset");
    }
    function edge(id, ms) { fig.style.setProperty("--fx-dur", ms + "ms"); setEdge(id, "active"); particles(id, ms); }
    // 時間軸：每一步都在前一步完成之後才發生
    var TL = [
      [0, function () { reset(); }],
      [350, function () { setNode("shop", "active"); step("shop"); }],
      [1200, function () { setNode("shop", "done"); edge("e1", 650); }],
      [1850, function () { setEdge("e1", "done"); setNode("pay", "active"); step("pay"); }],
      [2900, function () { setNode("pay", "done"); edge("e2", 650); }],
      [3550, function () { setEdge("e2", "done"); setNode("paid", "active"); step("paid"); }],
      [4300, function () { setNode("paid", "done"); edge("e3", 800); }],
      [5100, function () { setEdge("e3", "done"); setNode("hook", "active"); step("hook"); }],
      [6200, function () { setNode("hook", "done"); edge("f1", 800); edge("f2", 800); }],
      [7000, function () { setEdge("f1", "done"); setEdge("f2", "done"); setNode("inv", "active"); setNode("log", "active"); step("fan"); }],
      [7900, function () { setNode("inv", "done"); }],
      [8300, function () { setNode("log", "done"); step("done"); }]
    ];
    var CYCLE = 11800, i = 0, timer = 0, running = false, cycleStart = 0;
    function next() {
      if (!running) return;
      TL[i][1]();
      i++;
      var wait = i < TL.length ? TL[i][0] - TL[i - 1][0] : CYCLE - TL[TL.length - 1][0];
      if (i >= TL.length) i = 0;
      timer = setTimeout(next, wait);
    }
    function start() { if (running) return; running = true; i = 0; next(); }
    function stop() {
      running = false; clearTimeout(timer);
      // 停止時回到合理的完整狀態，而不是停在半途
      NODES.forEach(function (n) { setNode(n, "done"); }); EDGES.forEach(function (e) { setEdge(e, "done"); }); step("done");
    }
    fig.setAttribute("data-flow-mode", "animated");
    var visible = true;
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (es) { visible = es[0].isIntersecting; if (visible && !d.hidden) start(); else stop(); }, { threshold: 0.15 }).observe(fig);
    } else start();
    d.addEventListener("visibilitychange", function () { if (d.hidden) stop(); else if (visible) start(); });
  })();

  /* ---------- Phase 4：首頁手機版精簡（流程程式碼展開、學習路徑展開）、Footer 收合 ---------- */
  var mqMobile = window.matchMedia ? matchMedia("(max-width:640px)") : { matches: false, addEventListener: function () {} };
  (function () {
    var fx = $("[data-flow]"), tg = $("[data-fx-code-toggle]");
    if (fx && tg) tg.addEventListener("click", function () {
      var o = tg.getAttribute("aria-expanded") !== "true";
      tg.setAttribute("aria-expanded", o ? "true" : "false"); fx.classList.toggle("code-open", o);
      $("[data-fx-code-label]", tg).textContent = o ? "收合請求／回應範例" : "查看請求／回應範例";
    });
    var lpt = $("[data-lp-toggle]"), lpw = $(".lp-wrap");
    if (lpt && lpw) lpt.addEventListener("click", function () {
      var o = lpt.getAttribute("aria-expanded") !== "true";
      lpt.setAttribute("aria-expanded", o ? "true" : "false"); lpw.classList.toggle("is-expanded", o);
      $("[data-lp-label]", lpt).textContent = o ? "收合學習路徑" : "展開完整學習路徑";
    });
    var ftg = $$(".ftr-tg");
    function setupFooter() {
      ftg.forEach(function (b) {
        var ul = d.getElementById(b.getAttribute("aria-controls")); if (!ul) return;
        if (mqMobile.matches) { b.disabled = false; b.setAttribute("aria-expanded", "false"); ul.hidden = true; }
        else { b.disabled = true; b.setAttribute("aria-expanded", "true"); ul.hidden = false; }
      });
    }
    ftg.forEach(function (b) {
      b.addEventListener("click", function () {
        var ul = d.getElementById(b.getAttribute("aria-controls")); var o = b.getAttribute("aria-expanded") !== "true";
        b.setAttribute("aria-expanded", o ? "true" : "false"); if (ul) ul.hidden = !o;
      });
    });
    setupFooter();
    if (mqMobile.addEventListener) mqMobile.addEventListener("change", setupFooter); else if (mqMobile.addListener) mqMobile.addListener(setupFooter);
  })();

  /* ---------- 服務頁：串接需求產生器（純前端，不送出、不儲存任何資料） ---------- */
  (function () {
    var box = $("[data-inq]"); if (!box) return;
    var out = $("[data-inq-text]", box), warn = $("[data-inq-warn]", box), note = $("#inq-note", box), mail = $("[data-inq-mail]", box), copyBtn = $("[data-inq-copy]", box);
    var mailBase = mail ? mail.getAttribute("href") : "";
    var SECRET = /(hash\s*key|hash\s*iv|api[\s_-]*key|secret|token|password|密碼|金鑰)\s*[:：=]\s*\S{4,}|\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{16,}\b/i;
    function val(name) { var x = $('input[name="' + name + '"]:checked', box); return x ? x.value : ""; }
    function vals(name) { return $$('input[name="' + name + '"]:checked', box).map(function (x) { return x.value; }); }
    function build() {
      var n = (note.value || "").trim(), risky = !!n && SECRET.test(n);
      warn.hidden = !risky;
      var lines = [
        "您好，我想詢問串接服務：",
        "・網站平台：" + (val("platform") || "（尚未選擇）"),
        "・服務需求：" + (vals("need").join("、") || "（尚未選擇）"),
        "・目前進度：" + (val("stage") || "（尚未選擇）"),
        "・補充說明：" + (risky ? "（偵測到疑似金鑰或憑證，已略過，請刪除後重新填寫）" : (n || "無")),
        "",
        "（此內容由「串接需求產生器」產生，不包含任何金鑰或正式環境憑證。）"
      ];
      out.value = lines.join("\n");
      if (mail) mail.setAttribute("href", mailBase + "?subject=" + encodeURIComponent("串接服務詢問") + "&body=" + encodeURIComponent(out.value));
    }
    box.addEventListener("change", build); box.addEventListener("input", build);
    copyBtn.addEventListener("click", function () {
      var text = out.value;
      var done = function () { toast("已複製諮詢內容"); copyBtn.textContent = "已複製"; setTimeout(function () { copyBtn.textContent = "複製諮詢內容"; }, 1600); };
      function fallback() { out.focus(); out.select(); try { d.execCommand("copy"); done(); } catch (e) {} }
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(text).then(done, fallback); else fallback();
    });
    build();
  })();
})();
