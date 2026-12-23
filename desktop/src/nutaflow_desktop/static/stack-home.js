/* Start page: finder, project backup, tool order, connection cables and the seasonal game. */
(() => {
  const id = name => document.getElementById(name);
  const t = window.suiteText;
  const motion = window.StackMotion;
  const fill = (text, ...values) => values.reduce((out, value, i) => out.replace(`{${i}}`, () => value), text);
  const store = {
    get(area, key) { try { return window[area].getItem(key); } catch { return null; } },
    set(area, key, value) { try { window[area].setItem(key, value); } catch { /* Storage can be disabled. */ } },
  };

  /* Seasonal greeting. It settles once per session and changes silently with the language. */
  const greetings = {de: 'Frohe Weihnachten', en: 'Merry Christmas', fr: 'Joyeux Noël', es: 'Feliz Navidad', it: 'Buon Natale',
    pt: 'Feliz Natal', nl: 'Fijne kerstdagen', pl: 'Wesołych Świąt', cs: 'Veselé Vánoce', sv: 'God jul', da: 'Glædelig jul',
    fi: 'Hyvää joulua', el: 'Καλά Χριστούγεννα', ro: 'Crăciun fericit', hu: 'Boldog karácsonyt', uk: 'Веселого Різдва',
    tr: 'Mutlu Noeller', ru: 'С Рождеством', zh: '圣诞快乐', hes: 'Scheene Weihnachte'};
  const winter = new Date().getMonth() === 11;
  function greet(first) {
    const festive = !document.documentElement.hasAttribute('data-grinch');
    const text = festive && winter ? greetings[window.NutaStackLanguage.get()] || greetings.de : 'NutaDoc';
    if (festive && winter && first === true && !store.get('sessionStorage', 'nutastack_greeted')) motion.decode(id('wish'), text);
    else { clearInterval(id('wish').decoding); id('wish').removeAttribute('aria-label'); id('wish').textContent = text; }
    store.set('sessionStorage', 'nutastack_greeted', '1');
  }
  id('rescue').hidden = !winter;
  window.addEventListener('nutastack-grinch-change', () => greet());
  window.addEventListener('nutastack-shell-ready', () => greet(true), {once:true});

  /* Projects */
  async function projects(path = '', data) {
    const response = await fetch('/api/desktop/projects' + path, data
      ? {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)} : {});
    if (!response.ok) throw Error('projects');
    return response.json();
  }
  const failed = () => motion.toast(t('Projektzugriff fehlgeschlagen.', 'Could not access the projects.'), {kind: 'error'});

  id('saveAll').onclick = async () => {
    try {
      const pack = [];
      for (const p of await projects()) pack.push({name: p.name, data: await projects('/' + encodeURIComponent(p.id) + '/export')});
      const a = document.createElement('a');
      a.href = URL.createObjectURL(new Blob([JSON.stringify({format: 'NS-projects-1', projects: pack})], {type: 'application/json'}));
      a.download = 'NutaStack-Projects.json';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      motion.toast(fill(t('{0} Projekte ohne Zugangsdaten gesichert.', '{0} projects saved without credentials.'), pack.length));
    } catch { failed(); }
  };
  id('restoreAll').onclick = () => id('restoreFile').click();
  id('restoreFile').onchange = async event => {
    let count = 0;
    try {
      const pack = JSON.parse(await event.target.files[0].text());
      const valid = p => typeof p.name === 'string' && p.data && typeof p.data === 'object' && !Array.isArray(p.data);
      if (pack.format !== 'NS-projects-1' || !Array.isArray(pack.projects) || !pack.projects.every(valid)) throw Error();
      for (const p of pack.projects) { await projects('', {name: ('Import · ' + p.name).slice(0, 200), data: p.data}); count++; }
      motion.toast(fill(t('{0} Kopien angelegt.', '{0} copies created.'), count));
      if (count) setTimeout(() => location.reload(), 1600);
    } catch {
      motion.toast(fill(t('Import gestoppt. Angelegte Kopien: {0}', 'Import stopped. Copies created: {0}'), count), {kind: 'error', time: 8000});
    } finally { event.target.value = ''; }
  };

  /* Finder */
  const finder = id('finder'), term = id('term'), hits = id('hits');
  let entries = [];
  function draw() {
    hits.replaceChildren();
    for (const entry of entries.filter(e => e.name.toLowerCase().includes(term.value.trim().toLowerCase()))) {
      const hit = document.createElement(entry.url ? 'a' : 'button');
      hit.textContent = entry.name;
      const kind = document.createElement('small');
      kind.textContent = entry.url ? t('Werkzeuge', 'Tools') : t('Projekt', 'Project');
      hit.append(kind);
      if (entry.url) hit.href = entry.url;
      else hit.onclick = async () => {
        try { await window.StackWorkspace.save(entry.id); location.assign('/nutaflow/#home'); } catch { finder.close(); failed(); }
      };
      hits.append(hit);
    }
  }
  term.oninput = draw;
  term.onkeydown = event => { if (event.key === 'Enter') hits.firstElementChild?.click(); };
  hits.onkeydown = term.onkeyup = event => {
    const step = {ArrowDown: 1, ArrowUp: -1}[event.key];
    if (!step) return;
    event.preventDefault();
    const all = [term, ...hits.children];
    all[Math.max(0, Math.min(all.length - 1, all.indexOf(document.activeElement) + step))].focus();
  };
  finder.addEventListener('click', event => { if (event.target === finder) finder.close(); });
  id('findTool').onclick = async () => {
    if (finder.open) return;
    entries = [...document.querySelectorAll('.tool-list .tool')].map(tool => ({name: tool.querySelector('h3').textContent, url: tool.getAttribute('href')}));
    term.value = '';
    draw();
    finder.showModal();
    term.focus();
    try { for (const p of await projects()) entries.push({name: p.name, id: p.id}); draw(); } catch { finder.close(); failed(); }
  };
  const mac = /Mac/.test(navigator.platform);
  document.querySelector('.finder-open kbd').textContent = mac ? '⌘ K' : 'Ctrl K';
  window.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); id('findTool').click(); }
  });

  /* Tool order */
  const list = document.querySelector('.tool-list');
  const units = () => [...list.children];
  for (const name of (store.get('localStorage', 'nutastack_rack') || '').split(',')) {
    const unit = units().find(item => item.dataset.tool === name);
    if (unit) list.append(unit);
  }
  function labelUnits() {
    units().forEach((unit, i, all) => {
      const grip = unit.querySelector('.unit-grip');
      const text = fill(t('{0} verschieben, Platz {1} von {2}', 'Move {0}, slot {1} of {2}'), unit.querySelector('h3').textContent, i + 1, all.length);
      grip.setAttribute('aria-label', text);
      grip.title = text;
    });
  }
  motion.sortable(list, {handle: '.unit-grip', changed() {
    store.set('localStorage', 'nutastack_rack', units().map(unit => unit.dataset.tool).join(','));
    labelUnits();
    follow();
  }});

  /* Cables show which connection a tool uses. A connected line is plugged in, an open one stays dashed. */
  const bay = document.querySelector('.bay'), svg = document.querySelector('.cables');
  const ports = {
    prism: {node: document.querySelector('[data-port=prism]'), status: id('prism-status'), tools: ['flow', 'doc', 'api']},
    ai: {node: document.querySelector('[data-port=ai]'), status: id('ai-summary'), tools: ['llm']},
  };
  const cables = {};
  for (const [port, {tools}] of Object.entries(ports)) for (const tool of tools) {
    const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    group.dataset.tool = tool;
    group.innerHTML = '<path class="cable-rest"/><path class="cable-live" pathLength="1"/><rect class="plug" width="9" height="12" rx="1.5"/><rect class="plug" width="9" height="12" rx="1.5"/>';
    svg.append(group);
    cables[tool] = {group, port};
  }
  function route() {
    if (!svg.clientWidth) return;
    const box = bay.getBoundingClientRect();
    const order = units().map(unit => unit.dataset.tool);
    const place = tool => {
      const unit = list.querySelector(`[data-tool=${tool}]`).getBoundingClientRect();
      return unit.top + unit.height / 2 - box.top;
    };
    for (const [tool, {group, port}] of Object.entries(cables)) {
      const {node, tools} = ports[port];
      const row = node.querySelector('summary').getBoundingClientRect();
      const sorted = [...tools].sort((a, b) => order.indexOf(b) - order.indexOf(a));
      const slot = sorted.indexOf(tool), rank = order.length - 1 - order.indexOf(tool);
      const from = place(tool), to = row.top + row.height / 2 - box.top + (slot - (tools.length - 1) / 2) * -14;
      const lane = 22 + rank * 9, r = 8;
      const path = `M6 ${from}H${lane - r}Q${lane} ${from} ${lane} ${from + r}V${to - r}Q${lane} ${to} ${lane - r} ${to}H6`;
      for (const line of group.querySelectorAll('path')) line.setAttribute('d', path);
      const plugs = group.querySelectorAll('.plug');
      plugs[0].setAttribute('y', from - 6);
      plugs[1].setAttribute('y', to - 6);
    }
  }
  let until = 0, frame = 0;
  function follow(time = 320) {
    until = Math.max(until, performance.now() + time);
    if (frame) return;
    const step = () => { route(); frame = performance.now() < until ? requestAnimationFrame(step) : 0; };
    frame = requestAnimationFrame(step);
  }
  new ResizeObserver(() => follow(60)).observe(bay);
  list.addEventListener('pointermove', () => { if (list.classList.contains('is-sorting')) follow(320); });
  list.addEventListener('pointerup', () => follow());
  for (const [port, {status}] of Object.entries(ports)) {
    let before;
    const update = () => {
      const state = status.dataset.state;
      if (state === before) return;
      for (const cable of Object.values(cables)) if (cable.port === port) cable.group.classList.toggle('is-live', state === 'ok');
      if (state === 'ok' && before === 'busy') motion.toast(`Prism Central: ${t('Verbunden', 'Connected')}`);
      before = state;
    };
    new MutationObserver(update).observe(status, {attributes: true, attributeFilter: ['data-state']});
    update();
  }

  /* Save the Cluster */
  const game = id('rescueGame'), board = game.querySelector('.rescue-board');
  let bits = 0, moves = 0;
  const near = (a, b) => Math.abs(a % 3 - b % 3) + Math.abs(Math.floor(a / 3) - Math.floor(b / 3)) <= 1;
  const flip = i => { for (let j = 0; j < 9; j++) if (near(i, j)) bits ^= 1 << j; };
  const nodes = Array.from({length: 9}, (_, i) => {
    const node = document.createElement('button');
    node.type = 'button';
    node.textContent = `Node ${i + 1}`;
    node.onclick = () => {
      flip(i);
      moves++;
      paint();
      if (bits) return;
      game.close();
      motion.toast(fill(t('Cluster online. Züge: {0}', 'Cluster online. Moves: {0}'), moves));
    };
    return node;
  });
  function paint() {
    nodes.forEach((node, i) => {
      const down = Boolean(bits >> i & 1);
      node.classList.toggle('is-down', down);
      node.setAttribute('aria-label', `Node ${i + 1}: ${down ? 'offline' : 'online'}`);
    });
  }
  board.append(...nodes);
  id('rescue').onclick = () => {
    bits = moves = 0;
    [0, 4, 7].forEach(flip);
    paint();
    game.showModal();
  };

  function localize() {
    greet();
    labelUnits();
    term.placeholder = t('Werkzeug oder Projekt suchen', 'Find a tool or project');
    term.setAttribute('aria-label', term.placeholder);
  }
  labelUnits();
  term.placeholder = t('Werkzeug oder Projekt suchen', 'Find a tool or project');
  window.addEventListener('nutastack-language-change', localize);
  follow(60);
})();
