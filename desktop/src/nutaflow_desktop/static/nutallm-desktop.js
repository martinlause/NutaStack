document.addEventListener('DOMContentLoaded',()=>{
  const language=()=>window.NutaStackI18n?.setLang(window.NutaStackLanguage.get(),false);
  language();
  window.addEventListener('nutastack-language-change',language);
});
