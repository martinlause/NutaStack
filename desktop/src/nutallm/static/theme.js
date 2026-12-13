// Vor dem ersten Zeichnen laden, damit die Seite nicht kurz im falschen Thema aufblitzt (Standard: dunkel, wie NutaFlow).
(function () {
  try {
    var q = /[?&]theme=(light|dark)/.exec(location.search); // ?theme=light zum Ansehen/Teilen
    var t = q ? q[1] : localStorage.getItem("nutallm_theme");
    if (t === "light" || t === "dark") document.documentElement.setAttribute("data-theme", t);
  } catch (e) { /* ohne localStorage bleibt es dunkel */ }
})();
