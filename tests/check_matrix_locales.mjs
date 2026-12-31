import vm from 'node:vm';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const source=readFileSync(new URL('../live-source/static-index.html',import.meta.url),'utf8');
const parts=(start,end)=>source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start)));
for(const [,script] of source.matchAll(/<script(?: [^>]*)?>([\s\S]*?)<\/script>/gi)){
  if(script.includes('function matrixLabel(key)'))new vm.Script(script);
}
const context=vm.createContext({Blob, console});
vm.runInContext(parts('const LAYOUTS =','function currentHeader()')+
 parts('function nutaflowMatrixReport(', 'function downloadMatrixReport(')+
 parts('function downloadCsv(rows)', 'function triggerDownload(')+
 `let LANG, layout, result;
 const currentHeader=()=>LAYOUTS[layout], environments=[{}], matrixRecord=()=>({environments:[{}]}),
 ensureEnvironments=()=>{}, rememberMatrix=()=>{},triggerDownload=blob=>result=blob;`,context);
const run=code=>vm.runInContext(code,context);
const locales=run('Object.keys(matrixLabels)');
assert.equal(locales.length,20);
for(const lang of locales)for(const layout of run('Object.keys(LAYOUTS)')){
  Object.assign(context,{lang,layoutName:layout});
  const headers=run('LANG=lang;layout=layoutName;currentHeader().map(matrixLabel)');
  assert.equal(new Set(headers).size,12);
  assert(headers.every(Boolean));
  const values=run('currentHeader().map(key=>key+" <客户>")');
  context.values=values;
  const csv=await run('downloadCsv([Object.fromEntries(currentHeader().map((k,i)=>[k,values[i]]))]);result').text();
  assert.equal(csv,headers.join(';')+'\r\n'+values.join(';'));
  for(const format of ['md','html']){
    context.format=format;
    const output=run('nutaflowMatrixReport(format,matrixLabel("Title"),currentHeader().map(matrixLabel),[values],LANG)');
    assert(output.includes('Source &lt;客户&gt;'));
    assert(output.includes(run("matrixLabel('Destination')")));
  }
}
// The compact language packs address their keys by position. A key that is dropped or added in between shifts every later text.
const table=name=>JSON.parse(source.match(new RegExp(`const ${name} = (.*?);?\\r?\\n`))[1]);
const position=Object.keys(table('I18N_EN')).indexOf('Umgebung')-531+468;
for(const [lang,word] of [['fr','Environnement'],['es','Entorno'],['nl','Omgeving']])assert.equal(table('I18N_PACK')[lang][position],word);
console.log('20 locales × 3 layouts × CSV/HTML/Markdown passed');
