/* Die Dokumentsprache folgt der gewaehlten Oberflaechensprache (Deutsch/English/Español/中文); danach bleibt sie frei waehlbar.
   Gesammelte Daten, Kundennamen und eigene Texte werden von der Sprachumschaltung nie angefasst (nur exakte Treffer). */
(function () {
  var MAP = { de: "de", hes: "de", en: "en", es: "es", zh: "zh" };
  function sync(lang) {
    var target = MAP[lang];
    var root = document.querySelector("[x-data]");
    if (!target || !root || !window.Alpine || !Alpine.$data) return;
    var data = Alpine.$data(root);
    if (data && data.reportLanguage !== target) { data.reportLanguage = target; data.reportPreview = ""; }
  }
  document.addEventListener("nutastack-lang", function (e) { sync(e.detail); });
  document.addEventListener("alpine:initialized", function () { if (window.NutaStackI18n) sync(NutaStackI18n.lang()); });
})();
