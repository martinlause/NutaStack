/* Locale-specific wording for the common portal controls. */
(() => {
  const labels = {
    de: ['Sprache', 'NutaFlow öffnen', 'NutaDoc öffnen', 'NutAPI öffnen'],
    en: ['Language', 'Open NutaFlow', 'Open NutaDoc', 'Open NutAPI'],
    fr: ['Langue', 'Ouvrir NutaFlow', 'Ouvrir NutaDoc', 'Ouvrir NutAPI'],
    es: ['Idioma', 'Abrir NutaFlow', 'Abrir NutaDoc', 'Abrir NutAPI'],
    it: ['Lingua', 'Apri NutaFlow', 'Apri NutaDoc', 'Apri NutAPI'],
    pt: ['Idioma', 'Abrir NutaFlow', 'Abrir NutaDoc', 'Abrir NutAPI'],
    nl: ['Taal', 'NutaFlow openen', 'NutaDoc openen', 'NutAPI openen'],
    pl: ['Język', 'Otwórz NutaFlow', 'Otwórz NutaDoc', 'Otwórz NutAPI'],
    cs: ['Jazyk', 'Otevřít NutaFlow', 'Otevřít NutaDoc', 'Otevřít NutAPI'],
    sv: ['Språk', 'Öppna NutaFlow', 'Öppna NutaDoc', 'Öppna NutAPI'],
    da: ['Sprog', 'Åbn NutaFlow', 'Åbn NutaDoc', 'Åbn NutAPI'],
    fi: ['Kieli', 'Avaa NutaFlow', 'Avaa NutaDoc', 'Avaa NutAPI'],
    el: ['Γλώσσα', 'Άνοιγμα NutaFlow', 'Άνοιγμα NutaDoc', 'Άνοιγμα NutAPI'],
    ro: ['Limbă', 'Deschide NutaFlow', 'Deschide NutaDoc', 'Deschide NutAPI'],
    hu: ['Nyelv', 'NutaFlow megnyitása', 'NutaDoc megnyitása', 'NutAPI megnyitása'],
    uk: ['Мова', 'Відкрити NutaFlow', 'Відкрити NutaDoc', 'Відкрити NutAPI'],
    tr: ['Dil', 'NutaFlow’u aç', 'NutaDoc’u aç', 'NutAPI’yi aç'],
    ru: ['Язык', 'Открыть NutaFlow', 'Открыть NutaDoc', 'Открыть NutAPI'],
    zh: ['语言', '打开 NutaFlow', '打开 NutaDoc', '打开 NutAPI'],
    hes: ['Sprooch', 'NutaFlow uffmache', 'NutaDoc uffmache', 'NutAPI uffmache'],
  };
  const english = {
    eyebrow: 'YOUR LOCAL NUTANIX TOOLKIT',
    title: 'One place.',
    titleAccent: 'Three tools.',
    intro: 'NutaFlow and NutaDoc use the same local projects. NutAPI provides a simulator and read-only Prism Central queries.',
    connect: 'Connect and load data',
    disconnect: 'Disconnect',
    local: 'All project data stays on this device.',
    updates: 'Check for updates',
    ai: 'Settings · External AI',
    license: 'MIT license',
  };
  const original = new Map(
    Array.from(document.querySelectorAll('[data-portal-label]'), element => [element, element.textContent])
  );
  function render(code) {
    document.documentElement.lang = code === 'hes' ? 'de' : code;
    const common = Object.fromEntries(['language', 'flow', 'doc', 'api'].map((key, index) => [key, labels[code][index]]));
    for (const [element, text] of original) {
      const key = element.dataset.portalLabel;
      element.textContent = common[key] ?? (code === 'de' || code === 'hes' ? text : english[key] ?? text);
    }
  }
  render(window.NutaStackLanguage.get());
  window.addEventListener('nutastack-language-change', event => render(event.detail));
})();
