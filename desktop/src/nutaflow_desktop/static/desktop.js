(function(){
  'use strict';
  document.addEventListener('DOMContentLoaded', async () => {
    const connect = document.getElementById('pcConnect');
    if (!connect || typeof pcShowResult !== 'function') return;
    try {
      const response = await fetch('/api/desktop/prism/shared');
      const connection = await response.json();
      if (!connection.flow) return;
      const use = document.createElement('button');
      use.type = 'button';
      use.className = 'btn secondary';
      use.textContent = 'Daten aus NutaStack anzeigen';
      use.onclick = () => pcShowResult(connection.flow, 'NutaStack', '');
      connect.after(use);
    } catch (error) {
      console.warn('NutaStack Prism-Status:', error);
    }
  });
  // The NKP page's inline NutaStack switcher (nutastack-switch.js, vendored inline) exposes
  // window.NutaStack.tools as the exact array its render() closure reads from. We run as a
  // `defer` script, so we execute after that inline script has already defined window.NutaStack
  // but before its DOMContentLoaded-triggered render() call — mutate the array in place (not
  // reassign) so the dropdown only lists tools this desktop build actually ships.
  (function fixStackSwitch(){
    const stack=window.NutaStack;
    if(!stack||!Array.isArray(stack.tools))return;
    const local=[
      ['nutastack','NutaStack','Übersicht aller Werkzeuge','/'],
      ['nutaflow','NutaFlow','Firewall-Regeln & Diagramme','/nutaflow/'],
      ['nutadoc','NutaDoc','As-Built-Dokumentation','/nutadoc/'],
      // Reuses the 'nutallm' icon glyph (no dedicated NutAPI icon ships in the vendored
      // switcher) — only the icon lookup key is shared, label and href stay NutAPI's own.
      ['nutallm','NutAPI','API-Abfragen simulieren','/nutapi/'],
    ];
    stack.tools.length=0;
    local.forEach(item=>stack.tools.push(item));
  })();
  const api=async(path,options)=>{const response=await fetch(path,Object.assign({headers:{'Content-Type':'application/json'}},options||{}));let body=null;try{body=await response.json()}catch(e){}if(!response.ok)throw Object.assign(new Error(body&&body.detail||('HTTP '+response.status)),{status:response.status});return body};
  const escapeHtml=value=>String(value==null?'':value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const dateText=value=>value?new Intl.DateTimeFormat('de-DE',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value)):'—';
  const button=(text,kind)=>{const el=document.createElement('button');el.type='button';el.className='btn '+(kind||'secondary small');el.textContent=text;return el};
  const status=(el,message,ok)=>{el.textContent=message||'';el.className='nf-desktop-status '+(ok===true?'ok':ok===false?'error':'')};
  const dialog=(id,title)=>{let el=document.getElementById(id);if(el)return el;el=document.createElement('dialog');el.id=id;el.className='nf-desktop-dialog';el.innerHTML='<div class="nf-desktop-head"><h2>'+escapeHtml(title)+'</h2><button type="button" class="btn secondary small" data-close>Schließen</button></div><div class="nf-desktop-body"></div>';el.querySelector('[data-close]').onclick=()=>el.close();el.addEventListener('click',event=>{if(event.target===el)el.close()});document.body.appendChild(el);return el};
  const currentData=()=>{if(typeof projectJson!=='function')throw new Error('Projektzustand ist noch nicht bereit.');return JSON.parse(projectJson())};

  const t=window.suiteText,side=window.StackSide;
  let currentProjectId=null,autosaveTimer=null,savedState=null,loadedState=null;
  // `revision` is the stored content this window builds on. The server refuses to save over a newer one.
  let revision=null,conflict=false,leaving=false,saving=0,queue=Promise.resolve();
  // The project without its own time stamp. Everything the user can change ends up in here.
  const snapshot=()=>{const data=currentData();delete data.saved;return JSON.stringify(data)};
  const dirty=()=>savedState!==null&&snapshot()!==(loadedState??savedState);
  // A project counts as open only after the workspace has stored it. Entries made until then are not saved yet.
  window.addEventListener('stack-loaded',event=>{
    revision=event.detail||null;
    conflict=false;
    // Opening the Foundation page fills in these defaults. That alone is no change to the project.
    fmEnsureData();
    loadedState=snapshot();
  });
  window.addEventListener('stack-project',e=>{
    clearTimeout(autosaveTimer);
    currentProjectId=e.detail||null;
    savedState=loadedState??snapshot();
    loadedState=null;
    leaving=false;
    if(currentProjectId&&dirty())planSave();
    // The workspace writes the project's time stamp into the line first.
    if(!currentProjectId||lastState==='open'||lastState==='conflict')saveState('');
  });
  window.addEventListener('stack-project-reset',()=>{
    clearTimeout(autosaveTimer);
    currentProjectId=null;
  });
  /* Save state next to the project name */
  let lastState='';
  const saveTime=()=>new Date().toLocaleTimeString(window.NutaStackLanguage.htmlLang(),{hour:'2-digit',minute:'2-digit'});
  function saveState(state,value=''){
    const line=document.querySelector('.stack-navigation .suite-info');
    if(!line)return;
    lastState=state;
    line.dataset.state=state;
    line.textContent={busy:t('Speichert …','Saving …'),saved:t('Gespeichert um {0}','Saved at {0}').replace('{0}',value),
      open:t('Noch nicht gespeichert','Not saved yet'),conflict:t('In einem anderen Fenster geändert','Changed in another window'),failed:t('Speichern fehlgeschlagen','Save failed')}[state]||'';
    const holder=document.querySelector('.side-project');
    if(holder.dataset.offer===state)return;
    holder.dataset.offer=state;
    holder.querySelectorAll('.side-save').forEach(node=>node.remove());
    const offer=(label,action)=>{
      const node=side.text(document.createElement('button'),label);
      node.type='button';node.className='side-save';node.onclick=action;
      holder.append(node);
    };
    if(state==='open')offer(['Als Projekt speichern','Save as project'],()=>side.askName({title:t('Eingaben als Projekt speichern','Save entries as a project'),confirm:t('Speichern','Save'),value:document.getElementById('customerName').value,action:saveLocal}));
    if(state==='conflict'){
      // Neither version is lost: this window's entries become a project of their own, or the user drops them.
      offer(['Meinen Stand als Kopie speichern','Save my version as a copy'],async()=>{
        const name=document.querySelector('.suite-project').selectedOptions[0]?.text||document.getElementById('customerName').value;
        try{await createLocal((name||'NutaFlow').slice(0,195)+' (2)')}catch(e){saveState('conflict');window.StackMotion.toast(t('Speichern fehlgeschlagen','Save failed'),{kind:'error'})}
      });
      offer(['Neuen Stand laden','Load the newer version'],()=>{
        if(!confirm(t('Ungespeicherte Eingaben verwerfen?','Discard unsaved edits?')))return;
        leaving=true;location.reload();
      });
    }
  }
  async function setLocalProject(id,state=snapshot(),stored=null){
    clearTimeout(autosaveTimer);
    currentProjectId=id;
    revision=stored;
    conflict=false;
    loadedState=state;
    await window.StackWorkspace.save(id||'');
    window.dispatchEvent(new CustomEvent('stack-project',{detail:id}));
  }
  async function storeProject(id,name,keepalive=false){
    const data=currentData();
    saving++;
    saveState('busy');
    try{
      const saved=await api('/api/desktop/projects/'+id,{method:'PUT',keepalive,body:JSON.stringify({name:name||undefined,data,base:revision||undefined})});
      if(id===currentProjectId){
        revision=saved.revision;
        delete data.saved;savedState=JSON.stringify(data);
        saveState('saved',saveTime());
        window.dispatchEvent(new CustomEvent('stack-saved',{detail:id}));
      }
      return saved;
    }catch(error){
      if(id===currentProjectId){conflict=error.status===409;saveState(conflict?'conflict':'failed')}
      throw error;
    }finally{saving--}
  }
  async function createLocal(name){
    const data=currentData();
    const saved=await api('/api/desktop/projects',{method:'POST',body:JSON.stringify({name,data})});
    delete data.saved;
    await setLocalProject(saved.id,JSON.stringify(data),saved.revision);
    return saved;
  }
  async function saveLocal(name){
    const customer=document.getElementById('customerName');
    if(name&&!customer.value.trim())customer.value=name;
    if(currentProjectId){
      // One after the other, because each save builds on the revision of the one before.
      const id=currentProjectId,save=queue.then(()=>storeProject(id,name));
      queue=save.catch(()=>{});
      return save;
    }
    const chosen=(name||customer.value||'').trim()||prompt('Name des lokalen Projekts:','Neues NutaFlow-Projekt');
    if(!chosen)throw new Error('Speichern abgebrochen.');
    return createLocal(chosen);
  }
  // Product switches, imports and rack moves are clicks, so compare the project itself instead of watching the fields.
  function scheduleAutosave(event){
    if(event.isTrusted&&!event.target.closest?.('.stack-navigation,#nfProjects,.finder,.side-dialog,#nfProjectSelect'))planSave();
  }
  function planSave(){
    clearTimeout(autosaveTimer);
    leaving=false;
    autosaveTimer=setTimeout(async()=>{
      try{
        if(conflict||!dirty())return;
        if(currentProjectId)await saveLocal();else saveState('open');
      }catch(e){console.warn('NutaFlow Autosave:',e.message)}
    },1500);
  }
  for(const kind of ['input','change','click','drop'])document.addEventListener(kind,scheduleAutosave,true);
  window.addEventListener('message',scheduleAutosave);
  window.stackBeforeSwitch=async()=>{
    clearTimeout(autosaveTimer);
    if(!dirty())return true;
    if(!currentProjectId||conflict)return leaving=confirm(t('Ungespeicherte Eingaben verwerfen?','Discard unsaved edits?'));
    try{await saveLocal();return true}
    catch(e){return leaving=confirm(t('Speichern fehlgeschlagen. Trotzdem wechseln?','Save failed. Switch anyway?'))}
  };
  // Links in the page itself, such as the one to the AI settings. The sidebar and the search ask on their own.
  document.addEventListener('click',async event=>{
    const link=event.target.closest?.('a[href]');
    if(!link||event.defaultPrevented||event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||link.download||link.target&&link.target!=='_self'
      ||link.origin!==location.origin||link.pathname===location.pathname)return;
    event.preventDefault();
    if(await window.stackBeforeSwitch())location.assign(link.href);
  });
  // Reload or close within the pause before the next save. A keepalive request outlives the page but holds 64 KB at most.
  window.addEventListener('beforeunload',event=>{
    if(leaving||!dirty())return;
    clearTimeout(autosaveTimer);
    if(currentProjectId&&!conflict&&!saving&&new Blob([projectJson()]).size<60000)storeProject(currentProjectId,undefined,true).catch(()=>{});
    else event.preventDefault();
  });

  function downloadProject(data,name){
    const suffix=sanit((name||'').trim());
    const filename=suffix?'NutaFlow_Projekt_'+suffix+'.json':'NutaFlow_Projekt.json';
    triggerDownload(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),filename);
  }

  async function renderProjects(){
    const dlg=dialog('nfProjects','Lokale Projekte');const body=dlg.querySelector('.nf-desktop-body');
    body.innerHTML='<div class="nf-desktop-actions"><button class="btn" data-save>Aktuelles Projekt lokal speichern</button><button type="button" class="btn secondary small" data-export-current>Aktuelles Projekt als JSON exportieren</button><label class="btn secondary small" style="cursor:pointer">JSON importieren<input type="file" accept=".json,application/json" data-import hidden></label></div><p class="nf-desktop-note">Lokale Projekte enthalten den vollständigen Arbeitsstand einschließlich Rack-Plan. Passwörter und API-Schlüssel werden entfernt.</p><div class="nf-desktop-status"></div><div class="nf-project-list"></div>';
    const info=body.querySelector('.nf-desktop-status'),list=body.querySelector('.nf-project-list');
    body.querySelector('[data-save]').onclick=async()=>{try{const saved=await saveLocal();status(info,'Gespeichert: '+saved.name,true);await fill()}catch(e){status(info,e.message,false)}};
    body.querySelector('[data-export-current]').onclick=async()=>{
      try{
        const data=currentData();
        const clean=await api('/api/desktop/projects/sanitize',{method:'POST',body:JSON.stringify(data)});
        downloadProject(clean.data,data.customerName);
      }catch(error){status(info,error.message,false)}
    };
    body.querySelector('[data-import]').onchange=async event=>{const file=event.target.files&&event.target.files[0];if(!file)return;try{const raw=JSON.parse(await file.text());loadProject(raw);currentProjectId=null;const saved=await saveLocal((raw.customerName||file.name.replace(/\.json$/i,'')).trim());status(info,'Importiert und lokal gespeichert: '+saved.name,true);await fill()}catch(e){status(info,'Import fehlgeschlagen: '+e.message,false)}finally{event.target.value=''}};
    async function fill(){const projects=await api('/api/desktop/projects');list.innerHTML='';if(!projects.length){list.innerHTML='<p class="nf-desktop-note">Noch keine lokalen Projekte.</p>';return}projects.forEach(project=>{const row=document.createElement('div');row.className='nf-project-row';row.innerHTML='<div><strong>'+escapeHtml(project.name)+'</strong><small>Erstellt: '+escapeHtml(dateText(project.created_at))+' · Geändert: '+escapeHtml(dateText(project.updated_at))+' · Zuletzt geöffnet: '+escapeHtml(dateText(project.last_opened_at))+'</small></div><div class="nf-desktop-actions"></div>';const actions=row.querySelector('.nf-desktop-actions');const open=button('Öffnen'),rename=button('Umbenennen'),copy=button('Duplizieren'),exportJson=button('JSON exportieren'),del=button('Löschen');open.onclick=async()=>{try{const full=await api('/api/desktop/projects/'+project.id);if(window.stackBeforeSwitch && !await window.stackBeforeSwitch())return;
      loadProject(full.data);await setLocalProject(project.id,undefined,full.revision);dlg.close();if(typeof setStatus==='function')setStatus('Lokales Projekt geladen: '+full.name,true)}catch(e){status(info,e.message,false)}};rename.onclick=async()=>{const name=prompt('Neuer Projektname:',project.name);if(!name)return;await api('/api/desktop/projects/'+project.id,{method:'PUT',body:JSON.stringify({name})});await fill()};copy.onclick=async()=>{await api('/api/desktop/projects/'+project.id+'/duplicate',{method:'POST',body:'{}'});await fill()};del.onclick=async()=>{if(!confirm('Projekt "'+project.name+'" wirklich löschen?'))return;await fetch('/api/desktop/projects/'+project.id,{method:'DELETE'});if(currentProjectId===project.id){await setLocalProject(null);location.reload();return;}await fill()};exportJson.onclick=async()=>{
      try{
        const data=await api('/api/desktop/projects/'+project.id+'/export');
        downloadProject(data,project.name);
      }catch(error){status(info,error.message,false)}
    };actions.append(open,rename,copy,exportJson,del);list.appendChild(row)})}
    try{await fill()}catch(e){status(info,e.message,false)}dlg.showModal();
  }

  let profiles=[];
  async function loadProfiles(){profiles=await api('/api/desktop/prism/profiles');return profiles}
  async function installPrismProfiles(){
    const card=document.getElementById('pcConnect')?.closest('.nf-pc-choice');if(!card)return;
    card.querySelector('p').textContent='Gespeichertes Profil wählen oder einmalig mit anderen Zugangsdaten verbinden.';
    document.querySelectorAll('.nf-pc-helper').forEach(el=>el.hidden=true);
    const panel=document.createElement('div');panel.className='nf-pc-profile';panel.innerHTML='<div class="fexgrid"><div class="field"><label class="fl">Gespeichertes Profil</label><select id="nfPcProfile"><option value="">Einmalige Verbindung</option></select></div><div class="field"><label class="fl">Profilname</label><input type="text" id="nfPcProfileName" placeholder="z. B. Kunde – Produktion"></div></div><div class="nf-pc-actions"><label class="toggle"><input id="nfPcVerify" type="checkbox" checked> TLS-Zertifikat prüfen</label><label class="toggle"><input id="nfPcSave" type="checkbox"> Verbindung speichern</label><button type="button" class="btn secondary small" id="nfPcDelete">Profil löschen</button></div>';
    card.insertBefore(panel,card.querySelector('.fexgrid'));
    const select=panel.querySelector('#nfPcProfile'),profileName=panel.querySelector('#nfPcProfileName'),verify=panel.querySelector('#nfPcVerify'),save=panel.querySelector('#nfPcSave');
    const refresh=async()=>{await loadProfiles();select.innerHTML='<option value="">Einmalige Verbindung</option>'+profiles.map(p=>'<option value="'+escapeHtml(p.id)+'">'+escapeHtml(p.name)+'</option>').join('')};
    select.onchange=()=>{const found=profiles.find(p=>p.id===select.value);if(!found)return;profileName.value=found.name;document.getElementById('pcHost').value=found.hosts.join(', ');document.getElementById('pcUser').value=found.username;document.getElementById('pcPassword').value='';verify.checked=found.verify_tls;save.checked=true};
    panel.querySelector('#nfPcDelete').onclick=async()=>{if(!select.value||!confirm('Dieses Prism-Profil löschen?'))return;await fetch('/api/desktop/prism/profiles/'+select.value,{method:'DELETE'});select.value='';await refresh()};
    try{await refresh()}catch(e){console.warn(e)}
    pcApi=async function(path,options){
      if(path!=='prism-central/import')return api('/api/desktop/prism/'+path,options);
      const raw=JSON.parse(options&&options.body||'{}');let profileId=select.value;
      if(save.checked){const payload={name:profileName.value.trim()||raw.host,hosts:raw.host.split(',').map(x=>x.trim()).filter(Boolean),username:raw.username,password:raw.password,verify_tls:verify.checked,save_password:true};const saved=profileId?await api('/api/desktop/prism/profiles/'+profileId,{method:'PUT',body:JSON.stringify(payload)}):await api('/api/desktop/prism/profiles',{method:'POST',body:JSON.stringify(payload)});profileId=saved.id;await refresh();select.value=profileId}
      return api('/api/desktop/prism/connect',{method:'POST',body:JSON.stringify(profileId?{profile_id:profileId,password:raw.password}:{hosts:raw.host.split(',').map(x=>x.trim()).filter(Boolean),username:raw.username,password:raw.password,verify_tls:verify.checked})});
    };
  }

  /* One page per function. The address names it, so reload, back and bookmarks work.
     The former overview page is split: only the sections of the open function are shown. */
  const parts=['products','network','extract'],head=side.pageHead();
  let part='products',shown=null;
  const main=()=>document.getElementById('mainContent');
  function openFeature(id){
    if(parts.includes(id)){part=id;navigateTo('home')}
    else navigateTo(id);
  }
  function showFeature(page){
    const id=page==='home'?part:page,item=side.find(id);
    if(!item)return;
    if(id==='rack')showRack();
    const next=side.find(item.next);
    head.show(item,next?{name:next.name,url:'#'+next.id}:{text:['Dokumentation in NutaDoc erstellen','Create documentation in NutaDoc'],url:'/nutadoc/#prism'});
    if(id===shown)return;
    main().dataset.feature=id;
    if(location.hash!=='#workflow-lab'&&location.hash!=='#'+id)history[shown?'pushState':'replaceState'](null,'','#'+id);
    shown=id;
    side.setFeature(id);
    window.scrollTo(0,0);
  }
  // Column names for the role rows. The rows themselves are drawn again after every import.
  const columns=document.createElement('div');
  columns.className='role-head';
  columns.setAttribute('data-no-i18n','');
  columns.append(side.text(document.createElement('span'),['Rolle','Role']),Object.assign(document.createElement('span'),{textContent:'VLAN'}),side.text(document.createElement('span'),['Adressen','Addresses']));
  document.getElementById('roleInputs').before(columns);
  // Which file for whom. The buttons and their handlers stay the same.
  const outputs=[
    [['Für das Firewall-Team','For the firewall team'],[
      ['btnFirewallHandoff',['Regeln, Adressen, Services und offene Punkte in einer Mappe.','Rules, addresses, services and open points in one workbook.']],
      ['btnCsv',['Die reine Regelliste für Importe und Skripte.','The plain rule list for imports and scripts.']]]],
    [['Für den Kunden','For the customer'],[
      ['btnDocx',['Dokumentation mit Deckblatt und Regeltabellen.','Documentation with cover page and rule tables.']],
      ['btnInteractiveExport',['Diagramm, Hardware und Regeln in einer Datei, die offline läuft.','Diagram, hardware and rules in one file that works offline.']]]],
    [['Zum Weiterarbeiten','For further work'],[
      ['btnExcel',['Vollständige Matrix mit Diagrammen.','Complete matrix with diagrams.']],
      ['btnMatrixHtml',['Matrix für den Browser.','Matrix for the browser.']],
      ['btnMatrixMarkdown',['Matrix für Wiki und Git.','Matrix for wikis and Git.']],
      ['btnFoundationMenuBtn',['Cluster- und Node-Daten für das Imaging.','Cluster and node data for imaging.']]]]
  ];
  function sortExports(card){
    const row=card.querySelector('.row'),grid=document.createElement('div');
    grid.className='nf-outputs';
    for(const [title,entries] of outputs){
      const group=document.createElement('section');
      group.append(side.text(document.createElement('h3'),title));
      for(const [id,text] of entries){
        const action=document.getElementById(id),line=document.createElement('div');
        action.className='btn secondary';
        line.append(action.closest('.menu-wrap')||action,side.text(document.createElement('p'),text));
        group.append(line);
      }
      grid.append(group);
    }
    row.before(grid);
    row.hidden=true;
  }
  // The rack plan has its own document. Its palette follows the app.
  const rackFrame=document.getElementById('rackFrame');
  const paintRack=()=>rackFrame?.contentWindow?.postMessage({palette:document.documentElement.dataset.stackMode},'*');
  rackFrame?.addEventListener('load',paintRack);
  new MutationObserver(paintRack).observe(document.documentElement,{attributes:true,attributeFilter:['data-stack-mode']});
  // The plan is the page: show it at once instead of behind a button.
  function showRack(){
    const model=rackMakeModel(),ready=model.environments.length>0,page=document.getElementById('page-rack');
    let empty=page.querySelector('.nf-rack-empty');
    if(!empty){
      empty=document.createElement('p');empty.className='nf-rack-empty';
      empty.textContent='Der Rackplan braucht Nodes. Trage unter Hardware oder Foundation mindestens einen Node ein.';
      document.getElementById('rackWorkspace').append(empty);
      const settings=page.querySelector('.nf-rack-side');
      settings.addEventListener('change',()=>{syncRackWorkspaceOptions();rackShow(rackMakeModel())});
      settings.append(document.getElementById('rackFull'));
    }
    empty.hidden=ready;
    page.querySelectorAll('.nf-rack-side :is(select,input,#rackFull)').forEach(control=>{control.disabled=!ready});
    if(ready)rackShow(model);
    else document.getElementById('rackPreview').hidden=true;
  }
  function installPages(){
    const environments=document.getElementById('envTabs').closest('section');
    environments.classList.add('nf-envs');
    main().prepend(head.node,environments);
    // Exports and the customer name printed on them belong to the last step.
    const exports=document.getElementById('sec-export');
    document.getElementById('reviewExportSlot').append(exports);
    exports.querySelector('h2').after(document.getElementById('customerName').closest('.field'));
    sortExports(exports);
    window.addEventListener('stack-task',event=>showFeature(event.detail));
    window.addEventListener('stack-show',event=>openFeature(event.detail));
    window.addEventListener('nutastack-language-change',()=>{if(lastState!=='saved')saveState(lastState)});
    window.addEventListener('stack-project',()=>{if(location.hash!=='#workflow-lab')history.replaceState(null,'','#'+shown)});
    const follow=()=>{const id=location.hash.slice(1);if(id!==shown&&side.find(id))openFeature(id)};
    window.addEventListener('hashchange',follow);
    // The workflow lab still jumps to sections of the former overview.
    document.getElementById('flowStrip').addEventListener('click',event=>{
      const target=event.target.closest('[data-go]')?.dataset.go.replace('sec-','');
      if(parts.includes(target))part=target;
    },true);
    const first=location.hash.slice(1);
    openFeature(side.find(first)?first:'products');
    window.addEventListener('stack-manage-projects',renderProjects);
    const hint=document.getElementById('aiHint');if(hint)hint.textContent='Verwendet dein in NutaStack konfiguriertes lokales oder Cloud-Modell. Es werden nur Werte vorgeschlagen, die wörtlich im Text stehen.';
    const missing=document.createElement('p');
    missing.className='nf-ai-missing';missing.setAttribute('data-no-i18n','');
    const setup=document.createElement('a');setup.href='/#ai-settings';
    missing.append(side.text(document.createElement('span'),['Dafür braucht NutaFlow eine KI-Anbindung.','NutaFlow needs an AI connection for this.']),' ',side.text(setup,['Jetzt einrichten','Set up now']));
    document.getElementById('sec-ai').before(missing);
    fmEnsureData();
    savedState=snapshot();
  }
  document.addEventListener('DOMContentLoaded',()=>{installPages();installPrismProfiles()});
})();
