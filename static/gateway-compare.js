/* 綠界 ECPay vs 藍新 NewebPay 金流手續費試算（/compare/ecpay-vs-newebpay/）
   所有計算都在瀏覽器本機完成，不會把輸入送到伺服器。
   費率只採用 2026-12-28 在官方頁面核對到的公開數字：
   - 綠界費用說明 https://www.ecpay.com.tw/Business/payment_fees
     「一般賣家」線上金流每筆費用為未稅，最終結算需加收 5% 營業稅；信用卡訂單處理費每筆 1 元（含稅）。
   - 綠界金物流代收結算及撥款 https://support.ecpay.com.tw/4809/
     信用卡：單筆以訂單金額 × 含稅費率計算至小數點後 3 位，未達最低手續費則以最低手續費計；當日加總後四捨五入至整數。
   - 綠界 2026/11/01 起 ATM 手續費計算規則調整公告 https://www.ecpay.com.tw/Announcement/DetailAnnouncement?nID=6300
     ATM：每筆依含稅費率計算後先四捨五入至整數位，未達最低手續費則依最低手續費收取。
   - 藍新費率一覽表 https://www.newebpay.com/website/Page/content/service_fare （皆為含稅金額）
   - 藍新平台產品使用規範 https://www.newebpay.com/website/Page/content/product_use_rule
     手續費計算小數點以下四捨五入，不足 1 元者以 1 元計。
   試算假設每月各筆訂單金額相同（平均客單價 = 月交易額 ÷ 月交易筆數），屬估算值。 */
(function (root) {
  "use strict";

  var BASELINE_DATE = "2026-12-28";
  var VAT = 1.05;
  var MAX_AMOUNT = 1000000000;
  var MAX_COUNT = 1000000;

  // 綠界「一般賣家」（未稅牌價）
  var ECPAY_GENERAL = {
    credit: { rate: 0.0275, min: 5, processing: 1 },
    applepay: { rate: 0.0275, min: 5, processing: 1 },
    atm: { rate: 0.01, min: 15 },
    cvs_code: { fixed: 31 },
    cvs_barcode: { fixed: 16 }
  };
  // 綠界「特約賣家」國內信用卡為 1.85% ~ 2.75%（未稅），實際依風險評估議定
  var ECPAY_CONTRACT_CREDIT = { low: 0.0185, high: 0.0275, processing: 1 };
  // 藍新（含稅）
  var NEWEB = {
    credit: { rate: 0.028 },
    applepay: { rate: 0.028 },
    atm_smart: { rate: 0.01, min: 10 },
    atm_transfer: { rate: 0.01, max: 20 },
    cvs_code: { fixed: 28 },
    cvs_barcode: { fixed: 20 }
  };
  var MIX_KEYS = ["credit", "atm", "cvs_code", "cvs_barcode"];

  function roundInt(x) { return Math.round(x + 1e-9); }
  function round3(x) { return Math.round(x * 1000 + 1e-7) / 1000; }

  function parseNumber(text) {
    if (text === null || text === undefined) return null;
    var s = String(text).trim().replace(/，/g, ",").replace(/^NT\$?/i, "").trim();
    if (!s) return null;
    if (!/^\d{1,3}(,\d{3})+(\.\d+)?$/.test(s) && !/^\d+(\.\d+)?$/.test(s)) return null;
    s = s.replace(/,/g, "");
    if (!/^\d+(\.\d+)?$/.test(s)) return null;
    var n = Number(s);
    return isFinite(n) ? n : null;
  }

  // 把筆數依比例分配成整數（最大餘數法），確保合計等於總筆數
  function allocate(count, shares) {
    var raw = shares.map(function (p) { return count * p / 100; });
    var base = raw.map(function (x) { return Math.floor(x + 1e-9); });
    var left = count - base.reduce(function (a, b) { return a + b; }, 0);
    var order = raw.map(function (x, i) { return { i: i, r: x - base[i] }; })
      .sort(function (a, b) { return b.r - a.r || a.i - b.i; });
    for (var k = 0; k < left; k++) base[order[k % order.length].i] += 1;
    return base;
  }

  function ecpayCredit(avg, n, rate) {
    if (n <= 0) return { fee: 0, per: 0 };
    var per = Math.max(round3(avg * rate * VAT), ECPAY_GENERAL.credit.min * VAT);
    return { fee: roundInt(per * n) + ECPAY_GENERAL.credit.processing * n, per: per };
  }

  function ecpayAtm(avg, n) {
    if (n <= 0) return { fee: 0, per: 0 };
    var per = Math.max(roundInt(avg * ECPAY_GENERAL.atm.rate * VAT), ECPAY_GENERAL.atm.min * VAT);
    return { fee: per * n, per: per };
  }

  function ecpayFixed(n, fixed) {
    var per = fixed * VAT;
    return { fee: per * n, per: per };
  }

  function newebRate(avg, n, rate, min, max) {
    if (n <= 0) return { fee: 0, per: 0 };
    var per = Math.max(roundInt(avg * rate), 1);
    if (min !== undefined) per = Math.max(per, min);
    if (max !== undefined) per = Math.min(per, max);
    return { fee: per * n, per: per };
  }

  function newebFixed(n, fixed) {
    return { fee: fixed * n, per: fixed };
  }

  /* input: { amount, count, method, mix:{credit,atm,cvs_code,cvs_barcode}, atmKind:'smart'|'transfer', tier:'general'|'contract' } */
  function estimate(input) {
    var amount = input.amount;
    var count = input.count;
    var atmKind = input.atmKind === "transfer" ? "transfer" : "smart";
    var tier = input.tier === "contract" ? "contract" : "general";
    var shares;
    if (input.method === "mix") {
      shares = {};
      MIX_KEYS.forEach(function (k) { shares[k] = Number(input.mix && input.mix[k]) || 0; });
    } else {
      shares = { credit: 0, atm: 0, cvs_code: 0, cvs_barcode: 0, applepay: 0 };
      shares[input.method] = 100;
    }
    var keys = Object.keys(shares);
    var counts = allocate(count, keys.map(function (k) { return shares[k]; }));
    var avg = count > 0 ? amount / count : 0;
    var ec = 0, ecLow = 0, ecHigh = 0, nw = 0;
    var rows = [];
    keys.forEach(function (k, i) {
      var n = counts[i];
      var e, eLo, eHi, w;
      if (k === "credit" || k === "applepay") {
        if (k === "credit" && tier === "contract") {
          eLo = ecpayCredit(avg, n, ECPAY_CONTRACT_CREDIT.low);
          eHi = ecpayCredit(avg, n, ECPAY_CONTRACT_CREDIT.high);
          e = eHi;
        } else {
          e = ecpayCredit(avg, n, ECPAY_GENERAL[k].rate);
          eLo = eHi = e;
        }
        w = newebRate(avg, n, NEWEB[k].rate);
      } else if (k === "atm") {
        e = ecpayAtm(avg, n);
        eLo = eHi = e;
        w = atmKind === "transfer" ? newebRate(avg, n, NEWEB.atm_transfer.rate, undefined, NEWEB.atm_transfer.max)
          : newebRate(avg, n, NEWEB.atm_smart.rate, NEWEB.atm_smart.min);
      } else if (k === "cvs_code" || k === "cvs_barcode") {
        e = ecpayFixed(n, ECPAY_GENERAL[k].fixed);
        eLo = eHi = e;
        w = newebFixed(n, NEWEB[k].fixed);
      }
      ec += e.fee; ecLow += eLo.fee; ecHigh += eHi.fee; nw += w.fee;
      rows.push({ key: k, share: shares[k], count: n, ecpay: e.fee, ecpayLow: eLo.fee, ecpayHigh: eHi.fee, newebpay: w.fee });
    });
    var range = tier === "contract" && (shares.credit || 0) > 0;
    return {
      amount: amount, count: count, avg: avg, method: input.method, atmKind: atmKind, tier: tier,
      rows: rows,
      ecpay: { monthly: ec, annual: ec * 12, low: ecLow, high: ecHigh, range: range,
               effective: amount > 0 ? ec / amount : null },
      newebpay: { monthly: nw, annual: nw * 12, effective: amount > 0 ? nw / amount : null },
      diffMonthly: ec - nw,
      diffAnnual: (ec - nw) * 12
    };
  }

  var api = {
    BASELINE_DATE: BASELINE_DATE,
    estimate: estimate,
    parseNumber: parseNumber,
    allocate: allocate,
    rates: { ecpay: ECPAY_GENERAL, ecpayContract: ECPAY_CONTRACT_CREDIT, newebpay: NEWEB, vat: VAT }
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.GatewayCompare = api;

  function fmt(n, digits) {
    var d = digits === undefined ? 0 : digits;
    return n.toLocaleString("zh-TW", { minimumFractionDigits: d, maximumFractionDigits: d });
  }
  function money(n) {
    var r = Math.round(n * 100 + 1e-7) / 100;
    return fmt(r, Math.abs(r - Math.round(r)) > 1e-9 ? 2 : 0);
  }
  function pct(x) {
    if (x === null) return "—";
    return (x * 100).toFixed(2) + "%";
  }
  function fmtMixTotal(total) {
    return total.toFixed(3).replace(/\.?0+$/, "");
  }

  var LABELS = { credit: "國內信用卡（一次付清）", atm: "ATM", cvs_code: "超商代碼", cvs_barcode: "超商條碼", applepay: "Apple Pay" };

  function init() {
    var box = document.querySelector("[data-gw-calc]");
    if (!box) return;
    var amountEl = document.getElementById("gw-amount");
    var countEl = document.getElementById("gw-count");
    var methodEl = document.getElementById("gw-method");
    var tierEl = document.getElementById("gw-tier");
    var atmEl = document.getElementById("gw-atm");
    var mixBox = document.getElementById("gw-mix");
    var atmWrap = document.getElementById("gw-atm-wrap");
    var errEl = document.getElementById("gw-error");
    var summaryEl = document.getElementById("gw-summary");
    var mixInputs = MIX_KEYS.map(function (k) { return document.getElementById("gw-mix-" + k); });
    var out = function (name) { return box.querySelector('[data-gw-out="' + name + '"]'); };
    if (mixBox) {
      mixBox.setAttribute("role", "group");
      mixBox.setAttribute("aria-describedby", "gw-error");
    }
    mixInputs.forEach(function (el) {
      if (el && !el.getAttribute("aria-describedby")) el.setAttribute("aria-describedby", "gw-error");
    });

    function clearInvalid() {
      [amountEl, countEl].concat(mixInputs).forEach(function (el) {
        if (el) el.removeAttribute("aria-invalid");
      });
      if (mixBox) mixBox.removeAttribute("aria-invalid");
    }

    function fail(msg, fields) {
      errEl.textContent = msg;
      errEl.hidden = false;
      (fields || [amountEl]).forEach(function (el) {
        if (el) el.setAttribute("aria-invalid", "true");
      });
      ["ecpay-monthly", "ecpay-annual", "ecpay-rate", "neweb-monthly", "neweb-annual", "neweb-rate", "diff-monthly", "diff-annual"].forEach(function (name) {
        var el = out(name);
        if (el) el.textContent = "—";
      });
      var diffEl = out("diff");
      if (diffEl) diffEl.textContent = "輸入修正前暫停試算。";
      if (summaryEl) summaryEl.textContent = "";
      var tbody = box.querySelector("[data-gw-breakdown] tbody");
      if (tbody) tbody.innerHTML = "";
    }

    function render() {
      var amount = parseNumber(amountEl.value);
      var count = parseNumber(countEl.value);
      var method = methodEl.value;
      errEl.hidden = true;
      clearInvalid();
      mixBox.hidden = method !== "mix";
      if (amount === null) {
        fail("請輸入正確的月交易額；千分位須每三位一組，例如 1,000。", [amountEl]);
        return;
      }
      if (amount < 0 || amount > MAX_AMOUNT) {
        fail("請輸入 0～1,000,000,000 之間的月交易額（新台幣）。", [amountEl]);
        return;
      }
      if (count === null || count < 1 || count > MAX_COUNT || Math.floor(count) !== count) {
        fail("請輸入 1～1,000,000 之間的整數月交易筆數；千分位須每三位一組，例如 1,000。", [countEl]);
        return;
      }
      var mix = {};
      if (method === "mix") {
        var total = 0;
        for (var i = 0; i < MIX_KEYS.length; i++) {
          var v = parseNumber(mixInputs[i].value);
          if (v === null || v < 0 || v > 100) {
            fail("混合情境的各付款方式比例請輸入 0～100 的數字。", [mixInputs[i], mixBox]);
            return;
          }
          mix[MIX_KEYS[i]] = v;
          total += v;
        }
        if (Math.abs(total - 100) > 0.001) {
          fail("混合情境的比例合計需為 100%，目前為 " + fmtMixTotal(total) + "%。", mixInputs.concat([mixBox]));
          return;
        }
      }
      var hasAtm = method === "atm" || (method === "mix" && mix.atm > 0);
      atmWrap.hidden = !hasAtm;

      var r = estimate({ amount: amount, count: count, method: method, mix: mix, atmKind: atmEl.value, tier: tierEl.value });
      var ec = r.ecpay, nw = r.newebpay;
      if (ec.range) {
        out("ecpay-monthly").textContent = money(ec.low) + "～" + money(ec.high);
        out("ecpay-annual").textContent = money(ec.low * 12) + "～" + money(ec.high * 12);
        out("ecpay-rate").textContent = amount > 0 ? pct(ec.low / amount) + "～" + pct(ec.high / amount) : "—";
      } else {
        out("ecpay-monthly").textContent = money(ec.monthly);
        out("ecpay-annual").textContent = money(ec.annual);
        out("ecpay-rate").textContent = pct(ec.effective);
      }
      out("ecpay-tier").textContent = tierEl.value === "contract" ? "特約賣家" : "一般賣家";
      out("neweb-monthly").textContent = money(nw.monthly);
      out("neweb-annual").textContent = money(nw.annual);
      out("neweb-rate").textContent = pct(nw.effective);

      var diffEl = out("diff");
      var d = r.diffMonthly;
      var txt;
      if (ec.range) {
        var dLow = ec.low - nw.monthly, dHigh = ec.high - nw.monthly;
        txt = "綠界特約費率依議定，差額需以實際核定費率計算；以公開區間估算，綠界每月約 " + money(ec.low) + "～" + money(ec.high) +
          " 元，藍新每月約 " + money(nw.monthly) + " 元。";
        if (dLow > 0) txt += "即使以區間下限計算，藍新每月仍少約 " + money(dLow) + " 元。";
        else if (dHigh < 0) txt += "即使以區間上限計算，綠界每月仍少約 " + money(-dHigh) + " 元。";
      } else if (Math.abs(d) < 0.005) {
        txt = "兩家估算手續費相同。";
      } else if (d > 0) {
        txt = "此情境下藍新估算較低：每月少約 " + money(d) + " 元，每年少約 " + money(d * 12) + " 元。";
      } else {
        txt = "此情境下綠界估算較低：每月少約 " + money(-d) + " 元，每年少約 " + money(-d * 12) + " 元。";
      }
      diffEl.textContent = txt;
      out("diff-monthly").textContent = ec.range ? "依議定" : money(Math.abs(d));
      out("diff-annual").textContent = ec.range ? "依議定" : money(Math.abs(d) * 12);

      var methodLabel = method === "mix" ? "混合情境" : LABELS[method];
      summaryEl.textContent = "每月交易額 " + money(amount) + " 元、" + fmt(count) + " 筆（平均每筆約 " + money(r.avg) + " 元），付款方式：" + methodLabel + "。";

      var tbody = box.querySelector("[data-gw-breakdown] tbody");
      tbody.innerHTML = "";
      r.rows.forEach(function (row) {
        if (row.share <= 0 && r.rows.length > 1) return;
        var tr = document.createElement("tr");
        var label = LABELS[row.key] + (row.key === "atm" ? (atmEl.value === "transfer" ? "（藍新以 ATM 轉帳／WebATM 計）" : "（藍新以智慧 ATM 2.0 虛擬帳號計）") : "");
        var eTxt = (ec.range && row.key === "credit") ? money(row.ecpayLow) + "～" + money(row.ecpayHigh) : money(row.ecpay);
        [label, fmt(row.share, Math.abs(row.share - Math.round(row.share)) > 1e-9 ? 1 : 0) + "%", fmt(row.count), eTxt, money(row.newebpay)].forEach(function (t) {
          var td = document.createElement("td");
          td.textContent = t;
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }

    [amountEl, countEl].forEach(function (el) { el.addEventListener("input", render); });
    mixInputs.forEach(function (el) { el.addEventListener("input", render); });
    [methodEl, tierEl, atmEl].forEach(function (el) { el.addEventListener("change", render); });
    box.querySelectorAll("[data-gw-preset]").forEach(function (b) {
      b.addEventListener("click", function () {
        var p = b.getAttribute("data-gw-preset").split(",");
        amountEl.value = p[0];
        countEl.value = p[1];
        render();
      });
    });
    render();
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
    else init();
  }
})(typeof window !== "undefined" ? window : globalThis);
