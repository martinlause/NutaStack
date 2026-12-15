/* One browser preference for the NutaStack tools. Desktop also saves it across local server ports. */
(() => {
  const key = 'nutastack_lang';
  const catalog = [
    ['de', 'Deutsch'], ['en', 'English'], ['fr', 'Français'], ['es', 'Español'],
    ['it', 'Italiano'], ['pt', 'Português'], ['nl', 'Nederlands'], ['pl', 'Polski'],
    ['cs', 'Čeština'], ['sv', 'Svenska'], ['da', 'Dansk'], ['fi', 'Suomi'],
    ['el', 'Ελληνικά'], ['ro', 'Română'], ['hu', 'Magyar'], ['uk', 'Українська'],
    ['tr', 'Türkçe'], ['ru', 'Русский'], ['zh', '中文'], ['hes', 'Hessisch'],
  ];
  const supported = new Set(catalog.map(([code]) => code));
  const desktop = window.nutaStackDesktopLanguage;
  let pending = Promise.resolve();
  function stored() {
    try {
      return [key, 'nutaflow_lang', 'nutastack-lang', 'nutastack-language']
        .map(name => localStorage.getItem(name)).find(code => supported.has(code));
    } catch { return undefined; }
  }
  function cache(code) {
    try { localStorage.setItem(key, code); } catch { /* Storage can be disabled. */ }
  }
  let current = stored() || (desktop && supported.has(desktop.saved) ? desktop.saved : 'de');
  if (desktop) cache(current);

  const htmlLang = () => current === 'hes' ? 'de' : current;
  document.documentElement.lang = htmlLang();
  function notify(code) {
    document.documentElement.lang = htmlLang();
    window.dispatchEvent(new CustomEvent('nutastack-language-change', { detail: code }));
  }

  function set(code) {
    if (!supported.has(code)) return Promise.resolve(false);
    current = code;
    cache(code);
    notify(code);
    if (!desktop) return Promise.resolve(true);
    function save() {
      return fetch('/api/desktop/language', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: code }),
        keepalive: true,
      }).then(response => response.ok, () => false);
    }
    pending = pending.then(save);
    return pending;
  }

  window.addEventListener('storage', event => {
    if (event.key === key && supported.has(event.newValue) && current !== event.newValue) {
      current = event.newValue;
      notify(current);
    }
  });
  window.NutaStackLanguage = { catalog, htmlLang, get: () => current, set };

  document.addEventListener('DOMContentLoaded', () => {
    const info = document.querySelector('.stack-version');
    if (info) {
      const summary = info.querySelector('summary');
      function localizeInfo() {
        const label = window.suiteText('Über NutaStack','About NutaStack');
        summary.setAttribute('aria-label', label);
        summary.title = label;
        info.querySelector('[data-stack-version-updates]').textContent = window.suiteText('Software-Updates','Software updates');
      }
      localizeInfo();
      window.addEventListener('nutastack-language-change', localizeInfo);
      document.addEventListener('click', event => {
        if (info.open && !info.contains(event.target)) info.open = false;
      });
      info.addEventListener('keydown', event => {
        if (event.key === 'Escape' && info.open) {
          info.open = false;
          summary.focus();
        }
      });
      info.querySelector('[data-stack-version-updates]').addEventListener('click', () => { info.open = false; });
    }

    const select = document.querySelector('[data-stack-language]');
    if (!select) return;
    for (const [code, label] of catalog) {
      const option = new Option(label, code);
      option.lang = code === 'hes' ? 'de' : code;
      select.add(option);
    }
    select.value = current;
    window.addEventListener('nutastack-language-change', event => { select.value = event.detail; });
    select.addEventListener('change', async () => {
      const saved = await set(select.value);
      const status = document.querySelector('[data-stack-language-status]');
      if (status) status.textContent = saved ? '' : window.suiteText('Sprache nicht gespeichert','Language could not be saved');
    });
  });
})();
