/* 本機轉換事件：只送白名單欄位，失敗靜默。 */
(function () {
  "use strict";
  try {
    var d = document;
    var loc = window.location;
    var TOOL_COOLDOWN_MS = 2000;
    var LIVE_DEBOUNCE_MS = 1500;
    var lastToolUse = { slug: "", at: 0 };
    var liveTimer = 0;

    function safe(fn) {
      try { return fn(); } catch (e) { return undefined; }
    }

    function applyInternalFlag() {
      safe(function () {
        var q = loc.search || "";
        if (q.charAt(0) === "?") q = q.slice(1);
        var parts = q.split("&");
        var i, kv, key, val;
        for (i = 0; i < parts.length; i++) {
          kv = parts[i].split("=");
          key = decodeURIComponent(kv[0] || "");
          val = decodeURIComponent(kv[1] || "");
          if (key === "internal") {
            if (val === "1") localStorage.setItem("tmf_internal", "1");
            else if (val === "0") localStorage.removeItem("tmf_internal");
          }
        }
      });
    }

    function isInternal() {
      return safe(function () { return localStorage.getItem("tmf_internal") === "1"; }) === true;
    }

    function referrerHost() {
      return safe(function () {
        var ref = d.referrer || "";
        if (!ref) return "";
        return new URL(ref).hostname || "";
      }) || "";
    }

    function toolSlugFromPath() {
      var p = loc.pathname || "";
      var m = /^\/tools\/([a-z0-9][a-z0-9_-]*)\/?$/.exec(p);
      return m ? m[1] : "";
    }

    function toolTarget(toolEl) {
      var slug = toolSlugFromPath();
      if (slug) return slug;
      if (toolEl && toolEl.getAttribute) return toolEl.getAttribute("data-tool") || "";
      return "";
    }

    function send(event, target) {
      safe(function () {
        if (!event) return;
        var payload = {
          event: event,
          path: loc.pathname || "/"
        };
        if (target) payload.target = target;
        var host = referrerHost();
        if (host) payload.referrer_host = host;
        if (isInternal()) payload.internal = true;
        var json = JSON.stringify(payload);
        var sent = false;
        if (typeof navigator.sendBeacon === "function") {
          sent = navigator.sendBeacon("/api/events", new Blob([json], { type: "text/plain;charset=UTF-8" }));
        }
        if (!sent && typeof fetch === "function") {
          fetch("/api/events", {
            method: "POST",
            body: json,
            headers: { "Content-Type": "text/plain;charset=UTF-8" },
            keepalive: true,
            credentials: "omit"
          }).catch(function () {});
        }
      });
    }

    function recordToolUse(toolEl) {
      var target = toolTarget(toolEl);
      if (!target) return;
      var now = Date.now();
      if (lastToolUse.slug === target && now - lastToolUse.at < TOOL_COOLDOWN_MS) return;
      lastToolUse.slug = target;
      lastToolUse.at = now;
      send("tool_use", target);
    }

    function closest(el, sel) {
      if (!el) return null;
      if (el.nodeType !== 1) el = el.parentElement;
      if (!el || !el.closest) return null;
      return el.closest(sel);
    }

    function hrefOf(a) {
      return safe(function () { return a.getAttribute("href") || ""; }) || "";
    }

    function absUrl(href) {
      return safe(function () { return new URL(href, loc.href); });
    }

    function isStarterKitMailto(href) {
      var h = String(href || "");
      if (h.toLowerCase().indexOf("mailto:") !== 0) return false;
      var low = h.toLowerCase();
      return low.indexOf("starter%20kit") >= 0 || low.indexOf("starter kit") >= 0;
    }

    function isStarterKitHref(href) {
      var h = String(href || "");
      if (h === "#starter-kit") return true;
      if (/#starter-kit$/.test(h)) return true;
      var u = absUrl(h);
      return !!(u && (u.hash === "#starter-kit"));
    }

    function heroTarget(href) {
      var u = absUrl(href);
      var path = u ? u.pathname : href;
      if (path === "/tools/" || path === "/tools") return "tools";
      if (path === "/articles/" || path === "/articles") return "articles";
      if (path === "/services/" || path === "/services") return "services";
      return "";
    }

    function isServicesLink(href) {
      var h = String(href || "");
      if (h === "#offers" || /#offers$/.test(h)) return { ok: true, target: "offers_anchor" };
      var u = absUrl(h);
      if (!u) return { ok: false };
      if (u.origin === loc.origin && (u.pathname === "/services/" || u.pathname === "/services")) {
        if (u.hash === "#offers") return { ok: true, target: "offers_anchor" };
        return { ok: true, target: "services_link" };
      }
      return { ok: false };
    }

    function isLineLink(href) {
      var h = String(href || "").toLowerCase();
      return h.indexOf("line.me") >= 0 && (h.indexOf("@583fspad") >= 0 || h.indexOf("%40583fspad") >= 0);
    }

    function toolHasText(toolEl) {
      // 只檢查是否非空，不把欄位內容送出。
      return !!safe(function () {
        var nodes = toolEl.querySelectorAll("input, textarea");
        var i, el, type;
        for (i = 0; i < nodes.length; i++) {
          el = nodes[i];
          type = (el.getAttribute("type") || "").toLowerCase();
          if (type === "radio" || type === "checkbox" || type === "hidden" || type === "button" || type === "submit") continue;
          if (String(el.value || "").trim()) return true;
        }
        return false;
      });
    }

    function onLiveInput(ev) {
      safe(function () {
        var toolEl = closest(ev.target, "[data-tool]");
        if (!toolEl) return;
        var kind = toolEl.getAttribute("data-tool");
        if (kind !== "taxid" && kind !== "vat") return;
        if (!toolHasText(toolEl)) return;
        if (liveTimer) clearTimeout(liveTimer);
        liveTimer = setTimeout(function () {
          liveTimer = 0;
          if (toolHasText(toolEl)) recordToolUse(toolEl);
        }, LIVE_DEBOUNCE_MS);
      });
    }

    /* 單次點擊只產生一個事件，優先順序：
       1. hero_cta_click（.hero-cta a.hero-cta-card）
       2. tool_use（[data-tool] 內的執行／複製等）
       3. template_download（[data-tool] 外的程式碼複製）
       4. starter_kit_click（#starter-kit 或 Starter Kit mailto）
       5. service_cta_click（/services/、#offers；hero 服務卡除外）
       6. contact_click（其餘 mailto、LINE @583fspad、[data-inq-copy]）
    */
    function onClick(ev) {
      safe(function () {
        var t = ev.target;
        var hero = closest(t, ".hero-cta a.hero-cta-card");
        if (hero) {
          var ht = heroTarget(hrefOf(hero));
          if (ht) send("hero_cta_click", ht);
          return;
        }

        var toolEl = closest(t, "[data-tool]");
        if (toolEl) {
          var useBtn = closest(t, "[data-run], [data-jf-minify], [data-jf-validate], [data-csv], [data-copy]");
          if (useBtn && toolEl.contains(useBtn)) {
            recordToolUse(toolEl);
            return;
          }
        }

        var copyBtn = closest(t, ".code-copy, [data-copy]");
        if (copyBtn && !closest(copyBtn, "[data-tool]")) {
          send("template_download", "code_copy");
          return;
        }

        var link = closest(t, "a[href]");
        var href = link ? hrefOf(link) : "";

        if (link && (isStarterKitHref(href) || isStarterKitMailto(href))) {
          send("starter_kit_click", isStarterKitMailto(href) ? "starter_kit_mailto" : "starter_kit_anchor");
          return;
        }

        if (link) {
          var svc = isServicesLink(href);
          if (svc.ok) {
            send("service_cta_click", svc.target);
            return;
          }
        }

        var inqCopy = closest(t, "[data-inq-copy]");
        if (inqCopy) {
          send("contact_click", "inquiry_copy");
          return;
        }

        if (link && isLineLink(href)) {
          send("contact_click", "line");
          return;
        }

        if (link && href.toLowerCase().indexOf("mailto:") === 0 && !isStarterKitMailto(href)) {
          send("contact_click", "email");
        }
      });
    }

    function onKey(ev) {
      safe(function () {
        if (ev.key !== "Enter") return;
        if (!(ev.ctrlKey || ev.metaKey)) return;
        var toolEl = closest(ev.target, "[data-tool]");
        if (!toolEl) return;
        recordToolUse(toolEl);
      });
    }

    applyInternalFlag();
    d.addEventListener("click", onClick, true);
    d.addEventListener("keydown", onKey, true);
    d.addEventListener("input", onLiveInput, true);
    d.addEventListener("change", onLiveInput, true);

    safe(function () {
      var toolEl = d.querySelector("[data-tool]");
      if (!toolEl) return;
      var target = toolTarget(toolEl);
      if (target) send("tool_view", target);
    });
  } catch (e) {}
})();
