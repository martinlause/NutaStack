/* Locale-specific wording for the common portal controls. */
(() => {
  const english = {
    language: 'Language',
    title: 'Workspace',
    tools: 'Tools',
    flowDescription: 'Plan firewall rules, check networks and lay out racks.',
    docDescription: 'Create reports and Excel inventories with NutaView.',
    apiDescription: 'Simulate API requests or query Prism Central live.',
    profile: 'Profile',
    oneTime: 'One-time connection',
    username: 'Username',
    password: 'Password',
    tls: 'Verify TLS',
    softwareUpdates: 'Software updates',
    intro: 'Open a tool or connect to Prism Central.',
    connect: 'Connect and load data',
    disconnect: 'Disconnect',
    local: 'All project data stays on this device.',
    updates: 'Check for updates',
    ai: 'AI connection',
    license: 'MIT license',
  };
  const original = new Map(
    Array.from(document.querySelectorAll('[data-portal-label]'), element => [element, element.textContent])
  );
  function render(code) {
    document.documentElement.lang = code === 'hes' ? 'de' : code;
    for (const [element, text] of original) {
      const key = element.dataset.portalLabel;
      element.textContent = window.suiteText(text,english[key] ?? text,code);
    }
  }
  render(window.NutaStackLanguage.get());
  window.addEventListener('nutastack-language-change', event => render(event.detail));
})();
