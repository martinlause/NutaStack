(function(){
  'use strict';
  document.addEventListener('DOMContentLoaded', async () => {
    const root = document.querySelector('[x-data="nutadocApp()"]');
    const entry = root?.querySelector('[x-show="step === \'entry\'"]');
    if (!entry) return;
    try {
      const response = await fetch('/api/desktop/prism/shared');
      const connection = await response.json();
      if (!connection.doc_job) return;
      const use = document.createElement('button');
      use.type = 'button';
      use.className = 'btn secondary';
      use.textContent = 'Prism-Daten aus NutaStack öffnen';
      use.onclick = () => {
        const state = window.Alpine.$data(root);
        nutadocSessionToken = connection.doc_session;
        state.platform = 'nutanix';
        state.step = 'scope';
        const scopeForm = document.getElementById('customerName').form;
        const usePreparedCollection = event => {
          scopeForm.removeEventListener('submit', usePreparedCollection, true);
          if (!state.collectVms) return;
          event.stopImmediatePropagation();
          event.preventDefault();
          const metadata = {customer_name: state.customerName, created_by: state.createdBy};
          state._nutaflowFetch = state.fetchNutaflowData();
          state.jobId = connection.doc_job.job_id;
          state.total = connection.doc_job.total;
          state.collectorSteps = connection.doc_job.steps;
          state.completed = [];
          state.step = 'collecting';
          const effect = window.Alpine.effect(() => {
            if (state.step !== 'review' || !state.snapshot) return;
            Object.assign(state.snapshot.metadata, metadata);
            window.Alpine.release(effect);
          });
          state.pollStatus();
        };
        scopeForm.addEventListener('submit', usePreparedCollection, true);
        scopeForm.querySelector('button[type="button"]').addEventListener('click', () => {
          scopeForm.removeEventListener('submit', usePreparedCollection, true);
        }, {once: true});
      };
      entry.append(use);
    } catch (error) {
      console.warn('NutaStack Prism-Status:', error);
    }
  });
  async function init(){
    const host=document.getElementById('host');
    const user=document.getElementById('username');
    const verify=document.getElementById('verifySsl');
    if(!host||!user||document.getElementById('nsPrismProfile'))return;
    let profiles=[];
    try{const response=await fetch('/api/desktop/prism/profiles');if(!response.ok)return;profiles=await response.json()}catch(error){return}
    const wrap=document.createElement('div');
    wrap.className='nutastack-prism-profile';
    wrap.innerHTML='<label for="nsPrismProfile">Gespeichertes Prism-Central-Profil</label><select id="nsPrismProfile"><option value="">Manuelle Verbindung</option>'+profiles.map(p=>'<option value="'+String(p.id).replace(/"/g,'&quot;')+'">'+String(p.name).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))+(p.has_password?'':' (ohne gespeichertes Passwort)')+'</option>').join('')+'</select><p class="hint">Profile werden zentral in NutaStack verwaltet. vCenter-Verbindungen bleiben nur in NutaDoc.</p>';
    host.parentNode.insertBefore(wrap,host.previousElementSibling);
    wrap.querySelector('select').addEventListener('change',event=>{
      const profile=profiles.find(item=>item.id===event.target.value);if(!profile)return;
      host.value=profile.hosts.join(', ');host.dispatchEvent(new Event('input',{bubbles:true}));
      user.value=profile.username;user.dispatchEvent(new Event('input',{bubbles:true}));
      verify.checked=profile.verify_tls!==false;verify.dispatchEvent(new Event('change',{bubbles:true}));
      const password=document.getElementById('password');password.value='';password.removeAttribute('required');
    });
  }
  document.addEventListener('alpine:initialized',()=>setTimeout(init,0));
  document.addEventListener('DOMContentLoaded',()=>setTimeout(init,100));
})();

/* One page per function, as in NutaFlow. The address names the open function; NutaDoc's own steps stay the state behind it. */
document.addEventListener('DOMContentLoaded',()=>{
  const side=window.StackSide,t=window.suiteText;
  const root=document.querySelector('[x-data="nutadocApp()"]');
  if(!side||!root)return;
  const state=window.Alpine.$data(root),main=root.querySelector('main'),head=side.pageHead();
  main.prepend(head.node);
  const upload=root.querySelector('[x-ref=snapshotUpload]');
  const drop=document.createElement('label'),choose=document.createElement('span'),hint=document.createElement('span'),file=document.createElement('input');
  drop.className='snapshot-drop';
  drop.setAttribute('data-no-i18n','');
  choose.className='btn';
  file.type='file';
  file.accept=upload.accept;
  file.onchange=event=>state.handleUpload(event);
  drop.append(side.text(choose,['Datei wählen','Choose a file']),side.text(hint,['oder eine Snapshot-Datei (JSON) hier ablegen','or drop a snapshot file (JSON) here']),file);
  for(const kind of ['dragover','dragleave','drop'])drop.addEventListener(kind,event=>{
    event.preventDefault();
    drop.classList.toggle('is-over',kind==='dragover');
    if(kind==='drop'&&event.dataTransfer.files.length)state.handleUpload({target:{files:event.dataTransfer.files,value:''}});
  });
  root.querySelector('.suite-entry').before(drop);

  let picked='';
  const source=()=>state.platform==='vmware'?'vcenter':'prism';
  const feature=()=>({entry:picked,compare:'compare',auto:'auto',review:state.demo?'demo':state.jobId?source():'snapshot'})[state.step]??source();
  const busy=()=>state.step==='collecting'||state.step==='review'&&state.snapshot&&!state.demo;
  const address=id=>history.replaceState(null,'',id?'#'+id:location.pathname);
  function open(id){
    if(id===feature()&&!(id==='snapshot'&&state.step==='review'))return;
    if(busy()){
      if(!confirm(t('Geöffnetes Dokument verlassen?','Leave the open document?'))){address(feature());return}
      state.reset();
    }
    if(state.demo||state.demoBusy)state.reset();
    picked=id==='snapshot'||id==='demo'?id:'';
    if(id==='prism')state.goConnect('nutanix');
    else if(id==='vcenter')state.goConnect('vmware');
    else if(id==='compare')state.goCompare();
    else if(id==='auto')state.goAutomation();
    else if(id==='demo')state.openDemo('nutanix');
    else state.goEntry();
    show();
  }
  function show(){
    const id=feature(),item=side.find(id);
    root.dataset.feature=id;
    root.dataset.step=state.step;
    head.show(item);
    side.setFeature(id);
    if(location.hash.slice(1)!==id)address(id);
  }
  // A click on the open function starts it over, so the address does not have to change for that.
  document.addEventListener('click',event=>{
    const link=event.target.closest?.('.side-tool.is-current a');
    if(!link||event.metaKey||event.ctrlKey||event.shiftKey)return;
    event.preventDefault();
    const id=new URL(link.href).hash.slice(1);
    if(location.hash.slice(1)!==id)history.pushState(null,'',id?'#'+id:location.pathname);
    open(id);
  });
  const follow=()=>{const id=location.hash.slice(1);if(!id||side.find(id))open(id)};
  window.addEventListener('hashchange',follow);
  window.addEventListener('popstate',follow);
  follow();
  let step='';
  window.Alpine.effect(()=>{
    const now=state.step+state.platform+state.jobId;
    if(now===step)return;
    step=now;
    if(state.step!=='entry')picked='';
    queueMicrotask(show);
  });
});
