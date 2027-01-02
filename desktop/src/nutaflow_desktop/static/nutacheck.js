/* NutaCheck: choose a goal, check the plan, continue in the right tool. */
(() => {
  const id = name => document.getElementById(name);
  const t = window.suiteText;
  const form = id('plan');
  const roles = {
    PE: 'CVM', AHV: 'AHV', IPMI: 'IPMI / BMC', ClusterVIP: ['Cluster-IP (virtuell)', 'Cluster virtual IP'],
    DSIP: 'iSCSI Data Services IP', PC: 'Prism Central', PCVIP: ['Prism Central (virtuelle IP)', 'Prism Central virtual IP'],
  };
  const role = name => Array.isArray(roles[name]) ? t(...roles[name]) : roles[name] || name;
  const groups = {
    net: ['Netze und Adressplan', 'Networks and address plan'], address: ['Geplante Adressen', 'Planned addresses'],
    dns: ['DNS', 'DNS'], ntp: ['Zeit', 'Time'], port: ['Ports von hier aus', 'Ports from here'],
  };
  const states = {bad: ['Problem', 'Problem'], warn: ['Hinweis', 'Notice'], ok: ['In Ordnung', 'OK'], info: ['Ungeprüft', 'Not checked']};
  const marks = {bad: 'M6 6l12 12M18 6L6 18', warn: 'M12 4v10M12 19v.5', ok: 'M4 12l5 6L20 6', info: 'M5 12h14'};
  // {0}, {1} … are filled with the values of the result. Role keys become labels.
  const texts = {
    gateway_outside: ['Gateway {0} liegt nicht in diesem Netz.', 'Gateway {0} is not in this network.'],
    overlap: ['Überschneidet sich mit {0}.', 'Overlaps with {0}.'],
    same_vlan: ['Teilt sich VLAN {1} mit {0}.', 'Shares VLAN {1} with {0}.'],
    duplicate: ['Doppelt vergeben: {0} und {1}.', 'Assigned twice: {0} and {1}.'],
    internal: ['{0} nutzt 192.168.5.0/24. Das Netz verwendet Nutanix intern zwischen CVM und Host.', '{0} uses 192.168.5.0/24. Nutanix uses this network internally between CVM and host.'],
    no_net: ['{0} liegt in keinem der angegebenen Netze.', '{0} is not in any of the given networks.'],
    reserved: ['{0} nutzt die Netz- oder Broadcast-Adresse.', '{0} uses the network or broadcast address.'],
    is_gateway: ['{0} nutzt die Adresse des Gateways.', '{0} uses the gateway address.'],
    vlan_mismatch: ['{0} ist für VLAN {1} geplant, das Netz hat VLAN {2}.', '{0} is planned for VLAN {1}, the network has VLAN {2}.'],
    cvm_ahv: ['CVM und AHV liegen in verschiedenen Netzen. Sie gehören ins selbe Subnetz.', 'CVM and AHV are in different networks. They belong in the same subnet.'],
    plan_ok: ['Der Plan passt zusammen. Das VLAN am Switch-Port lässt sich von hier nicht prüfen.', 'The plan is consistent. The VLAN on the switch port cannot be checked from here.'],
    network_skipped: ['{0}: ganzes Netz angegeben, einzelne Adressen wurden nicht geprüft.', '{0}: whole network given, single addresses were not checked.'],
    gateway_ok: ['Gateway von {0} antwortet.', 'Gateway of {0} responds.'],
    gateway_silent: ['Gateway von {0} antwortet nicht auf Ping. Das kann auch eine Firewall-Regel sein.', 'Gateway of {0} does not respond to ping. A firewall rule can cause this too.'],
    no_ping: ['Ping ist auf diesem Rechner nicht verfügbar, Gateway von {0} ungeprüft.', 'Ping is unavailable on this computer, gateway of {0} not checked.'],
    in_use: ['Antwortet schon, ist aber für {0} geplant.', 'Already responds, but is planned for {0}.'],
    no_answer: ['{0}: keine Antwort, also vermutlich frei.', '{0}: no response, so probably free.'],
    dns_empty: ['Kein DNS-Server angegeben.', 'No DNS server given.'],
    dns_single: ['Nur ein DNS-Server. Fällt er aus, fehlt die Namensauflösung.', 'Only one DNS server. If it fails, names no longer resolve.'],
    dns_answers: ['Antwortet. Für eine echte Prüfung Namen eintragen.', 'Responds. Add names for a real check.'],
    dns_ok: ['{0} ist {1}', '{0} is {1}'],
    dns_missing: ['Kennt {0} nicht.', 'Does not know {0}.'],
    dns_failed: ['Lehnt die Anfrage ab oder meldet einen Fehler. {0}', 'Refuses the request or reports an error. {0}'],
    dns_silent: ['Antwortet nicht auf UDP 53.', 'Does not respond on UDP 53.'],
    dns_unreachable: ['Nicht erreichbar.', 'Unreachable.'],
    dns_invalid: ['Antwort nicht lesbar.', 'Unreadable response.'],
    ptr_missing: ['Kein Rückwärtseintrag für {0} ({1}).', 'No reverse record for {0} ({1}).'],
    ptr_other: ['{0} zeigt zurück auf {1}, erwartet war {2}.', '{0} points back to {1}, expected {2}.'],
    ntp_empty: ['Kein NTP-Server angegeben.', 'No NTP server given.'],
    ntp_single: ['Nur ein NTP-Server. Fällt er aus, fehlt die Zeitquelle.', 'Only one NTP server. If it fails, there is no time source.'],
    ntp_ok: ['Antwortet, Stratum {0}, Abweichung zu diesem Rechner {1} s.', 'Responds, stratum {0}, offset to this computer {1} s.'],
    ntp_unsynced: ['Antwortet, hat aber selbst keine gültige Zeit.', 'Responds but has no valid time itself.'],
    ntp_silent: ['Antwortet nicht auf UDP 123.', 'Does not respond on UDP 123.'],
    ntp_unreachable: ['Nicht erreichbar.', 'Unreachable.'],
    ntp_invalid: ['Antwort nicht lesbar.', 'Unreadable response.'],
    ntp_spread: ['Die NTP-Server liegen {0} s auseinander.', 'The NTP servers differ by {0} s.'],
    ntp_local: ['Die Uhr dieses Rechners weicht um {0} s ab.', 'This computer’s clock is off by {0} s.'],
    port_open: ['{0}: offen ({1}).', '{0}: open ({1}).'],
    port_refused: ['{0}: erreichbar, aber {1} nimmt keine Verbindung an. Dienst oder ablehnende Firewall prüfen.', '{0}: reachable, but {1} refuses the connection. Check the service or a rejecting firewall.'],
    port_timeout: ['{0}: keine Antwort ({1}). Firewall, Route oder ausgeschaltetes System prüfen.', '{0}: no response ({1}). Check firewall, route or whether the system is off.'],
    port_unreachable: ['{0}: nicht erreichbar ({1}).', '{0}: unreachable ({1}).'],
    port_unresolved: ['{0}: Name lässt sich hier nicht auflösen ({1}).', '{0}: name does not resolve here ({1}).'],
  };
  const inputErrors = {
    empty: ['Trag mindestens eine Adresse, ein Netz oder einen Server ein.', 'Enter at least one address, network or server.'],
    address: ['Keine gültige IPv4-Adresse: {0}', 'Not a valid IPv4 address: {0}'], range: ['Bereich ist zu groß oder verkehrt herum: {0}', 'Range is too large or reversed: {0}'],
    net: ['Netz oder Gateway ist ungültig: {0}', 'Invalid network or gateway: {0}'], vlan: ['VLAN muss zwischen 0 und 4094 liegen: {0}', 'VLAN must be between 0 and 4094: {0}'],
    host: ['Kein gültiger Name: {0}', 'Not a valid name: {0}'], many: ['Zu viele Einträge. Höchstens {0} auf einmal.', 'Too many entries. {0} at most.'],
  };
  const fill = (pair, values) => t(...pair).replace(/\{(\d)\}/g, (_, i) => roles[values[i]] ? role(values[i]) : values[i] ?? '').trim();
  const el = (tag, text, name) => { const node = document.createElement(tag); if (text != null) node.textContent = text; if (name) node.className = name; return node; };

  let goal = '', last = null, run = 0;

  function addRole(name) {
    const row = el('div', null, 'role');
    const address = el('label'), tag = el('label');
    const title = el('span', role(name));
    title.dataset.role = name;
    const input = el('input'), vlan = el('input');
    input.name = 'role-' + name; input.autocomplete = 'off';
    vlan.name = 'vlan-' + name; vlan.autocomplete = 'off'; vlan.inputMode = 'numeric';
    vlan.setAttribute('aria-label', 'VLAN ' + role(name));
    address.append(title, input); tag.append(el('span', 'VLAN'), vlan); row.append(address, tag);
    id('roles').append(row);
  }
  Object.keys(roles).forEach(addRole);

  function addNet(values = {}) {
    const row = el('div', null, 'net');
    for (const [key, name, hint] of [['vlan', ['VLAN', 'VLAN'], '110'], ['net', ['Netz', 'Network'], '10.0.0.0/24'], ['gateway', ['Gateway', 'Gateway'], '10.0.0.1']]) {
      const box = el('label'), title = el('span', t(...name)), input = el('input');
      title.dataset.suiteDe = name[0]; title.dataset.suiteEn = name[1];
      input.dataset.key = key; input.placeholder = hint; input.autocomplete = 'off'; input.value = values[key] || '';
      box.append(title, input); row.append(box);
    }
    id('nets').append(row);
    return row;
  }
  id('addNet').onclick = () => addNet().querySelector('input').focus();

  const read = () => ({
    goal, version: form.elements.version.value,
    roles: Object.fromEntries(Object.keys(roles).map(r => [r, {addresses: form.elements['role-' + r].value, vlan: form.elements['vlan-' + r].value}])),
    nets: [...id('nets').children].map(row => Object.fromEntries([...row.querySelectorAll('input')].map(i => [i.dataset.key, i.value]))),
    ...Object.fromEntries(['dns', 'ntp', 'names'].map(k => [k, form.elements[k].value])),
    darksite: goal === 'update' ? form.elements.darksite.value : '',
  });

  // The address names the goal: /nutacheck/#install. Without one the page offers all goals.
  const side = window.StackSide, head = side.pageHead();
  document.querySelector('main').prepend(head.node);
  function follow() {
    const item = ['install', 'update'].includes(location.hash.slice(1)) ? side.find(location.hash.slice(1)) : null;
    goal = item ? item.id : '';
    for (const name of ['intro', 'goals']) id(name).hidden = Boolean(item);
    for (const node of form.querySelectorAll('[data-only]')) node.hidden = node.dataset.only !== goal;
    form.hidden = !item;
    id('report').hidden = true;
    id('status').textContent = '';
    last = null;
    head.show(item);
    side.setFeature(goal);
  }
  window.addEventListener('hashchange', follow);
  follow();

  let project = null;
  const source = () => {
    id('prefilled').textContent = project ? t('Adressen aus dem Projekt „{0}“ übernommen.', 'Addresses taken from project “{0}”.').replace('{0}', () => project) : '';
  };
  fetch('/nutacheck/api/prefill').then(r => r.ok ? r.json() : {}).then(data => {
    if (!data.project) return;
    let used = false;
    const set = (name, value) => { const field = form.elements[name]; if (value && !field.value) { field.value = value; used = true; } };
    for (const [name, entry] of Object.entries(data.roles)) { set('role-' + name, entry.addresses); set('vlan-' + name, entry.vlan); }
    for (const key of ['dns', 'ntp', 'darksite']) set(key, data[key]);
    if (used) { project = data.project; source(); }
  }).catch(() => {});

  const line = r => fill(texts[r.code] || [r.code, r.code], r.args);
  const headline = counts => counts.bad
    ? (counts.bad === 1 ? t('Ein Problem vor dem Start klären', 'Resolve one problem before you start') : t('{0} Probleme vor dem Start klären', 'Resolve {0} problems before you start').replace('{0}', counts.bad))
    : counts.warn ? t('Kein Problem gefunden, aber Hinweise', 'No problems found, but some notices')
    : t('Kein Problem gefunden', 'No problems found');

  function show() {
    if (!last) return;
    id('verdict').textContent = headline(last.counts);
    id('groups').replaceChildren();
    const order = Object.keys(states);
    for (const [key, name] of Object.entries(groups)) {
      const found = last.results.filter(r => r.group === key).sort((a, b) => order.indexOf(a.state) - order.indexOf(b.state));
      if (!found.length) continue;
      const section = el('section'), list = el('ul');
      for (const r of found) {
        const row = el('li', null, 'is-' + r.state), state = el('span', null, 'state');
        state.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${marks[r.state]}"/></svg>`;
        state.append(t(...states[r.state]));
        row.append(state, el('b', r.target), el('span', line(r)));
        list.append(row);
      }
      section.append(el('h3', t(...name)), list);
      id('groups').append(section);
    }
    const next = id('next');
    next.href = last.goal === 'install' ? '/nutaflow/#rules' : '/nutadoc/';
    next.textContent = last.goal === 'install' ? t('Firewall-Regeln in NutaFlow planen', 'Plan firewall rules in NutaFlow') : t('Stand vor dem Update in NutaDoc sichern', 'Capture the state before the update in NutaDoc');
    const where = text => text.split('+').map(role).join(', ');
    id('ports').replaceChildren(...last.ports.map(p => {
      const row = el('tr');
      row.append(el('td', where(p.source)), el('td', where(p.destination)), el('td', `${p.port} ${p.protocol}`), el('td', p.service));
      return row;
    }));
    id('report').hidden = false;
  }

  form.onsubmit = async event => {
    event.preventDefault();
    const start = id('start'), status = id('status');
    const mine = ++run, asked = goal;
    start.disabled = true;
    status.className = '';
    status.textContent = t('Prüfung läuft. Ohne Antwort dauert jede Adresse ein paar Sekunden.', 'Checking. Addresses that do not respond take a few seconds.');
    try {
      const response = await fetch('/nutacheck/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(read())});
      const data = await response.json();
      if (!response.ok) throw Error(inputErrors[data.code] ? fill(inputErrors[data.code], [data.value]) : data.detail || t('Die Eingaben sind unvollständig.', 'The input is incomplete.'));
      // The goal was changed while the check ran: its result belongs to another page.
      if (mine !== run || asked !== goal) return;
      last = data;
      status.textContent = '';
      show();
      id('verdict').focus({preventScroll: true});
      id('report').scrollIntoView({block: 'start'});
    } catch (error) {
      if (asked !== goal) return;
      status.className = 'error';
      status.textContent = error instanceof TypeError ? t('NutaStack antwortet nicht.', 'NutaStack does not respond.') : error.message;
    } finally { start.disabled = false; }
  };

  id('copy').onclick = async () => {
    const text = [`NutaCheck, ${last.version}, ${new Date(last.time).toLocaleString()}`, headline(last.counts),
      ...last.results.map(r => [t(...states[r.state]), r.target, line(r)].filter(Boolean).join(' | '))].join('\n');
    try { await navigator.clipboard.writeText(text); id('copied').textContent = t('Kopiert', 'Copied'); }
    catch { id('copied').textContent = t('Kopieren nicht möglich', 'Could not copy'); }
  };

  addNet();
  addNet();
  window.addEventListener('nutastack-language-change', () => {
    for (const title of document.querySelectorAll('[data-role]')) title.textContent = role(title.dataset.role);
    source();
    show();
  });
})();
