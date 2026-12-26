// Firewall City: the rules of NutaFlow as a drive through a city at night. The car is the packet, its plate the port.
// Every order leads to a firewall. TCP takes the upper level, UDP the lower one, and only the allowed port gets through.
// flow-explorer.html loads this file when somebody presses the button for it.
import * as T from './three.min.js'
import { buildQuestions } from './flow-game.js'
import { createGuide } from './flow-guide.js'
import { createDriveSound } from './flow-drive-sound.js'
import { createCity, seeded, PITCH, EDGE, ROAD, RAIL, RAMP, DECK, INNER } from './flow-city.js'
import { createGarage, newCar, drive, MODELS, TOP } from './flow-car.js'

const ORDERS = 6, SHIELDS = 3
const TTL = 128, WON = 20, HINT = 5, CAUGHT = 12
const WAGONS = [['viper','#1a2740','#39d8ff','Viper'],['bruiser','#4a1013','#ff5a3c','Bruiser'],['courier','#1d2b24','#6affc0','Courier']]
const AMBER = '#ffb03a', RED = '#ff4d3d', GREEN = '#4ee08a', TEAL = '#39d8ff'
const COUNT = {sedan:18,van:7,patrol:4}
const PAINTS = ['#d79a16','#d79a16','#2b3038','#5a6068','#3b1518','#16283a','#8b8f92','#1d1f23','#243528']
const USUAL = {'TCP 22':'SSH','TCP 25':'SMTP','UDP 53':'DNS','TCP 80':'HTTP','UDP 123':'NTP','UDP 161':'SNMP','TCP 389':'LDAP','TCP 443':'HTTPS',
  'UDP 514':'Syslog','TCP 636':'LDAPS','TCP 2049':'NFS','TCP 3260':'iSCSI','TCP 3389':'RDP','TCP 8443':'HTTPS','TCP 9440':'Prism'}
const TALK = {
  start:['Hier Ziggy, Zentrale. Nimm den Wagen mit dem Port, der freigegeben ist. TCP fährt oben, UDP unten.','Ziggy here, dispatch. Take the car with the port that is allowed. TCP drives on top, UDP below.'],
  chase:['Das IDS hält dich für einen Portscan! Häng die Streife ab, dann beruhigt es sich.','The IDS takes you for a port scan! Lose the patrol and it will calm down.'],
  wrong:['Die Firewall hat dich gemeldet. Streife ist unterwegs, gib Gas!','The firewall has reported you. A patrol is on its way, step on it!'],
  clear:['Streife abgehängt. Im Log steht nur noch Rauschen.','You lost the patrol. The log shows nothing but noise.'],
  caught:['Quarantäne! Ich hab dich rausgeredet, das hat aber Zeit gekostet.','Quarantine! I talked you out of it, but it took some time.'],
  last:['Letzter Auftrag. Bring das Ding nach Hause!','Last order. Bring it home!'],
  time:['Die TTL wird knapp. Umschalt gibt Nitro!','The TTL is running low. Shift gives you nitro!'],
  done:['Alle Verbindungen stehen. Schau dir an, wie die Stadt leuchtet!','All connections are up. Look at the city shine!'],
  free:['Freie Fahrt! Fahr durch eine Firewall, dann erzähle ich dir, wer dort mit wem spricht.','Free ride! Drive through a firewall and I will tell you who talks to whom there.']
}

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const ease = (from,to,rate,dt) => to+(from-to)*Math.exp(-rate*dt)
const mix = (a,b,q) => a+(b-a)*q
const bend = a => Math.atan2(Math.sin(a),Math.cos(a))
const shuffle = list => { for(let i=list.length-1;i>0;i--){ const j = Math.floor(Math.random()*(i+1)); [list[i],list[j]] = [list[j],list[i]] } return list }
const NODES = 2*EDGE/PITCH+1
const nodeX = n => (n%NODES)*PITCH-EDGE, nodeZ = n => Math.floor(n/NODES)*PITCH-EDGE
const segmentKey = (a,b) => a<b?a+'-'+b:b+'-'+a

export function createDrive(page){
  const {t,main} = page
  const $ = id => document.getElementById(id)
  const say = key => t(...TALK[key])
  const reduce = matchMedia('(prefers-reduced-motion: reduce)')
  const surface = $('city')
  const renderer = new T.WebGLRenderer({canvas:surface,antialias:false,powerPreference:'high-performance'})
  renderer.toneMapping = T.NeutralToneMapping
  renderer.toneMappingExposure = 1.15
  const sound = createDriveSound(), guide = createGuide(t)
  const scene = new T.Scene(), lens = new T.PerspectiveCamera(62,1,.12,1800)
  scene.fog = new T.Fog('#12100f',50,430)
  const moon = new T.DirectionalLight('#9db8ff',1.1), lamp = new T.DirectionalLight('#ffa552',1.4)
  scene.add(new T.HemisphereLight('#8fa6d0','#2a1d12',.8),moon,moon.target,lamp,lamp.target)
  // What the paint of the cars mirrors: two rows of lanterns, shop windows and a cold sky
  {
    const room = new T.Scene(), box = new T.BoxGeometry(1,1,1)
    const add = (x,y,z,w,h,d,color,power,side) => {
      const mesh = new T.Mesh(box,new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power),...side!=null&&{side}}))
      mesh.position.set(x,y,z); mesh.scale.set(w,h,d); room.add(mesh)
    }
    add(0,0,0,100,100,100,'#0a0f1a',1,T.BackSide)
    for(let i=-3;i<=3;i++) for(const s of [-1,1]) add(s*9,7,i*9,1.2,.5,3,'#ffa04a',14)
    add(-24,16,-30,14,8,1,'#a9c4ff',5); add(24,18,26,14,6,1,'#8fb0f0',2.4); add(0,-6,0,80,.5,80,'#1a1410',1)
    for(const s of [-1,1]) for(let i=-2;i<=2;i++) add(s*20,2.4,i*12,1,3,6,'#ffb873',1.5)
    const maker = new T.PMREMGenerator(renderer)
    scene.environment = maker.fromScene(room,.02).texture
    maker.dispose()
    room.traverse(node=>node.material?.dispose())
    box.dispose()
  }
  const city = createCity(scene), {lights} = city
  const garage = createGarage(scene)
  const wagons = WAGONS.map(([model,color,accent,name])=>Object.assign(garage.build(model,color,accent),{title:name}))
  const fleets = {
    sedan:garage.fleet('sedan',COUNT.sedan),
    van:garage.fleet('van',COUNT.van),
    patrol:garage.fleet('sedan',COUNT.patrol,(dark,lit)=>{
      dark.push([new T.BoxGeometry(1.24,.08,.34),'#101216',0,1.5,.3])
      lit.push([new T.BoxGeometry(.5,.13,.26),{color:'#ff1410',power:2.4},-.33,1.6,.3],[new T.BoxGeometry(.5,.13,.26),{color:'#1c50ff',power:2.8},.33,1.6,.3])
    })
  }
  for(let i=0;i<COUNT.patrol;i++) fleets.patrol.color(i,i%2?'#e6e8ea':'#10131a')

  /* Shadows, tyre marks, arrows on the street, cans of nitro */

  const place = new T.Object3D()
  const soft = (()=>{
    const canvas = document.createElement('canvas'), g = canvas.getContext('2d')
    canvas.width = canvas.height = 64
    const fade = g.createRadialGradient(32,32,6,32,32,32)
    fade.addColorStop(0,'#000'); fade.addColorStop(.55,'#000000b0'); fade.addColorStop(1,'#0000')
    g.fillStyle = fade; g.fillRect(0,0,64,64)
    return new T.CanvasTexture(canvas)
  })()
  const shadows = new T.InstancedMesh(new T.PlaneGeometry(2.7,5.9).rotateX(-Math.PI/2),new T.MeshBasicMaterial({map:soft,transparent:true,opacity:.8,depthWrite:false}),COUNT.sedan+COUNT.van+COUNT.patrol+1)
  const MARKS = 420
  const marks = new T.InstancedMesh(new T.PlaneGeometry(.24,1).rotateX(-Math.PI/2),new T.MeshBasicMaterial({color:'#000',transparent:true,opacity:.42,depthWrite:false}),MARKS)
  const ARROWS = 13
  const arrow = new T.Shape()
  arrow.moveTo(-1,-.75); arrow.lineTo(0,.35); arrow.lineTo(1,-.75); arrow.lineTo(1,-.15); arrow.lineTo(0,.95); arrow.lineTo(-1,-.15)
  const flat = new T.ExtrudeGeometry(arrow,{depth:.01,bevelEnabled:false}).rotateX(-Math.PI/2)
  const arrows = new T.InstancedMesh(flat,new T.MeshBasicMaterial({transparent:true,opacity:.9,depthWrite:false,blending:T.AdditiveBlending,color:new T.Color(AMBER).multiplyScalar(1.7),fog:false}),ARROWS)
  const cans = new T.InstancedMesh(new T.OctahedronGeometry(.62),new T.MeshBasicMaterial({color:new T.Color(TEAL).multiplyScalar(2.2)}),26)
  const canAt = []
  {
    const rand = seeded(9440)
    for(let i=0;i<cans.count;i++){
      const road = Math.floor(rand()*NODES)*PITCH-EDGE, along = (Math.floor(rand()*8)+.5)*PITCH-EDGE+(rand()<.5?-26:26), side = rand()<.5?-5:5
      canAt.push(rand()<.5?{x:road+side,z:along,back:0}:{x:along,z:road+side,back:0})
    }
  }
  for(const mesh of [shadows,marks,arrows,cans]){ mesh.frustumCulled = false; scene.add(mesh) }
  shadows.renderOrder = marks.renderOrder = 1
  place.scale.setScalar(0); place.updateMatrix()
  for(let i=0;i<MARKS;i++) marks.setMatrixAt(i,place.matrix)
  let nextMark = 0
  const wheelsBefore = [null,null]
  function layMarks(){
    const p = car, on = p.air<.01&&!p.dead&&(Math.abs(p.slip)>4.2||p.hand&&p.speed>9)
    const w = wagons[wagon], s = Math.sin(p.h), c = Math.cos(p.h)
    for(const k of [0,1]){
      const side = (k?1:-1)*w.m.track, x = p.x-s*w.m.axles[1]+c*side, z = p.z+c*w.m.axles[1]+s*side, from = wheelsBefore[k]
      if(!on){ wheelsBefore[k] = null; continue }
      if(from){
        const long = Math.hypot(x-from[0],z-from[1])
        if(long<.5) continue
        if(long<4){
          place.position.set((x+from[0])/2,p.y+.025,(z+from[1])/2); place.rotation.set(0,Math.atan2(x-from[0],z-from[1]),0); place.scale.set(1,1,long*1.05); place.updateMatrix()
          marks.setMatrixAt(nextMark++%MARKS,place.matrix)
          marks.instanceMatrix.needsUpdate = true
        }
      }
      wheelsBefore[k] = [x,z]
    }
  }

  /* Smoke, steam, sparks and flames */

  const PUFFS = 420, puffs = [], puffShape = new T.BufferGeometry()
  const puffPlace = new Float32Array(PUFFS*3), puffTint = new Float32Array(PUFFS*4), puffSize = new Float32Array(PUFFS*2)
  for(let i=0;i<PUFFS;i++) puffs.push({life:0,all:1,x:0,y:-99,z:0,vx:0,vy:0,vz:0,r:0,g:0,b:0,a:0,size:1,grow:0,hot:0,drop:0})
  puffShape.setAttribute('position',new T.BufferAttribute(puffPlace,3))
  puffShape.setAttribute('tint',new T.BufferAttribute(puffTint,4))
  puffShape.setAttribute('look',new T.BufferAttribute(puffSize,2))
  const cloud = new T.Points(puffShape,new T.ShaderMaterial({
    transparent:true,depthWrite:false,premultipliedAlpha:true,uniforms:{high:{value:700}},
    vertexShader:`attribute vec4 tint;attribute vec2 look;uniform float high;varying vec4 vTint;varying float vHot;
      void main(){vTint=tint;vHot=look.y;vec4 v=viewMatrix*vec4(position,1.);vTint.a*=smoothstep(.6,3.,-v.z);
        gl_Position=projectionMatrix*v;gl_PointSize=clamp(look.x*high*projectionMatrix[1][1]*.5/max(-v.z,.1),0.,900.);}`,
    fragmentShader:`varying vec4 vTint;varying float vHot;
      void main(){float d=length(gl_PointCoord-.5)*2.;float a=vTint.a*mix(pow(max(0.,1.-d),1.6),smoothstep(1.,.2,d),vHot);
        gl_FragColor=vec4(vTint.rgb*a,a*(1.-vHot));}`
  }))
  cloud.frustumCulled = false
  scene.add(cloud)
  let nextPuff = 0
  const tint = new T.Color()
  function puff(x,y,z,color,{life=1,size=.5,grow=1,a=.4,hot=0,vx=0,vy=0,vz=0,drop=0}={}){
    if(reduce.matches&&hot) return
    tint.set(color)
    Object.assign(puffs[nextPuff++%PUFFS],{life,all:life,x,y,z,vx,vy,vz,r:tint.r,g:tint.g,b:tint.b,a,size,grow,hot,drop})
  }
  function sparks(x,y,z,color,count,speed){
    for(let i=0;i<count;i++){ const a = Math.random()*6.28, v = speed*(.3+Math.random()); puff(x,y,z,color,{life:.35+Math.random()*.6,size:.16,grow:0,a:3,hot:1,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:Math.random()*v,drop:16}) }
  }
  function explode(x,y,z){
    sparks(x,y,z,'#ffb347',70,13)
    for(let i=0;i<26;i++){
      const a = Math.random()*6.28, v = 2+Math.random()*7
      puff(x,y,z,i%3?'#ff7a1c':'#ffd27a',{life:.4+Math.random()*.5,size:1.4,grow:5,a:1.1,hot:1,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:1+Math.random()*4})
      puff(x,y+.5,z,'#1a1817',{life:1.6+Math.random()*1.4,size:1.6,grow:3,a:.6,vx:Math.cos(a)*v*.5,vz:Math.sin(a)*v*.5,vy:1.5+Math.random()*2})
    }
  }
  function movePuffs(dt){
    puffs.forEach((p,i)=>{
      if(p.life>0){
        p.life -= dt
        p.vy -= p.drop*dt
        p.x += p.vx*dt; p.y += p.vy*dt; p.z += p.vz*dt
        if(p.drop&&p.y<.05){ p.y = .05; p.vy *= -.35 }
      }
      const q = Math.max(0,p.life/p.all)
      puffPlace.set([p.x,p.life>0?p.y:-99,p.z],i*3)
      puffTint.set([p.r,p.g,p.b,p.a*(p.hot?q:Math.min(1,q*1.6)*Math.min(1,(1-q)*6))],i*4)
      puffSize[i*2] = p.life>0?p.size+p.grow*(1-q)*p.all:0
      puffSize[i*2+1] = p.hot
    })
    for(const name of ['position','tint','look']) puffShape.attributes[name].needsUpdate = true
  }
  // Steam rises from some manholes.
  let steam = 0
  function vents(dt){
    steam += dt*9
    while(steam>1){
      steam--
      const i = Math.round(car.x/PITCH)+Math.floor(Math.random()*3)-1, j = Math.round(car.z/PITCH)+Math.floor(Math.random()*3)-1
      const x = i*PITCH-11+((i+j)%2?8:-8), z = j*PITCH-37+90+((i*3+j)%2?14:-14)
      if((i*7+j*5)%3===0||Math.abs(x)>EDGE||Math.abs(z)>EDGE) continue
      puff(x,.1,z,'#6b5a49',{life:3.6,size:.9,grow:1.3,a:.2,vx:.5+Math.random()*.6,vy:1.5+Math.random(),vz:.3})
    }
  }

  /* The player */

  const car = newCar()
  let wagon = 0, swapped = 0, roll = 0, tumble = 0
  const labels = ['','','']
  const view = {yaw:0,y:0,fov:62,shake:0,near:false,back:false,orbit:0}
  const keys = new Set()
  let slow = 1, wantSlow = 1
  function choose(k,quiet){
    if(k===wagon&&!quiet) return
    wagon = k
    wagons.forEach((w,i)=>{ w.group.visible = i===k; w.plate(labels[i]||'NUTA 1') })
    lights.glow.value.set(wagons[k].accent)
    if(quiet) return
    swapped = 1
    sound.swap()
    sparks(car.x,car.y+.8,car.z,wagons[k].accent,26,6)
    showWagons()
    plotRoute()
  }
  function setCar(x,z,h,speed=0){
    Object.assign(car,newCar(),{x,z,h,y:city.heightAt(x,z,0),vx:Math.sin(h)*speed,vz:-Math.cos(h)*speed,nitro:Math.max(car.nitro,.5)})
    view.yaw = h
    view.y = car.y
    tumble = roll = 0
    slow = wantSlow = 1
    wheelsBefore.fill(null)
  }

  /* Streets as a net: the navigation, the traffic and the patrols use it */

  let closed = new Set(), gates = []
  function endsOf(x,z){
    const gx = Math.round(x/PITCH), gz = Math.round(z/PITCH), dx = Math.abs(x-gx*PITCH), dz = Math.abs(z-gz*PITCH)
    const n = (i,j) => clamp(j+4,0,NODES-1)*NODES+clamp(i+4,0,NODES-1)
    if(dx<=dz) return [...new Set([n(gx,Math.floor(z/PITCH)),n(gx,Math.ceil(z/PITCH))])]
    return [...new Set([n(Math.floor(x/PITCH),gz),n(Math.ceil(x/PITCH),gz)])]
  }
  const around = n => { const i = n%NODES, j = Math.floor(n/NODES), list = []; if(i) list.push(n-1); if(i<NODES-1) list.push(n+1); if(j) list.push(n-NODES); if(j<NODES-1) list.push(n+NODES); return list }
  /** The shortest way along the streets as a list of points. Turning around counts as a detour. */
  function wayTo(x,z,h,tx,tz){
    const from = endsOf(x,z), to = endsOf(tx,tz)
    if(from.length===to.length&&from.every(n=>to.includes(n))) return [[x,z],[tx,tz]]
    const cost = new Float32Array(NODES*NODES).fill(1e9), before = new Int16Array(NODES*NODES).fill(-1), open = new Set()
    for(const n of from){
      const dx = nodeX(n)-x, dz = nodeZ(n)-z, far = Math.hypot(dx,dz)
      cost[n] = far+(far>14&&h!=null&&dx*Math.sin(h)-dz*Math.cos(h)<0?70:0)
      open.add(n)
    }
    while(open.size){
      let best = -1
      for(const n of open) if(best<0||cost[n]<cost[best]) best = n
      open.delete(best)
      for(const n of around(best)){
        const c = cost[best]+PITCH+(closed.has(segmentKey(best,n))?120:0)
        if(c<cost[n]){ cost[n] = c; before[n] = best; open.add(n) }
      }
    }
    let last = to[0]
    for(const n of to) if(cost[n]+Math.hypot(nodeX(n)-tx,nodeZ(n)-tz)<cost[last]+Math.hypot(nodeX(last)-tx,nodeZ(last)-tz)) last = n
    const way = [[tx,tz]]
    for(let n=last;n>=0;n=before[n]) way.unshift([nodeX(n),nodeZ(n)])
    way.unshift([x,z])
    return way
  }

  let route = [], routeAge = 9
  function plotRoute(){
    routeAge = 0
    const goal = target()
    route = goal?wayTo(car.x,car.z,car.h,goal.x,goal.z):[]
  }
  function layArrows(time){
    let n = 0, left = 16-(car.speed*time%8), at = [car.x,car.z]
    const goal = target()
    for(let i=1;i<route.length&&n<ARROWS;i++){
      const [x,z] = route[i], long = Math.hypot(x-at[0],z-at[1])
      if(long<.1) continue
      const dx = (x-at[0])/long, dz = (z-at[1])/long
      while(left<long&&n<ARROWS){
        let px = at[0]+dx*left, pz = at[1]+dz*left
        // On the last stretch the arrows lead to the level of the car.
        let side = 4.6
        if(goal&&i===route.length-1){
          const [a] = city.local(goal,px,pz)
          if(Math.abs(a)<4){ left += 9; continue }
          const up = labels[wagon].startsWith('TCP'), way = dx*Math.sin(goal.h)-dz*Math.cos(goal.h)>0?1:-1
          if(Math.abs(a)<46) side = (up?5.9:-5.9)*way
        }
        // The first piece starts at the car, wherever it is on the street.
        const line = i===1?0:side
        const ox = i===1?0:-dz*line, oz = i===1?0:dx*line
        if(i===1&&goal&&route.length===2){
          const s = side, [,c] = city.local(goal,px,pz), way = dx*Math.sin(goal.h)-dz*Math.cos(goal.h)>0?1:-1, move = s*way-c
          px += Math.cos(goal.h)*move*smooth(left/30); pz += Math.sin(goal.h)*move*smooth(left/30)
        }
        place.position.set(px+ox,city.heightAt(px+ox,pz+oz,9)+.14,pz+oz)
        place.rotation.set(0,Math.atan2(-dx,-dz),0)
        place.scale.set(mix(1,1.7,smooth(left/40)),1,mix(1.3,3.2,smooth(left/60)))
        place.updateMatrix()
        arrows.setMatrixAt(n++,place.matrix)
        left += 9
      }
      left -= long
      at = [x,z]
    }
    arrows.count = n
    arrows.instanceMatrix.needsUpdate = true
  }

  /* Traffic */

  const others = []
  for(const kind of ['sedan','van']) for(let i=0;i<COUNT[kind];i++){
    fleets[kind].color(i,kind==='van'?['#646b73','#2c3a44','#4c3a2a'][i%3]:PAINTS[i%PAINTS.length])
    others.push({kind,i,x:0,z:0,y:0,h:0,v:0,free:false,vx:0,vz:0,spin:0,rest:0,roll:0,wait:0})
  }
  const lane = (a,b,side,far) => {
    const dx = Math.sign(nodeX(b)-nodeX(a)), dz = Math.sign(nodeZ(b)-nodeZ(a))
    return [nodeX(a)+dx*far-dz*side,nodeZ(a)+dz*far+dx*side,dx,dz]
  }
  function nextStreet(o){
    const [a,b] = o.edge
    const ways = around(b).filter(n=>n!==a&&!closed.has(segmentKey(b,n)))
    const n = ways.length?ways[Math.floor(Math.random()*ways.length)]:a
    const p = lane(a,b,o.side,PITCH-15), q = lane(b,n,o.side,15), straight = p[2]===q[2]&&p[3]===q[3]
    const along = (q[0]-p[0])*p[2]+(q[1]-p[1])*p[3]
    o.curve = [p,straight?[(p[0]+q[0])/2,(p[1]+q[1])/2]:[p[0]+p[2]*along,p[1]+p[3]*along],q]
    o.long = straight?30:Math.max(12,(Math.abs(along)+Math.hypot(q[0]-p[0]-p[2]*along,q[1]-p[1]-p[3]*along))*.82)
    o.next = [b,n]
    o.at = 0
    o.turning = true
  }
  function settle(o,near,far){
    for(let tries=0;tries<40;tries++){
      const a = Math.floor(Math.random()*NODES*NODES), list = around(a), b = list[Math.floor(Math.random()*list.length)]
      if(closed.has(segmentKey(a,b))) continue
      const side = Math.random()<.65?3.1:8, at = 16+Math.random()*55, [x,z,dx,dz] = lane(a,b,side,at), away = Math.hypot(x-car.x,z-car.z)
      if(away<near||away>far||others.some(p=>p!==o&&Math.hypot(p.x-x,p.z-z)<11)) continue
      Object.assign(o,{edge:[a,b],side,at,turning:false,free:false,x,z,h:Math.atan2(dx,-dz),v:9,roll:0,spin:0,wait:0,pace:9+Math.random()*4})
      return
    }
  }
  function moveTraffic(dt){
    for(const o of others){
      const away = Math.hypot(o.x-car.x,o.z-car.z)
      if(away>250||o.free&&(o.rest += dt)>6&&away>70){ settle(o,150,245); continue }
      if(o.free){
        o.x += o.vx*dt; o.z += o.vz*dt; o.h += o.spin*dt
        const calm = Math.exp(-1.5*dt)
        o.vx *= calm; o.vz *= calm; o.spin *= calm
        const p = city.collide(o.x,o.z,0,1.3)
        if(p.hit){ o.x = p.x; o.z = p.z; const l = Math.hypot(p.nx,p.nz)||1, into = -(o.vx*p.nx+o.vz*p.nz)/l; if(into>0){ o.vx += p.nx/l*into*1.4; o.vz += p.nz/l*into*1.4 } }
        continue
      }
      // Look ahead and keep the distance.
      const s = Math.sin(o.h), c = Math.cos(o.h)
      let want = o.turning?7:o.pace
      const look = (x,z,room) => {
        const dx = x-o.x, dz = z-o.z, ahead = dx*s-dz*c, side = Math.abs(dx*c+dz*s)
        if(ahead>0&&ahead<room&&side<2.1) want = Math.min(want,Math.max(0,(ahead-6)*1.3))
      }
      look(car.x,car.z,16)
      if(o.wait<3) for(const p of others) if(p!==o) look(p.x,p.z,13)
      o.wait = want<.6?o.wait+dt:Math.max(0,o.wait-dt*.6)
      if(o.wait>5) o.wait = 0
      o.v = ease(o.v,want,want<o.v?5:1.6,dt)
      o.at += o.v*dt
      if(!o.turning){
        const [x,z,dx,dz] = lane(...o.edge,o.side,o.at)
        o.x = x; o.z = z; o.h = Math.atan2(dx,-dz)
        if(o.at>PITCH-15) nextStreet(o)
      }else{
        const q = clamp(o.at/o.long,0,1), [a,b,d] = o.curve
        o.x = (1-q)**2*a[0]+2*q*(1-q)*b[0]+q*q*d[0]
        o.z = (1-q)**2*a[1]+2*q*(1-q)*b[1]+q*q*d[1]
        const dx = 2*(1-q)*(b[0]-a[0])+2*q*(d[0]-b[0]), dz = 2*(1-q)*(b[1]-a[1])+2*q*(d[1]-b[1])
        o.h = Math.atan2(dx,-dz)
        if(q>=1){ o.edge = o.next; o.at = 15; o.turning = false }
      }
    }
  }
  /** Two cars touch: both are pushed apart. Returns the force. */
  function bump(a,b,heavy=1){
    if(Math.abs(a.y-(b.y||0))>1.4||Math.abs(a.x-b.x)>5||Math.abs(a.z-b.z)>5) return 0
    let force = 0
    for(const i of [1.25,-1.25]) for(const j of [1.25,-1.25]){
      const ax = a.x+Math.sin(a.h)*i, az = a.z-Math.cos(a.h)*i, bx = b.x+Math.sin(b.h)*j, bz = b.z-Math.cos(b.h)*j
      const dx = bx-ax, dz = bz-az, d = Math.hypot(dx,dz)||.01, deep = 1.96-d
      if(deep<=0) continue
      const nx = dx/d, nz = dz/d
      const bvx = b.free===false?Math.sin(b.h)*b.v:b.vx, bvz = b.free===false?-Math.cos(b.h)*b.v:b.vz
      const into = (a.vx-bvx)*nx+(a.vz-bvz)*nz
      a.x -= nx*deep*.4; a.z -= nz*deep*.4
      b.x += nx*deep*.6; b.z += nz*deep*.6
      if(into<=0) continue
      if(b.free===false){ b.vx = bvx; b.vz = bvz; b.free = true; b.rest = 0 }
      const push = into*1.15
      a.vx -= nx*push*.34/heavy; a.vz -= nz*push*.34/heavy
      b.vx += nx*push*.75; b.vz += nz*push*.75
      b.spin = clamp((b.spin||0)+(nx*Math.cos(b.h)+nz*Math.sin(b.h))*j*into*.13,-4,4)
      force = Math.max(force,into)
    }
    return force
  }

  /* Patrols of the intrusion detection */

  const patrols = Array.from({length:COUNT.patrol},(_,i)=>({...newCar(),i,on:false,stuck:0,back:0,way:[],age:9}))
  let stars = 0, calm = 0, met = 0, cornered = 0, siren = 0
  function alarm(count){
    stars = clamp(Math.max(stars,count),0,3)
    calm = met = 0
    sound.alarm()
    showScore()
  }
  function dismiss(){
    stars = calm = cornered = 0
    for(const p of patrols) p.on = false
    showScore()
  }
  function movePatrols(dt){
    let nearest = null, near = 1e9
    patrols.forEach((p,i)=>{
      const wanted = i<[0,1,2,3][stars]
      const away = Math.hypot(p.x-car.x,p.z-car.z)
      if(!wanted){ if(p.on&&away>90) p.on = false; if(!p.on) return }
      if(wanted&&(!p.on||away>240)){
        // They come out of a side street behind the player.
        let best = null, score = 1e9
        for(let n=0;n<NODES*NODES;n++){
          const dx = nodeX(n)-car.x, dz = nodeZ(n)-car.z, d = Math.hypot(dx,dz), ahead = dx*Math.sin(car.h)-dz*Math.cos(car.h)
          if(d<95||d>210) continue
          const s = Math.abs(d-115)+(ahead>0?60:0)+Math.random()*40
          if(s<score){ score = s; best = n }
        }
        if(best==null) return
        Object.assign(p,newCar(),{x:nodeX(best)+3,z:nodeZ(best)+3,on:true,stuck:0,back:0,age:9})
        p.h = Math.atan2(car.x-p.x,-(car.z-p.z))
      }
      if((p.age += dt)>.45){ p.age = 0; p.way = wayTo(p.x,p.z,null,car.x,car.z) }
      while(p.way.length>2&&Math.hypot(p.way[1][0]-p.x,p.way[1][1]-p.z)<15) p.way.splice(1,1)
      const [tx,tz] = away<26?[car.x+car.vx*.25,car.z+car.vz*.25]:p.way[1]||[car.x,car.z]
      const turn = bend(Math.atan2(tx-p.x,-(tz-p.z))-p.h), sharp = Math.abs(turn)
      const input = {steer:clamp(turn*1.9,-1,1),gas:p.speed>16&&sharp>.6?-.6:1,hand:p.speed>12&&sharp>1.1,top:34}
      if(p.back>0){ p.back -= dt; input.gas = -1; input.steer *= -1 }
      else if(p.speed<2){ if((p.stuck += dt)>1.1){ p.stuck = 0; p.back = .9 } }
      else p.stuck = 0
      if(p.air>0) input.hand = false
      // Next to a car that has stopped the patrol stops too, instead of pushing it along the street.
      if(away<8&&car.speed<6&&p.back<=0){ input.gas = p.speed>1.5?-1:0; input.hand = true; p.stuck = 0 }
      if(car.dead||mission?.phase!=='drive') input.gas = p.speed>2?-.7:0
      drive(p,input,city,dt)
      for(const o of others) bump(p,o,2)
      if(away<near){ near = away; nearest = p }
    })
    for(let i=0;i<patrols.length;i++) for(let j=i+1;j<patrols.length;j++) if(patrols[i].on&&patrols[j].on) bump(patrols[i],patrols[j])
    const blink = lights.time.value*5%1<.5
    siren = nearest?clamp(1.1-near/130,0,1):0
    lights.siren.value.set(nearest?.x??0,1.7,nearest?.z??0,nearest?1:0)
    lights.sirenColor.value.set(blink?'#ff1410':'#1c50ff')
    if(!stars||mission?.phase!=='drive') return
    // Only a patrol that has been close can be lost. If none gets through, the search ends after a while.
    met = near<62?99:met+dt
    calm = near>62&&met>20?calm+dt:Math.max(0,calm-dt*.5)
    if(calm>5){
      calm = 0
      stars--
      showScore()
      if(!stars){ radio(say('clear')); toast(t('Entkommen','Escaped'),GREEN,'+50'); add(50) }
    }
    cornered = near<8.5&&car.speed<5?cornered+dt:Math.max(0,cornered-dt*2)
    if(cornered>1.7){
      dismiss()
      mission.ttl -= CAUGHT
      flash()
      const [x,z] = closestStreet()
      setCar(x,z,Math.round(car.h/(Math.PI/2))*Math.PI/2)
      toast(t('Quarantäne','Quarantine'),RED,`TTL −${CAUGHT}`)
      radio(say('caught'))
      sound.lose()
      plotRoute()
    }
  }
  function closestStreet(){
    const [a,b] = endsOf(car.x,car.z)
    if(b==null) return [nodeX(a),nodeZ(a)]
    const q = clamp(((car.x-nodeX(a))*(nodeX(b)-nodeX(a))+(car.z-nodeZ(a))*(nodeZ(b)-nodeZ(a)))/PITCH**2,0,1)
    // Never on top of a firewall
    const safe = closed.has(segmentKey(a,b))?(q<.5?.05:.95):q
    return [mix(nodeX(a),nodeX(b),safe),mix(nodeZ(a),nodeZ(b),safe)]
  }

  /* Orders. A wrong port wrecks the car, and Ziggy explains the rule. */

  let mission = null, told = false, talked = null
  const seen = new Set()
  const best = {
    get(){ try { return Number(localStorage.getItem('nutaflow_drive_best'))||0 } catch { return 0 } },
    set(v){ try { localStorage.setItem('nutaflow_drive_best',String(v)) } catch { /* Storage can be disabled. */ } }
  }
  const pathKey = b => JSON.stringify([b.a.id,b.b.id])
  function allowedFor(link){
    // All rules count here, not only the filtered ones.
    const names = new Set()
    for(const r of page.rows()) if(page.endpoint(r,'Source').id===link.a.id&&page.endpoint(r,'Destination').id===link.b.id)
      for(const name of page.channels(r)) names.add(name)
    return [...names]
  }
  const rowOf = (link,port) => link.indices.map(i=>page.rows()[i]).find(r=>page.channels(r).includes(port))
  // What a port is for, no matter between whom
  function meaning(port){
    const row = page.rows().find(r=>page.channels(r).includes(port))
    const service = row?.Service||USUAL[port]||''
    return {service:row?.ServiceText||service,about:guide.service(service)||guide.service(USUAL[port])}
  }
  // Firewalls stand in the middle of a street, away from the railway, the jumps and the start.
  const spots = []
  for(let i=1;i<NODES-1;i++) for(let j=0;j<NODES-1;j++) for(const h of [0,Math.PI/2]){
    const road = i*PITCH-EDGE, along = (j+.5)*PITCH-EDGE
    const x = h?along:road, z = h?road:along, a = h?i*NODES+j:j*NODES+i, b = h?a+1:a+NODES
    if(h&&z===RAIL||Math.hypot(x,z-135)<70) continue
    spots.push({x,z,h,key:segmentKey(a,b)})
  }
  const rough = [[-270,45],[180,-45],[45,270],[-45,-270],[270,135],[-90,225]]
  const usable = spots.filter(s=>!rough.some(([x,z])=>Math.hypot(s.x-x,s.z-z)<20))
  function layGates(links){
    const chosen = [], from = {x:0,z:150}
    let last = from
    for(const link of links){
      const free = usable.filter(s=>chosen.every(c=>Math.hypot(c.x-s.x,c.z-s.z)>110))
      if(!free.length) break
      const cost = s => Math.abs(Math.abs(s.x-last.x)+Math.abs(s.z-last.z)-250)+Math.random()*70
      last = free.map(s=>[cost(s),s]).sort((a,b)=>a[0]-b[0])[0][1]
      chosen.push({...last,link,title:link.b.name,sub:`${link.a.name} → ${link.b.name}`,color:page.colorOf(page.rows()[link.indices[0]])})
    }
    const built = city.gatesAt(chosen)
    gates = chosen.map((g,i)=>({...g,fields:built[i].fields,open:[0,0],wanted:[0,0],before:0}))
    closed = new Set([...gates.map(g=>g.key),...rough.map(([x,z])=>spots.find(s=>Math.hypot(s.x-x,s.z-z)<20)?.key).filter(Boolean)])
    // The jumps on the outer streets are not in the list of spots.
    for(const [x,z] of rough){ const [a,b] = endsOf(x+.01,z); if(b!=null) closed.add(segmentKey(a,b)) }
  }
  const target = () => mission&&mission.phase!=='over'&&mission.phase!=='finale'?gates[mission.at]:null
  const add = points => { if(mission) mission.score += points; showScore() }

  function startMission(){
    const questions = buildQuestions(page.bundles(),allowedFor,ORDERS)
    if(!questions.length){ toast(t('Für diese Auswahl gibt es keine Ports zum Abfragen.','This selection has no ports to ask for.'),RED); return }
    sound.wake()
    keys.clear()
    layGates(questions.map(q=>q.link))
    const orders = questions.slice(0,gates.length).map(q=>({...q,row:rowOf(q.link,q.answer),denied:new Set(),tries:0,solved:false}))
    mission = {phase:told?'drive':'intro',clock:0,at:0,orders,ttl:TTL,shields:SHIELDS,score:0,first:0,streak:0,bestStreak:0,elapsed:0,paused:false,warned:false,chase:0,reason:''}
    told = true
    dismiss()
    lights.power.value = 0
    car.nitro = 1
    setCar(4.6,158,0)
    for(const o of others) settle(o,30,240)
    repairLamps()
    document.body.classList.add('mission')
    panel(null)
    radio('')
    showOrder(true)
    if(mission.phase==='intro') $('driveTitle').hidden = false
    else begin()
    buttons()
    $('scene').focus({preventScroll:true})
  }
  function begin(){
    if(!mission) return
    mission.phase = 'drive'
    $('driveTitle').hidden = true
    view.orbit = 0
    toast(t('Los!','Go!'),AMBER,t('WASD fahren · Leertaste Handbremse · Umschalt Nitro','WASD drive · Space handbrake · Shift nitro'))
    radio(say('start'),7)
  }
  function showOrder(fresh){
    const o = mission.orders[mission.at], goal = gates[mission.at]
    // The firewalls of later orders stand open until it is their turn.
    goal.wanted.fill(0)
    goal.open.fill(0)
    if(fresh) o.options.forEach((name,i)=>{ labels[i] = name })
    choose(fresh&&mission.at===0?0:wagon,true)
    showWagons()
    showCard()
    city.shine(goal.x,goal.z)
    plotRoute()
    showScore()
  }
  function hint(){
    if(mission?.phase==='drive'){
      const o = mission.orders[mission.at]
      if(!o.hinted){ mission.ttl -= HINT; o.hinted = true }
      radio(guide.hint(o.row).join(' '),9)
    }else if(!mission) radio(talked||say('free'),9)
  }
  // The car reaches the field of a firewall.
  function arrive(gate,i,c,way){
    const level = c>0?0:1
    if(gate.wanted[level]) return
    if(!mission){ gate.wanted.fill(1); return }
    if(i!==mission.at||mission.phase!=='drive') return
    const order = mission.orders[mission.at], port = labels[wagon], right = port===order.answer
    if((port.startsWith('TCP')?0:1)!==level){
      // The wrong level only costs a little time. The car starts again in front of the right one.
      gate.fields[level].material.uniforms.hit.value = 1
      lineUp(gate,wagon,-way)
      swapped = 1
      mission.ttl -= 3
      flash()
      sound.level()
      toast(port.startsWith('TCP')?t('TCP fährt oben','TCP drives on top'):t('UDP fährt unten','UDP drives below'),AMBER,t(`${port} muss auf die andere Ebene`,`${port} has to take the other level`))
      return
    }
    order.tries++
    if(!right){ crash(gate,order,port,way); return }
    gate.wanted[level] = 1
    gate.open[level] = .25
    order.solved = true
    const clean = order.tries===1
    if(clean){ mission.first++; mission.streak++; mission.bestStreak = Math.max(mission.bestStreak,mission.streak) }
    const won = (clean?200:80)+(clean?mission.streak*25:0)
    mission.score += won
    mission.ttl = Math.min(199,mission.ttl+WON)
    slow = .28
    wantSlow = 1
    flash()
    sound.allow()
    sparks(car.x,car.y+1,car.z,GREEN,46,10)
    if(stars) dismiss()
    const {service} = meaning(port)
    toast('ALLOW',GREEN,[port,order.row.ServiceText||service].filter(Boolean).join(' · ')+` · +${won}`)
    car.nitro = 1
    if(mission.at===mission.orders.length-1){ finale(); return }
    mission.at++
    showOrder(true)
    if(mission.at===mission.orders.length-1) radio(say('last'))
    // Now and then the intrusion detection gets nervous without a reason.
    else if(mission.at===2||mission.at===4) mission.chase = 4
  }
  function crash(gate,order,port,way){
    mission.phase = 'wreck'
    mission.clock = 0
    mission.shields--
    mission.streak = 0
    order.denied.add(port)
    gate.fields[car.y>2?0:1].material.uniforms.hit.value = 1.6
    const s = Math.sin(gate.h), c = Math.cos(gate.h)
    const hard = clamp(car.speed,14,34)
    Object.assign(car,{dead:true,vx:-s*way*hard*.4+(Math.random()-.5)*5,vz:c*way*hard*.4+(Math.random()-.5)*5,vy:8.5,spin:4.5*(Math.random()<.5?-1:1)})
    explode(car.x,car.y+.8,car.z)
    view.shake = 2.4
    slow = .16
    wantSlow = .3
    sound.boom()
    flash(RED)
    banner('DENY',RED)
    keys.clear()
    showScore()
  }
  function explain(){
    const order = mission.orders[mission.at], port = [...order.denied].at(-1), {service,about} = meaning(port)
    if(mission.shields<=0){ finish('dropped'); return }
    mission.phase = 'card'
    const text = document.createDocumentFragment(), {a,b} = order.link
    line(text,'h2',`DENY · ${port}`)
    line(text,'p',(service?t(`${port} gehört zu ${service}.`,`${port} belongs to ${service}.`)+' ':'')+(about||''))
    line(text,'p',t(`Zwischen ${a.name} und ${b.name} steht dafür keine Regel in der Matrix. Was nicht erlaubt ist, verwirft die Firewall.`,
      `The matrix has no rule for it between ${a.name} and ${b.name}. The firewall drops what is not allowed.`),'drive-rule')
    line(text,'p',guide.hint(order.row).join(' '),'drive-hint')
    line(text,'p',t('Mit welchem Wagen fährst du weiter?','Which car do you take next?'))
    panel(text,order.options.map((name,i)=>order.denied.has(name)?null:[`${i+1} · ${name}`,()=>restart(i)]).filter(Boolean))
  }
  /** Puts the car in front of a firewall, on the lane that leads to the level of its port. */
  function lineUp(gate,k,side){
    const c = Math.cos(gate.h), s = Math.sin(gate.h), over = labels[k].startsWith('TCP')?5.9:-5.9
    setCar(gate.x+s*side*43+c*over,gate.z-c*side*43+s*over,gate.h+(side>0?Math.PI:0),8)
    plotRoute()
  }
  function restart(k){
    if(mission?.phase!=='card') return
    const gate = gates[mission.at]
    // Back to the side the player came from
    const side = city.local(gate,car.x,car.z)[0]>0?1:-1
    panel(null)
    mission.phase = 'drive'
    lineUp(gate,k,side)
    choose(k,true)
    showWagons()
    swapped = 1
    sound.swap()
    alarm(1)
    radio(say('wrong'))
    plotRoute()
    $('scene').focus({preventScroll:true})
  }
  function finale(){
    mission.phase = 'finale'
    mission.clock = 0
    city.shine(0,0,'#8dffc0')
    radio(say('done'),7)
    sound.win()
    document.body.classList.add('cinema')
  }
  function finish(reason){
    if(!mission||mission.phase==='over') return
    mission.phase = 'over'
    mission.reason = reason
    document.body.classList.remove('cinema')
    dismiss()
    radio('')
    keys.clear()
    const done = reason==='delivered'
    if(done) mission.score += Math.round(mission.ttl)*5+mission.shields*100
    else sound.lose()
    const record = mission.score>best.get()
    if(record) best.set(mission.score)
    showScore()
    const text = document.createDocumentFragment()
    line(text,'h2',{delivered:t('Alle Pakete zugestellt','All packets delivered'),dropped:t('Paket verworfen','Packet dropped'),expired:t('TTL abgelaufen','TTL expired')}[reason])
    line(text,'p',`${mission.score} ${t('Punkte','points')}`+(record?` · ${t('neuer Bestwert','new best')}`:` · ${t('Bestwert','best')} ${best.get()}`),'game-total')
    line(text,'p',t(`${mission.first} von ${mission.orders.length} Ports auf Anhieb · beste Serie ${mission.bestStreak} · ${Math.round(mission.elapsed)} Sekunden`,
      `${mission.first} of ${mission.orders.length} ports at first try · best streak ${mission.bestStreak} · ${Math.round(mission.elapsed)} seconds`))
    const list = line(text,'ol','')
    for(const o of mission.orders){
      if(!o.tries) continue
      const item = document.createElement('li'), open = document.createElement('button')
      item.className = o.solved&&o.tries===1?'right':'wrong'
      line(open,'span',`${o.link.a.name} → ${o.link.b.name}`)
      line(open,'b',o.answer)
      line(open,'small',[o.row.Product,o.row.Service].filter(Boolean).join(' · '))
      open.title = t('Regel im Rundgang ansehen','Show the rule in the walkthrough')
      open.onclick = () => page.leaveCity(o)
      item.append(open)
      list.append(item)
    }
    panel(text,[[t('Nochmal fahren','Drive again'),startMission],[t('Frei fahren','Free ride'),()=>leave()]])
  }
  /** Ends the mission. The city stays open for a free ride. */
  function leave(){
    mission = null
    panel(null)
    $('driveTitle').hidden = true
    document.body.classList.remove('mission','cinema')
    dismiss()
    lights.power.value = 0
    seen.clear()
    const links = [], active = page.active()
    for(const b of shuffle([...page.bundles()])) if(links.length<8) links.push(b)
    if(active&&!links.includes(active)) links[0] = active
    layGates(links)
    labels.fill('')
    car.nitro = 1
    choose(wagon,true)
    setCar(4.6,158,0)
    for(const o of others) settle(o,30,240)
    repairLamps()
    city.shine(null)
    route = []
    showCard()
    showWagons()
    showScore()
    buttons()
    radio(say('free'),7)
    $('scene').focus({preventScroll:true})
  }
  function pause(on=true){
    if(!mission||['over','card','intro'].includes(mission.phase)||mission.paused===on) return
    mission.paused = on
    keys.clear()
    if(!on){ panel(null); $('scene').focus({preventScroll:true}); return }
    sound.quiet()
    const text = document.createDocumentFragment()
    line(text,'h2','Pause')
    line(text,'p',controls())
    panel(text,[[t('Weiter','Resume'),()=>pause(false)],[t('Neu starten','Restart'),startMission],[t('Frei fahren','Free ride'),()=>leave()]])
  }
  function crossings(){
    gates.forEach((g,i)=>{
      const [a,c] = city.local(g,car.x,car.z)
      if(Math.abs(a)<60&&Math.abs(c)<ROAD+1){
        const way = Math.sign(car.vx*Math.sin(g.h)-car.vz*Math.cos(g.h))||1
        if(!mission&&Math.abs(a)<40) g.wanted.fill(1)
        if(Math.abs(a)<4.4&&a*way<0) arrive(g,i,c,way)
        if(!mission&&g.before*a<0){
          seen.add(pathKey(g.link))
          talked = guide.route(g.link,page.rows()).join(' ')
          toast(`${g.link.a.name} → ${g.link.b.name}`,g.color,[...g.link.ports].slice(0,6).join(' · '))
          radio(talked,10)
          showCard()
        }
        g.before = a
      }else g.before = 0
    })
  }

  /* Lanterns fall when a car hits them. */

  const fallen = []
  const lampMesh = [new T.MeshStandardMaterial({vertexColors:true,roughness:.5,metalness:.6})]
  function repairLamps(){
    for(const f of fallen){
      f.mesh.removeFromParent()
      for(const m of [city.lampPosts,city.lampHeads]) m.setMatrixAt(f.i,f.matrix)
    }
    fallen.length = 0
    for(const m of [city.lampPosts,city.lampHeads]) m.instanceMatrix.needsUpdate = true
  }
  function hitLamps(){
    if(car.speed<5||car.y>1) return
    for(let i=0;i<city.posts.length;i++){
      const [x,,z,turn] = city.posts[i]
      if(Math.abs(x-car.x)>3||Math.abs(z-car.z)>3) continue
      const dx = x-car.x, dz = z-car.z, a = dx*Math.sin(car.h)-dz*Math.cos(car.h), c = dx*Math.cos(car.h)+dz*Math.sin(car.h)
      if(Math.abs(a)>2.5||Math.abs(c)>1.2||fallen.some(f=>f.i===i)) continue
      const matrix = new T.Matrix4(), mesh = new T.Mesh(city.lampPost,lampMesh[0])
      city.lampPosts.getMatrixAt(i,matrix)
      place.scale.setScalar(0); place.updateMatrix()
      for(const m of [city.lampPosts,city.lampHeads]){ m.setMatrixAt(i,place.matrix); m.instanceMatrix.needsUpdate = true }
      mesh.position.set(x,.2,z); mesh.rotation.order = 'YXZ'; mesh.rotation.y = turn
      scene.add(mesh)
      fallen.push({i,matrix,mesh,vx:car.vx*.55,vz:car.vz*.55,tip:0,vt:1.5+car.speed*.09,axis:new T.Vector3(-car.vz,0,car.vx).normalize().negate(),turn})
      sparks(x,1,z,'#ffd27a',24,8)
      car.vx *= .93; car.vz *= .93
      view.shake = Math.max(view.shake,.6)
      sound.lamp()
      if(fallen.length>24) fallen[0].mesh.visible = false
    }
  }
  const turned = new T.Quaternion(), upright = new T.Vector3(0,1,0)
  function moveLamps(dt){
    for(const f of fallen){
      if(f.tip<1.5){ f.tip = Math.min(1.5,f.tip+f.vt*dt); f.vt += 5*dt }
      const calm_ = Math.exp(-2.2*dt)
      f.vx *= calm_; f.vz *= calm_
      f.mesh.position.x += f.vx*dt; f.mesh.position.z += f.vz*dt
      f.mesh.position.y = .2+Math.sin(Math.min(1,f.tip/1.5)*Math.PI)*.9
      f.mesh.quaternion.setFromAxisAngle(f.axis,f.tip).multiply(turned.setFromAxisAngle(upright,f.turn))
    }
  }

  /* One step of the world */

  let drift = 0, airtime = 0, heard = 0
  function input(){
    const held = k => keys.has(k)?1:0
    let steer = held('d')-held('a'), gas = held('w')-held('s'), hand = keys.has(' '), nitro = keys.has('shift')
    const pad = navigator.getGamepads?.().find(Boolean)
    if(pad){
      const x = Math.abs(pad.axes[0])>.12?pad.axes[0]:0, b = i => pad.buttons[i]?.value||0
      if(x) steer = x*Math.abs(x)**.4
      if(b(7)||b(6)) gas = b(7)-b(6)
      hand ||= b(0)>.5
      nitro ||= b(1)>.5||b(5)>.5
    }
    return {steer,gas:nitro&&gas>=0?1:gas,hand,nitro}
  }
  function step(dt){
    const phase = mission?.phase
    if(phase==='intro'||phase==='card'||phase==='over'){ moveTraffic(dt); return }
    const p = car, controls_ = phase==='wreck'||phase==='finale'?{steer:0,gas:0,hand:phase==='finale',nitro:false}:input()
    // Without a hand on the wheel the car follows the street.
    if(!controls_.steer&&p.speed>8&&!p.dead&&p.air===0){
      const off = bend(Math.round(p.h/(Math.PI/2))*Math.PI/2-p.h)
      if(Math.abs(off)<.3) controls_.steer = clamp(off*2.4,-.35,.35)
    }
    const boosted = p.boost
    p.hand = controls_.hand
    const hit = drive(p,controls_,city,dt)
    if(p.boost&&!boosted) sound.boost()
    p.nitro = clamp(p.nitro+(p.boost?-.3:.045)*dt,0,1)
    if(hit>4&&!p.dead){
      sound.bump(clamp(hit/25,0,1))
      view.shake = Math.max(view.shake,hit*.055)
      if(hit>7){ sparks(p.x+Math.sin(p.h)*1.8,p.y+.6,p.z-Math.cos(p.h)*1.8,'#ffc46a',Math.round(hit),7); drift = 0 }
    }
    moveTraffic(dt)
    for(const o of others){
      const force = bump(p,o)
      if(force>3&&!p.dead){ sound.bump(clamp(force/25,0,1)); view.shake = Math.max(view.shake,force*.05); sparks((p.x+o.x)/2,.7,(p.z+o.z)/2,'#ffc46a',Math.round(force),6); drift = 0 }
    }
    movePatrols(dt)
    for(const o of patrols) if(o.on){
      const force = bump(p,o)
      if(force>4){ sound.bump(clamp(force/25,0,1)); view.shake = Math.max(view.shake,force*.05); sparks((p.x+o.x)/2,.7,(p.z+o.z)/2,'#ffc46a',Math.round(force),6) }
    }
    if(!p.dead){ hitLamps(); crossings() }
    // Drifting and flying fill the nitro.
    if(Math.abs(p.slip)>5&&p.speed>10&&p.air===0){ drift += dt; p.nitro = Math.min(1,p.nitro+dt*.3) }
    else if(drift>0&&p.air===0){
      if(drift>.7&&Math.abs(p.slip)<3){ const won = Math.round(drift*4)*10; toast('Drift',TEAL,`+${won}`); add(won) }
      if(Math.abs(p.slip)<3) drift = 0
    }
    if(p.air>0){ if(!airtime) sound.jump(); airtime += dt }
    else if(airtime){
      if(airtime>.55&&!p.dead){ const won = Math.round(airtime*10)*10; toast(t('Sprung','Jump'),TEAL,`+${won}`); add(won); p.nitro = Math.min(1,p.nitro+.3) }
      if(airtime>.3){ view.shake = Math.max(view.shake,.5); sound.bump(.3) }
      airtime = 0
    }
    canAt.forEach(c=>{
      c.back = Math.max(0,c.back-dt)
      if(!c.back&&p.y<1.5&&Math.hypot(c.x-p.x,c.z-p.z)<2.6){ c.back = 25; p.nitro = 1; sound.pick(); sparks(c.x,1,c.z,TEAL,18,6); add(20) }
    })
    if(p.air===0&&(Math.abs(p.slip)>5||p.hand&&p.speed>9)&&Math.random()<dt*46)
      puff(p.x-Math.sin(p.h)*1.5+(Math.random()-.5)*1.8,p.y+.25,p.z+Math.cos(p.h)*1.5+(Math.random()-.5)*1.8,'#7d8590',{life:.9,size:.7,grow:2.6,a:.2,vx:p.vx*.25,vz:p.vz*.25,vy:.9})
    if(p.boost) for(const s of [-.4,.4]) if(Math.random()<dt*70)
      puff(p.x-Math.sin(p.h)*2.5+Math.cos(p.h)*s,p.y+.35,p.z+Math.cos(p.h)*2.5+Math.sin(p.h)*s,Math.random()<.5?'#48c8ff':'#8f7bff',{life:.16,size:.5,grow:-1.5,a:1.6,hot:1,vx:p.vx*.86,vz:p.vz*.86})
    if(p.dead&&Math.random()<dt*60) puff(p.x,p.y+.9,p.z,Math.random()<.4?'#ff7a1c':'#191716',{life:1,size:.9,grow:2.4,a:.5,vy:2.2,hot:Math.random()<.3?1:0})
    // A car that crashed turns over in the air.
    if(p.dead) tumble += (p.air>0?5.2:0)*dt
    if(phase!=='drive') return
    const m = mission
    m.elapsed += dt
    m.ttl -= dt
    if(m.chase>0&&(m.chase -= dt)<=0){ alarm(2); radio(say('chase')) }
    if(m.ttl<20&&!m.warned){ m.warned = true; radio(say('time')) }
    if(m.ttl>40) m.warned = false
    if(m.ttl<10&&Math.ceil(m.ttl)!==heard){ heard = Math.ceil(m.ttl); sound.tick() }
    if(m.ttl<=0) finish('expired')
  }

  /* Pictures */

  const where = new T.Vector3(), gaze = new T.Vector3()
  function film(from,to,fov){
    lens.position.set(...from)
    lens.lookAt(...to)
    view.fov = fov
  }
  // The opening: over the roofs, along a wet street, around the car
  const OPENING = 11
  function opening(dt){
    const m = mission, q = m.clock += dt, goal = gates[m.at]
    const title = $('driveTitle')
    title.dataset.part = q<3.8?1:q<7.4?2:3
    if(q<3.8){
      const k = q/3.8, a = Math.atan2(goal.x,-goal.z)
      film([Math.sin(a+Math.PI+.35-k*.25)*(400-k*70),150-k*22,-Math.cos(a+Math.PI+.35-k*.25)*(400-k*70)],[goal.x*.4,86,goal.z*.4],52)
    }else if(q<7.4){
      const k = (q-3.8)/3.6
      film([-6.2+k*2,.75+k*.9,245-k*52],[3,5.4-k*2.4,110],46)
    }else{
      const k = smooth((q-7.4)/3.4), a = mix(2.5,0,k), r = mix(5.4,7,k)
      film([car.x-Math.sin(a)*r,mix(.8,2.5,k),car.z+Math.cos(a)*r],[car.x,mix(.7,1.4,k),car.z-k*3],mix(42,62,k))
    }
    if(q>OPENING-.2) begin()
  }
  function ending(dt){
    const m = mission, q = m.clock += dt
    lights.power.value = smooth(q/5)
    if(q>1.6){
      if(Math.random()<dt*2.2){
        const a = Math.random()*6.28, r = 60+Math.random()*120, x = Math.cos(a)*r, z = Math.sin(a)*r, y = 200+Math.random()*60
        const color = [GREEN,AMBER,TEAL,'#ff5a9a'][Math.floor(Math.random()*4)]
        for(let i=0;i<34;i++){ const b = Math.random()*6.28, u = Math.random()*2-1, v = 26, w = Math.sqrt(1-u*u); puff(x,y,z,color,{life:1.6+Math.random()*.7,size:3.4,grow:0,a:2,hot:1,vx:Math.cos(b)*w*v,vy:u*v,vz:Math.sin(b)*w*v,drop:7}) }
      }
      const k = q-1.6, a = .6+k*.11, r = 330-k*9
      film([Math.sin(a)*r,130+k*7,Math.cos(a)*r],[0,105+k*3,0],56)
    }
    if(q>9.5) finish('delivered')
    return q>1.6
  }
  function look(dt,real){
    const p = car, phase = mission?.phase
    if(phase==='intro') return opening(real)
    if(phase==='finale'&&ending(real)) return
    const crashed = phase==='wreck'||phase==='card'
    if(crashed||phase==='over'||mission?.paused) view.orbit += real*.32
    else view.orbit = ease(view.orbit,0,4,real)
    const s = Math.sin(p.h), c = Math.cos(p.h)
    if(view.near&&!crashed&&phase!=='over'){
      const nod = p.pitch*1.4
      lens.position.set(p.x+s*.15,p.y+1.32,p.z-c*.15)
      const a = p.h+game.angle+(keys.has('c')?Math.PI:0)
      lens.lookAt(p.x+Math.sin(a)*20,p.y+1.2+nod*8+(game.horizon-.44)*20,p.z-Math.cos(a)*20)
      wagons[wagon].group.visible = false
    }else{
      wagons[wagon].group.visible = true
      // The camera hangs on a soft arm and looks where the car slides.
      const slide = p.speed>6&&!p.dead?clamp(Math.atan2(p.slip,Math.max(6,p.vx*s-p.vz*c)),-.6,.6):0
      const want = p.dead?view.yaw:p.h+slide*.55
      view.yaw += bend(want-view.yaw)*(1-Math.exp(-(p.speed>4?6.2:3)*dt))
      const a = view.yaw+game.angle+view.orbit+(keys.has('c')&&!crashed?Math.PI:0)
      view.y = ease(view.y,p.y,p.air?3.5:11,dt)
      const tilt = clamp((game.horizon-.44)*4,-.9,2.4)
      let far = (crashed?8.5:6.9+p.speed*.034)/zoom
      // Never behind a wall
      for(;far>2.2;far -= .5) if(city.clear(p.x-Math.sin(a)*far,p.z+Math.cos(a)*far,p.y+2.4)) break
      const deck = city.heightAt(p.x-Math.sin(a)*far,p.z+Math.cos(a)*far,view.y+2)
      lens.position.set(p.x-Math.sin(a)*far,Math.max(view.y+(crashed?1.7:2.15)+tilt,deck+.8),p.z+Math.cos(a)*far)
      lens.lookAt(p.x+Math.sin(a)*3.4,view.y+1.25-tilt*.15+(crashed?0:.1),p.z-Math.cos(a)*3.4)
    }
    if(view.shake>.01&&!reduce.matches){
      const time = performance.now()/1000
      lens.position.x += Math.sin(time*61)*view.shake*.12
      lens.position.y += Math.sin(time*47)*view.shake*.12
    }
    view.shake = ease(view.shake,0,6,real)
    const fast = reduce.matches?0:clamp((p.speed-12)/50,0,1)
    view.fov = ease(view.fov,crashed?52:60+fast*22+(p.boost?7:0),4,real)
  }
  let zoom = 1
  function animate(dt,real){
    const p = car, time = lights.time.value, still = reduce.matches
    const s = Math.sin(p.h), c = Math.cos(p.h), w = wagons[wagon]
    const f = p.vx*s-p.vz*c
    swapped = Math.max(0,swapped-real*3)
    const lean = clamp(p.spin*p.speed*.0032+p.slip*.012,-.11,.11)
    roll = ease(roll,lean,9,dt)
    w.group.position.set(p.x,p.y+(p.dead?Math.abs(Math.sin(tumble/2))*.9:0),p.z)
    w.group.rotation.set(0,0,0)
    w.group.rotation.order = 'YXZ'
    w.group.rotation.y = -p.h
    w.group.rotation.x = p.pitch
    w.group.rotation.z = p.dead?tumble:0
    w.group.scale.setScalar(1-swapped*.35)
    const squat = p.air?0:clamp((p.throttle>0?-.02:0)-(p.boost?.018:0)+(p.braking&&p.speed>4?.03:0),-.05,.05)
    w.body.rotation.x = ease(w.body.rotation.x,-squat,7,dt)
    w.body.rotation.z = roll
    w.body.position.y = still?0:Math.sin(time*31)*.004*(1+p.throttle)+(p.air?.05:0)
    w.brake.visible = p.braking
    for(const {hub,tyre,front} of w.wheels){
      if(front) hub.rotation.y = -p.steer*.5
      if(!(p.hand&&!front)) tyre.rotation.x -= f/w.m.wheel*dt
    }
    lights.carPos.value.set(p.x+s*1.9,p.y+.75,p.z-c*1.9)
    lights.carDir.value.set(s,-.055+p.pitch,-c).normalize()
    lights.beam.value = p.dead?.15:1
    // Lanterns sweep over the paint as the car passes them.
    const gx = Math.abs(((p.x+45)%90+90)%90-45), gz = Math.abs(((p.z+45)%90+90)%90-45), mod = v => Math.abs(((v%45)+45)%45-22.5)
    const by = gx<gz?mod(p.z):mod(p.x)
    lamp.intensity = .35+2.2/(1+by*by*.03)
    lamp.target.position.set(p.x,p.y,p.z)
    lamp.position.set(p.x+(gx<gz?6:by),p.y+8,p.z+(gx<gz?by:6))
    moon.target.position.copy(lamp.target.position)
    moon.position.copy(lamp.target.position).addScaledVector(lights.moon.value,30)
    let n = 0
    const shade = (x,y,z,h,size=1) => {
      place.position.set(x,y+.03,z); place.rotation.set(0,-h,0); place.scale.setScalar(size); place.updateMatrix()
      shadows.setMatrixAt(n++,place.matrix)
    }
    shade(p.x,city.heightAt(p.x,p.z,p.y+.3),p.z,p.h,clamp(1-(p.air>0?.25:0),.5,1))
    for(const o of others){
      const y = city.heightAt(o.x,o.z,0)
      fleets[o.kind].put(o.i,o.x,y,o.z,o.h)
      shade(o.x,y,o.z,o.h)
    }
    for(const o of patrols){
      fleets.patrol.put(o.i,o.x,o.on?o.y:-9,o.z,o.h,o.pitch,clamp(o.spin*o.speed*.003,-.08,.08),o.on?1:0)
      shade(o.x,o.on?o.y:-9,o.z,o.h,o.on?1:0)
    }
    for(const fleet of Object.values(fleets)) fleet.done()
    shadows.instanceMatrix.needsUpdate = true
    canAt.forEach((can,i)=>{
      place.position.set(can.x,1.1+Math.sin(time*2+i)*.15,can.z); place.rotation.set(0,time*2+i,0); place.scale.set(can.back?0:1,can.back?0:1.35,can.back?0:1); place.updateMatrix()
      cans.setMatrixAt(i,place.matrix)
    })
    cans.instanceMatrix.needsUpdate = true
    for(const g of gates) g.fields.forEach((field,k)=>{
      // Only the firewall of the order is closed.
      if(mission&&g!==target()) g.wanted[k] = 1
      g.open[k] = clamp(g.open[k]+(g.wanted[k]?real*2.4:0),0,1)
      const u = field.material.uniforms
      u.open.value = g.open[k]
      u.hit.value = ease(u.hit.value,0,3,real)
      field.visible = g.open[k]<1
    })
    layMarks()
    moveLamps(dt)
    vents(dt)
    movePuffs(dt)
    if((routeAge += real)>.35) plotRoute()
    arrows.visible = mission?.phase==='drive'
    if(arrows.visible) layArrows(time)
    look(dt,real)
    // Just before a crash is over the card with the rule appears.
    if(mission?.phase==='wreck'&&(mission.clock += real)>2.5) explain()
    if(Math.abs(lens.fov-view.fov)>.01){ lens.fov = view.fov; lens.updateProjectionMatrix() }
    const flashBefore = lights.flash.value
    city.animate(real,lens,still)
    if(lights.flash.value>.9&&flashBefore<.5) sound.thunder()
    if(radioTime>0&&(radioTime -= real)<=0) radio('')
    dash()
  }

  /* Picture quality follows the speed of the computer. */

  const composer = new T.EffectComposer(renderer,new T.WebGLRenderTarget(1,1,{type:T.HalfFloatType,samples:4}))
  const bloom = new T.UnrealBloomPass(new T.Vector2(1,1),.46,.6,1)
  const bright = bloom.materialHighPassFilter, sample = 'vec4 texel = texture2D( tDiffuse, vUv );'
  bright.fragmentShader = bright.fragmentShader.replace(sample,sample+' texel.rgb = min( max( texel.rgb, 0.0 ), 5.0 );')
  // Colours of a film at night, a dark edge, grain, and a blur when the car is fast
  const grade = new T.ShaderPass(new T.ShaderMaterial({
    uniforms:{tDiffuse:{value:null},rush:{value:0},time:lights.time,grey:{value:0}},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:`uniform sampler2D tDiffuse;uniform float rush,time,grey;varying vec2 vUv;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.98,78.2)))*43758.5);}
      void main(){
        vec2 d=vUv-vec2(.5,.52);float r=dot(d,d)*4.;vec3 c;
        if(rush>.01){c=vec3(0.);float o=hash(gl_FragCoord.xy);for(int i=0;i<8;i++)c+=texture2D(tDiffuse,vUv-d*r*rush*.07*(float(i)+o)/8.).rgb;c/=8.;}
        else c=texture2D(tDiffuse,vUv).rgb;
        float l=dot(c,vec3(.3,.59,.11));
        c=mix(c*vec3(.93,1.,1.1),c*vec3(1.06,1.,.92),smoothstep(.02,.5,l));
        c=mix(c,vec3(l)*vec3(1.15,.72,.66),grey);
        c*=1.-.3*smoothstep(.35,2.,r);
        c+=(hash(gl_FragCoord.xy+fract(time)*91.)-.5)*.012;
        gl_FragColor=vec4(max(c,0.),1.);
      }`
  }))
  composer.addPass(new T.RenderPass(scene,lens))
  composer.addPass(bloom)
  composer.addPass(grade)
  composer.addPass(new T.OutputPass())
  // Pixels per point, bloom, size of the mirror in the street
  const LEVELS = [[2,true,.5],[1.4,true,.5],[1,true,.45],[.8,true,.3],[.65,false,0]]
  let quality = 0, sized = '', lame = 0
  function render(){
    const w = main.clientWidth, h = main.clientHeight
    if(!w||!h) return
    const [most,glow,mirror] = LEVELS[quality], ratio = Math.min(most,devicePixelRatio||1), key = [w,h,ratio].join()
    if(key!==sized){
      sized = key
      renderer.setPixelRatio(ratio)
      renderer.setSize(w,h,false)
      composer.setPixelRatio(ratio)
      composer.setSize(w,h)
      lens.aspect = w/h
      lens.updateProjectionMatrix()
      cloud.material.uniforms.high.value = h*ratio
    }
    bloom.enabled = glow
    grade.uniforms.rush.value = reduce.matches?0:ease(grade.uniforms.rush.value,mission&&['intro','finale'].includes(mission.phase)?0:clamp((car.speed-30)/32,0,1)*(car.boost?1.5:.7),.2,1)
    grade.uniforms.grey.value = ease(grade.uniforms.grey.value,['wreck','card'].includes(mission?.phase)?.8:0,.12,1)
    city.reflect(renderer,lens,[city.rain,cloud,shadows,marks,arrows],Math.round(w*ratio*mirror),Math.round(h*ratio*mirror))
    composer.render()
  }
  function judge(ms){
    lame = ms>26?lame+1:Math.max(0,lame-2)
    if(lame>40&&quality<LEVELS.length-1){ quality++; lame = 0 }
  }

  /* Display */

  const hud = $('drive')
  const shape = model => {
    // The outline of a car from the numbers that also shape it
    const m = MODELS[model], x = z => ((z+m.l/2)/m.l*92+4).toFixed(1), y = v => (34-v*17).toFixed(1)
    const [from,to] = m.cabin, inside = m.top.filter(([z])=>z<=from||z>=to), front = inside.filter(([z])=>z<=from), rear = inside.filter(([z])=>z>=to)
    const line_ = [...front,...m.roof,...rear].map(([z,v])=>`${x(z)} ${y(v)}`).join('L')
    const wheels = m.axles.map(a=>`<circle cx="${x(a)}" cy="${y(m.wheel)}" r="${m.wheel*18}" fill="#0b0d10" stroke="currentColor" stroke-width="2"/>`).join('')
    return `<svg viewBox="0 0 100 38" aria-hidden="true"><path d="M${x(-m.l/2)} ${y(m.floor)}L${line_}L${x(m.l/2)} ${y(m.floor)}Z" fill="currentColor"/>${wheels}</svg>`
  }
  hud.innerHTML = `
    <div id="driveCard"><span class="drive-count"></span><strong></strong><span class="drive-ask"></span>
      <span class="game-buttons"><button id="driveHint"></button><button id="driveStart"></button><button id="driveLeave"></button></span></div>
    <div id="driveScore"><span id="driveStars" role="img"></span><span><b></b> <i></i></span></div>
    <div id="driveMap"><canvas width="400" height="300" aria-hidden="true"></canvas><div id="driveTtl"><span id="driveShields" role="img"></span><i>TTL</i><b></b></div><div id="driveClock"><span></span></div></div>
    <div id="driveWagons"></div>
    <div id="driveSpeed"><b></b><i>km/h</i><div><span></span></div></div>
    <div id="driveRadio" aria-live="polite"><svg viewBox="0 0 32 32" aria-hidden="true"><rect x="5" y="12" width="22" height="17" rx="4" fill="#c25a41"/><path d="M5 21h22M12 25v4M20 25v4" stroke="#8f3627"/><path d="M4 13a12 9 0 0 1 24 0z" fill="#ffbb58"/><circle cx="12" cy="17" r="2.4" fill="#fff"/><circle cx="20" cy="17" r="2.4" fill="#fff"/><circle cx="12.5" cy="17.3" r="1.1"/><circle cx="19.5" cy="17.3" r="1.1"/></svg><p></p></div>
    <div id="driveToast" aria-live="polite"><b></b><span></span></div>
    <div id="driveBanner" aria-hidden="true"></div>
    <div id="driveFlash" aria-hidden="true"></div>
    <div id="driveTitle" hidden><p></p><h2>Firewall City</h2><small></small></div>
    <div id="drivePanel" role="dialog" aria-modal="true" hidden><div></div><p></p></div>`
  const part = selector => hud.querySelector(selector)
  function line(parent,tag,text,name){
    const node = document.createElement(tag)
    node.textContent = text
    if(name) node.className = name
    parent.append(node)
    return node
  }
  const controls = () => t('WASD fahren · Leertaste Handbremse · Umschalt Nitro · 1, 2, 3 Wagen wechseln · C zurückschauen · V Ansicht',
    'WASD drive · Space handbrake · Shift nitro · 1, 2, 3 change car · C look back · V view')
  part('#driveTitle p').textContent = t('NutaFlow zeigt','NutaFlow presents')
  part('#driveTitle small').textContent = t('Beliebige Taste zum Überspringen','Press any key to skip')
  $('driveStart').onclick = () => startMission()
  $('driveLeave').onclick = () => page.leaveCity()
  $('driveHint').onclick = () => { hint(); $('scene').focus({preventScroll:true}) }
  function buttons(){
    $('driveStart').hidden = Boolean(mission)
    $('driveStart').textContent = t('▶ Aufträge starten','▶ Start orders')
    $('driveLeave').hidden = Boolean(mission)
    $('driveLeave').textContent = t('Zurück zum Rundgang','Back to the walkthrough')
    $('driveHint').textContent = mission?t(`Tipp (I) · TTL −${HINT}`,`Hint (I) · TTL −${HINT}`):t('Erklären (I)','Explain (I)')
  }
  function showCard(){
    const o = mission?.orders[mission.at]
    part('.drive-count').textContent = o?t(`Auftrag ${mission.at+1} von ${mission.orders.length}`,`Order ${mission.at+1} of ${mission.orders.length}`):t('Freie Fahrt','Free ride')
    part('#driveCard strong').textContent = o?`${o.link.a.name} → ${o.link.b.name}`:'Firewall City'
    part('.drive-ask').textContent = o?t('Welcher Port ist freigegeben?','Which port is allowed?'):
      t(`${seen.size} von ${gates.length} Firewalls besucht`,`${seen.size} of ${gates.length} firewalls visited`)
  }
  function showWagons(){
    const o = mission?.orders[mission.at]
    $('driveWagons').replaceChildren(...wagons.map((w,i)=>{
      const button = document.createElement('button')
      button.innerHTML = shape(w.name)
      button.style.setProperty('--tone',w.accent)
      line(button,'kbd',String(i+1))
      line(button,'b',labels[i]||w.title)
      const no = o?.denied.has(labels[i])
      if(o) line(button,'small',no?'DENY':labels[i].startsWith('TCP')?t('obere Ebene','upper level'):t('untere Ebene','lower level'))
      button.disabled = Boolean(no)
      button.setAttribute('aria-pressed',String(i===wagon))
      button.onclick = () => { pickWagon(i); $('scene').focus({preventScroll:true}) }
      return button
    }))
  }
  function pickWagon(i){
    if(mission?.phase==='card'){ if(!mission.orders[mission.at].denied.has(labels[i])) restart(i); return }
    if(car.dead||mission&&(mission.phase!=='drive'||mission.paused||mission.orders[mission.at].denied.has(labels[i]))) return
    choose(i)
  }
  function showScore(){
    const star = $('driveStars')
    star.replaceChildren(...[0,1,2].map(i=>{ const node = document.createElement('i'); node.className = i<stars?'on':''; return node }))
    star.setAttribute('aria-label',t(`Fahndung ${stars} von 3`,`Wanted level ${stars} of 3`))
    star.classList.toggle('hot',stars>0)
    part('#driveScore b').textContent = mission?mission.score:''
    part('#driveScore i').textContent = mission?.streak>1?`×${mission.streak}`:''
    const shields = $('driveShields')
    shields.replaceChildren(...Array.from({length:mission?SHIELDS:0},(_,i)=>{ const node = document.createElement('i'); if(i>=mission.shields) node.className = 'off'; return node }))
    shields.setAttribute('aria-label',mission?t(`${mission.shields} von ${SHIELDS} Schilden`,`${mission.shields} of ${SHIELDS} shields`):'')
    $('driveTtl').hidden = $('driveClock').hidden = !mission
  }
  function panel(content,actions=[]){
    const box = $('drivePanel')
    box.hidden = !content
    if(!content) return
    box.firstElementChild.replaceChildren(content)
    box.setAttribute('aria-label',box.querySelector('h2').textContent)
    box.lastElementChild.replaceChildren(...actions.map(([name,run])=>{ const button = document.createElement('button'); button.textContent = name; button.onclick = run; return button }))
    box.querySelector('p:last-child button').focus({preventScroll:true})
  }
  $('drivePanel').onkeydown = e => {
    if(e.key==='Escape'&&mission?.paused){ e.preventDefault(); pause(false) }
    const k = '123'.indexOf(e.key)
    if(mission?.phase==='card'&&k>=0&&e.key){ e.preventDefault(); pickWagon(k) }
  }
  function again(node){ node.classList.remove('on'); void node.offsetWidth; node.classList.add('on') }
  let toastTimer, radioTime = 0
  function toast(text,color,more=''){
    const node = $('driveToast')
    node.style.setProperty('--tone',color)
    node.firstElementChild.textContent = text
    node.lastElementChild.textContent = more
    node.classList.toggle('long',text.length>16)
    again(node)
    clearTimeout(toastTimer)
    toastTimer = setTimeout(()=>node.classList.remove('on'),2600)
  }
  function banner(text,color){ const node = $('driveBanner'); node.textContent = text; node.style.color = color; again(node) }
  function flash(color='#dff6ff'){ const node = $('driveFlash'); node.style.background = color===RED?'radial-gradient(transparent 30%,#ff3a2ab0)':color; again(node) }
  function radio(text,seconds=5){
    $('driveRadio').classList.toggle('on',Boolean(text))
    if(!text){ radioTime = 0; return }
    part('#driveRadio p').textContent = text
    radioTime = Math.max(seconds,text.length/17)
    sound.radio()
  }
  // The map turns with the car, the way to the firewall is yellow.
  const map = part('#driveMap canvas'), pen = map.getContext('2d')
  const plan = document.createElement('canvas')
  {
    const size = 2*EDGE+120, g = plan.getContext('2d')
    plan.width = plan.height = size
    g.translate(size/2,size/2)
    g.fillStyle = '#0d1a26'; g.fillRect(-size/2,-size/2,size,size)
    g.fillStyle = '#1d232b'; g.fillRect(-EDGE-15,-EDGE-15,2*EDGE+30,2*EDGE+30)
    g.fillStyle = '#5d6874'
    for(let i=-EDGE;i<=EDGE;i+=PITCH){ g.fillRect(i-10,-EDGE-10,20,2*EDGE+20); g.fillRect(-EDGE-10,i-10,2*EDGE+20,20) }
  }
  let shown = ''
  function dash(){
    const p = car, m = mission
    const speed = String(Math.round(p.speed*3.6))
    if(speed!==shown){ shown = speed; part('#driveSpeed b').textContent = speed }
    part('#driveSpeed span').style.transform = `scaleX(${p.nitro.toFixed(3)})`
    $('driveSpeed').classList.toggle('boost',p.boost)
    if(m){
      const left = Math.max(0,Math.ceil(m.ttl))
      if(part('#driveTtl b').textContent!==String(left)){
        part('#driveTtl b').textContent = left
        $('driveMap').classList.toggle('low',left<=20)
      }
      part('#driveClock span').style.transform = `scaleX(${clamp(m.ttl/TTL,0,1).toFixed(3)})`
    }
    pen.setTransform(1,0,0,1,0,0)
    pen.fillStyle = '#0d1a26'
    pen.fillRect(0,0,400,300)
    const size = 1.35-Math.min(.45,p.speed*.009)
    pen.translate(200,205)
    pen.scale(size,size)
    pen.rotate(-view.yaw)
    pen.translate(-p.x,-p.z)
    pen.drawImage(plan,-plan.width/2,-plan.height/2)
    if(route.length>1&&m?.phase==='drive'){
      pen.strokeStyle = AMBER; pen.lineWidth = 9; pen.lineJoin = pen.lineCap = 'round'
      pen.beginPath()
      route.forEach(([x,z],i)=>i?pen.lineTo(x,z):pen.moveTo(x,z))
      pen.stroke()
    }
    const dot = (x,z,r,color,edge) => {
      pen.beginPath(); pen.arc(x,z,r/size,0,7); pen.fillStyle = color; pen.fill()
      if(edge){ pen.strokeStyle = edge; pen.lineWidth = 3/size; pen.stroke() }
    }
    for(const g of gates) if(!m) dot(g.x,g.z,8,g.color,'#0b0d10')
    const goal = target()
    if(goal){
      // At the edge of the map when it is farther away
      const dx = goal.x-p.x, dz = goal.z-p.z, far = Math.hypot(dx,dz), k = Math.min(1,125/size/far)
      dot(p.x+dx*k,p.z+dz*k,12,AMBER,'#0b0d10')
    }
    for(const o of patrols) if(o.on) dot(o.x,o.z,9,lights.time.value*5%1<.5?'#ff3a2c':'#3d7bff','#fff')
    pen.translate(p.x,p.z)
    pen.rotate(p.h)
    pen.scale(1/size,1/size)
    pen.beginPath(); pen.moveTo(0,-15); pen.lineTo(11,13); pen.lineTo(0,7); pen.lineTo(-11,13); pen.closePath()
    pen.fillStyle = '#fff'; pen.fill()
    pen.strokeStyle = '#0b0d10'; pen.lineWidth = 2; pen.stroke()
  }

  /* What the page calls. The walkthrough has the same interface. */

  let last = 0, acc = 0, ready = false
  const game = {
    keys,angle:0,horizon:.44,current:null,lift:null,visited:()=>false,
    get mission(){return mission},get gates(){return gates},get stars(){return stars},get wagon(){return wagon},
    get info(){return renderer.info},
    car,labels,others,patrols,arrows,lights,view,startMission,pause,leave,choose:pickWagon,alarm,
    get route(){return route},
    stop(){ keys.clear(); last = 0; sound.quiet() },
    // The rules or the filter have changed.
    prepareRoute(){ page.classic.prepareRoute(); leave(); ready = true },
    reset(){ if(mission) return; const [x,z] = closestStreet(); setCar(x,z,Math.round(car.h/(Math.PI/2))*Math.PI/2) },
    select(b){ this.current = b; if(b) page.classic.assign(b) },
    zoom(f){ zoom = clamp(zoom*f,.6,1.7) },
    pick(){ return mission?.phase==='intro'?{text:t('Überspringen','Skip'),run:begin}:null },
    key(e){
      if(e.ctrlKey||e.altKey||e.metaKey) return
      const k = page.direction(e)
      sound.wake()
      if(mission?.phase==='intro'){ if(!e.repeat) begin(); e.preventDefault(); return }
      if(k==='escape'||k==='p'){ if(mission) pause(!mission.paused); else if(k==='escape') page.leaveCity() }
      else if(['w','a','s','d',' ','shift','c'].includes(k)) keys.add(k)
      else if('123'.includes(k)&&k){ if(!e.repeat) pickWagon(Number(k)-1) }
      else if(k==='i'){ if(!e.repeat) hint() }
      else if(k==='v') view.near = !view.near
      else if(k==='n') $('sound').click()
      else if(k==='f') $('full').click()
      else if(k==='-'||k==='+'||k==='=') this.zoom(k==='-'?.85:1.18)
      else if(k==='enter'){ if(!mission&&!e.repeat) startMission() }
      else if(k==='0') this.reset()
      else return
      e.preventDefault()
    },
    // The jump key of the touch controls
    jump(){ sound.wake(); keys.add('shift'); setTimeout(()=>keys.delete('shift'),1500) },
    move(){},
    /** Moves the world on by a number of seconds, in fixed steps. */
    advance(seconds){
      if(mission?.paused){ dash(); return }
      slow = ease(slow,wantSlow,mission?.phase==='wreck'?1.2:2.6,seconds)
      const dt = seconds*(['drive','wreck'].includes(mission?.phase)?slow:1)
      acc += dt
      while(acc>=1/120){ acc -= 1/120; step(1/120) }
      // Let go of the camera and it returns behind the car.
      if(!page.dragging()&&car.speed>3){ this.angle = ease(this.angle,0,2.2,seconds); this.horizon = ease(this.horizon,.44,2.2,seconds) }
      animate(dt,seconds)
    },
    frame(at){
      if(!ready) return
      const ms = last?at-last:16
      // A picture that stands still needs less power.
      if((mission?.paused||['card','over'].includes(mission?.phase))&&ms<32) return
      last = at
      if(ms<200) judge(ms)
      this.advance(Math.min(.05,ms/1000))
      const phase = mission?.phase, quiet = mission?.paused||phase==='over'
      sound.music(quiet?0:phase==='finale'?3:stars||mission?.ttl<20?2:1)
      sound.ride({speed:car.speed,throttle:Math.max(0,car.throttle),boost:car.boost,skid:car.air?0:clamp((Math.abs(car.slip)-3.5)/9,0,1),siren,active:!quiet&&!car.dead&&phase!=='intro'&&phase!=='card'})
      render()
    },
    render,
    draw(){},
    // Sound button and full screen belong to the page.
    get soundOn(){return sound.on},
    toggleSound(){ sound.toggle() },
    enter(){ sound.wake(); last = 0; quality = Math.min(quality,2); lame = 0 }
  }
  window.addEventListener('blur',()=>{ if(document.body.classList.contains('drive')) pause() })
  document.addEventListener('visibilitychange',()=>{ if(document.hidden&&document.body.classList.contains('drive')) pause() })
  surface.addEventListener('webglcontextlost',e=>{ e.preventDefault(); page.cityLost() })
  return game
}
