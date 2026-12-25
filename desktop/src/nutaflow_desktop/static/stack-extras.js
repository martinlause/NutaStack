(() => {
function init(){
  const menu=document.querySelector('.stack-navigation .stack-more');
  if(!menu||document.getElementById('btnGame'))return;
  const t=(de,en)=>window.suiteText(de,en);
  const links=document.createElement('div');
  links.className='stack-more-links';
  links.innerHTML='<a id="btnGame" href="/#minigames"></a><a id="btnHelp" href="/#technical-details"></a><a id="stack-workflow-lab" href="/nutaflow/#workflow-lab">NutaFlow Workflow-Lab</a><a id="btnUpdates" href="/#software-updates"></a>';
  const version=menu.querySelector('.side-version');
  version?version.before(links):menu.querySelector('.stack-more-menu').append(links);
  window.dispatchEvent(new CustomEvent('nutastack-extras-ready'));
  function translate(){
    document.getElementById('btnGame').textContent=t('Minispiele','Minigames');
    document.getElementById('btnHelp').textContent=t('Technische Details','Technical details');
    document.getElementById('btnUpdates').textContent=t('Software-Updates','Software updates');
  }
  translate();window.addEventListener('nutastack-language-change',translate);
  menu.addEventListener('click',event=>{if(event.target.closest('a,button'))menu.open=false});
  document.addEventListener('click',event=>{if(!menu.contains(event.target))menu.open=false});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&menu.open){menu.open=false;menu.querySelector('summary').focus()}});
  if(location.pathname!=='/')return;
  const dialog=document.createElement('dialog');dialog.id='stack-technical-details';dialog.className='stack-extras-dialog';dialog.setAttribute('aria-labelledby','stack-technical-title');
  dialog.innerHTML='<div class="stack-dialog-heading"><h2 id="stack-technical-title"></h2><button type="button" class="button secondary" data-close></button></div><p data-info="runtime"></p><dl><dt>NutaStack</dt><dd id="stack-technical-version"></dd><dt data-info="projectsTitle"></dt><dd data-info="projects"></dd><dt data-info="aiTitle"></dt><dd data-info="ai"></dd><dt data-info="updatesTitle"></dt><dd data-info="updates"></dd></dl><p><a href="/#ai-settings" id="stack-technical-ai"></a></p>';
  document.body.append(dialog);
  function details(){
    const messages={runtime:['Die Standalone-App lädt ihre Oberfläche von einem lokalen Dienst unter 127.0.0.1.','The standalone app loads its interface from a local service on 127.0.0.1.'],projectsTitle:['Projekte und Gespräche','Projects and conversations'],projects:['Projekte und NutaLLM-Gespräche werden in lokalen SQLite-Datenbanken gespeichert. JSON-Projekte können importiert und exportiert werden.','Projects and NutaLLM conversations are stored in local SQLite databases. JSON projects can be imported and exported.'],aiTitle:['KI-Anbindung','AI connection'],ai:['NutaFlow und NutaLLM verwenden die zentrale KI-Anbindung. Externe Anbieter erhalten die für die Anfrage benötigten Texte und Werkzeugergebnisse. API-Schlüssel liegen im Betriebssystem-Schlüsselbund.','NutaFlow and NutaLLM use the shared AI connection. External providers receive the text and tool results needed for a request. API keys are stored in the operating system keychain.'],updatesTitle:['Software-Updates','Software updates'],updates:['Die App prüft heruntergeladene Updates mit der NutaStack-Updatesignatur und übernimmt sie beim Neustart.','The app verifies downloaded packages using the NutaStack update signature and applies them on restart.']};
    dialog.querySelector('h2').textContent=t('Technische Details','Technical details');
    dialog.querySelector('[data-close]').textContent=t('Schließen','Close');
    for(const node of dialog.querySelectorAll('[data-info]'))node.textContent=t(...messages[node.dataset.info]);
    dialog.querySelector('#stack-technical-version').textContent=document.querySelector('.stack-version-number')?.textContent||document.getElementById('build')?.textContent||'';
    dialog.querySelector('#stack-technical-ai').textContent=t('Zentrale KI-Anbindung öffnen','Open shared AI settings');
  }
  details();window.addEventListener('nutastack-language-change',details);
  function open(){if(location.hash==='#technical-details'&&!dialog.open)dialog.showModal()}
  window.addEventListener('hashchange',open);open();
  dialog.querySelector('[data-close]').onclick=()=>dialog.close();
  dialog.querySelector('#stack-technical-ai').onclick=()=>dialog.close();
  dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close()});
  dialog.addEventListener('close',()=>{if(location.hash==='#technical-details')history.replaceState(null,'',location.pathname+location.search)});
}
window.addEventListener('nutastack-shell-ready',init);
document.addEventListener('DOMContentLoaded',init);
})();
