// Run with node tests/check_language_catalog.mjs. No browser or network required.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read = file => readFileSync(new URL('../desktop/src/nutaflow_desktop/static/'+file,import.meta.url),'utf8');
const sandbox = {document:{documentElement:{}, addEventListener(){}},window:{addEventListener(){}}};
vm.runInNewContext(read('stack-language.js'), sandbox);
const {catalog} = sandbox.window.NutaStackLanguage;
const source = read('suite-text.js');
const languages = JSON.parse(source.match(/const locales = (\[.*\]);/)[1]);
assert.deepEqual(languages, Array.from(catalog, ([code])=>code).slice(2));
const rows = new Map();
for (const [,key,values] of source.matchAll(/^    (".*?"): (\[.*\]),?$/gm)) {
  const name = JSON.parse(key);
  assert(!rows.has(name), name);
  const translations = JSON.parse(values);
  assert.equal(translations.length, languages.length, name);
  translations.forEach((value,i)=>{
    assert(value.trim(), name+' '+languages[i]);
    assert.deepEqual(value.match(/\{\d+\}/g),name.match(/\{\d+\}/g), name+' '+languages[i]);
  });
  rows.set(name,translations);
}
for (const [,label] of read('portal.html').matchAll(/data-(?:ai|suite)-en="([^"]+)"/g)) {
  assert(rows.has(label),label);
}
assert(rows.size > 0);
console.log(rows.size,'shared labels checked for',catalog.length,'languages');

sandbox.document.querySelector = () => ({addEventListener(){}});
sandbox.window.NutaStackLanguage.get = ()=>'fr';
vm.runInNewContext(source,sandbox);
vm.runInNewContext(read('updates.js'),sandbox);
for (const [key,label] of Object.entries(vm.runInNewContext('updateCopy.en',sandbox))) {
  assert(rows.has(typeof label==='function' ? label('{0}') : label),key);
}
assert.equal(sandbox.copy().available('1.2.3'),'La version 1.2.3 est disponible.');
