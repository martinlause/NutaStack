/* NutaStack Sprachumschaltung (v1) -- identisch in allen Nuta*-Werkzeugen (Kit, Quelle: NutaStack/design/).
   Gleiches Prinzip wie NutaFlow: deutsche Originaltexte sind die Schlüssel, die Oberfläche bleibt Deutsch
   und wird im Browser per Wörterbuch umgeschrieben (Textknoten + title/placeholder/aria-label/alt).
   Einbinden: nach nutastack-switch.js als Skript laden (bei Inline-Einbettung darf hier kein schliessendes Skript-Tag stehen)
   und danach je Werkzeug eine Wörterbuch-Datei:  NutaStackI18n.register('en', {"Deutsch": "English", ...});
   Wörterbuch-Schlüssel:
     - ganzer Textknoten (getrimmt):        "Speichern": "Save"
     - mit Platzhaltern {0} {1} ...:         "{0} von {1} Lizenzen aktiv": "{0} of {1} licenses active"
   - Teilstring (Schluessel beginnt mit ~):  "~ · Quelle: ": " · Source: "   (fuer in JS zusammengesetzte Texte; laengster Treffer zuerst)
   Gespeichert wird die Wahl unter nutastack_lang (gemeinsam für alle Tools derselben Domain).
   In der Auswahl erscheinen nur Sprachen, für die mindestens ein Wörterbuch registriert wurde;
   fehlt ein Schlüssel, fällt eine Sprache auf Englisch zurück, Deutsch bleibt Original.
   Auswahlfeld: ein Element mit id nsLang in den Kopfbereich legen; fehlt es, hängt die Engine es hinter #stackSwitch. */
(function () {
  'use strict';
  var KEY = 'nutastack_lang';
  var CATALOG = [["de", "Deutsch", "de-DE"], ["en", "English", "en-GB"], ["zh", "中文", "zh-CN"],
    ["fr", "Français", "fr-FR"], ["es", "Español", "es-ES"], ["it", "Italiano", "it-IT"], ["pt", "Português", "pt-PT"],
    ["nl", "Nederlands", "nl-NL"], ["pl", "Polski", "pl-PL"], ["cs", "Čeština", "cs-CZ"], ["sv", "Svenska", "sv-SE"],
    ["da", "Dansk", "da-DK"], ["fi", "Suomi", "fi-FI"], ["el", "Ελληνικά", "el-GR"], ["ro", "Română", "ro-RO"],
    ["hu", "Magyar", "hu-HU"], ["tr", "Türkçe", "tr-TR"], ["ru", "Русский", "ru-RU"], ["uk", "Українська", "uk-UA"],
    ["hes", "Hessisch", "de-DE"]];
  var HTML_LANG = { hes: 'de' };
  var SKIP = { SCRIPT: 1, STYLE: 1 };
  var ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];
  var dicts = {};       /* lang -> {schluessel: text} */
  var patterns = {};    /* lang -> [[RegExp, Vorlage, Schluessel]] */
  var subs = {};        /* lang -> [[Teilstring, Ersatz]], laengste zuerst */
  var lang = 'de';
  var listeners = [];
  var skipSel = [];     /* CSS-Selektoren, deren Inhalt nie uebersetzt wird (z. B. Chat-Antworten, Nutzerdaten) */

  function codes() { return CATALOG.map(function (c) { return c[0]; }); }
  function available() { return CATALOG.filter(function (c) { return c[0] === 'de' || dicts[c[0]]; }); }
  /* Feste Sprache einer exportierten Datei: <html data-ns-lang="en"> gewinnt gegen die gespeicherte Wahl (kein Auswahlfeld noetig). */
  function fixed() { var v = document.documentElement && document.documentElement.getAttribute('data-ns-lang'); return v && codes().indexOf(v) >= 0 ? v : null; }
  function read() { var f = fixed(); if (f) return f; try { var v = window.NutaStackLanguage?.get() || localStorage.getItem(KEY); return v && codes().indexOf(v) >= 0 ? v : 'de'; } catch (e) { return 'de'; } }
  function norm(s) { return s.replace(/\s+/g, ' ').trim(); }
  function esc(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function register(code, dict) {
    var d = dicts[code] = dicts[code] || {};
    var p = patterns[code] = patterns[code] || [];
    Object.keys(dict).forEach(function (raw) {
      if (raw.charAt(0) === '~') {
        var sl = subs[code] = subs[code] || [], sk = raw.slice(1);
        if (/\{\d+\}/.test(sk)) {   /* Teilstring mit Platzhaltern: globaler Regex-Treffer (fuer feste Saetze innerhalb laengerer Texte) */
          var sorder = (sk.match(/\{(\d+)\}/g) || []).map(function (m) { return +m.slice(1, -1); });
          sl.push([sk, dict[raw], new RegExp(esc(sk).replace(/\\\{(\d+)\\\}/g, '([\\s\\S]*?)'), 'g'), sorder]);
        } else sl.push([sk, dict[raw]]);
        sl.sort(function (a, b) { return b[0].length - a[0].length; });
        return;
      }
      var k = norm(raw);
      d[k] = dict[raw];
      if (/\{\d+\}/.test(k)) {
        var re = esc(k).replace(/\\\{(\d+)\\\}/g, '(.*?)');
        /* Platzhalterreihenfolge der Vorlage merken: {1} vor {0} im Schluessel ist erlaubt */
        var order = (k.match(/\{(\d+)\}/g) || []).map(function (m) { return +m.slice(1, -1); });
        p.push([new RegExp('^' + re + '$'), dict[raw], order]);
      }
    });
    if (window.__nsLangReady) { buildSelect(); apply(document.body); }
  }

  function lookup(code, s) {
    var d = dicts[code], hit;
    if (d && (hit = d[s]) !== undefined) return hit;
    var p = patterns[code];
    if (p) for (var i = 0; i < p.length; i++) {
      var m = p[i][0].exec(s);
      if (m) {
        var vals = {};
        p[i][2].forEach(function (n, idx) { vals[n] = m[idx + 1]; });
        return p[i][1].replace(/\{(\d+)\}/g, function (_, n) { return vals[+n] !== undefined ? vals[+n] : ''; });
      }
    }
    return undefined;
  }

  function substitute(code, s) {
    var sl = subs[code]; if (!sl) return s;
    for (var i = 0; i < sl.length; i++) {
      var e = sl[i];
      if (e[2]) {
        e[2].lastIndex = 0;
        s = s.replace(e[2], function () {
          var m = arguments, vals = {};
          e[3].forEach(function (n, idx) { vals[n] = m[idx + 1]; });
          return e[1].replace(/\{(\d+)\}/g, function (_, n) { return vals[+n] !== undefined ? vals[+n] : ''; });
        });
      } else if (s.indexOf(e[0]) >= 0) s = s.split(e[0]).join(e[1]);
    }
    return s;
  }
  /* Uebersetzt in der Sprache code: erst ganzer Text, dann Platzhalter-Muster, dann Teilstrings. */
  function tIn(code, s) {
    if (code === 'de' || typeof s !== 'string' || !s) return s;
    var lead = s.match(/^\s*/)[0], trail = s.match(/\s*$/)[0], core = norm(s);
    if (!core) return s;
    var r = lookup(code, core);
    if (r === undefined && code !== 'en' && code !== 'hes') r = lookup('en', core);
    if (r !== undefined) return lead + r + trail;
    var u = substitute(code, s);
    if (u === s && code !== 'en' && code !== 'hes') u = substitute('en', s);
    return u;
  }
  /* Uebersetzt einen Text (auch mit fuehrendem/folgendem Leerraum). Deutsch -> unveraendert. */
  function t(s) { return tIn(lang, s); }

  function textNode(node) {
    if (node.parentNode && node.parentNode.nodeName === 'TEXTAREA') return;  /* Eingaben/Standardtext nie anfassen, nur placeholder */
    var cur = node.nodeValue;
    if (cur !== node.__nsLast) node.__nsOrig = cur;
    var next = t(node.__nsOrig);
    if (next !== cur) node.nodeValue = next;
    node.__nsLast = next;
  }
  function attr(el, a) {
    if (!el.hasAttribute(a)) return;
    var ok = '__nsO_' + a, lk = '__nsL_' + a, cur = el.getAttribute(a);
    if (cur !== el[lk]) el[ok] = cur;
    var next = t(el[ok]);
    if (next !== cur) el.setAttribute(a, next);
    el[lk] = next;
  }
  function skipped(el) { for (var i = 0; i < skipSel.length; i++) { try { if (el.matches(skipSel[i])) return true; } catch (e) { } } return false; }
  function apply(root) {
    root = root || document.body; if (!root) return;
    paused = true;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: function (n) {
        if (n.nodeType === 1 && (SKIP[n.tagName] || n.hasAttribute('data-no-i18n') || n.id === 'nsLangSel' || skipped(n))) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var n;
    while ((n = w.nextNode())) { if (n.nodeType === 3) textNode(n); else ATTRS.forEach(function (a) { attr(n, a); }); }
    var title = document.querySelector('title');
    if (title) textNode(title.firstChild || title.appendChild(document.createTextNode('')));
    document.documentElement.setAttribute('lang', HTML_LANG[lang] || (lang === 'zh' ? 'zh-CN' : lang));
    paused = false;
  }

  var paused = false, queued = false;
  function queue() { if (paused || queued || lang === 'de') return; queued = true; requestAnimationFrame(function () { queued = false; apply(document.body); }); }

  function buildSelect() {
    var host = document.getElementById('nsLang');
    if (!host) {
      var sw = document.getElementById('stackSwitch');
      if (!sw || !sw.parentNode) return;
      host = document.createElement('span'); host.id = 'nsLang'; sw.parentNode.insertBefore(host, sw.nextSibling);
    }
    if (fixed()) { host.style.display = 'none'; return; }
    var opts = window.NutaStackLanguage ? CATALOG : available();
    host.className = 'ns-lang';
    host.setAttribute('data-no-i18n', '');
    host.innerHTML = '<select id="nsLangSel" aria-label="Language" title="Language">' + opts.map(function (c) {
      return '<option value="' + c[0] + '"' + (c[0] === lang ? ' selected' : '') + '>' + c[1] + '</option>';
    }).join('') + '</select>';
    host.firstChild.addEventListener('change', function (e) { setLang(e.target.value); });
    host.style.display = opts.length > 1 ? '' : 'none';
  }

  function setLang(code, persist) {
    if (fixed()) return;
    if (persist !== false && window.NutaStackLanguage) { window.NutaStackLanguage.set(code); return; }
    lang = codes().indexOf(code) >= 0 ? code : 'de';
    try { if (persist !== false) localStorage.setItem(KEY, lang); } catch (e) { }
    var sel = document.getElementById('nsLangSel'); if (sel) sel.value = lang;
    apply(document.body);
    listeners.forEach(function (f) { try { f(lang); } catch (e) { } });
    document.dispatchEvent(new CustomEvent('nutastack-lang', { detail: lang }));
  }
  function locale() { for (var i = 0; i < CATALOG.length; i++) if (CATALOG[i][0] === lang) return CATALOG[i][2]; return 'de-DE'; }

  lang = read();
  window.addEventListener('nutastack-language-change', function (e) {
    if (e.detail !== lang) setLang(e.detail, false);
  });
  window.addEventListener('storage', function (e) {
    if (e.key === KEY && codes().indexOf(e.newValue) >= 0 && e.newValue !== lang) setLang(e.newValue, false);
  });
  window.NutaStackI18n = {
    register: register, t: t, tIn: tIn, skip: function (sel) { skipSel.push(sel); }, lang: function () { return lang; }, setLang: setLang, locale: locale,
    onChange: function (f) { listeners.push(f); }, catalog: CATALOG, available: available,
    /* Word-Schrift fuer CJK (Montserrat hat keine chinesischen Zeichen), wie NutaFlow FT() */
    font: function (name) { return lang === 'zh' ? { ascii: name, hAnsi: name, cs: name, eastAsia: 'Microsoft YaHei' } : name; }
  };

  function init() {
    window.__nsLangReady = true;
    buildSelect();
    apply(document.body);
    if (document.body) new MutationObserver(queue).observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();

/* ---- Gemeinsames Kit-Wörterbuch: Texte, die in jedem Werkzeug vorkommen (Wechsler, Theme-Knopf, Sitzung) ---- */
window.NutaStackI18n.register('en', {
  "Übersicht aller Tools": "Overview of all tools", "Firewall-Regeln & Diagramme": "Firewall rules & diagrams",
  "Nutanix-Wissen durchsuchen": "Search Nutanix knowledge", "Sizer-Konfigurationen umrechnen": "Convert Sizer configurations",
  "As-Built-Dokumentation": "As-built documentation", "Support-Assistent": "Support assistant",
  "Hell / Dunkel": "Light / Dark", "Zwischen hellem und dunklem Design wechseln": "Switch between light and dark theme",
  "Auf Dark Mode umstellen": "Switch to dark mode", "Auf Light Mode umstellen": "Switch to light mode",
  "Anmelden": "Sign in", "Abmelden": "Sign out", "Schließen": "Close", "Speichern": "Save", "Abbrechen": "Cancel",
  "Löschen": "Delete", "Suchen": "Search", "Laden…": "Loading…", "Fehler": "Error"
});
window.NutaStackI18n.register('zh', {
  "Übersicht aller Tools": "所有工具总览", "Firewall-Regeln & Diagramme": "防火墙规则与图表",
  "Nutanix-Wissen durchsuchen": "搜索 Nutanix 知识", "Sizer-Konfigurationen umrechnen": "转换 Sizer 配置",
  "As-Built-Dokumentation": "竣工（As-Built）文档", "Support-Assistent": "支持助手",
  "Hell / Dunkel": "浅色 / 深色", "Zwischen hellem und dunklem Design wechseln": "在浅色与深色主题之间切换",
  "Auf Dark Mode umstellen": "切换到深色模式", "Auf Light Mode umstellen": "切换到浅色模式",
  "Anmelden": "登录", "Abmelden": "退出登录", "Schließen": "关闭", "Speichern": "保存", "Abbrechen": "取消",
  "Löschen": "删除", "Suchen": "搜索", "Laden…": "加载中…", "Fehler": "错误"
});
