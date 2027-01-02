(() => {
  // Paint the last known palette before the workspace request answers.
  try {
    const last=localStorage.getItem('nutastack_mode');
    if(last)document.documentElement.dataset.stackMode=last;
    document.documentElement.toggleAttribute('data-grinch',localStorage.getItem('nutastack_grinch')==='on');
  } catch { /* Storage can be disabled. */ }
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
    NutaCheck:'M12 3l8 3v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V6z M8 12l3 3 5-6',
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
    if(name==='NutaStack'){
      const star=document.createElementNS(svg.namespaceURI,'path');
      star.setAttribute('d','M12 -5v5M9.5 -2.5h5');
      star.classList.add('edition-star');
      svg.append(star);
    }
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
    const tools={NutaStack:nkp?'/nutastack/':'/'};
    if(!nkp)tools.NutaCheck='/nutacheck/';
    Object.assign(tools,{NutaFlow:'/nutaflow/',NutaDoc:'/nutadoc/'});
    if(nkp)tools.NutaView='/nutaview/';
    tools.NutAPI='/nutapi/';
    if(!nkp)tools.NutaLLM='/nutallm/';
    const current=Object.keys(tools).find(name=>name!=='NutaStack' && location.pathname.startsWith(tools[name]))||'NutaStack';
    document.documentElement.dataset.suite=current;
    for(const tool of document.querySelectorAll('.tool-list .tool')){
      const name=tool.querySelector('h3').textContent;
      if(icons[name])tool.prepend(icon(name));
    }
    // The desktop builds its sidebar in stack-side.js once the project state is known.
    if(window.StackSide)return nav;
    const links=el('div');
    links.className='stack-links';
    for(const [name,url] of Object.entries(tools)){
      const a=el('a',name);
      a.href=url;
      a.dataset.tool=name;
      if(name===current)a.setAttribute('aria-current','page');
      a.prepend(icon(name));
      links.append(a);
    }
    const version=nav.querySelector('.stack-version');
    nav.replaceChildren(links);
    if(version)nav.append(version);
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
  // The desktop sends the state with the page. NKP asks for it.
  const sent = () => { const node = byId('stack-state'); return node && JSON.parse(node.textContent); };
  const ask = () => fetch(api,{cache:'no-store'}).then(r => r.ok ? r.json() : null).catch(()=>null);
  const state = window.nutaStackDesktopLanguage
    ? new Promise(done => document.addEventListener('DOMContentLoaded',() => done(sent() || ask()),{once:true})) : ask();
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
    const side = window.StackSide;
    if (typeof data.grinch === 'boolean') {
      document.documentElement.toggleAttribute('data-grinch', data.grinch);
      try { localStorage.setItem('nutastack_grinch',data.grinch?'on':'off'); } catch {}
    }
    let id = active?.id || '';
    const bar = el('div');
    bar.className = 'stack-context';
    nav.insertBefore(bar,nav.querySelector('.stack-version'));
    const picker = el('select');
    picker.setAttribute('aria-label',t('Projekt','Project'));
    picker.add(new Option(t('Kein Projekt','No project'),''));
    for(const p of projects) picker.add(new Option(p.name,p.id));
    picker.value = id;
    const stamp = (project,...parts) => [...parts,new Date(project.updated_at).toLocaleString(window.NutaStackLanguage?.htmlLang(),{dateStyle:'short',timeStyle:'short'})].filter(Boolean).join(' · ');
    const info = el('span', active ? stamp(active,environment,data.source||'NutaFlow') : '');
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
      info.textContent=stamp(current.active,current.environment,current.source||'NutaFlow');
    });
    picker.onchange = async () => {
      const next = picker.value;
      picker.value = id;
      if(window.stackBeforeSwitch){
        if(!await window.stackBeforeSwitch())return;
      }else if(location.pathname!=='/' && !confirm(t('Projekt wechseln? Ungespeicherte Eingaben gehen verloren.','Switch projects? Unsaved edits will be lost.')))return;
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
      try { localStorage.setItem('nutastack_mode',root.dataset.stackMode); } catch { /* Storage can be disabled. */ }
      // In the suite both themes use the full diagram controls. Keep the standalone look preference intact.
      if(root.dataset.suite==='NutaFlow')root.dataset.look='neo';
      else if(window.NutaStack?.getLook)root.dataset.look=light?'classic':window.NutaStack.getLook();
    }
    const wipe=()=>window.StackMotion?StackMotion.wipe(theme,mode):theme();
    mode.onchange = () => { wipe(); save('',undefined,{theme:mode.value}).catch(e=>info.textContent=e.message); };
    media.addEventListener('change',()=>{if(mode.value==='auto')wipe();});
    theme();
    mode.className='suite-mode';
    bar.append(mode);
    preferences(bar,mode,picker,info);
    if(side)side.mount({nav,bar,picker,info,mode,data,language:bar.querySelector('.suite-language'),version:document.querySelector('.side-version'),icons:icon});
    window.dispatchEvent(new CustomEvent('nutastack-shell-ready'));
    // The sidebar lists both modes.
    if(!side && (byId('simulate') || byId('all-pages'))){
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
    window.addEventListener(side?'stack-feature':'stack-task',event=>{if(!side||side.tool?.key==='flow')activity(event.detail);});
    nav.addEventListener('click',async event=>{
      const link=event.target.closest('a');
      if(!link||!window.stackBeforeSwitch||event.ctrlKey||event.metaKey)return;
      // Another function of the same page. Nothing is unloaded.
      if(link.hash && link.pathname===location.pathname)return;
      event.preventDefault();
      if(await window.stackBeforeSwitch())location.assign(link.href);
    });
    if(byId('tools-title') && projects.length)recentProjects(data);
    else if(byId('recent-projects')){
      const empty=el('section');
      empty.className='stack-recent';
      const start=label('a','Noch keine Projekte. Das erste beginnt in NutaFlow.','No projects yet. The first one starts in NutaFlow.');
      start.href='/nutaflow/';
      if(side)start.onclick=event=>{event.preventDefault();side.newProject();};
      empty.append(label('h2','Projekte','Projects'),start);
      byId('recent-projects').append(empty);
    }
    if(byId('tools') && location.pathname.startsWith('/nutastack/'))setupToolSearch(byId('tools'));
    if(byId('simulate')) setupQueries(data);
    window.addEventListener('stack-environment',e=>{
      if(side)return;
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
  function recentProjects(data){
    const {projects,active}=data;
    const id=active?.id||'';
    const info=document.querySelector('.suite-info');
    const motion=window.StackMotion;
    const desktop=Boolean(window.nutaStackDesktopLanguage);
    const section=el('section');
    section.className='stack-recent';
    section.append(desktop?label('h2','Projekte','Projects'):label('h2','Weiterarbeiten','Resume'));
    const pages=()=>({home:'NutaFlow',products:t('Produkte','Products'),network:t('Netzwerk-Werte','Network values'),extract:t('Aus Text übernehmen','Extract from text'),diagram:t('Diagramm','Diagram'),hardware:'Hardware',rack:'Rack',rules:'Matrix',
      foundation:'Foundation',options:t('Optionen','Options'),reconcile:t('Abgleich','Reconcile'),review:'Review',flowdiscovery:'Discovery',
      pcimport:'Prism Central',doc:'NutaDoc',simulation:'NutAPI',live:'NutAPI Live'});
    const routes={doc:'/nutadoc/',simulation:'/nutapi/',live:'/nutapi/live/'};
    const removed=new Set();
    const schedule=[...projects].sort((a,b)=>Number(b.id===id)-Number(a.id===id)||Date.parse(b.activity?.time||b.updated_at)-Date.parse(a.activity?.time||a.updated_at));
    const stale=(p,stamp)=>stamp && stamp!==p.updated_at;
    const metrics=[
      // On the desktop the list below shows every project under the same heading.
      ...(desktop?[]:[[label('span','Projekte','Projects'),list=>list.length,true]]),
      [label('span','Zu prüfen','Review'),list=>list.filter(p=>stale(p,data.exports[p.id])||stale(p,p.matrix)).length],
      [el('span','NutaDoc'),list=>list.filter(p=>data.exports[p.id]).length],
      [el('span','Matrix'),list=>list.filter(p=>p.matrix).length],
    ].map(([title,count,always])=>{
      const stat=el('div'),value=el('strong');
      stat.className='stack-metric';
      stat.append(value,title);
      return {stat,value,count,always};
    });
    const stats=el('div');
    stats.append(...metrics.map(m=>m.stat));
    function count(){
      const left=projects.filter(p=>!removed.has(p.id));
      for(const m of metrics){
        const value=m.count(left);
        if(m.last===value)continue;
        m.last=value;
        m.stat.hidden=!value&&!m.always;
        motion?motion.odometer(m.value,value):m.value.textContent=value;
      }
    }
    count();
    section.append(stats);
    function timestamp(tag, stamp, prefix=''){
      const node=el(tag);
      function refresh(){
        const locale=window.NutaStackLanguage.htmlLang();
        node.textContent=prefix+(stamp==='draft'?t('Entwurf','Draft'):new Date(stamp).toLocaleString(locale,{dateStyle:'medium',timeStyle:'short'}));
      }
      refresh();
      window.addEventListener('nutastack-language-change',refresh);
      return node;
    }
    let openRow=null;
    function projectActions(p,row,track){
      const actions=el('div');
      actions.className='row-actions';
      const download=label('a','Exportieren','Export');
      download.href='/api/desktop/projects/'+encodeURIComponent(p.id)+'/export';
      download.download=p.name+'.json';
      const remove=label('button','Löschen','Delete');
      remove.type='button';
      const rename=label('button','Umbenennen','Rename'),copy=label('button','Duplizieren','Duplicate');
      const change=async(path,method,data)=>{
        const response=await fetch('/api/desktop/projects/'+encodeURIComponent(p.id)+path,{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
        if(!response.ok)throw Error('projects');
        location.reload();
      };
      rename.type=copy.type='button';
      rename.onclick=()=>window.StackSide.askName({title:t('Projekt umbenennen','Rename project'),confirm:t('Umbenennen','Rename'),value:p.name,action:name=>change('','PUT',{name})});
      copy.onclick=()=>change('/duplicate','POST',{}).catch(()=>motion.toast(t('Projektzugriff fehlgeschlagen.','Could not access the projects.'),{kind:'error'}));
      actions.append(rename,copy,download,remove);
      const more=el('button','⋯');
      more.type='button';
      more.className='row-more';
      more.setAttribute('aria-expanded','false');
      const name=()=>more.setAttribute('aria-label',t('Aktionen für {0}','Actions for {0}').replace('{0}',()=>p.name));
      name();
      window.addEventListener('nutastack-language-change',name);
      track.append(more);
      row.prepend(actions);
      const toggle=motion.swipe(row,track,actions);
      row.addEventListener('swipe',event=>{
        more.setAttribute('aria-expanded',String(event.detail));
        if(event.detail){if(openRow&&openRow!==toggle)openRow(false);openRow=toggle;}
        else if(openRow===toggle)openRow=null;
      });
      more.onclick=()=>toggle();
      row.addEventListener('keydown',event=>{
        if(event.key==='Escape'&&row.classList.contains('is-open')){toggle(false);more.focus();}
      });
      // The project is deleted once the message with the undo button is gone.
      remove.onclick=async()=>{
        let settled=false;
        async function restore(){
          settled=true;
          removeEventListener('pagehide',commit);
          removed.delete(p.id);
          row.hidden=false;
          toggle(false);
          count();
        }
        async function commit(){
          if(settled)return;
          settled=true;
          removeEventListener('pagehide',commit);
          try{
            const response=await fetch('/api/desktop/projects/'+encodeURIComponent(p.id),{method:'DELETE',keepalive:true});
            if(!response.ok)throw Error();
            if(p.id===id)return location.reload();
            const option=[...document.querySelector('.suite-project').options].find(o=>o.value===p.id);
            option?.remove();
          }catch{
            restore();
            motion.toast(t('Projektzugriff fehlgeschlagen.','Could not access the projects.'),{kind:'error'});
          }
        }
        removed.add(p.id);
        count();
        addEventListener('pagehide',commit);
        motion.toast(t('{0} gelöscht','{0} deleted').replace('{0}',()=>p.name),
          {time:7000,action:t('Rückgängig','Undo'),onAction:restore,onExpire:commit});
        await motion.collapse(row);
        if(!removed.has(p.id))row.hidden=false;
      };
    }
    const older=el('details');older.append(label('summary','Weitere Projekte','More projects'));
    for(const [i,p] of schedule.entries()){
      const row=el('div'),track=el('div'),page=p.activity?.page||'home';
      row.className='stack-activity';
      if(p.id===id)row.dataset.active='';
      track.className='row-track';
      const open=async target=>{
        try{await save(p.id);location.assign(routes[target]||'/nutaflow/#'+target);}
        catch(e){info.textContent=e.message;}
      };
      const launch=el('button'),place=el('span');
      launch.type='button';
      launch.className='stack-open';
      const updateTitle=()=>{place.textContent=pages()[page]||'NutaFlow';};
      updateTitle();
      window.addEventListener('nutastack-language-change',updateTitle);
      launch.append(el('strong',p.name),place,timestamp('time',p.activity?.time||p.updated_at));
      launch.onclick=()=>open(page);
      track.append(launch);
      row.append(track);
      if(desktop&&motion)projectActions(p,row,track);
      const details=el('details');
      details.append(label('summary','Datenstand','Sources'),timestamp('p',p.updated_at,'NutaFlow, '));
      for(const [name,stamp] of [['NutaDoc',data.exports[p.id]],['Matrix',p.matrix]]){
        if(!stamp)continue;
        details.append(timestamp('p',stamp,name+' ← NutaFlow, '));
        if(stale(p,stamp)){
          const action=label('button','Änderungen prüfen','Review changes');
          action.className='row-review';
          action.dataset.prefix=name+': ';
          action.textContent=action.dataset.prefix+t(action.dataset.suiteDe,action.dataset.suiteEn);
          action.onclick=()=>open('rules');row.append(action);
        }
      }
      if(data.exports[p.id]||p.matrix)row.append(details);
      (i<5?section:older).append(row);
    }
    if(older.children.length>1)section.append(older);
    const host=byId('recent-projects');
    host?host.append(section):byId('tools-title').closest('section').before(section);
  }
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
