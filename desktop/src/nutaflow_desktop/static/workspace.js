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
  window.StackWorkspace = {state,save,
    async matrix(key,record){
      const response=await fetch('/api/desktop/matrix/'+encodeURIComponent(key),record?
        {method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(record)}:{cache:'no-store'});
      if(!response.ok)throw Error(t('Matrixstand nicht verfügbar','Matrix history unavailable'));
      return response.json();
    }
  };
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
    const info = el('span', [environment,active && (data.source||'NutaFlow'),active && new Date(active.updated_at).toLocaleString()].filter(Boolean).join(' · '));
    bar.append(picker,info);
    window.addEventListener('stack-project',async event=>{
      if(!event.detail){picker.value='';id='';info.textContent='';return;}
      const current=await fetch(api,{cache:'no-store'}).then(r=>r.json());
      if(!current.active || current.active.id!==event.detail)return;
      id=current.active.id;
      if(![...picker.options].some(o=>o.value===id))picker.add(new Option(current.active.name,id));
      picker.value=id;
      info.textContent=[current.environment,current.source||'NutaFlow',new Date(current.active.updated_at).toLocaleString()].filter(Boolean).join(' · ');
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
    const activity=page=>{if(id)save(id,undefined,{activity:page}).catch(err=>info.textContent=err.message);};
    if(byId('simulate'))activity('simulation');
    if(byId('all-pages'))activity('live');
    if(location.pathname.startsWith('/nutadoc/'))activity('doc');
    window.addEventListener('stack-task',event=>activity(event.detail));
    nav.addEventListener('click',async event=>{
      const link=event.target.closest('a');
      if(!link||!window.stackBeforeSwitch||event.ctrlKey||event.metaKey)return;
      event.preventDefault();
      if(await window.stackBeforeSwitch())location.assign(link.href);
    });
    if(byId('tools-title') && projects.length){
      const section = el('section');
      section.className = 'panel stack-recent';
      section.append(el('h2',t('Weiterarbeiten','Resume')));
      const pages={home:'NutaFlow',diagram:'Diagramm',hardware:'Hardware',rack:'Rack',rules:'Matrix',
        foundation:'Foundation',options:'Optionen',reconcile:'Abgleich',review:'Review',flowdiscovery:'Discovery',
        pcimport:'Prism Central',doc:'NutaDoc',simulation:'NutAPI',live:'NutAPI Live'};
      const routes={doc:'/nutadoc/',simulation:'/nutapi/',live:'/nutapi/live/'};
      const schedule=[...projects].sort((a,b)=>Date.parse(b.activity?.time||b.updated_at)-Date.parse(a.activity?.time||a.updated_at));
      const stale=(p,stamp)=>stamp && stamp!==p.updated_at;
      const pending=schedule.filter(p=>stale(p,data.exports[p.id])||stale(p,p.matrix));
      const stats=el('div');
      for(const [label,count] of [[t('Projekte','Projects'),projects.length],[t('Zu prüfen','Review'),pending.length],
          ['NutaDoc',projects.filter(p=>data.exports[p.id]).length],['Matrix',projects.filter(p=>p.matrix).length]]){
        const stat=el('div');stat.className='stack-metric';
        const meter=el('meter');meter.max=projects.length;meter.value=count;meter.setAttribute('aria-label',label);
        stat.append(el('strong',count),el('span',label),meter);stats.append(stat);
      }
      section.append(stats);
      const older=el('details');older.append(el('summary',t('Alle weiteren Projekte','More projects')));
      for(const [i,p] of schedule.entries()){
        const row=el('div'),page=p.activity?.page||'home';
        row.className='stack-activity';
        const open=async target=>{
          try{await save(p.id);location.assign(routes[target]||'/nutaflow/#'+target);}
          catch(e){info.textContent=e.message;}
        };
        const launch=el('button',p.name+' → '+(pages[page]||'NutaFlow'));
        launch.onclick=()=>open(page);
        row.append(launch,el('time',new Date(p.activity?.time||p.updated_at).toLocaleString()));
        const details=el('details');
        details.append(el('summary',t('Datenstand','Sources')),el('p','NutaFlow · '+new Date(p.updated_at).toLocaleString()));
        for(const [label,stamp] of [['NutaDoc',data.exports[p.id]],['Matrix',p.matrix]]){
          if(!stamp)continue;
          const previous=stamp==='draft'?t('Entwurf','Draft'):new Date(stamp).toLocaleString();
          details.append(el('p',label+' ← NutaFlow · '+previous));
          if(stale(p,stamp)){
            const action=el('button',label+' · '+t('Änderungen prüfen','Review changes'));
            action.onclick=()=>open('rules');row.append(action);
          }
        }
        row.append(details);
        (i<3||pending.includes(p)?section:older).append(row);
      }
      if(older.children.length>1)section.append(older);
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
            order:q.sort?(({tasks:'operationDescription',categories:'key'}[q.resource]||'name')+' '+q.sort):'',fields:q.fields,limit:q.limit,all_pages:false});
          byId('url').value='';
          byId('url').dispatchEvent(new Event('input'));
          info.textContent=t('Ziel und Filter vor dem Start prüfen','Check target and filters before running');
        }
      }
    }
  });
  function transferable(q){
    return ['vms','clusters','subnets','images','storage','categories','tasks','files','volumes','recovery','alerts','lcm'].includes(q.resource);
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
    const read=()=>({resource:byId('resource').value,field:byId('filter-field').value,op:byId('operator-label').hidden?'none':byId('operator').value,
      value:byId('operator-label').hidden||!byId('operator').value||byId('operator').value==='none'?'':byId('name').value,limit:byId('limit').value,sort:byId('order-label').hidden?'':byId('sort').value,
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
      if(q.value.length>200 || (q.field==='memorySizeBytes' && q.value && !/^\d{1,15}$/.test(q.value))){
        alert(t('Bitte Filterwert prüfen','Check the filter value'));return;
      }
      if(!transferable(q)){
        alert(t('Ressource nicht verfügbar.','Resource unavailable.'));return;
      }
      sessionStorage.setItem('stack-transfer',JSON.stringify({...q,id:active?.id||''}));
      location.assign('/nutapi/live/');
    });
  }
})();
