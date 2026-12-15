(() => {
  const api = '/api/desktop/workspace';
  const byId = id => document.getElementById(id);
  const el = (tag, text) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    return node;
  };
  const t = window.suiteText;
  const icons = {
    NutaStack:'M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5',
    NutaFlow:'M3 3h7v7H3z M14 14h7v7h-7z M10 6h5a3 3 0 0 1 3 3v5 M6 10v5a3 3 0 0 0 3 3h5',
    NutaDoc:'M5 2h9l5 5v15H5z M14 2v6h5 M9 12h6 M9 16h4',
    NutaView:'M3 4h18v16H3z M3 9h18 M3 14h18 M10 9v11',
    NutaLLM:'M4 4h16v12H9l-5 5z M8 8h8 M8 12h5',
    NutAPI:'M7 6l-6 6 6 6 M17 6l6 6-6 6 M14 3l-4 18'
  };
  function icon(name){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    const path=document.createElementNS(svg.namespaceURI,'path');
    path.setAttribute('d',icons[name]);
    svg.setAttribute('viewBox','0 0 24 24');
    svg.setAttribute('aria-hidden','true');
    svg.classList.add('stack-icon');
    svg.append(path);
    return svg;
  }
  function navigation(){
    const anchor=document.querySelector('.stack-navigation')||byId('stack-workspace');
    if(!anchor)return;
    const nav=anchor.tagName==='NAV'?anchor:el('nav');
    if(nav!==anchor)anchor.replaceWith(nav);
    nav.className='stack-navigation';
    nav.setAttribute('aria-label','NutaStack');
    nav.setAttribute('data-no-i18n','');
    const nkp=!window.nutaStackDesktopLanguage;
    const tools={NutaStack:nkp?'/nutastack/':'/',NutaFlow:'/nutaflow/',NutaDoc:'/nutadoc/'};
    if(nkp)tools.NutaView='/nutaview/';
    tools.NutAPI='/nutapi/';
    if(!nkp)tools.NutaLLM='/nutallm/';
    const current=Object.keys(tools).find(name=>name!=='NutaStack' && location.pathname.startsWith(tools[name]))||'NutaStack';
    document.documentElement.dataset.suite=current;
    const links=el('div');
    links.className='stack-links';
    for(const [name,url] of Object.entries(tools)){
      const a=el('a',name);
      a.href=url;
      if(name===current)a.setAttribute('aria-current','page');
      a.prepend(icon(name));
      links.append(a);
    }
    const version=nav.querySelector('.stack-version');
    nav.replaceChildren(links);
    if(version)nav.append(version);
    for(const tool of document.querySelectorAll('.tool-list .tool')){
      const name=tool.querySelector('h3').textContent;
      if(icons[name])tool.prepend(icon(name));
    }
    return nav;
  }
  function preferences(bar,mode,picker,info){
    const language=window.NutaStackLanguage;
    const portal=byId('stack-language');
    const select=portal||el('select');
    select.className='suite-language';
    if(!portal && language){
      for(const [code,label] of language.catalog)select.add(new Option(label,code));
      select.value=language.get();
      select.onchange=async()=>{
        if(!await language.set(select.value))info.textContent=t('Sprache nicht gespeichert','Language could not be saved');
      };
    }
    if(language)bar.append(select);
    if(window.nutaStackDesktopLanguage){
      const ai=label('a','KI-Anbindung','AI connection');
      ai.href='/#ai-settings';
      ai.className='suite-ai';
      bar.append(ai);
    }
    function translate(){
      if(language)select.value=language.get();
      select.setAttribute('aria-label',t('Sprache','Language'));
      picker.setAttribute('aria-label',t('Projekt','Project'));
      picker.options[0].text=t('Kein Projekt','No project');
      mode.setAttribute('aria-label',t('Darstellung','Appearance'));
      mode.options[0].text=t('System','System');
      mode.options[1].text=t('Dunkel','Dark');
      mode.options[2].text=t('Hell','Light');
      for(const node of document.querySelectorAll('[data-suite-de]')){
        node.textContent=(node.dataset.prefix||'')+t(node.dataset.suiteDe,node.dataset.suiteEn);
      }
    }
    translate();
    window.addEventListener('nutastack-language-change',event=>{
      translate();
      // Older NKP apps still listen to their own language picker.
      if(window.nutaStackDesktopLanguage)return;
      const native=byId('btnLangToggle')||byId('nsLangSel');
      if(native && native.value!==event.detail && [...native.options].some(o=>o.value===event.detail)){
        native.value=event.detail;
        native.dispatchEvent(new Event('change'));
      }
    });
  }
  function label(tag,de,en){
    const node=el(tag,t(de,en));
    node.dataset.suiteDe=de;
    node.dataset.suiteEn=en;
    return node;
  }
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
    const nav = navigation();
    if(!nav)return;
    const data = await state || {projects:[],templates:[],theme:'auto'};
    const {projects,active,environment} = data;
    let id = active?.id || '';
    const bar = el('div');
    bar.className = 'stack-context';
    nav.insertBefore(bar,nav.querySelector('.stack-version'));
    const picker = el('select');
    picker.setAttribute('aria-label',t('Projekt','Project'));
    picker.add(new Option(t('Kein Projekt','No project'),''));
    for(const p of projects) picker.add(new Option(p.name,p.id));
    picker.value = id;
    const info = el('span', [environment,active && (data.source||'NutaFlow'),active && new Date(active.updated_at).toLocaleString()].filter(Boolean).join(' · '));
    picker.className='suite-project';
    info.className='suite-info';
    info.setAttribute('role','status');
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
      const root=document.documentElement;
      root.dataset.theme=root.dataset.stackMode;
      // The legacy Neo diagram palette is dark-only. Preserve the user's saved choice.
      if(window.NutaStack?.getLook)root.dataset.look=light?'classic':window.NutaStack.getLook();
    }
    mode.onchange = () => { theme(); save('',undefined,{theme:mode.value}).catch(e=>info.textContent=e.message); };
    media.addEventListener('change',theme);
    theme();
    mode.className='suite-mode';
    bar.append(mode);
    preferences(bar,mode,picker,info);
    window.dispatchEvent(new CustomEvent('nutastack-shell-ready'));
    if(byId('simulate') || byId('all-pages')){
      const switching=el('div');
      switching.className='suite-query-mode';
      const simulation=label('a','Simulation','Simulation');
      simulation.href='/nutapi/';
      const live=label('a','Live · Nur lesen','Live · Read only');
      live.href='/nutapi/live/';
      const activeMode=byId('simulate')?simulation:live;
      activeMode.setAttribute('aria-current','page');
      activeMode.removeAttribute('href');
      new ResizeObserver(()=>{
        switching.style.top=getComputedStyle(nav).position==='sticky'?nav.offsetHeight+'px':'0px';
      }).observe(nav);
      switching.append(simulation,live);
      document.querySelector('main').prepend(switching);
      // The separate transfer button carries the query, these links switch modes only.
      document.querySelector('#query > p > a[href="/nutapi/"]')?.parentElement.remove();
    }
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
      section.append(label('h2','Weiterarbeiten','Resume'));
      const pages=()=>({home:'NutaFlow',diagram:t('Diagramm','Diagram'),hardware:'Hardware',rack:'Rack',rules:'Matrix',
        foundation:'Foundation',options:t('Optionen','Options'),reconcile:t('Abgleich','Reconcile'),review:'Review',flowdiscovery:'Discovery',
        pcimport:'Prism Central',doc:'NutaDoc',simulation:'NutAPI',live:'NutAPI Live'});
      const routes={doc:'/nutadoc/',simulation:'/nutapi/',live:'/nutapi/live/'};
      const schedule=[...projects].sort((a,b)=>Number(b.id===id)-Number(a.id===id)||Date.parse(b.activity?.time||b.updated_at)-Date.parse(a.activity?.time||a.updated_at));
      const stale=(p,stamp)=>stamp && stamp!==p.updated_at;
      const pending=schedule.filter(p=>stale(p,data.exports[p.id])||stale(p,p.matrix));
      const stats=el('div');
      for(const [title,count] of [[label('span','Projekte','Projects'),projects.length],[label('span','Zu prüfen','Review'),pending.length],
          ['NutaDoc',projects.filter(p=>data.exports[p.id]).length],['Matrix',projects.filter(p=>p.matrix).length]]){
        const stat=el('div');stat.className='stack-metric';
        stat.append(el('strong',count),typeof title==='string'?el('span',title):title);stats.append(stat);
      }
      section.append(stats);
      const older=el('details');older.append(label('summary','Weitere Projekte','More projects'));
      for(const [i,p] of schedule.entries()){
        const row=el('div'),page=p.activity?.page||'home';
        row.className='stack-activity';
        const open=async target=>{
          try{await save(p.id);location.assign(routes[target]||'/nutaflow/#'+target);}
          catch(e){info.textContent=e.message;}
        };
        const launch=el('button');
        const updateTitle=()=>{launch.textContent=p.name+' → '+(pages()[page]||'NutaFlow');};
        updateTitle();
        window.addEventListener('nutastack-language-change',updateTitle);
        launch.onclick=()=>open(page);
        function timestamp(tag, stamp, prefix=''){
          const node=el(tag);
          function refresh(){
            const locale=window.NutaStackLanguage.htmlLang();
            node.textContent=prefix+(stamp==='draft'?t('Entwurf','Draft'):new Date(stamp).toLocaleString(locale));
          }
          refresh();
          window.addEventListener('nutastack-language-change',refresh);
          return node;
        }
        row.append(launch,timestamp('time',p.activity?.time||p.updated_at));
        const details=el('details');
        details.append(label('summary','Datenstand','Sources'),timestamp('p',p.updated_at,'NutaFlow · '));
        for(const [label,stamp] of [['NutaDoc',data.exports[p.id]],['Matrix',p.matrix]]){
          if(!stamp)continue;
          details.append(timestamp('p',stamp,label+' ← NutaFlow · '));
          if(stale(p,stamp)){
            const action=el('button');
            action.dataset.prefix=label+' · ';
            action.dataset.suiteDe='Änderungen prüfen';
            action.dataset.suiteEn='Review changes';
            action.textContent=action.dataset.prefix+t(action.dataset.suiteDe,action.dataset.suiteEn);
            action.onclick=()=>open('rules');row.append(action);
          }
        }
        row.append(details);
        (i<3?section:older).append(row);
      }
      if(older.children.length>1)section.append(older);
      byId('tools-title').closest('section').before(section);
    }
    if(byId('tools') && location.pathname.startsWith('/nutastack/'))setupToolSearch(byId('tools'));
    if(byId('simulate')) setupQueries(data);
    window.addEventListener('stack-environment',e=>{
      info.textContent=e.detail+' · NutaFlow';
    });
    if(byId('all-pages')) {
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
  function setupToolSearch(grid){
    const search=el('input');
    const status=el('span');
    const row=el('div');
    row.className='suite-search';
    search.type='search';
    status.setAttribute('role','status');
    row.append(search,status);
    grid.before(row);
    function filter(){
      const term=search.value.trim().toLowerCase();
      let count=0;
      for(const tool of grid.children){
        tool.hidden=!tool.textContent.toLowerCase().includes(term);
        if(!tool.hidden)count++;
      }
      status.textContent=term?count+t(' Treffer',' matches'):'';
    }
    function localize(){
      search.placeholder=t('Werkzeuge suchen','Search tools');
      search.setAttribute('aria-label',search.placeholder);
      filter();
    }
    localize();
    search.oninput=filter;
    window.addEventListener('nutastack-language-change',localize);
  }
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
    window.addEventListener('nutastack-language-change',()=>{
      list.options[0].text=t('Vorlage laden','Load template');
      list.setAttribute('aria-label',t('Abfragevorlagen','Query templates'));
    });
    const read=()=>({resource:byId('resource').value,field:byId('filter-field').value,op:byId('operator-label').hidden?'none':byId('operator').value,
      value:byId('operator-label').hidden||!byId('operator').value||byId('operator').value==='none'?'':byId('name').value,limit:byId('limit').value,sort:byId('order-label').hidden?'':byId('sort').value,
      fields:[...byId('fields').querySelectorAll('input:checked')].map(x=>x.value)});
    list.onchange=()=>{
      const q=templates[list.value];
      remove.disabled=!active||!q;
      if(!q)return;
      byId('resource').value=q.resource;
      byId('resource').dispatchEvent(new Event('change'));
      byId('filter-field').value=q.field;
      byId('filter-field').dispatchEvent(new Event('change'));
      for(const [key,value] of Object.entries({operator:q.op,name:q.value,limit:q.limit,sort:q.sort}))byId(key).value=value;
      byId('fields').querySelectorAll('input').forEach(x=>x.checked=q.fields.includes(x.value));
      byId('operator').dispatchEvent(new Event('change'));
    };
    const button=(de,en,action)=>{
      const b=label('button',de,en);
      b.type='button'; b.onclick=action; tools.append(b); return b;
    };
    tools.append(list);
    if(!active)tools.append(label('small','Wähle ein Projekt für Vorlagen.','Choose a project to use templates.'));
    list.disabled=!active;
    button('Speichern','Save',async()=>{
      const title=prompt(t('Vorlagenname','Template name'))?.trim();
      if(!title)return;
      if(templates.some(q=>q.title===title) && !confirm(t('Vorlage ersetzen?','Replace template?')))return;
      const next=[...templates.filter(x=>x.title!==title),{title,...read()}];
      try{await save(active.id,next);templates=next;refresh();remove.disabled=true;}catch(e){alert(e.message);}
    }).disabled=!active;
    const remove=button('Löschen','Delete',async()=>{
      if(!templates[list.value] || !confirm(t('Vorlage löschen?','Delete template?')))return;
      const next=templates.filter((_,i)=>String(i)!==list.value);
      try{await save(active.id,next);templates=next;refresh();remove.disabled=true;}catch(e){alert(e.message);}
    });
    remove.disabled=true;
    button('Abfrage live öffnen','Open query in live mode',()=>{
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
