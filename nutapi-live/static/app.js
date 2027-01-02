const $=id=>document.getElementById(id);
// Resources and field names come from /nutapi/catalog.js, which the simulation and nutapi.py read too.
const catalog=globalThis.NutapiCatalog.resources;
const fieldName=key=>globalThis.NutapiCatalog.fields[key]?.[0]||key;
let items=[];
function filters(){return [...$('filters').children].map(row=>({field:row.querySelector('.field').value,op:row.querySelector('.op').value,value:row.querySelector('.value').value})).filter(f=>f.value!=='')}
function options(){return {resource:$('resource').value,filters:filters(),fields:[...$('fields').querySelectorAll('input:checked')].map(x=>x.value),order:$('order').value,limit:Number($('limit').value),all_pages:$('all-pages').checked,snapshot_name:$('snapshot-name').value}}
function params(o){
  const r=catalog[o.resource],q=new URLSearchParams();
  q.set('$page','0');
  q.set('$limit',String(o.limit));
  const clauses=o.filters.map(f=>{
    const value=r.filters[f.field]==='number'?f.value:"'"+f.value.replaceAll("'","''")+"'";
    return ['eq','ge','le'].includes(f.op)?`${f.field} ${f.op} ${value}`:`${f.op}(${f.field},${value})`;
  });
  if(clauses.length)q.set('$filter',clauses.join(' and '));
  if(o.fields.length)q.set('$select',o.fields.join(','));
  if(o.order)q.set('$orderby',o.order);
  return q.toString();
}
// The address as it is built, or as it was really asked once an answer is there.
let asked='';
function endpoint(){
  const r=catalog[$('resource').value],host=$('url').value.replace(/\/$/,'')||'https://prism.example.com:9440';
  return host+(asked||r.path+(r.target==='Prism Central'?'?'+params(options()):''));
}
function showPath(){
  document.getElementById("json-path")?.remove();
  items=[];
  asked='';
  $('download').disabled=true;
  $('count').textContent='Noch keine Abfrage ausgeführt.';
  $('table').textContent='Hier erscheinen die Ergebnisse deiner Abfrage.';
  $('json').textContent='';
  $('endpoint').textContent=endpoint();
  const key=$('resource').value,r=catalog[key];
  $('explain').textContent=r.target==='Prism Element'?'Legacy-v2-Abfrage direkt am Cluster. Andere Recovery-Point-Typen sind nicht enthalten.'
    :!Object.keys(r.filters).length?'Für diese Ressource ist noch kein Filter hinterlegt. Version und Produktverfügbarkeit prüfen.'
    :key==='vms'?'Filter, Feldauswahl und Sortierung werden an Prism gesendet. Der Aufruf zeigt Seite 0.'
    :key==='tasks'?'Die Vorgangsbeschreibung wird direkt in Prism gefiltert; ein allgemeines Namensfeld ist für Tasks nicht dokumentiert.'
    :'Der Namensfilter wird direkt an Prism gesendet. Der Aufruf zeigt Seite 0.';
}
function update(){
  const target=$('target').value;
  $('resource').replaceChildren(...Object.entries(catalog).filter(([,r])=>r.target===target).map(([key,r])=>new Option(r.label[0],key)));
  onResource();
}
function onResource(){
  const r=catalog[$('resource').value],snapshot=r.target==='Prism Element',filterable=Object.keys(r.filters).length>0;
  $('filters').replaceChildren();
  $('builder').hidden=!filterable;
  $('snapshot-filter').hidden=!snapshot;
  $('vm-fields').hidden=!r.select.length;
  $('vm-order').hidden=!r.sort.length;
  $('fields').replaceChildren(...r.select.map(key=>{
    const box=document.createElement('label'),input=document.createElement('input');
    box.className='check';
    input.type='checkbox';
    input.value=key;
    box.append(input,document.createTextNode(fieldName(key)));
    return box;
  }));
  $('order').replaceChildren(new Option('—',''),...r.sort.flatMap(key=>[new Option(key+' ↑',key+' asc'),new Option(key+' ↓',key+' desc')]));
  $('paging').hidden=snapshot;
  if(filterable)addFilter();else showPath();
}
$('target').onchange=update;$('resource').onchange=onResource;$('url').oninput=showPath;$('order').onchange=showPath;$('limit').onchange=showPath;$('all-pages').onchange=showPath;$('fields').onchange=showPath;$('snapshot-name').oninput=showPath;
function addFilter(){if($('filters').children.length>=5)return;const kinds=catalog[$('resource').value].filters;let row=document.createElement('div');row.className='filter-row';row.innerHTML='<label>Feld<select class="field"></select></label><label>Vergleich<select class="op"></select></label><label>Wert<input class="value" placeholder="Wert eingeben"></label><button type="button" class="remove" aria-label="Bedingung entfernen">×</button>';function ops(){let isName=kinds[row.querySelector('.field').value]==='text';row.querySelector('.op').replaceChildren(...(isName?[["eq","ist genau"],["startswith","beginnt mit"],["contains","enthält"]]:[["eq","ist gleich"],["ge","mindestens"],["le","höchstens"]]).map(([v,t])=>new Option(t,v)));row.querySelector('.value').type=isName?'text':'number';row.querySelector('.value').min=isName?'':'0';showPath()}row.querySelector('.field').replaceChildren(...Object.keys(kinds).map(key=>new Option(fieldName(key),key)));row.querySelector('.field').onchange=ops;row.querySelector('.op').onchange=showPath;row.querySelector('.value').oninput=showPath;row.querySelector('.remove').onclick=()=>{row.remove();showPath()};$('filters').append(row);ops()}
$('add-filter').onclick=addFilter;update();
function nested(item,key){return key.split('/').reduce((v,k)=>v?.[k],item)}
function render(){document.getElementById("json-path")?.remove(); $('count').textContent=`${items.length} Objekte angezeigt`; $('json').textContent=JSON.stringify(items,null,2);$('table').replaceChildren();if(!items.length){$('table').textContent='Keine passenden Objekte.';return}let keys=options().fields;if(!keys.length)keys=catalog[$('resource').value].columns.filter(k=>items.some(x=>nested(x,k)!=null));if(!keys.length)keys=Object.keys(items[0]).slice(0,6);const table=document.createElement('table'),thead=document.createElement('thead'),tr=document.createElement('tr');for(const key of keys){const th=document.createElement('th');th.textContent=fieldName(key);tr.append(th)}thead.append(tr);table.append(thead);const body=document.createElement('tbody');for(const [index,item] of items.entries()){const row=document.createElement('tr');for(const key of keys){const cell=document.createElement('td'),val=nested(item,key);cell.textContent=typeof val==='object'&&val!==null?JSON.stringify(val):String(val??'—');cell.tabIndex=0;
cell.setAttribute('role','button');
const path='/'+index+'/'+key.split('/').map(k=>k.replaceAll('~','~0')).join('/');
cell.title=path;
cell.onclick=()=>{
  const detail=document.getElementById('json-path') || document.createElement('div');
  detail.id='json-path';
  const label=document.createElement('code');
  label.textContent=path+' = '+(JSON.stringify(val)??'—');
  const copy=document.createElement('button');
  copy.type='button'; copy.textContent='JSON Pointer kopieren';
  copy.onclick=async()=>{try{await navigator.clipboard.writeText(path);copy.textContent='Kopiert';}catch{copy.textContent=path;}};
  detail.replaceChildren(label,copy);
  $('table').before(detail);
  for(const old of $('table').querySelectorAll('[aria-current]'))old.removeAttribute('aria-current');
  cell.setAttribute('aria-current','true');
  const pre=$('json');
  const lines=JSON.stringify(items,null,2).split('\n');
  let current=-1,matched=false;
  const stack=[];
  const fragment=document.createDocumentFragment();
  for(const line of lines){
    if(/^  \{$/.test(line))current++;
    const pair=line.match(/^( +)("(?:[^"\\]|\\.)*"):/);
    let node=document.createTextNode(line+'\n');
    if(current===index && pair && !matched){
      const depth=pair[1].length/2-2;
      if(depth>=0){
        stack.length=depth;stack.push(JSON.parse(pair[2]));
        if(stack.join('/')===key){
          node=document.createElement('mark');node.textContent=line+'\n';matched=true;
        }
      }
    }
    fragment.append(node);
  }
  pre.replaceChildren(fragment);
  $('json-tab').click();
  requestAnimationFrame(()=>pre.querySelector('mark')?.scrollIntoView({block:'nearest'}));
};
cell.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();cell.click();}};
row.append(cell)}body.append(row)}table.append(body);$('table').append(table)}
$('query').onsubmit=async e=>{e.preventDefault();
if(!confirm('GET · '+endpoint()+'\nAbfrage starten? / Run query?'))return;
document.getElementById('json-path')?.remove();$('run').disabled=true;$('status').textContent='Abfrage läuft …';$('download').disabled=true;items=[];$('table').textContent='Abfrage läuft …';$('json').textContent='';$('count').textContent='';try{const res=await fetch('/nutapi/api/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...options(),profile_id:$('stack-profile').value,profile_host:$('stack-host').value,target:$('target').value,url:$('url').value,username:$('username').value,password:$('password').value,verify:$('verify').checked})});const body=await res.json();if(!res.ok)throw Error(body.error);items=body.items;if(!body.fallback)asked=body.request;$('endpoint').textContent=endpoint();render();$('download').disabled=false;$('status').textContent=body.fallback?`API v4 antwortet nicht. Gelesen über die alte API ${body.fallback}, gezeigt in der Form von v4.`:body.legacy?'Legacy-Antwort empfangen; Snapshot-Name lokal gefiltert. Vollständigkeit am Ziel prüfen.':!body.all_pages?`Eine Seite empfangen${Number.isInteger(body.total)?`; insgesamt laut Prism ${body.total}`:''}.`:'Abfrage abgeschlossen.'}catch(err){$('status').textContent=err.message;$('table').textContent='Keine Ergebnisse geladen.'}finally{$('run').disabled=false}};
$('copy').onclick=()=>{let url=endpoint();let command=`read -r -p 'Prism user: ' PRISM_USER\nread -r -s -p 'Prism password: ' PRISM_PASSWORD; echo\ncurl --user "$PRISM_USER:$PRISM_PASSWORD" --header 'Accept: application/json' '${url.replace(/'/g,"'\\''")}'`;navigator.clipboard.writeText(command).then(()=>$('status').textContent='cURL für die erste Seite kopiert.').catch(()=>$('status').textContent='Kopieren war nicht möglich.')};
$('download').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(items,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='nutapi-ergebnis.json';a.click();URL.revokeObjectURL(url)};
for(const [id,show] of [['table-tab',true],['json-tab',false]])$(id).onclick=()=>{$('table').hidden=!show;$('json').hidden=show;$('table-tab').setAttribute('aria-pressed',show);$('json-tab').setAttribute('aria-pressed',!show)};
