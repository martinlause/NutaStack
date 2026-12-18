/* Use the active UI language as the document default. */
(function () {
  function sync(lang) {
    var target = lang;
    var root = document.querySelector("[x-data]");
    if (!target || !root || !window.Alpine || !Alpine.$data) return;
    var data = Alpine.$data(root);
    if (data && data.reportLanguage !== target) { data.reportLanguage = target; data.reportPreview = ""; }
  }
  document.addEventListener("nutastack-lang", function (e) { sync(e.detail); });
  document.addEventListener("alpine:initialized", function () { if (window.NutaStackI18n) sync(NutaStackI18n.lang()); });
})();
