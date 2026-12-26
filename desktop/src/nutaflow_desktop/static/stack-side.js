/* Desktop shell: one sidebar for all tools, the search on Ctrl/Cmd K and the dialog for new projects.
   workspace.js loads the project state and hands its controls over. NKP keeps the shared top bar. */
(() => {
  if (!window.nutaStackDesktopLanguage) return;
  const root = document.documentElement;
  const t = window.suiteText;
  const catalog = window.StackCatalog;
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch { /* Storage can be disabled. */ } },
  };
  const tool = catalog.find(entry => location.pathname.startsWith(entry.url));
  const mac = /Mac/.test(navigator.platform);
  // Set before the first paint, so the page does not jump when the sidebar is built.
  root.dataset.shell = 'side';
  // The page appears complete: hidden until the sidebar stands, and in NutaFlow until the open project is in.
  root.dataset.starting = '';
  root.toggleAttribute('data-side-slim', store.get('nutastack_side') === 'slim');
  // A page change without a transition is no error: the other page may not take part, or motion is reduced.
  for (const moment of ['pageswap', 'pagereveal']) {
    addEventListener(moment, ({viewTransition: change}) => {
      if (change) for (const step of [change.ready, change.finished]) step?.catch(() => {});
    });
  }
  // The rack on the start page is populated once per session.
  if (location.pathname === '/' && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    try {
      if (!sessionStorage.getItem('nutastack_started')) root.dataset.boot = '';
      sessionStorage.setItem('nutastack_started', '1');
    } catch { /* Storage can be disabled. */ }
  }

  const drawn = {
    menu: 'M4 7h16M4 12h16M4 17h16', find: 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5 21 21',
    plus: 'M12 5v14M5 12h14', slim: 'M4 5h16v14H4zM9.5 5v14', open: 'm9 6 6 6-6 6',
    settings: 'M4 7h9M19 7h1M4 17h1M11 17h9M16 4.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 14.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z',
    folder: 'M3 6h6l2 2.5h10V19H3z',
  };
  function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('aria-hidden', 'true');
    svg.classList.add('stack-icon');
    const path = document.createElementNS(svg.namespaceURI, 'path');
    path.setAttribute('d', drawn[name]);
    svg.append(path);
    return svg;
  }
  function el(tag, className, ...children) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  }
  // Texts carry both source languages. render() fills them in and runs again after a language change.
  const texts = [];
  function text(node, pair) { texts.push(() => { node.textContent = t(...pair); }); node.textContent = t(...pair); return node; }
  function name(node, pair, hint = '') {
    const apply = () => { node.setAttribute('aria-label', t(...pair)); node.title = t(...pair) + hint; };
    texts.push(apply);
    apply();
    return node;
  }
  function button(className, pair, ...children) {
    const node = el('button', className, ...children);
    node.type = 'button';
    return pair ? name(node, pair) : node;
  }
  window.addEventListener('nutastack-language-change', () => texts.forEach(apply => apply()));

  const href = (entry, item) => item.url || entry.url + '#' + item.id;
  const features = entry => entry.groups.flatMap(group => group.items);
  const find = id => tool && features(tool).find(item => item.id === id);

  /* Active function */
  let current = null, headline = null;
  const marks = new Map();
  function setFeature(id) {
    const item = find(id) || null;
    if (item === current) return;
    if (current && item && headline) {
      window.StackMotion.enter(...[...headline.parentElement.children].filter(node => node.getClientRects().length).slice(0, 4));
    }
    current = item;
    markFeature();
    title();
    if (item) window.dispatchEvent(new CustomEvent('stack-feature', {detail: item.id}));
  }
  // Scrolls the list only. The page behind it keeps its place.
  function reveal(link) {
    const list = link.closest('.side-tools'), box = list?.getBoundingClientRect(), row = link.getBoundingClientRect();
    if (!box?.height || !row.height) return;
    list.scrollTop += Math.min(0, row.top - box.top) + Math.max(0, row.bottom - box.bottom);
  }
  function markFeature() {
    for (const [link, entry] of marks) {
      if (entry === current) { link.setAttribute('aria-current', 'page'); reveal(link); }
      else link.removeAttribute('aria-current');
    }
    document.querySelector('.side-tool.is-current>.side-row>a')?.setAttribute('aria-current', current ? 'true' : 'page');
    plug();
  }
  // Head of a function page: its name, what it is for and, where there is one, the step that usually follows.
  function pageHead() {
    const heading = el('h1'), about = el('p'), link = el('a', 'page-next');
    const node = el('div', 'page-head', el('div', '', heading, about), link);
    node.setAttribute('data-no-i18n', '');
    headline = node;
    let item = null, next = null;
    function fill() {
      node.hidden = !item;
      if (!item) return;
      heading.textContent = t(...item.name);
      about.textContent = t(...item.text);
      link.hidden = !next;
      if (next) { link.href = next.url; link.textContent = next.name ? t('Weiter: {0}', 'Next: {0}').replace('{0}', t(...next.name)) : t(...next.text); }
    }
    texts.push(fill);
    fill();
    return {node, link, show(found, following = null) { item = found; next = following; fill(); }};
  }
  // A tool can add its own list below its functions, such as the conversations of NutaLLM.
  let extra = null;
  function extend(node) {
    extra = node;
    nav?.querySelector('.is-current .side-features')?.append(node);
  }
  // The solid cable ends at the plug of the function in use.
  function plug() {
    const box = nav?.querySelector('.is-current .side-features');
    const link = box?.querySelector('[aria-current=page]');
    box?.classList.toggle('is-plugged', Boolean(link));
    box?.style.setProperty('--cable', link ? link.offsetTop + link.offsetHeight / 2 + 'px' : '0px');
  }
  const place = document.title;
  function title() {
    if (!tool) return;
    document.title = current ? `${t(...current.name)} · ${tool.name}` : place;
  }
  texts.push(title);

  /* Sidebar */
  let nav, panel;
  const drawer = matchMedia('(max-width: 900px)');
  function toggleDrawer(open = !nav.classList.contains('is-open')) {
    nav.classList.toggle('is-open', open);
    nav.querySelector('.side-menu').setAttribute('aria-expanded', String(open));
    panel.inert = drawer.matches && !open;
    if (open) panel.querySelector('a, button').focus();
  }
  function toolList(icons) {
    const list = el('div', 'side-tools');
    for (const entry of catalog) {
      const mine = entry === tool;
      const block = el('div', 'side-tool' + (mine ? ' is-current' : ''));
      block.dataset.tool = entry.name;
      const link = el('a', '', icons(entry.name), el('span', '', entry.name));
      link.href = entry.url;
      link.title = entry.name;
      if (mine) link.setAttribute('aria-current', 'page');
      const box = el('div', 'side-features');
      box.id = 'side-' + entry.key;
      box.hidden = !mine;
      const more = button('side-toggle', null, icon('open'));
      more.setAttribute('aria-controls', box.id);
      more.setAttribute('aria-expanded', String(mine));
      const describe = () => more.setAttribute('aria-label', t('Funktionen von {0}', 'Functions of {0}').replace('{0}', entry.name));
      texts.push(describe);
      describe();
      more.onclick = () => {
        const open = more.getAttribute('aria-expanded') !== 'true';
        more.setAttribute('aria-expanded', String(open));
        window.StackMotion.unfold(box, open);
      };
      for (const group of entry.groups) {
        const heading = text(el('h3'), group.name);
        const items = el('ul');
        for (const item of group.items) {
          const feature = text(el('a'), item.name);
          feature.href = href(entry, item);
          texts.push(() => { feature.title = t(...item.text); });
          feature.title = t(...item.text);
          if (mine) marks.set(feature, item);
          items.append(el('li', '', feature));
        }
        box.append(heading, items);
      }
      if (mine) box.append(el('i', 'side-plug'));
      block.append(el('div', 'side-row', link, more), box);
      list.append(block);
    }
    return list;
  }
  function connection(id, label, url) {
    const state = el('small');
    const link = el('a', 'side-connection', el('i'), text(el('span'), label), state);
    link.href = url;
    link.dataset.connection = id;
    return link;
  }
  function connections() {
    const lines = {
      prism: connection('prism', ['Prism Central', 'Prism Central'], '/#prism-connection'),
      ai: connection('ai', ['KI-Anbindung', 'AI connection'], '/#ai-settings'),
    };
    const known = {};
    function show(id, state, value) { known[id] = [state, value]; paint(id); }
    function paint(id) {
      const [state, value] = known[id];
      const line = lines[id];
      line.dataset.state = state;
      line.querySelector('small').textContent = value || (id === 'ai'
        ? t('Nicht eingerichtet', 'Not configured') : state === 'ok' ? t('Verbunden', 'Connected') : t('Nicht verbunden', 'Disconnected'));
    }
    texts.push(() => Object.keys(known).forEach(paint));
    const read = url => fetch(url, {cache: 'no-store'}).then(r => r.ok ? r.json() : {}, () => ({}));
    const prism = () => read('/api/desktop/prism/shared').then(c => show('prism', c.status === 'ready' ? 'ok' : 'missing'));
    const ai = () => read('/api/desktop/ai').then(c => show('ai', c.configured ? 'ok' : 'missing', c.configured ? c.model : ''));
    show('prism', 'missing');
    show('ai', 'missing');
    prism();
    ai();
    // The start page changes both connections, so follow its own status lines there.
    for (const [node, reload] of [['prism-status', prism], ['ai-summary', ai]]) {
      const status = document.getElementById(node);
      if (status) new MutationObserver(reload).observe(status, {attributes: true, attributeFilter: ['data-state']});
    }
    return el('div', 'side-connections', lines.prism, lines.ai);
  }
  function settings({mode, language, version}) {
    const menu = el('details', 'stack-more');
    const summary = el('summary', '', icon('settings'), text(el('span'), ['Einstellungen', 'Settings']));
    const field = (pair, control) => el('label', 'side-field', text(el('span'), pair), control);
    const box = el('div', 'stack-more-menu', field(['Darstellung', 'Appearance'], mode), field(['Sprache', 'Language'], language));
    if (version) box.append(version);
    menu.append(summary, box);
    return menu;
  }
  /* The theme switch. The new palette spreads from here, see StackMotion.wipe. */
  function themeSwitch(mode) {
    const node = button('side-mode', null);
    node.setAttribute('role', 'switch');
    node.innerHTML = '<span><svg viewBox="0 0 24 24" aria-hidden="true"><mask id="side-moon"><path fill="#fff" d="M0 0h24v24H0z"/><circle cx="12" cy="12" r="6"/></mask>'
      + '<path class="rays" d="M12 1.8v2.4M12 19.8v2.4M1.8 12h2.4M19.8 12h2.4M4.8 4.8l1.7 1.7M17.5 17.5l1.7 1.7M4.8 19.2l1.7-1.7M17.5 6.5l1.7-1.7"/>'
      + '<circle class="disc" cx="12" cy="12" r="5" mask="url(#side-moon)"/></svg></span>';
    const dark = () => root.dataset.stackMode !== 'light';
    const show = () => {
      node.setAttribute('aria-checked', String(dark()));
      node.setAttribute('aria-label', `${t('Darstellung', 'Appearance')}: ${t('Dunkel', 'Dark')}`);
      node.title = `${t('Darstellung', 'Appearance')}: ${dark() ? t('Dunkel', 'Dark') : t('Hell', 'Light')}`;
    };
    texts.push(show);
    show();
    new MutationObserver(show).observe(root, {attributes: true, attributeFilter: ['data-stack-mode']});
    node.onclick = () => {
      mode.value = dark() ? 'light' : 'dark';
      mode.dispatchEvent(new Event('change'));
    };
    return node;
  }
  function mount(parts) {
    ({nav} = parts);
    const {picker, info, icons, data} = parts;
    const brand = () => {
      const link = el('a', 'side-brand', icons('NutaStack'), el('span', '', 'NutaStack'));
      link.href = '/';
      if (!tool) link.setAttribute('aria-current', 'page');
      // A test build names itself, so it is not mistaken for the installed release.
      const [release, build] = (parts.version?.querySelector('.stack-version-number')?.textContent || '').split('-preview.');
      if (build) link.lastChild.append(el('small', '', `${release} Preview ${build}`));
      return link;
    };
    const menu = button('side-menu', ['Navigation', 'Navigation'], icon('menu'));
    menu.onclick = () => toggleDrawer();
    const quick = button('side-quick', ['Suchen', 'Search'], icon('find'));
    quick.onclick = openSearch;
    const slim = button('side-slim', null, icon('slim'));
    name(slim, ['Seitenleiste ein- oder ausklappen', 'Collapse or expand the sidebar'], mac ? ' (⌘ B)' : ' (Ctrl B)');
    slim.onclick = toggleSlim;
    const seek = button('side-find', null, icon('find'), text(el('span'), ['Suchen', 'Search']), el('kbd', '', mac ? '⌘ K' : 'Ctrl K'));
    seek.onclick = openSearch;
    const add = button('side-new', ['Neues Projekt', 'New project'], icon('plus'));
    add.onclick = () => newProject();
    const manage = tool?.key === 'flow' ? button('side-manage', ['Projekte verwalten', 'Manage projects'], icon('folder')) : name(el('a', 'side-manage', icon('folder')), ['Projekte verwalten', 'Manage projects']);
    if (manage.tagName === 'A') manage.href = '/#projects';
    else manage.onclick = () => window.dispatchEvent(new CustomEvent('stack-manage-projects'));
    const heading = text(el('span', 'side-label'), ['Projekt', 'Project']);
    const project = el('div', 'side-project', el('div', 'side-project-head', heading, manage, add), picker, info);
    parts.bar.replaceChildren(settings(parts));
    panel = el('div', 'side-panel',
      el('div', 'side-head', brand(), slim), project, seek, toolList(icons),
      el('div', 'side-foot', connections(), el('div', 'side-foot-row', parts.bar, themeSwitch(parts.mode))));
    nav.replaceChildren(el('div', 'side-bar', menu, brand(), quick), panel);
    const shade = el('div', 'side-shade');
    shade.onclick = () => toggleDrawer(false);
    nav.append(shade);
    panel.inert = drawer.matches;
    drawer.addEventListener('change', () => toggleDrawer(false));
    panel.addEventListener('click', event => { if (event.target.closest('a')) toggleDrawer(false); });
    nav.addEventListener('keydown', event => {
      if (event.key === 'Escape' && nav.classList.contains('is-open') && !nav.querySelector('details[open]')) {
        toggleDrawer(false);
        menu.focus();
      }
    });
    delete root.dataset.starting;
    if (tool?.key === 'flow' && data.active) {
      root.dataset.filling = '';
      addEventListener('stack-loaded', () => requestAnimationFrame(() => { delete root.dataset.filling; }), {once: true});
    }
    projects = data.projects;
    // A tool can open its function before the sidebar is there.
    if (extra) extend(extra);
    markFeature();
    if (tool?.key === 'api') {
      const id = location.pathname.startsWith('/nutapi/live/') ? 'live' : 'simulation';
      const head = pageHead();
      head.show(find(id));
      document.querySelector('main').prepend(head.node);
      setFeature(id);
    }
  }
  function toggleSlim() {
    const small = root.toggleAttribute('data-side-slim');
    store.set('nutastack_side', small ? 'slim' : 'wide');
  }

  /* One dialog asks for a project name: new project, saving open entries and renaming. */
  let projects = [];
  function askName({title: heading, confirm, value = '', action}) {
    const dialog = el('dialog', 'side-dialog');
    const input = el('input');
    input.type = 'text';
    input.maxLength = 200;
    input.required = true;
    input.autocomplete = 'off';
    input.value = value;
    const problem = el('p', 'side-problem');
    problem.setAttribute('role', 'alert');
    const cancel = button('button secondary', null, t('Abbrechen', 'Cancel'));
    cancel.onclick = () => dialog.close();
    const ok = el('button', 'button', confirm);
    const head = el('h2', '', heading);
    head.id = 'side-dialog-title';
    dialog.setAttribute('aria-labelledby', head.id);
    const form = el('form', '', head, el('label', 'side-field', el('span', '', t('Kunde oder Projekt', 'Customer or project')), input),
      problem, el('div', 'side-actions', ok, cancel));
    form.onsubmit = async event => {
      event.preventDefault();
      const label = input.value.trim();
      if (!label) return;
      ok.disabled = true;
      try { if (await action(label) !== false) dialog.close(); }
      catch { problem.textContent = t('Projektzugriff fehlgeschlagen.', 'Could not access the projects.'); }
      ok.disabled = false;
    };
    dialog.append(form);
    dialog.addEventListener('close', () => dialog.remove());
    dialog.addEventListener('click', event => { if (event.target === dialog) dialog.close(); });
    document.body.append(dialog);
    dialog.showModal();
    input.select();
  }
  async function openProject(id) {
    await window.StackWorkspace.save(id);
    location.assign('/nutaflow/#products');
    if (tool?.key === 'flow') location.reload();
  }
  function newProject() {
    askName({title: t('Neues Projekt', 'New project'), confirm: t('Projekt anlegen', 'Create project'), async action(label) {
      if (window.stackBeforeSwitch && !await window.stackBeforeSwitch()) return false;
      const response = await fetch('/api/desktop/projects', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: label, data: {app: 'NutaFlow', customerName: label, configurationName: label}})});
      if (!response.ok) throw Error('projects');
      await openProject((await response.json()).id);
    }});
  }

  /* Search over functions, projects and settings */
  let search;
  function actions() {
    const press = id => () => { const node = document.getElementById(id); if (node) node.click(); else location.assign('/#' + id); };
    const choose = (selector, value) => () => {
      const select = nav.querySelector(selector);
      select.value = value;
      select.dispatchEvent(new Event('change'));
    };
    const settings = t('Einstellungen', 'Settings');
    const list = [
      {name: t('Neues Projekt', 'New project'), kind: t('Projekt', 'Project'), run: () => newProject()},
      {name: 'Prism Central', text: t('Verbindung für alle Werkzeuge', 'Connection for all tools'), kind: settings, url: '/#prism-connection'},
      {name: t('KI-Anbindung', 'AI connection'), text: 'OpenAI Claude Gemini Ollama', kind: settings, url: '/#ai-settings'},
      {name: t('Projekte sichern', 'Back up projects'), kind: t('Projekte', 'Projects'), words: 'Backup Export', run: press('saveAll')},
      {name: t('Kopien importieren', 'Import copies'), kind: t('Projekte', 'Projects'), words: 'Restore JSON', run: press('restoreAll')},
      {name: t('Software-Updates', 'Software updates'), kind: settings, url: '/#software-updates'},
      {name: t('Technische Details', 'Technical details'), kind: settings, url: '/#technical-details'},
      {name: t('Minispiele', 'Minigames'), kind: settings, words: 'Tetris Snake 2048', url: '/#minigames'},
    ];
    for (const [value, label] of [['auto', t('System', 'System')], ['dark', t('Dunkel', 'Dark')], ['light', t('Hell', 'Light')]]) {
      list.push({name: `${t('Darstellung', 'Appearance')}: ${label}`, kind: settings, words: 'Theme Dark Light', run: choose('.suite-mode', value)});
    }
    for (const [code, label] of window.NutaStackLanguage.catalog) {
      list.push({name: `${t('Sprache', 'Language')}: ${label}`, kind: settings, words: 'Language ' + code, quiet: true, run: choose('.suite-language', code)});
    }
    return list;
  }
  function entries() {
    const own = [], other = [];
    for (const entry of catalog) for (const group of entry.groups) for (const item of group.items) {
      (entry === tool ? own : other).push({name: t(...item.name), text: t(...item.text), words: `${item.words || ''} ${entry.name} ${t(...group.name)}`,
        kind: entry.name, wire: entry.key, url: href(entry, item)});
    }
    const open = projects.map(p => ({name: p.name, kind: t('Projekt', 'Project'), run: async () => {
      try { if (!window.stackBeforeSwitch || await window.stackBeforeSwitch()) await openProject(p.id); }
      catch { window.StackMotion.toast(t('Projektzugriff fehlgeschlagen.', 'Could not access the projects.'), {kind: 'error'}); }
    }}));
    return [...own, ...(tool ? [] : open), ...other, ...(tool ? open : []), ...actions()];
  }
  function rank(entry, words) {
    const label = entry.name.toLowerCase();
    const all = `${label} ${entry.text || ''} ${entry.words || ''} ${entry.kind}`.toLowerCase();
    if (!words.every(word => all.includes(word))) return -1;
    return words.reduce((sum, word) => sum + (label.startsWith(word) ? 3 : label.includes(word) ? 2 : 0), 1);
  }
  async function openSearch() {
    if (search?.open) return;
    if (!search) buildSearch();
    search.term.value = '';
    search.list = entries();
    search.draw();
    search.showModal();
    search.term.focus();
    try {
      projects = await fetch('/api/desktop/projects').then(r => { if (!r.ok) throw Error(); return r.json(); });
      search.list = entries();
      search.draw();
    } catch { /* Functions and settings stay available without the project list. */ }
  }
  function buildSearch() {
    search = el('dialog', 'finder');
    search.id = 'finder';
    const term = el('input');
    term.id = 'term';
    term.type = 'text';
    term.autocomplete = 'off';
    term.setAttribute('role', 'combobox');
    term.setAttribute('aria-controls', 'hits');
    term.setAttribute('aria-expanded', 'true');
    const localize = () => {
      term.placeholder = t('Funktion oder Projekt suchen', 'Find a function or project');
      for (const node of [term, search]) node.setAttribute('aria-label', term.placeholder);
    };
    texts.push(localize);
    localize();
    const hits = el('div');
    hits.id = 'hits';
    hits.setAttribute('role', 'listbox');
    const none = el('p', 'finder-none');
    none.setAttribute('role', 'status');
    let selected = 0;
    function mark(index) {
      const all = [...hits.children];
      selected = Math.max(0, Math.min(all.length - 1, index));
      all.forEach((hit, i) => hit.setAttribute('aria-selected', String(i === selected)));
      hits.style.setProperty('--mark', all[selected] ? all[selected].offsetTop + 'px' : '0px');
      hits.style.setProperty('--mark-size', all[selected] ? all[selected].offsetHeight + 'px' : '0px');
      if (all[selected]) { term.setAttribute('aria-activedescendant', all[selected].id); all[selected].scrollIntoView({block: 'nearest'}); }
      else term.removeAttribute('aria-activedescendant');
    }
    search.term = term;
    search.draw = () => {
      const words = term.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const found = words.length
        ? search.list.map(entry => [rank(entry, words), entry]).filter(([score]) => score > 0).sort((a, b) => b[0] - a[0]).map(([, entry]) => entry)
        : search.list.filter(entry => !entry.quiet);
      hits.replaceChildren(...found.slice(0, 60).map((entry, i) => {
        const hit = el(entry.url ? 'a' : 'button', '', el('i'), el('span', '', el('strong', '', entry.name), entry.text ? el('small', '', entry.text) : ''), el('small', 'finder-kind', entry.kind));
        hit.id = 'hit-' + i;
        hit.tabIndex = -1;
        hit.setAttribute('role', 'option');
        if (entry.wire) hit.dataset.tool = entry.wire;
        if (entry.url) hit.href = entry.url; else hit.type = 'button';
        hit.addEventListener('click', async event => {
          search.close();
          if (entry.run) return entry.run();
          if (event.metaKey || event.ctrlKey || !window.stackBeforeSwitch || hit.pathname === location.pathname) return;
          event.preventDefault();
          if (await window.stackBeforeSwitch()) location.assign(hit.href);
        });
        hit.addEventListener('pointermove', () => mark(i));
        return hit;
      }));
      none.textContent = found.length ? '' : t('Nichts gefunden.', 'Nothing found.');
      mark(0);
    };
    term.oninput = search.draw;
    term.onkeydown = event => {
      const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
      if (step) { event.preventDefault(); mark(selected + step); }
      else if (event.key === 'Enter') { event.preventDefault(); hits.children[selected]?.click(); }
    };
    search.append(term, hits, none);
    search.addEventListener('click', event => { if (event.target === search) search.close(); });
    document.body.append(search);
  }
  window.addEventListener('keydown', event => {
    if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey || !nav) return;
    const key = event.key.toLowerCase();
    if (key === 'k') { event.preventDefault(); openSearch(); }
    if (key === 'b' && !drawer.matches) { event.preventDefault(); toggleSlim(); }
  });

  window.StackSide = {catalog, tool, mount, setFeature, pageHead, extend, newProject, askName, text, find};
})();
