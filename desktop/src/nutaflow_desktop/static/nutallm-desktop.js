document.addEventListener('DOMContentLoaded',()=>{
  const link=document.createElement('a');
  link.href='/nutaflow/?settings=ai';
  link.className='btn secondary small';
  const text=()=>{link.textContent=/^(de|hes)$/.test(window.NutaStackLanguage?.get()||'de')?'KI-Anbindung / Ollama':'AI connection / Ollama';};
  const language=()=>window.NutaStackI18n?.setLang(window.NutaStackLanguage.get(),false);
  language();
  window.addEventListener('nutastack-language-change',language);
  text();
  window.addEventListener('nutastack-language-change',text);
  document.querySelector('.ns-actions')?.prepend(link);
});
