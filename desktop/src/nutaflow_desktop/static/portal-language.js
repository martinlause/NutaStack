/* Locale-specific wording for the common portal controls. */
(() => {
  const labels = {
    de: ['Sprache'],
    en: ['Language'],
    fr: ['Langue'],
    es: ['Idioma'],
    it: ['Lingua'],
    pt: ['Idioma'],
    nl: ['Taal'],
    pl: ['Język'],
    cs: ['Jazyk'],
    sv: ['Språk'],
    da: ['Sprog'],
    fi: ['Kieli'],
    el: ['Γλώσσα'],
    ro: ['Limbă'],
    hu: ['Nyelv'],
    uk: ['Мова'],
    tr: ['Dil'],
    ru: ['Язык'],
    zh: ['语言'],
    hes: ['Sprooch'],
  };
  const english = {
    title: 'NutaStack',
    tools: 'Tools',
    flowDescription: 'Firewall rules, project library, rack planning and AI-assisted data import.',
    docDescription: 'As-built documentation from Prism Central, vCenter, a file import or a local NutaFlow project.',
    apiDescription: 'Simulate API requests or query Prism Central live.',
    profile: 'Profile',
    oneTime: 'One-time connection',
    username: 'Username',
    password: 'Password',
    tls: 'Verify TLS',
    softwareUpdates: 'Software updates',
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
    const languageLabel = labels[code][0];
    for (const [element, text] of original) {
      const key = element.dataset.portalLabel;
      element.textContent = key === 'language' ? languageLabel : (code === 'de' || code === 'hes' ? text : english[key] ?? text);
    }
  }
  render(window.NutaStackLanguage.get());
  window.addEventListener('nutastack-language-change', event => render(event.detail));
})();
