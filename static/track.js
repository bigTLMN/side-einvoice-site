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
    function allowMap(src) {
      var out = Object.create(null);
      var key;
      for (key in src) {
        if (Object.prototype.hasOwnProperty.call(src, key)) out[key] = src[key];
      }
      return out;
    }
    function isAllowlisted(map, key) {
      return !!(key && Object.prototype.hasOwnProperty.call(map, key) && map[key]);
    }
    var TOOL_SLUGS = allowMap({
      "ecpay-checkmacvalue": 1,
      "ecpay-invoice-aes": 1,
      "ecpay-invoice-request": 1,
      "einvoice-payload": 1,
      "newebpay-tradeinfo": 1,
      "newebpay-tradesha": 1,
      "webhook-inspector": 1,
      "api-error-codes": 1,
      "json-formatter": 1,
      "url-encode-decode": 1,
      "taiwan-taxid-carrier": 1,
      "newebpay-mpg-crypto": 1,
      "ecpay-einvoice-crypto": 1,
      "taiwan-vat-calculator": 1
    });
    var TOOL_CODES = allowMap({
      "cmv": 1,
      "aes": 1,
      "tradeinfo": 1,
      "tradesha": 1,
      "invreq": 1,
      "webhook": 1,
      "errcodes": 1,
      "jsonfmt": 1,
      "urlcodec": 1,
      "invpayload": 1,
      "taxid": 1,
      "newebmpg": 1,
      "ecinv": 1,
      "vat": 1
    });

    function safe(fn) {
      try { return fn(); } catch (e) { return undefined; }
    }

    var qaFromParam = false;

    function applyTrafficFlags() {
      safe(function () {
        var q = loc.search || "";
        if (q.charAt(0) === "?") q = q.slice(1);
        var parts = q.split("&");
        var i, kv, key, val;
        for (i = 0; i < parts.length; i++) {
          kv = parts[i].split("=");
          key = decodeURIComponent(kv[0] || "");
          val = decodeURIComponent(kv[1] || "");
          if (key === "qa" || key === "internal") {
            if (val === "1") {
              qaFromParam = true;
              safe(function () { sessionStorage.setItem("tmf_qa_traffic", "1"); });
            } else if (val === "0") {
              safe(function () { sessionStorage.removeItem("tmf_qa_traffic"); });
            }
          }
          if (key === "internal") {
            if (val === "1") safe(function () { localStorage.setItem("tmf_internal", "1"); });
            else if (val === "0") safe(function () { localStorage.removeItem("tmf_internal"); });
          }
        }
      });
    }

    function sessionQa() {
      return safe(function () { return sessionStorage.getItem("tmf_qa_traffic") === "1"; }) === true;
    }

    function storedInternal() {
      return safe(function () { return localStorage.getItem("tmf_internal") === "1"; }) === true;
    }

    function webdriverQa() {
      return safe(function () { return navigator.webdriver === true; }) === true;
    }

    function headlessUaQa() {
      return safe(function () {
        return /HeadlessChrome|Playwright|Puppeteer|curl/i.test(navigator.userAgent || "");
      }) === true;
    }

    function qaSource() {
      if (qaFromParam) return "qa_param";
      if (sessionQa()) return "session";
      if (storedInternal()) return "stored";
      if (webdriverQa()) return "webdriver";
      if (headlessUaQa()) return "headless_ua";
      return "";
    }

    function isQa() {
      return qaFromParam || sessionQa() || storedInternal() || webdriverQa() || headlessUaQa();
    }

    function isInternal() {
      return storedInternal();
    }

    function referrerHost() {
      return safe(function () {
        var ref = d.referrer || "";
        if (!ref) return "";
        return new URL(ref).hostname || "";
      }) || "";
    }

    function isAllowedToolTarget(target) {
      return isAllowlisted(TOOL_SLUGS, target) || isAllowlisted(TOOL_CODES, target);
    }

    function toolSlugFromPath() {
      var p = loc.pathname || "";
      var m = /^\/tools\/([a-z0-9][a-z0-9_-]*)\/?$/.exec(p);
      if (!m || !isAllowlisted(TOOL_SLUGS, m[1])) return "";
      return m[1];
    }

    function toolTarget(toolEl) {
      var slug = toolSlugFromPath();
      if (slug) return slug;
      var code = "";
      if (toolEl && toolEl.getAttribute) code = toolEl.getAttribute("data-tool") || "";
      if (isAllowlisted(TOOL_CODES, code)) return code;
      return "";
    }

    function send(event, target) {
      safe(function () {
        if (!event || !target) return;
        if ((event === "tool_use" || event === "tool_view") && !isAllowedToolTarget(target)) return;
        var payload = {
          event: event,
          target: target,
          path: loc.pathname || "/"
        };
        var host = referrerHost();
        if (host) payload.referrer_host = host;
        var qaOn = isQa();
        if (qaOn) {
          payload.qa = true;
          payload.internal = true;
          var src = qaSource();
          if (src) payload.qa_source = src;
        } else if (isInternal()) {
          payload.internal = true;
        }
        var json = JSON.stringify(payload);
        var sent = false;
        if (typeof navigator.sendBeacon === "function") {
          try {
            sent = navigator.sendBeacon("/api/events", new Blob([json], { type: "text/plain;charset=UTF-8" }));
          } catch (beaconErr) {
            sent = false;
          }
        }
        if (!sent && typeof fetch === "function") {
          var headers = { "Content-Type": "text/plain;charset=UTF-8" };
          if (qaOn) headers["X-QA-Traffic"] = "1";
          fetch("/api/events", {
            method: "POST",
            body: json,
            headers: headers,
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

    function isErrcodesSearchInput(el, toolEl) {
      var code = "";
      var id = "";
      if (toolEl && toolEl.getAttribute) code = toolEl.getAttribute("data-tool") || "";
      if (el) {
        if (el.getAttribute) id = el.getAttribute("id") || "";
        if (!id && el.id) id = String(el.id);
      }
      return code === "errcodes" && id === "err-q";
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

    var STARTER_KIT_SUBJECT = "預購：電子發票 Starter Kit";

    function isMailtoHref(href) {
      return String(href || "").toLowerCase().indexOf("mailto:") === 0;
    }

    function mailtoSubject(href) {
      var h = String(href || "");
      var q = h.indexOf("?");
      if (q < 0) return "";
      var parts = h.slice(q + 1).split("&");
      var i, part, eq, key, val;
      for (i = 0; i < parts.length; i++) {
        part = parts[i];
        eq = part.indexOf("=");
        key = eq < 0 ? part : part.slice(0, eq);
        try { key = decodeURIComponent(String(key).replace(/\+/g, " ")); } catch (e1) {}
        if (String(key).toLowerCase() !== "subject") continue;
        val = eq < 0 ? "" : part.slice(eq + 1);
        try { return decodeURIComponent(String(val).replace(/\+/g, " ")); } catch (e2) { return val; }
      }
      return "";
    }

    function isStarterKitMailto(link, href) {
      if (!link || !isMailtoHref(href)) return false;
      if (closest(link, "#starter-kit")) return true;
      return mailtoSubject(href) === STARTER_KIT_SUBJECT;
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

    function onLiveInput(ev) {
      safe(function () {
        var toolEl = closest(ev.target, "[data-tool]");
        if (!toolEl) return;
        var kind = toolEl.getAttribute("data-tool");
        if (kind !== "taxid" && kind !== "vat") return;
        if (liveTimer) clearTimeout(liveTimer);
        liveTimer = setTimeout(function () {
          liveTimer = 0;
          recordToolUse(toolEl);
        }, LIVE_DEBOUNCE_MS);
      });
    }

    /* 單次點擊只產生一個事件，優先順序：
       1. hero_cta_click（.hero-cta a.hero-cta-card）
       2. article_tool_cta（[data-track="article_tool_cta"]）
       3. tool_use（[data-tool] 內的執行／複製等）
       4. template_download（[data-tool] 外的程式碼複製）
       5. starter_kit_click（#starter-kit 或 Starter Kit mailto）
       6. service_cta_click（/services/、#offers；hero 服務卡除外）
       7. contact_click（[data-inq-mail]、其餘 mailto、LINE @583fspad、[data-inq-copy]）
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

        var articleTool = closest(t, '[data-track="article_tool_cta"]');
        if (articleTool) {
          var articleSlug = articleTool.getAttribute("data-tool") || "";
          if (isAllowlisted(TOOL_SLUGS, articleSlug)) send("article_tool_cta", articleSlug);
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
        var inqMail = closest(t, "[data-inq-mail]");

        if (inqMail) {
          send("contact_click", "inquiry_mail");
          return;
        }

        if (link && (isStarterKitHref(href) || isStarterKitMailto(link, href))) {
          send("starter_kit_click", isStarterKitMailto(link, href) ? "starter_kit_mailto" : "starter_kit_anchor");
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

        if (link && isMailtoHref(href)) {
          send("contact_click", "email");
        }
      });
    }

    function onKey(ev) {
      safe(function () {
        if (ev.key !== "Enter") return;
        var toolEl = closest(ev.target, "[data-tool]");
        if (!toolEl) return;
        var combo = ev.ctrlKey || ev.metaKey;
        var tag = "";
        if (ev.target && ev.target.tagName) tag = String(ev.target.tagName).toUpperCase();
        /* textarea Enter is a newline unless the tool run combo (Ctrl/Meta) is used. */
        if (tag === "TEXTAREA" && !combo) return;
        if (combo) {
          recordToolUse(toolEl);
          return;
        }
        /* Plain Enter counts as search only on the API error-code query box. */
        if (tag === "INPUT" && !ev.shiftKey && isErrcodesSearchInput(ev.target, toolEl)) {
          recordToolUse(toolEl);
        }
      });
    }

    applyTrafficFlags();
    d.addEventListener("click", onClick, true);
    d.addEventListener("keydown", onKey, true);
    d.addEventListener("input", onLiveInput, true);

    safe(function () {
      var toolEl = d.querySelector("[data-tool]");
      if (!toolEl) return;
      var target = toolTarget(toolEl);
      if (target) send("tool_view", target);
    });
  } catch (e) {}
})();
