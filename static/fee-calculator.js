/* 電子發票加值中心費率比較＋月發票張數試算器（/pricing-calculator/）
   所有計算都在瀏覽器本機完成，不會把輸入送到伺服器。
   費率來源與查詢基準日（2026-12-28）見頁面「公開費率來源」段落；金額一律換算為含稅。 */
(function (root) {
  "use strict";

  var BASELINE_DATE = "2026-12-28";
  var MAX_VOLUME = 1000000;
  var VAT = 1.05; // 綠界公告：牌價為未稅價，結算另加 5% 營業稅

  // ---- ezPay 電子發票（官網公告皆已含稅）----
  var EZPAY_SETUP = 3000;
  var EZPAY_ANNUAL = [
    { id: "basic", name: "基本型", annual: 6000, quota: 500 },
    { id: "elite", name: "菁英型", annual: 12000, quota: 3000 },
    { id: "premium", name: "尊榮型", annual: 18000, quota: Infinity }
  ];
  var EZPAY_ADDONS = [
    { name: "加購方案 A", price: 300, sheets: 150 },
    { name: "加購方案 B", price: 600, sheets: 500 }
  ];
  var EZPAY_PACKS = [
    { name: "微量型", price: 4500, sheets: 3000 },
    { name: "精算型", price: 12000, sheets: 10000 }
  ];

  // ---- 綠界 ECPay 電子發票（官網公告為未稅價）----
  var ECPAY_SETUP_NEW = 3600;
  var ECPAY_PROMO_END = "2026-12-31";
  var ECPAY_NEW_PROMO_ANNUAL_QUOTA = 20000;
  var ECPAY_RENEW = [
    { annualQuota: 5000, fee: 3600 },
    { annualQuota: 20000, fee: 6000 },
    { annualQuota: 120000, fee: 12000 }
  ];

  // ---- 光貿 Amego 電子發票（含稅）----
  var AMEGO_LOW_LIMIT = 50;
  var AMEGO_LOW = 99;
  var AMEGO_HIGH = 199;

  function addonCost(extra) {
    if (extra <= 0) return { cost: 0, a: 0, b: 0 };
    var best = null;
    var maxB = Math.ceil(extra / EZPAY_ADDONS[1].sheets) + 1;
    for (var b = 0; b <= maxB; b++) {
      var remain = extra - b * EZPAY_ADDONS[1].sheets;
      var a = remain <= 0 ? 0 : Math.ceil(remain / EZPAY_ADDONS[0].sheets);
      var cost = a * EZPAY_ADDONS[0].price + b * EZPAY_ADDONS[1].price;
      if (!best || cost < best.cost) best = { cost: cost, a: a, b: b };
    }
    return best;
  }

  function addonText(ad) {
    var parts = [];
    if (ad.a) parts.push("加購方案 A × " + ad.a);
    if (ad.b) parts.push("加購方案 B × " + ad.b);
    return parts.join("、");
  }

  function ezpay(v) {
    var options = [];
    EZPAY_ANNUAL.forEach(function (p) {
      var ad = addonCost(v - p.quota);
      options.push({
        plan: p.name + "（年費制）",
        monthly: p.annual / 12 + ad.cost,
        annual: p.annual,
        addon: ad,
        quota: p.quota
      });
    });
    EZPAY_PACKS.forEach(function (p) {
      options.push({
        plan: p.name + "（計費制）",
        monthly: v * p.price / p.sheets,
        pack: p
      });
    });
    options.sort(function (x, y) { return x.monthly - y.monthly; });
    var best = options[0];
    var notes = [];
    if (best.pack) {
      notes.push("以「" + best.pack.name + "」" + fmt(best.pack.price) + " 元購買 " + fmt(best.pack.sheets) +
        " 張（平均每張 " + (best.pack.price / best.pack.sheets) + " 元，無使用期限），依每月張數攤提估算。");
    } else {
      notes.push("年費 " + fmt(best.annual) + " 元 ÷ 12 換算為月均 " + fmt(best.annual / 12) + " 元。");
      if (best.addon && best.addon.cost) {
        notes.push("每月超過 " + fmt(best.quota) + " 張，需另加購 " + addonText(best.addon) + "，每月加購 " + fmt(best.addon.cost) + " 元（加購張數不可跨月）。");
      } else if (isFinite(best.quota)) {
        notes.push("每月 " + fmt(best.quota) + " 張以內，不需加購。");
      } else {
        notes.push("無發票開立數限制。");
      }
    }
    return {
      id: "ezpay",
      name: "ezPay 電子發票",
      plan: best.plan,
      monthly: best.monthly,
      comparable: best.monthly,
      setup: "首次申請系統設定費 " + fmt(EZPAY_SETUP) + " 元（含稅，續用不需再繳）",
      notes: notes,
      alternates: options.slice(1, 3).map(function (o) { return o.plan + " 約 " + fmtMoney(o.monthly) + " 元／月"; })
    };
  }

  function ecpay(v) {
    var annual = v * 12;
    var renew = null;
    for (var i = 0; i < ECPAY_RENEW.length; i++) {
      if (annual <= ECPAY_RENEW[i].annualQuota) { renew = ECPAY_RENEW[i]; break; }
    }
    var notes = [];
    var monthly = null, plan;
    if (renew) {
      monthly = renew.fee * VAT / 12;
      plan = "續約牌價 " + fmt(renew.annualQuota) + " 張／年";
      notes.push("續約系統服務費 " + fmt(renew.fee) + " 元／年（未稅），含稅 " + fmt(renew.fee * VAT) + " 元，÷ 12 換算月均。");
    } else {
      plan = "120,000 張以上／年：請洽詢業務";
      notes.push("每月 " + fmt(v) + " 張換算一年約 " + fmt(annual) + " 張，超過公開的 120,000 張／年級距，官網標示請洽詢業務。");
    }
    notes.push("以每月張數 × 12 估算年張數，假設各月用量相近；張數有效期限依合約，不能累積到下一期。");
    var newUser;
    if (annual <= ECPAY_NEW_PROMO_ANNUAL_QUOTA) {
      newUser = "新用戶：系統服務費 20,000 張／年優惠價 0 元（申辦期間至 " + ECPAY_PROMO_END.replace(/-/g, "/") + " 止），另有單次系統設定費 " +
        fmt(ECPAY_SETUP_NEW) + " 元（未稅，含稅 " + fmt(ECPAY_SETUP_NEW * VAT) + " 元）。";
    } else {
      newUser = "新用戶：官網新用戶欄只列出 20,000 張／年優惠方案；一年約 " + fmt(annual) + " 張已超過，請依官網公告或洽詢業務。系統設定費 " +
        fmt(ECPAY_SETUP_NEW) + " 元（未稅）。";
    }
    return {
      id: "ecpay",
      name: "綠界 ECPay 電子發票",
      plan: plan,
      monthly: monthly,
      comparable: monthly,
      annualVolume: annual,
      setup: "新用戶系統設定費 " + fmt(ECPAY_SETUP_NEW) + " 元（未稅）；續約用戶 0 元",
      newUser: newUser,
      notes: notes,
      alternates: []
    };
  }

  function amego(v) {
    var fee, plan;
    if (v === 0) { fee = 0; plan = "當月開立 0 張：不計費"; }
    else if (v <= AMEGO_LOW_LIMIT) { fee = AMEGO_LOW; plan = "每月 50 張（含）以內"; }
    else { fee = AMEGO_HIGH; plan = "每月 51 張以上（不限張數）"; }
    return {
      id: "amego",
      name: "光貿 Amego 電子發票",
      plan: plan,
      monthly: fee,
      comparable: fee,
      setup: "官網未列系統設定費；統編首次開通享三個月免費使用",
      notes: [
        "月費 " + fmt(fee) + " 元（含稅）。當月未開立任何發票不計費；已開立後作廢仍計入張數。",
        "方案頁寫明此月費適用於「今年度申請並開通」的公司，實際適用條件請以光貿最新公告確認。"
      ],
      alternates: []
    };
  }

  function parseGroupedInteger(raw) {
    var s = String(raw == null ? "" : raw).trim().replace(/，/g, ",");
    if (!s) return null;
    if (!/^\d{1,3}(,\d{3})+$/.test(s) && !/^\d+$/.test(s)) return null;
    return s.replace(/,/g, "");
  }

  function parseVolume(raw) {
    var s = parseGroupedInteger(raw);
    if (s == null || !/^\d+$/.test(s)) return null;
    var n = parseInt(s, 10);
    if (!isFinite(n) || n < 0 || n > MAX_VOLUME) return null;
    return n;
  }

  function compare(v) {
    var rows = [ezpay(v), ecpay(v), amego(v)];
    var priced = rows.filter(function (r) { return r.comparable != null; });
    var min = priced.length ? Math.min.apply(null, priced.map(function (r) { return r.comparable; })) : null;
    rows.forEach(function (r) { r.lowest = min != null && r.comparable != null && Math.abs(r.comparable - min) < 1e-9; });
    return rows;
  }

  function fmt(n) {
    var r = Math.round(n * 100) / 100;
    return r.toLocaleString("zh-TW", { maximumFractionDigits: 2 });
  }
  function fmtMoney(n) { return fmt(n); }

  var api = {
    BASELINE_DATE: BASELINE_DATE,
    MAX_VOLUME: MAX_VOLUME,
    parseVolume: parseVolume,
    addonCost: addonCost,
    compare: compare
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.FeeCalc = api;

  if (typeof document === "undefined") return;

  function esc(s) {
    return String(s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function init() {
    var box = document.querySelector("[data-fee-calc]");
    if (!box) return;
    var input = box.querySelector("#fc-volume");
    var range = box.querySelector("#fc-range");
    var err = box.querySelector("#fc-error");
    var out = box.querySelector("#fc-results");
    var summary = box.querySelector("#fc-summary");
    var needs = Array.prototype.slice.call(box.querySelectorAll("input[name=fc-need]"));
    var chips = Array.prototype.slice.call(box.querySelectorAll("[data-fc-preset]"));
    var guide = box.querySelector("#fc-guide");

    function selectedNeeds() {
      return needs.filter(function (n) { return n.checked; }).map(function (n) { return n.value; });
    }

    function renderGuide(v, sel) {
      if (!guide) return;
      var items = [];
      if (sel.indexOf("api") >= 0) {
        items.push("需要 API 串接：三家公開費率都沒有另外列出 API 費用，但 API 開通條件與方案範圍仍請向服務商確認。可先看 <a href=\"/articles/ecpay-einvoice-api-tutorial/\">綠界電子發票 API 教學</a>、<a href=\"/articles/ezpay-einvoice-api-tutorial/\">ezPay 電子發票 API 教學</a>與 <a href=\"/articles/amego-einvoice-api-integration-notes/\">光貿 Amego API 串接筆記</a>。");
      }
      if (sel.indexOf("b2b") >= 0) {
        items.push("需要 B2B（公司統編）：公開費率沒有區分 B2B 與 B2C 價格；請確認方案是否包含 B2B 存證或交換，以及買方確認流程。可參考 <a href=\"/articles/ezpay-einvoice-b2c-b2b-pitfalls/\">ezPay B2C／B2B 常見雷點</a>。");
      }
      if (sel.indexOf("b2c") >= 0) {
        items.push("需要 B2C（一般消費者／載具）：確認載具、捐贈碼與中獎通知是否在方案內；若每月張數不固定，可留意 ezPay 計費制與光貿「當月 0 張不計費」的規則。");
      }
      if (v >= 10000) {
        items.push("每月張數較高：綠界以年張數級距計費，ezPay 尊榮型無張數限制，建議同時向服務商確認批次、對帳與大量開立的支援方式。");
      }
      items.push("選定加值中心後，可用 <a href=\"/tools/\">免費開發者工具</a> 核對檢查碼與發票封包；需要代為串接可看 <a href=\"/services/\">串接服務</a>。");
      guide.innerHTML = "<ul>" + items.map(function (x) { return "<li>" + x + "</li>"; }).join("") + "</ul>";
    }

    function render() {
      var v = parseVolume(input.value);
      chips.forEach(function (c) {
        c.setAttribute("aria-pressed", v != null && String(v) === c.getAttribute("data-fc-preset") ? "true" : "false");
      });
      if (v == null) {
        err.hidden = false;
        err.textContent = "請輸入 0 到 " + fmt(MAX_VOLUME) + " 之間的整數張數；千分位須每三位一組，例如 1,000。";
        input.setAttribute("aria-invalid", "true");
        if (out) out.innerHTML = "";
        if (summary) summary.textContent = "";
        if (guide) guide.innerHTML = "";
        return;
      }
      err.hidden = true;
      input.removeAttribute("aria-invalid");
      if (range) range.value = String(Math.min(v, Number(range.max)));
      var rows = compare(v);
      var sel = selectedNeeds();
      out.innerHTML = rows.map(function (r) {
        var fee = r.monthly == null ? "依官網公告／專案報價" : fmtMoney(r.monthly) + " <small>元／月</small>";
        return '<article class="fc-card' + (r.lowest ? " is-lowest" : "") + '" data-fc-provider="' + r.id + '">' +
          '<div class="fc-card-hd"><h3>' + esc(r.name) + "</h3>" + (r.lowest ? '<span class="badge badge-accent">公開費率估算最低</span>' : "") + "</div>" +
          '<p class="fc-plan" data-fc-plan>' + esc(r.plan) + "</p>" +
          '<p class="fc-fee" data-fc-fee>' + fee + "</p>" +
          (r.id === "ecpay" ? '<p class="fc-note">' + esc(r.newUser) + "</p>" : "") +
          '<ul class="fc-notes">' + r.notes.map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ul>" +
          (r.alternates.length ? '<p class="fc-alt">其他方案：' + esc(r.alternates.join("；")) + "</p>" : "") +
          '<p class="fc-setup">' + esc(r.setup) + "</p>" +
          '<p class="fc-badges"><span class="badge">B2C</span><span class="badge">B2B</span><span class="badge">API 串接</span></p>' +
          '<a class="fc-src" href="' + esc(SOURCES[r.id]) + '" target="_blank" rel="noopener">官方費率頁</a>' +
          "</article>";
      }).join("");
      if (summary) {
        var lows = rows.filter(function (r) { return r.lowest; }).map(function (r) { return r.name + "（" + r.plan + "）"; });
        summary.textContent = "每月 " + fmt(v) + " 張" + (sel.length ? "、需求：" + sel.map(function (s) { return s.toUpperCase(); }).join("、") : "") +
          "：公開費率換算含稅月均最低為 " + (lows.join("、") || "無") + "。估算不含簡訊、超商列印等加購項目。";
      }
      renderGuide(v, sel);
    }

    var SOURCES = {
      ezpay: "https://cinv.ezpay.com.tw/",
      ecpay: "https://www.ecpay.com.tw/Business/invoice_fee",
      amego: "https://invoice.amego.tw/plan"
    };

    input.addEventListener("input", render);
    if (range) range.addEventListener("input", function () { input.value = range.value; render(); });
    chips.forEach(function (c) {
      c.addEventListener("click", function () { input.value = c.getAttribute("data-fc-preset"); render(); });
    });
    needs.forEach(function (n) { n.addEventListener("change", render); });
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(typeof window !== "undefined" ? window : globalThis);
