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

  /* The sidebar holds NutaLLM's functions and conversations, so its own bar and list are not shown twice.
     A function opens through its existing button. */
  const side=window.StackSide;
  if(!side)return;
  const chats=document.createElement('div'),title=document.createElement('h3');
  chats.className='side-chats';
  chats.append(side.text(title,['Gespräche','Conversations']),document.getElementById('convList'));
  side.extend(chats);
  const messages=document.getElementById('messages');
  const mark=()=>side.setFeature(messages.querySelector('.home')?'new':null);
  new MutationObserver(mark).observe(messages,{childList:true});
  mark();
  const clear=()=>history.replaceState(null,'',location.pathname);
  function open(){
    const item=side.find(location.hash.slice(1));
    if(!item)return;
    clear();
    document.getElementById('modal').hidden=true;
    document.getElementById(item.button).click();
  }
  window.addEventListener('hashchange',open);
  // NutaLLM opens these four from the address itself. The others wait until it knows its user and model.
  const own=['connect','templates','tokens','info'],meta=document.getElementById('meta');
  const start=()=>{if(own.includes(location.hash.slice(1)))clear();else open()};
  const ready=new MutationObserver(()=>{ready.disconnect();start()});
  if(meta.textContent)start();
  else ready.observe(meta,{childList:true,characterData:true,subtree:true});
});
