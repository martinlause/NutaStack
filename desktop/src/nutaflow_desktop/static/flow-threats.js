// The attackers of Firewall City. Whoever dawdles is an easy target: a botnet, forged resets, ransomware, a man in the middle or a phisher.
// This file moves them, their shots and what the player fires back. flow-drive.js decides when they come.
import * as T from './three.min.js'
import { newCar } from './flow-car.js'

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const cuboidOf = (w,h,d) => new T.BoxGeometry(w,h,d)
const bend = a => Math.atan2(Math.sin(a),Math.cos(a))
const mono = '"Red Hat Mono",ui-monospace,Menlo,monospace'
const RULE = '#ffb03a'

// life: hits until it is gone, gap: the distance it likes, top: speed. The player reaches 43, with nitro 66.
export const KINDS = {
  flood:{model:'viper',paint:'#11160c',tone:'#a8ff3e',count:3,life:1,gap:15,top:37,points:60,name:['SYN-Flood','SYN flood'],
    talk:['Ein Botnetz! Gekaperte Rechner fluten deine Leitung mit SYN-Paketen. Gib Gas, oder verwirf sie mit E.','A botnet! Hijacked computers flood your line with SYN packets. Step on it, or drop them with E.']},
  reset:{model:'sedan',paint:'#0c1a24',tone:'#ff8a1f',count:2,life:1,gap:22,top:37,points:80,name:['RST-Angriff','RST attack'],
    talk:['Gefälschte RST-Pakete! Trifft dich so eine Rakete, reißt deine Verbindung ab und der Motor geht kurz aus. Schlag Haken!','Forged RST packets! If such a rocket hits you, your connection drops and the engine cuts out. Swerve!']},
  ransom:{model:'van',paint:'#22070d',tone:'#ff2e62',count:1,life:2,gap:24,top:35,points:150,name:['Ransomware','Ransomware'],
    talk:['Ransomware! Trifft dich das Schloss, ist dein Nitro verschlüsselt. Setz ihr mit Q eine Mauer vor die Nase.','Ransomware! If the padlock hits you, your nitro is encrypted. Put a wall in its way with Q.']},
  mitm:{model:'bruiser',paint:'#150f24',tone:'#b48cff',count:1,life:2,gap:7,top:38,points:150,name:['Man in the Middle','Man in the middle'],
    talk:['Ein Man in the Middle hängt in deiner Leitung und fälscht deine Anzeige! Trau nur den Schildern an den Toren.','A man in the middle sits in your line and forges your display! Trust only the signs on the gates.']},
  phish:{model:'courier',paint:'#262008',tone:'#ffe14a',count:1,life:2,gap:0,top:40,points:150,name:['Phishing','Phishing'],
    talk:['Phishing! Der da vorn wirft Köder aus, die nach Geschenk aussehen. Nitro ist blau. Die gelben lass liegen!','Phishing! The one in front drops bait that looks like a gift. Nitro is blue. Leave the yellow ones alone!']},
  // Comes on the last order. Nobody has a signature for it, so it takes a lot, but the last firewall lets it in no more than the others.
  zero:{model:'van',paint:'#0b0c10',tone:'#dfe9ff',count:1,life:6,gap:13,top:38.5,points:600,size:1.5,name:['Zero-Day','Zero-day'],
    talk:['Ein Zero-Day! Dafür gibt es noch keine Signatur. Sein Impuls legt die Elektronik lahm: Mach eine Mauer dazwischen, feuere, was du hast, oder rette dich durch die Firewall.','A zero-day! There is no signature for it yet. Its pulse kills your electronics: put a wall in between, fire all you have, or escape through the firewall.']}
}
export const PULSE = {warn:1.15,speed:46,reach:32}
const ROCKETS = 6, WALLS = 3, RELOAD = 3, REBUILD = 2

/**
 * way(from, goal) and ahead(distance) come from the navigation, pursue moves a car, blast draws an explosion.
 * hurt(kind) tells the game that the player was hit, down(kind, how) that an attacker is gone.
 */
export function createThreats({t,scene,garage,city,car,lights,sound,pursue,appear,ahead,puff,sparks,blast,hurt,down,safe,wave}){
  const list = [], fleets = {}
  for(const [kind,k] of Object.entries(KINDS)){
    fleets[kind] = garage.fleet(k.model,k.count,(dark,lit)=>{
      // A strip of light around the car in its colour, so nobody takes it for traffic
      const glow = {color:k.tone,power:2.2}, box = (w,h,d) => new T.BoxGeometry(w,h,d), high = {sedan:1.5,viper:1.27,van:2.18,bruiser:1.46,courier:1.96}[k.model]
      for(const s of [-1,1]) lit.push([box(.05,.07,2.5),glow,s*1.02,.34,0])
      lit.push([box(1.2,.06,.06),glow,0,.36,-2.52],[box(1.2,.06,.06),glow,0,.36,2.56])
      if(kind==='flood') for(const s of [-1,1]) dark.push([new T.CylinderGeometry(.09,.09,1.2,8),'#1b1f16',s*.55,high-.3,-.7,Math.PI/2])
      if(kind==='reset') for(const s of [-1,1]){ dark.push([box(.44,.34,1.5),'#101a22',s*.5,high+.14,.1]); lit.push([box(.3,.2,.06),glow,s*.5,high+.14,-.66]) }
      if(kind==='ransom'){ dark.push([box(1.5,.9,.5),'#2c0a12',0,high+.42,.4]); lit.push([new T.TorusGeometry(.42,.09,8,20,Math.PI),glow,0,high+.86,.4],[box(.16,.34,.06),glow,0,high+.42,.12]) }
      if(kind==='mitm'){ dark.push([new T.CylinderGeometry(.04,.04,1.1,6),'#0d0f12',.4,high+.4,.5]); lit.push([new T.TorusGeometry(.5,.05,6,24),glow,.4,high+.95,.5,Math.PI/2.6]) }
      if(kind==='zero'){
        // A ram with teeth, an eye and a coil that charges
        for(let i=-3;i<=3;i++) dark.push([new T.ConeGeometry(.14,.75,5),'#3b414b',i*.29,.42,-2.95,-Math.PI/2])
        dark.push([cuboidOf(2.1,.5,.2),'#1b1f27',0,.45,-2.62])
        for(let i=0;i<3;i++) lit.push([new T.TorusGeometry(.62-i*.1,.07,6,22),{color:'#ff2a1c',power:2.6},0,high+.22+i*.26,.7,Math.PI/2])
        lit.push([cuboidOf(1.25,.16,.06),{color:'#ff2a1c',power:4},0,1.52,-1.9])
        for(const s of [-1,1]) dark.push([new T.CylinderGeometry(.1,.13,1.5,8),'#2c323c',s*.84,high+.25,1.6,.25])
      }
      if(kind==='phish') lit.push([new T.TorusGeometry(.4,.07,6,20,4.2),glow,0,high+.75,.9],[box(.07,.8,.07),glow,.4,high+1.05,.9])
    })
    for(let i=0;i<k.count;i++){
      fleets[kind].color(i,k.paint)
      const canvas = document.createElement('canvas'), map = new T.CanvasTexture(canvas)
      canvas.width = 512; canvas.height = 128
      map.colorSpace = T.SRGBColorSpace
      const label = new T.Sprite(new T.SpriteMaterial({map,transparent:true,depthTest:false,depthWrite:false,fog:false}))
      label.visible = false
      label.renderOrder = 5
      scene.add(label)
      list.push({...newCar(),kind,i,k,canvas,map,label,on:false,life:0,stuck:0,back:0,way:[],age:9,wait:0,burst:0,lost:0,time:0})
    }
  }
  function tag(p){
    const g = p.canvas.getContext('2d')
    g.clearRect(0,0,512,128)
    g.font = `800 58px ${mono}`; g.textAlign = 'center'; g.textBaseline = 'middle'
    g.lineWidth = 12; g.strokeStyle = '#000c'; g.lineJoin = 'round'
    const text = t(...p.k.name)
    g.strokeText(text,256,44,500); g.fillStyle = p.k.tone; g.fillText(text,256,44,500)
    for(let n=0;n<p.k.life;n++){ g.fillStyle = n<p.life?p.k.tone:'#0009'; const w = Math.min(64,380/p.k.life); g.fillRect(256-p.k.life*w/2+n*w+5,92,w-10,14) }
    p.map.needsUpdate = true
  }

  /* Shots: packets of the flood, padlocks, and the rules the player fires */

  const place = new T.Object3D()
  place.rotation.order = 'YXZ'
  const pool = (shape,color,power,count) => {
    const mesh = new T.InstancedMesh(shape,new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power),fog:false}),count)
    mesh.frustumCulled = false
    mesh.count = 0
    scene.add(mesh)
    return mesh
  }
  const lockShape = (()=>{
    const s = new T.Shape()
    s.moveTo(-.5,-.55); s.lineTo(.5,-.55); s.lineTo(.5,.15); s.lineTo(.34,.15); s.lineTo(.34,.4); s.lineTo(.2,.66); s.lineTo(-.2,.66); s.lineTo(-.34,.4); s.lineTo(-.34,.15); s.lineTo(-.5,.15)
    s.holes.push(new T.Shape().setFromPoints([[-.19,.15],[.19,.15],[.19,.36],[.1,.5],[-.1,.5],[-.19,.36]].map(p=>new T.Vector2(...p))))
    return new T.ExtrudeGeometry(s,{depth:.3,bevelEnabled:false}).translate(0,0,-.15)
  })()
  const meshes = {
    syn:pool(new T.BoxGeometry(.16,.16,1.9),KINDS.flood.tone,2.6,48),
    rst:pool(new T.ConeGeometry(.24,1.4,8).rotateX(-Math.PI/2),KINDS.reset.tone,2.8,8),
    lock:pool(lockShape,KINDS.ransom.tone,2.2,8),
    drop:pool(new T.ConeGeometry(.26,1.3,8).rotateX(-Math.PI/2),RULE,3,8),
    bait:pool(new T.OctahedronGeometry(.62),KINDS.phish.tone,1.9,14)
  }
  const shots = []
  function shoot(kind,from,h,speed,more={}){
    if(shots.filter(s=>s.kind===kind).length>=meshes[kind].instanceMatrix.count) return
    shots.push({kind,x:from.x+Math.sin(h)*2.6,y:from.y+.75,z:from.z-Math.cos(h)*2.6,h,speed,life:3,...more})
  }
  const wreck = (p,how) => {
    p.on = false
    p.label.visible = false
    blast(p.x,p.y+.8,p.z,p.k.tone,p.k.paint)
    down(p.kind,how,p)
  }
  function strike(p,how,by=1){
    p.life = Math.max(0,p.life-by)
    if(p.life<=0) wreck(p,how)
    else{ tag(p); sparks(p.x,p.y+1,p.z,p.k.tone,26,8); p.vx *= .55; p.vz *= .55; p.spin += Math.random()<.5?3:-3; sound.bump(.6) }
  }
  function moveShots(dt){
    for(let i=shots.length-1;i>=0;i--){
      const s = shots[i]
      s.life -= dt
      let gone = s.life<=0
      if(s.kind==='bait'){
        if(!gone&&Math.abs(car.y-s.y)<1.8&&Math.hypot(car.x-s.x,car.z-s.z)<2.3&&!car.dead){ gone = true; sparks(s.x,s.y,s.z,KINDS.phish.tone,40,9); hurt('phish') }
        if(gone) shots.splice(i,1)
        continue
      }
      const chases = s.kind==='lock'||s.kind==='rst', goal = chases?(s.life>1?car:null):s.kind==='drop'&&s.goal?.on?s.goal:null
      if(goal){
        const turn = bend(Math.atan2(goal.x-s.x,-(goal.z-s.z))-s.h), most = (s.kind==='lock'?1.25:s.kind==='rst'?1.05:7)*dt
        s.h += clamp(turn,-most,most)
        s.y += clamp(goal.y+.75-s.y,-12*dt,12*dt)
      }
      s.x += Math.sin(s.h)*s.speed*dt; s.z -= Math.cos(s.h)*s.speed*dt
      if(!goal) s.y += clamp(city.heightAt(s.x,s.z,s.y)+.75-s.y,-9*dt,9*dt)
      if(s.kind!=='syn'&&Math.random()<dt*70) puff(s.x,s.y,s.z,s.kind==='lock'?KINDS.ransom.tone:s.kind==='rst'?KINDS.reset.tone:RULE,{life:.35,size:.5,grow:.8,a:.9,hot:1})
      if(s.kind==='drop'){
        const p = list.find(p=>p.on&&Math.abs(p.y-s.y)<2.6&&Math.hypot(p.x-s.x,p.z-s.z)<2.6*(p.k.size||1))
        if(p){ gone = true; strike(p,'drop') }
      }else if(!car.dead&&Math.abs(car.y+.6-s.y)<1.7){
        const by = {syn:'flood',rst:'reset',lock:'ransom'}[s.kind], dx = s.x-car.x, dz = s.z-car.z, a = dx*Math.sin(car.h)-dz*Math.cos(car.h), c = dx*Math.cos(car.h)+dz*Math.sin(car.h)
        if(Math.abs(a)<2.7&&Math.abs(c)<1.25){ gone = true; sparks(s.x,s.y,s.z,KINDS[by].tone,by==='flood'?7:40,by==='flood'?5:10); hurt(by) }
      }
      // A wall of the player stops everything.
      if(!gone&&s.kind!=='drop'&&walls.some(w=>w.life>0&&crosses(w,s.x,s.z,s.y,1))){ gone = true; sparks(s.x,s.y,s.z,RULE,10,5) }
      if(!gone&&(s.kind!=='drop'||s.life<2.7)&&!city.clear(s.x,s.z,s.y+.3)){ gone = true; sparks(s.x,s.y,s.z,'#ffd27a',8,5) }
      if(gone) shots.splice(i,1)
    }
  }

  /* A wall of bricks behind the player */

  const brick = (()=>{
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = 512; canvas.height = 160
    g.fillStyle = '#7a2c18'; g.fillRect(0,0,512,160)
    for(let r=0;r<5;r++) for(let k=-1;k<9;k++){ g.fillStyle = ['#c25a41','#a8472f','#d06a4c'][(r*3+k*5+9)%3]; g.fillRect(k*64+(r%2)*32+3,r*32+3,58,26) }
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    return new T.MeshBasicMaterial({map,color:new T.Color(1.25,1.1,1)})
  })()
  const walls = Array.from({length:WALLS+2},()=>{
    const mesh = new T.Mesh(new T.BoxGeometry(8.4,2.4,.6),brick)
    mesh.visible = false
    scene.add(mesh)
    return {mesh,life:0,x:0,y:0,z:0,h:0}
  })
  const crosses = (w,x,z,y,deep) => {
    if(Math.abs(y-w.y)>3) return false
    const dx = x-w.x, dz = z-w.z
    return Math.abs(dx*Math.sin(w.h)-dz*Math.cos(w.h))<deep&&Math.abs(dx*Math.cos(w.h)+dz*Math.sin(w.h))<4.6
  }
  // Does a wall stand between the player and a place?
  const between = (w,x,z) => {
    for(let i=0;i<=12;i++) if(crosses(w,x+(car.x-x)*i/12,z+(car.z-z)*i/12,car.y,1.6)) return true
    return false
  }
  const ammo = {drop:RELOAD,wall:REBUILD}
  const nearest = () => list.filter(p=>p.on).sort((a,b)=>Math.hypot(a.x-car.x,a.z-car.z)-Math.hypot(b.x-car.x,b.z-car.z))[0]
  function fire(){
    const goal = nearest()
    if(!ammo.drop){ sound.empty(); return 'empty' }
    if(!goal||Math.hypot(goal.x-car.x,goal.z-car.z)>110) return 'none'
    ammo.drop--
    // It leaves the car on the side where the target is.
    shoot('drop',car,Math.atan2(goal.x-car.x,-(goal.z-car.z)),Math.max(68,car.speed+38),{goal})
    sound.rocket()
    return 'ok'
  }
  function build(){
    if(!ammo.wall){ sound.empty(); return 'empty' }
    ammo.wall--
    const w = walls.reduce((a,b)=>a.life<b.life?a:b), x = car.x-Math.sin(car.h)*4.6, z = car.z+Math.cos(car.h)*4.6
    Object.assign(w,{life:14,x,z,y:city.heightAt(x,z,car.y+.5),h:car.h,up:0})
    sound.wall()
    return 'ok'
  }

  /* What an attack does to the player */

  const state = {flooded:0,cut:0,locked:0,forged:0}
  let beamed = null
  const beam = new T.Mesh(new T.CylinderGeometry(.028,.028,1,6,1,true).rotateX(Math.PI/2),new T.MeshBasicMaterial({color:new T.Color(KINDS.mitm.tone).multiplyScalar(2),transparent:true,opacity:.75,depthWrite:false,blending:T.AdditiveBlending,fog:false}))
  beam.visible = false
  scene.add(beam)

  function call(kind,left=0){
    let count = 0
    for(const p of list){
      if(p.kind!==kind||p.on) continue
      const from = kind==='phish'?ahead(58):null
      Object.assign(p,newCar(),{life:p.k.life,stuck:0,back:0,way:[],age:9,wait:2+p.i*.7,burst:0,lost:0,time:0,met:false,charge:0,pulse:-1})
      // Whoever shook it off meets it again as it was.
      if(kind==='zero'&&left) p.life = left
      if(from) Object.assign(p,{x:from[0],y:from[1],z:from[2],h:from[3],vx:Math.sin(from[3])*car.speed,vz:-Math.cos(from[3])*car.speed})
      else if(!appear(p,p.i*18)) continue
      p.on = true
      p.speed = Math.hypot(p.vx,p.vz)
      tag(p)
      count++
    }
    return count
  }
  function clear(){
    for(const p of list){ p.on = false; p.label.visible = false }
    shots.length = 0
    for(const key of Object.keys(state)) state[key] = 0
    for(const w of walls) w.life = 0
  }
  /** The firewall has opened for the player only. Whoever follows has no rule and bounces off. */
  function bounce(gate){
    let count = 0
    for(const p of list) if(p.on){ if(Math.hypot(p.x-gate.x,p.z-gate.z)<130) wreck(p,'gate'); else{ p.on = false; p.label.visible = false } count++ }
    shots.length = 0
    return count
  }
  function step(dt,active){
    for(const key of Object.keys(state)) state[key] = Math.max(0,state[key]-dt)
    beamed = null
    // In front of the firewall there is time to read.
    const gate = active&&safe(), hold = !active||gate
    if(gate) for(let i=shots.length-1;i>=0;i--) if(shots[i].kind!=='drop') shots.splice(i,1)
    for(const p of list){
      if(!p.on) continue
      p.time += dt
      const away = Math.hypot(p.x-car.x,p.z-car.z), level = Math.abs(p.y-car.y)<3
      if(p.kind==='phish'){
        // Drives in front of the player and always looks for the same way.
        // At the firewall there is no rule for it either.
        if(gate&&Math.hypot(p.x-gate.x,p.z-gate.z)<16){ wreck(p,'gate'); continue }
        const goal = ahead(46)
        pursue(p,dt,{top:clamp(car.speed+(away<34?9:away>62?-9:1),9,p.k.top),aim:goal,wait:!active})
      }else pursue(p,dt,{top:p.k.top,gap:hold?Math.max(30,p.k.gap)+p.i*6:p.k.gap,side:p.kind==='mitm'?3.2:p.kind==='flood'?(p.i-1)*3.4:p.kind==='reset'?p.i*5-2.5:0,wait:!active})
      if(!active) continue
      p.met ||= away<70
      p.lost = away>95&&(p.met||p.time>18)?p.lost+dt:0
      if(p.lost>3.5||p.time>55&&p.kind!=='zero'){ p.on = false; p.label.visible = false; down(p.kind,'lost',p); continue }
      const met = walls.find(w=>w.life>0&&crosses(w,p.x,p.z,p.y,2.6*(p.k.size||1)))
      if(met){
        if(p.kind!=='zero'){ wreck(p,'wall'); continue }
        // The big one breaks through, but it hurts.
        met.life = 0
        sparks(met.x,met.y+1,met.z,'#c25a41',60,12)
        p.vx *= -.25; p.vz *= -.25
        p.charge = 0; p.wait = Math.max(p.wait,2)
        strike(p,'wall',2)
        if(!p.on) continue
      }
      p.wait -= dt
      if(p.pulse>=0){
        // The pulse runs over the ground. A wall, a jump or distance keeps it away.
        const before = p.pulse
        p.pulse += PULSE.speed*dt
        const far = Math.hypot(p.px-car.x,p.pz-car.z)
        if(far>=before&&far<p.pulse&&Math.abs(p.py-car.y)<3&&!gate&&car.air===0&&!car.dead&&!walls.some(w=>w.life>0&&between(w,p.px,p.pz))) hurt('zero')
        if(p.pulse>PULSE.reach) p.pulse = -1
      }
      if(hold){ p.charge = 0; continue }
      if(p.kind==='zero'){
        if(p.charge>0){
          p.charge -= dt
          if(Math.random()<dt*50) sparks(p.x,p.y+3.4,p.z,'#ff2a1c',2,4)
          if(p.charge<=0){ Object.assign(p,{pulse:0,px:p.x,py:p.y,pz:p.z,charge:0,wait:4.6}); wave(p.x,p.y,p.z,'#ff4a34',PULSE.reach,PULSE.reach/PULSE.speed); sound.pulse() }
        }else if(p.wait<0&&level&&away<PULSE.reach*.85){ p.charge = PULSE.warn; sound.charge() }
      }
      const at = Math.atan2(car.x-p.x,-(car.z-p.z))
      if(p.kind==='flood'&&p.wait<0&&level&&away>5&&away<60){
        shoot('syn',p,at+(Math.random()-.5)*.09,car.speed+46,{life:1.5})
        sound.shot()
        p.wait = ++p.burst%4?.11:2.4+Math.random()*1.4
      }
      if(p.kind==='reset'&&p.wait<0&&level&&away>9&&away<80){
        // The two take turns.
        shoot('rst',p,at+(Math.random()-.5)*.2,Math.max(36,Math.min(54,car.speed+14)),{life:3.2})
        sound.rocket()
        p.wait = 4.6+Math.random()
      }
      if(p.kind==='ransom'&&p.wait<0&&level&&away>10&&away<75){
        shoot('lock',p,at,Math.max(34,Math.min(46,car.speed+9)),{life:4.2})
        sound.lock()
        p.wait = 6.5
      }
      if(p.kind==='mitm'&&level&&away<24){ state.forged = 1; beamed = p }
      if(p.kind==='phish'&&p.wait<0&&away<90&&p.speed>4){
        shoot('bait',{x:p.x-Math.sin(p.h)*5.4+Math.cos(p.h)*(Math.random()-.5)*5,y:p.y+.35,z:p.z+Math.cos(p.h)*5.4+Math.sin(p.h)*(Math.random()-.5)*5},p.h,0,{life:16})
        p.wait = 1.7+Math.random()*1.2
      }
    }
    moveShots(dt)
    for(const w of walls) w.life = Math.max(0,w.life-dt)
  }
  function animate(real,time){
    for(const p of list){
      fleets[p.kind].put(p.i,p.x,p.on?p.y:-9,p.z,p.h,p.pitch,clamp(p.spin*p.speed*.003,-.08,.08),p.on?(p.k.size||1)*(p.charge>0?1+Math.sin(time*70)*.025:1):0)
      p.label.visible = p.on
      if(p.on){
        const away = Math.hypot(p.x-car.x,p.z-car.z), size = 1.9+Math.min(3.4,away*.045)
        p.label.position.set(p.x,p.y+(p.k.size?5.6:3.1)+size*.16,p.z)
        p.label.scale.set(size*1.9,size*.475,1)
      }
    }
    for(const fleet of Object.values(fleets)) fleet.done()
    for(const mesh of Object.values(meshes)) mesh.count = 0
    for(const s of shots){
      const mesh = meshes[s.kind]
      place.position.set(s.x,s.y+(s.kind==='bait'?Math.sin(time*3+s.x)*.12:0),s.z)
      place.rotation.set(0,s.kind==='lock'||s.kind==='bait'?time*4:-s.h,0)
      place.scale.setScalar(s.kind==='bait'?Math.min(1,(16-s.life)*3):1)
      place.updateMatrix()
      mesh.setMatrixAt(mesh.count++,place.matrix)
    }
    for(const mesh of Object.values(meshes)) mesh.instanceMatrix.needsUpdate = true
    for(const w of walls){
      w.mesh.visible = w.life>0
      if(w.life<=0) continue
      w.up = Math.min(1,w.up+real*6)
      w.mesh.position.set(w.x,w.y-1.2+2.4*w.up*Math.min(1,w.life*2),w.z)
      w.mesh.rotation.y = -w.h
    }
    beam.visible = Boolean(beamed)
    if(beamed){
      const p = beamed, dy = car.y-p.y, far = Math.hypot(car.x-p.x,dy,car.z-p.z)
      beam.position.set((car.x+p.x)/2,(car.y+p.y)/2+1.1,(car.z+p.z)/2)
      beam.lookAt(car.x,car.y+1.1,car.z)
      beam.scale.set(1+Math.sin(time*40)*.4,1+Math.sin(time*40)*.4,far)
    }
  }
  return {
    list,shots,walls,ammo,state,call,clear,bounce,step,animate,fire,build,strike,
    get active(){ return list.some(p=>p.on) },
    /** Rules for the last fight */
    supply(){ ammo.drop = ROCKETS; ammo.wall = WALLS },
    reload(first){
      ammo.drop = first?RELOAD:Math.min(ROCKETS,ammo.drop+2)
      ammo.wall = first?REBUILD:Math.min(WALLS,ammo.wall+1)
    }
  }
}
