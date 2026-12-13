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
  const api=async(path,options)=>{const response=await fetch(path,Object.assign({headers:{'Content-Type':'application/json'}},options||{}));let body=null;try{body=await response.json()}catch(e){}if(!response.ok)throw new Error(body&&body.detail||('HTTP '+response.status));return body};
  const escapeHtml=value=>String(value==null?'':value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const dateText=value=>value?new Intl.DateTimeFormat('de-DE',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value)):'—';
  const button=(text,kind)=>{const el=document.createElement('button');el.type='button';el.className='btn '+(kind||'secondary small');el.textContent=text;return el};
  const status=(el,message,ok)=>{el.textContent=message||'';el.className='nf-desktop-status '+(ok===true?'ok':ok===false?'error':'')};
  const dialog=(id,title)=>{let el=document.getElementById(id);if(el)return el;el=document.createElement('dialog');el.id=id;el.className='nf-desktop-dialog';el.innerHTML='<div class="nf-desktop-head"><h2>'+escapeHtml(title)+'</h2><button type="button" class="btn secondary small" data-close>Schließen</button></div><div class="nf-desktop-body"></div>';el.querySelector('[data-close]').onclick=()=>el.close();el.addEventListener('click',event=>{if(event.target===el)el.close()});document.body.appendChild(el);return el};
  const currentData=()=>{if(typeof projectJson!=='function')throw new Error('Projektzustand ist noch nicht bereit.');return JSON.parse(projectJson())};

  let currentProjectId=null,autosaveTimer=null,autosaveBusy=false;
  window.addEventListener('stack-project',e=>{
    clearTimeout(autosaveTimer);
    currentProjectId=e.detail||null;
  });
  window.addEventListener('stack-project-reset',()=>{
    clearTimeout(autosaveTimer);
    currentProjectId=null;
  });
  async function setLocalProject(id){
    clearTimeout(autosaveTimer);
    currentProjectId=id;
    await window.StackWorkspace.save(id||'');
    window.dispatchEvent(new CustomEvent('stack-project',{detail:id}));
  }
  async function saveLocal(name){
    const data=currentData();
    if(currentProjectId){const saving=currentProjectId;const saved=await api('/api/desktop/projects/'+currentProjectId,{method:'PUT',body:JSON.stringify({name:name||undefined,data})});
      if(saving===currentProjectId)window.dispatchEvent(new CustomEvent('stack-saved',{detail:saving}));
      return saved}
    const chosen=(name||document.getElementById('customerName')?.value||'').trim()||prompt('Name des lokalen Projekts:','Neues NutaFlow-Projekt');
    if(!chosen)throw new Error('Speichern abgebrochen.');
    const saved=await api('/api/desktop/projects',{method:'POST',body:JSON.stringify({name:chosen,data})});await setLocalProject(saved.id);return saved;
  }
  function scheduleAutosave(event){
    if(!currentProjectId||!event.isTrusted||event.target.closest('.stack-context,.stack-navigation,dialog,#nfProjectSelect'))return;clearTimeout(autosaveTimer);autosaveTimer=setTimeout(async()=>{autosaveBusy=true;try{await saveLocal()}catch(e){console.warn('NutaFlow Autosave:',e.message)}finally{autosaveBusy=false}},1800)}
  document.addEventListener('input',scheduleAutosave,true);document.addEventListener('change',scheduleAutosave,true);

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
      loadProject(full.data);await setLocalProject(project.id);dlg.close();if(typeof setStatus==='function')setStatus('Lokales Projekt geladen: '+full.name,true)}catch(e){status(info,e.message,false)}};rename.onclick=async()=>{const name=prompt('Neuer Projektname:',project.name);if(!name)return;await api('/api/desktop/projects/'+project.id,{method:'PUT',body:JSON.stringify({name})});await fill()};copy.onclick=async()=>{await api('/api/desktop/projects/'+project.id+'/duplicate',{method:'POST',body:'{}'});await fill()};del.onclick=async()=>{if(!confirm('Projekt "'+project.name+'" wirklich löschen?'))return;await fetch('/api/desktop/projects/'+project.id,{method:'DELETE'});if(currentProjectId===project.id){await setLocalProject(null);location.reload();return;}await fill()};exportJson.onclick=async()=>{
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
    const panel=document.createElement('div');panel.className='nf-pc-profile';panel.innerHTML='<div class="fexgrid"><div class="field"><label class="fl">Gespeichertes Profil</label><select id="nfPcProfile"><option value="">Einmalige Verbindung</option></select></div><div class="field"><label class="fl">Friendly Name</label><input id="nfPcProfileName" placeholder="z. B. Kunde – Produktion"></div></div><div class="nf-pc-actions"><label class="toggle"><input id="nfPcVerify" type="checkbox" checked> TLS-Zertifikat prüfen</label><label class="toggle"><input id="nfPcSave" type="checkbox"> Verbindung speichern</label><button type="button" class="btn secondary small" id="nfPcDelete">Profil löschen</button></div>';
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

  async function showAI(){
    const dlg=dialog('nfAI','Eigenes KI-Modell anbinden');const body=dlg.querySelector('.nf-desktop-body');
    body.innerHTML='<div class="nf-desktop-grid"><div class="nf-desktop-field"><label>Anbieter</label><select id="nfAiProvider"><option value="openai">OpenAI-kompatibel (OpenAI oder kompatible API)</option><option value="ollama">Ollama (lokal)</option><option value="anthropic">Anthropic Claude</option><option value="gemini">Google Gemini</option></select></div><div class="nf-desktop-field"><label>Friendly Name</label><input id="nfAiName" placeholder="Meine KI"></div><div class="nf-desktop-field wide"><label>Basis-URL</label><input id="nfAiUrl" placeholder="https://api.openai.com/v1"></div><div class="nf-desktop-field"><label>Modell</label><input id="nfAiModel" placeholder="gpt-5.2, qwen…, claude…, gemini…"></div><div class="nf-desktop-field"><label>API-Schlüssel (leer = gespeicherten verwenden)</label><input id="nfAiKey" type="password" autocomplete="off"></div><div class="nf-desktop-field"><label><input id="nfAiVerify" type="checkbox" checked> TLS-Zertifikat prüfen</label></div><div class="nf-desktop-field"><label><input id="nfAiSave" type="checkbox" checked> Konfiguration und Schlüssel lokal speichern</label></div></div><div class="nf-desktop-actions"><button class="btn secondary" data-test>Verbindung testen</button><button class="btn" data-save>KI speichern</button><button class="btn warn" data-delete>Konfiguration entfernen</button></div><div class="nf-desktop-status"></div><p class="nf-desktop-note">API-Schlüssel liegen ausschließlich im Betriebssystem-Schlüsselbund und werden nie in Projekt-JSON-Dateien exportiert. Diese Verbindung wird auch von NutaLLM verwendet. Für Ollama muss das gewählte Modell lokal installiert und Ollama gestartet sein.</p>';
    const provider=body.querySelector('#nfAiProvider'),name=body.querySelector('#nfAiName'),url=body.querySelector('#nfAiUrl'),model=body.querySelector('#nfAiModel'),key=body.querySelector('#nfAiKey'),verify=body.querySelector('#nfAiVerify'),save=body.querySelector('#nfAiSave'),info=body.querySelector('.nf-desktop-status');
    provider.addEventListener('change',()=>{if(provider.value==='ollama'){url.value='http://127.0.0.1:11434/v1';model.value='qwen3:8b';key.value='';}});
    const payload=()=>({provider:provider.value,name:name.value.trim(),base_url:url.value.trim(),model:model.value.trim(),verify_tls:verify.checked,api_key:key.value,save_secret:save.checked});
    try{const saved=await api('/api/desktop/ai');provider.value=saved.provider||'openai';name.value=saved.name||'';url.value=saved.base_url||'';model.value=saved.model||'';verify.checked=saved.verify_tls!==false}catch(e){}
    body.querySelector('[data-test]').onclick=async()=>{status(info,'Teste Verbindung…');try{await api('/api/desktop/ai/test',{method:'POST',body:JSON.stringify(payload())});status(info,'KI-Verbindung funktioniert.',true)}catch(e){status(info,e.message,false)}};
    body.querySelector('[data-save]').onclick=async()=>{try{await api('/api/desktop/ai',{method:'PUT',body:JSON.stringify(payload())});key.value='';document.getElementById('sec-ai').hidden=false;status(info,'KI-Konfiguration gespeichert. „Aus Text übernehmen“ ist jetzt aktiv.',true)}catch(e){status(info,e.message,false)}};
    body.querySelector('[data-delete]').onclick=async()=>{if(!confirm('Gespeicherte KI-Konfiguration und Schlüssel entfernen?'))return;await fetch('/api/desktop/ai',{method:'DELETE'});document.getElementById('sec-ai').hidden=true;status(info,'KI-Konfiguration entfernt.',true)};
    dlg.showModal();
  }

  function installToolbar(){
    const host=document.querySelector('body>header');
    if(!host)return;
    const tools=document.createElement('div');
    tools.className='nf-desktop-tools';
    const projects=button('Lokale Projekte'),ai=button('KI anbinden');
    projects.onclick=renderProjects;
    ai.onclick=showAI;
    tools.append(projects,ai);
    host.appendChild(tools);
    const hint=document.getElementById('aiHint');if(hint)hint.textContent='Verwendet dein in NutaStack konfiguriertes lokales oder Cloud-Modell. Es werden nur Werte vorgeschlagen, die wörtlich im Text stehen.';
  }
  document.addEventListener('DOMContentLoaded',()=>{installToolbar();installPrismProfiles();if(new URLSearchParams(location.search).get('settings')==='ai')showAI()});
})();
