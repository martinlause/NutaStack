document.addEventListener('DOMContentLoaded',()=>{
  const language=()=>window.NutaStackI18n?.setLang(window.NutaStackLanguage.get(),false);
  language();
  window.addEventListener('nutastack-language-change',language);

  // Without a shared AI connection NutaLLM cannot answer. Say so before the first question.
  const t=(de,en)=>window.suiteText?window.suiteText(de,en):de;
  let banner=null;
  function paint(){
    if(!banner)return;
    banner.querySelector('strong').textContent=t('KI-Anbindung fehlt.','AI connection missing.');
    banner.querySelector('span').textContent=t(
      'NutaLLM antwortet erst, wenn in NutaStack ein Anbieter und ein Modell hinterlegt sind.',
      'NutaLLM can answer once a provider and model are set up in NutaStack.');
    banner.querySelector('a').textContent=t('Jetzt einrichten','Set up now');
  }
  fetch('/api/desktop/ai',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(ai=>{
    const main=document.getElementById('main');
    if(!ai||ai.configured||!main)return;
    banner=document.createElement('div');
    banner.className='setup-banner';
    banner.setAttribute('role','status');
    banner.setAttribute('data-no-i18n','');
    banner.append(document.createElement('strong'),document.createElement('span'),document.createElement('a'));
    banner.querySelector('a').href='/#ai-settings';
    main.prepend(banner);
    paint();
  }).catch(()=>{});
  window.addEventListener('nutastack-language-change',paint);
});
