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
  function closeMenu() { if (mbtn && mnav) { mbtn.setAttribute("aria-expanded", "false"); mbtn.setAttribute("aria-label", "開啟選單"); mnav.hidden = true; } }
  if (mbtn && mnav) {
    mbtn.addEventListener("click", function () {
      var open = mbtn.getAttribute("aria-expanded") !== "true";
      mbtn.setAttribute("aria-expanded", open ? "true" : "false");
      mbtn.setAttribute("aria-label", open ? "關閉選單" : "開啟選單");
      mnav.hidden = !open;
      if (open) { var f = $("a", mnav); if (f) f.focus(); }
    });
    window.addEventListener("resize", function () { if (window.innerWidth > 1100) closeMenu(); });
  }
  $$("[data-kbd]").forEach(function (k) { k.textContent = isMac ? "⌘ K" : "Ctrl K"; });

  /* ---------- 全站搜尋（Ctrl/Cmd + K） ---------- */
  var sd = $("#search"), q = $("#sd-q"), list = $("#sd-list"), index = null, sel = 0, lastFocus = null, results = [];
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
  function search(raw) {
    var terms = raw.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!index) return [];
    if (!terms.length) return index.map(function (a) { return { a: a, href: a.u, title: a.t, cat: a.c, text: a.d, score: 0 }; });
    var out = [];
    index.forEach(function (a) {
      var hay = [a.t, a.d, a.k, a.b].join(" ").toLowerCase();
      if (!terms.every(function (t) { return hay.indexOf(t) >= 0 || a.h.some(function (h) { return h[0].toLowerCase().indexOf(t) >= 0; }); })) return;
      var score = 0;
      terms.forEach(function (t) {
        if (a.t.toLowerCase().indexOf(t) >= 0) score += 10;
        if (a.k.toLowerCase().indexOf(t) >= 0) score += 5;
        if (a.d.toLowerCase().indexOf(t) >= 0) score += 3;
      });
      var t0 = terms[0];
      var txt = a.t.toLowerCase().indexOf(t0) >= 0 || a.d.toLowerCase().indexOf(t0) >= 0 ? a.d : (snippet(a.b, t0) || a.d);
      out.push({ href: a.u, title: a.t, cat: a.c, text: txt, score: score });
      a.h.forEach(function (h) {
        if (terms.some(function (t) { return h[0].toLowerCase().indexOf(t) >= 0; })) {
          out.push({ href: a.u + "#" + h[1], title: h[0], cat: a.t, text: "", score: score - 1 + 4 });
        }
      });
    });
    out.sort(function (x, y) { return y.score - x.score; });
    return out.slice(0, 20);
  }
  function render() {
    var raw = q.value; var terms = raw.trim().split(/\s+/).filter(Boolean);
    results = search(raw); sel = 0;
    if (!results.length) { list.innerHTML = '<li class="sd-empty">找不到「' + esc(raw) + '」相關的內容，換個關鍵字試試。</li>'; q.removeAttribute("aria-activedescendant"); return; }
    list.innerHTML = results.map(function (r, i) {
      return '<li class="sd-item" role="option" id="sd-o' + i + '" aria-selected="' + (i === 0) + '"><a href="' + esc(r.href) + '" tabindex="-1">' +
        '<span class="sd-cat">' + esc(r.cat || "") + '</span><span class="sd-t">' + hl(r.title, terms) + "</span>" +
        (r.text ? '<span class="sd-x">' + hl(r.text, terms) + "</span>" : "") + "</a></li>";
    }).join("");
    q.setAttribute("aria-activedescendant", "sd-o0");
  }
  function move(n) {
    var items = $$(".sd-item", list); if (!items.length) return;
    items[sel].setAttribute("aria-selected", "false");
    sel = (sel + n + items.length) % items.length;
    items[sel].setAttribute("aria-selected", "true");
    q.setAttribute("aria-activedescendant", items[sel].id);
    items[sel].scrollIntoView({ block: "nearest" });
  }
  function openSearch(prefill) {
    if (!sd) return;
    lastFocus = d.activeElement; sd.hidden = false; d.body.style.overflow = "hidden";
    if (typeof prefill === "string") q.value = prefill;
    q.focus(); q.select();
    loadIndex().then(render).catch(function () { list.innerHTML = '<li class="sd-empty">搜尋索引載入失敗，請重新整理頁面。</li>'; });
  }
  function closeSearch() { if (!sd || sd.hidden) return; sd.hidden = true; d.body.style.overflow = ""; if (lastFocus) lastFocus.focus(); }
  $$("[data-search-open]").forEach(function (b) {
    b.addEventListener("click", function () { var kq = $("#kb-q"); openSearch(kq && b.closest(".kb-search") ? kq.value : undefined); });
  });
  $$("[data-search-close]").forEach(function (b) { b.addEventListener("click", closeSearch); });
  if (q) {
    q.addEventListener("input", function () { if (index) render(); });
    q.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter") { var r = results[sel]; if (r) { e.preventDefault(); location.href = r.href; closeSearch(); } }
      else if (e.key === "Tab") { e.preventDefault(); move(e.shiftKey ? -1 : 1); }
    });
  }
  d.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && (e.key === "k" || e.key === "K")) { e.preventDefault(); if (sd && sd.hidden) openSearch(); else closeSearch(); }
    else if (e.key === "/" && sd && sd.hidden && !/INPUT|TEXTAREA|SELECT/.test((d.activeElement || {}).tagName || "")) { e.preventDefault(); openSearch(); }
    else if (e.key === "Escape") { closeSearch(); closeDrawers(); closeMenu(); }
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
        tabs.forEach(function (x, j) { x.setAttribute("aria-selected", i === j ? "true" : "false"); panes[j].hidden = i !== j; });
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

  /* ---------- 文章列表：搜尋、篩選、排序、載入更多 ---------- */
  var grid = $(".kb-grid");
  if (grid && $("#kb-q")) {
    var cards = $$(".acard", grid), kq = $("#kb-q"), sortSel = $("#kb-sort"), more = $("#kb-more"), countEl = $(".kb-count"),
      empty = $(".kb-empty"), feat = $("[data-featured]"), clearBtns = $$("[data-filter-clear]"), PAGE = 8, shown = PAGE;
    var featLi = feat ? $(".acard", feat) : null, featHref = featLi ? $("a", featLi).getAttribute("href") : null;
    var state = { topic: "", provider: "", lang: "" };
    var params = new URLSearchParams(location.search);
    ["topic", "provider", "lang"].forEach(function (k) { if (params.get(k)) state[k] = params.get(k); });
    if (params.get("q")) kq.value = params.get("q");
    if (params.get("sort") === "date") sortSel.value = "date";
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
      var nActive = ["topic", "provider", "lang"].filter(function (k) { return state[k]; }).length, nEl = $("[data-filter-n]");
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
      if (feat) feat.hidden = filtering;
      var list2 = filtering ? match : match.filter(function (c) { return $("a", c).getAttribute("href") !== featHref; });
      if (!keepShown) shown = PAGE;
      cards.forEach(function (c) { c.hidden = true; });
      list2.slice(0, shown).forEach(function (c) { c.hidden = false; });
      more.hidden = list2.length <= shown;
      if (!more.hidden) more.textContent = "載入更多（還有 " + (list2.length - shown) + " 篇）";
      countEl.textContent = filtering ? "找到 " + match.length + " 篇" : "共 " + cards.length + " 篇";
      empty.hidden = match.length > 0;
      sync();
    }
    $$(".fchip").forEach(function (b) {
      b.addEventListener("click", function () {
        var k = b.getAttribute("data-filter"), v = b.getAttribute("data-value");
        state[k] = state[k] === v ? "" : v; apply();
      });
    });
    clearBtns.forEach(function (b) { b.addEventListener("click", function () { state = { topic: "", provider: "", lang: "" }; kq.value = ""; apply(); kq.focus(); }); });
    kq.addEventListener("input", function () { apply(); });
    var ft = $("[data-filter-toggle]"), fbox = $(".kb-filters");
    if (ft && fbox) ft.addEventListener("click", function () { var o = !fbox.classList.contains("is-open"); fbox.classList.toggle("is-open", o); ft.setAttribute("aria-expanded", o ? "true" : "false"); });
    sortSel.addEventListener("change", function () { apply(); });
    more.addEventListener("click", function () { shown += PAGE; apply(true); });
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
})();
