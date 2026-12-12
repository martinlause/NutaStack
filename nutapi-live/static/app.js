const $=id=>document.getElementById(id);
const catalog={categories:['Categories','Prism Central','/api/prism/v4.0/config/categories'],volumes:['Volumes','Prism Central','/api/volumes/v4.0/config/volume-groups'],alerts:['Alerts','Prism Central','/api/monitoring/v4.0/serviceability/alerts'],lcm:['Lcm','Prism Central','/api/lifecycle/v4.0/resources/entities'],vms:['Virtuelle Maschinen','Prism Central','/api/vmm/v4.0/ahv/config/vms'],clusters:['Cluster','Prism Central','/api/clustermgmt/v4.0/config/clusters'],subnets:['Subnetze','Prism Central','/api/networking/v4.0/config/subnets'],images:['Images','Prism Central','/api/vmm/v4.0/content/images'],storage:['Storage Container','Prism Central','/api/clustermgmt/v4.0/config/storage-containers'],tasks:['Tasks','Prism Central','/api/prism/v4.0/config/tasks'],recovery:['Recovery Points (v4.2)','Prism Central','/api/dataprotection/v4.2/config/recovery-points'],files:['Files-Server','Prism Central','/api/files/v4.0/config/file-servers'],policies:['Flow Policies','Prism Central','/api/microseg/v4.0/config/policies'],snapshots:['VM-Snapshots (Legacy v2)','Prism Element','/api/nutanix/v2.0/snapshots/']};
const fields={name:'Name',extId:'ID',powerState:'Status',memorySizeBytes:'RAM in Bytes',numSockets:'CPU-Sockel',numCoresPerSocket:'Kerne je Sockel','host/extId':'Host-ID','cluster/extId':'Cluster-ID'};
let items=[];
for(const [key,label] of Object.entries(fields)){const l=document.createElement('label');l.className='check';const c=document.createElement('input');c.type='checkbox';c.value=key;l.append(c,document.createTextNode(label));$('fields').append(l)}
function filters(){return [...$('filters').children].map(row=>({field:row.querySelector('.field').value,op:row.querySelector('.op').value,value:row.querySelector('.value').value})).filter(f=>f.value!=='')}
function options(){return {resource:$('resource').value,filters:filters(),fields:[...$('fields').querySelectorAll('input:checked')].map(x=>x.value),order:$('order').value,limit:Number($('limit').value),all_pages:$('all-pages').checked,snapshot_name:$('snapshot-name').value}}
function params(o){let q=new URLSearchParams();q.set('$page','0');q.set('$limit',String(o.limit));if(o.resource!=='snapshots'){let clauses=o.filters.map(f=>{if(['name','key','value'].includes(f.field)){let v="'"+f.value.replaceAll("'","''")+"'";let field=o.resource==='tasks'?'operationDescription':f.field;return f.op==='eq'?`${field} eq ${v}`:`${f.op}(${field},${v})`}return `${f.field} ${f.op} ${f.value}`});if(clauses.length)q.set('$filter',clauses.join(' and '));if(['vms','categories'].includes(o.resource)&&o.fields.length)q.set('$select',o.fields.join(','));if(o.order)q.set('$orderby',o.order)}return q.toString()}
function endpoint(){let v=catalog[$('resource').value];return ($('url').value.replace(/\/$/,'')||'https://prism.example.com:9440')+v[2]+(v[1]==='Prism Central'?'?'+params(options()):'')}
function showPath(){document.getElementById("json-path")?.remove();items=[];$('download').disabled=true;$('count').textContent='Noch keine Abfrage ausgeführt.';$('table').textContent='Hier erscheinen die Ergebnisse deiner Abfrage.';$('json').textContent='';let v=catalog[$('resource').value];$('endpoint').textContent=endpoint();$('explain').textContent=v[1]==='Prism Element'?'Legacy-v2-Abfrage direkt am Cluster. Andere Recovery-Point-Typen sind nicht enthalten.':['alerts','lcm','policies','recovery'].includes($('resource').value)?'Für diese Ressource ist noch kein Filter hinterlegt. Version und Produktverfügbarkeit prüfen.':v[0]==='Virtuelle Maschinen'?'Filter, Feldauswahl und Sortierung werden an Prism gesendet. Der Aufruf zeigt Seite 0.':v[0]==='Tasks'?'Die Vorgangsbeschreibung wird direkt in Prism gefiltert; ein allgemeines Namensfeld ist für Tasks nicht dokumentiert.':'Der Namensfilter wird direkt an Prism gesendet. Der Aufruf zeigt Seite 0.'}
function update(){let target=$('target').value;$('resource').replaceChildren();for(const [key,v] of Object.entries(catalog))if(v[1]===target)$('resource').add(new Option(v[0],key));onResource()}
function onResource(){const vm=$('resource').value==='vms', snapshot=$('resource').value==='snapshots', noFilter=['alerts','lcm','policies','recovery'].includes($('resource').value);$('filters').replaceChildren();$('builder').hidden=snapshot||noFilter;$('snapshot-filter').hidden=!snapshot;const category=$('resource').value==='categories';
$('vm-fields').hidden=!vm&&!category;
$('vm-order').hidden=snapshot||noFilter;
$('fields').replaceChildren();
for(const [key,label] of Object.entries(category?{key:'Key',value:'Value',extId:'ID'}:vm?fields:{})){
  const l=document.createElement('label'),c=document.createElement('input');
  l.className='check';c.type='checkbox';c.value=key;l.append(c,document.createTextNode(label));$('fields').append(l);
}
const order=$('order');
order.replaceChildren(new Option('—',''));
for(const key of vm?['name','memorySizeBytes']:[category?'key':$('resource').value==='tasks'?'operationDescription':'name']){
  order.add(new Option(key+' ↑',key+' asc'));order.add(new Option(key+' ↓',key+' desc'));
}
$('paging').hidden=snapshot;if(!snapshot&&!noFilter)addFilter();else showPath()}
$('target').onchange=update;$('resource').onchange=onResource;$('url').oninput=showPath;$('order').onchange=showPath;$('limit').onchange=showPath;$('all-pages').onchange=showPath;$('fields').onchange=showPath;$('snapshot-name').oninput=showPath;
function addFilter(){if($('filters').children.length>=5)return;let row=document.createElement('div');row.className='filter-row';row.innerHTML='<label>Feld<select class="field"><option value="name">Name</option><option value="memorySizeBytes">RAM (Bytes)</option><option value="numSockets">CPU-Sockel</option><option value="numCoresPerSocket">Kerne je Sockel</option></select></label><label>Vergleich<select class="op"></select></label><label>Wert<input class="value" placeholder="Wert eingeben"></label><button type="button" class="remove" aria-label="Bedingung entfernen">×</button>';function ops(){let isName=['name','key','value'].includes(row.querySelector('.field').value);row.querySelector('.op').replaceChildren(...(isName?[["eq","ist genau"],["startswith","beginnt mit"],["contains","enthält"]]:[["eq","ist gleich"],["ge","mindestens"],["le","höchstens"]]).map(([v,t])=>new Option(t,v)));row.querySelector('.value').type=isName?'text':'number';row.querySelector('.value').min=isName?'':'0';showPath()}if($('resource').value==='categories')row.querySelector('.field').replaceChildren(new Option('Key','key'),new Option('Value','value'));else if($('resource').value!=='vms')row.querySelector('.field').replaceChildren(new Option($('resource').value==='tasks'?'Vorgangsbeschreibung':'Name','name'));row.querySelector('.field').onchange=ops;row.querySelector('.op').onchange=showPath;row.querySelector('.value').oninput=showPath;row.querySelector('.remove').onclick=()=>{row.remove();showPath()};$('filters').append(row);ops()}
$('add-filter').onclick=addFilter;update();
function nested(item,key){return key.split('/').reduce((v,k)=>v?.[k],item)}
function render(){document.getElementById("json-path")?.remove(); $('count').textContent=`${items.length} Objekte angezeigt`; $('json').textContent=JSON.stringify(items,null,2);$('table').replaceChildren();if(!items.length){$('table').textContent='Keine passenden Objekte.';return}let keys=options().fields;if(!keys.length)keys=['name','snapshot_name','operationDescription','powerState','status','state','type','networkId','extId'].filter(k=>items.some(x=>nested(x,k)!=null));if(!keys.length)keys=Object.keys(items[0]).slice(0,6);const table=document.createElement('table'),thead=document.createElement('thead'),tr=document.createElement('tr');for(const key of keys){const th=document.createElement('th');th.textContent=fields[key]||key;tr.append(th)}thead.append(tr);table.append(thead);const body=document.createElement('tbody');for(const [index,item] of items.entries()){const row=document.createElement('tr');for(const key of keys){const cell=document.createElement('td'),val=nested(item,key);cell.textContent=typeof val==='object'&&val!==null?JSON.stringify(val):String(val??'—');cell.tabIndex=0;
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
document.getElementById('json-path')?.remove();$('run').disabled=true;$('status').textContent='Abfrage läuft …';$('download').disabled=true;items=[];$('table').textContent='Abfrage läuft …';$('json').textContent='';$('count').textContent='';try{const res=await fetch('/nutapi/api/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...options(),profile_id:$('stack-profile').value,profile_host:$('stack-host').value,target:$('target').value,url:$('url').value,username:$('username').value,password:$('password').value,verify:$('verify').checked})});const body=await res.json();if(!res.ok)throw Error(body.error);items=body.items;render();$('download').disabled=false;$('status').textContent=body.legacy?'Legacy-Antwort empfangen; Snapshot-Name lokal gefiltert. Vollständigkeit am Ziel prüfen.':!body.all_pages?`Eine Seite empfangen${Number.isInteger(body.total)?`; insgesamt laut Prism ${body.total}`:''}.`:'Abfrage abgeschlossen.'}catch(err){$('status').textContent=err.message;$('table').textContent='Keine Ergebnisse geladen.'}finally{$('run').disabled=false}};
$('copy').onclick=()=>{let url=endpoint();let command=`read -r -p 'Prism user: ' PRISM_USER\nread -r -s -p 'Prism password: ' PRISM_PASSWORD; echo\ncurl --user "$PRISM_USER:$PRISM_PASSWORD" --header 'Accept: application/json' '${url.replace(/'/g,"'\\''")}'`;navigator.clipboard.writeText(command).then(()=>$('status').textContent='cURL für die erste Seite kopiert.').catch(()=>$('status').textContent='Kopieren war nicht möglich.')};
$('download').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(items,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='nutapi-ergebnis.json';a.click();URL.revokeObjectURL(url)};
for(const [id,show] of [['table-tab',true],['json-tab',false]])$(id).onclick=()=>{$('table').hidden=!show;$('json').hidden=show;$('table-tab').setAttribute('aria-pressed',show);$('json-tab').setAttribute('aria-pressed',!show)};
