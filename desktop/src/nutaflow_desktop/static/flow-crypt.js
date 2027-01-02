// Dæmon, the third game of NutaFlow 3D: a knight below the data centre. Daemons are services in the background, and down
// here they have horns. Cloaked figures carry ports to the altar of every room. Whoever the matrix allows may pass, all
// others are daemons in disguise. The firewall of the knight is a wall of fire that burns only what no rule allows.
import * as T from './three.min.js'
import { createGuide } from './flow-guide.js'
import { createPace, smoothing, thrifty } from './flow-quality.js'
import { createProgress, createChooser, starsOf, starRow } from './flow-levels.js'
import { createDungeon } from './flow-crypt-map.js'
import { createHalls, createFlames, createCircles, createMotes, glow, PLACES, SPOTS } from './flow-crypt-look.js'
import { createBeings } from './flow-crypt-beings.js'
import { createCryptSound } from './flow-crypt-sound.js'
import { DEPTHS, writeCodex, procession, forge, loadHero, saveHero, freshHero, need, powersOf, SLOTS, SLOT_NAMES, RARITY, POWERS, LEGENDS } from './flow-crypt-loot.js'

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const ease = (from,to,rate,dt) => to+(from-to)*Math.exp(-rate*dt)
const bend = a => Math.atan2(Math.sin(a),Math.cos(a))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const pick = list => list[Math.floor(Math.random()*list.length)]
const AMBER = '#ffb45a', RED = '#ff4d3d', GREEN = '#58e88a', TEAL = '#6fe4ff'
const DRINKS = 3, BAG = 18
// How hard the daemons are: share of their damage, how many of them, how many strike at the same time, seconds without harm
// after a blow, falls until a floor is lost, whether life comes back after a while, whether the last coffee saves the knight
const MODES = {
  normal:{name:['Normal','Normal'],harm:.42,pack:.75,strikers:2,safe:.45,falls:5,above:0,mends:true,saves:true,points:1},
  hard:{name:['Schwer','Hard'],harm:1,pack:1,strikers:9,safe:.18,falls:3,above:1,mends:false,saves:false,points:1.5}
}
const MODE_KEY = 'nutaflow_daemon_mode'
// What a foe is made of: life, damage, speed, reach, seconds between two blows, experience
const KINDS = {
  bug:{life:15,harm:5,speed:4.3,reach:1.1,rest:1.1,xp:6,wide:.42,blood:'#ff3d6e',name:['Bug','Bug']},
  zombie:{life:34,harm:9,speed:1.9,reach:1.5,rest:1.7,xp:10,wide:.45,blood:'#9dff5a',name:['Zombie-Prozess','Zombie process']},
  imp:{life:24,harm:10,speed:2.7,reach:8.5,rest:2.5,xp:12,wide:.4,blood:'#d070ff',name:['Skript-Kiddie','Script kiddie']},
  fork:{life:40,harm:8,speed:2.9,reach:1.4,rest:1.3,xp:12,wide:.5,blood:'#d7ff4a',name:['Fork-Bombe','Fork bomb']},
  brute:{life:120,harm:22,speed:1.7,reach:2.5,rest:2.7,xp:34,wide:.95,blood:'#57c4ff',name:['Ransomware','Ransomware']},
  daemon:{life:84,harm:16,speed:3.3,reach:2,rest:1.7,xp:28,wide:.6,blood:'#ff7a2a',name:['Daemon','Daemon']}
}
const SPELLS = {
  wall:{key:'1',cost:30,rest:1.2,level:1,name:['Feuerwand','Firewall'],text:['Verbrennt, was nicht freigegeben ist. Erlaubte gehen hindurch.','Burns what is not allowed. Allowed ones walk through.'],icon:'<path d="M3 21h18M5 21c-2-4 1-6 1-9 2 1 3 3 2.6 5C11 15 9 11 12 5c1 4 4 5 3.4 10 1.600-1 1.600-3 1.300-4C20 14 21 18 19 21" />'},
  slam:{key:'2',cost:28,rest:5,level:2,name:['DROP','DROP'],text:['Ein Schlag auf den Boden trifft alle ringsum.','A blow to the ground hits everybody around.'],icon:'<path d="M12 3v9M8 9l4 4 4-4M4 17c3-2 13-2 16 0M2 21c5-3 15-3 20 0"/>'},
  bolt:{key:'3',cost:24,rest:3.5,level:3,name:['Traceroute','Traceroute'],text:['Ein Blitz springt von einem zum nächsten.','Lightning hops from one to the next.'],icon:'<path d="M3 6l6 3-3 4 8 1-3 4 9 2"/><circle cx="3" cy="6" r="1.500"/><circle cx="20" cy="20" r="1.500"/>'},
  reset:{key:'4',cost:32,rest:11,level:5,name:['RST','RST'],text:['Setzt alle Verbindungen zurück: Gegner taumeln und stehen still.','Resets all connections: enemies stagger and stand still.'],icon:'<path d="M19 12a7 7 0 1 1-2.500-5.400M17 2v5h-5"/>'}
}
const TALK = {
  start:['Ziggy hier, von oben. Die Verhüllten wollen zum Altar. Steht ihr Port im Codex, lass sie durch. Steht er nicht drin, ist es ein Daemon: Schlag zu!','Ziggy here, from above. The cloaked ones want to reach the altar. If their port is in the codex, let them pass. If not, it is a daemon: strike!'],
  wall:['Rechtsklick zieht eine Feuerwand. Sie kennt die Regeln: Erlaubte gehen unversehrt hindurch, alle anderen brennen.','A right click draws a firewall. It knows the rules: allowed ones pass unharmed, all others burn.'],
  burnt:['Im Codex fehlen Zeilen, die Seite ist verbrannt. Irgendwo in dieser Kammer liegt die Regelrolle.','Some lines of the codex are missing, the page is burnt. The rule scroll lies somewhere in this room.'],
  scroll:['Regelrolle gefunden. Der Codex ist wieder vollständig.','Rule scroll found. The codex is complete again.'],
  open:['Kammer gesichert. Das Tor ist offen, folge der Glut.','Room secured. The gate is open, follow the embers.'],
  low:['Du blutest Pakete! Q trinkt einen Kaffee.','You are losing packets! Q drinks a coffee.'],
  guard:['Seine Rechte schützen ihn. Lass zwei erlaubte Dienste zum Altar, dann verliert er sie!','His privileges protect him. Let two allowed services reach the altar and he will lose them!'],
  bare:['Rechte entzogen! Jetzt ist er verwundbar.','Privileges revoked! Now he is vulnerable.'],
  better:['Das ist besser als das, was du trägst. E legt es an.','This is better than what you wear. E puts it on.']
}

export function createCrypt(page){
  const {t,main} = page, $ = id => document.getElementById(id), say = text => Array.isArray(text)?t(...text):text
  const reduce = matchMedia('(prefers-reduced-motion: reduce)')
  const surface = $('crypt'), marks = $('cryptMarks'), pen = marks.getContext('2d'), hud = $('cryptHud')
  const renderer = new T.WebGLRenderer({canvas:surface,antialias:false,powerPreference:'high-performance'})
  renderer.toneMapping = T.NeutralToneMapping
  renderer.toneMappingExposure = 1.2
  const scene = new T.Scene(), lens = new T.PerspectiveCamera(30,1,1,110)
  const halls = createHalls(scene), flames = createFlames(scene,190), circles = createCircles(scene,40), motes = createMotes(scene), beings = createBeings(scene)
  const sound = createCryptSound(), guide = createGuide(t), progress = createProgress('nutaflow_daemon')

  /* Pictures */

  const LEVELS = [[2,true],[1.4,true],[1,true],[.8,true],[.62,false]]
  const pace = createPace(renderer,LEVELS.map(([most])=>most),()=>render())
  const composer = new T.EffectComposer(renderer,new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,samples:4}))
  const bloom = new T.UnrealBloomPass(new T.Vector2(1,1),.5,.55,1)
  bloom.materialHighPassFilter.fragmentShader = bloom.materialHighPassFilter.fragmentShader.replace('vec4 texel = texture2D( tDiffuse, vUv );','vec4 texel = texture2D( tDiffuse, vUv ); texel.rgb = min( max( texel.rgb, 0.0 ), 5.0 );')
  const grade = new T.ShaderPass(new T.ShaderMaterial({
    uniforms:{tDiffuse:{value:null},time:glow.time,low:{value:new T.Vector3(1,1,1)},high:{value:new T.Vector3(1,1,1)},strong:{value:1},pain:{value:0},grey:{value:0}},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:`uniform sampler2D tDiffuse;uniform float time,strong,pain,grey;uniform vec3 low,high;varying vec2 vUv;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.98,78.2)))*43758.5);}
      void main(){
        vec2 d=vUv-vec2(.5,.53);float r=dot(d,d)*4.;vec3 c=texture2D(tDiffuse,vUv).rgb;
        float l=dot(c,vec3(.3,.59,.11));c=mix(vec3(l),c,strong);c=mix(c*low,c*high,smoothstep(.02,.5,l));
        c=mix(c,vec3(l)*vec3(1.1,.75,.7),grey);
        c*=1.-.55*smoothstep(.35,1.9,r);
        c=mix(c,vec3(.2,.006,.004),pain*smoothstep(.45,1.8,r)*.8);
        c+=(hash(gl_FragCoord.xy+fract(time)*91.)-.5)*.014;
        gl_FragColor=vec4(max(c,0.),1.);}`
  }))
  thrifty(composer)
  composer.addPass(new T.RenderPass(scene,lens)); composer.addPass(bloom); composer.addPass(grade); composer.addPass(new T.OutputPass())
  let sized = '', width = 1, height = 1, fine = 1
  function render(){
    const w = main.clientWidth, h = main.clientHeight
    if(!w||!h) return
    const [,shine] = LEVELS[pace.level], ratio = pace.ratio(w,h), key = [w,h,ratio].join()
    if(key!==sized){
      sized = key; width = w; height = h; fine = Math.min([2,1.6,1.4,1.2,1][pace.level],devicePixelRatio||1)
      smoothing(composer,pace.level,ratio)
      renderer.setPixelRatio(ratio); renderer.setSize(w,h,false); composer.setPixelRatio(ratio); composer.setSize(w,h)
      lens.aspect = w/h; lens.updateProjectionMatrix()
      motes.high.value = h*ratio
      marks.width = Math.round(w*fine); marks.height = Math.round(h*fine)
    }
    bloom.enabled = shine
    composer.render()
    drawMarks()
  }

  /* The world */

  let depth = DEPTHS[0], look = PLACES.crypt, dungeon = null, mission = null, built = ''
  const foes = [], services = [], shots = [], walls = [], things = [], omens = [], words = [], bolts = [], flares = []
  const hero = {...loadHero(),x:0,z:0,h:0,life:100,mana:100,phase:0,stride:0,hit:0,blow:0,combo:0,struck:false,hurt:0,fall:0,cast:0,gone:0,seed:1,dash:0,dx:0,dz:0,safe:0,cool:{wall:0,slam:0,bolt:0,reset:0,dash:0},drinks:DRINKS,target:null,goal:null,offer:null,glint:[.45,.95,1,0]}
  let power = powersOf(hero)
  let mode = 'normal'
  try { if(MODES[localStorage.getItem(MODE_KEY)]) mode = localStorage.getItem(MODE_KEY) } catch { /* Storage can be disabled. */ }
  const keys = new Set(), mouse = {x:0,y:0,wx:0,wz:0,down:false,shift:false,over:null,inside:false}
  const view = {x:0,z:0,far:24,zoom:1,shake:0,turn:0}
  function enterDepth(d){
    depth = d; look = PLACES[d.place]
    const key = d.key
    if(built!==key){
      built = key
      dungeon = createDungeon({seed:d.seed,rooms:d.rooms+1})
      halls.build(dungeon,look)
      flames.tone(...look.flame)
    }
    for(const g of dungeon.gates) Object.assign(g,g.ends[0],{open:0,wanted:0})
    glow.heroTone.value.set(look.hero[0]).multiplyScalar(look.hero[1])
    const [low,high,strong] = look.grade
    grade.uniforms.low.value.set(...low); grade.uniforms.high.value.set(...high); grade.uniforms.strong.value = strong
    explored = new Set([0]); drawPlan()
  }
  const clearAll = () => { for(const list of [foes,services,shots,walls,things,omens,words,bolts,flares]) list.length = 0 }
  const feel = v => { view.shake = Math.max(view.shake,v) }
  /** A light that burns for a moment. */
  const flare = (x,z,color,reach,strength,life) => { const c = new T.Color(color).multiplyScalar(strength); flares.push({x,y:1.3,z,r:c.r,g:c.g,b:c.b,reach,life,all:life}) }
  const write = (x,z,text,color,size=17,y=2.1) => { if(words.length<60) words.push({x,z,y,text,color,size,age:0,off:(Math.random()-.5)*.5}) }

  /* Rules */

  const rowOf = (link,port) => link.indices.map(i=>page.rows()[i]).find(r=>page.channels(r).includes(port))
  function allowedFor(link){
    const names = new Set()
    for(const r of page.rows()) if(page.endpoint(r,'Source').id===link.a.id&&page.endpoint(r,'Destination').id===link.b.id) for(const name of page.channels(r)) names.add(name)
    return [...names]
  }
  const lineOf = (codex,channel) => codex.lines.find(l=>l.channel===channel)||codex.lines.find(l=>channel.startsWith(l.channel.split(' ')[0])&&l.channel.includes('-'))
  /** What a rule is for, in one sentence. */
  function meaning(codex,channel){ const row = lineOf(codex,channel)?.row; return row?[row.ServiceText||row.Service,guide.service(row.Service)].filter(Boolean).join(': '):'' }

  /* Rooms */

  const roomOf = i => dungeon.rooms[i]
  const state = () => mission&&mission.rooms[mission.at]
  function startMission(key=depth.key){
    const d = DEPTHS.find(x=>x.key===key)||DEPTHS[0], codex = writeCodex({links:page.bundles(),allowedFor,rowOf,depth:d,rooms:d.rooms+1})
    if(!codex.length){ toast(t('Für diese Auswahl gibt es keine Ports.','This selection has no ports.'),RED); return }
    sound.wake(); keys.clear(); chooser.hide(); panel(null); openBag(false)
    clearAll()
    enterDepth(d); pace.renew()
    const first = roomOf(0)
    Object.assign(hero,{x:first.x,z:first.z+2,h:Math.PI,fall:0,gone:0,hurt:0,hit:0,blow:0,cast:0,target:null,goal:null,drinks:DRINKS,offer:null,dash:0,safe:0})
    for(const k of Object.keys(hero.cool)) hero.cool[k] = 0
    power = powersOf(hero); hero.life = power.most; hero.mana = power.well
    // A weak knight on a deep floor meets weaker daemons, so every floor can be tried at once.
    mission = {depth:d,rules:MODES[mode],tier:Math.min(d.level,hero.level+MODES[mode].above),codex,phase:'intro',clock:0,at:0,rooms:codex.map((c,i)=>({i,codex:c,mode:'idle',clock:0,waves:[],queue:[],next:0,left:0})),score:0,right:0,wrong:0,leaks:0,kills:0,falls:0,streak:0,best:0,elapsed:0,paused:false,loot:[],log:[],told:new Set(),boss:null}
    document.body.classList.add('mission')
    hud.querySelector('#cryptTitle h2').textContent = say(d.name)
    hud.querySelector('#cryptTitle p').textContent = t(`Ebene ${DEPTHS.indexOf(d)+1}`,`Floor ${DEPTHS.indexOf(d)+1}`)
    hud.querySelector('#cryptTitle small').textContent = say(d.text)
    $('cryptTitle').style.setProperty('--tone',d.tone); $('cryptTitle').hidden = false
    view.x = hero.x; view.z = hero.z
    showCodex(); showScore(); showSpells(); radio('')
    $('scene').focus({preventScroll:true})
  }
  function begin(){
    if(mission?.phase!=='intro') return
    mission.phase = 'play'; mission.clock = 0
    $('cryptTitle').hidden = true
    openRoom(0)
  }
  function openRoom(i){
    const r = mission.rooms[i], room = roomOf(i), d = mission.depth
    mission.at = i; r.mode = 'fight'; r.clock = 0
    explored.add(i); drawPlan()
    // The gate closes behind the knight.
    if(i>0){ Object.assign(dungeon.gates[i-1],dungeon.gates[i-1].ends[1],{open:0,wanted:0}); sound.gate() }
    if(room.last){ callBoss(room); showCodex(); return }
    const total = Math.round(d.pack*mission.rules.pack*(1+i*.16)), names = d.foes.flatMap(([kind,n])=>Array(n).fill(kind))
    const pack = Array.from({length:total},()=>pick(names))
    // Somebody large costs as much as three small ones.
    for(let k=0,big=0;k<pack.length;k++) if(pack[k]==='brute'||pack[k]==='daemon'){ if(++big>1+Math.floor(i/2)) pack[k] = names[0]; else pack.splice(k+1,2) }
    const third = Math.ceil(pack.length/3), when = i?[1.2,11,21]:[8,18,28]
    r.waves = when.map((at,k)=>({at,list:pack.slice(k*third,(k+1)*third)})).filter(w=>w.list.length)
    r.queue = procession(r.codex,d.services)
    r.next = i?4.5:1.4
    r.left = r.queue.length
    if(r.codex.lines.some(l=>!l.known)){ const p = place(room,6); things.push({kind:'scroll',x:p.x,z:p.z,age:0,room:i}); if(!mission.told.has('burnt')){ mission.told.add('burnt'); radio(say(TALK.burnt),9) } }
    if(!i) radio(say(TALK.start),11)
    toast(t(`Kammer ${i+1}`,`Room ${i+1}`),d.tone,`${r.codex.from} → ${r.codex.to}`)
    showCodex()
  }
  function closeRoom(){
    const r = state()
    r.mode = 'done'
    mission.score += 150
    const gate = dungeon.gates[mission.at]
    if(gate){ gate.wanted = 1; sound.gate() }
    sound.allow()
    const room = roomOf(mission.at)
    drop(room.x,room.z,1)
    for(let k=0;k<3;k++) things.push({kind:'orb',x:room.x+Math.cos(k*2)*1.2,z:room.z+Math.sin(k*2)*1.2,age:0})
    hero.drinks = Math.min(DRINKS,hero.drinks+1)
    toast(t('Kammer gesichert','Room secured'),GREEN,t('Das Tor steht offen','The gate is open'))
    if(!mission.told.has('open')){ mission.told.add('open'); radio(say(TALK.open),6) }
    showScore()
  }
  /** A free place in a room, away from the knight. */
  function place(room,away=5){
    for(let n=0;n<60;n++){ const x = room.x0+1.5+Math.random()*(room.w-3), z = room.z0+1.5+Math.random()*(room.d-3); if(dungeon.distance(x,z)>.9&&Math.hypot(x-hero.x,z-hero.z)>away-n*.05) return {x,z} }
    return {x:room.x,z:room.z}
  }
  function foe(kind,x,z,more={}){
    const k = KINDS[kind], lift = 1+.5*(mission.tier-1)
    const f = {kind,k,x,z,h:Math.random()*6.28,life:k.life*lift,harm:k.harm*1.7*(1+.45*(mission.tier-1))*mission.rules.harm,size:.94+Math.random()*.14,phase:Math.random()*6,stride:0,hit:0,blow:0,struck:true,hurt:0,fall:0,gone:1,cast:0,seed:Math.random()*6,wait:.5+Math.random(),rise:1,stun:0,burn:0,vx:0,vz:0,dead:0,glint:[1,.45,.95,0],elite:false,boss:null,...more}
    if(f.life===k.life*lift&&f.size>1.3&&!f.boss) f.life *= 1.6
    f.most = f.life
    foes.push(f)
    return f
  }

  /* Services and their ports */

  function sendService(room,entry){
    const from = room.well||{x:room.x+(Math.random()<.5?-1:1)*(room.w*.5-3),z:room.z+room.d*.5-3}
    services.push({...entry,x:from.x+(Math.random()-.5),z:from.z+(Math.random()-.5),h:0,size:1,phase:Math.random()*6,stride:.5,gone:1,mode:'walk',seed:Math.random()*6,fall:0,hurt:0,glint:[1,.78,.42,0],room:mission.at,age:0,passed:false})
    motes.burst(from.x,.3,from.z,'#ff5a7a',14,3)
  }
  /** Somebody without a rule loses the disguise. */
  function expose(s,how){
    const i = services.indexOf(s), codex = mission.rooms[s.room].codex
    if(i<0) return
    services.splice(i,1)
    decided(s,true)
    const f = foe('daemon',s.x,s.z,{h:s.h,gone:0,rise:0,elite:true,wait:.35,life:KINDS.daemon.life*(.62+.13*mission.depth.level)})
    f.size = 1.02
    write(s.x,s.z,'DENY',RED,30,2.7)
    write(s.x,s.z,t(`${s.channel} steht nicht im Codex`,`${s.channel} is not in the codex`),'#ffc9c0',14,2.2)
    motes.burst(s.x,1,s.z,'#ff5a2a',46,7); flare(s.x,s.z,'#ff5a2a',9,3.4,.6)
    sound.roar(); feel(.25)
    mission.score += how==='wall'?140:100
    if(how==='wall') f.burn = 2
    showScore()
  }
  function decided(s,right){
    const codex = mission.rooms[s.room].codex, line = lineOf(codex,s.channel)
    mission.log.push({link:codex.link,answer:line?.channel||s.channel,row:line?.row||codex.lines[0].row,channel:s.channel,good:s.good,right,from:codex.from,to:codex.to})
    if(right){ mission.right++; mission.streak++; mission.best = Math.max(mission.best,mission.streak) }
    else{ mission.wrong++; mission.streak = 0 }
    mission.rooms[s.room].left--
  }
  function arrive(s){
    services.splice(services.indexOf(s),1)
    const room = roomOf(s.room), codex = mission.rooms[s.room].codex
    if(s.good){
      decided(s,true)
      const won = 60+Math.min(5,mission.streak)*10
      mission.score += won
      heal(power.most*.1); hero.mana = Math.min(power.well,hero.mana+18)
      write(room.altar.x,room.altar.z,'ALLOW',GREEN,28,2.9)
      const service = lineOf(codex,s.channel)?.row
      write(room.altar.x,room.altar.z,`${s.channel} ${service?.ServiceText||service?.Service||''}`,'#c8ffdc',14,2.4)
      motes.burst(room.altar.x,1.6,room.altar.z,'#6ff0c0',40,5,{drop:-2}); flare(room.altar.x,room.altar.z,'#4affc0',9,2.2,.8)
      omens.push({x:room.altar.x,z:room.altar.z,r:4,age:0,wait:.7,show:'wave',color:GREEN})
      sound.allow()
      const boss = mission.boss
      if(boss?.guard>0&&--boss.guard===0){ toast(t('Rechte entzogen','Privileges revoked'),GREEN); radio(say(TALK.bare),5); boss.stun = 3; sound.reset() }
      else if(boss?.guard>0) radio(t('Noch ein erlaubter Dienst!','One more allowed service!'),3)
    }else{
      decided(s,false)
      mission.leaks++
      write(room.altar.x,room.altar.z,t('DATENLECK','DATA LEAK'),RED,30,2.9)
      radio(t(`${s.channel} war auf dem Weg ${codex.from} → ${codex.to} nicht freigegeben. Jetzt sitzt ein Daemon am Altar.`,`${s.channel} was not allowed on the way ${codex.from} → ${codex.to}. Now a daemon sits at the altar.`),8)
      for(const k of [-1,1]){ const p = dungeon.push(room.altar.x+k*2,room.altar.z+1.6,.6); foe('daemon',p.x,p.z,{elite:k>0}) }
      glow.flash.value = .9; feel(.5); sound.alarm()
      hurtHero(power.most*.14,null,true)
    }
    showScore()
  }
  /** The knight has hit somebody who was allowed to pass. */
  function falsePositive(s){
    if(s.mode==='flee') return
    s.mode = 'flee'; s.hurt = 1
    decided(s,false)
    const codex = mission.rooms[s.room].codex
    write(s.x,s.z,'FALSE POSITIVE',AMBER,24,2.7)
    radio(t(`Halt! ${s.channel} steht im Codex. ${meaning(codex,s.channel)}`,`Stop! ${s.channel} is in the codex. ${meaning(codex,s.channel)}`),9)
    mission.score = Math.max(0,mission.score-60)
    sound.oops()
    if(!power.legends.has('white')) hurtHero(power.most*.12,null,true)
    showScore()
  }
  function moveServices(dt){
    for(const s of [...services]){
      s.age += dt; s.gone = s.mode==='flee'&&s.age>s.out?Math.min(1,s.gone+dt*1.6):Math.max(0,s.gone-dt*1.5); s.hurt = Math.max(0,s.hurt-dt*3)
      const room = roomOf(s.room), goal = s.mode==='flee'?(room.well||{x:room.x,z:room.z1}):room.altar, far = Math.hypot(goal.x-s.x,goal.z-s.z)
      if(s.mode==='flee'){ s.out ??= s.age+1.6; if(s.gone>=1||far<1.4){ services.splice(services.indexOf(s),1); continue } }
      else if(far<2.15){ arrive(s); continue }
      const way = dungeon.towards(s.x,s.z,goal.x,goal.z,.45), pace_ = s.mode==='flee'?4.2:s.gone>.3?0:1.5
      const p = dungeon.push(s.x+way.x*pace_*dt,s.z+way.z*pace_*dt,.42)
      s.x = p.x; s.z = p.z
      s.h += bend(Math.atan2(way.x,way.z)-s.h)*Math.min(1,dt*6); s.stride = pace_*.34; s.phase += dt*pace_*3
      for(const w of walls) if(touches(w,s.x,s.z,.55)){
        if(!s.good){ expose(s,'wall'); break }
        if(!s.passed){ s.passed = true; write(s.x,s.z,t('darf durch','may pass'),GREEN,15,2.5) }
        motes.add(s.x+(Math.random()-.5),Math.random()*1.5,s.z,'#58ff9a',{life:.5,size:.13,a:1.4,vy:1.6})
      }
    }
  }

  /* Fighting */

  function heal(n){ hero.life = Math.min(power.most,hero.life+n) }
  function hurtHero(n,from,pure){
    if(mission.phase!=='play'||hero.fall>0||!pure&&(hero.safe>0||hero.dash>0)) return
    if(!pure) n *= (1-power.guard/100)*(power.legends.has('trust')?.75:1)
    // Whoever has fallen before meets weaker blows.
    if(mission.rules.mends) n *= .85**mission.falls
    hero.life -= n; hero.hurt = 1; hero.safe = mission.rules.safe; hero.calm = 0
    grade.uniforms.pain.value = Math.min(1,grade.uniforms.pain.value+.18+n/power.most*1.6)
    write(hero.x,hero.z,`−${Math.max(1,Math.round(n))}`,'#ff8a7a',18,2.3)
    feel(.12+n/power.most); sound.hurt()
    if(hero.life<power.most*.3&&!mission.told.has('low')){ mission.told.add('low'); radio(say(TALK.low),5) }
    if(hero.life<=0&&mission.rules.saves&&hero.drinks){ hero.life = 1; hero.safe = 1.2; drink(); write(hero.x,hero.z,t('Notfall-Kaffee','Emergency coffee'),'#e8c49a',20,2.9) }
    if(hero.life<=0) fallDown()
  }
  function fallDown(){
    hero.life = 0; hero.fall = .01; hero.target = hero.goal = null
    mission.falls++; mission.phase = 'down'; mission.clock = 0
    sound.lose()
    toast(t('Verbindung verloren','Connection lost'),RED,mission.falls<mission.rules.falls?t('Die Sitzung wird wiederhergestellt …','Restoring the session …'):'')
  }
  function riseAgain(){
    if(mission.falls>=mission.rules.falls){ finish('lost'); return }
    const room = roomOf(mission.at), p = {x:room.x,z:room.z1-1.5}
    for(const f of foes) if(Math.hypot(f.x-p.x,f.z-p.z)<7){ const q = place(room,0); f.x = q.x; f.z = q.z }
    const free = dungeon.push(p.x,p.z,.6)
    Object.assign(hero,{x:free.x,z:free.z,life:power.most,mana:power.well,drinks:Math.max(hero.drinks,mission.rules.saves?2:0),fall:0,safe:2.5,hurt:0,hit:0,blow:0})
    shots.length = 0
    mission.phase = 'play'; mission.score = Math.max(0,mission.score-100)
    cast.reset(true); showScore()
  }
  function hitFoe(f,n,{crit=false,fire=false,push:shove=0,from=hero,quiet=false}={}){
    if(f.dead||f.rise>.6) return
    if(f.guard>0){ if(!quiet&&Math.random()<.5) write(f.x,f.z,t('geschützt','protected'),'#c9a0ff',15,f.size*2.1); return }
    f.life -= n; f.hurt = Math.max(f.hurt,f.boss?.3:quiet?.35:1)
    if(!quiet||Math.random()<.3) write(f.x,f.z,String(Math.max(1,Math.round(n))),crit?'#ffd84a':fire?'#ff9a4a':'#ffffff',crit?26:fire?15:18,1.5*f.size+.6)
    if(!quiet) motes.burst(f.x,f.size*.9,f.z,f.k.blood,crit?16:8,4)
    if(shove&&!f.boss){ const a = Math.atan2(f.x-from.x,f.z-from.z), s = shove/(f.kind==='brute'?3:1); f.vx += Math.sin(a)*s; f.vz += Math.cos(a)*s }
    if(power.legends.has('sudo')&&!f.boss&&f.life<f.most*.25) f.life = 0
    if(f.life<=0) kill(f)
  }
  function kill(f){
    f.dead = .001
    mission.kills++; mission.score += f.boss?600:f.elite?40:10
    motes.burst(f.x,f.size*.7,f.z,f.k.blood,f.boss?120:20,f.boss?10:5)
    sound.fall(Boolean(f.boss)||f.size>1.4)
    gain(f.k.xp*(f.boss?9:f.elite?2:1)*(1+.12*(mission.depth.level-1)))
    if(f.boss){ endBoss(f); return }
    // Whoever cuts a fork bomb gets two.
    if(f.kind==='fork'&&f.size>.72){ for(const s of [-1,1]){ const c = foe('fork',f.x+s*.5,f.z,{size:f.size*(f.splits?.7:.66),gone:0,rise:0,wait:.4,splits:f.splits,vx:s*5,vz:(Math.random()-.5)*4}); c.life = c.most = f.most*.42 } }
    const luck = Math.random()
    if(f.elite&&luck<.6) drop(f.x,f.z,1)
    else if(luck<.1) drop(f.x,f.z,0)
    else if(luck<.24) things.push({kind:'orb',x:f.x,z:f.z,age:0})
    else if(luck<.27) things.push({kind:'drink',x:f.x,z:f.z,age:0})
    showScore()
  }
  function gain(xp){
    hero.xp += xp
    while(hero.xp>=need(hero.level)){
      hero.xp -= need(hero.level); hero.level++
      power = powersOf(hero); hero.life = power.most; hero.mana = power.well
      const spell = Object.values(SPELLS).find(s=>s.level===hero.level)
      toast(t(`Stufe ${hero.level}`,`Level ${hero.level}`),AMBER,spell?t(`Neuer Zauber: ${say(spell.name)} (${spell.key})`,`New spell: ${say(spell.name)} (${spell.key})`):t('Mehr Leben, mehr Schaden','More life, more damage'))
      if(spell) radio(`${say(spell.name)}: ${say(spell.text)}`,7)
      motes.burst(hero.x,.4,hero.z,'#ffd27a',80,6,{drop:-4,life:1.2}); flare(hero.x,hero.z,'#ffc25a',13,3,1.2)
      omens.push({x:hero.x,z:hero.z,r:5,age:0,wait:.8,show:'wave',color:AMBER})
      sound.level()
      showSpells(); saveHero(hero)
    }
  }
  const touches = (w,x,z,room) => { const a = (x-w.x)*w.ux+(z-w.z)*w.uz, c = (x-w.x)*w.uz-(z-w.z)*w.ux; return Math.abs(a)<w.half+.2&&Math.abs(c)<room }

  const cost = s => Math.round(SPELLS[s].cost*(power.legends.has('token')?.75:1))
  function ready(name){
    const s = SPELLS[name]
    if(mission?.phase!=='play'||mission.paused||mission.scene||hero.cool[name]>0) return false
    if(hero.level<s.level){ toast(t(`${say(s.name)} ab Stufe ${s.level}`,`${say(s.name)} from level ${s.level}`),'#a9b0b8'); return false }
    if(hero.mana<cost(name)){ toast(t('Zu wenig Bandbreite','Not enough bandwidth'),TEAL); sound.oops(); return false }
    hero.mana -= cost(name); hero.cool[name] = s.rest; hero.cast = 1
    return true
  }
  const cast = {
    wall(){
      if(!ready('wall')) return
      const a = Math.atan2(mouse.wx-hero.x,mouse.wz-hero.z), far = clamp(Math.hypot(mouse.wx-hero.x,mouse.wz-hero.z),1.6,10), long = power.legends.has('deny')
      let x = hero.x+Math.sin(a)*far, z = hero.z+Math.cos(a)*far
      if(!dungeon.sees(hero.x,hero.z,x,z,.05)){ let q = far; while(q>1.2&&!dungeon.sees(hero.x,hero.z,x,z,.05)){ q -= .4; x = hero.x+Math.sin(a)*q; z = hero.z+Math.cos(a)*q } }
      hero.h = a
      if(walls.length>1) walls[0].life = Math.min(walls[0].life,.3)
      walls.push({x,z,ux:Math.cos(a),uz:-Math.sin(a),half:long?4.3:3.1,life:long?9:6.5,age:0})
      feel(.12); sound.wall()
    },
    slam(){
      if(!ready('slam')) return
      hero.hit = .3; hero.blow = .25
      blast(hero.x,hero.z,4.4,power.blow*2.6,{push:9})
      omens.push({x:hero.x,z:hero.z,r:5,age:0,wait:.45,show:'wave',color:'#ffcf7a'})
      for(let i=0;i<46;i++){ const a = i*.1366; motes.add(hero.x+Math.sin(a)*.8,.15,hero.z+Math.cos(a)*.8,'#8a7a68',{life:.8,size:.6,grow:1.6,a:.42,hot:0,vx:Math.sin(a)*8,vz:Math.cos(a)*8,vy:.5,drag:3}) }
      motes.burst(hero.x,.3,hero.z,'#ffb45a',40,9); flare(hero.x,hero.z,'#ffb45a',11,3.2,.4)
      feel(.7); sound.slam()
    },
    bolt(){
      const near = foes.filter(f=>!f.dead&&f.rise<.5&&Math.hypot(f.x-hero.x,f.z-hero.z)<12&&dungeon.sees(hero.x,hero.z,f.x,f.z,.05)).sort((a,b)=>Math.hypot(a.x-mouse.wx,a.z-mouse.wz)-Math.hypot(b.x-mouse.wx,b.z-mouse.wz))
      if(!near.length){ toast(t('Kein Hop in Sicht','No hop in sight'),'#a9b0b8'); return }
      if(!ready('bolt')) return
      let at = {x:hero.x,z:hero.z}, n = power.blow*1.9
      const hops = []
      for(let i=0;i<6;i++){
        const next = i?foes.filter(f=>!f.dead&&f.rise<.5&&!hops.includes(f)&&Math.hypot(f.x-at.x,f.z-at.z)<6).sort((a,b)=>Math.hypot(a.x-at.x,a.z-at.z)-Math.hypot(b.x-at.x,b.z-at.z))[0]:near[0]
        if(!next) break
        bolts.push({ax:at.x,az:at.z,bx:next.x,bz:next.z,ah:i?1:1.5,bh:.9*next.size,life:.34+i*.05,seed:Math.random()*99})
        hops.push(next); at = {x:next.x,z:next.z}
      }
      hops.forEach((f,i)=>{ hitFoe(f,n*(1-.1*i),{push:2}); f.stun = Math.max(f.stun,.35); write(f.x,f.z,`Hop ${i+1}`,'#a8ecff',13,f.size*1.5+1.1); flare(f.x,f.z,'#7fd8ff',6,2.4,.3) })
      hero.h = Math.atan2(near[0].x-hero.x,near[0].z-hero.z)
      feel(.2); sound.bolt()
    },
    reset(free){
      if(free!==true&&!ready('reset')) return
      for(const f of foes) if(!f.dead&&Math.hypot(f.x-hero.x,f.z-hero.z)<8){ f.stun = f.boss?1.2:3; hitFoe(f,power.blow*.5,{push:7}) }
      shots.length = 0
      omens.push({x:hero.x,z:hero.z,r:9,age:0,wait:.7,show:'wave',color:TEAL})
      motes.burst(hero.x,1,hero.z,'#8fe8ff',70,10,{drop:0,drag:2}); flare(hero.x,hero.z,'#7fe0ff',14,3,.7)
      feel(.3); sound.reset()
    },
    dash(){
      if(mission?.phase!=='play'||mission.paused||mission.scene||hero.cool.dash>0) return
      const [mx,mz] = steer(), a = mx||mz?Math.atan2(mx,mz):Math.atan2(mouse.wx-hero.x,mouse.wz-hero.z)
      hero.dx = Math.sin(a); hero.dz = Math.cos(a); hero.dash = .2; hero.h = a; hero.target = hero.goal = null
      hero.cool.dash = power.legends.has('path')?.9:1.8
      sound.dash()
    }
  }
  function blast(x,z,reach,n,more){ for(const f of [...foes]) if(!f.dead&&Math.hypot(f.x-x,f.z-z)<reach+f.k.wide*f.size) hitFoe(f,n*(.9+Math.random()*.2),more) }
  function drink(){
    if(mission?.phase!=='play'||hero.life>=power.most) return
    if(!hero.drinks){ toast(t('Kein Kaffee mehr','Out of coffee'),'#a9b0b8'); return }
    hero.drinks--; heal(power.most*.5); hero.mana = Math.min(power.well,hero.mana+30)
    motes.burst(hero.x,1,hero.z,'#ff7a6a',26,3,{drop:-3}); sound.drink()
  }
  const steer = () => [(keys.has('d')?1:0)-(keys.has('a')?1:0),(keys.has('s')?1:0)-(keys.has('w')?1:0)]

  function strike(){
    // One blow of the sword: everybody in front of the knight, and the one he means.
    const range = 2.35, aim = hero.target, crit = Math.random()*100<power.crit, n = power.blow*(hero.combo===2?1.6:1)*(crit?1.9:1)
    let met = false
    for(const f of [...foes]){
      if(f.dead||f.rise>.5) continue
      const d = Math.hypot(f.x-hero.x,f.z-hero.z)-f.k.wide*f.size, a = Math.abs(bend(Math.atan2(f.x-hero.x,f.z-hero.z)-hero.h))
      if(d<range&&(a<1.25||d<.3)){ hitFoe(f,n*(f===aim?1:.75)*(.9+Math.random()*.2),{crit,push:hero.combo===2?5:2}); met = true }
    }
    if(met){ sound.strike(crit||hero.combo===2); feel(crit?.3:.12); hero.mana = Math.min(power.well,hero.mana+4); if(power.regen) heal(power.regen) }
    if(aim&&services.includes(aim)&&Math.hypot(aim.x-hero.x,aim.z-hero.z)<range+.6){ sound.strike(true); hero.target = null; if(aim.good) falsePositive(aim); else expose(aim,'sword') }
    hero.combo = (hero.combo+1)%3
  }
  function moveHero(dt){
    for(const k of Object.keys(hero.cool)) hero.cool[k] = Math.max(0,hero.cool[k]-dt)
    hero.hurt = Math.max(0,hero.hurt-dt*4); hero.safe = Math.max(0,hero.safe-dt); hero.cast = Math.max(0,hero.cast-dt*3.2)
    if(mission.phase==='down'){ hero.fall = Math.min(1,hero.fall+dt*2.4); return }
    hero.mana = Math.min(power.well,hero.mana+dt*(5.5+power.well*.02))
    hero.calm = (hero.calm||0)+dt
    if(hero.life<power.most&&(state()?.mode==='done'||mission.rules.mends&&hero.calm>3)) heal(dt*power.most*.05)
    if(hero.target&&(hero.target.dead||!foes.includes(hero.target)&&!services.includes(hero.target)||hero.target.mode==='flee')) hero.target = null
    let [mx,mz] = steer(), walk = 0
    if(mx||mz){ hero.goal = null; if(!mouse.down) hero.target = null }
    // Holding the button walks along with the pointer.
    if(mouse.down&&!hero.target&&!mouse.shift&&hero.hit<=0&&!(mx||mz)) hero.goal = {x:mouse.wx,z:mouse.wz}
    // Who stands still strikes back at once.
    if(!hero.target&&!hero.goal&&!(mx||mz)&&!mouse.down&&hero.hit<=0){ hero.target = foes.filter(f=>!f.dead&&f.rise<.5&&Math.hypot(f.x-hero.x,f.z-hero.z)-f.k.wide*f.size<1.75).sort((a,b)=>Math.hypot(a.x-hero.x,a.z-hero.z)-Math.hypot(b.x-hero.x,b.z-hero.z))[0]||null; hero.auto = hero.target }
    // … but runs after nobody.
    if(hero.auto&&hero.auto===hero.target&&Math.hypot(hero.auto.x-hero.x,hero.auto.z-hero.z)-hero.auto.k.wide*hero.auto.size>2) hero.target = null
    let want = null
    if(mouse.down&&(mouse.shift||mx||mz)) want = Math.atan2(mouse.wx-hero.x,mouse.wz-hero.z)
    if(hero.target&&!(mx||mz)){
      const o = hero.target, d = Math.hypot(o.x-hero.x,o.z-hero.z)-(o.k?.wide??.4)*(o.size||1)
      if(d<1.75) want = Math.atan2(o.x-hero.x,o.z-hero.z)
      else{ const way = dungeon.towards(hero.x,hero.z,o.x,o.z,.5); mx = way.x; mz = way.z }
    }else if(hero.goal&&!(mx||mz)){
      const far = Math.hypot(hero.goal.x-hero.x,hero.goal.z-hero.z)
      if(far<.25) hero.goal = null
      else{ const way = dungeon.towards(hero.x,hero.z,hero.goal.x,hero.goal.z,.5); mx = way.x; mz = way.z }
    }
    const fast = 1+power.speed/100
    if(want!=null&&hero.hit<=0){ hero.hit = .001; hero.struck = false; hero.h = want; sound.swing() }
    if(hero.hit>0){
      hero.hit += dt*2.5*fast
      if(!hero.struck&&hero.hit>.48){ hero.struck = true; strike(); if(!mouse.down) hero.target = hero.target&&foes.includes(hero.target)?hero.target:null }
      if(hero.hit>=.92) hero.hit = 0
      walk = mx||mz?.35:0
    }else if(mx||mz) walk = 1
    if(hero.dash>0){
      hero.dash -= dt
      const p = dungeon.push(hero.x+hero.dx*24*dt,hero.z+hero.dz*24*dt,.45); hero.x = p.x; hero.z = p.z
      motes.add(hero.x,.9,hero.z,'#6fe4ff',{life:.35,size:.5,a:.5}); hero.stride = 1
    }else{
      const l = Math.hypot(mx,mz)||1, speed = 6.1*walk
      const p = dungeon.push(hero.x+mx/l*speed*dt,hero.z+mz/l*speed*dt,.45)
      // Who stands still against a wall gives up the goal.
      if(hero.goal&&Math.hypot(p.x-hero.x,p.z-hero.z)<speed*dt*.15&&walk===1){ hero.stuck = (hero.stuck||0)+dt; if(hero.stuck>.5) hero.goal = null }else hero.stuck = 0
      hero.x = p.x; hero.z = p.z
      if(walk&&hero.hit<=0) hero.h += bend(Math.atan2(mx,mz)-hero.h)*Math.min(1,dt*13)
      hero.stride = ease(hero.stride,walk,12,dt); hero.phase += dt*(walk?10.5:0)
    }
    // A step over the threshold opens the next room.
    const i = dungeon.roomAt(hero.x,hero.z), r = mission.rooms[i]
    if(r&&r.mode==='idle'&&i===mission.at+1&&state().mode==='done'){ const room = roomOf(i); if(hero.x>room.x0+1.4&&hero.x<room.x1-.4&&hero.z>room.z0+1.4&&hero.z<room.z1-.4) openRoom(i) }
  }
  function moveFoes(dt){
    // Not everybody strikes at the same time.
    let strikers = foes.filter(f=>!f.dead&&f.hit>0&&!f.struck).length
    const may = f => { if(f.boss||strikers<mission.rules.strikers){ strikers++; return true } f.wait = .25+Math.random()*.3; return false }
    for(const f of [...foes]){
      f.hurt = Math.max(0,f.hurt-dt*4.5); f.cast = Math.max(0,f.cast-dt*2.4)
      if(f.dead){ f.dead += dt; f.fall = Math.min(1,f.dead*3); f.gone = clamp((f.dead-.45)*1.1,0,1); if(f.dead>1.5) foes.splice(foes.indexOf(f),1); continue }
      if(f.rise>0){ f.rise = Math.max(0,f.rise-dt*1.5); f.gone = f.rise; if(Math.random()<dt*20) motes.add(f.x+(Math.random()-.5),.1,f.z+(Math.random()-.5),'#ff4a2a',{life:.7,size:.16,a:1.4,vy:2}); continue }
      for(const w of walls) if(touches(w,f.x,f.z,.55+f.k.wide*f.size*.6)){ f.burn = Math.max(f.burn,1.3); if(f.boss) f.burn = Math.max(f.burn,.5) }
      if(f.burn>0){
        f.burn -= dt; f.tick = (f.tick||0)+dt
        if(Math.random()<dt*16) motes.add(f.x+(Math.random()-.5)*.7,Math.random()*1.4*f.size,f.z,look.flame[0],{life:.45,size:.3,a:1.1,vy:1.8})
        if(f.tick>.32){ f.tick = 0; hitFoe(f,power.blow*.42*(1+power.fire/100),{fire:true,quiet:true}); if(f.dead) continue }
      }
      const slow = Math.exp(-6*dt)
      if(Math.abs(f.vx)+Math.abs(f.vz)>.05){ const p = dungeon.push(f.x+f.vx*dt,f.z+f.vz*dt,f.k.wide*Math.min(1.4,f.size)); f.x = p.x; f.z = p.z; f.vx *= slow; f.vz *= slow }
      if(f.stun>0){ f.stun -= dt; f.stride = ease(f.stride,0,8,dt); if(Math.random()<dt*6) motes.add(f.x,f.size*1.9,f.z,'#8fe8ff',{life:.4,size:.14,a:1.2}); continue }
      const dx = hero.x-f.x, dz = hero.z-f.z, far = Math.hypot(dx,dz), to = Math.atan2(dx,dz), reach = f.k.reach*(f.kind==='imp'?1:Math.max(1,f.size*.85))+f.k.wide*(f.size-1)
      f.wait -= dt
      if(f.hit>0){
        f.hit += dt/(f.kind==='brute'||f.boss?1.05:.62)
        if(!f.struck&&f.hit>.5){ f.struck = true; land(f,far,reach) }
        if(f.hit>=1) f.hit = 0
        f.stride = ease(f.stride,0,9,dt)
        continue
      }
      if(f.boss&&bossMove(f,dt,far,to)) continue
      const sees = far<16&&(far<reach?dungeon.sees(f.x,f.z,hero.x,hero.z,.05):true)
      let walk = mission.phase==='play'?1:0, hx = hero.x, hz = hero.z
      if(f.kind==='imp'&&sees&&far<reach&&dungeon.sees(f.x,f.z,hero.x,hero.z,.1)){
        // Somebody with a staff keeps away.
        walk = far<5?-1:0
        if(f.wait<=0&&may(f)){ f.hit = .001; f.struck = false; f.wait = f.k.rest*(.8+Math.random()*.5); f.cast = 1 }
      }else if(far<reach*.86){ walk = 0; if(f.wait<=0&&mission.phase==='play'&&may(f)){ f.hit = .001; f.struck = false; f.wait = f.k.rest*(.8+Math.random()*.4); if(f.kind==='brute') omens.push({x:f.x+Math.sin(to)*1.7*f.size,z:f.z+Math.cos(to)*1.7*f.size,r:2*f.size,age:0,wait:.55,show:'mark',color:'#ff3a2a'}) } }
      if(walk){
        const way = dungeon.towards(f.x,f.z,hx,hz,Math.min(.8,f.k.wide*f.size)), wobble = f.kind==='bug'?Math.sin(glow.time.value*5+f.seed*7)*.5:0
        let vx = way.x*walk+way.z*wobble, vz = way.z*walk-way.x*wobble
        for(const o of foes) if(o!==f&&!o.dead){ const ox = f.x-o.x, oz = f.z-o.z, d = Math.hypot(ox,oz), room = (f.k.wide*f.size+o.k.wide*o.size)*1.05; if(d<room&&d>.01){ vx += ox/d*(room-d)*2.6; vz += oz/d*(room-d)*2.6 } }
        const speed = f.k.speed*(f.boss?.95:1)*(walk<0?.7:1)*(f.burn>0?.8:1), p = dungeon.push(f.x+vx*speed*dt,f.z+vz*speed*dt,f.k.wide*Math.min(1.5,f.size))
        f.x = p.x; f.z = p.z
      }
      f.stride = ease(f.stride,Math.abs(walk),8,dt); f.phase += dt*f.k.speed*(f.kind==='bug'?5:2.9)*Math.abs(walk)/Math.sqrt(f.size)
      f.h += bend((walk<0?to:walk?Math.atan2(hx-f.x,hz-f.z):to)-f.h)*Math.min(1,dt*7)
    }
  }
  /** The middle of a blow. */
  function land(f,far,reach){
    if(f.kind==='imp'){ shoot(f.x,f.z,Math.atan2(hero.x-f.x,hero.z-f.z),9.5,f.harm,'#e05aff'); return }
    if(far<reach*1.12&&Math.abs(bend(Math.atan2(hero.x-f.x,hero.z-f.z)-f.h))<1.3) hurtHero(f.harm*(.85+Math.random()*.3),f)
    if(f.kind==='brute'||f.size>1.5){ feel(.3); motes.burst(f.x+Math.sin(f.h)*1.7*f.size,.2,f.z+Math.cos(f.h)*1.7*f.size,'#9aa4b4',18,5); sound.slam() }
  }
  function shoot(x,z,a,speed,harm,color){ shots.push({x:x+Math.sin(a)*.6,z:z+Math.cos(a)*.6,vx:Math.sin(a)*speed,vz:Math.cos(a)*speed,harm,color,age:0}); if(shots.length<24) sound.shot() }
  function moveShots(dt){
    for(const s of [...shots]){
      s.age += dt; s.x += s.vx*dt; s.z += s.vz*dt
      const end = () => { shots.splice(shots.indexOf(s),1); motes.burst(s.x,1.1,s.z,s.color,12,4) }
      motes.add(s.x,1.1,s.z,s.color,{life:.3,size:.42,a:.9,vy:.4}); motes.add(s.x,1.1,s.z,'#ffffff',{life:.1,size:.3,a:1.3})
      if(Math.hypot(s.x-hero.x,s.z-hero.z)<.62&&mission.phase==='play'&&hero.dash<=0){ hurtHero(s.harm); end() }
      // The wall of fire stops what comes flying.
      else if(s.age>4||dungeon.distance(s.x,s.z)<.05||walls.some(w=>touches(w,s.x,s.z,.35))) end()
    }
  }
  function moveOmens(dt){
    for(const o of [...omens]){
      o.age += dt
      if(o.age<o.wait) continue
      omens.splice(omens.indexOf(o),1)
      if(!o.harm) continue
      if(Math.hypot(hero.x-o.x,hero.z-o.z)<o.r+.2) hurtHero(o.harm)
      motes.burst(o.x,.3,o.z,o.color,46,9); flare(o.x,o.z,o.color,9,3,.45); feel(.45); sound.slam()
      omens.push({x:o.x,z:o.z,r:o.r*1.25,age:0,wait:.35,show:'wave',color:o.color})
    }
  }

  /* Whoever waits at the end of a floor */

  function callBoss(room){
    const b = mission.depth.boss
    const f = foe(b.kind,room.altar.x+(b.guard?0:0),room.altar.z+4,{size:b.size,boss:b,life:1,wait:2,glint:[...(b.tint||[1,.45,.95,0])],splits:b.splits,next:0,tried:0,h:0})
    f.life = f.most = b.life*(1+.5*(mission.tier-1))/(1+.5*(mission.depth.level-1)); f.harm *= b.kind==='brute'?.8:1.25; f.marks = b.guard?[.66,.33]:[]
    mission.boss = f
    sound.roar(); feel(.8); glow.flash.value = .7
    Object.assign(hero,{target:null,goal:null,hit:0}); mouse.down = false
    f.h = Math.atan2(hero.x-f.x,hero.z-f.z); f.rise = 0; f.gone = 0
    mission.scene = {age:0,all:3.4,foe:f}
    part('#cryptScene b').textContent = say(b.name); part('#cryptScene span').textContent = say(b.say); hud.classList.add('cine')
    hud.querySelector('#cryptBoss b').textContent = say(b.name)
    $('cryptBoss').hidden = false
  }
  function endScene(){ if(mission?.scene){ mission.scene = null; hud.classList.remove('cine') } }
  function bossMove(f,dt,far,to){
    if(f.charge>0){
      f.charge -= dt
      const p = dungeon.push(f.x+Math.sin(f.h)*14*dt,f.z+Math.cos(f.h)*14*dt,f.k.wide*1.3); f.x = p.x; f.z = p.z; f.stride = 1; f.phase += dt*16
      motes.add(f.x,.3,f.z,look.flame[0],{life:.6,size:.7,a:.7,vy:.6})
      if(far<1.5*f.size&&!f.rammed){ f.rammed = true; hurtHero(f.harm*1.2) }
      return true
    }
    if(f.plan){
      f.plan.t -= dt; f.stride = ease(f.stride,0,8,dt); f.h += bend(to-f.h)*Math.min(1,dt*4); f.cast = Math.max(f.cast,.6)
      if(f.plan.t<=0){ const plan = f.plan; f.plan = null; plan.run() }
      return true
    }
    // At two thirds and at one third the last one hides behind his privileges.
    if(f.marks.length&&f.life<f.most*f.marks[0]){
      f.marks.shift(); f.guard = 2
      const room = roomOf(mission.at), codex = state().codex, list = procession(codex,30)
      state().queue = list.sort((a,b)=>0).slice(0,30); state().next = .4
      toast(t('Root-Rechte','Root privileges'),'#c9a0ff',t('Er ist unverwundbar','He is invulnerable')); radio(say(TALK.guard),9); sound.alarm()
    }
    f.next -= dt
    if(f.next>0||mission.phase!=='play') return false
    const moves = f.boss.moves, move = moves[f.tried++%moves.length], angry = f.life<f.most*.4
    f.next = (angry?2.6:3.8)+Math.random()
    if(move==='slam'){
      const n = angry?5:3
      for(let i=0;i<n;i++){ const a = Math.random()*6.28, r = i?1.5+Math.random()*4.5:0; omens.push({x:hero.x+Math.sin(a)*r,z:hero.z+Math.cos(a)*r,r:2.3,age:0,wait:1+i*.16,show:'mark',color:look.flame[0],harm:f.harm}) }
      f.plan = {t:.7,run(){}}
    }else if(move==='ring') f.plan = {t:.65,run(){ const n = angry?20:14; for(let i=0;i<n;i++) shoot(f.x,f.z,i/n*6.283,6.4,f.harm*.6,look.flame[0]); sound.roar(); feel(.3) }}
    else if(move==='charge') f.plan = {t:.6,run(){ f.h = Math.atan2(hero.x-f.x,hero.z-f.z); f.charge = .75; f.rammed = false; sound.roar() }}
    else if(move==='summon'&&foes.filter(o=>!o.dead).length<12) f.plan = {t:.8,run(){ for(let i=0;i<(f.boss.calls==='daemon'?2:4);i++){ const p = place(roomOf(mission.at),4); foe(f.boss.calls,p.x,p.z) } sound.alarm() }}
    return Boolean(f.plan)
  }
  function endBoss(f){
    if(f.splits&&f.size>1.2){
      // The fork bomb goes on in two halves.
      for(const s of [-1,1]) foe('fork',f.x+s*1.2,f.z,{size:f.size*.62,gone:0,rise:0,wait:.5,splits:0,elite:true,vx:s*7}).life *= 2.4
      for(const o of foes) o.most = Math.max(o.most,o.life)
    }
    mission.boss = null; mission.bossed = true
    $('cryptBoss').hidden = true
    for(const o of foes) if(!o.dead&&o!==f&&!f.splits) hitFoe(o,9999,{quiet:true})
    services.length = 0; shots.length = 0; omens.length = 0; state().queue = []
    for(let i=0;i<3;i++) drop(f.x+Math.cos(i*2.1)*1.6,f.z+Math.sin(i*2.1)*1.6,i?2:1,20)
    flare(f.x,f.z,look.flame[1],18,5,1.6); glow.flash.value = 1.2; feel(1.2)
    state().mode = 'boss-down'; state().clock = 0
  }

  /* Things on the ground */

  function drop(x,z,least=0,luck=0){
    const owned = [...Object.values(hero.gear),...hero.bag].map(i=>i?.legend).filter(Boolean), item = forge(mission.depth.level+Math.floor(hero.level/2),{least,luck:luck+mission.at,owned}), p = dungeon.push(x+(Math.random()-.5)*1.4,z+(Math.random()-.5)*1.4,.5)
    things.push({kind:'item',item,x:p.x,z:p.z,age:0})
    sound.drop(item.rarity)
  }
  function moveThings(dt){
    for(const o of [...things]){
      o.age += dt
      const far = Math.hypot(o.x-hero.x,o.z-hero.z), small = o.kind==='orb'||o.kind==='drink'
      if(o.kind==='orb'&&far<3.4&&hero.life<power.most&&o.age>.4){ o.x += (hero.x-o.x)*dt*5; o.z += (hero.z-o.z)*dt*5 }
      if(far>(small?.9:1.25)||o.age<.45||mission.phase!=='play') continue
      if(o.kind==='orb'){ if(hero.life>=power.most&&hero.mana>=power.well) continue; heal(power.most*.16); hero.mana = Math.min(power.well,hero.mana+12); motes.burst(hero.x,1,hero.z,'#ff6a5a',12,3,{drop:-2}); sound.drink() }
      else if(o.kind==='drink'){ if(hero.drinks>=DRINKS+2) continue; hero.drinks++; write(hero.x,hero.z,t('+1 Kaffee','+1 coffee'),'#e8c49a',16); sound.pick(0) }
      else if(o.kind==='scroll'){ for(const l of mission.rooms[o.room].codex.lines) l.known = true; showCodex(); radio(say(TALK.scroll),5); mission.score += 50; sound.pick(2); motes.burst(o.x,.6,o.z,'#ffe2a0',40,4,{drop:-2}) }
      else take(o.item)
      things.splice(things.indexOf(o),1)
    }
  }
  function take(item){
    hero.bag.unshift(item); mission.loot.push(item)
    const now = hero.gear[item.slot], better = !now||item.worth>now.worth
    write(hero.x,hero.z,say(item.name),RARITY[item.rarity],17,2.5)
    sound.pick(item.rarity)
    if(better&&(!hero.offer||hero.offer.slot!==item.slot||item.worth>hero.offer.worth)) offer(item)
    while(hero.bag.length>BAG){
      // A full bag: the least of all things becomes experience.
      const least = [...hero.bag].sort((a,b)=>a.worth-b.worth)[0]
      hero.bag.splice(hero.bag.indexOf(least),1); gain(4+least.level*2)
    }
    saveHero(hero)
    if(!$('cryptBag').hidden) fillBag()
  }
  function offer(item){ hero.offer = item; showOffer(); if(item&&!mission.told.has('better')){ mission.told.add('better'); radio(say(TALK.better),5) } }
  function wear(item){
    const i = hero.bag.indexOf(item)
    if(i<0) return
    hero.bag.splice(i,1)
    const old = hero.gear[item.slot]
    if(old) hero.bag.unshift(old)
    hero.gear[item.slot] = item
    const share = hero.life/power.most
    power = powersOf(hero); hero.life = Math.max(1,share*power.most); hero.mana = Math.min(hero.mana,power.well)
    if(hero.offer?.slot===item.slot) offer(null)
    hero.glint = [...new T.Color(RARITY[hero.gear.weapon?.rarity??0]).toArray(),0]
    if(!hero.gear.weapon||hero.gear.weapon.rarity<1) hero.glint = [.45,.95,1,0]
    sound.drop(0); saveHero(hero)
    if(!$('cryptBag').hidden) fillBag()
  }
  if(hero.gear.weapon?.rarity>0) hero.glint = [...new T.Color(RARITY[hero.gear.weapon.rarity]).toArray(),0]

  /* One step */

  function step(dt){
    if(!mission){ return }
    mission.clock += dt
    if(mission.phase==='intro'){ if(mission.clock>4.2) begin(); return }
    if(mission.phase==='over') return
    if(mission.scene){
      // Whoever waits at the end of a floor gets an entrance. Nobody moves until it is over.
      const s = mission.scene
      s.age += dt; s.foe.cast = Math.max(s.foe.cast,smooth(s.age)*.8); hero.stride = ease(hero.stride,0,8,dt)
      for(const g of dungeon.gates) g.open = clamp(g.open+(g.wanted?dt*1.4:-dt*3),0,1)
      if(s.age>=s.all) endScene()
      return
    }
    mission.elapsed += dt
    if(mission.phase==='down'&&mission.clock>2.1) riseAgain()
    if(!mission||mission.phase==='over') return
    const r = state(), room = roomOf(mission.at)
    r.clock += dt
    moveHero(dt); moveFoes(dt); moveServices(dt); moveShots(dt); moveOmens(dt); moveThings(dt)
    for(const w of [...walls]){ w.age += dt; w.life -= dt; if(w.life<=0) walls.splice(walls.indexOf(w),1) }
    if(r.mode==='fight'){
      for(const wave of [...r.waves]) if(r.clock>wave.at){
        r.waves.splice(r.waves.indexOf(wave),1)
        for(const kind of wave.list){ const p = place(room,5.5); foe(kind,p.x,p.z,{wait:.6+Math.random()*1.4}) }
        sound.alarm()
      }
      // The next wave does not wait when the last one is beaten.
      if(r.waves.length&&r.clock>(mission.at?4:10)&&!foes.some(f=>!f.dead)) r.waves[0].at = Math.min(r.waves[0].at,r.clock+.6)
      if(r.queue.length&&(r.next -= dt)<=0&&services.length<(room.last?3:3)&&(!room.last||mission.boss?.guard>0)){ sendService(room,r.queue.shift()); r.next = room.last?2.4:Math.max(3.4,5.6-mission.at*.4)
        if(mission.at===0&&mission.right+mission.wrong>=1&&!mission.told.has('wall')){ mission.told.add('wall'); radio(say(TALK.wall),9) } }
      if(!room.last&&!r.waves.length&&!r.queue.length&&!services.length&&!foes.some(f=>!f.dead)) closeRoom()
    }else if(r.mode==='boss-down'&&r.clock>2.6&&!foes.some(f=>!f.dead)&&!things.some(o=>o.kind==='item'&&r.clock<9)) finish('won')
    for(const g of dungeon.gates) g.open = clamp(g.open+(g.wanted?dt*1.4:-dt*3),0,1)
  }

  /* What can be seen */

  const ahead = new T.Vector3()
  function animate(dt,real){
    glow.time.value += real
    const time = glow.time.value, still = reduce.matches
    if(!mission){
      // Behind the page with the floors the camera wanders around the first altar.
      const room = roomOf(0); view.x = ease(view.x,room.x+Math.sin(time*.1)*4,1,real); view.z = ease(view.z,room.z+Math.cos(time*.13)*2.5,1,real)
      hero.x = room.x; hero.z = room.z+1; hero.h = .5+Math.sin(time*.3)*.3; hero.stride = 0; hero.fall = hero.gone = hero.hurt = hero.hit = hero.cast = 0
    }else{ view.x = ease(view.x,hero.x+Math.sin(hero.h)*.9,5,real); view.z = ease(view.z,hero.z+Math.cos(hero.h)*.7-.4,5,real) }
    const intro = mission?.phase==='intro'?1-smooth(mission.clock/3.8):0, far = (view.far+intro*16)*view.zoom*(height>width?1.35:1), a = .9-intro*.24
    view.shake = ease(view.shake,0,7,real)
    const jolt = still?0:view.shake*.2, sx = Math.sin(time*57)*jolt, sz = Math.cos(time*49)*jolt
    lens.position.set(view.x+sx,Math.sin(a)*far+.8,view.z+Math.cos(a)*far+sz); lens.lookAt(view.x+sx,.8,view.z+sz)
    const show = mission?.scene, k = show?smooth(show.age/.9)*smooth((show.all-show.age)/.7):0
    if(k>0){
      // From above down to the floor, right in front of the boss
      const f = show.foe, q = Math.atan2(hero.x-f.x,hero.z-f.z)+.38-show.age*.07, r = 3.2+f.size*2.5, high = f.size*({brute:1.45,daemon:1.45,zombie:1.15,fork:.8}[f.kind]||1)
      const level = lens.quaternion.clone(), x = f.x+Math.sin(q)*r, z = f.z+Math.cos(q)*r
      lens.position.lerp(spot.set(x,.9,z),k); lens.lookAt(f.x-Math.cos(q)*f.size*.55,high,f.z+Math.sin(q)*f.size*.55); lens.quaternion.slerpQuaternions(level,lens.quaternion.clone(),k)
    }
    if(lens.fov!==30+14*k){ lens.fov = 30+14*k; lens.updateProjectionMatrix() }
    lens.updateMatrixWorld()
    glow.hero.value.set(hero.x,0,hero.z)
    glow.flash.value = ease(glow.flash.value,0,5,real)
    const low = mission&&hero.life<power.most*.3?.32+.12*Math.sin(time*5):0
    grade.uniforms.pain.value = ease(grade.uniforms.pain.value,low,3.4,real)
    grade.uniforms.grey.value = ease(grade.uniforms.grey.value,mission?.phase==='down'||mission?.reason==='lost'?.85:0,3,real)

    /* Fire */
    flames.begin(); circles.begin(); beings.begin()
    for(const [x,z] of dungeon.fires) if(Math.hypot(x-view.x,z-view.z)<26) flames.add(x,1.16,z,1,.92+.08*Math.sin(time*9+x))
    for(const g of dungeon.gates) if(g.open<.98&&Math.hypot(g.x-view.x,g.z-view.z)<26) for(let i=-5;i<=5;i++) flames.add(g.x+(g.dx?0:i*.46),0,g.z+(g.dx?i*.46:0),2.1,(1-g.open)*.68)
    for(const w of walls){ const s = smooth(w.age*4)*smooth(w.life*2), n = Math.round(w.half*3.2); for(let i=-n;i<=n;i++){ const q = i/n*w.half, x = w.x+w.ux*q, z = w.z+w.uz*q; if(dungeon.distance(x,z)>.1) flames.add(x,0,z,1.6,s*(.56+.07*Math.sin(i*2+time*8)),services.some(o=>o.good&&Math.hypot(o.x-x,o.z-z)<1.1)?1:0) } if(Math.random()<real*30) motes.add(w.x+w.ux*(Math.random()*2-1)*w.half,.4,w.z+w.uz*(Math.random()*2-1)*w.half,look.flame[0],{life:1.1,size:.1,a:1.8,vy:2.6,vx:(Math.random()-.5)}) }

    /* Circles */
    dungeon.rooms.forEach((r,i)=>{
      if(Math.hypot(r.x-view.x,r.z-view.z)>32) return
      const live = mission?.at===i&&state().mode==='fight'
      circles.add(r.altar.x,r.altar.z,2.7,mission?.rooms[i].mode==='done'?'#5cff9a':'#59d8ff',live?1.05:.5)
      if(r.well) circles.add(r.well.x,r.well.z,1.5,'#ff3a5a',live?1.3:.35,2)
    })
    for(const o of omens) if(o.show==='wave') circles.add(o.x,o.z,o.r*smooth(o.age/o.wait*.8+.12),o.color,(1-o.age/o.wait)*1.5,1)
    else{ circles.add(o.x,o.z,o.r,o.color,1.1,3); circles.add(o.x,o.z,o.r*clamp(o.age/o.wait,0,1),o.color,.85,1) }
    const over = mouse.over
    if(over&&mission) circles.add(over.x,over.z,(over.k?.wide??.45)*(over.size||1)+.35,over.k?RED:'#ffe2a0',1,3)
    if(hero.goal&&mission?.phase==='play'&&!mouse.down) circles.add(hero.goal.x,hero.goal.z,.35+.08*Math.sin(time*7),'#e8d8b0',.7,3)
    if(mission?.boss?.guard>0) circles.add(mission.boss.x,mission.boss.z,mission.boss.size*1.3,'#b070ff',1.6,0)

    /* Figures */
    hero.size = 1
    beings.put('hero',hero,.55)
    for(const f of foes) beings.put(f.kind,f,f.k.wide)
    for(const s of services) beings.put('pilgrim',s,.5)
    for(const o of things){
      const tone = o.kind==='item'?RARITY[o.item.rarity]:o.kind==='orb'?'#ff4a3a':o.kind==='drink'?'#e0a060':'#ffe2a0', rare = o.kind==='item'?o.item.rarity:o.kind==='scroll'?2:0
      circles.add(o.x,o.z,o.kind==='item'||o.kind==='scroll'?.5:.3,tone,.9,3)
      motes.add(o.x,.35+Math.abs(Math.sin(time*2+o.x))*.14,o.z,tone,{life:.07,size:o.kind==='orb'?.62:.42,a:1.1}); motes.add(o.x,.4,o.z,'#ffffff',{life:.06,size:.16,a:1.2})
      // A pillar of light stands above the rare ones.
      if(rare>1) for(let k=0;k<5;k++) motes.add(o.x,.3+k*.7+Math.random()*.5,o.z,tone,{life:.08,size:.34-k*.03,a:.7-k*.1})
    }
    flames.done(); circles.done(); beings.done()
    for(const b of [...bolts]){
      b.life -= real
      if(b.life<=0){ bolts.splice(bolts.indexOf(b),1); continue }
      const n = 16
      for(let i=0;i<=n;i++){ const q = i/n, w = Math.sin(q*Math.PI)*.5, k = Math.floor(time*30); motes.add(b.ax+(b.bx-b.ax)*q+Math.sin(i*7.3+b.seed+k)*w,b.ah+(b.bh-b.ah)*q+Math.sin(i*5.1+b.seed*2+k)*w*.6,b.az+(b.bz-b.az)*q+Math.cos(i*6.7+b.seed+k)*w,i%2?'#ffffff':'#6fd8ff',{life:.07,size:.3,a:1.5}) }
    }
    // Embers in the air
    if(Math.random()<real*9) motes.add(view.x+(Math.random()-.5)*26,.2,view.z+(Math.random()-.5)*16,look.flame[0],{life:3.5,size:.07,a:1.3,vy:.7,vx:(Math.random()-.5)*.6})
    motes.move(real)

    /* Lights of spells */
    let n = 0
    const light = (x,y,z,r,g,b,reach) => { if(n>=SPOTS) return; glow.spots.value[n].set(x,y,z,reach); glow.spotTones.value[n].setRGB(r,g,b); n++ }
    const warm = ahead.set(...look.light.fire), show_ = mission?.scene?.foe
    if(show_){ const q = Math.atan2(hero.x-show_.x,hero.z-show_.z)-.5, r = 2.2+show_.size; light(show_.x+Math.sin(q)*r,show_.size*1.1,show_.z+Math.cos(q)*r,2.3,1.9,1.6,4+show_.size*3) }
    for(const w of walls){ const s = smooth(w.age*4)*smooth(w.life*2)*(.82+.1*Math.sin(time*13)); light(w.x,1.1,w.z,warm.x*s,warm.y*s*.8,warm.z*s*.8,w.half+5) }
    for(const f of [...flares].reverse()){ f.life -= real; if(f.life<=0){ flares.splice(flares.indexOf(f),1); continue } const q = f.life/f.all; light(f.x,f.y,f.z,f.r*q,f.g*q,f.b*q,f.reach) }
    for(const g of dungeon.gates) if(g.open<.9&&Math.hypot(g.x-hero.x,g.z-hero.z)<16){ const s = (1-g.open)*.9; light(g.x,1.3,g.z,warm.x*s,warm.y*s,warm.z*s,9) }
    for(const s of shots.slice(0,3)) light(s.x,1.1,s.z,1.5,.5,1.4,4.5)
    while(n<SPOTS) light(0,-99,0,0,0,0,1)

    for(const w of [...words]){ w.age += real; if(w.age>1.25) words.splice(words.indexOf(w),1) }
    if(radioTime>0&&(radioTime -= real)<=0) radio('')
    dash()
  }

  /* Names, numbers and ports lie as crisp text over the picture */

  const spot = new T.Vector3()
  function onScreen(x,y,z){ spot.set(x,y,z).project(lens); return [(spot.x*.5+.5)*width,(.5-spot.y*.5)*height] }
  const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace', slim = '"Sofia Sans Condensed","Sofia Sans",sans-serif'
  function tag(x,y,text,{ink='#f4ecdc',back='#0b0908e0',edge='#6a5a42',size=15,font=mono,weight=700}={}){
    pen.font = `${weight} ${size}px ${font}`
    const w = pen.measureText(text).width+14, h = size+9
    pen.fillStyle = back; pen.fillRect(x-w/2,y-h/2,w,h)
    pen.strokeStyle = edge; pen.lineWidth = 1.4; pen.strokeRect(x-w/2,y-h/2,w,h)
    pen.fillStyle = ink; pen.fillText(text,x,y+1)
  }
  function drawMarks(){
    pen.setTransform(fine,0,0,fine,0,0)
    pen.clearRect(0,0,width,height)
    if(!mission||mission.phase==='intro'||mission.scene) return
    pen.textAlign = 'center'; pen.textBaseline = 'middle'
    for(const o of things) if(o.kind==='item'||o.kind==='scroll'){ const [x,y] = onScreen(o.x,1,o.z); tag(x,y,o.kind==='scroll'?t('Regelrolle','Rule scroll'):say(o.item.name),{ink:o.kind==='scroll'?'#ffe2a0':RARITY[o.item.rarity],size:13.5,font:slim,edge:'#00000000'}) }
    for(const f of foes){
      if(f.dead||f.boss||f.rise>.5||f.life>=f.most&&f!==mouse.over) continue
      const [x,y] = onScreen(f.x,f.size*({brute:2.9,daemon:2.7,bug:1,imp:1.8,fork:1.9}[f.kind]||2),f.z), w = f.elite||f.kind==='brute'?54:36
      pen.fillStyle = '#0a0807d0'; pen.fillRect(x-w/2-1,y-3,w+2,6); pen.fillStyle = f.elite?'#ffb02e':'#d8352a'; pen.fillRect(x-w/2,y-2,w*clamp(f.life/f.most,0,1),4)
      if(f===mouse.over) tag(x,y-16,say(f.k.name),{size:13,font:slim,edge:'#00000000',ink:f.elite?'#ffc85a':'#e8dccb'})
    }
    for(const s of services){
      if(s.gone>.6) continue
      const [x,y] = onScreen(s.x,2.45,s.z), over = s===mouse.over, flee = s.mode==='flee'
      tag(x,y,s.channel,{size:over?20:18,ink:flee?'#ffcf8a':'#fff6e4',edge:flee?AMBER:over?'#ffe2a0':'#a98d5c',back:over?'#1d150cf2':'#0b0908e6'})
    }
    for(const w of words){
      const q = w.age/1.25, [x,y] = onScreen(w.x+w.off,w.y+q*1.1,w.z)
      pen.globalAlpha = Math.min(1,(1-q)*2.2)
      const size = w.size*(1+.5*Math.max(0,1-w.age*7))
      pen.font = `italic 900 ${size}px ${slim}`; pen.lineWidth = 4; pen.strokeStyle = '#0a0605d0'; pen.lineJoin = 'round'
      pen.strokeText(w.text,x,y); pen.fillStyle = w.color; pen.fillText(w.text,x,y)
    }
    pen.globalAlpha = 1
  }

  /* Display */

  const orb = (id,name) => `<div class="crypt-orb" id="${id}" role="img"><span><i></i></span><b></b><small>${name}</small></div>`
  hud.innerHTML = `
    <div id="cryptCodex"><span class="crypt-room"></span><strong></strong><ul></ul><small></small></div>
    <div id="cryptScore"><b></b><span></span></div>
    <div id="cryptMap"><canvas width="300" height="300" aria-hidden="true"></canvas></div>
    <div id="cryptBoss" hidden><b></b><span><i></i></span></div>
    <div id="cryptRadio" aria-live="polite"><svg viewBox="0 0 32 32" aria-hidden="true"><rect x="5" y="12" width="22" height="17" rx="4" fill="#c25a41"/><path d="M5 21h22M12 25v4M20 25v4" stroke="#8f3627"/><path d="M4 13a12 9 0 0 1 24 0z" fill="#ffbb58"/><circle cx="12" cy="17" r="2.4" fill="#fff"/><circle cx="20" cy="17" r="2.4" fill="#fff"/><circle cx="12.5" cy="17.3" r="1.1"/><circle cx="19.5" cy="17.3" r="1.1"/></svg><p></p></div>
    <div id="cryptToast" aria-live="polite"><b></b><span></span></div>
    <button id="cryptOffer" hidden></button>
    <div id="cryptBar">${orb('cryptLife',t('Leben','Life'))}<div class="crypt-deck"><div id="cryptXp"><span></span></div><div id="cryptSpells"></div></div>${orb('cryptMana',t('Bandbreite','Bandwidth'))}</div>
    <div id="cryptBag" role="dialog" aria-modal="false" hidden></div>
    <div id="cryptScene"><b></b><span></span></div>
    <div id="cryptTitle" hidden><p></p><h2></h2><small></small></div>
    <div id="cryptPanel" role="dialog" aria-modal="true" hidden><div></div><p></p></div>`
  const part = selector => hud.querySelector(selector)
  function line(parent,tag_,text,name){ const node = document.createElement(tag_); if(name) node.className = name; node.textContent = text; parent.append(node); return node }
  const chooser = createChooser({host:hud,t,levels:DEPTHS,progress,pictures:'levels',run:startMission,closed(){ document.body.classList.remove('choosing'); $('scene').focus({preventScroll:true}) }})
  function showCodex(){
    const r = state()
    $('cryptCodex').hidden = !r
    if(!r) return
    part('#cryptCodex .crypt-room').textContent = roomOf(r.i).last?t('Letzte Kammer','Last room'):t(`Kammer ${r.i+1} von ${mission.depth.rooms}`,`Room ${r.i+1} of ${mission.depth.rooms}`)
    part('#cryptCodex strong').textContent = `${r.codex.from} → ${r.codex.to}`
    part('#cryptCodex ul').replaceChildren(...r.codex.lines.map(l=>{
      const li = document.createElement('li')
      if(l.known){ line(li,'b',l.channel); line(li,'span',l.row?.ServiceText||l.row?.Service||''); li.title = meaning(r.codex,l.channel) }
      else{ li.className = 'burnt'; line(li,'b','▒▒▒ ▒▒▒▒'); line(li,'span',t('verbrannt','burnt')) }
      return li
    }))
    part('#cryptCodex small').textContent = t('Nur diese Ports dürfen zum Altar.','Only these ports may reach the altar.')
  }
  function showScore(){
    $('cryptScore').hidden = !mission
    if(!mission) return
    part('#cryptScore b').textContent = mission.score.toLocaleString(t('de-DE','en-GB'))
    part('#cryptScore span').textContent = t(`${mission.right} richtig · ${mission.wrong} falsch`,`${mission.right} right · ${mission.wrong} wrong`)+(mission.streak>2?` · ×${mission.streak}`:'')
  }
  function showSpells(){
    const list = Object.entries(SPELLS).map(([name,s])=>{
      const button = document.createElement('button')
      button.type = 'button'; button.dataset.spell = name; button.disabled = hero.level<s.level
      button.title = `${say(s.name)} (${s.key}${name==='wall'?t(', rechte Maustaste',', right mouse button'):''}) · ${say(s.text)}`
      button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${s.icon}</svg><i></i><kbd>${s.key}</kbd>`
      const label = document.createElement('small'); label.textContent = hero.level<s.level?t(`Stufe ${s.level}`,`Level ${s.level}`):say(s.name); button.append(label)
      button.onclick = () => { aimAhead(); cast[name](); $('scene').focus({preventScroll:true}) }
      return button
    })
    const extra = (key,name,icon,run,id) => { const b = document.createElement('button'); b.type = 'button'; b.id = id; b.title = `${name} (${key})`; b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${icon}</svg><i></i><kbd>${key}</kbd>`; const s = document.createElement('small'); s.textContent = name; b.append(s); b.onclick = () => { run(); $('scene').focus({preventScroll:true}) }; return b }
    $('cryptSpells').replaceChildren(extra('Q',t('Kaffee','Coffee'),'<path d="M4 9h12v6a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5zM16 10h2a2.500 2.500 0 0 1 0 5h-2M7 3c-1 2 1 2 0 4M12 3c-1 2 1 2 0 4"/>',drink,'cryptDrink'),...list,
      extra(t('Leer','Space'),t('Ausweichen','Dash'),'<path d="M4 7h7M2 12h8M4 17h7M12 6l7 6-7 6"/>',()=>cast.dash(),'cryptDash'),extra('I',t('Tasche','Bag'),'<path d="M6 8h12l1 12H5zM9 8a3 3 0 0 1 6 0"/>',()=>openBag($('cryptBag').hidden),'cryptPack'))
  }
  // A click on a button on the display has no place in the world: the spell goes to the nearest foe or ahead.
  function aimAhead(){ const near = [...foes.filter(f=>!f.dead),...services].sort((a,b)=>Math.hypot(a.x-hero.x,a.z-hero.z)-Math.hypot(b.x-hero.x,b.z-hero.z))[0]; const a = near?null:hero.h; mouse.wx = near?near.x:hero.x+Math.sin(a)*3.5; mouse.wz = near?near.z:hero.z+Math.cos(a)*3.5 }
  const sumUp = item => Object.entries(item.stats).map(([k,v])=>`+${String(v).replace('.',t(',','.'))}${say(POWERS[k][1])}`)
  function showOffer(){
    const o = hero.offer, node = $('cryptOffer')
    node.hidden = !o
    if(!o) return
    node.replaceChildren(); node.style.setProperty('--tone',RARITY[o.rarity])
    line(node,'kbd','E'); line(node,'b',say(o.name)); line(node,'span',sumUp(o).join(' · ')); line(node,'small',t('anlegen','put on'))
    node.onclick = () => { wear(o); $('scene').focus({preventScroll:true}) }
  }
  function openBag(on){
    $('cryptBag').hidden = !on
    if(on) fillBag()
  }
  function fillBag(){
    const box = $('cryptBag'), text = document.createDocumentFragment(), head = line(text,'div','','bag-head')
    line(head,'h2',t(`Wächter, Stufe ${hero.level}`,`Warden, level ${hero.level}`))
    const close = line(head,'button','×'); close.setAttribute('aria-label',t('Tasche schließen','Close the bag')); close.onclick = () => { openBag(false); $('scene').focus({preventScroll:true}) }
    const sheet = line(text,'p','','bag-sheet')
    for(const [name,value] of [[t('Schaden','Damage'),Math.round(power.blow)],[t('Leben','Life'),Math.round(power.most)],[t('Bandbreite','Bandwidth'),Math.round(power.well)],[t('Kritisch','Critical'),`${Math.round(power.crit)} %`],[t('Schutz','Guard'),`${Math.round(power.guard)} %`]]){ const s = line(sheet,'span',`${name} `); line(s,'b',value) }
    const describe = (item,now) => {
      const card = document.createElement('button'); card.type = 'button'; card.className = 'bag-item'; card.style.setProperty('--tone',RARITY[item.rarity])
      line(card,'b',say(item.name)); line(card,'small',`${say(SLOT_NAMES[item.slot])} · ${sumUp(item).join(' · ')}`)
      if(item.legend) line(card,'em',say(LEGENDS[item.legend].text))
      if(now!==item){ const d = item.worth-(now?.worth||0), s = line(card,'i',d>0?'▲':d<0?'▼':'='); s.className = d>0?'up':d<0?'down':''; s.title = d>0?t('besser als angelegt','better than what you wear'):t('nicht besser als angelegt','not better than what you wear') }
      return card
    }
    const worn = line(text,'div','','bag-worn')
    for(const slot of SLOTS){
      const item = hero.gear[slot]
      if(item){ const card = describe(item,item); card.disabled = true; worn.append(card) }
      else{ const none = line(worn,'div','','bag-item none'); line(none,'small',say(SLOT_NAMES[slot])) }
    }
    line(text,'h3',t(`Tasche (${hero.bag.length} von ${BAG})`,`Bag (${hero.bag.length} of ${BAG})`))
    const list = line(text,'div','','bag-list')
    if(!hero.bag.length) line(list,'p',t('Noch leer. Besiegte Daemons lassen etwas fallen.','Still empty. Defeated daemons drop things.'))
    for(const item of hero.bag){ const card = describe(item,hero.gear[item.slot]); card.onclick = () => wear(item); list.append(card) }
    box.setAttribute('aria-label',t('Tasche','Bag'))
    box.replaceChildren(text)
  }
  let toastTimer, radioTime = 0
  function again(node){ node.classList.remove('on'); void node.offsetWidth; node.classList.add('on') }
  function toast(text,color,more=''){ const node = $('cryptToast'); node.style.setProperty('--tone',color); node.firstElementChild.textContent = text; node.lastElementChild.textContent = more; again(node); clearTimeout(toastTimer); toastTimer = setTimeout(()=>node.classList.remove('on'),2600) }
  function radio(text,seconds=5){ $('cryptRadio').classList.toggle('on',Boolean(text)); if(!text){ radioTime = 0; return } part('#cryptRadio p').textContent = text; radioTime = Math.max(seconds,text.length/16) }
  function panel(content,actions=[]){
    const box = $('cryptPanel')
    box.hidden = !content
    if(!content) return
    box.firstElementChild.replaceChildren(content)
    box.setAttribute('aria-label',box.querySelector('h2').textContent)
    box.lastElementChild.replaceChildren(...actions.map(([name,run])=>{ const button = document.createElement('button'); button.textContent = name; button.onclick = run; return button }))
    box.querySelector('p:last-child button').focus({preventScroll:true})
  }
  $('cryptPanel').onkeydown = e => { if(e.key==='Escape'&&mission?.paused){ e.preventDefault(); pause(false) } }

  // The map shows the rooms that somebody has entered.
  const plan = part('#cryptMap canvas'), ink = plan.getContext('2d'), sheet = document.createElement('canvas')
  let explored = new Set(), box_ = {x:0,z:0,s:1}
  function drawPlan(){
    const g = sheet.getContext('2d'); sheet.width = sheet.height = 300
    const rooms = dungeon.rooms, x0 = Math.min(...rooms.map(r=>r.x0))-3, x1 = Math.max(...rooms.map(r=>r.x1))+4, z0 = Math.min(...rooms.map(r=>r.z0))-3, z1 = Math.max(...rooms.map(r=>r.z1))+4, s = 300/Math.max(x1-x0,z1-z0)
    box_ = {x:(x0+x1)/2,z:(z0+z1)/2,s}
    g.translate(150,150); g.scale(s,s); g.translate(-box_.x,-box_.z)
    rooms.forEach((r,i)=>{ const known = explored.has(i); g.fillStyle = known?'#8a745088':'#4a403250'; g.fillRect(r.x0,r.z0,r.w,r.d); if(known){ g.strokeStyle = '#e8c98a'; g.lineWidth = .5; g.strokeRect(r.x0,r.z0,r.w,r.d) } })
    dungeon.passages.forEach((p,i)=>{ g.fillStyle = explored.has(i+1)?'#8a745088':'#4a403250'; g.fillRect(p.x0,p.z0,p.x1-p.x0+1,p.z1-p.z0+1) })
  }
  function drawMap(){
    ink.clearRect(0,0,300,300); ink.drawImage(sheet,0,0)
    const at = (x,z) => [150+(x-box_.x)*box_.s,150+(z-box_.z)*box_.s]
    const dot = (x,z,r,c) => { const [a,b] = at(x,z); ink.fillStyle = c; ink.beginPath(); ink.arc(a,b,r,0,7); ink.fill() }
    dungeon.gates.forEach(g=>dot(g.x,g.z,4,g.open>.5?'#58e88a':'#ff7a2a'))
    for(const i of explored) dot(dungeon.rooms[i].altar.x,dungeon.rooms[i].altar.z,4,'#59d8ff')
    for(const f of foes) if(!f.dead) dot(f.x,f.z,f.boss?8:3.4,'#ff3a2a')
    for(const s of services) dot(s.x,s.z,4,'#ffe2a0')
    const [a,b] = at(hero.x,hero.z); ink.save(); ink.translate(a,b); ink.rotate(-hero.h+Math.PI); ink.fillStyle = '#fff'; ink.beginPath(); ink.moveTo(0,-9); ink.lineTo(6,7); ink.lineTo(-6,7); ink.fill(); ink.restore()
  }
  const shown = {}
  const set = (key,value,run) => { if(shown[key]!==value){ shown[key] = value; run(value) } }
  let mapAge = 0
  function dash(){
    if(!mission) return
    const life = clamp(hero.life/power.most,0,1), mana = clamp(hero.mana/power.well,0,1)
    set('life',Math.round(life*200),v=>$('cryptLife').style.setProperty('--full',v/200)); set('lifeText',Math.ceil(hero.life),v=>{ part('#cryptLife b').textContent = v; $('cryptLife').setAttribute('aria-label',t(`Leben ${v}`,`Life ${v}`)) })
    set('mana',Math.round(mana*200),v=>$('cryptMana').style.setProperty('--full',v/200)); set('manaText',Math.floor(hero.mana),v=>{ part('#cryptMana b').textContent = v; $('cryptMana').setAttribute('aria-label',t(`Bandbreite ${v}`,`Bandwidth ${v}`)) })
    set('xp',Math.round(hero.xp/need(hero.level)*200),v=>{ part('#cryptXp span').style.transform = `scaleX(${v/200})`; $('cryptXp').title = t(`Stufe ${hero.level}`,`Level ${hero.level}`) })
    for(const [name,s] of Object.entries(SPELLS)){
      const node = part(`[data-spell=${name}]`)
      if(!node) continue
      set(`cool${name}`,Math.round(hero.cool[name]/s.rest*40),v=>node.style.setProperty('--cool',v/40)); set(`poor${name}`,hero.mana<cost(name),v=>node.classList.toggle('poor',v))
    }
    const dashNode = $('cryptDash'), drinkNode = $('cryptDrink')
    if(dashNode){ set('coolDash',Math.round(hero.cool.dash/1.8*30),v=>dashNode.style.setProperty('--cool',v/30)); set('drinks',hero.drinks,v=>{ drinkNode.dataset.count = v; drinkNode.classList.toggle('poor',!v) }) }
    if(mission.boss) set('boss',Math.round(mission.boss.life/mission.boss.most*300),v=>{ part('#cryptBoss i').style.transform = `scaleX(${v/300})` })
    if(mission.boss) set('guard',mission.boss.guard>0,v=>$('cryptBoss').classList.toggle('guarded',v))
    if(++mapAge%4===0) drawMap()
  }

  /* The end of a floor */

  function finish(reason){
    if(!mission||mission.phase==='over') return
    mission.phase = 'over'; mission.reason = reason
    const d = mission.depth, done = reason==='won', all = mission.right+mission.wrong, share = all?mission.right/all:0
    if(done){ mission.score += Math.max(0,mission.rules.falls-mission.falls)*(450/mission.rules.falls)+Math.round(share*400); mission.score = Math.round(mission.score*mission.rules.points); sound.win() }
    else sound.lose()
    hero.life = Math.max(hero.life,1)
    saveHero(hero); keys.clear(); mouse.down = false; radio(''); openBag(false); offer(null); $('cryptBoss').hidden = true
    const text = document.createDocumentFragment(), mark = share*.74+(1-mission.falls/mission.rules.falls)*.2+(mission.leaks?0:.06)
    const rank = done?mark>=.95?'S':mark>=.84?'A':mark>=.68?'B':mark>=.5?'C':'D':'', stars = done?starsOf(mark):0
    if(done) line(text,'span',rank,'crypt-rank').dataset.rank = rank
    line(text,'p',t(`Ebene ${DEPTHS.indexOf(d)+1} · ${d.name[0]}`,`Floor ${DEPTHS.indexOf(d)+1} · ${d.name[1]}`),'crypt-floor')
    const record = progress.note(d.key,{score:mission.score,stars,rank}), best = progress.of(d.key).score
    line(text,'h2',done?t(`${d.boss.name[0].split(',')[0]} ist beendet`,`${d.boss.name[1].split(',')[0]} has been terminated`):t('Verbindung verloren','Connection lost'))
    if(done) text.append(starRow(stars,t(`${stars} von 3 Sternen`,`${stars} of 3 stars`)))
    line(text,'p',`${mission.score.toLocaleString(t('de-DE','en-GB'))} ${t('Punkte','points')}`+(record?` · ${t('neuer Bestwert','new best')}`:` · ${t('Bestwert','best')} ${best.toLocaleString(t('de-DE','en-GB'))}`),'game-total')
    line(text,'p',t(`${mission.right} von ${all} Ports richtig · beste Serie ${mission.best} · ${mission.kills} Gegner · ${Math.floor(mission.elapsed/60)}:${String(Math.floor(mission.elapsed%60)).padStart(2,'0')} Minuten`,`${mission.right} of ${all} ports right · best streak ${mission.best} · ${mission.kills} enemies · ${Math.floor(mission.elapsed/60)}:${String(Math.floor(mission.elapsed%60)).padStart(2,'0')} minutes`))
    const list = line(text,'ol','')
    // Every port once, mistakes first
    const seen = new Set()
    for(const o of [...mission.log].sort((a,b)=>a.right-b.right)){
      const key = [o.from,o.to,o.channel].join()
      if(seen.has(key)||seen.size>11) continue
      seen.add(key)
      const item = document.createElement('li'), open = document.createElement('button')
      item.className = o.right?'right':'wrong'
      line(open,'span',`${o.from} → ${o.to}`); line(open,'b',o.channel); line(open,'small',o.good?[t('freigegeben','allowed'),o.row?.ServiceText||o.row?.Service].filter(Boolean).join(' · '):t('nicht freigegeben','not allowed'))
      open.title = t('Regeln dieses Wegs im Rundgang ansehen','Show the rules of this way in the walkthrough'); open.onclick = () => page.leaveCrypt(o)
      item.append(open); list.append(item)
    }
    const next = DEPTHS[DEPTHS.indexOf(d)+1]
    panel(text,[...done&&next?[[t(`Tiefer: ${next.name[0]}`,`Deeper: ${next.name[1]}`),()=>startMission(next.key)]]:[],[t('Noch einmal','Once more'),()=>startMission(d.key)],[t('Ebenen','Floors'),chooseDepth]])
  }
  function chooseDepth(){
    if(mission) leave(true)
    document.body.classList.add('choosing')
    chooser.show('Dæmon',t('Unter dem Rechenzentrum liegt ein Verlies. Verhüllte Dienste wollen zum Altar: Wer im Codex steht, darf durch. Alle anderen sind Daemons.','A dungeon lies below the data centre. Cloaked services want to reach the altar: whoever is in the codex may pass. All others are daemons.'),
      [[t(`Schwierigkeit: ${MODES[mode].name[0]}`,`Difficulty: ${MODES[mode].name[1]}`),()=>{ mode = mode==='normal'?'hard':'normal'; try { localStorage.setItem(MODE_KEY,mode) } catch { /* Storage can be disabled. */ } chooseDepth() }],...hero.level>1||Object.keys(hero.gear).length?[[t(`Neuer Wächter (jetzt Stufe ${hero.level})`,`New warden (now level ${hero.level})`),newHero]]:[],[t('Zurück zum Rundgang','Back to the walkthrough'),()=>page.leaveCrypt()]])
  }
  function newHero(){
    const text = document.createDocumentFragment()
    line(text,'h2',t('Neuen Wächter beginnen?','Begin a new warden?'))
    line(text,'p',t('Stufe, Ausrüstung und Tasche gehen verloren. Sterne und Bestwerte bleiben.','Level, gear and bag are lost. Stars and best scores stay.'))
    panel(text,[[t('Behalten','Keep'),()=>{ panel(null); chooseDepth() }],[t('Neu beginnen','Begin anew'),()=>{ Object.assign(hero,freshHero(),{offer:null,glint:[.45,.95,1,0]}); power = powersOf(hero); saveHero(hero); panel(null); chooseDepth() }]])
  }
  function leave(quiet){
    endScene(); mission = null
    clearAll(); panel(null); openBag(false); hero.offer = null; showOffer()
    $('cryptTitle').hidden = $('cryptBoss').hidden = true
    document.body.classList.remove('mission')
    if(built) for(const g of dungeon.gates) Object.assign(g,g.ends[0],{open:0,wanted:0})
    showCodex(); showScore(); radio('')
  }
  function pause(on=true){
    if(!mission||['over','intro'].includes(mission.phase)||mission.paused===on) return
    mission.paused = on; keys.clear(); mouse.down = false; sound.quiet()
    if(!on){ panel(null); $('scene').focus({preventScroll:true}); return }
    const text = document.createDocumentFragment()
    line(text,'h2',t('Pause','Paused'))
    line(text,'p',t('Linksklick geht und schlägt, Umschalt schlägt auf der Stelle, Rechtsklick zieht die Feuerwand. 1 bis 4 Zauber, Leertaste ausweichen, Q Kaffee, E anlegen, I Tasche. WASD geht auch.','Left click walks and strikes, Shift strikes on the spot, right click draws the firewall. 1 to 4 spells, Space dash, Q coffee, E put on, I bag. WASD works, too.'))
    panel(text,[[t('Weiter','Continue'),()=>pause(false)],[t('Ebenen','Floors'),chooseDepth],[t('Zurück zum Rundgang','Back to the walkthrough'),()=>page.leaveCrypt()]])
  }

  /* Mouse and fingers */

  const ray = new T.Vector3()
  function point(e){
    const r = surface.getBoundingClientRect()
    mouse.x = e.clientX-r.left; mouse.y = e.clientY-r.top; mouse.shift = e.shiftKey
    aim()
  }
  function aim(){
    ray.set(mouse.x/width*2-1,1-mouse.y/height*2,.5).unproject(lens).sub(lens.position)
    const s = -lens.position.y/Math.min(-.01,ray.y)
    mouse.wx = lens.position.x+ray.x*s; mouse.wz = lens.position.z+ray.z*s
    mouse.over = mouse.inside?under():null
    surface.style.cursor = mouse.over?'pointer':'crosshair'
  }
  /** Who is below the pointer: the body or the label. */
  function under(){
    let best = null, near = 1e9
    for(const o of [...foes,...services]){
      if(o.dead||o.rise>.5||o.mode==='flee') continue
      const high = (o.k?{brute:2.5,daemon:2.3,bug:.6,imp:1.4,fork:1.2,zombie:1.8}[o.kind]:2)*(o.size||1), [x,y] = onScreen(o.x,high*.5,o.z), [,top] = onScreen(o.x,high,o.z), [,tagY] = onScreen(o.x,2.45,o.z)
      const wide = Math.max(20,Math.abs(y-top)*(o.k?.9:.75)), d = Math.hypot((mouse.x-x)/wide,(mouse.y-y)/Math.max(22,Math.abs(y-top)*1.25))
      const onTag = !o.k&&Math.abs(mouse.x-x)<44&&Math.abs(mouse.y-tagY)<14
      if((d<1||onTag)&&(onTag?.2:d)<near){ near = onTag?.2:d; best = o }
    }
    // A click right beside an enemy means the enemy.
    return best||nearby(mouse.wx,mouse.wz)
  }
  function nearby(x,z){
    let best = null, near = 1.5
    for(const f of foes) if(!f.dead&&f.rise<=.5){ const d = Math.hypot(f.x-x,f.z-z)-f.k.wide*f.size; if(d<near){ near = d; best = f } }
    return best
  }
  surface.onpointermove = e => { mouse.inside = true; point(e) }
  surface.onpointerleave = () => { mouse.inside = false; mouse.over = null }
  surface.onpointerdown = e => {
    e.preventDefault(); $('scene').focus({preventScroll:true}); sound.wake(); mouse.inside = true; point(e)
    if(mission?.phase==='intro'){ begin(); return }
    if(mission?.scene&&mission.scene.age>.6){ endScene(); return }
    if(mission?.phase!=='play'||mission.scene||mission.paused) return
    if(e.button===2){ cast.wall(); return }
    if(e.button!==0) return
    surface.setPointerCapture(e.pointerId)
    mouse.down = true; hero.auto = null; hero.target = mouse.over; hero.goal = hero.target||mouse.shift?null:{x:mouse.wx,z:mouse.wz}
  }
  surface.onpointerup = surface.onpointercancel = e => { if(e.button===0||e.type==='pointercancel'){ mouse.down = false } }
  surface.oncontextmenu = e => e.preventDefault()
  surface.addEventListener('wheel',e=>{ e.preventDefault(); game.zoom(Math.exp(-clamp(e.deltaY*.0015,-.3,.3))) },{passive:false})

  /* What the page calls. The walkthrough has the same interface. */

  let last = 0, readyNow = false
  enterDepth(DEPTHS[0])
  showSpells(); showCodex(); showScore()
  const game = {
    keys,angle:0,horizon:.44,current:null,lift:null,visited:()=>false,
    scene,lens,hero,foes,services,walls,things,shots,mouse,view,chooser,cast,nearby,startMission,begin,pause,leave,chooseDepth,wear,finish,openRoom,gain,expose,
    get mode(){return mode},set mode(name){if(MODES[name]) mode = name},get mission(){return mission},get dungeon(){return dungeon},get power(){return power},get info(){return renderer.info},get depth(){return depth},
    stop(){ keys.clear(); mouse.down = false; last = 0; sound.quiet() },
    prepareRoute(){ page.classic.prepareRoute(); leave(true); readyNow = true },
    reset(){ view.zoom = 1 },
    select(b){ this.current = b; if(b) page.classic.assign(b) },
    zoom(f){ view.zoom = clamp(view.zoom/f,.55,1.5) },
    pick(){ return null },
    key(e){
      if(e.ctrlKey||e.altKey||e.metaKey) return
      const k = page.direction(e)
      sound.wake()
      if(mission?.phase==='intro'){ if(!e.repeat) begin(); e.preventDefault(); return }
      if(mission?.scene&&!mission.paused&&[' ','enter','escape'].includes(k)){ if(!e.repeat) endScene(); e.preventDefault(); return }
      if(k==='escape'&&!$('cryptBag').hidden) openBag(false)
      else if(k==='escape'||k==='p'){ if(mission) pause(!mission.paused); else page.leaveCrypt() }
      else if(k==='i'||k==='b'){ if(!e.repeat&&mission) openBag($('cryptBag').hidden) }
      else if(['w','a','s','d'].includes(k)) keys.add(k)
      else if(k===' '){ if(!e.repeat) cast.dash() }
      else if(k==='q'){ if(!e.repeat) drink() }
      else if(k==='e'){ if(!e.repeat&&hero.offer) wear(hero.offer) }
      else if(k==='n') $('sound').click()
      else if(k==='f') $('full').click()
      else if(k==='-'||k==='+'||k==='=') this.zoom(k==='-'?.87:1.15)
      else if(k==='enter'){ if(!mission&&!e.repeat) chooseDepth() }
      else{ const spell = Object.entries(SPELLS).find(([,s])=>s.key===k); if(!spell) return; if(!e.repeat){ if(!mouse.inside) aimAhead(); cast[spell[0]]() } }
      e.preventDefault()
    },
    nextView(){ view.zoom = view.zoom>1.2?.7:view.zoom>.85?1.3:1 },
    jump(){ sound.wake(); cast.dash() },
    move(){},
    /** Moves the world on by a number of seconds, in fixed steps. */
    advance(seconds){
      if(mission?.paused) return
      const steps = Math.max(1,Math.round(seconds*60))
      for(let i=0;i<steps;i++) step(seconds/steps)
      if(mouse.inside) aim()
      animate(seconds,seconds)
    },
    frame(at){
      if(!readyNow) return
      const ms = last?at-last:16
      if(pace.early(ms)||(mission?.paused||mission?.phase==='over')&&ms<32) return
      last = at
      pace.judge(ms)
      // The last blow against a boss is shown slowly.
      const r = state(), slow = r?.mode==='boss-down'&&r.clock<.6?.3:1
      this.advance(Math.min(.05,ms/1000)*slow)
      const fight = mission?.phase==='play'&&foes.some(f=>!f.dead), quiet = mission?.paused
      sound.music(quiet?0:mission?.boss?3:fight?2:1)
      sound.air(!quiet,walls.length?1:0)
      render()
    },
    render,
    draw(){},
    get soundOn(){return sound.on},
    toggleSound(){ sound.toggle() },
    enter(){ sound.wake(); last = 0; pace.refresh(); if(!mission) chooseDepth() },
    pace
  }
  window.addEventListener('blur',()=>{ if(document.body.classList.contains('crypt')) pause() })
  document.addEventListener('visibilitychange',()=>{ if(document.hidden&&document.body.classList.contains('crypt')) pause() })
  surface.addEventListener('webglcontextlost',e=>{ e.preventDefault(); page.cryptLost() })
  return game
}
