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
// The function list and the shared shell are visible on every page, so none of their texts may fall back to English.
const functions = {window:{}};
vm.runInNewContext(read('stack-catalog.js'),functions);
const pairs = functions.window.StackCatalog.flatMap(tool=>tool.groups.flatMap(group=>[group.name,...group.items.flatMap(item=>[item.name,item.text])]));
for (const file of ['stack-side.js','desktop.js','nutadoc-desktop.js','nutallm-desktop.js','stack-home.js']) {
  const quoted = String.raw`'((?:[^'\\]|\\.)*)'`;
  for (const [,de,en] of read(file).matchAll(new RegExp(String.raw`(?:\bt\(|\[)\s*${quoted},\s*${quoted}\s*[\])]`,'g'))) pairs.push([de,en]);
}
assert(pairs.length > 100);
// The names of the page events in stack-side.js look like a pair of texts.
for (const [de,en] of pairs) if (de!=='pageswap') assert(de===en || rows.has(en),en);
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
