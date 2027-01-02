'use strict';
const $=id=>document.getElementById(id);
const I={de:{skip:'Zum Inhalt',home:'Start',projects:'Projekte',about:'Über mich',back:'Zum Projekt',title:'API-Abfragen zusammenstellen.',intro:'Ressource und Filter auswählen, den Aufruf verstehen und ein Codebeispiel kopieren.',noticeTitle:'Nur eine Simulation',notice:'Die Demo nutzt erfundene Daten und verbindet sich nicht mit Prism. Bitte keine Zugangsdaten eingeben.',build:'Abfrage bauen',resource:'Was möchtest du abfragen?',all:'Alle anzeigen',equals:'Ist genau',starts:'Beginnt mit',contains:'Enthält',namePlaceholder:'z. B. web',fields:'Felder auswählen',fieldsHint:'Ohne Auswahl liefert Prism alle verfügbaren Felder.',sort:'Sortierung',noSort:'Keine Sortierung',sortUp:'Name aufsteigend',sortDown:'Name absteigend',limit:'Ergebnisse pro Seite',simulate:'Mit Beispieldaten simulieren',compat:'Gezeigte v4-Optionen hängen von Produkt, Version und Berechtigung ab.',request:'API-Aufruf',placeholder:'Beispieladresse – vor dem Einsatz ersetzen.',pageNote:'Der Aufruf zeigt die erste Seite. Weitere Ergebnisse können weitere Seiten benötigen.',snippet:'Code-Snippet',snippetNote:'Für die Ausführung in deiner eigenen Umgebung.',copy:'Kopieren',results:'Beispielergebnis',empty:'Noch keine Simulation ausgeführt.',demoBadge:'Fiktive Daten',howTitle:'Was zeigt die Demo?',how:'Der Filter und die Feldauswahl werden in den angezeigten API-Aufruf übernommen. Die Tabelle zeigt, wie ein Ergebnis aussehen könnte. Sie prüft weder deine Umgebung noch die Verfügbarkeit eines Endpunkts.',docs:'Mehr in der API Bible →',matched:n=>`${n} ${n===1?'fiktives Ergebnis':'fiktive Ergebnisse'} auf der ersten Seite.`,copied:'Kopiert.',failed:'Kopieren nicht möglich.'},en:{skip:'Skip to content',home:'Home',projects:'Projects',about:'About me',back:'About NutAPI',title:'Build API requests.',intro:'Choose a resource and filter, understand the request and copy a code example.',noticeTitle:'Simulation only',notice:'This demo uses fictional data and does not connect to Prism. Please do not enter credentials.',build:'Build a request',resource:'What would you like to query?',all:'Show all',equals:'Equals',starts:'Starts with',contains:'Contains',namePlaceholder:'e.g. web',fields:'Choose fields',fieldsHint:'Without a selection Prism returns all available fields.',sort:'Sort order',noSort:'No sorting',sortUp:'Name ascending',sortDown:'Name descending',limit:'Results per page',simulate:'Simulate with sample data',compat:'Available v4 options depend on product, version and permissions.',request:'API request',placeholder:'Example address – replace before use.',pageNote:'The request shows the first page. Additional results may require more pages.',snippet:'Code snippet',snippetNote:'For running in your own environment.',copy:'Copy',results:'Example result',empty:'No simulation run yet.',demoBadge:'Fictional data',howTitle:'What does the demo show?',how:'The filter and selected fields are included in the API request. The table illustrates what a result might look like. It does not check your environment or endpoint availability.',docs:'Explore the API Bible →',matched:n=>`${n} fictional ${n===1?'result':'results'} on the first page.`,copied:'Copied.',failed:'Could not copy.'}};
Object.assign(I.de,{preset:'Praxisbeispiel',custom:'Eigene Abfrage',sampleWeb:'VMs mit Namenspräfix',sampleRam:'VMs ab 16 GiB RAM',sampleCategory:'Kategorien nach Schlüssel',sampleTasks:'Tasks nach Vorgang',sampleFiles:'Files-Server suchen',filterField:'Filterfeld',filterValue:'Bedingung',greater:'Mindestens',less:'Höchstens',nameExample:'z. B. web',numberExample:'z. B. 17179869184',categoryExample:'z. B. Umgebung',sortUp:'Aufsteigend',sortDown:'Absteigend',filterNeeded:'Bitte einen gültigen Filterwert eingeben.'});
Object.assign(I.en,{preset:'Practical example',custom:'Custom query',sampleWeb:'VMs by name prefix',sampleRam:'VMs with at least 16 GiB RAM',sampleCategory:'Categories by key',sampleTasks:'Tasks by operation',sampleFiles:'Find file servers',filterField:'Filter field',filterValue:'Condition',greater:'At least',less:'At most',nameExample:'e.g. web',numberExample:'e.g. 17179869184',categoryExample:'e.g. Umgebung',sortUp:'Ascending',sortDown:'Descending',filterNeeded:'Enter a valid filter value.'});
// Resources and field names come from catalog.js, the sample data from lab.js.
const CATALOG=globalThis.NutapiCatalog,FIELDS=CATALOG.fields;
const R=Object.fromEntries(Object.entries(CATALOG.resources).filter(([,r])=>r.target==='Prism Central'));
const label=pair=>window.suiteText?window.suiteText(...pair):lang==='de'?pair[0]:pair[1];
const fieldLabel=key=>FIELDS[key]?label(FIELDS[key]):key;
const nested=(item,path)=>path.split('/').reduce((value,key)=>value?.[key],item);
// The sample data was made on one day. Its dates move along, so that "yesterday" stays yesterday.
const lab=(()=>{
  const {created,data}=globalThis.NutapiLab,shift=Math.floor((Date.now()-Date.parse(created))/864e5)*864e5;
  const move=text=>new Date(Date.parse(text)+shift).toISOString().replace('.000Z','Z');
  return JSON.parse(JSON.stringify(data).replace(/20\d\d-\d\d-\d\dT\d\d:\d\d:\d\dZ/g,move));
})();
const PRESETS={web:['vms','name','startswith','web'],ram:['vms','memorySizeBytes','ge','17179869184'],category:['categories','key','eq','Umgebung'],task:['tasks','operationDescription','contains','VM'],files:['files','name','startswith','files']};
const readPreference = key => { try { return localStorage.getItem(key); } catch { return null; } };
const savePreference = (key, value) => { try { localStorage.setItem(key, value); } catch {} };
const preferredLanguage = window.NutaStackLanguage?.get() || readPreference('nutastack_lang') || readPreference('nutastack-lang') || readPreference('nutastack-language') || navigator.language;
let lang=(/^(de|hes)(-|$)/i).test(preferredLanguage)?'de':'en',codeType='curl',simulated=false;
function updateThemeControl() {
  const dark = document.documentElement.dataset.theme === 'dark';
  $('theme').setAttribute('aria-label', lang === 'de' ? (dark ? 'Helles Design einschalten' : 'Dunkles Design einschalten') : (dark ? 'Use light appearance' : 'Use dark appearance'));
}
document.documentElement.dataset.theme = readPreference('nutastack-theme') || (window.NutaStackLanguage || matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
$('theme').addEventListener('click', () => {
  const theme = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
  document.documentElement.dataset.theme = theme;
  savePreference('nutastack-theme', theme);
  updateThemeControl();
});
function applySuiteLanguage() {
  const language = window.NutaStackLanguage;
  if (!language || !window.suiteText) return;
  const code = language.get();
  if (code !== 'de' && code !== 'en') {
    I[code] = Object.fromEntries(Object.entries(I.en).map(([key, value]) => [
      key, typeof value === 'string' ? window.suiteText(I.de[key], value, code)
        : code === 'hes' ? I.de[key] : value
    ]));
  }
  lang = code;
}
function switchLang(){applySuiteLanguage();updateThemeControl();$('lang').setAttribute('aria-label',lang==='de'?'Switch to English':'Auf Deutsch wechseln');const wasSimulated=simulated;const t=I[lang];document.documentElement.lang=window.NutaStackLanguage?.htmlLang() || lang;document.title=lang!=='de'&&lang!=='hes'?'NutAPI · API simulation | Nutastack':'NutAPI · API-Simulation | Nutastack';$('lang').textContent=lang==='de'?'EN':'DE';document.querySelectorAll('[data-i18n]').forEach(x=>{const value=t[x.dataset.i18n];if(typeof value==='string')x.textContent=value});const selected=$('resource').value,preset=$('preset').value,field=$('filter-field').value,op=$('operator').value,selectedFields=[...$('fields').querySelectorAll('input:checked')].map(x=>x.value);$('resource').replaceChildren(...Object.entries(R).map(([key,r])=>new Option(label(r.label),key)));$('resource').value=selected||'vms';$('preset').replaceChildren(...[['','custom'],['web','sampleWeb'],['ram','sampleRam'],['category','sampleCategory'],['task','sampleTasks'],['files','sampleFiles']].map(([id,label])=>new Option(t[label],id)));$('preset').value=preset;configure(field,op,selectedFields);update();if(wasSimulated)simulate()}
function configure(field,op,selectedFields=[]){
  const t=I[lang],r=R[$('resource').value],choices=Object.keys(r.filters);
  $('filter-label').hidden=$('operator-label').hidden=!choices.length;
  $('filter-field').replaceChildren(...choices.map(key=>new Option(fieldLabel(key),key)));
  if(choices.includes(field))$('filter-field').value=field;
  const numeric=r.filters[$('filter-field').value]==='number';
  const operators=numeric?[['none','all'],['eq','equals'],['ge','greater'],['le','less']]:[['none','all'],['eq','equals'],['startswith','starts'],['contains','contains']];
  $('operator').replaceChildren(...operators.map(([value,name])=>new Option(t[name],value)));
  if(operators.some(([value])=>value===op))$('operator').value=op;
  $('name').type=numeric?'number':'text';
  $('name').min=numeric?'0':'';
  $('name').placeholder=numeric?($('filter-field').value==='memorySizeBytes'?t.numberExample:'4'):$('resource').value==='categories'?t.categoryExample:t.nameExample;
  $('field-group').hidden=!r.select.length;
  $('fields').replaceChildren(...r.select.map(key=>{
    const box=document.createElement('label'),input=document.createElement('input');
    input.type='checkbox';
    input.value=key;
    input.checked=selectedFields.includes(key);
    box.append(input,document.createTextNode(' '+fieldLabel(key)));
    return box;
  }));
  const sort=r.sort[0];
  $('order-label').hidden=!sort;
  $('sort-caption').textContent=sort?(lang==='de'?'Sortieren nach ':'Sort by ')+fieldLabel(sort):t.sort;
}
// The chosen filter, null without one and false while its value is missing or no number.
function condition(){
  const r=R[$('resource').value],op=$('operator').value,field=$('filter-field').value,value=$('name').value;
  if(!Object.keys(r.filters).length||op==='none')return null;
  const numeric=r.filters[field]==='number';
  return !value||(numeric&&!/^\d+$/.test(value))?false:{field,op,value,numeric};
}
const chosenFields=()=>[...$('fields').querySelectorAll('input:checked')].map(x=>x.value);
function request(){
  const r=R[$('resource').value],c=condition(),query=new URLSearchParams(),fields=chosenFields();
  query.set('$page','0');
  query.set('$limit',$('limit').value);
  if(c){
    const literal=c.numeric?c.value:"'"+c.value.replaceAll("'","''")+"'";
    query.set('$filter',['eq','ge','le'].includes(c.op)?`${c.field} ${c.op} ${literal}`:`${c.op}(${c.field},${literal})`);
  }
  if(fields.length)query.set('$select',fields.join(','));
  if(r.sort.length&&$('sort').value)query.set('$orderby',`${r.sort[0]} ${$('sort').value}`);
  return 'https://prism.example.com:9440'+r.path+'?'+query;
}
function snippet(url){let escaped=url.replaceAll("'","'\\''");if(codeType==='curl')return `read -r -p 'Prism user: ' PRISM_USER\nread -r -s -p 'Prism password: ' PRISM_PASSWORD; echo\ncurl --user "$PRISM_USER:$PRISM_PASSWORD" \\\n  --header 'Accept: application/json' \\\n  '${escaped}'`;if(codeType==='python')return `import base64, getpass, json, urllib.request\n\nuser = input("Prism user: ")\npassword = getpass.getpass("Prism password: ")\ntoken = base64.b64encode(f"{user}:{password}".encode()).decode()\nrequest = urllib.request.Request(\n    ${JSON.stringify(url)},\n    headers={"Authorization": "Basic " + token}\n)\nwith urllib.request.urlopen(request) as response:\n    print(json.dumps(json.load(response), indent=2))`;return `$credential = Get-Credential\nInvoke-RestMethod -Method Get \`\n  -Uri '${url.replaceAll("'","''")}' \`\n  -Credential $credential`}
function update(){
  const invalid=condition()===false,text=invalid?I[lang].filterNeeded:'';
  $('name').disabled=$('operator').value==='none';
  $('copy').disabled=invalid;
  $('endpoint').textContent=text||request();
  $('code').textContent=text||snippet(request());
  $('copy-status').textContent='';
  if(simulated){simulated=false;$('results').replaceChildren();$('result-note').textContent=I[lang].empty}
}
const COMPARE={
  eq:(a,b)=>String(a)===b,ge:(a,b)=>Number(a)>=Number(b),le:(a,b)=>Number(a)<=Number(b),
  startswith:(a,b)=>String(a).startsWith(b),contains:(a,b)=>String(a).includes(b),
};
function simulate(){
  const key=$('resource').value,r=R[key],c=condition(),chosen=chosenFields(),sort=r.sort[0];
  if(c===false){$('result-note').textContent=I[lang].filterNeeded;return}
  let rows=c?lab[key].filter(x=>COMPARE[c.op](nested(x,c.field),c.value)):[...lab[key]];
  if(sort&&$('sort').value)rows.sort((a,b)=>String(nested(a,sort)).localeCompare(String(nested(b,sort)))*($('sort').value==='desc'?-1:1));
  rows=rows.slice(0,Number($('limit').value));
  const cell=(tag,text)=>{const node=document.createElement(tag);node.textContent=text;return node};
  const line=(tag,values)=>{const row=document.createElement('tr');row.append(...values.map(value=>cell(tag,value)));return row};
  const table=document.createElement('table'),columns=chosen.length?chosen:r.columns;
  table.createTHead().append(line('th',columns));
  table.createTBody().append(...rows.map(row=>line('td',columns.map(column=>nested(row,column)??'—'))));
  $('results').replaceChildren(table);
  $('result-note').textContent=I[lang].matched(rows.length);
  simulated=true;
}
const stackLanguage = window.NutaStackLanguage;
if (stackLanguage) {
  $('lang').hidden = true;
  window.addEventListener('nutastack-language-change', event => {
    lang = event.detail === 'de' || event.detail === 'hes' ? 'de' : 'en';
    switchLang();
  });
}
$('lang').onclick=()=>{lang=lang==='de'?'en':'de';savePreference('nutastack-lang',lang);savePreference('nutastack-language',lang);switchLang()};$('resource').onchange=()=>{$('preset').value='';$('name').value='';$('sort').value='';configure();update()};$('filter-field').onchange=()=>{$('name').value='';configure($('filter-field').value,'none',[...$('fields').querySelectorAll('input:checked')].map(x=>x.value));update()};$('preset').onchange=()=>{const p=PRESETS[$('preset').value];if(!p)return;$('resource').value=p[0];$('sort').value='';configure(p[1],p[2],p[0]==='vms'?['name','powerState','memorySizeBytes']:[]);$('name').value=p[3];update()};$('operator').onchange=update;$('name').oninput=update;$('fields').onchange=update;$('sort').onchange=update;$('limit').onchange=update;$('simulate').onclick=simulate;document.querySelectorAll('.tab').forEach(btn=>btn.onclick=()=>{codeType=btn.dataset.code;document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b===btn));if(!$('copy').disabled)$('code').textContent=snippet(request())});$('copy').onclick=async()=>{try{await navigator.clipboard.writeText($('code').textContent);$('copy-status').textContent=I[lang].copied}catch{$('copy-status').textContent=I[lang].failed}};switchLang();
