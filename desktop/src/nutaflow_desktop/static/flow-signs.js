// What is written in the streets of Firewall City: boards above the shops, blades along the houses, posters and blue signposts.
// Everything is painted once into a few pictures; flow-city.js and flow-neon.js hang them up.
import * as T from './three.min.js'

const sans = '"Sofia Sans Condensed","Sofia Sans","Helvetica Neue",Arial,sans-serif', mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'
const ink = '#0a0a0e'
// Name, ground, letters, picture, kind of letters
export const SHOPS = [
  ['PING BAR','#12060f','#ff4f9a','bulb'],['CAFÉ CACHE','#ffd23a',ink,'cup'],['DNS DINER','#0a2a2e','#4ff0e0','bowl'],['RAMEN & RAID','#e8261c','#fff4d8','bowl'],
  ['404 MOTEL','#0d1033','#8fa8ff','moon'],['PATCH-PANEL PIZZA','#ff8a1c',ink,'slice'],['PROXY CLUB','#2a0a3a','#d58cff','mask'],['KABEL-KONTOR','#f2efe6','#c0201a','plug'],
  ['TTL PFANDHAUS','#08251a','#5dffa6','clock'],['NIGHT SHIFT MART','#eef6f4','#0b7a68','cart'],['BACKUP BÄCKEREI','#ffe9c2','#8a3a10','bread'],['ROOT BEER','#3a1208','#ffb35a','cup'],
  ['SNAPSHOT FOTO','#101418','#ffffff','eye'],['BLUMEN & BLADES','#ffd7e6','#a3124f','flower'],['HYPER-V ERSAND','#153a8a','#ffffff','box'],['LATENZ LOUNGE','#04141f','#39d8ff','wave']
]
export const BLADES = [
  ['HOTEL PING','#ffd21f',ink],['RAMEN','#e3201b','#fff3d0'],['KARAOKE','#2b0b4a','#ff6ad5'],['PORT 443','#06222c','#46e6ff'],['KINO','#f4f1e8','#c4141c'],['24 / 7','#0c6b4f','#eafff2'],
  ['ARCADE','#12123a','#ffd84a'],['SUSHI-BUS','#ff7a1a',ink],['LAN BAR','#14060a','#ff3d5e'],['NUDELN','#f6c915','#b3130f'],['SAUNA','#0d2f86','#ffffff'],['SWITCH','#071a12','#54ff9f']
]
const TONES = BLADES.map(([,back,ink_])=>back.startsWith('#0')||back.startsWith('#1')||back.startsWith('#2')?ink_:back)

/** Small pictures made of a few strokes, in a field of 100 by 100 around the middle. */
function icon(g,name,colour){
  g.strokeStyle = g.fillStyle = colour; g.lineWidth = 9; g.lineJoin = g.lineCap = 'round'
  const draw = (run,fill) => { g.beginPath(); run(); fill?g.fill():g.stroke() }
  const arc = (x,y,r,a=0,b=7) => g.arc(x,y,r,a,b), path = (...p) => p.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y))
  if(name==='cup'){ draw(()=>path([-30,-18],[-24,34],[18,34],[24,-18],[-30,-18])); draw(()=>arc(30,4,13,-1.5,1.5)); for(const x of [-14,6]) draw(()=>{ g.moveTo(x,-30); g.quadraticCurveTo(x+9,-37,x,-46) }) }
  if(name==='bowl'){ draw(()=>arc(0,0,38,0,Math.PI),true); draw(()=>path([-44,0],[44,0])); draw(()=>path([4,-4],[34,-44])); draw(()=>path([-8,-4],[20,-46])) }
  if(name==='moon'){ draw(()=>{ g.arc(0,0,38,.6,5.2); g.quadraticCurveTo(-14,4,31,21) },true) }
  if(name==='slice'){ draw(()=>path([-38,-26],[38,-26],[0,42],[-38,-26])); draw(()=>arc(-9,-8,5),true); draw(()=>arc(12,-10,5),true); draw(()=>arc(0,12,5),true) }
  if(name==='mask'){ draw(()=>{ g.ellipse(0,0,42,24,0,0,7) },true); g.globalCompositeOperation = 'destination-out'; draw(()=>arc(-16,0,9),true); draw(()=>arc(16,0,9),true); g.globalCompositeOperation = 'destination-over' ; g.globalCompositeOperation = 'source-over' }
  if(name==='plug'){ draw(()=>path([-26,-10],[26,-10],[26,14],[0,30],[-26,14],[-26,-10]),true); for(const x of [-13,13]) draw(()=>path([x,-36],[x,-12])); draw(()=>path([0,28],[0,44])) }
  if(name==='clock'){ draw(()=>arc(0,0,36)); draw(()=>path([0,-22],[0,0],[16,10])) }
  if(name==='cart'){ draw(()=>path([-42,-30],[-28,-30],[-16,16],[26,16],[36,-16],[-24,-16])); draw(()=>arc(-10,34,6),true); draw(()=>arc(20,34,6),true) }
  if(name==='bread'){ draw(()=>{ g.ellipse(0,4,42,24,-.25,0,7) },true); g.strokeStyle = '#ffe9c2'; g.lineWidth = 6; for(const x of [-18,0,18]) draw(()=>path([x-5,-8-x*.2],[x+5,14-x*.2])) }
  if(name==='eye'){ draw(()=>path([-40,-22],[40,-22],[40,30],[-40,30],[-40,-22])); draw(()=>arc(0,4,15)); draw(()=>path([-14,-34],[14,-34])) }
  if(name==='flower'){ for(let i=0;i<5;i++) draw(()=>arc(Math.sin(i*1.257)*20,-Math.cos(i*1.257)*20,15),true); g.fillStyle = '#ffd23a'; draw(()=>arc(0,0,10),true) }
  if(name==='box'){ draw(()=>path([-34,-18],[0,-36],[34,-18],[34,20],[0,38],[-34,20],[-34,-18],[0,0],[34,-18])); draw(()=>path([0,0],[0,38])) }
  if(name==='wave'){ draw(()=>{ g.moveTo(-42,4); g.bezierCurveTo(-26,-50,-16,-50,0,4); g.bezierCurveTo(16,58,26,58,42,4) }) }
  if(name==='bulb'){ draw(()=>arc(0,-8,26,2.4,7)); draw(()=>path([-10,26],[10,26])); draw(()=>path([-7,40],[7,40])) }
  if(name==='brick'){ for(let y=0;y<4;y++) for(let x=0;x<3;x++) g.fillRect(-44+x*32-(y%2)*12,-38+y*20,27,15) }
}
const picture = (canvas,paint) => {
  paint()
  const map = new T.CanvasTexture(canvas)
  map.colorSpace = T.SRGBColorSpace
  map.anisotropy = 8
  // The letters may arrive later than the city.
  document.fonts?.load(`900 90px ${sans}`).then(()=>{ paint(); map.needsUpdate = true }).catch(()=>{})
  return map
}
const sheet = (w,h) => { const canvas = document.createElement('canvas'); canvas.width = w; canvas.height = h; const g = canvas.getContext('2d'); g.textAlign = 'center'; g.textBaseline = 'middle'; return [canvas,g] }
/** Letters that shine: a soft light around them when the ground is dark. */
function words(g,text,x,y,size,colour,most,glow,font=sans,weight=900){
  g.font = `${weight} ${size}px ${font}`; g.fillStyle = colour
  if(glow){ g.shadowColor = colour; g.shadowBlur = size*.28; g.fillText(text,x,y,most) }
  g.shadowBlur = 0
  g.fillText(text,x,y,most)
}
const darkGround = colour => parseInt(colour.slice(1,3),16)*.3+parseInt(colour.slice(3,5),16)*.59+parseInt(colour.slice(5,7),16)*.11<70

/** Boards above shops: 2 columns, 8 rows, each 1024 by 192. */
export function shopBoards(){
  const [canvas,g] = sheet(2048,1536)
  return picture(canvas,()=>{
  SHOPS.forEach(([name,back,colour,sign],i)=>{
    g.save(); g.translate(i%2*1024,Math.floor(i/2)*192)
    g.beginPath(); g.rect(0,0,1024,192); g.clip()
    const night = darkGround(back)
    g.fillStyle = back; g.fillRect(0,0,1024,192)
    // A lit box is brightest in the middle.
    const fade = g.createLinearGradient(0,0,0,192)
    fade.addColorStop(0,'#0005'); fade.addColorStop(.25,'#0000'); fade.addColorStop(.8,'#0000'); fade.addColorStop(1,'#0006')
    if(i%3===1&&!night){ g.fillStyle = colour; g.globalAlpha = .9; g.fillRect(0,0,1024,15); g.fillRect(0,177,1024,15); g.globalAlpha = 1 }
    if(i%4===3){ g.globalAlpha = .13; g.fillStyle = colour; for(let x=-200;x<1100;x+=64){ g.beginPath(); g.moveTo(x,192); g.lineTo(x+110,0); g.lineTo(x+140,0); g.lineTo(x+30,192); g.fill() } g.globalAlpha = 1 }
    g.save(); g.translate(104,96); g.scale(1.25,1.25)
    if(night){ g.shadowColor = colour; g.shadowBlur = 24 }
    icon(g,sign,colour); g.restore()
    words(g,name,586,104,name.length>13?92:122,colour,800,night)
    g.fillStyle = fade; g.fillRect(0,0,1024,192)
    if(night){ g.strokeStyle = colour; g.lineWidth = 6; g.shadowColor = colour; g.shadowBlur = 16; g.strokeRect(10,10,1004,172) }
    g.restore()
  })
  })
}
/** Blades: 12 columns of 170 by 1024, the letters stand below each other. */
export function bladeBoards(){
  const [canvas,g] = sheet(2040,1024)
  return picture(canvas,()=>{
  BLADES.forEach(([name,back,colour],i)=>{
    g.save(); g.translate(i*170,0)
    g.beginPath(); g.rect(0,0,170,1024); g.clip()
    const night = darkGround(back), letters = [...name], step = Math.min(168,860/letters.length)
    g.fillStyle = back; g.fillRect(0,0,170,1024)
    if(!night){ g.fillStyle = colour; g.globalAlpha = .92; g.fillRect(0,905,170,119); g.globalAlpha = 1; words(g,i%2?'OFFEN':'1. OG',85,966,44,back,150) }
    else{ g.strokeStyle = colour; g.lineWidth = 7; g.shadowColor = colour; g.shadowBlur = 20; g.strokeRect(13,13,144,998); g.shadowBlur = 0 }
    letters.forEach((letter,k)=>words(g,letter,85,(night?512:456)+(k-(letters.length-1)/2)*step,Math.min(150,step*1.02),colour,136,night))
    g.restore()
  })
  })
}
/** Large posters: 4 columns, 2 rows, each 512 by 512. */
export function posterBoards(){
  const [canvas,g] = sheet(2048,1024)
  const put = (i,back,draw) => {
    g.save(); g.translate(i%4*512,Math.floor(i/4)*512); g.beginPath(); g.rect(0,0,512,512); g.clip()
    const fade = g.createLinearGradient(0,0,0,512)
    back.forEach((c,k)=>fade.addColorStop(k/(back.length-1),c))
    g.fillStyle = fade; g.fillRect(0,0,512,512); draw(); g.restore()
  }
  const ray = (colour,x,y) => { g.fillStyle = colour; for(let i=0;i<16;i++){ const a = i/16*Math.PI*2; g.beginPath(); g.moveTo(x,y); g.arc(x,y,620,a,a+.2); g.fill() } }
  return picture(canvas,()=>{
  // A cat that watches the traffic
  put(0,['#ffb21a','#ff7a10'],()=>{
    ray('#ffe27a',256,230)
    g.fillStyle = '#fff6e2'; g.beginPath(); g.ellipse(256,250,138,116,0,0,7); g.fill()
    for(const s of [-1,1]){ g.beginPath(); g.moveTo(256+s*128,220); g.lineTo(256+s*112,92); g.lineTo(256+s*44,148); g.fill() }
    g.fillStyle = ink; for(const s of [-1,1]){ g.beginPath(); g.ellipse(256+s*52,236,17,24,0,0,7); g.fill() }
    g.fillStyle = '#ff5a7a'; g.beginPath(); g.moveTo(242,272); g.lineTo(270,272); g.lineTo(256,288); g.fill()
    g.strokeStyle = ink; g.lineWidth = 5; for(const s of [-1,1]) for(const y of [270,288]){ g.beginPath(); g.moveTo(256+s*70,y); g.lineTo(256+s*150,y+(y-279)*1.4); g.stroke() }
    words(g,'TRAFFIC CAT',256,432,74,ink,480)
  })
  put(1,['#04202e','#0a5a78'],()=>{
    g.save(); g.translate(256,210); g.scale(3.1,3.1); g.shadowColor = '#7ff2ff'; g.shadowBlur = 40; icon(g,'box','#c9fbff'); g.restore()
    words(g,'KUBER-COLA',256,404,76,'#ffffff',470,true); words(g,'skaliert mit deinem Durst',256,464,32,'#9fe9ff',470,false,sans,700)
  })
  put(2,['#3a0630','#a30d54'],()=>{
    g.fillStyle = '#ffd23a'; g.beginPath(); g.arc(256,196,118,0,7); g.fill()
    g.fillStyle = '#3a0630'; for(let i=0;i<5;i++) g.fillRect(120,206+i*24,272,5+i*3)
    words(g,'UPTIME',256,380,118,'#fff',480,true); words(g,'99,999 % LIVE',256,460,44,'#ffd23a',470)
  })
  put(3,['#f5f2ea','#dcd6c8'],()=>{
    g.fillStyle = '#d81f1a'; g.fillRect(0,0,512,118); words(g,'DENY ALL',256,62,80,'#fff',480)
    g.save(); g.translate(256,250); g.scale(2.5,2.5); icon(g,'brick','#c2452c'); g.restore()
    words(g,'Ziegel & Regeln',256,406,54,'#1a1a1a',470); words(g,'seit Regel 1',256,462,34,'#1a1a1a',470,false,sans,700)
  })
  put(4,['#020610','#0b1f54'],()=>{
    g.strokeStyle = '#39d8ff'; g.shadowColor = '#39d8ff'; g.shadowBlur = 24; g.lineWidth = 10
    for(let i=0;i<5;i++){ g.beginPath(); g.ellipse(256,120+i*44,150,30,0,0,7); g.stroke() }
    g.shadowBlur = 0; words(g,'3-2-1',256,392,120,'#fff',480,true); words(g,'BACKUP ODER TRÄNEN',256,466,38,'#39d8ff',470)
  })
  put(5,['#062018','#0d5a3a'],()=>{
    g.save(); g.translate(256,190); g.scale(3.4,3.4); g.shadowColor = '#5dffa6'; g.shadowBlur = 30; icon(g,'eye','#5dffa6'); g.restore()
    words(g,'NUTAMON',256,390,92,'#eafff2',480,true); words(g,'sieht alles, sagt nur das Nötige',256,460,30,'#9dffcb',480,false,sans,700)
  })
  put(6,['#ffdb2e','#ffc400'],()=>{
    g.save(); g.translate(256,186); g.scale(3.3,3.3); icon(g,'bowl','#c4141c'); g.restore()
    words(g,'PAKET-RAMEN',256,388,80,'#c4141c',480); words(g,'heiß ohne Paketverlust',256,456,36,ink,470,false,sans,800)
  })
  put(7,['#12051f','#4a1a86'],()=>{
    words(g,'ZERO',256,170,170,'#fff',480,true); words(g,'TRUST',256,316,140,'#d58cff',480,true); words(g,'Deinen Ausweis, bitte.',256,442,38,'#fff',470,false,sans,700)
  })
  })
}
/** Blue signposts above the street: 2 columns, 3 rows, each 1024 by 400. Three ways with a name and a number. */
export const WAYS = [
  [['Hafen','VLAN 30'],['Core','A 443'],['DMZ','VLAN 10']],[['Altstadt','VLAN 50'],['Prism Central','A 9440'],['Hafen','VLAN 30']],[['DMZ','VLAN 10'],['Backbone','A 22'],['Neon-Viertel','VLAN 80']],
  [['Core','A 443'],['Nordstadt','VLAN 20'],['Altstadt','VLAN 50']],[['Neon-Viertel','VLAN 80'],['Internet','A 53'],['Core','A 443']],[['Storage','VLAN 60'],['Hafen','VLAN 30'],['Nordstadt','VLAN 20']]
]
export function wayBoards(){
  const [canvas,g] = sheet(2048,1200)
  return picture(canvas,()=>{
  WAYS.forEach((ways,i)=>{
    g.save(); g.translate(i%2*1024,Math.floor(i/2)*400)
    g.fillStyle = '#0a2fae'; g.fillRect(0,0,1024,400)
    g.strokeStyle = '#fff'; g.lineWidth = 9; g.beginPath(); g.roundRect(14,14,996,372,26); g.stroke()
    g.lineWidth = 20; g.lineCap = 'butt'
    const arrow = (x,y,a) => { g.save(); g.translate(x,y); g.rotate(a); g.fillStyle = '#fff'; g.beginPath(); g.moveTo(0,-36); g.lineTo(31,10); g.lineTo(-31,10); g.fill(); g.restore() }
    g.beginPath(); g.moveTo(512,368); g.lineTo(512,84); g.moveTo(92,296); g.lineTo(932,296); g.stroke()
    arrow(512,70,0); arrow(78,296,-Math.PI/2); arrow(946,296,Math.PI/2)
    const name = ([text,number],x,y,most) => {
      words(g,text,x,y,58,'#fff',most,false,sans,800)
      g.font = `700 34px ${mono}`
      const w = g.measureText(number).width+30
      g.fillStyle = number[0]==='A'?'#ffd21f':'#fff'; g.beginPath(); g.roundRect(x-w/2,y+38,w,48,9); g.fill()
      g.fillStyle = number[0]==='A'?'#111':'#0a2fae'; g.fillText(number,x,y+64)
    }
    name(ways[0],250,182,360); name(ways[2],774,182,360)
    words(g,ways[1][0],ways[1][0].length>8?770:740,74,54,'#fff',380,false,sans,800)
    g.font = `700 34px ${mono}`; g.fillStyle = '#ffd21f'; g.fillText(ways[1][1],300,76)
    g.restore()
  })
  })
}
export const bladeTone = i => TONES[i]
