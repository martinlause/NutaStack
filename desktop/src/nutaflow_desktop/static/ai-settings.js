(() => {
  const panel=document.getElementById('ai-settings');
  const form=document.getElementById('global-ai-form');
  if(!panel||!form)return;
  const field=name=>form.elements.namedItem(name);
  const t=(de,en)=>window.suiteText(de,en);
  const status=document.getElementById('ai-status');
  let saved=null,message=null;
  function tell(de,en,error=false){message={de,en,error};paint()}
  function paint(){
    panel.querySelectorAll('[data-ai-de]').forEach(node=>node.textContent=t(node.dataset.aiDe,node.dataset.aiEn));
    const summary=document.getElementById('ai-summary');summary.textContent=saved?.configured ? saved.model : t('Nicht eingerichtet','Not configured');summary.dataset.state=saved?.configured?'ok':'missing';document.getElementById('ai-delete').hidden=!(saved?.configured||saved?.has_secret);
    field('api_key').placeholder=saved?.has_secret ? t('Leer lassen, um den gespeicherten Schlüssel zu verwenden','Leave empty to use the saved key') : t('Optional, für Ollama nicht erforderlich','Optional, not required for Ollama');
    if(message){status.textContent=t(message.de,message.en);status.dataset.state=message.error?'error':'success'}
  }
  async function request(method='GET',suffix='',data){
    const response=await fetch('/api/desktop/ai'+suffix,{method,headers:data?{'Content-Type':'application/json'}:{},body:data?JSON.stringify(data):undefined});
    if(response.status===204)return null;
    const result=await response.json();
    if(!response.ok){const detail=result.detail;throw Error(typeof detail==='string'?detail:JSON.stringify(detail||result))}
    return result;
  }
  function populate(data){
    saved=data;
    const provider=data.provider||'openai';
    if(![...field('provider').options].some(o=>o.value===provider))field('provider').add(new Option(provider,provider));
    for(const name of ['provider','name','base_url','model'])field(name).value=data[name]|| (name==='provider'?'openai':'');
    field('verify_tls').checked=data.verify_tls!==false;
    field('api_key').value='';
    paint();
  }
  const payload=()=>({provider:field('provider').value,name:field('name').value.trim(),base_url:field('base_url').value.trim(),model:field('model').value.trim(),api_key:field('api_key').value,verify_tls:field('verify_tls').checked,save_secret:true});
  async function busy(action){
    form.querySelectorAll('button').forEach(button=>button.disabled=true);
    try{await action()}catch(error){tell(error.message,error.message,true)}
    finally{form.querySelectorAll('button').forEach(button=>button.disabled=false)}
  }
  field('provider').addEventListener('change',()=>{
    const defaults={openai:'https://api.openai.com/v1',anthropic:'https://api.anthropic.com',gemini:'https://generativelanguage.googleapis.com/v1beta',ollama:'http://127.0.0.1:11434/v1'};
    if(defaults[field('provider').value])field('base_url').value=defaults[field('provider').value];
    field('model').value='';field('api_key').value='';
  });
  document.getElementById('ai-test').addEventListener('click',()=>{
    if(!form.reportValidity())return;
    busy(async()=>{tell('Verbindung wird geprüft …','Testing connection …');await request('POST','/test',payload());tell('KI-Verbindung funktioniert.','AI connection is working.')});
  });
  form.addEventListener('submit',event=>{
    event.preventDefault();
    if(!form.reportValidity())return;
    busy(async()=>{const result=await request('PUT','',payload());populate(result);tell('KI-Verbindung für alle Werkzeuge gespeichert.','AI connection saved for all tools.')});
  });
  document.getElementById('ai-delete').addEventListener('click',()=>{
    if(!confirm(t('Die gemeinsame KI-Verbindung und den gespeicherten Schlüssel entfernen?','Remove the shared AI connection and saved key?')))return;
    busy(async()=>{await request('DELETE');populate({provider:'openai'});tell('Gemeinsame KI-Verbindung entfernt.','Shared AI connection removed.')});
  });
  function openFromLink(){
    if(location.hash!=='#ai-settings')return;
    panel.open=true;
    requestAnimationFrame(()=>panel.scrollIntoView({block:'start'}));
  }
  window.addEventListener('hashchange',openFromLink);
  window.addEventListener('nutastack-language-change',paint);
  // Do not overwrite what the user already typed while the saved connection was loading.
  let touched=false;
  form.addEventListener('input',()=>{touched=true},{once:true});
  form.addEventListener('change',()=>{touched=true},{once:true});
  request().then(data=>{if(touched){saved=data;paint()}else populate(data)}).catch(error=>tell(error.message,error.message,true));
  paint();openFromLink();
})();
