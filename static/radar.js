/* API 異動雷達：分類篩選（無套件） */
(function () {
  "use strict";
  var d = document;
  var chips = d.querySelectorAll("[data-radar-filter]");
  var items = d.querySelectorAll(".radar-item");
  if (!chips.length || !items.length) return;
  function apply(value) {
    chips.forEach(function (btn) {
      btn.setAttribute("aria-pressed", btn.getAttribute("data-radar-filter") === value ? "true" : "false");
    });
    items.forEach(function (el) {
      var show = !value || el.getAttribute("data-category") === value;
      el.hidden = !show;
    });
  }
  chips.forEach(function (btn) {
    btn.addEventListener("click", function () {
      apply(btn.getAttribute("data-radar-filter") || "");
    });
  });
})();
