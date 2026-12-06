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
  function installHome(){
    if(document.getElementById('nsHome'))return;
    const actions=document.querySelector('.ns-actions');
    if(!actions)return;
    const home=document.createElement('button');
    home.type='button';home.id='nsHome';home.className='ns-btn secondary small';home.textContent='⌂ NutaStack';
    home.title='Zurück zum NutaStack-Einstieg';
    home.onclick=()=>{location.href='/'};
    actions.insertBefore(home,actions.firstChild);
  }
  async function init(){
    installHome();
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
