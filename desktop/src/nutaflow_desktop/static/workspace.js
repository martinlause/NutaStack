(() => {
  const api = '/api/desktop/workspace';
  const byId = id => document.getElementById(id);
  const el = (tag, text) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    return node;
  };
  const t = (de,en) => ['de','hes'].includes(window.NutaStackLanguage?.get()) ? de : en;
  const state = fetch(api,{cache:'no-store'}).then(r => r.ok ? r.json() : null).catch(()=>null);
  async function save(id, templates, preferences={}) {
    const r = await fetch(api,{method:'PUT',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id,templates,...preferences})});
    if (!r.ok) throw Error(t('Speichern fehlgeschlagen','Save failed'));
  }
  window.StackWorkspace = {state,save};
  document.addEventListener('DOMContentLoaded',async () => {
    const nav = document.querySelector('.stack-navigation');
    const data = await state;
    if (!nav || !data) return;
    const {projects,active,environment} = data;
    let id = active?.id || '';
    const bar = el('div');
    bar.className = 'stack-context';
    nav.after(bar);
    const picker = el('select');
    picker.setAttribute('aria-label',t('Projekt','Project'));
    picker.add(new Option(t('Kein Projekt','No project'),''));
    for(const p of projects) picker.add(new Option(p.name,p.id));
    picker.value = id;
    const info = el('span', [environment,active && 'NutaFlow',active && new Date(active.updated_at).toLocaleString()].filter(Boolean).join(' · '));
    bar.append(picker,info);
    window.addEventListener('stack-project',async event=>{
      const current=await fetch(api,{cache:'no-store'}).then(r=>r.json());
      if(!current.active || current.active.id!==event.detail)return;
      id=current.active.id;
      if(![...picker.options].some(o=>o.value===id))picker.add(new Option(current.active.name,id));
      picker.value=id;
      info.textContent=[current.environment,'NutaFlow',new Date(current.active.updated_at).toLocaleString()].filter(Boolean).join(' · ');
    });
    picker.onchange = async () => {
      const next = picker.value;
      picker.value = id;
      if(window.stackBeforeSwitch){
        if(!await window.stackBeforeSwitch())return;
      }else if(!confirm(t('Projekt wechseln? Ungespeicherte Eingaben gehen verloren.','Switch projects? Unsaved edits will be lost.')))return;
      try { await save(next); location.reload(); } catch(err) { info.textContent = err.message; }
    };
    const mode = el('select');
    mode.setAttribute('aria-label',t('Darstellung','Appearance'));
    for(const [value,name] of [['auto','System'],['dark',t('Dunkel','Dark')],['light',t('Hell','Light')]]) mode.add(new Option(name,value));
    mode.value = data.theme;
    const media = matchMedia('(prefers-color-scheme: light)');
    function theme(){
      const light = mode.value === 'auto' ? media.matches : mode.value === 'light';
      document.documentElement.dataset.stackMode = light ? 'light':'dark';
      if (byId('roleInputs') || byId('simulate') || byId('documentPreview')) document.documentElement.dataset.theme = light ? 'light':'dark';
    }
    mode.onchange = () => { theme(); save('',undefined,{theme:mode.value}).catch(e=>info.textContent=e.message); };
    media.addEventListener('change',theme);
    theme();
    bar.append(mode);
    if(byId('tools-title') && projects.length){
      const section = el('section');
      section.className = 'panel stack-recent';
      section.append(el('h2',t('Weiterarbeiten','Resume')));
      for(const p of [active,...projects.filter(p=>p.id!==id)].filter(Boolean).slice(0,3)){
        const row = el('div');
        const launch = el('button',p.name+' → NutaFlow');
        launch.onclick = async () => {
          try { await save(p.id); location.assign('/nutaflow/'); } catch(e){info.textContent=e.message;}
        };
        row.append(launch,el('span',new Date(p.updated_at).toLocaleString()));
        const stamp = data.exports[p.id];
        if(stamp) row.append(el('strong',stamp === p.updated_at ? t('Export auf Projektstand','Export matches project') : t('Projekt seit Export geändert','Project changed since export')));
        section.append(row);
      }
      byId('tools-title').closest('section').before(section);
    }
    if(byId('simulate')) setupQueries(data);
    window.addEventListener('stack-environment',e=>{
      info.textContent=e.detail+' · NutaFlow';
    });
    if(byId('all-pages')) {
      bar.append(el('strong',t('Live · Nur lesen','Live · Read only')));
      const raw=sessionStorage.getItem('stack-transfer');
      sessionStorage.removeItem('stack-transfer');
      if(raw){
        const q=JSON.parse(raw);
        if(q.id===id && transferable(q)){
          restoreQuery({resource:q.resource,target:'Prism Central',
            filters:q.op && q.op!=='none' && q.value ? [{field:q.field==='operationDescription'?'name':q.field,op:q.op,value:q.value}] : [],
            order:q.sort?'name '+q.sort:'',fields:q.fields,limit:q.limit,all_pages:false});
          info.textContent=t('Ziel und Filter vor dem Start prüfen','Check target and filters before running');
        }
      }
    }
  });
  function transferable(q){
    if(q.resource==='vms')return q.op==='none'||['name','memorySizeBytes'].includes(q.field);
    return ['clusters','subnets','images','storage','tasks'].includes(q.resource) && !q.sort;
  }
  function setupQueries({active,templates}){
    const tools=el('div');
    tools.className='stack-context';
    byId('simulate').after(tools);
    const list=el('select');
    list.setAttribute('aria-label',t('Abfragevorlagen','Query templates'));
    const refresh=()=>{
      list.replaceChildren(new Option(t('Vorlage laden','Load template'),''));
      templates.forEach((q,i)=>list.add(new Option(q.title,String(i))));
    };
    refresh();
    const read=()=>({resource:byId('resource').value,field:byId('filter-field').value,op:byId('operator').value,
      value:byId('operator').value==='none'?'':byId('name').value,limit:byId('limit').value,sort:byId('sort').value,
      fields:[...byId('fields').querySelectorAll('input:checked')].map(x=>x.value)});
    list.onchange=()=>{
      const q=templates[list.value];
      if(!q)return;
      byId('resource').value=q.resource;
      byId('resource').dispatchEvent(new Event('change'));
      byId('filter-field').value=q.field;
      byId('filter-field').dispatchEvent(new Event('change'));
      for(const [key,value] of Object.entries({operator:q.op,name:q.value,limit:q.limit,sort:q.sort}))byId(key).value=value;
      byId('fields').querySelectorAll('input').forEach(x=>x.checked=q.fields.includes(x.value));
      byId('operator').dispatchEvent(new Event('change'));
    };
    const button=(label,action)=>{
      const b=el('button',label);
      b.type='button'; b.onclick=action; tools.append(b); return b;
    };
    tools.append(el('strong','Simulation'),list);
    button(t('Speichern','Save'),async()=>{
      const title=prompt(t('Vorlagenname','Template name'))?.trim();
      if(!title)return;
      if(templates.some(q=>q.title===title) && !confirm(t('Vorlage ersetzen?','Replace template?')))return;
      const next=[...templates.filter(x=>x.title!==title),{title,...read()}];
      try{await save(active.id,next);templates=next;refresh();}catch(e){alert(e.message);}
    }).disabled=!active;
    button(t('Löschen','Delete'),async()=>{
      if(!templates[list.value] || !confirm(t('Vorlage löschen?','Delete template?')))return;
      const next=templates.filter((_,i)=>String(i)!==list.value);
      try{await save(active.id,next);templates=next;refresh();}catch(e){alert(e.message);}
    }).disabled=!active;
    button(t('Live öffnen','Open live'),()=>{
      const q=read();
      if(!transferable(q)){
        alert(t('VMs oder unsortierte Cluster, Subnetze, Images, Storage und Tasks auswählen.','Choose VMs or unsorted clusters, subnets, images, storage or tasks.'));return;
      }
      sessionStorage.setItem('stack-transfer',JSON.stringify({...q,id:active?.id||''}));
      location.assign('/nutapi/live/');
    });
  }
})();
