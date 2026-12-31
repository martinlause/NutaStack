// The flight through the trench: glider, weapons, bugs, spam cannons, obstacles, the firewalls in the trench and the
// finale at the core. flow-game.js calls step() for every step of the world and animate() for every picture.
// Positions are s along the trench, u to the side and h above its floor (or above the deck when exploring).
import * as T from './three.min.js'
import { NOISE } from './flow-trench.js'

const CLEAR = 15, DEPTH = 24            // half width and depth of the trench in a mission
// Speeds in three gears: calm, with thrust, and with the thrust of a pro. The pro speed begins one gear higher.
const OPEN = [20,43,76], TUNNEL = [5,16,16], TOUR = [14,25,44]
const GATE = [7.5,26,43], CORE = [13,30,30]   // at a firewall and on the way to the core
const READ = 125                        // the last part before a firewall is free, so there is time to read the ports
const CRUISE = OPEN[1]
const SIGHT = 52                        // how far ahead the second frame of the sight is
const DOOR_W = 7.6, DOOR_H = 6.4
const BODY_U = 1.25, BODY_H = .5        // half size of the glider
const LOCK = .55                        // seconds until the target computer has a port
const CORE_START = 250, CORE_END = 52   // the part of the last approach where the plug can be fired
const TAIL_START = 535, TAIL_END = 305  // the part before it where a bug fires from behind
export const COST = {crash:3,spam:2,wall:2,late:4}
// Where the three openings of a firewall lie: [u, h] of their middle
const PATTERNS = [
  [[-9.6,9],[0,9],[9.6,9]],[[-9.6,6],[0,12],[9.6,17.4]],[[-9.6,17.4],[0,12],[9.6,6]],
  [[-9.6,15.5],[0,6],[9.6,15.5]],[[-9.6,6],[0,15.5],[9.6,6]]
]
const SOCKETS = [[-13.5,11],[0,27],[13.5,11]]
const LENGTHS = {start:330,beams:390,guns:360,bugs:380,tunnel:470,rush:420,core:760,walkers:430,race:560,clones:420,worm:560}

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const ease = (from,to,rate,dt) => to+(from-to)*Math.exp(-rate*dt)
const mix = (a,b,q) => a+(b-a)*q

export function createFlight(kit){
  const {scene,lens,time,track,trench,metal,lamp,box,plate,portSign,glow,makeField,makeBug,brickMaterial,brickColors,
    burst,sound,reduce,t,player:p,keys,events} = kit
  const {centre,height} = track
  const root = new T.Group()
  scene.add(root)
  const unit = new T.BoxGeometry(1,1,1), place = new T.Object3D(), spot = new T.Vector3(), aim = new T.Vector3()
  // On the tour the path bends too tightly for a glider, so it takes a straighter line above it.
  const lane = s => events.mission()?centre(s):(centre(s-44)+centre(s-22)+centre(s)+centre(s+22)+centre(s+44))/5
  const at = (s,u,h,out) => out.set(lane(s)+u,height(s)+h,-s)
  const heading = s => -Math.atan((lane(s+1.5)-lane(s-1.5))/3)
  const slope = s => Math.atan((height(s+1.5)-height(s-1.5))/3)
  const state = {
    vh:0,turn:0,climb:0,roll:0,spin:0,spinWay:1,cool:0,burstFire:0,side:1,board:0,parked:null,shake:0,tail:0,
    lock:null,lockTick:0,cine:null,wave:4,leave:0,kick:0,pro:false,taught:false,
    reach:SIGHT,ahead:-1
  }
  let clock = 0

  /* The level: how the trench runs and what waits in it */

  /** Places the firewalls after the first `foot` stops in the trench. Returns the bends of the way. */
  function plan(stops,foot,pad,{plan:order,escape}){
    const nodes = [], flights = stops.length-foot-1
    // The special parts of an episode come early, so a short run has them as well.
    const kinds = [...order.slice(0,flights),'core']
    state.escape = escape?{from:0}:null
    let s = pad.s+118, x = pad.x+8, y = -14, last = -1
    nodes.push({s,x,y,bed:y,rim:y+DEPTH,wide:CLEAR,in:0})
    stops.slice(foot).forEach((stop,j)=>{
      const kind = kinds[j], core = kind==='core', length = LENGTHS[kind], goal = s+length
      const way = j%2?1:-1, turn = way*(18+Math.random()*20), rise = clamp((Math.random()-.5)*22,-32-y,2-y)
      const node = (q,dx,dy,more={}) => nodes.push({s:s+length*q,x:x+dx,y:y+dy,bed:y+dy,rim:y+dy+DEPTH,wide:CLEAR,in:0,...more})
      const dark = kind==='tunnel'?{in:1}:{}
      if(kind==='tunnel') node(.08,0,0,{in:0})
      if(kind==='tunnel') node(.12,turn*.05,0,{in:1})
      node(.38,turn*.9,rise*.6,{wide:kind==='start'?17:CLEAR,...dark})
      // The last approach to the core is straight, so aiming at the port is fair.
      node(core?.65:.68,turn*(core?.5:.35),rise,dark)
      if(kind==='tunnel') node(.72,turn*.4,rise,{in:0})
      if(core) node(.78,turn*.5,rise,{wide:27,rim:y+rise+46})
      else node(.9,turn*1.15,rise)
      x += core?turn*.5:turn*1.15
      y += rise
      nodes.push({s:goal+30,x,y,bed:y,rim:y+(core?46:DEPTH),wide:core?27:CLEAR,in:0})
      let pattern = Math.floor(Math.random()*PATTERNS.length)
      if(pattern===last) pattern = (pattern+1)%PATTERNS.length
      last = pattern
      Object.assign(stop,{at:goal,x,level:y,kind:core?'core':'fly',leg:kind,from:s,zone:kind,things:[],guns:[],waves:[],bits:[],bugs:[],told:false,hunt:0})
      stop.doors.forEach((door,k)=>{
        const [u,h] = (core?SOCKETS:PATTERNS[pattern])[k]
        Object.assign(door,{u,h,w:DOOR_W,t:DOOR_H})
      })
      furnish(stop,kind,s+26,goal-(core?CORE_START+15:118))
      s = goal+30
    })
    return nodes
  }
  // A walker stands with its legs in the trench and steps from side to side. Its front and hind legs are two obstacles.
  const walker = (s,phase) => {
    const shift = now => Math.sin(now*.62+phase)*3.4, legs = q => ({s:s+q,moving:true,legs:true,boxes:now=>[-1,1].map(k=>[shift(now)+k*6.8,15,3.2,32])})
    return [{...legs(-8.4),way:[0,8],walker:{shift,phase}},legs(8.4)]
  }
  // Obstacles as boxes [u, h, width, height]. Coins mark a safe way past them.
  const bar = (s,low) => ({s,way:[0,low?15.5:5],boxes:()=>[low?[0,4.6,40,9.2]:[0,18,40,13]]})
  const pillar = (s,side) => side
    ? {s,way:[-side*7,11],boxes:()=>[[side*6.5,12,17,26]]}
    : {s,way:[0,11],boxes:()=>[[-10.5,12,11,26],[10.5,12,11,26]]}
  const press = (s,low,phase) => ({s,way:[0,low?17:5.5],moving:true,boxes:now=>{
    const long = 6+4.6*(1+Math.sin(now*2.1+phase)), h = low?5.6:17.6
    return [[-17+long/2,h,long,11],[17-long/2,h,long,11]]
  }})
  const gate = s => ({s,way:[0,12],moving:true,boxes:()=>{
    const open = clamp(9+(s-p.s)*.13,9,31), w = 18-open/2
    return [[-(open/2+w/2),12,w,26],[open/2+w/2,12,w,26]]
  }})
  const laser = (s,phase) => ({s,way:null,moving:true,light:true,boxes:now=>[[0,12+8.5*Math.sin(now*1.5+phase),40,.5]]})
  const fan = (s,phase,way) => ({s,way:null,fan:true,turn:now=>phase+now*.8*way})
  function furnish(stop,kind,from,to){
    const span = to-from, spot = q => from+span*q, side = Math.random()<.5?1:-1
    const add = (...things) => stop.things.push(...things)
    const gun = (q,way,h) => stop.guns.push({s:spot(q),side:way,h,alive:true,cool:.3+Math.random()*.5,turn:0})
    const wave = (q,size,form) => stop.waves.push({s:spot(q),size,form,done:false})
    const line = []
    if(kind==='start'){
      for(let k=0;k<9;k++) line.push([spot(k/8),Math.sin(k*.9)*7*side,10+Math.sin(k*1.3)*5])
      wave(.42,3,'line')
    }
    if(kind==='beams'){
      const first = Math.random()<.5
      add(bar(spot(.04),first),pillar(spot(.24),side),bar(spot(.44),!first),pillar(spot(.62),0),pillar(spot(.8),-side),bar(spot(.98),first))
    }
    if(kind==='guns'){
      for(let k=0;k<7;k++) gun(.12+k*.135,k%2?side:-side,6+(k*5)%13)
      add(pillar(spot(.36),side),bar(spot(.72),true))
    }
    if(kind==='bugs'){ wave(0,5,'vee'); wave(.34,4,'line'); wave(.66,5,'vee') }
    if(kind==='tunnel') add(bar(spot(.12),true),fan(spot(.32),Math.random()*6,side),laser(spot(.5),1),bar(spot(.64),false),fan(spot(.84),Math.random()*6,-side))
    if(kind==='rush'){
      add(press(spot(.08),true,0),press(spot(.26),false,2),gate(spot(.52)),press(spot(.74),true,4),pillar(spot(.96),side))
      gun(.4,side,9); gun(.66,-side,13); gun(.9,side,6)
      wave(.3,3,'vee')
    }
    if(kind==='walkers'){
      add(...walker(spot(.12),side),...walker(spot(.42),side+2),bar(spot(.62),false),...walker(spot(.86),side+4))
      wave(.3,3,'line')
    }
    if(kind==='race'){
      // Rings that push the glider, and three rivals that want to be first
      for(let k=0;k<8;k++) (stop.rings ||= []).push({s:spot(.05+k*.13),u:Math.sin(k*1.9+side)*8,h:10+Math.cos(k*2.3)*5.5,taken:false})
      line.push(...stop.rings.map(q=>[q.s,q.u,q.h]))
      add(pillar(spot(.31),side),pillar(spot(.7),-side))
      stop.race = true
    }
    if(kind==='clones'){ for(let k=0;k<4;k++) wave(k*.25,8,'grid'); add(pillar(spot(.5),0)) }
    if(kind==='worm'){ stop.worm = {s:spot(.02),done:false}; for(let k=0;k<9;k++) line.push([spot(.05+k*.11),Math.sin(k*1.2)*8*side,11+Math.sin(k*.9)*5]) }
    if(kind==='core'){
      // First the cannons. When they fall silent, a bug is on the glider's tail.
      for(let k=0;k<5;k++) gun(.04+k*.09,k%2?side:-side,7+(k*4)%11)
      add(pillar(spot(.2),0),pillar(spot(.58),side),bar(spot(.8),true))
    }
    // Coins: one trail through the safe points
    for(const thing of stop.things) if(thing.way) line.push([thing.s,...thing.way])
    line.sort((a,b)=>a[0]-b[0])
    stop.line = line
    line.forEach(([s,u,h],k)=>{
      stop.bits.push({s,u,h,taken:false})
      const next = line[k+1]
      if(!next) return
      const n = Math.min(3,Math.floor((next[0]-s)/13))
      for(let j=1;j<=n;j++){
        const q = j/(n+1)
        stop.bits.push({s:mix(s,next[0],q),u:mix(u,next[1],smooth(q)),h:mix(h,next[2],smooth(q)),taken:false})
      }
    })
  }
  const FAN_H = 12, BLADE = 2.1
  // Whether something at this place touches an obstacle. The size counts to all sides.
  function touches(thing,u,h,now,du=BODY_U,dh=BODY_H){
    if(thing.fan){
      const y = h-FAN_H
      if(Math.hypot(u,y)<3) return true
      for(let k=0;k<3;k++){
        const a = thing.turn(now)+k*Math.PI*2/3, along = u*Math.cos(a)+y*Math.sin(a), across = y*Math.cos(a)-u*Math.sin(a)
        if(along>0&&Math.abs(across)<BLADE+du*.7) return true
      }
      return false
    }
    return thing.boxes(now).some(([x,y,w,t])=>Math.abs(u-x)<w/2+du&&Math.abs(h-y)<t/2+dh)
  }

  /* Glider with the packet on board */

  const ship = new T.Group(), hull = new T.Group()
  ship.add(hull)
  root.add(ship)
  {
    const outline = (points,depth,bevel) => {
      const shape = new T.Shape()
      points.forEach(([x,y],i)=>i?shape.lineTo(x,y):shape.moveTo(x,y))
      return new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelSize:bevel,bevelThickness:bevel,bevelSegments:2})
        .rotateX(Math.PI/2)
    }
    const add = (shape,material,x,y,z) => {
      const mesh = new T.Mesh(shape,material)
      mesh.position.set(x,y,z)
      hull.add(mesh)
      return mesh
    }
    const white = metal('#e9edee',.38,.2), dark = metal('#23292c',.45,.5), amber = metal('#ffbb58',.45,.2)
    add(outline([[-.22,-2.9],[.22,-2.9],[.8,-.6],[2.35,.95],[2.35,1.45],[.95,1.25],[.8,1.7],[-.8,1.7],[-.95,1.25],[-2.35,1.45],[-2.35,.95],[-.8,-.6]],.16,.09),white,0,.12,0)
    add(outline([[-.3,-1.9],[.3,-1.9],[.62,-.3],[.62,1.5],[-.62,1.5],[-.62,-.3]],.22,.1),dark,0,.36,0)
    add(outline([[-.12,-2.5],[.12,-2.5],[.2,-1.2],[-.2,-1.2]],.05,.03),amber,0,.27,0)
    for(const side of [-1,1]){
      const engine = add(new T.CylinderGeometry(.34,.42,1.7,18).rotateX(Math.PI/2),dark,side*1.02,.08,1.0)
      box(engine,lamp('#7ff5e2',1.8),0,0,.86,.4,.4,.04)
      box(hull,amber,side*2.3,.06,1.15,.1,.3,.8)
      box(hull,lamp(side<0?'#ff4d3d':'#4ee08a',2),side*2.36,.06,.78,.08,.12,.12)
      box(hull,dark,side*1.02,.0,-.35,.16,.16,1.3)
      const fin = box(hull,white,side*.62,.62,1.35,.07,.7,.6)
      fin.rotation.z = side*-.3
    }
  }
  // Two more packets fly along. UDP does not make it far, ICMP keeps watch above the trench.
  const wings = [['UDP',-1,'#ff9a3d'],['ICMP',1,'#c6b8fb']].map(([name,side,color])=>{
    const node = new T.Group(), copy = hull.clone()
    const head = new T.Mesh(new T.RoundedBoxGeometry(.8,.72,.7,3,.14),metal('#e9edee',.4,.1))
    head.position.set(0,.98,.35)
    const label = plate(name,.34,.66,{size:60,background:null,color:'#14181a'})
    label.position.set(0,.98,.72)
    const lightning = new T.Mesh(new T.SphereGeometry(.09,10,8),lamp(color,1.8))
    lightning.position.set(0,1.55,.4)
    for(const x of [-1.02,1.02]){
      const jet = new T.Sprite(new T.SpriteMaterial({map:glow,color,transparent:true,opacity:.7,depthWrite:false,blending:T.AdditiveBlending}))
      jet.position.set(x,.08,2.1)
      jet.scale.setScalar(1.7)
      copy.add(jet)
    }
    node.add(copy,head,label,lightning)
    node.visible = false
    root.add(node)
    return {name,side,color,node,on:false,s:0,u:0,h:0,far:0,age:0,roll:0}
  })
  const flames = [-1,1].map(side=>{
    const flame = new T.Mesh(new T.ConeGeometry(.27,1,16,1,true).rotateX(Math.PI/2).translate(0,0,.5),
      new T.MeshBasicMaterial({color:new T.Color('#6ff0e0').multiplyScalar(1.7),transparent:true,opacity:.4,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide}))
    flame.position.set(side*1.02,.08,1.86)
    hull.add(flame)
    const halo = new T.Sprite(new T.SpriteMaterial({map:glow,color:'#6ff0e0',transparent:true,opacity:.34,depthWrite:false,blending:T.AdditiveBlending}))
    halo.position.set(side*1.02,.08,2)
    hull.add(halo)
    return {flame,halo}
  })
  // Two threads of light from the wing tips
  const THREAD = 20
  const threads = [-1,1].map(side=>{
    const shape = new T.BufferGeometry(), tone = new Float32Array(THREAD*6), index = []
    for(let k=0;k<THREAD;k++){
      const v = (1-k/(THREAD-1))**1.6*.8
      tone.set([.1*v,.6*v,.52*v,.1*v,.6*v,.52*v],k*6)
      if(k) index.push(k*2-2,k*2-1,k*2,k*2-1,k*2+1,k*2)
    }
    shape.setAttribute('position',new T.BufferAttribute(new Float32Array(THREAD*6),3))
    shape.setAttribute('color',new T.BufferAttribute(tone,3))
    shape.setIndex(index)
    const mesh = new T.Mesh(shape,new T.MeshBasicMaterial({vertexColors:true,transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide}))
    mesh.frustumCulled = false
    root.add(mesh)
    return {side,mesh,points:[]}
  })
  // Two frames ahead of the nose show where the shots go.
  const sights = [1.05,1.9].map(size=>{
    const frame = new T.Group(), tone = new T.MeshBasicMaterial({color:'#7ff5e2',transparent:true,opacity:.8,depthTest:false,fog:false})
    for(const x of [-1,1]) for(const y of [-1,1]){
      box(frame,tone,x*(size-.24),y*size,0,.56,.11,.02)
      box(frame,tone,x*size,y*(size-.24),0,.11,.56,.02)
    }
    frame.traverse(node=>{ node.renderOrder = 6 })
    root.add(frame)
    return {frame,tone}
  })
  const DUST = 64
  const dust = new T.InstancedMesh(unit,new T.MeshBasicMaterial({color:'#9fc4d6',transparent:true,opacity:.32,depthWrite:false}),DUST)
  dust.frustumCulled = false
  root.add(dust)
  const dots = Array.from({length:DUST},()=>({u:(Math.random()-.5)*26,h:1+Math.random()*24,s:Math.random()*130}))

  /* Shots */

  const pool = (count,color,w,l) => {
    const mesh = new T.InstancedMesh(unit,lamp(color,2.6),count)
    mesh.frustumCulled = false
    root.add(mesh)
    return {mesh,w,l,items:Array.from({length:count},()=>({life:0,s:0,u:0,h:0,vs:0,vu:0,vh:0})),next:0}
  }
  const pings = pool(40,'#6ff0e0',.16,3.6), spam = pool(40,'#ff4636',.24,2.6)
  function shoot(set,s,u,h,vs,vu,vh,life){
    Object.assign(set.items[set.next++%set.items.length],{s,u,h,vs,vu,vh,life})
  }
  function fire(){
    state.side = -state.side
    const s = p.s+2, u = p.u+state.side*.95, speed = 190
    let goal = null, near = .17
    // Aiming is generous: a target close to the line of fire is met.
    for(const target of targets()){
      const far = target.s-s
      if(far<6||far>190) continue
      const off = Math.hypot(target.u-p.u,target.h-p.h)/Math.max(far,24)
      if(off<near){ near = off; goal = target }
    }
    const reach = goal&&(goal.s-s)/(speed-(goal.vs||0)+p.vs)
    shoot(pings,s,u,p.h,p.vs+speed,goal?(goal.u+(goal.vu||0)*reach-u)/reach:p.vu*.25,goal?(goal.h-p.h)/reach:state.vh*.25,1.1)
    sound.shoot()
  }
  function *targets(){
    for(const bug of bugs) if(bug.on) yield bug
    if(worm.on) for(const part of worm.parts) if(part.on&&part.h>1) yield part
    for(const stop of near()) for(const gun of stop.guns||[]) if(gun.alive) yield gun
  }
  // Only firewalls close by matter for a step.
  const near = () => events.stops().filter(stop=>stop.from!=null&&stop.at>p.s-20&&stop.from<p.s+260)

  /* Flying bugs */

  const bugs = Array.from({length:16},(_,i)=>{
    const mesh = makeBug(), wings = [-1,1].map(side=>{
      const wing = new T.Mesh(new T.CircleGeometry(.8,14).scale(1,.42,1).rotateX(-Math.PI/2).translate(side*.8,0,0),
        new T.MeshBasicMaterial({color:'#cfe9ff',transparent:true,opacity:.45,side:T.DoubleSide,depthWrite:false}))
      wing.position.set(side*.25,.72,-.1)
      mesh.add(wing)
      return wing
    })
    for(const side of [-1,1]) box(mesh,lamp('#ff4636',2.2),side*.2,.45,.52,.14,.14,.05)
    mesh.scale.setScalar(1.55)
    // A clone: a white box with a dark visor. All of them are the same, that is the problem.
    const shapes = [...mesh.children], clone = new T.Group()
    box(clone,metal('#e6ebef',.35,.15),0,.6,0,1.15,1.05,1); box(clone,metal('#11151a',.3,.4),0,.58,.5,.98,.82,.06); box(clone,lamp('#ff4fa0',2.2),0,.76,.55,.8,.15,.05); box(clone,lamp('#ff4fa0',2.2),0,.46,.55,.15,.46,.05)
    const shine = new T.Sprite(new T.SpriteMaterial({map:glow,color:'#ff4fa0',transparent:true,opacity:.42,depthWrite:false,blending:T.AdditiveBlending}))
    shine.position.y = .5; shine.scale.setScalar(4.2); clone.add(shine)
    box(clone,metal('#8b97a3',.4,.5),0,1.22,0,.28,.24,1.04)
    for(const side of [-1,1]){ box(clone,metal('#aeb8c2',.4,.3),side*.72,.5,-.1,.26,.5,1.1); box(clone,lamp('#39d8ff',2.2),side*.72,.5,-.68,.18,.18,.06) }
    clone.scale.setScalar(1.35)
    clone.visible = false
    mesh.add(clone)
    mesh.visible = false
    root.add(mesh)
    return {on:false,mesh,clone,shapes,wings,s:0,u:0,h:0,vs:0,vu:0,age:0,i,shot:0,form:'vee',slot:0}
  })
  function release(wave){
    const middle = (Math.random()-.5)*8, h = 8+Math.random()*6
    const free = bugs.filter(b=>!b.on)
    for(let k=0;k<wave.size;k++){
      const bug = free[k]
      if(!bug) return
      const grid = wave.form==='grid', row = grid?k%4-1.5:Math.ceil(k/2)*(k%2?1:-1)
      bug.clone.visible = grid
      for(const part of bug.shapes) part.visible = !grid
      Object.assign(bug,{on:true,age:0,out:0,face:0,form:wave.form,slot:row,middle,base:grid?5+(k>>2)*4.6:h,far:wave.form==='vee'?170+Math.abs(row)*9:150+k*16,
        s:p.s+170,u:middle,h:30,vs:0,vu:0,shot:1.2+(grid?k*7%8:k)*.5,mile:p.s})
    }
  }
  function moveBugs(dt,fighting,pace=1,leave=false){
    for(const bug of bugs){
      if(!bug.on) continue
      bug.age += dt
      const before = bug.u
      // A swarm lets the glider come close, stays ahead for a while and climbs away. Nobody disturbs the reading in
      // front of a firewall.
      const grid = bug.form==='grid', drop = smooth(bug.age/1.4), stay = grid?31:bug.form==='vee'?34+Math.abs(bug.slot)*4:30+(bug.slot+3)*7
      if(bug.age>8.5||leave&&drop===1) bug.out += dt
      const gone = bug.out>0
      bug.far = gone?bug.far+dt*60:ease(bug.far,stay,.95,dt)
      const sway = Math.sin(bug.age*1.5+(bug.form==='line'?bug.slot*.8:0))
      bug.u = clamp(bug.middle*(grid?.4:1)+sway*(grid?2.4:6.5)+bug.slot*(bug.form==='vee'?2.9:grid?4.7:.4),-11.5,11.5)
      bug.h = mix(34,clamp(bug.base+Math.sin(bug.age*2.1+(grid?0:bug.slot))*(grid?1.6:2.6)+(bug.form==='vee'?Math.abs(bug.slot)*.8:0),2.5,20),drop)+bug.out*16
      bug.s = p.s+bug.far
      bug.vs = p.vs
      bug.vu = (bug.u-before)/dt
      if(bug.out>2){ bug.on = false; continue }
      bug.shot -= dt*pace
      if(fighting&&!gone&&drop===1&&bug.shot<0&&bug.far>18){ bug.shot = (grid?3.6:1.7)+Math.random()*1.3; spit(bug.s,bug.u,bug.h) }
      if(Math.abs(bug.far)<2&&Math.hypot(bug.u-p.u,bug.h-p.h)<2.1){ squash(bug); hurt('crash') }
    }
  }
  function squash(bug){
    bug.on = false
    explode(at(bug.s,bug.u,bug.h,spot),bug.form==='grid'?'#ff4fa0':'#d06be0',1)
    events.killed(50,bug.form==='grid'?t('Klon gelöscht','Clone deleted'):t('Bug behoben','Bug fixed'))
  }
  // A piece of spam flies to where the glider will be.
  function spit(s,u,h){
    const way = Math.max(.25,(s-p.s)/(p.vs+62))
    shoot(spam,s,u,h,-62,(p.u+p.vu*way*.45-u)/way,(p.h+state.vh*way*.45-h)/way,3)
    sound.spam()
  }

  /* The worm: it drills through the walls ahead of the glider. Every segment has to be hit once. */

  const SEGMENTS = 11
  const worm = {on:false,t:0,out:0,shot:0,far:0,left:0,parts:[],node:new T.Group()}
  root.add(worm.node)
  {
    const skin = metal('#4a2a38',.42,.35), plate_ = metal('#7d3a4c',.4,.3), hotSpot = lamp('#ff5a6e',2.4), jaw = metal('#d8c8b0',.4,.2)
    for(let i=0;i<SEGMENTS;i++){
      const node = new T.Group(), size = i?2.5-i*.13:2.9
      const ball = new T.Mesh(new T.SphereGeometry(size,16,12).scale(1,1,1.12),skin), ring = new T.Mesh(new T.TorusGeometry(size*.98,size*.2,8,20),plate_)
      node.add(ball,ring)
      const glows = new T.Group()
      for(let k=0;k<6;k++){ const a = k/6*Math.PI*2; box(glows,hotSpot,Math.cos(a)*size*1.06,Math.sin(a)*size*1.06,size*.36,.42,.42,.7).rotation.z = a }
      node.add(glows)
      if(!i){
        // The head looks back at the glider.
        for(let k=0;k<7;k++){ const a = k/7*Math.PI*2, tooth = new T.Mesh(new T.ConeGeometry(.42,2.2,6).rotateX(Math.PI/2),jaw); tooth.position.set(Math.cos(a)*1.7,Math.sin(a)*1.7,3.2); tooth.rotation.set(Math.sin(a)*.4,-Math.cos(a)*.4,0); node.add(tooth) }
        const throat = new T.Mesh(new T.CircleGeometry(1.7,20),lamp('#ff3a20',1.6)); throat.position.z = 3.05; node.add(throat)
        for(const x of [-1,1]) box(node,lamp('#ffd873',3),x*1.35,1.9,2.1,.5,.34,.4)
      }
      worm.node.add(node)
      worm.parts.push({on:false,node,glows,size,s:0,u:0,h:0,vu:0,vs:0,i})
    }
    worm.node.visible = false
  }
  function wake(){
    Object.assign(worm,{on:true,t:0,out:0,shot:2.4,far:85,left:SEGMENTS})
    for(const part of worm.parts) part.on = true
    sound.blast(.8)
    state.shake = 1.1
    events.radio('worm')
  }
  function moveWorm(dt,fighting,pace,leave){
    if(!worm.on) return
    worm.t += dt
    if(leave||worm.t>26) worm.out += dt
    worm.far = worm.out?worm.far+dt*70*worm.out:ease(worm.far,23+Math.sin(worm.t*.7)*5,2,dt)
    const wild = 1+(SEGMENTS-worm.left)/SEGMENTS*.7, rise = smooth(worm.t/1.6)
    let n = 0
    for(const part of worm.parts){
      if(!part.on) continue
      // Every segment follows the head a moment later. The curve leads out of the floor and back into it.
      const q = worm.t*1.05*wild-n*.215, before = part.u
      part.s = p.s+worm.far+n*4.3
      part.u = Math.sin(q*1.13)*9.5+Math.sin(q*2.3)*1.8
      part.h = mix(-9,10.5+Math.sin(q*1.7+1)*9,rise)-Math.max(0,worm.out)**2*22
      part.vu = clamp((part.u-before)/Math.max(dt,.001),-30,30)
      part.vs = p.vs
      if(!n){
        worm.shot -= dt*pace
        if(fighting&&!worm.out&&worm.shot<0&&part.h>2){
          worm.shot = 1.9
          for(const side of [-1,0,1]) spit(part.s-2,part.u+side*1.6,part.h+Math.abs(side))
        }
      }
      n++
    }
    if(worm.out>1.7) worm.on = false
  }
  function hitWorm(part){
    part.on = false
    worm.left--
    explode(at(part.s,part.u,part.h,spot),'#ff5a6e',1.5)
    if(worm.left){ events.killed(40,t('Segment isoliert','Segment isolated')); return }
    worm.on = false
    explode(at(part.s+4,part.u,part.h,spot),'#ffd873',3.4)
    state.shake = 1.2
    events.killed(400,t('Wurm entfernt','Worm removed'))
    events.radio('wormed')
  }
  function drawWorm(){
    worm.node.visible = worm.on
    if(!worm.on) return
    let front = null
    for(const part of worm.parts){
      part.node.visible = part.on&&part.h>-6
      if(!part.on) continue
      at(part.s,part.u,part.h,part.node.position)
      // The first one looks at the glider, everybody else at the one in front.
      part.node.lookAt(front||at(p.s,p.u,p.h,spot))
      part.node.rotateZ(worm.t*.8+part.i*.5)
      const beat = 1+Math.sin(time.value*9-part.i*.7)*.07
      part.node.scale.setScalar(beat*1.25)
      front = part.node.position
    }
  }

  /* The race: three rivals with two engines each, and rings that give a push */

  const rivals = ['#ff5a3c','#6affc0','#b18cff'].map((color,i)=>{
    const node = new T.Group(), coat = metal(color,.45,.35), dark = metal('#2a2f35',.5,.5), pale = metal('#e4e8ea',.4,.3), burn = lamp('#ffb45a',2.4)
    for(const x of [-1.5,1.5]){
      const engine = new T.Mesh(new T.CylinderGeometry(.62,.5,3.6,14).rotateX(Math.PI/2),coat)
      engine.position.set(x,.2,-3.4); node.add(engine)
      const add = (shape,material,y,z) => { const part = new T.Mesh(shape,material); part.position.set(x,y,z); node.add(part); return part }
      add(new T.ConeGeometry(.42,1.1,14).rotateX(-Math.PI/2),pale,.2,-5.35)
      for(const [z,r] of [[-4.5,.66],[-2.3,.6]]) add(new T.CylinderGeometry(r,r,.34,14).rotateX(Math.PI/2),pale,.2,z)
      add(new T.TorusGeometry(.5,.09,6,16),dark,.2,-1.62)
      for(let k=0;k<3;k++){ const a = Math.PI/2+k*Math.PI*2/3, fin = box(node,coat,x+Math.cos(a)*.86,.2+Math.sin(a)*.86,-2.5,.07,.8,1.3); fin.rotation.z = a-Math.PI/2 }
      const mouth = new T.Mesh(new T.TorusGeometry(.6,.12,6,16),dark); mouth.position.set(x,.2,-5.2); node.add(mouth)
      box(node,burn,x,.2,-1.58,.6,.6,.08); box(node,dark,x*.62,.1,-.2,.07,.07,3)
      const jet = new T.Sprite(new T.SpriteMaterial({map:glow,color:'#ff9a4a',transparent:true,opacity:.8,depthWrite:false,blending:T.AdditiveBlending}))
      jet.position.set(x,.2,-1.2); jet.scale.setScalar(2.4); node.add(jet)
    }
    // A thread of light holds the engines together.
    box(node,lamp('#c08bff',2.6),0,.2,-3.9,2.4,.07,.07)
    // The seat: a small boat with a glass hood, a stripe and two fins
    const boat = new T.Mesh(new T.CylinderGeometry(.42,.86,2.9,10).rotateX(-Math.PI/2),coat), hood = new T.Mesh(new T.SphereGeometry(.56,14,10).scale(1,.8,1.5),metal('#10202c',.12,.7)), tail = new T.Mesh(new T.CylinderGeometry(.6,.74,.3,10).rotateX(Math.PI/2),dark)
    boat.position.set(0,0,1.6); boat.scale.y = .72; hood.position.set(0,.42,1.3); tail.position.set(0,0,3.1)
    node.add(boat,hood,tail)
    box(node,pale,0,.46,2.5,.22,.18,1); box(node,lamp('#ff5a3c',2.4),0,0,3.27,.7,.14,.05)
    for(const x of [-1,1]) box(node,coat,x*.8,.36,2.6,.07,.7,.9).rotation.z = -x*.5
    node.visible = false
    root.add(node)
    node.scale.setScalar(1.35)
    return {node,i,on:false,s:0,u:0,h:0,v:0,roll:0,passed:false}
  })
  let raced = null
  function startRace(stop){
    raced = stop
    stop.beaten = 0
    rivals.forEach((r,i)=>Object.assign(r,{on:true,passed:false,side:0,s:p.s+15+i*9,u:(i-1)*7,h:8+i*3.5,v:p.vs+4,age:i}))
    sound.boost()
  }
  function moveRace(dt,stop){
    if(!raced) return
    const over = stop!==raced||raced.at-p.s<READ
    for(const r of rivals){
      if(!r.on) continue
      r.age += dt
      const gap = r.s-p.s
      // They keep close, so the race stays open until the glider has thrust.
      const wish = over?120:clamp(OPEN[0]+3+r.i*2-(gap-20)*.3,15,OPEN[1]+12)
      r.v = ease(r.v,wish,1.4,dt)
      r.s += r.v*dt
      const before = r.u
      r.u = Math.sin(r.age*.8+r.i*2.1)*8.6
      r.h = 9+r.i*2.6+Math.sin(r.age*1.3+r.i)*3.4
      // Side by side there is always room for the glider and the camera behind it.
      const beside = smooth(1-Math.max(0,Math.abs(gap+5)-9)/20)
      if(beside>0) r.u = mix(r.u,(r.side ||= r.u<p.u?-1:1)<0?Math.min(r.u,p.u-6.5):Math.max(r.u,p.u+6.5),beside)
      else r.side = 0
      r.roll = clamp((before-r.u)/Math.max(dt,.001)*.06,-.8,.8)
      if(!r.passed&&gap<-2){ r.passed = true; raced.beaten++; sound.pass(); events.killed(80,t('Überholt','Overtaken')); if(raced.beaten===3) events.radio('won') }
      if(gap>230||gap<-60) r.on = false
    }
    for(const ring of raced.rings||[]) if(!ring.taken&&p.s>ring.s){
      ring.taken = true
      if(p.s-ring.s<6&&Math.hypot(p.u-ring.u,p.h-ring.h)<4.6){
        ring.won = true
        p.boost = 1.1
        state.kick = .4
        sound.boost()
        events.killed(30,t('Schub','Boost'))
      }
    }
    if(over&&!rivals.some(r=>r.on)) raced = null
  }

  /* The two that fly along */

  function moveWings(dt,stops){
    const next = stops.find(stop=>!stop.solved)
    for(const wing of wings){
      if(!wing.on) continue
      wing.age += dt
      if(wing.back){
        // ICMP overtakes with a roll and climbs out of the trench.
        wing.far += dt*46
        wing.s = p.s+wing.far
        wing.u += dt*3
        wing.h += dt*Math.max(0,wing.far-12)*.34
        wing.roll = -smooth((wing.far-8)/42)*Math.PI*2
        if(wing.far>170) wing.on = false
        continue
      }
      const first = next?.leg==='start', udp = wing.name==='UDP'
      // Over the firewall, not through it. ICMP stays above the trench for good.
      const high = first?next.at-p.s<150:!udp||p.s<next.from+4
      const before = wing.u
      wing.far = ease(wing.far,udp&&!first?44:13+Math.sin(wing.age*.7+wing.side)*4,.9,dt)
      wing.s = p.s+wing.far
      wing.u = ease(wing.u,wing.side*(high?10:7.4)+p.u*.25+Math.sin(wing.age*1.1+wing.side*2)*1.6,1.8,dt)
      wing.h = ease(wing.h,high?33+wing.side*2:9.5+Math.sin(wing.age*1.6+wing.side)*2.4,high?1.5:2.2,dt)
      wing.roll = clamp((before-wing.u)/dt*.05,-.7,.7)
      if(wing.age>4.2&&!wing.spoke){ wing.spoke = true; if(udp) events.radio('udp','packet') }
      if(!udp&&wing.age>9&&!wing.pinged){ wing.pinged = true; events.radio('icmp','packet') }
      if(!first&&!udp&&(track.inside(wing.s)>.05||next?.kind==='core')) wing.on = false
      if(udp&&!first&&!high){
        // The first obstacle, or simply bad luck
        const thing = next.things.find(thing=>Math.abs(thing.s-wing.s)<2)
        if(thing||p.s>next.from+120){
          wing.on = false
          explode(at(wing.s-2,wing.u,wing.h,spot),wing.color,1.7)
          events.radio('lost')
        }
      }
    }
  }

  // On the last approach a bug fires from behind, until ICMP comes back and gets rid of it.
  function hunt(stop,left,dt){
    if(left>TAIL_START||stop.hunt>1) return
    if(!stop.hunt){ stop.hunt = 1; state.tail = .5; events.radio('hunt') }
    if(left<TAIL_END){
      stop.hunt = 2
      explode(at(p.s+1,p.u-6.5,p.h+3.4,spot),'#d06be0',1.8)
      Object.assign(wings[1],{on:true,back:true,far:-9,s:p.s-9,u:p.u+5.5,h:p.h+4,roll:0})
      events.radio('saved','packet')
      return
    }
    state.tail -= dt
    if(state.tail>0) return
    state.tail = .24+Math.random()*.3
    // Most shots miss by a little. Every third one is aimed at where the glider is right now.
    const well = Math.random()<.34, side = Math.random()<.5?-1:1
    const u = p.u+(well?0:side*(2+Math.random()*2.4)), h = p.h+(well?0:(Math.random()-.4)*3.4)
    const from = {u:u+side*2.6,h:h+2.4}, way = .125
    shoot(spam,p.s-11.6,from.u,from.h,p.vs+96,(u-from.u)/way,(h-from.h)/way*.5,.5)
    sound.spam()
  }

  /* While the packet walks, two gliders with a bug behind them race past the firewalls beside the path */

  const race = {t:-1,wait:4,way:1,side:1,s:0,shot:0}
  function runRace(dt){
    if(race.t<0){
      race.wait -= dt
      if(race.wait>0) return
      Object.assign(race,{t:0,way:Math.random()<.5?1:-1,side:Math.random()<.65?1:-1,s:p.s,shot:0,heard:false,done:false})
    }
    race.t += dt
    const {way,t:now} = race, first = race.s+(way>0?-45+now*66:340-now*66), hunter = bugs.at(-1)
    wings.forEach((wing,k)=>{
      const before = wing.u
      Object.assign(wing,{on:true,way,s:first-way*k*15,
        u:race.side*(13.4+k*4)+Math.sin(now*1.9+k*2)*1.4,h:3+k*5+Math.sin(now*1.6+k*2)*2.6})
      wing.roll = clamp((before-wing.u)/Math.max(dt,.001)*.05*way,-1,1)
    })
    if(!race.heard&&(first-p.s)*way>0){ race.heard = true; sound.pass() }
    if(!race.done){
      const prey = wings[1]
      Object.assign(hunter,{on:true,age:now,s:prey.s-way*30,u:prey.u*.85+Math.sin(now*4)*2,h:prey.h+1.5,vu:0,face:way>0?Math.PI:0})
      race.shot -= dt
      if(race.shot<0){
        race.shot = .22
        shoot(spam,hunter.s,hunter.u,hunter.h,way*230,(prey.u-hunter.u)*2+(Math.random()-.5)*16,(prey.h-hunter.h)*2+(Math.random()-.5)*14,.9)
      }
      if(now>(way>0?3.4:2.7)){
        race.done = true
        hunter.on = false
        explode(at(hunter.s,hunter.u,hunter.h,spot),'#d06be0',2.4,.3)
      }
    }
    if(now>6.4) endRace()
  }
  function endRace(){
    if(race.t<0) return
    race.t = -1
    race.wait = 7+Math.random()*5
    for(const wing of wings) wing.on = false
    bugs.at(-1).on = false
  }

  /* Explosions */

  const blasts = Array.from({length:7},()=>{
    const flash = new T.Sprite(new T.SpriteMaterial({map:glow,transparent:true,depthWrite:false,blending:T.AdditiveBlending}))
    const ring = new T.Mesh(new T.RingGeometry(.8,1,40),new T.MeshBasicMaterial({transparent:true,depthWrite:false,side:T.DoubleSide,blending:T.AdditiveBlending}))
    flash.visible = ring.visible = false
    root.add(flash,ring)
    return {flash,ring,age:9,size:1}
  })
  let nextBlast = 0
  function explode(where,color,size,loud=1){
    const blast = blasts[nextBlast++%blasts.length]
    Object.assign(blast,{age:0,size})
    blast.flash.material.color.set('#ffd9a0').multiplyScalar(2.6)
    blast.ring.material.color.set(color).multiplyScalar(2)
    blast.flash.position.copy(where)
    blast.ring.position.copy(where)
    burst(where.x,where.y,where.z,color,Math.round(26*size),13)
    burst(where.x,where.y,where.z,'#ffb45a',Math.round(14*size),9)
    sound.blast(loud)
  }

  /* Things of one leg and its firewall */

  const brick = new T.BoxGeometry(1,.94,1.5)
  function rows(group,holes,wideness,top){
    const spots = []
    for(let row=0;row*.96<top;row++){
      const y = row*.96+.48, cuts = holes.filter(d=>Math.abs(y-d.h)<d.t/2).sort((a,b)=>a.u-b.u)
      let from = -wideness
      for(const [i,to] of [...cuts.map(d=>d.u-d.w/2),wideness].entries()){
        for(let x=from,k=0;x<to-.01;k++){
          const size = Math.min(k===0&&row%2?1.05:2.1,to-x)
          spots.push([x+size/2,y,size])
          x += size
        }
        if(cuts[i]) from = cuts[i].u+cuts[i].w/2
      }
    }
    const wall = new T.InstancedMesh(brick,brickMaterial,spots.length)
    spots.forEach(([x,y,size],n)=>{
      place.position.set(x,y,0)
      place.scale.set(size-.06,1,1)
      place.updateMatrix()
      wall.setMatrixAt(n,place.matrix)
      wall.setColorAt(n,brickColors[(n*7+Math.floor(y))%brickColors.length])
    })
    place.scale.setScalar(1)
    group.add(wall)
  }
  // Who wants to talk to whom, in two lines
  function addRoute(group,stop,y){
    [`→ ${stop.link.b.name}`,stop.link.a.name].forEach((text,k)=>{
      const line = plate(text,3.4,38,{size:64,maxWidth:1500})
      line.position.set(0,y+k*3.5,1.1)
      group.add(line)
    })
  }
  function buildGate(stop){
    const group = new T.Group()
    group.position.set(stop.x,stop.level,-stop.at)
    rows(group,stop.doors,CLEAR+2.4,DEPTH)
    box(group,metal('#3a4246'),0,DEPTH+.4,0,CLEAR*2+6,.8,2.2)
    box(group,lamp('#ffbb58',1.6),0,DEPTH+.4,1.12,CLEAR*2+6,.14,.05)
    addRoute(group,stop,DEPTH+2.8)
    const signs = []
    const fields = stop.doors.map(door=>{
      const {u,h,w,t:tall} = door
      for(const side of [-1,1]){
        box(group,metal('#1d2225'),u+side*(w/2+.12),h,0,.36,tall+.5,1.8)
        box(group,metal('#1d2225'),u,h+side*(tall/2+.12),0,w+.5,.36,1.8)
        box(group,lamp('#dfe7ea',1.5),u+side*(w/2+.12),h,.93,.14,tall+.3,.05)
        box(group,lamp('#dfe7ea',1.5),u,h+side*(tall/2+.12),.93,w+.3,.14,.05)
      }
      const field = new T.Mesh(new T.PlaneGeometry(w,tall),makeField('#8fb4c4'))
      field.position.set(u,h,.2)
      field.userData.own = true
      const label = portSign(door.label,w,tall)
      label.position.set(u,h,.3)
      signs.push(label)
      group.add(field,label)
      return field
    })
    return {group,fields,signs}
  }

  const eyeMaterial = new T.ShaderMaterial({
    uniforms:{time,power:{value:0}},
    vertexShader:`varying vec2 vP;void main(){vP=position.xy/8.6;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader:`uniform float time,power;varying vec2 vP;
      ${NOISE}
      void main(){
        float r=length(vP),turn=time*.5+2.6/(r+.35);
        vec2 q=mat2(cos(turn),-sin(turn),sin(turn),cos(turn))*vP;
        float fire=clouds(vec3(q*3.4,time*.7)),rays=clouds(vec3(q/max(r,.05)*2.6,r*2.-time*1.7));
        float heat=smoothstep(.18,.85,fire*.65+rays*.5)*(1.05-r*.55)+.75*exp(-r*r*16.)+.35*smoothstep(.86,.98,r);
        vec3 cold=mix(vec3(.35,.02,.01),vec3(1.,.34,.08),heat)+vec3(1.,.75,.4)*heat*heat*heat;
        vec3 warm=mix(vec3(.01,.22,.12),vec3(.2,1.,.55),heat)+vec3(.7,1.,.85)*heat*heat*heat;
        gl_FragColor=vec4(mix(cold,warm,power)*(.25+heat*(1.1+power*.5))*(1.-1.6*power*(1.-power)),1.);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`
  })
  // The core at the end: a reactor and three network sockets
  function buildCore(stop){
    const group = new T.Group(), wide = 34, tall = 50
    group.position.set(stop.x,stop.level,-stop.at)
    box(group,trench.steel,0,tall/2-2,-5,wide*2,tall,8)
    for(const side of [-1,1]){
      box(group,trench.steel,side*24,tall/2,-.2,5,tall+4,4)
      box(group,lamp('#4ee08a',1.5),side*21.3,tall/2,1.9,.25,tall-8,.2)
    }
    eyeMaterial.uniforms.power.value = 0
    const eye = new T.Mesh(new T.CircleGeometry(8.6,64),eyeMaterial)
    eye.position.set(0,13,-.7)
    eye.userData.own = 'shape'
    group.add(eye)
    const rings = [9.4,10.8].map((r,k)=>{
      const ring = new T.Mesh(new T.TorusGeometry(r,k?.28:.5,10,64),k?lamp('#ffbb58',1.5):metal('#59646a',.4,.6))
      ring.position.set(0,13,-.4)
      ring.userData.own = 'shape'
      for(let i=0;i<6;i++){
        const a = i*Math.PI/3
        box(ring,metal('#8b979d',.4,.5),Math.cos(a)*r,Math.sin(a)*r,.2,1.3,1.3,1).rotation.z = a
      }
      group.add(ring)
      return ring
    })
    addRoute(group,stop,43)
    const signs = []
    const sockets = stop.doors.map(door=>{
      const socket = new T.Group()
      socket.position.set(door.u,door.h,0)
      const frame = metal('#d7dde0',.45,.2), dark = metal('#0b0e10',.8,.1)
      box(socket,frame,0,3.9,0,10.6,1.4,2.4)
      box(socket,frame,0,-4,0,10.6,1.6,2.4)
      for(const side of [-1,1]) box(socket,frame,side*4.5,0,0,1.6,8,2.4)
      box(socket,dark,0,0,-1,8,7,.4)
      // The notch for the latch and the eight contacts make it a network socket.
      for(const side of [-1,1]) box(socket,frame,side*2.75,-2.6,.2,2.1,1.4,2)
      for(let i=0;i<8;i++) box(socket,metal('#e8b84a',.3,.8),-2.45+i*.7,2.65,.1,.3,1.1,1.9)
      const leds = [-1,1].map(side=>box(socket,lamp('#ff4d3d',2),side*4.1,3.95,1.25,1.3,.65,.1))
      const label = portSign(door.label,11,6.8)
      label.position.set(0,8.4,1.2)
      signs.push(label)
      const field = new T.Mesh(new T.PlaneGeometry(7.4,6.4),makeField('#8fb4c4'))
      field.position.z = .9
      field.userData.own = true
      socket.add(label,field)
      group.add(socket)
      return {socket,leds,field}
    })
    return {group,fields:sockets.map(s=>s.field),signs,eye,rings,sockets}
  }

  const hot = lamp('#ff4636',2.8)
  const gunBase = new T.CylinderGeometry(1.5,1.9,1.1,14), gunHead = new T.SphereGeometry(1.15,16,10)
  // The obstacles and guns of the way to a firewall
  function buildLeg(stop){
    const group = new T.Group()
    const things = stop.things.map(thing=>{
      const holder = new T.Group()
      holder.position.set(centre(thing.s),height(thing.s),-thing.s)
      holder.rotation.set(0,heading(thing.s),0)
      group.add(holder)
      if(thing.fan){
        const rotor = new T.Group()
        rotor.position.y = FAN_H
        for(let k=0;k<3;k++){
          const blade = new T.Group()
          blade.rotation.z = k*Math.PI*2/3
          box(blade,trench.steel,10.5,0,0,21,BLADE*2,1.1).rotation.x = .18
          for(const side of [-1,1]) box(blade,trench.hazard,10.5,side*(BLADE-.3),.62,21,.6,.12)
          rotor.add(blade)
        }
        const hub = new T.Mesh(new T.CylinderGeometry(2.6,3,2.6,20).rotateX(Math.PI/2),metal('#59646a',.4,.6))
        hub.userData.own = 'shape'
        box(hub,hot,0,0,1.4,1.4,1.4,.1)
        rotor.add(hub)
        holder.add(rotor)
        return {rotor}
      }
      if(thing.legs){
        // The legs belong to a machine that stands above the trench.
        if(!thing.walker) return {hidden:true}
        const beast = trench.makeWalker(38)
        beast.node.position.z = -8.4
        beast.node.rotation.y = 0
        holder.add(beast.node)
        return {beast}
      }
      const parts = thing.boxes(0).map(()=>{
        const part = {body:box(holder,thing.light?hot:trench.steel,0,0,0,1,1,1),strips:[]}
        if(!thing.light) for(let k=0;k<4;k++) part.strips.push(box(holder,trench.hazard,0,0,0,1,1,1))
        return part
      })
      return {parts}
    })
    const guns = stop.guns.map(gun=>{
      const node = new T.Group(), head = new T.Group(), wide = track.wide(gun.s)
      gun.u = gun.side*(wide-2.6)
      node.position.set(centre(gun.s)+gun.u+gun.side*1.4,height(gun.s)+gun.h,-gun.s)
      const base = new T.Mesh(gunBase,metal('#59646a',.5,.5))
      base.rotation.z = gun.side*Math.PI/2
      base.position.x = gun.side*.6
      head.add(new T.Mesh(gunHead,metal('#c4483a',.5,.3)))
      for(const side of [-1,1]) box(head,metal('#2a3034',.4,.6),side*.42,0,1.5,.26,.26,2.2)
      for(const side of [-1,1]) box(head,hot,side*.42,0,2.62,.2,.2,.08)
      const letter = plate('@',1.1,1.4,{size:64,background:null,color:'#ffe3df'})
      letter.position.set(0,1.45,0)
      head.add(letter)
      node.add(base,head)
      group.add(node)
      return {node,head}
    })
    const rings = (stop.rings||[]).map(ring=>{
      const mesh = new T.Mesh(ringShape,lamp('#3fe0cf',2.2))
      mesh.position.set(centre(ring.s)+ring.u,height(ring.s)+ring.h,-ring.s)
      mesh.rotation.y = heading(ring.s)
      group.add(mesh)
      return mesh
    })
    return {group,things,guns,rings}
  }
  const ringShape = new T.TorusGeometry(4.4,.24,8,40)
  ringShape.userData = {keep:true}
  function poseThing(thing,{rotor,parts,beast,hidden}){
    if(hidden) return
    if(beast){
      const {shift,phase} = thing.walker, now = clock*.62+phase
      beast.node.position.x = shift(clock)
      // One leg after the other is lifted a little, so it really walks.
      beast.legs.forEach(({leg,shin,phase:own},k)=>{ const a = Math.max(0,Math.sin(now*4+own)); leg.rotation.x = -a*.10; shin.rotation.x = a*.16; leg.position.y = beast.hip ??= leg.position.y; leg.position.y = beast.hip+a*1.2 })
      beast.head.rotation.set(.32,Math.sin(clock*.7+phase)*.3,0)
      beast.body.rotation.z = Math.cos(now)*.03
      return
    }
    if(rotor){ rotor.rotation.z = thing.turn(clock); return }
    thing.boxes(clock).forEach(([u,h,w,tall],k)=>{
      const {body,strips} = parts[k]
      body.position.set(u,h,0)
      body.scale.set(w,tall,thing.light?.5:3)
      if(!strips.length) return
      // Glowing edges, so the shape is clear from far away
      const cap = Math.min(w,2*track.wide(thing.s))
      const edge = .85
      strips.forEach((strip,n)=>{
        const flat = n<2, way = n%2?1:-1
        strip.position.set(flat?u:u+way*(w-edge)/2,flat?h+way*(tall-edge)/2:h,1.5)
        strip.scale.set(flat?cap:edge,flat?edge:tall,flat?.12:.1)
      })
    })
  }

  /* The plug that is fired into the port, with its cable */

  const plug = new T.Group()
  {
    // Eight wires shine through the clear body and end in gold contacts. The boot has the colour of the cable.
    const clearBody = new T.MeshStandardMaterial({color:'#e4f6f8',roughness:.12,metalness:.1,transparent:true,opacity:.36,depthWrite:false})
    const wires = ['#ffd9b0','#ff8a2a','#cdf5d8','#3f8cff','#cfe0ff','#35c878','#e8d3c0','#8a5a33']
    wires.forEach((color,i)=>{
      box(plug,metal(color,.5,0),-.56+i*.16,.1,.05,.12,.12,1.9)
      box(plug,metal('#e8b84a',.25,.9),-.56+i*.16,.42,-.75,.08,.36,.75)
    })
    box(plug,metal('#dfe7ea',.35,.1),0,-.72,.3,.42,.1,1.7).rotation.x = -.14
    box(plug,metal('#35c878',.55,0),0,-.02,1.55,.9,.76,.9)
    for(let k=0;k<3;k++) box(plug,metal('#1f8a52',.6,0),0,-.02,1.28+k*.3,.98,.84,.12)
    box(plug,clearBody,0,0,0,1.5,1.15,2.3)
    plug.visible = false
    root.add(plug)
  }
  const cable = new T.Mesh(new T.CylinderGeometry(1,1,1,10,1,true).rotateX(Math.PI/2),lamp('#4ee08a',1.5))
  cable.visible = false
  root.add(cable)

  /* One step of the flight */

  const mission = () => events.mission()
  function hurt(kind){
    if(p.hurt>0||state.spin>0&&kind==='spam') return
    p.hurt = .9
    state.shake = 1
    if(kind==='crash') p.vs *= .35
    if(kind==='spam') p.vs *= .8
    sound[kind==='spam'?'hit':'crash']()
    at(p.s,p.u,p.h,spot)
    burst(spot.x,spot.y,spot.z,kind==='spam'?'#ff4636':'#ffb45a',22,9)
    events.hurt(COST[kind],kind)
  }
  // Back far enough to look at the ports again and to choose another one
  function bounce(){
    p.vs = -82
    p.hurt = Math.max(p.hurt,.55)
    p.boost = 0
    state.shake = 1
  }
  const limits = s => {
    const m = mission(), stop = events.stops()[track.near(s)]
    const side = m?track.wide(s)-3:10
    if(m) return {side,low:1.5,high:track.rim(s)-height(s)-2.8}
    // When exploring, the glider passes over the brick wall. The shield above it opens.
    const over = smooth((17-Math.abs(s-stop.at))/7)
    return {side,low:1.6+over*5,high:17}
  }
  function step(dt){
    const m = mission(), stops = events.stops()
    clock += dt
    p.boost = Math.max(0,p.boost-dt)
    p.hurt = Math.max(0,p.hurt-dt)
    state.spin = Math.max(0,state.spin-dt)
    state.cool -= dt
    state.burstFire = Math.max(0,state.burstFire-dt)
    state.kick = Math.max(0,state.kick-dt)
    if(state.cine) return cinema(dt)
    if(state.board>0) return board(dt)
    if(m?.phase==='over'){
      // The run is lost. The glider rolls out in front of whatever comes next.
      const stop = stops.find(q=>!q.solved)
      p.vs = ease(p.vs,0,1.4,dt)
      p.s = Math.min(p.s+p.vs*dt,Math.max(p.s,(stop?.at??Infinity)-12))
      p.vu = ease(p.vu,0,3,dt)
      p.y = height(p.s)+p.h
      moveBugs(dt,false)
      moveShots(dt)
      return
    }
    const free = !m||m.phase==='run'
    // A slow glider is no easier prey: everybody shoots as often per metre as at the usual speed.
    const pace = clamp(p.vs/CRUISE,.4,1)
    // A key moves the stick, not the glider: it sets in and lets go softly.
    const right = state.turn = ease(state.turn,free?keys.has('d')-keys.has('a'):0,14,dt), up = state.climb = ease(state.climb,free?keys.has('w')-keys.has('s'):0,14,dt), thrust = keys.has('shift')
    const goal = m&&stops.find(stop=>!stop.solved), left = goal?goal.at-p.s:Infinity
    const gear = (state.pro?1:0)+(thrust?1:0)
    // The first time Ziggy says why it gets slower.
    if(!state.taught&&!gear&&goal?.kind==='fly'&&left<READ){ state.taught = true; events.radio('slow') }
    let speed = (m?OPEN:TOUR)[gear]
    if(track.inside(p.s)>.5) speed += TUNNEL[gear]
    if(goal?.kind==='core'&&left<CORE_START+20) speed = CORE[gear]
    // Without thrust the glider rolls out more and more on the way to a firewall.
    else if(left<READ) speed = gear?GATE[gear]:clamp(left*.14,GATE[0],speed)
    if(p.boost>0) speed = gear?m?98:58:speed+p.boost*(m?50:30)
    p.vs = ease(p.vs,speed,p.vs<speed?p.vs<0?1.45:p.boost>0?5:1.7:1.9,dt)
    // Bends push the glider outwards.
    const bend = (lane(p.s+6)-2*lane(p.s)+lane(p.s-6))/36
    const agile = gear?1:.62+clamp((p.vs-8)/70,0,.2)
    p.vu = ease(p.vu,right*25*agile-bend*p.vs*p.vs*.35+(state.spin>0?state.spinWay*16:0),7,dt)
    state.vh = ease(state.vh,up*21*agile,7,dt)
    // An opened port pulls the glider through, so nobody misses it by a hair.
    const open = m&&stops.find(stop=>stop.kind==='fly'&&stop.solved&&!stop.passed&&stop.at-p.s<16)
    if(open){
      const door = open.doors.find(d=>d.right)
      p.vu = clamp((door.u-p.u)*9,-26,26)
      state.vh = clamp((door.h-p.h)*9,-26,26)
    }
    const s = p.s+p.vs*dt, {side,low,high} = limits(s)
    let u = p.u+p.vu*dt, h = p.h+state.vh*dt
    if(Math.abs(u)>side){
      if(Math.abs(p.vu)>9&&m){
        at(p.s,Math.sign(u)*(side+1.4),p.h,spot)
        burst(spot.x,spot.y,spot.z,'#ffd9a0',2,7)
        state.shake = Math.max(state.shake,.35)
      }
      u = clamp(u,-side,side)
      p.vu *= .4
    }
    if(h<low||h>high){ h = clamp(h,Math.min(p.h+dt*14,low),high); state.vh *= .4 }
    p.u = u
    p.h = h
    if(m) passGate(stops,s)
    else p.s = s
    if(m&&free) dodge(stops)

    if(goal?.kind==='core'&&free){ hunt(goal,left,dt*pace); aimAtCore(goal,left,dt) }
    else state.lock = null
    if((keys.has(' ')||state.burstFire>0)&&state.cool<=0&&free){ state.cool = .14; fire() }
    for(const stop of near()){
      if(!stop.told&&p.s>stop.from-8){ stop.told = true; trench.zone(stop.zone); if(!stop.worm) events.radio(stop.leg) }
      if(stop.worm&&!stop.worm.done&&p.s>stop.worm.s){ stop.worm.done = true; wake() }
      if(stop.race&&stop.told&&!stop.ran){ stop.ran = true; startRace(stop) }
      for(const wave of stop.waves) if(!wave.done&&p.s>wave.s-20){ wave.done = true; release(wave) }
      for(const gun of stop.guns){
        const far = gun.s-p.s
        if(!gun.alive||far<20||far>165||!free) continue
        gun.cool -= dt*pace
        if(gun.cool<0){ gun.cool = 1.25; spit(gun.s-2,gun.u-gun.side*1.4,gun.h) }
      }
    }
    if(!m){
      state.wave -= dt
      if(state.wave<0){ state.wave = 13; release({size:3,form:Math.random()<.5?'vee':'line'}) }
    }
    if(m) moveWings(dt,stops)
    moveBugs(dt,free,pace,goal?.kind==='fly'&&left<READ)
    moveWorm(dt,free,pace,goal?.kind==='fly'&&left<READ+40)
    moveRace(dt,goal)
    moveShots(dt)
    p.y = height(p.s)+p.h
    p.stride = 0
    if(!m) wrap(stops)
  }
  // Behind the last firewall of the tour the glider starts over at the first.
  function wrap(stops){
    if(p.s<stops.at(-1).at+60) return
    p.s = -40
    state.fresh = true
    events.flash()
  }
  // The last part before the next ports, where there is time to read them
  function reading(){
    const goal = mission()&&events.stops().find(stop=>!stop.solved), left = goal?goal.at-p.s:Infinity
    return left<(goal?.kind==='core'?CORE_START:READ)?{goal,left}:null
  }
  const inDoor = (stop,u,h,room) => stop.doors.findIndex(d=>Math.abs(u-d.u)<d.w/2-room&&Math.abs(h-d.h)<d.t/2-room*.4)
  function passGate(stops,s){
    const i = track.near(p.s), stop = stops[i], left = stop.at-p.s
    if(stop.kind!=='fly'||left<-.5||p.vs<=0){ p.s = s; return }
    const k = inDoor(stop,p.u,p.h,.7), door = stop.doors[k], mine = stop===stops.find(q=>!q.solved)
    // The right port opens just before the glider arrives.
    if(left<9.5&&mine&&door?.right&&mission().phase==='run') events.answer(i,k)
    if(stop.at-s>1.9){ p.s = s; return }
    if(stop.solved){
      p.s = s
      if(!stop.passed){ stop.passed = true; p.boost = .85; sound.boost(); state.kick = .5 }
      return
    }
    if(p.hurt>0&&p.vs<0) return
    if(k>=0&&!door.denied&&mine) events.answer(i,k)
    else{
      sound.crash()
      at(p.s+1,p.u,p.h,spot)
      burst(spot.x,spot.y,spot.z,'#ff8a5a',26,9)
      events.hurt(COST.wall,'wall')
    }
    bounce()
  }
  function dodge(stops){
    for(const stop of near()) for(const thing of stop.things){
      const far = Math.abs(thing.s-p.s)
      if(far>3) continue
      if(!thing.passed&&p.s>thing.s-1){ thing.passed = true; sound.pass() }
      if(far<2.1&&p.hurt<=0&&touches(thing,p.u,p.h,clock)) hurt('crash')
    }
  }
  function carryShots(dt){
    for(const set of [pings,spam]) for(const shot of set.items) if(shot.life>0){
      shot.life -= dt
      shot.s += shot.vs*dt; shot.u += shot.vu*dt; shot.h += shot.vh*dt
    }
  }
  function moveShots(dt){
    const close = near()
    carryShots(dt)
    for(const shot of pings.items){
      if(shot.life<=0) continue
      for(const bug of bugs) if(bug.on&&Math.abs(bug.s-shot.s)<2.6&&Math.hypot(bug.u-shot.u,bug.h+.4-shot.h)<2.1){ shot.life = 0; squash(bug); break }
      if(worm.on) for(const part of worm.parts) if(shot.life>0&&part.on&&Math.abs(part.s-shot.s)<3&&Math.hypot(part.u-shot.u,part.h-shot.h)<part.size*1.25+.9){ shot.life = 0; hitWorm(part) }
      if(shot.life<=0) continue
      for(const stop of close){
        for(const gun of stop.guns) if(gun.alive&&Math.abs(gun.s-shot.s)<2.8&&Math.hypot(gun.u-shot.u,gun.h-shot.h)<2.7){
          gun.alive = false
          shot.life = 0
          explode(at(gun.s,gun.u,gun.h,spot),'#ff6a4a',1.3)
          events.killed(80,t('Spam-Kanone stumm','Spam cannon silenced'))
        }
        if(shot.s>stop.at-1&&shot.s<stop.at+3||stop.things.some(thing=>Math.abs(thing.s-shot.s)<2&&!thing.light&&touches(thing,shot.u,shot.h,clock,.1,.1))){
          shot.life = 0
          at(shot.s-2,shot.u,shot.h,spot)
          burst(spot.x,spot.y,spot.z,'#7ff5e2',3,4)
        }
      }
    }
    for(const shot of spam.items){
      if(shot.life<=0) continue
      if(shot.s<p.s-12){ shot.life = 0; continue }
      if(Math.abs(shot.s-p.s)<2&&Math.hypot(shot.u-p.u,shot.h-p.h)<(state.spin>0?3:1.35)){
        shot.life = 0
        if(state.spin>0){
          // A roll throws the spam back.
          shoot(pings,p.s+3,p.u,p.h,p.vs+150,0,0,1)
          sound.block()
        }else hurt('spam')
      }
    }
  }

  /* Getting on board and off */

  const BOARD = {hop:.62,charge:1.1,tour:.75}
  function launch(){
    endRace()
    state.board = mission()?BOARD.hop+BOARD.charge+.01:BOARD.tour
    state.boardAt = 0
    state.origin = {x:centre(p.s)+p.u,y:p.y,z:-p.s}
    p.u += centre(p.s)-lane(p.s)
    Object.assign(p,{fly:true,h:mission()?1.5:Math.max(1.6,p.y-height(p.s)+1.6),vs:0,vu:0,vy:0,grounded:false,falling:false,hurt:0,boost:0,heading:0})
    Object.assign(state,{vh:0,turn:0,climb:0,roll:0,spin:0,lock:null,cine:null,wave:5,beeps:0,leave:0,fresh:false})
    for(const thread of threads) thread.points.length = 0
    sound.jump()
  }
  function board(dt){
    state.board -= dt
    state.boardAt += dt
    const m = mission()
    if(m){
      p.s = ease(p.s,state.parked.s,9,dt)
      p.u = ease(p.u,0,9,dt)
      p.h = 1.5+smooth((state.boardAt-BOARD.hop)/BOARD.charge)*1.3
      const beeps = Math.floor((state.boardAt-BOARD.hop)/(BOARD.charge/3))
      if(beeps>=0&&beeps<3&&beeps>=state.beeps){ state.beeps = beeps+1; sound.tick(false) }
    }else p.h = mix(p.h,5,1-Math.exp(-3*dt))
    p.y = height(p.s)+p.h
    if(state.board>0) return
    state.board = 0
    state.parked = null
    p.boost = m?1.5:.6
    p.vs = m?30:12
    state.kick = .6
    sound.boost()
    sound.tick(true)
    if(m){
      trench.freighterNow()
      for(const wing of wings) Object.assign(wing,{on:true,age:0,far:-26,s:p.s-26,u:wing.side*9,h:15,way:1,spoke:false,pinged:false,back:false})
    }
  }
  // Back to the deck. The glider flies on alone.
  function land(){
    state.leave = 1.6
    const u = p.u+lane(p.s)-centre(p.s)
    state.leaveFrom = {s:p.s,u:p.u,h:p.h}
    Object.assign(p,{fly:false,vs:Math.min(p.vs,9),vu:0,vy:2,grounded:false,falling:false,boost:0,heading:0,
      u:clamp(u,-1.4,1.4),y:height(p.s)+p.h})
    clear()
    sound.engine(0)
  }
  function clear(){
    for(const bug of bugs) bug.on = false
    worm.on = false
    raced = null
    for(const r of rivals) r.on = false
    for(const wing of wings) wing.on = false
    race.t = -1
    for(const set of [pings,spam]) for(const shot of set.items) shot.life = 0
    Object.assign(state,{lock:null,cine:null,spin:0,board:0})
  }

  /* The last port */

  function aimAtCore(stop,left,dt){
    if(left>CORE_START){ state.lock = null; return }
    const k = stop.doors.findIndex(d=>!d.denied&&Math.abs(p.u-d.u)<3.7&&Math.abs(p.h-d.h)<3.5)
    if(state.lock?.k!==k) state.lock = k<0?null:{k,q:0}
    if(state.lock){
      const before = state.lock.q
      state.lock.q = Math.min(1,before+dt/LOCK)
      state.lockTick -= dt
      if(before<1&&state.lock.q===1){ sound.lock(true); events.radio('locked') }
      else if(state.lockTick<0){ state.lockTick = state.lock.q<1?.1:.3; sound.lock(state.lock.q===1) }
    }
    if(left<CORE_END){
      events.hurt(COST.late,'late')
      again(stop)
    }
  }
  function again(stop){
    if(mission().phase!=='run') return
    Object.assign(p,{s:stop.at-CORE_START-26,u:0,h:13,vs:CORE[state.pro?1:0],vu:0,hurt:.5})
    Object.assign(state,{vh:0,lock:null,fresh:true})
    for(const set of [pings,spam]) for(const shot of set.items) shot.life = 0
    events.flash()
  }
  function firePlug(){
    const stops = events.stops(), i = stops.findIndex(stop=>!stop.solved), stop = stops[i]
    if(stop?.kind!=='core'||state.lock?.q!==1) return false
    const k = state.lock.k
    keys.clear()
    clear()
    state.cine = {t:0,i,k,right:stop.doors[k].right,from:{s:p.s+2,u:p.u,h:p.h-.4},done:false}
    sound.torpedo()
    return true
  }
  const FLY = 1.25, HOLD = 1.35, FINALE = 6.4, ESCAPE = 3.8
  // The unfinished station burns from the inside, so the glider has to get out before the camera sees it from space.
  const away = () => FLY+HOLD+(state.escape?ESCAPE:0)
  // Four sheets of fire, one behind the other. Together they look like one deep wall.
  const blaze = Array.from({length:4},(_,i)=>{
    const sheet = new T.Mesh(new T.PlaneGeometry(74,66),new T.ShaderMaterial({
      uniforms:{time,grow:{value:0},layer:{value:i*7.3},deep:{value:i/3}},transparent:true,depthWrite:false,
      vertexShader:'varying vec2 vP;void main(){vP=position.xy;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
      fragmentShader:`uniform float time,grow,layer,deep;varying vec2 vP;${NOISE}
        void main(){
          vec2 q=vP/33.;float r=length(q*vec2(1.,1.12));
          // The clouds roll outwards from the middle. Two of them take turns, so nobody sees them start over.
          float a=0.,b=0.;
          for(int k=0;k<2;k++){
            float turn=time*.55+layer*.31+float(k)*.5,f=fract(turn);
            vec3 at=vec3(q*(3.4-f*2.),layer+floor(turn)*3.7+time*.35);
            float one=clouds(at);
            a+=one*(1.-abs(f*2.-1.));
            b+=clouds(at*2.7+one*2.2)*(1.-abs(f*2.-1.));
          }
          float heat=a*.6+b*.6;
          float body=smoothstep(.0,.16,heat+.45-r*(1.15-grow*.3));
          float hot=smoothstep(.34,.98,heat+.22-r*.34);
          vec3 c=mix(vec3(.02,.006,.003),vec3(.42,.045,.004),smoothstep(.0,.38,hot));
          c=mix(c,vec3(1.1,.30,.025),smoothstep(.34,.72,hot));
          c=mix(c,vec3(1.7,.95,.28),smoothstep(.76,1.,hot));
          gl_FragColor=vec4(c,body*mix(.82,1.,deep));
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`}))
    sheet.visible = false
    sheet.renderOrder = 5-i
    root.add(sheet)
    return {sheet,back:i*6.5,turn:i*1.3}
  })
  const lineAt = (stop,s) => {
    const k = stop.line.findIndex(q=>q[0]>s), next = stop.line[k<0?stop.line.length-1:k], last = stop.line[k<0?stop.line.length-1:Math.max(0,k-1)]
    const q = next===last?0:smooth((s-last[0])/(next[0]-last[0]))
    return [mix(last[1],next[1],q),mix(last[2],next[2],q)]
  }
  function flee(dt,c,stop){
    const q = clamp((c.t-FLY-HOLD)/ESCAPE,0,1)
    if(!c.out){
      c.out = true
      c.bang = 0
      Object.assign(p,{s:stop.at-CORE_END-10,u:0,h:12})
      events.flash()
      events.radio('escape')
      state.fresh = true
    }
    p.vs = -(62+q*62)
    p.s += p.vs*dt
    const [u,h] = lineAt(stop,p.s-12), before = p.u
    p.u = ease(p.u,u,3.4,dt)
    p.h = ease(p.h,h,3.4,dt)
    p.vu = (p.u-before)/Math.max(dt,.001)
    p.y = height(p.s)+p.h
    state.shake = Math.max(state.shake,.35+q*.4)
    c.bang -= dt
    if(c.bang<0){
      c.bang = .42
      sound.blast(.7)
      at(p.s+24,Math.sin(c.t*9)*13,6+Math.cos(c.t*7)*5+8,spot)
      burst(spot.x,spot.y,spot.z,'#ffb45a',18,16)
    }
  }
  function drawFire(){
    const c = state.cine, on = Boolean(c?.out&&!c.space), q = on?clamp((c.t-FLY-HOLD)/ESCAPE,0,1):0
    for(const {sheet,back,turn} of blaze){
      sheet.visible = on
      if(!on) continue
      at(p.s+mix(42,13,smooth(q))+back,0,13,sheet.position)
      sheet.rotation.set(0,heading(p.s),turn+c.t*.12*(back%2?1:-1))
      sheet.scale.setScalar(.55+q*.6+back*.012)
      sheet.material.uniforms.grow.value = q
    }
  }
  function cinema(dt){
    const c = state.cine, stop = events.stops()[c.i], door = stop.doors[c.k]
    c.t += dt
    if(c.right&&state.escape&&c.t>FLY+HOLD&&c.t<away()) return flee(dt,c,stop)
    // The glider pulls up while the plug flies on.
    p.vs = ease(p.vs,14,1.2,dt)
    p.s += p.vs*dt
    p.h += dt*(4+c.t*9)
    p.y = height(p.s)+p.h
    p.vu = ease(p.vu,0,4,dt)
    if(c.t<FLY) return
    if(!c.done){
      c.done = true
      events.answer(c.i,c.k)
      const where = at(stop.at-2,door.u,door.h,spot)
      if(c.right){ sound.click(); burst(where.x,where.y,where.z,'#4ee08a',50,12); events.radio('click') }
      else{ sound.crash(); burst(where.x,where.y,where.z,'#ff4636',40,12); state.shake = 1; events.radio('reset') }
    }
    if(!c.right){
      if(c.t>FLY+.9){ state.cine = null; plug.visible = cable.visible = false; again(stop) }
      return
    }
    if(!c.space&&c.t>away()){
      c.space = true
      trench.space(true)
      trench.zone('space',true)
      events.flash()
    }
    if(c.space&&!c.boom&&c.t>away()+1.5){ c.boom = true; sound.boom(); state.shake = 1.4 }
    if(c.t>away()+FINALE) events.delivered()
  }
  const finaleTime = () => state.cine?.space?state.cine.t-away()-1.5:null

  /* Everything that moves but does not decide */

  const quietly = () => reduce.matches
  function drawShots(set){
    set.items.forEach((shot,i)=>{
      if(shot.life>0){
        at(shot.s,shot.u,shot.h,place.position)
        const far = Math.abs(shot.vs)*.02
        at(shot.s+Math.sign(shot.vs)*far,shot.u+shot.vu*.02,shot.h+shot.vh*.02,aim)
        place.lookAt(aim)
        place.scale.set(set.w,set.w,set.l)
      }else place.scale.setScalar(0)
      place.updateMatrix()
      set.mesh.setMatrixAt(i,place.matrix)
    })
    place.rotation.set(0,0,0)
    set.mesh.instanceMatrix.needsUpdate = true
  }
  function drawThreads(){
    for(const {side,mesh,points} of threads){
      mesh.visible = p.fly&&ship.visible&&!state.cine?.space
      if(!mesh.visible) continue
      const tip = hull.localToWorld(spot.set(side*2.3,.06,1.5)).clone()
      if(state.fresh||points[0]?.distanceTo(tip)>30) points.length = 0
      points.unshift(tip)
      if(points.length>THREAD) points.pop()
      const data = mesh.geometry.attributes.position
      for(let k=0;k<THREAD;k++){
        const q = points[Math.min(k,points.length-1)], w = .045*(1-k/THREAD)
        data.setXYZ(k*2,q.x,q.y+w,q.z)
        data.setXYZ(k*2+1,q.x,q.y-w,q.z)
      }
      data.needsUpdate = true
    }
    state.fresh = false
  }
  let seenAt = 0
  function animate(dt){
    const flying = p.fly, m = mission(), space = Boolean(state.cine?.space)
    // The world outside stands still while the page is paused.
    const tick = clamp(time.value-seenAt,0,.1)
    seenAt = time.value
    if(!flying&&trench.open&&!quietly()){ runRace(tick); carryShots(tick) }
    else if(!flying) endRace()
    root.visible = flying||Boolean(state.parked)||state.leave>0||race.t>=0
    state.shake = ease(state.shake,0,5,dt)
    if(!root.visible) return
    drawShots(pings)
    drawShots(spam)
    for(const bug of bugs){
      bug.mesh.visible = bug.on
      if(!bug.on) continue
      at(bug.s,bug.u,bug.h-.6,bug.mesh.position)
      bug.mesh.rotation.set(-.12,heading(bug.s)+Math.sin(bug.age*3)*.12+(bug.face||0),-bug.vu*.035)
      bug.wings.forEach((wing,k)=>{ wing.rotation.z = (k?1:-1)*(.35+Math.sin(time.value*46+k)*.55) })
    }
    drawWorm()
    drawFire()
    for(const r of rivals){
      r.node.visible = r.on&&!space
      if(!r.on) continue
      at(r.s,r.u,r.h+Math.sin(r.age*7)*.12,r.node.position)
      r.node.rotation.set(0,heading(r.s),r.roll)
    }
    for(const wing of wings){
      wing.node.visible = wing.on&&!space
      // Larger beside the path, where they are far away most of the time
      wing.node.scale.setScalar(race.t<0?1:1.7)
      if(!wing.node.visible) continue
      at(wing.s,wing.u,wing.h,wing.node.position)
      wing.node.rotation.set(0,heading(wing.s)+(wing.way<0?Math.PI:0),wing.roll)
    }
    for(const blast of blasts){
      blast.age += dt
      const q = blast.age/.6
      blast.flash.visible = blast.ring.visible = q<1
      if(q>=1) continue
      blast.flash.scale.setScalar((2.5+q*9)*blast.size)
      blast.flash.material.opacity = (1-q)**1.5
      blast.ring.scale.setScalar((.5+smooth(q)*6.5)*blast.size)
      blast.ring.material.opacity = 1-q
      blast.ring.quaternion.copy(lens.quaternion)
    }
    dust.visible = flying&&!space&&!quietly()&&!state.board
    if(dust.visible){
      const long = clamp((p.vs-14)*.075,0,6)
      dots.forEach((dot,i)=>{
        const s = p.s-12+(((dot.s-p.s)%130)+130)%130
        at(s,dot.u,dot.h,place.position)
        place.rotation.set(0,heading(s),0)
        place.scale.set(.05,.05,long)
        place.updateMatrix()
        dust.setMatrixAt(i,place.matrix)
      })
      place.rotation.set(0,0,0)
      dust.instanceMatrix.needsUpdate = true
    }
    poseShip(dt,flying,space)
    drawThreads()
    posePlug()
    const aiming = flying&&!state.cine&&!state.board&&!space
    // On the way to the ports the far frame lies on the wall and shows where the glider will meet it.
    const wall = aiming?reading():null
    state.reach = ease(state.reach,wall?Math.max(4,wall.left-2.5):SIGHT,6,dt)
    state.ahead = wall?.goal.kind==='fly'?inDoor(wall.goal,p.u,p.h,.7):-1
    const locked = wall&&state.lock, door = wall?.goal.doors[locked?.k??state.ahead]
    const tint = locked?.q===1?'#4ee08a':door?.denied?'#ff6a5c':door?'#ffbb58':'#7ff5e2'
    sights.forEach(({frame,tone},k)=>{
      frame.visible = aiming
      if(!aiming) return
      const far = k?state.reach:Math.min(22,state.reach*.45)
      if(locked&&k){
        // The far frame jumps onto the port as the target computer gets hold of it.
        at(mix(p.s+far,wall.goal.at-3,locked.q),mix(p.u,door.u,locked.q),mix(p.h,door.h,locked.q),frame.position)
        frame.scale.setScalar(mix(1,3.4+Math.sin(time.value*12)*.12,locked.q))
      }else{
        const lead = wall?0:far*.004
        at(p.s+far,p.u+p.vu*lead,p.h+state.vh*lead,frame.position)
        frame.scale.setScalar(k&&wall?clamp(far/SIGHT,.8,2.2):1)
      }
      tone.color.set(tint)
      frame.rotation.set(0,heading(p.s),clamp(-p.vu*.012,-.3,.3)+(locked?.q===1?time.value:0))
    })
    sound.engine(flying&&!m?.paused&&!space&&m?.phase!=='over'?clamp(p.vs/CRUISE,.35,2)*(state.board?.6:1):0)
  }
  function poseShip(dt,flying,space){
    if(state.leave>0){
      state.leave -= dt
      const q = 1-state.leave/1.6, from = state.leaveFrom
      at(from.s+q*q*90,from.u*(1-q),from.h+q*q*26,ship.position)
      ship.rotation.set(.35*q,heading(from.s),0)
      if(!flying) return flame(1.5)
    }
    ship.visible = flying||Boolean(state.parked)
    if(!flying){
      if(!state.parked) return
      at(state.parked.s,0,1.1+(quietly()?0:Math.sin(time.value*1.8)*.12),ship.position)
      ship.rotation.set(0,heading(state.parked.s),0)
      return flame(.25)
    }
    if(space){
      const q = clamp((state.cine.t-away())/2.4,0,1)
      ship.position.set(mix(4,15,q),mix(6,3,q),mix(46,192,q**1.3))
      ship.rotation.set(-.05,Math.PI+.12,.5-q*.9)
      ship.visible = q<1
      // ICMP gets away as well.
      const {node} = wings[1]
      node.visible = ship.visible
      node.position.copy(ship.position).add(spot.set(-7,3.2,-5))
      node.rotation.copy(ship.rotation)
      return flame(2)
    }
    const spin = state.spin>0?state.spinWay*-(1-state.spin/.55)*Math.PI*2:0
    state.roll = ease(state.roll,clamp(-p.vu*.034,-.85,.85),6,dt)
    if(state.board>0&&!mission()){
      const q = smooth(1-state.board/BOARD.tour)
      at(p.s-14*(1-q),p.u,p.h+9*(1-q),ship.position)
    }else at(p.s,p.u,p.h,ship.position)
    ship.rotation.order = 'YXZ'
    if(state.cine?.out){
      ship.rotation.set(0,heading(p.s)+Math.PI,clamp(p.vu*.05,-.9,.9))
      return flame(3)
    }
    ship.rotation.set(slope(p.s)*.8+clamp(state.vh*.022,-.45,.45)+(state.cine?.t||0)*.3,heading(p.s)-p.vu*.008,state.roll+spin)
    if(p.hurt>0&&!quietly()) ship.rotation.z += Math.sin(p.hurt*40)*p.hurt*.22
    flame(clamp(p.vs/CRUISE,.3,2)+(p.boost>0?.9:0))
  }
  function flame(power){
    for(const {flame,halo} of flames){
      const flicker = quietly()?1:.88+Math.random()*.24
      flame.scale.set(1,1,(.4+power*1.35)*flicker)
      halo.scale.setScalar((.8+power*.55)*flicker)
    }
  }
  function posePlug(){
    const c = state.cine
    plug.visible = cable.visible = Boolean(c)&&!c.space&&!c.out
    if(!plug.visible) return
    const stop = events.stops()[c.i], door = stop.doors[c.k], q = clamp(c.t/FLY,0,1), run = q*q*(1.6-.6*q)
    const back = !c.right&&c.t>FLY?(c.t-FLY)*22:0
    const s = mix(c.from.s,stop.at-(c.right?1.2:3.4),run)-back
    at(s,mix(c.from.u,door.u,smooth(q)),mix(c.from.h,door.h,smooth(q))-back*back*.02,plug.position)
    plug.scale.setScalar(mix(.6,4,smooth((q-.35)/.6)))
    plug.rotation.set(back*.4,heading(s),(1-smooth(q))*9+back*.25)
    // The cable hangs between glider and plug.
    spot.copy(ship.position).lerp(plug.position,.5)
    cable.position.copy(spot)
    cable.lookAt(plug.position)
    cable.scale.set(.09+.1*q,.09+.1*q,ship.position.distanceTo(plug.position))
    cable.visible = c.right||c.t<FLY
  }

  /* Camera */

  const eye = new T.Vector3(), look = new T.Vector3()
  const seat = {u:0,h:0,roll:0,rise:0,lead:0,speed:0,fresh:true}
  /** Puts the camera behind the glider. Returns the wanted angle of view. */
  function camera(dt,first,tilt,swing){
    const c = state.cine, m = mission()
    const speed = seat.speed = ease(seat.speed,quietly()?0:clamp((p.vs-CRUISE)/40,-.3,1.2),4,dt)
    if(c?.space){
      const f = finaleTime(), turn = .25+c.t*.045
      const far = 206+smooth((f-1.4)/2.6)*26
      lens.position.set(Math.sin(turn)*far,40+c.t*2,Math.cos(turn)*far)
      lens.up.set(0,1,0)
      // The result stands on the right, so what has become of the Monolith moves to the left.
      const aside = m?.phase==='over'&&lens.aspect>1.35?c.aside = ease(c.aside||0,1,2.2,dt):0
      look.set(Math.cos(turn)*aside*52*lens.aspect/1.78,4,-Math.sin(turn)*aside*52*lens.aspect/1.78)
      lens.lookAt(look)
      jolt(1.4)
      trench.burstMonolith(f)
      return 56
    }
    if(c?.out){
      // The camera flies ahead and looks back at the glider and the fire behind it.
      const stop = events.stops()[c.i], [u,h] = lineAt(stop,p.s-22), q = clamp((c.t-FLY-HOLD)/ESCAPE,0,1)
      at(p.s-mix(19,13,q),mix(p.u,u,.45)+Math.sin(c.t*1.3)*1.6,mix(p.h,h,.3)+2.6,lens.position)
      lens.up.set(Math.sin(c.t*1.7)*.07,1,0)
      at(p.s+9,p.u*.8,p.h+1.2,look)
      lens.lookAt(look)
      jolt(1)
      seat.fresh = true
      return 66
    }
    if(c){
      const stop = events.stops()[c.i], door = stop.doors[c.k], q = clamp(c.t/FLY,0,1)
      const s = -plug.position.z, away = c.t>FLY&&c.right?smooth((c.t-FLY)/HOLD)*12:0
      // From behind the plug to its side, so the click into the socket is in full view.
      const side = door.u<0?-1:1, turn = smooth((q-.15)/.75)
      at(Math.min(s-mix(7,15,q)-away,stop.at-17),mix(p.u,door.u,smooth(q))-side*turn*13,mix(c.from.h,door.h,smooth(q))+mix(2,4.2,q)+away*.3,eye)
      lens.position.lerp(eye,1-Math.exp(-7*dt))
      look.copy(plug.position)
      if(c.t>FLY) at(stop.at,door.u,door.h,look)
      lens.up.set(0,1,0)
      lens.lookAt(look)
      jolt(1)
      seat.fresh = true
      return 62
    }
    if(first){
      at(p.s-.3,p.u,p.h+.95,lens.position)
      lens.up.set(Math.sin(-state.roll*.8),Math.cos(state.roll*.8),0)
      at(p.s+24,p.u+p.vu*.06,p.h+.4+state.vh*.1+tilt*6,look)
      lens.lookAt(look)
      jolt(.4)
      return 74+speed*10
    }
    const {side,high} = limits(p.s)
    const boarding = state.board>0&&m
    if(seat.fresh||state.fresh){ seat.u = p.u*.8; seat.h = p.h; seat.lead = 0; seat.fresh = false }
    seat.u = ease(seat.u,p.u*.8,5.5,dt)
    seat.h = ease(seat.h,p.h,5.5,dt)
    seat.lead = ease(seat.lead,p.vu,5,dt)
    seat.roll = ease(seat.roll,quietly()?0:clamp(-p.vu*.0062,-.17,.17),3.5,dt)
    // On the slow way to the ports the camera rises, so the glider does not hide them.
    const wall = reading()
    seat.rise = ease(seat.rise,wall?smooth((wall.left-9)/14)*clamp((32-p.vs)/12,0,1):0,1.8,dt)
    const back = 8.4+speed*1.6-(boarding?1.4:0)+seat.rise*2.8
    const sweep = boarding?Math.sin(clamp(state.boardAt/1.7,0,1)*Math.PI)*3.6:0
    at(p.s-back*Math.cos(swing),clamp(seat.u+sweep+Math.sin(swing)*-back,-side-1,side+1),clamp(seat.h*.86+3.1+seat.rise*3.2-tilt,1.2,high+3.5),lens.position)
    lens.up.set(Math.sin(-seat.roll),Math.cos(seat.roll),0)
    at(p.s+22+seat.rise*18,mix(p.u,seat.u,.6)+seat.lead*.05,mix(p.h,seat.h,.6)*.92+.9+tilt*2,look)
    lens.lookAt(look)
    jolt(1)
    // The view narrows on the port that the target computer holds.
    return 68+speed*13+(state.kick>0&&!quietly()?state.kick*12:0)-(state.lock?.q||0)*17
  }
  function jolt(power){
    if(quietly()||state.shake<.02) return
    const now = performance.now()/1000
    lens.position.x += Math.sin(now*43)*state.shake*.16*power
    lens.position.y += Math.sin(now*37)*state.shake*.16*power
  }

  /* Target computer: the three ports of the next firewall and the glider in front of them */

  function drawComputer(canvas){
    const g = canvas.getContext('2d'), w = canvas.width, h = canvas.height
    const stop = events.stops().find(q=>!q.solved)
    if(!stop||stop.kind==='foot') return
    const core = stop.kind==='core', wide = core?21:CLEAR, tall = core?36:DEPTH, left = Math.max(0,stop.at-p.s)
    const scale = Math.min((w-24)/wide/2,(h-42)/tall)
    const x = u => w/2+u*scale, y = v => h-12-v*scale
    g.clearRect(0,0,w,h)
    g.lineWidth = 2
    g.strokeStyle = '#ffbb5866'
    g.strokeRect(x(-wide),y(tall),wide*2*scale,tall*scale)
    g.textAlign = 'center'
    g.textBaseline = 'middle'
    g.fillStyle = '#ffbb58'
    g.font = '600 20px "Red Hat Mono",ui-monospace,monospace'
    g.fillText(`${Math.round(left)} m`,w/2,15)
    // The frame closes in on the way.
    const q = clamp(1-left/(stop.at-stop.from),0,1)
    g.fillRect(12,28,(w-24)*q,3)
    stop.doors.forEach((door,k)=>{
      const locked = state.lock?.k===k, ahead = locked||state.ahead===k, tone = door.denied?'#ff6a5c':locked?'#4ee08a':'#ffbb58'
      const dw = (core?11.4:door.w)*scale, dh = (core?8:door.t)*scale
      g.strokeStyle = tone
      g.fillStyle = locked?`rgba(78,224,138,${.15+.45*state.lock.q})`:ahead?'#ffbb5855':'#ffbb5814'
      g.lineWidth = ahead?4:2
      g.fillRect(x(door.u)-dw/2,y(door.h)-dh/2,dw,dh)
      g.strokeRect(x(door.u)-dw/2,y(door.h)-dh/2,dw,dh)
      const [kind,...rest] = door.label.split(' ')
      g.fillStyle = tone
      g.font = '700 23px "Red Hat Mono",ui-monospace,monospace'
      g.fillText(rest.join(' ')||kind,x(door.u),y(door.h)+(rest.length?8:0),dw-6)
      if(rest.length){ g.font = '600 14px "Red Hat Mono",ui-monospace,monospace'; g.fillText(kind,x(door.u),y(door.h)-13) }
      if(door.denied){ g.beginPath(); g.moveTo(x(door.u)-dw/2,y(door.h)+dh/2); g.lineTo(x(door.u)+dw/2,y(door.h)-dh/2); g.stroke() }
    })
    const px = x(clamp(p.u,-wide,wide)), py = y(clamp(p.h,0,tall))
    g.strokeStyle = '#7ff5e2'
    g.lineWidth = 2.5
    g.beginPath()
    g.moveTo(px-13,py); g.lineTo(px-4,py); g.moveTo(px+4,py); g.lineTo(px+13,py)
    g.moveTo(px,py-11); g.lineTo(px,py-4); g.moveTo(px,py+4); g.lineTo(px,py+11)
    g.stroke()
  }

  return {
    state,ship,plan,step,animate,camera,launch,land,clear,buildGate,buildCore,buildLeg,poseThing,touches,drawComputer,
    get clock(){return clock},
    get boarding(){return state.board>0},
    get showing(){return Boolean(state.cine)},
    /** Who is in the way right now: {name, pips: [still there or not]}, or null */
    get duel(){
      if(state.cine) return null
      if(worm.on) return {name:t('Wurm','Worm'),pips:worm.parts.map(part=>part.on)}
      if(raced&&rivals.some(r=>r.on)) return {name:t(`Platz ${4-raced.beaten} von 4`,`Place ${4-raced.beaten} of 4`),pips:rivals.map(r=>!r.passed)}
      const clones = bugs.filter(b=>b.on&&b.form==='grid').length
      return clones?{name:t('Klone','Clones'),pips:Array.from({length:Math.max(8,clones)},(_,i)=>i<clones)}:null
    },
    park(s){ state.parked = {s} },
    // Space, a click or the jump button
    trigger(){ if(!firePlug()) state.burstFire = .16 },
    roll(way){
      if(state.spin>0||state.board>0||state.cine) return
      state.spin = .55
      state.spinWay = way
      sound.roll()
    },
    // Where the packet sits. The first moments of boarding show the hop into the seat.
    seat(hero,body){
      const hop = mission()?BOARD.hop:BOARD.tour
      spot.set(0,.34,.35).applyQuaternion(ship.quaternion).add(ship.position)
      if(state.board>0&&state.boardAt<hop){
        const q = state.boardAt/hop
        hero.position.set(mix(state.origin.x,spot.x,q),mix(state.origin.y,spot.y,q)+Math.sin(q*Math.PI)*2.6,mix(state.origin.z,spot.z,q))
        hero.rotation.set(-q*Math.PI*2,0,0)
        return
      }
      hero.position.copy(spot)
      hero.quaternion.copy(ship.quaternion)
      body.position.y = 0
    }
  }
}
