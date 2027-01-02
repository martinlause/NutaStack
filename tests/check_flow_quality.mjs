// The picture quality of the games against pretended computers. Run with: node tests/check_flow_quality.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
globalThis.localStorage = {getItem:()=>null,setItem(){}}
globalThis.devicePixelRatio = 2
let now = 0
Object.defineProperty(globalThis,'performance',{value:{now:()=>now}})
const source = readFileSync(new URL('../desktop/src/nutaflow_desktop/static/flow-quality.js',import.meta.url),'utf8')
const {createPace} = await import('data:text/javascript,'+encodeURIComponent(source))
const fine = [2,1.4,1,.8,.62]

/** `full`: milliseconds for a picture with all pixels. `panel`: pictures per second of the screen. `cap`: limit of the browser. */
function play({full,panel=60,cap=0,chip='Apple M4',warm=1,dots=2,mode='auto',same=.25}){
  globalThis.devicePixelRatio = dots; globalThis.localStorage.getItem = () => mode
  let pace, time = 0, draws = 0, changes = 0, before = '', late = 0, count = 0
  const gl = {getExtension:()=>null,getParameter:()=>chip,readPixels(){}}
  const cost = () => full*(time>60?warm:1)*(same*[1,1,.97,.9,.5][pace.level]+(1-same)*(pace.ratio(1500,900)/Math.min(2,dots))**2)*(pace.ultra?1.3:1)
  pace = createPace({getContext:()=>gl},fine,()=>{ now += cost(); draws++ })
  while(time<300){
    const beat = 1000/panel
    let ms = Math.ceil((cost()+1.5+count%3*.5)/beat)*beat
    while(pace.early(ms)) ms += beat
    if(cap) ms = Math.max(ms,1000/cap)
    time += ms/1000; count++
    pace.judge(ms)
    const key = pace.level+':'+pace.scale
    if(key!==before){ changes++; before = key }
    if(ms>21&&time>3) late++
  }
  return {...pace.report,draws,changes,late:late/count}
}
// A fast computer keeps every pixel, on a screen with 60 and with 120 pictures a second.
for(const panel of [60,120]){ const r = play({full:7,panel}); assert.deepEqual([r.ratio,r.rate],[2,60],JSON.stringify(r)) }
// A notebook with a very fine screen gives up some sharpness once and then runs steadily.
for(const panel of [60,120]){ const r = play({full:16,panel}); assert(r.ratio>=1.2&&r.ratio<2&&r.changes<=3&&r.late<.01&&r.rate>=58,JSON.stringify(r)) }
// Where most of the work has nothing to do with the pixels, the picture stays sharp.
{ const r = play({full:13.3,dots:1,same:.7}); assert(r.ratio===1&&r.late<.01,JSON.stringify(r)) }
{ const r = play({full:19,same:.75}); assert(r.ratio>=.7&&r.rate>=58&&r.late<.02&&r.draws<60,JSON.stringify(r)) }
// A computer that gets warm follows, without trying again and again.
{ const r = play({full:16,warm:1.6}); assert(r.changes<=5&&r.late<.01&&r.draws<60,JSON.stringify(r)) }
// A browser that saves power shows 30 pictures a second. That is no reason for a blurred picture.
{ const r = play({full:5,cap:30}); assert(r.ratio>1.5&&r.rate===30,JSON.stringify(r)) }
// A slow chip never falls below a readable picture, and timing it does not cost more than it brings.
{ const r = play({full:120,chip:'Intel UHD'}); assert(r.ratio>=.5&&r.draws<30,JSON.stringify(r)) }
// A strong graphics card gets the ultra quality by itself, and every picture of a fast screen.
{ const r = play({full:1,panel:144,dots:1,chip:'NVIDIA GeForce RTX 4090'}); assert(r.ultra&&r.ratio===2&&r.rate>=143,JSON.stringify(r)) }
// A notebook with Windows and no graphics card runs steadily, and never gets the ultra quality by itself.
{ const r = play({full:60,dots:1.25,chip:'ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11)'}); assert(!r.ultra&&r.ratio>=.5&&r.changes<=4,JSON.stringify(r)) }
{ const r = play({full:2,dots:1,chip:'Intel(R) Iris(R) Xe Graphics'}); assert(!r.ultra&&r.ratio===1,JSON.stringify(r)) }
// Without any graphics chip the picture gets small quickly, even if the first ones take half a second.
{ const r = play({full:1900,dots:1,chip:'Microsoft Basic Render Driver'}); assert(r.ratio<.4&&r.draws===0,JSON.stringify(r)) }
// Whoever chooses a quality keeps it.
{ const r = play({full:40,mode:'ultra'}); assert(r.ultra&&r.changes===1,JSON.stringify(r)) }
{ const r = play({full:1,mode:'high'}); assert(!r.ultra&&r.ratio===2&&r.changes===1,JSON.stringify(r)) }
console.log('Picture quality checks passed')
