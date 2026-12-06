/* NutaStack Wechsler + Theme (v1) -- identisch in allen Nuta*-Werkzeugen. Einbinden:
   <div id="stackSwitch" data-current="nutaflow"></div> und dann dieses Skript laden   (data-current: nutastack|nutaflow|nutavault|nutaswap|nutadoc|nutallm|nutaaudit)
   Theme: gemeinsamer Schlüssel nutastack_theme (dark|light) für alle Tools auf derselben Domain; Standard dunkel.
   Frühes Setzen gegen Aufblitzen: NutaStack.applyTheme() im <head> aufrufen (dieses Skript dort laden oder die 3 Zeilen unten inlinen). */
(function () {
  'use strict';
  var KEY = 'nutastack_theme', LOOK_KEY = 'nutastack_look', OLD = [];  /* gemeinsames Theme und Design */
  var ICONS = {"nutastack": "<path d=\"M12 3l9 4.5-9 4.5-9-4.5L12 3z\"/><path d=\"M3 12l9 4.5 9-4.5\"/><path d=\"M3 16.5L12 21l9-4.5\"/>", "nutaflow": "<rect x=\"3\" y=\"3\" width=\"7\" height=\"7\" rx=\"1.5\"/><rect x=\"14\" y=\"14\" width=\"7\" height=\"7\" rx=\"1.5\"/><path d=\"M10 6.5h4a3 3 0 0 1 3 3V14\"/>", "nutavault": "<path d=\"M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2z\"/><path d=\"M4 20a2 2 0 0 0 2 2h13v-4\"/><path d=\"M9 8h6M9 12h4\"/>", "nutaswap": "<path d=\"M7 4L3 8l4 4\"/><path d=\"M3 8h13a3 3 0 0 1 3 3\"/><path d=\"M17 20l4-4-4-4\"/><path d=\"M21 16H8a3 3 0 0 1-3-3\"/>", "nutadoc": "<path d=\"M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z\"/><path d=\"M14 3v5h5\"/><path d=\"M9 13h6M9 17h6M9 9h2\"/>", "nutallm": "<path d=\"M21 12a8 8 0 0 1-11.6 7.1L4 20.5l1.4-4.6A8 8 0 1 1 21 12z\"/><path d=\"M9 11.5h.01M12.5 11.5h.01M16 11.5h.01\"/>", "nutaaudit": "<path d=\"M12 3 20 6v5c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z\"/><path d=\"m8.5 12 2.3 2.3 4.8-5\"/>"};
  var TOOLS = [["nutastack", "NutaStack", "Übersicht aller Tools", "/nutastack/"], ["nutaflow", "NutaFlow", "Firewall-Regeln & Diagramme", "/nutaflow/"], ["nutavault", "NutaVault", "Nutanix-Wissen durchsuchen", "/nutavault"], ["nutaswap", "NutaSwap", "Sizer-Konfigurationen umrechnen", "/nutaswap/login"], ["nutadoc", "NutaDoc", "As-Built-Dokumentation", "/nutadoc"], ["nutaview", "NutaView", "AHV-Inventar im Blick", "/nutaview/"], ["nutallm", "NutaLLM", "Support-Assistent", "/nutallm/"], ["nutainference", "NutaInference", "NAI-, Reasoning- & Bildtests", "/nutainference/"], ["nutaaudit", "NutaAudit", "Nutanix-Audit & Findings", "/nutaaudit/"]];
  ICONS.nutaview = '<rect x="3" y="4" width="18" height="15" rx="2"/><path d="M7 9h4M7 13h6M16 9h2M16 13h2M8 22h8"/>';
  ICONS.nutainference = '<path d="m13 2-9 12h7l-1 8 10-13h-7z"/>';
  function get() { try { var v = localStorage.getItem(KEY); if (!v) { for (var i = 0; i < OLD.length && !v; i++) v = localStorage.getItem(OLD[i]); } return v === 'light' ? 'light' : 'dark'; } catch (e) { return 'dark'; } }
  function apply(t) { document.documentElement.setAttribute('data-theme', t); var m = document.querySelector('meta[name="color-scheme"]'); if (m) m.content = t; }
  function set(t) { try { localStorage.setItem(KEY, t); } catch (e) { } apply(t); document.dispatchEvent(new CustomEvent('nutastack-theme', { detail: t })); }
  function toggle() { var n = get() === 'light' ? 'dark' : 'light'; if (n === 'light' && getLook() === 'neo') setLook('classic'); set(n); return n; }
  function getLook() { try { return localStorage.getItem(LOOK_KEY) === 'classic' ? 'classic' : 'neo'; } catch (e) { return 'neo'; } }
  function applyLook(look) { document.documentElement.setAttribute('data-look', look); }
  function setLook(look) { look = look === 'classic' ? 'classic' : 'neo'; if (look === 'neo' && get() === 'light') set('dark'); try { localStorage.setItem(LOOK_KEY, look); } catch (e) { } applyLook(look); document.dispatchEvent(new CustomEvent('nutastack-look', { detail: look })); return look; }
  function toggleLook() { return setLook(getLook() === 'neo' ? 'classic' : 'neo'); }
  function mark(id, size) {
    var u = 'g' + Math.random().toString(36).slice(2, 7);
    return '<svg class="ns-mark" viewBox="0 0 48 48" width="' + size + '" height="' + size + '" aria-hidden="true" focusable="false"><defs><linearGradient id="' + u + 'a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2dd4bf"/><stop offset=".55" stop-color="#38bdf8"/><stop offset="1" stop-color="#a78bfa"/></linearGradient><linearGradient id="' + u + 'b" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#101a2e"/><stop offset="1" stop-color="#0a1020"/></linearGradient></defs><rect x="1.5" y="1.5" width="45" height="45" rx="13" fill="url(#' + u + 'b)" stroke="url(#' + u + 'a)" stroke-width="1.6"/><g transform="translate(12 12)" fill="none" stroke="url(#' + u + 'a)" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">' + ICONS[id] + '</g></svg>';
  }
  function render(host) {
    var cur = host.getAttribute('data-current') || '';
    var items = TOOLS.map(function (t) {
      var inner = mark(t[0], 30) + '<span>' + t[1] + '<small>' + t[2] + '</small></span>';
      return t[0] === cur ? '<span class="ns-switch-item current" aria-current="page">' + inner + '</span>' : '<a class="ns-switch-item" href="' + t[3] + '">' + inner + '</a>';
    }).join('');
    host.className = (host.className + ' ns-switch').trim();
    host.innerHTML = '<button type="button" class="ns-switch-btn" id="stackSwitchBtn" aria-haspopup="true" aria-expanded="false">' + mark('nutastack', 24) + '<span>NutaStack</span><span aria-hidden="true">\u25be</span></button>' +
      '<div class="ns-switch-menu" id="stackSwitchMenu" hidden role="menu"><div class="ns-switch-label">NutaStack</div>' + items + '</div>';
    var btn = host.querySelector('#stackSwitchBtn'), menu = host.querySelector('#stackSwitchMenu');
    function open(o) { menu.hidden = !o; btn.setAttribute('aria-expanded', String(o)); }
    btn.addEventListener('click', function (e) { e.stopPropagation(); open(menu.hidden); });
    document.addEventListener('click', function (e) { if (!host.contains(e.target)) open(false); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') open(false); });
  }
  window.NutaStack = { getTheme: get, setTheme: set, toggleTheme: toggle, applyTheme: function () { apply(get()); },
    getLook: getLook, setLook: setLook, toggleLook: toggleLook, applyLook: function () { applyLook(getLook()); }, mark: mark, tools: TOOLS };
  if (getLook() === 'neo' && get() === 'light') set('dark');
  apply(get()); applyLook(getLook());
  function initLookButton() {
    var actions = document.querySelector('body.ns .ns-actions');
    if (!actions || document.getElementById('nsLookToggle')) return;
    var btn = document.createElement('button');
    btn.type = 'button'; btn.id = 'nsLookToggle'; btn.className = 'ns-btn secondary small ns-look-toggle';
    function paint() {
      var classic = getLook() === 'classic';
      var lang = window.NutaStackI18n && NutaStackI18n.lang ? NutaStackI18n.lang() : 'de';
      var labels = {de:['Neues Design','Klassisch','Neues Design aktivieren','Klassisches Design aktivieren'],
        en:['New design','Classic','Activate new design','Activate classic design'],
        zh:['新版设计','经典设计','启用新版设计','启用经典设计']};
      var words = labels[lang] || labels.de;
      btn.textContent = words[classic ? 0 : 1];
      btn.setAttribute('aria-label', words[classic ? 2 : 3]);
      btn.setAttribute('title', words[classic ? 2 : 3]);
      btn.setAttribute('aria-pressed', String(classic));
    }
    btn.addEventListener('click', function () { toggleLook(); paint(); });
    document.addEventListener('nutastack-look', paint);
    document.addEventListener('nutastack-lang', paint);
    var before = actions.querySelector('#themeToggle, #theme, .theme-btn');
    actions.insertBefore(btn, before || actions.firstChild);
    paint();
  }
  function initProductLabs() {
    var host = document.getElementById('stackSwitch');
    var current = host && host.getAttribute('data-current');
    var supported = ['nutavault','nutaswap','nutadoc','nutallm','nutaaudit'];
    if (!current || supported.indexOf(current) < 0 || document.getElementById('nsLabsDrawer')) return;
    var names = {nutavault:'Quellen & Kommandos',nutaswap:'Sizing-Vergleich',nutadoc:'Dokument-Workflow',nutallm:'Aufgaben-Canvas',nutaaudit:'Audit-Steuerung'};
    var actions = document.querySelector('body.ns .ns-actions'); if (!actions) return;
    var trigger = document.createElement('button'); trigger.type='button'; trigger.className='ns-btn secondary small ns-labs-trigger'; trigger.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M4 5h16M4 12h16M4 19h16"/><circle cx="8" cy="5" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="10" cy="19" r="2"/></svg><span>Lab</span>'; trigger.setAttribute('aria-expanded','false'); trigger.setAttribute('aria-controls','nsLabsDrawer');
    var backdrop=document.createElement('div');backdrop.className='ns-labs-backdrop';backdrop.hidden=true;
    var drawer=document.createElement('aside');drawer.id='nsLabsDrawer';drawer.className='ns-labs-drawer';drawer.setAttribute('role','dialog');drawer.setAttribute('aria-modal','true');drawer.setAttribute('aria-labelledby','nsLabsTitle');
    drawer.innerHTML='<div class="ns-labs-head"><div><h2 id="nsLabsTitle">'+names[current]+'</h2><p>Zwei neue Arbeitsansichten · NutaStack Lab</p></div><button type="button" class="ns-btn secondary small" data-labs-close aria-label="Lab schließen">Schließen</button></div><div id="nsLabsContent"></div>';
    document.body.append(backdrop,drawer);actions.insertBefore(trigger,actions.firstChild);
    function esc(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
    function cards(items){return '<div class="ns-labs-grid">'+items.map(function(x){return '<div class="ns-labs-card"><b>'+esc(x[0])+'</b><small>'+esc(x[1])+'</small></div>'}).join('')+'</div>'}
    function text(el){return el&&el.textContent.trim()}
    function section(title,body){return '<section class="ns-labs-section"><h3>'+title+'</h3>'+body+'</section>'}
    function vault(){var links=[].slice.call(document.querySelectorAll('.ns-rail a')).map(function(a){return [text(a),a.getAttribute('href')]});var sources=[].slice.call(document.querySelectorAll('main article a,main .result a,main h2')).slice(0,8).map(function(a){return [text(a)||'Quelle',a.tagName==='A'?'Verlinkte Wissensquelle':'Ergebnisbereich']});return section('Command Center','<input class="ns-labs-command" id="nsLabCommand" type="search" placeholder="Suche, Mining oder Aktivität öffnen …" aria-label="NutaVault Command Center">'+cards(links))+section('Quellen-Landkarte',cards((sources.length?sources:[['Noch keine Quellen','Suche oder RAG-Frage starten'],['Antwortpfad','Frage → Treffer → Evidenz → Antwort']])))}
    function swap(){var values=[].slice.call(document.querySelectorAll('main select')).map(function(s){return [s.previousElementSibling&&text(s.previousElementSibling)||s.name||'Auswahl',s.options[s.selectedIndex]&&text(s.options[s.selectedIndex])||'—']});var preview=text(document.querySelector('#preview,.preview,[data-preview]'))||'Vorschau berechnen, um Kapazität und Risiken zu sehen.';return section('Before / After Rack',cards(values.length?values:[['Quelle','Szenario wählen'],['Ziel','Hersteller wählen']]))+section('Entscheidungsband',cards([['Kapazität',preview.slice(0,90)],['Sicherheit','Übernahme bleibt bis zur Bestätigung eine Vorschau']]))}
    function doc(){var hs=[].slice.call(document.querySelectorAll('main h2')).filter(function(h){return h.offsetParent!==null}).map(function(h,i){return [String(i+1).padStart(2,'0')+' · '+text(h),'Aktueller Workflow-Schritt']});var all=[].slice.call(document.querySelectorAll('main h2,main h3')).slice(0,12).map(function(h,i){return [String(i+1).padStart(2,'0'),text(h)]});return section('Collector-Timeline',cards(hs.length?hs:[['01 · Start','Datenquelle oder Snapshot wählen']]))+section('Dokument-Navigator',cards(all))}
    function llm(){var stages=[].slice.call(document.querySelectorAll('.telemetry-stage')).map(function(x){return [text(x),x.classList.contains('active')?'Aktiv':'Bereit']});var cluster=document.querySelector('#clusterSel'),meta=text(document.querySelector('#meta'))||'Live';var messages=[].slice.call(document.querySelectorAll('#messages .message,#messages article')).slice(-3).map(function(m){return ['Gespräch',text(m).slice(0,110)]});return section('Aufgaben-Canvas',cards(stages.length?stages:[['Anfrage','Bereit'],['Wissen','Bereit'],['Antwort','Bereit']]))+section('Kontext-Pfad',cards([[cluster&&cluster.options[cluster.selectedIndex]?text(cluster.options[cluster.selectedIndex]):'Kein Cluster','Aktiver Infrastrukturkontext'],[meta,'Modell und Gateway']].concat(messages)))}
    function audit(){var fs=[].slice.call(document.querySelectorAll('.finding'));var sev=function(n){return fs.filter(function(f){return f.classList.contains(n)}).length};var board='<div class="ns-labs-board"><div class="ns-labs-column"><strong>Neu · '+fs.length+'</strong>'+fs.slice(0,3).map(function(f){return '<div class="ns-labs-card">'+esc(text(f.querySelector('h4')))+'</div>'}).join('')+'</div><div class="ns-labs-column"><strong>Geprüft · 0</strong><small>Findings hierhin übernehmen</small></div><div class="ns-labs-column"><strong>Geplant · 0</strong><small>Maßnahmen vorbereiten</small></div></div>';var rows=[].slice.call(document.querySelectorAll('.coverage-row')).map(function(r){var parts=r.querySelectorAll('span'),pct=r.querySelector('.bar i')&&r.querySelector('.bar i').style.width||'0%';return '<div class="ns-labs-row"><span>'+esc(text(parts[0]))+'</span><span>'+esc(text(parts[1]))+'</span><div class="ns-labs-meter" style="grid-column:1/-1"><i style="width:'+pct+'"></i></div></div>'}).join('');return section('Remediation Board',board)+section('Coverage-Matrix','<div class="ns-labs-matrix">'+(rows||'<small>Snapshot laden, um die Matrix zu füllen.</small>')+'</div>')}
    function render(){var fn={nutavault:vault,nutaswap:swap,nutadoc:doc,nutallm:llm,nutaaudit:audit}[current];document.getElementById('nsLabsContent').innerHTML=fn();var cmd=document.getElementById('nsLabCommand');if(cmd)cmd.addEventListener('input',function(){var q=cmd.value.toLowerCase();drawer.querySelectorAll('.ns-labs-card').forEach(function(c){c.hidden=q&&!c.textContent.toLowerCase().includes(q)})});}
    function open(on){if(on)render();drawer.classList.toggle('open',on);backdrop.hidden=!on;trigger.setAttribute('aria-expanded',String(on));if(on)drawer.querySelector('[data-labs-close]').focus();else trigger.focus()}
    trigger.addEventListener('click',function(){open(true)});backdrop.addEventListener('click',function(){open(false)});drawer.querySelector('[data-labs-close]').addEventListener('click',function(){open(false)});document.addEventListener('keydown',function(e){if(e.key==='Escape'&&drawer.classList.contains('open'))open(false)});
  }

  function init() { var h = document.getElementById('stackSwitch'); if (h) render(h); initLookButton(); initProductLabs(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
