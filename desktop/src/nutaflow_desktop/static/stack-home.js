/* Start page: open project, project backup, functions, tool order, connection cables and the seasonal game. */
(() => {
  const id = name => document.getElementById(name);
  const t = window.suiteText;
  const motion = window.StackMotion;
  const fill = (text, ...values) => values.reduce((out, value, i) => out.replace(`{${i}}`, () => value), text);
  const store = {
    get(area, key) { try { return window[area].getItem(key); } catch { return null; } },
    set(area, key, value) { try { window[area].setItem(key, value); } catch { /* Storage can be disabled. */ } },
  };

  // A fixed-width terminal scene. Draw the branches once, then let CSS light
  // the four cable colours. No canvas, network requests or animation timer.
  const tree = document.querySelector('.edition-tree');
  const lights = ['flow', 'doc', 'api', 'llm'];
  const boughs = [1, 2, 3, 5, 3, 5, 7, 9, 6, 8, 10, 12, 14, 10, 12, 14, 16, 18];
  function drawTree() {
    const scene = document.createDocumentFragment();
    function glyph(parent, kind, value) {
      const part = document.createElement('span');
      part.className = kind;
      part.textContent = value;
      parent.append(part);
      return part;
    }
    const rows = [0, ...boughs, -1, -1, -2];
    rows.forEach((width, y) => {
      const row = glyph(scene, 'branch', '');
      row.style.setProperty('--row', rows.length - y);
      for (let x = -26; x <= 26; x++) {
        const d = Math.abs(x);
        const seed = (x + 29) * 47 + y * 31 + d * y * 7;
        if (width === -2 && d < 23) {
          glyph(row, 'drift', '._-~_'[(x + 26 + d * d) % 5]);
        } else if (width === -1 && d <= 2) {
          glyph(row, 'trunk', d === 2 ? '|' : '#');
        } else if (d > width) {
          if (seed % 23 === 0 || seed % 41 === 0) glyph(row, 'flake', seed % 3 ? '.' : '+');
          else row.append(' ');
        } else if (!width) {
          glyph(row, 'bulb flow', '*');
        } else if (d === width) {
          glyph(row, 'tip', x < 0 ? '/' : '\\');
        } else if ((x + 26 + y * 3) % 8 === 0 && y > 2) {
          glyph(row, 'bulb ' + lights[(y + Math.floor((x + 26) / 8)) % 4], y % 3 ? 'o' : '*');
        } else {
          const lit = x < -width / 3 || y % 4 === 1;
          glyph(row, lit ? 'tip' : 'needle', 'vx+*^xV'[seed % 7]);
        }
      }
    });
    tree.replaceChildren(scene);
  }
  if (tree) drawTree();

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

  /* The open project: what it holds and which step comes next */
  const stage = id('current-project');
  const side = window.StackSide;
  const make = (tag, className, ...children) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    node.append(...children);
    return node;
  };
  let workspace = null;
  function drawProject() {
    if (!workspace) return;
    const {active, progress, exports} = workspace;
    const {products = 0, values = 0, rules = 0} = progress || {};
    const record = active && exports[active.id];
    const steps = [
      {url: '/nutaflow/#products', name: t('Produkte', 'Products'), done: products, state: fill(t('{0} gewählt', '{0} selected'), products)},
      {url: '/nutaflow/#network', name: t('Netzwerk-Werte', 'Network values'), done: values, state: fill(t('{0} eingetragen', '{0} entered'), values)},
      {url: '/nutaflow/#rules', name: t('Firewall-Regeln', 'Firewall rules'), done: rules, state: fill(t('{0} erzeugt', '{0} generated'), rules)},
      {url: '/nutadoc/#prism', name: t('Dokumentation', 'Documentation'), done: record,
        state: record === active?.updated_at ? t('Aktuell', 'Up to date') : t('Projekt danach geändert', 'Project changed since')},
    ];
    const next = active ? steps.find(step => !step.done) : null;
    const track = make('ol', 'steps-track');
    for (const step of steps) {
      // The soft hyphen lets the longest German name break properly in narrow columns.
      const link = make('a', '', make('i'), make('strong', '', step.name.replace('Dokumentation', 'Dokumen\u00adtation')), make('span', '', !active ? '' : step.done ? step.state : step === next ? t('Nächster Schritt', 'Next step') : t('Offen', 'Open')));
      link.href = step.url;
      const item = make('li', active && step.done ? 'is-done' : step === next ? 'is-next' : '', link);
      track.append(item);
    }
    const actions = make('div', 'current-actions');
    if (active) {
      const go = make('a', 'button go', next ? fill(t('Weiter: {0}', 'Next: {0}'), next.name) : t('Prüfen und exportieren', 'Review and export'));
      go.href = next ? next.url : '/nutaflow/#review';
      actions.append(go);
      const recent = side.catalog[0].groups.flatMap(group => group.items).find(item => item.id === workspace.projects.find(p => p.id === active.id)?.activity?.page);
      if (recent && go.getAttribute('href') !== '/nutaflow/#' + recent.id) {
        const back = make('a', 'button secondary', fill(t('Zuletzt: {0}', 'Last: {0}'), t(...recent.name)));
        back.href = '/nutaflow/#' + recent.id;
        actions.append(back);
      }
    } else {
      const start = make('button', 'button', t('Neues Projekt', 'New project'));
      start.type = 'button';
      start.onclick = () => side.newProject();
      actions.append(start);
    }
    const title = make('h2', '', active ? active.name : t('Vom Produkt bis zur Übergabe', 'From product to handover'));
    const lead = make('p', 'lead', active ? '' : t('Lege ein Projekt an oder öffne ein vorhandenes. NutaStack speichert danach jede Eingabe.', 'Create a project or open an existing one. NutaStack then saves every entry.'));
    stage.replaceChildren(title, lead, track, actions);
  }
  window.StackWorkspace.state.then(data => { workspace = data; drawProject(); });

  /* Every unit shows its functions, so nothing has to be opened to find out what a tool can do. */
  function drawFunctions() {
    for (const tool of side.catalog) {
      const ports = document.querySelector(`.tool-list [data-tool=${tool.key}] .unit-ports`);
      ports.replaceChildren(...tool.groups.map(group => {
        const list = make('ul');
        for (const item of group.items) {
          const link = make('a', '', t(...item.name));
          link.href = item.url || tool.url + '#' + item.id;
          link.title = t(...item.text);
          list.append(make('li', '', link));
        }
        return make('div', '', make('h4', '', t(...group.name)), list);
      }));
    }
  }
  drawFunctions();
  function openPrism() {
    if (location.hash !== '#prism-connection') return;
    id('prism-connection').open = true;
    id('prism-connection').scrollIntoView({block: 'start'});
  }
  window.addEventListener('hashchange', openPrism);
  openPrism();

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

  /* Cables show which connection a tool uses. A connected line is plugged in, an open one stays dashed.
     Packets run along the line of the tool under the pointer, and once along all lines after connecting. */
  const bay = document.querySelector('.bay'), svg = document.querySelector('.cables');
  const ports = {
    prism: {node: document.querySelector('[data-port=prism]'), status: id('prism-status'), tools: ['flow', 'doc', 'api']},
    ai: {node: document.querySelector('[data-port=ai]'), status: id('ai-summary'), tools: ['llm']},
  };
  const cables = {};
  for (const [port, {tools}] of Object.entries(ports)) for (const tool of tools) {
    const group = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    group.dataset.tool = tool;
    group.innerHTML = '<path class="cable-rest"/><path class="cable-live" pathLength="1"/><path class="cable-data" pathLength="1"/><rect class="plug" width="9" height="12" rx="1.5"/><rect class="plug" width="9" height="12" rx="1.5"/>';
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
      for (const [tool, cable] of Object.entries(cables)) if (cable.port === port) {
        cable.group.classList.toggle('is-live', state === 'ok');
        list.querySelector(`[data-tool=${tool}]`).classList.toggle('is-linked', state === 'ok');
      }
      if (state === 'ok' && before === 'busy') motion.toast(`Prism Central: ${t('Verbunden', 'Connected')}`);
      before = state;
    };
    new MutationObserver(update).observe(status, {attributes: true, attributeFilter: ['data-state']});
    update();
  }

  for (const type of ['pointerover', 'pointerout', 'focusin', 'focusout']) list.addEventListener(type, () => requestAnimationFrame(() => {
    for (const unit of units()) cables[unit.dataset.tool]?.group.classList.toggle('is-busy', unit.matches(':hover, :focus-within'));
  }));
  if ('boot' in document.documentElement.dataset) setTimeout(() => { delete document.documentElement.dataset.boot; }, 1900);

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
    drawProject();
    drawFunctions();
  }
  labelUnits();
  window.addEventListener('nutastack-language-change', localize);
  follow(60);
})();
