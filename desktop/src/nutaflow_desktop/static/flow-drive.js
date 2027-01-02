// Firewall City: the rules of NutaFlow as a drive through a city at night. The car is the packet.
// Whoever dawdles gets hunted: flow-threats.js has the attackers.
// Every order leads to a firewall with three gates on three levels. Each gate stands for a port, and only the allowed one opens.
// flow-explorer.html loads this file when somebody presses the button for it.
import * as T from './three.min.js'
import { buildQuestions } from './flow-game.js'
import { createGuide } from './flow-guide.js'
import { createDriveSound } from './flow-drive-sound.js'
import { createCity, seeded, join, cuboid, TONE } from './flow-city.js'
import { SPAN, LANES, LIFT } from './flow-map.js'
import { createGarage, createCockpit, newCar, drive, MODELS, TOP } from './flow-car.js'
import { createThreats, KINDS, PULSE } from './flow-threats.js'
import { createShow } from './flow-show.js'
import { createPace, smoothing, thrifty } from './flow-quality.js'
import { createNeon } from './flow-neon.js'
import { createLife } from './flow-life.js'
import { SHIFTS, createProgress, createChooser, starsOf, starRow } from './flow-levels.js'

const SHIELDS = 5   // five times DENY and the car is scrap
const TOW = 3, WON = 25, HINT = 5, CAUGHT = 12, STUNG = 4
const QUIET = 85, SIGHT = 150   // metres in front of a firewall: nobody attacks, the ports appear large
const SLOW = 18   // below this speed (65 km/h) the attackers take notice
const WAGONS = [['viper','#ff6a0c','#39e6ff','Viper'],['bruiser','#4a1013','#ff5a3c','Bruiser'],['courier','#1d2b24','#6affc0','Courier']]
const FLOW = 6, MOST = 8   // seconds until a chain of tricks ends, its highest factor
const AMBER = '#ffb03a', RED = '#ff4d3d', GREEN = '#4ee08a', TEAL = '#39d8ff'
const COUNT = {sedan:36,van:12,patrol:4}, USUALLY = 25   // the most cars there can be, and how many are on their way on a usual night
const PAINTS = ['#d79a16','#d79a16','#2b3038','#5a6068','#3b1518','#16283a','#8b8f92','#1d1f23','#243528']
const USUAL = {'TCP 22':'SSH','TCP 25':'SMTP','UDP 53':'DNS','TCP 80':'HTTP','UDP 123':'NTP','UDP 161':'SNMP','TCP 389':'LDAP','TCP 443':'HTTPS',
  'UDP 514':'Syslog','TCP 636':'LDAPS','TCP 2049':'NFS','TCP 3260':'iSCSI','TCP 3389':'RDP','TCP 8443':'HTTPS','TCP 9440':'Prism'}
const TALK = {
  daemon:['Keine Panik, der Drache da oben ist nur der Daemon. Der läuft hier immer im Hintergrund.','Do not panic, that dragon up there is just the daemon. It always runs in the background.'],
  chase:['Das IDS hält dich für einen Portscan! Häng die Streife ab, dann beruhigt es sich.','The IDS takes you for a port scan! Lose the patrol and it will calm down.'],
  wrong:['Die Firewall hat dich gemeldet. Streife ist unterwegs, gib Gas!','The firewall has reported you. A patrol is on its way, step on it!'],
  clear:['Streife abgehängt. Im Log steht nur noch Rauschen.','You lost the patrol. The log shows nothing but noise.'],
  caught:['Quarantäne! Ich hab dich rausgeredet, das hat aber Zeit gekostet.','Quarantine! I talked you out of it, but it took some time.'],
  last:['Letzter Auftrag. Bring das Ding nach Hause!','Last order. Bring it home!'],
  time:['Die TTL wird knapp. Umschalt gibt Nitro!','The TTL is running low. Shift gives you nitro!'],
  slow:['Zu langsam! Wer trödelt, ist ein leichtes Ziel.','Too slow! Whoever dawdles is an easy target.'],
  boss:['Zero-Day zerlegt! Sofort als Patch ausrollen, bevor das jemand nachbaut.','Zero-day taken apart! Roll it out as a patch before somebody copies it.'],
  gate:['Für deine Verfolger gibt es keine Regel. Die Firewall hat sie draußen gelassen.','There is no rule for your pursuers. The firewall kept them out.'],
  patch:['Patch eingespielt, die Beule ist raus. Ohne Updates fährt hier keiner lange.','Patch installed, the dent is gone. Nobody drives here for long without updates.'],
  scrap:['Noch ein DENY, und der Wagen ist Schrott! Such dir einen grünen Patch.','One more DENY and the car is scrap! Find yourself a green patch.'],
  power:['Strom ist da! Das Viertel um die Firewall hängt wieder am Netz.','Power is back! The quarter around the firewall is on the grid again.'],
  done:['Alle Verbindungen stehen. Schau dir an, wie die Stadt leuchtet!','All connections are up. Look at the city shine!'],
  free:['Freie Fahrt! Fahr durch eine Firewall, dann erzähle ich dir, wer dort mit wem spricht.','Free ride! Drive through a firewall and I will tell you who talks to whom there.']
}

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const ease = (from,to,rate,dt) => to+(from-to)*Math.exp(-rate*dt)
const mix = (a,b,q) => a+(b-a)*q
const bend = a => Math.atan2(Math.sin(a),Math.cos(a))
const shuffle = list => { for(let i=list.length-1;i>0;i--){ const j = Math.floor(Math.random()*(i+1)); [list[i],list[j]] = [list[j],list[i]] } return list }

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
  const heaven = new T.HemisphereLight('#8fa6d0','#2a1d12',.8)
  scene.add(heaven,moon,moon.target,lamp,lamp.target)
  // What the paint of the cars mirrors: two rows of lanterns, shop windows and a cold sky
  const mirrored = {}
  function reflections(warm){
    if(mirrored[warm]) return mirrored[warm]
    const room = new T.Scene(), box = new T.BoxGeometry(1,1,1)
    const add = (x,y,z,w,h,d,color,power,side) => {
      const mesh = new T.Mesh(box,new T.MeshBasicMaterial({color:new T.Color(color).multiplyScalar(power),...side!=null&&{side}}))
      mesh.position.set(x,y,z); mesh.scale.set(w,h,d); room.add(mesh)
    }
    if(warm){
      // The evening: a glowing horizon, a violet sky and dark houses on both sides
      add(0,0,0,100,100,100,'#6b6590',1,T.BackSide); add(-30,3,-26,30,12,1,'#ffb26a',7); add(-20,14,-34,60,8,1,'#ff9c84',2.2); add(0,-6,0,80,.5,80,'#3a2c28',1)
      for(const s of [-1,1]) for(let i=-3;i<=3;i++) add(s*24,2,i*13,1,12+(i*i*7)%9,9,'#2a2430',1)
    }else{
    add(0,0,0,100,100,100,'#141a33',1,T.BackSide); add(0,-6,0,80,.5,80,'#14121c',1)
    // White lamps above, lit shop windows and coloured signs on both sides
    for(let i=-3;i<=3;i++) for(const s of [-1,1]) add(s*8,8,i*8,3,.3,1,'#e6f0ff',16)
    add(-24,20,-34,26,7,1,'#8ea4ff',2.6); add(24,18,30,20,6,1,'#b08cff',2)
    for(const s of [-1,1]) for(let i=-3;i<=3;i++){ add(s*20,1.6,i*9,1,2.6,6.5,i%2?'#ffe2b8':'#cfeaff',2.1); add(s*19,5.2,i*9+2,1,1,5,['#ff3d8e','#2fe6dc','#ffc22e'][(i+3+(s>0))%3],5); add(s*18,11,i*9,.6,6,1.4,['#ffd02a','#ff4d5e','#39d8ff','#b06cff'][(i+5-(s>0))%4],4) }
    }
    const maker = new T.PMREMGenerator(renderer)
    mirrored[warm] = maker.fromScene(room,.02).texture
    maker.dispose()
    room.traverse(node=>node.material?.dispose())
    box.dispose()
    return mirrored[warm]
  }
  const city = createCity(scene), {lights,map:roads,gates} = city
  const garage = createGarage(scene), show = createShow({scene,city}), life = createLife({scene,city,garage}), neon = createNeon({scene,city})
  const cockpit = createCockpit(scene), wagons = WAGONS.map(([model,color,accent,name])=>Object.assign(garage.build(model,color,accent),{title:name}))
  const fleets = {
    sedan:garage.fleet('sedan',COUNT.sedan),
    van:garage.fleet('van',COUNT.van),
    patrol:garage.fleet('sedan',COUNT.patrol,(dark,lit)=>{
      dark.push([new T.BoxGeometry(1.24,.08,.34),'#101216',0,1.5,.3])
      lit.push([new T.BoxGeometry(.5,.13,.26),{color:'#ff1410',power:2.4},-.33,1.6,.3],[new T.BoxGeometry(.5,.13,.26),{color:'#1c50ff',power:2.8},.33,1.6,.3])
    })
  }
  for(let i=0;i<COUNT.patrol;i++) fleets.patrol.color(i,i%2?'#e6e8ea':'#10131a')

  /** Puts the city, the light on the cars and the colours of the picture in the mood of a level. */
  let mood = null, daemon = false, shine = 1
  function dress(shift){
    mood = city.dress(shift.mood)
    const {hemi,moon:pale,env,fog} = mood.scene, [low,high,strong] = mood.grade
    heaven.color.set(hemi[0]); heaven.groundColor.set(hemi[1]); heaven.intensity = hemi[2]
    moon.color.set(pale[0]); moon.intensity = pale[1]
    scene.environment = reflections(Boolean(mood.orb)); shine = env
    scene.fog.color.set(fog); scene.fog.near = 50/mood.dense; scene.fog.far = 430/Math.sqrt(mood.dense)
    renderer.toneMappingExposure = mood.exposure
    grade.uniforms.low.value.set(...low); grade.uniforms.high.value.set(...high); grade.uniforms.strong.value = strong
    city.grip = shift.grip
    neon.release(Boolean(mood.daemon))
    crowd(Math.round(USUALLY*shift.traffic))
  }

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
  const shadows = new T.InstancedMesh(new T.PlaneGeometry(2.7,5.9).rotateX(-Math.PI/2),new T.MeshBasicMaterial({map:soft,transparent:true,opacity:.8,depthWrite:false}),COUNT.sedan+COUNT.van+COUNT.patrol+10)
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
    // Some lie on the bridges and in the tunnel.
    const rand = seeded(9440), free = roads.edges.filter(e=>!e.gate)
    for(let i=0;i<cans.count;i++){
      const edge = i<9?free.filter(e=>e.strip.kind==='high')[Math.floor(rand()*1e3)%free.filter(e=>e.strip.kind==='high').length]:free[Math.floor(rand()*free.length)]
      const p = roads.pointAt(edge,edge.long*(.2+rand()*.6)), side = (rand()<.5?-1:1)*p.w*.5
      canAt.push({x:p.x-p.tz*side,y:p.y,z:p.z+p.tx*side,back:0})
    }
  }
  // Patches repair the car. Each lies there once per mission.
  const patches = new T.InstancedMesh(join([[cuboid(1.3,.42,.3)],[cuboid(.42,1.3,.3)]]),new T.MeshBasicMaterial({color:new T.Color(GREEN).multiplyScalar(1.7)}),5), patchAt = []
  {
    const rand = seeded(2027), free = roads.edges.filter(e=>!e.gate&&e.long>60)
    while(patchAt.length<patches.count){
      const edge = free[Math.floor(rand()*free.length)], p = roads.pointAt(edge,edge.long*.5)
      if(patchAt.some(q=>Math.hypot(q.x-p.x,q.z-p.z)<150)) continue
      patchAt.push({x:p.x-p.tz*p.w*.35,y:p.y,z:p.z+p.tx*p.w*.35,taken:false})
    }
  }
  for(const mesh of [shadows,marks,arrows,cans,patches]){ mesh.frustumCulled = false; scene.add(mesh) }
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
  for(let i=0;i<PUFFS;i++) puffs.push({life:0,all:1,x:0,y:-99,z:0,vx:0,vy:0,vz:0,r:0,g:0,b:0,a:0,size:1,grow:0,hot:0,drop:0,floor:.05})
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
    Object.assign(puffs[nextPuff++%PUFFS],{life,all:life,x,y,z,vx,vy,vz,r:tint.r,g:tint.g,b:tint.b,a,size,grow,hot,drop,floor:car.y>-1&&car.y<1?.05:car.y+.05})
  }
  function sparks(x,y,z,color,count,speed){
    for(let i=0;i<count;i++){ const a = Math.random()*6.28, v = speed*(.3+Math.random()); puff(x,y,z,color,{life:.35+Math.random()*.6,size:.16,grow:0,a:3,hot:1,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:Math.random()*v,drop:16}) }
  }
  function explode(x,y,z,k=1){
    sparks(x,y,z,'#ffb347',70*k,13)
    for(let i=0;i<26*k;i++){
      const a = Math.random()*6.28, v = 2+Math.random()*7
      puff(x,y,z,i%3?'#ff7a1c':'#ffd27a',{life:.4+Math.random()*.5,size:1.4*k,grow:5*k,a:1.1*k,hot:1,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:1+Math.random()*4})
      puff(x,y+.5,z,'#1a1817',{life:1.6+Math.random()*1.4,size:1.6,grow:3,a:.6,vx:Math.cos(a)*v*.5,vz:Math.sin(a)*v*.5,vy:1.5+Math.random()*2})
    }
  }
  // Pieces of cars
  const scraps = Array.from({length:48},()=>({life:0,x:0,y:-99,z:0,vx:0,vy:0,vz:0,a:0,b:0,va:0,vb:0,w:1,h:1,d:1})), scrapTint = new T.Color()
  const scrapMesh = new T.InstancedMesh(new T.BoxGeometry(1,1,1),new T.MeshStandardMaterial({roughness:.5,metalness:.5}),scraps.length)
  scrapMesh.frustumCulled = false
  scene.add(scrapMesh)
  let nextScrap = 0
  function scatter(x,y,z,color,count,speed){
    for(let i=0;i<count;i++){
      const k = nextScrap++%scraps.length, a = Math.random()*6.28, v = speed*(.3+Math.random())
      Object.assign(scraps[k],{life:5+Math.random()*3,x,y,z,vx:Math.cos(a)*v,vz:Math.sin(a)*v,vy:2+Math.random()*speed*.8,a:0,b:0,va:Math.random()*16-8,vb:Math.random()*16-8,w:.15+Math.random()*.7,h:.04+Math.random()*.08,d:.15+Math.random()*.5})
      scrapMesh.setColorAt(k,scrapTint.set(i%3?color:'#22262b'))
    }
    scrapMesh.instanceColor.needsUpdate = true
  }
  function moveScraps(dt){
    scraps.forEach((p,i)=>{
      if(p.life>0){
        p.life -= dt
        p.vy -= 18*dt
        p.x += p.vx*dt; p.y += p.vy*dt; p.z += p.vz*dt; p.a += p.va*dt; p.b += p.vb*dt
        const floor = city.heightAt(p.x,p.z,p.y+.4)+.06
        if(p.y<floor){ p.y = floor; p.vy *= -.3; const calm_ = Math.exp(-9*dt); p.vx *= calm_; p.vz *= calm_; p.va *= .6; p.vb = 0; p.a = p.a>.1?p.a*.8:0 }
      }
      place.position.set(p.x,p.y,p.z); place.rotation.set(p.a,p.b,0); place.scale.set(p.w,p.h,p.d).multiplyScalar(p.life>0?Math.min(1,p.life):0); place.updateMatrix()
      scrapMesh.setMatrixAt(i,place.matrix)
    })
    place.rotation.set(0,0,0)
    scrapMesh.instanceMatrix.needsUpdate = true
  }
  // The tail lights draw lines into the night when the car is fast.
  const TRAIL = 30, trail = [], trailShape = new T.BufferGeometry(), trailPlace = new Float32Array(TRAIL*4*3), trailTint = new Float32Array(TRAIL*4*3)
  trailShape.setAttribute('position',new T.BufferAttribute(trailPlace,3))
  trailShape.setAttribute('color',new T.BufferAttribute(trailTint,3))
  {
    const index = []
    for(let i=0;i<TRAIL-1;i++) for(const k of [0,2]){ const a = i*4+k; index.push(a,a+1,a+4,a+1,a+5,a+4) }
    trailShape.setIndex(index)
  }
  const trails = new T.Mesh(trailShape,new T.MeshBasicMaterial({vertexColors:true,transparent:true,depthWrite:false,blending:T.AdditiveBlending,side:T.DoubleSide,fog:false}))
  trails.frustumCulled = false
  scene.add(trails)
  function layTrails(){
    const s = Math.sin(car.h), c = Math.cos(car.h), m = wagons[wagon].m, half = m.l/2, wide = 1.62
    const now = [car.x-s*half,car.y+.72,car.z+c*half,c,s,view.near||car.dead||reduce.matches?0:clamp((car.speed-22)/24,0,1)*(car.boost?1.1:car.braking?.5:.16)]
    if(!trail.length||Math.hypot(now[0]-trail[0][0],now[2]-trail[0][2])>30) trail.length = 0
    if(trail.length<2||Math.hypot(now[0]-trail[1][0],now[2]-trail[1][2])>.95) trail.unshift(now)
    else trail[0] = now
    trail.length = Math.min(trail.length,TRAIL)
    for(let i=0;i<TRAIL;i++){
      const p = trail[Math.min(i,trail.length-1)], q = (1-i/(TRAIL-1))**1.6*p[5]
      for(const [k,side] of [[0,-1],[2,1]]) for(const up of [0,1]){
        const n = (i*4+k+up)*3
        trailPlace[n] = p[0]+p[3]*side*wide/2; trailPlace[n+1] = p[1]+(up?.05:-.05); trailPlace[n+2] = p[2]+p[4]*side*wide/2
        trailTint[n] = q*1.05; trailTint[n+1] = q*(car.boost?.22:.05); trailTint[n+2] = q*(car.boost?.5:.03)
      }
    }
    trailShape.attributes.position.needsUpdate = trailShape.attributes.color.needsUpdate = true
  }
  function movePuffs(dt){
    puffs.forEach((p,i)=>{
      if(p.life>0){
        p.life -= dt
        p.vy -= p.drop*dt
        p.x += p.vx*dt; p.y += p.vy*dt; p.z += p.vz*dt
        if(p.drop&&p.y<p.floor){ p.y = p.floor; p.vy *= -.35 }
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
    steam += dt*60
    while(steam>1){
      steam--
      const edge = roads.edges[Math.floor(Math.random()*roads.edges.length)]
      if(edge.strip.kind!=='ground'||edge.gate) continue
      const p = roads.pointAt(edge,edge.long*(.2+(edge.id*.37)%.6)), x = p.x-p.tz*4, z = p.z+p.tx*4
      if(Math.hypot(x-car.x,z-car.z)>170) continue
      puff(x,.1,z,'#6b5a49',{life:3.6,size:.9,grow:1.3,a:.2,vx:.5+Math.random()*.6,vy:1.5+Math.random(),vz:.3})
    }
  }

  /* The player */

  const car = newCar()
  let wagon = 0, swapped = 0, roll = 0, tumble = 0
    let names = ['','','']   // the ports of the three gates
  const view = {show:0,yaw:0,turn:0,far:7,high:2.15,y:0,fov:62,shake:0,cam:0,get near(){ return this.cam>1 },back:false,orbit:0}
  const keys = new Set()
  let slow = 1, wantSlow = 1
  // Every wrong gate leaves a dent.
  const dents = () => mission?SHIELDS-mission.shields:0
  function choose(k,quiet){
    if(k===wagon&&!quiet) return
    wagon = k
    wagons.forEach((w,i)=>{ w.group.visible = i===k; w.plate(['VIPER','BRUISER','COURIER'][i]) })
    wagons[k].damage(dents())
    lights.glow.value.set(wagons[k].accent)
    if(quiet) return
    swapped = 1
    sound.swap()
    sparks(car.x,car.y+.8,car.z,wagons[k].accent,26,6)
    showWagons()
  }
  function setCar(x,z,h,speed=0,y=0){
    Object.assign(car,newCar(),{x,z,h,y:city.heightAt(x,z,y),vx:Math.sin(h)*speed,vz:-Math.cos(h)*speed,nitro:Math.max(car.nitro,.5),total:false})
    view.yaw = h
    view.turn = 0
    view.high = 2.15
    view.y = car.y
    tumble = roll = 0
    slow = wantSlow = 1
    trail.length = 0
    wheelsBefore.fill(null)
  }

  /* Streets as a net: the navigation, the traffic and the patrols use it */

  // Nobody but the player drives through a firewall.
  const {nodes,edges} = roads, spot = {}
  const other = (e,n) => e.a===n?e.b:e.a
  /** A piece of a street as points [x, y, z, w], from one place along it to another. */
  function slice(edge,from,to){
    const list = [], n = Math.max(1,Math.ceil(Math.abs(to-from)/4))
    for(let i=0;i<=n;i++){ const p = roads.pointAt(edge,mix(from,to,i/n),spot); list.push([p.x,p.y,p.z,p.w]) }
    return list
  }
  // The direction in which a street leaves a junction. Nobody likes to turn around on the spot.
  const leaves = (e,n) => { const p = e.a===n?e.strip.pts[1]:e.strip.pts.at(-2), k = e.a===n?1:-1; return [p.tx*k,p.tz*k] }
  const hairpin = (e,f,n) => { const a = leaves(e,n), b = leaves(f,n); return a[0]*b[0]+a[1]*b[1]>.4?190:0 }
  /** The shortest way along the streets as a list of points. Turning around counts as a detour. */
  function wayTo(o,h,goal){
    const from = roads.locate(o.x,o.z,o.y), to = goal.edge?goal:roads.locate(goal.x,goal.z,goal.y)
    const p = roads.pointAt(from.edge,from.s,spot), ahead = h==null?0:p.tx*Math.sin(h)-p.tz*Math.cos(h)
    // Between the walls of a firewall there is no turning around.
    const back = (from.edge.gate&&Math.abs(from.s-from.edge.gate.s)<44?900:70)*Math.abs(ahead)
    if(from.edge===to.edge&&(to.s-from.s)*ahead>-.1) return slice(from.edge,from.s,to.s)
    const cost = new Float32Array(nodes.length).fill(1e9), before = new Array(nodes.length).fill(null), open = new Set()
    const rate = from.edge.cost/from.edge.long
    const start = (n,s) => { const c = Math.abs(s-from.s)*rate+((s-from.s)*ahead<0?back:0); if(c<cost[n]){ cost[n] = c; open.add(n) } }
    start(from.edge.a,0); start(from.edge.b,from.edge.long)
    while(open.size){
      let best = -1
      for(const n of open) if(best<0||cost[n]<cost[best]) best = n
      open.delete(best)
      for(const e of nodes[best].edges){
        const n = other(e,best), c = cost[best]+e.cost+(e.gate?160:0)+hairpin(before[best]||from.edge,e,best)
        if(c<cost[n]){ cost[n] = c; before[n] = e; open.add(n) }
      }
    }
    const last = cost[to.edge.a]+to.s+hairpin(before[to.edge.a]||from.edge,to.edge,to.edge.a)<cost[to.edge.b]+to.edge.long-to.s+hairpin(before[to.edge.b]||from.edge,to.edge,to.edge.b)?to.edge.a:to.edge.b
    if(from.edge===to.edge&&Math.abs(to.s-from.s)*rate+back<cost[last]) return slice(from.edge,from.s,to.s)
    const way = [slice(to.edge,last===to.edge.a?0:to.edge.long,to.s)]
    let n = last
    for(let e=before[n];e;e=before[n]){
      way.unshift(slice(e,e.b===n?0:e.long,e.b===n?e.long:0))
      n = other(e,n)
    }
    way.unshift(slice(from.edge,from.s,n===from.edge.a?0:from.edge.long))
    return way.flat().filter((p,i,all)=>!i||Math.hypot(p[0]-all[i-1][0],p[2]-all[i-1][2])>.5)
  }

  let route = [], routeAge = 9
  function plotRoute(){
    routeAge = 0
    const goal = target()
    route = goal?wayTo(car,car.h,goal):[]
  }
  /** From which side the player comes to the firewall of the order: 1 or -1. The gates lie the other way round then. */
  function sideOf(gate){
    const [a] = roads.local(gate,car.x,car.z)
    if(roads.locate(car.x,car.z,car.y).edge===gate.edge) return a<0?1:-1
    const p = route.at(-4)||route[0]
    return p&&roads.local(gate,p[0],p[2])[0]>0?-1:1
  }
  function layArrows(time){
    let n = 0, left = 14-(car.speed*time%8), at = route[0]
    const goal = target()
    for(let i=1;i<route.length&&n<ARROWS;i++){
      const p = route[i], long = Math.hypot(p[0]-at[0],p[2]-at[2])
      if(long<.1) continue
      const dx = (p[0]-at[0])/long, dz = (p[2]-at[2])/long
      while(left<long&&n<ARROWS){
        const q = left/long, side = Math.min(4.4,mix(at[3],p[3],q)*.42), x = at[0]+dx*left-dz*side, z = at[2]+dz*left+dx*side
        // Which gate to take is up to the player.
        if(goal&&Math.hypot(x-goal.x,z-goal.z)<44){ i = route.length; break }
        place.position.set(x,mix(at[1],p[1],q)+.16,z)
        place.rotation.set(0,Math.atan2(-dx,-dz),0,'YXZ')
        place.rotation.x = Math.atan2(p[1]-at[1],long)
        place.scale.set(1+n*.05,1,1.3+n*.14)
        place.updateMatrix()
        arrows.setMatrixAt(n++,place.matrix)
        left += 9
      }
      left -= long
      at = p
    }
    place.rotation.set(0,0,0,'XYZ')
    arrows.count = n
    arrows.instanceMatrix.needsUpdate = true
  }

  /* Traffic */

  const others = [], everybody = []
  for(const kind of ['sedan','van']) for(let i=0;i<COUNT[kind];i++){
    fleets[kind].color(i,kind==='van'?['#646b73','#2c3a44','#4c3a2a'][i%3]:PAINTS[i%PAINTS.length])
    everybody.push({kind,i,x:0,z:0,y:0,h:0,v:0,free:false,vx:0,vz:0,spin:0,rest:0,roll:0,wait:0})
  }
  /** How many cars are on their way. The others wait outside the city. */
  function crowd(count){
    others.length = 0
    everybody.forEach((o,k)=>{
      // Every fourth one is a van.
      if((o.kind==='van'?o.i*4+3:o.i+Math.floor(o.i/3))<count){ others.push(o); return }
      fleets[o.kind].put(o.i,0,-99,0,0,0)
      Object.assign(o,{x:0,y:-99,z:0,edge:null,free:false,turning:false})
    })
  }
  const TRIM = 15
  /** A place on a street for somebody who comes from the node `from` and keeps to the right. */
  function lane(edge,from,share,far){
    const forth = edge.a===from, p = roads.pointAt(edge,forth?far:edge.long-far,spot), k = forth?1:-1, side = Math.min(p.w,12)*share
    return [p.x-p.tz*k*side,p.z+p.tx*k*side,p.tx*k,p.tz*k,p.y]
  }
  function nextStreet(o){
    const [edge,from] = o.edge, node = other(edge,from), p = lane(edge,from,o.side,edge.long-TRIM)
    const ways = nodes[node].edges.filter(e=>e!==edge&&!e.gate).map(e=>[e,lane(e,node,o.side,TRIM)]).filter(([,q])=>q[2]*p[2]+q[3]*p[3]>-.55)
    const [next,q] = ways.length?ways[Math.floor(Math.random()*ways.length)]:[edge,lane(edge,node,o.side,TRIM)]
    // A bend that leaves and arrives in the direction of the two streets
    const far = Math.hypot(q[0]-p[0],q[1]-p[1]), k = far*.38
    o.curve = [p,[p[0]+p[2]*k,p[1]+p[3]*k],[q[0]-q[2]*k,q[1]-q[3]*k],q]
    o.long = Math.max(8,far*1.12)
    o.next = [next,node]
    o.at = 0
    o.turning = true
  }
  function settle(o,near,far){
    for(let tries=0;tries<40;tries++){
      const edge = edges[Math.floor(Math.random()*edges.length)], from = Math.random()<.5?edge.a:edge.b
      if(edge.gate||edge.long<45) continue
      const side = Math.random()<.65||edge.strip.w<9?.3:.72, at = TRIM+1+Math.random()*(edge.long-2*TRIM-2), [x,z,dx,dz,y] = lane(edge,from,side,at), away = Math.hypot(x-car.x,z-car.z)
      if(away<near||away>far||others.some(p=>p!==o&&Math.hypot(p.x-x,p.z-z)<11)) continue
      Object.assign(o,{edge:[edge,from],side,at,turning:false,free:false,x,y,z,h:Math.atan2(dx,-dz),v:9,roll:0,spin:0,wait:0,pace:9+Math.random()*4})
      return
    }
  }
  function moveTraffic(dt){
    for(const o of others){
      const away = Math.hypot(o.x-car.x,o.z-car.z)
      if(!o.edge||away>250||o.free&&(o.rest += dt)>6&&away>70){ settle(o,150,245); continue }
      if(o.free){
        o.x += o.vx*dt; o.z += o.vz*dt; o.h += o.spin*dt
        const calm = Math.exp(-1.5*dt)
        o.vx *= calm; o.vz *= calm; o.spin *= calm
        o.y = city.heightAt(o.x,o.z,o.y)
        const p = city.collide(o.x,o.z,o.y,1.3)
        if(p.hit){ o.x = p.x; o.z = p.z; const l = Math.hypot(p.nx,p.nz)||1, into = -(o.vx*p.nx+o.vz*p.nz)/l; if(into>0){ o.vx += p.nx/l*into*1.4; o.vz += p.nz/l*into*1.4 } }
        continue
      }
      // Look ahead and keep the distance.
      const s = Math.sin(o.h), c = Math.cos(o.h)
      let want = o.turning?7:o.pace
      const look = (x,z,y,room) => {
        if(Math.abs(y-o.y)>3) return
        const dx = x-o.x, dz = z-o.z, ahead = dx*s-dz*c, side = Math.abs(dx*c+dz*s)
        if(ahead>0&&ahead<room&&side<2.1) want = Math.min(want,Math.max(0,(ahead-6)*1.3))
      }
      look(car.x,car.z,car.y,16)
      if(o.wait<3) for(const p of others) if(p!==o) look(p.x,p.z,p.y,13)
      o.wait = want<.6?o.wait+dt:Math.max(0,o.wait-dt*.6)
      if(o.wait>5) o.wait = 0
      o.v = ease(o.v,want,want<o.v?5:1.6,dt)
      o.at += o.v*dt
      if(!o.turning){
        const [x,z,dx,dz,y] = lane(...o.edge,o.side,o.at)
        o.x = x; o.y = y; o.z = z; o.h = Math.atan2(dx,-dz)
        if(o.at>o.edge[0].long-TRIM) nextStreet(o)
      }else{
        const q = clamp(o.at/o.long,0,1), r = 1-q, [a,b,c_,d] = o.curve
        const at = k => r*r*r*a[k]+3*q*r*r*b[k]+3*q*q*r*c_[k]+q*q*q*d[k], to = k => r*r*(b[k]-a[k])+2*q*r*(c_[k]-b[k])+q*q*(d[k]-c_[k])
        o.x = at(0); o.z = at(1); o.y = mix(a[4],d[4],q)
        o.h = Math.atan2(to(0),-to(1))
        if(q>=1){ o.edge = o.next; o.at = TRIM; o.turning = false }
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
  /** Puts a car on a junction behind the player, out of a side street. */
  function appear(p,reach=115){
    let best = null, score = 1e9
    for(const n of nodes){
      const dx = n.x-car.x, dz = n.z-car.z, d = Math.hypot(dx,dz), ahead_ = dx*Math.sin(car.h)-dz*Math.cos(car.h)
      if(d<reach*.6||d>reach*2||[...patrols,...threats.list].some(o=>o!==p&&o.on&&Math.hypot(o.x-n.x,o.z-n.z)<9)) continue
      const s = Math.abs(d-reach)+Math.abs(n.y-car.y)*3+(ahead_>0?60:0)+Math.random()*40
      if(s<score){ score = s; best = n }
    }
    if(!best) return false
    Object.assign(p,newCar(),{x:best.x,y:best.y,z:best.z,h:Math.atan2(car.x-best.x,-(car.z-best.z))})
    return true
  }
  /** Puts an attacker on a street close behind the player, where the camera does not look. */
  function sneak(p){
    let best = null, score = 1e9
    for(let i=0;i<160;i++){
      const edge = edges[Math.floor(Math.random()*edges.length)]
      if(edge.gate) continue
      const q = roads.pointAt(edge,edge.long*Math.random(),{}), dx = q.x-car.x, dz = q.z-car.z, d = Math.hypot(dx,dz), front = dx*Math.sin(car.h)-dz*Math.cos(car.h)
      if(d<34||d>120||front>d*.4||[...patrols,...threats.list,...others].some(o=>o!==p&&o.on!==false&&Math.hypot(o.x-q.x,o.z-q.z)<8)) continue
      const s = Math.abs(d-50)+Math.abs(q.y-car.y)*4
      if(s<score){ score = s; best = q }
    }
    if(!best) return appear(p,78)
    const k = best.tx*(car.x-best.x)+best.tz*(car.z-best.z)<0?-1:1, v = Math.max(14,car.speed), side = best.w*.3*k
    Object.assign(p,newCar(),{x:best.x-best.tz*side,y:best.y,z:best.z+best.tx*side,h:Math.atan2(best.tx*k,-best.tz*k),vx:best.tx*k*v,vz:best.tz*k*v})
    return true
  }
  /**
   * Steers a car after the player, or towards the point `aim`. With a gap it keeps its distance, on the side it likes.
   * Without one it wants to stop the player.
   */
  function pursue(p,dt,{top=34,gap=0,side=0,aim=null,wait=false}={}){
    const goal = aim?{x:aim[0],y:aim[1],z:aim[2]}:car, away = Math.hypot(p.x-goal.x,p.z-goal.z), level = Math.abs(p.y-goal.y)<3
    if((p.age += dt)>.45){ p.age = 0; p.way = wayTo(p,null,goal) }
    while(p.way.length>2&&Math.hypot(p.way[1][0]-p.x,p.way[1][2]-p.z)<9+p.speed*.35) p.way.splice(1,1)
    const straight = [goal.x+(aim?0:car.vx*.25+Math.cos(car.h)*side),0,goal.z+(aim?0:car.vz*.25+Math.sin(car.h)*side)]
    const [tx,,tz] = away<26&&level?straight:p.way[1]||[goal.x,0,goal.z]
    const turn = bend(Math.atan2(tx-p.x,-(tz-p.z))-p.h), sharp = Math.abs(turn)
    const input = {steer:clamp(turn*1.9,-1,1),gas:p.speed>16&&sharp>.6?-.6:1,hand:p.speed>12&&sharp>1.1,top}
    if(gap&&level&&away<gap+9) input.gas = Math.min(input.gas,clamp((car.speed+(away-gap)*1.1-p.speed)*.5,p.speed>1?-1:0,1))
    if(p.back>0){ p.back -= dt; input.gas = -1; input.steer *= -1 }
    else if(p.speed<2&&!(gap&&away<gap+9)){ if((p.stuck += dt)>1.1){
      p.stuck = 0; p.back = .9
      // Again and again at the same place: something blocks the way.
      p.tries = Math.hypot(p.x-p.fromX,p.z-p.fromZ)<14?p.tries+1:1
      p.fromX = p.x; p.fromZ = p.z
    } }
    else p.stuck = 0
    if(p.air>0) input.hand = false
    // Next to a car that has stopped the patrol stops too, instead of pushing it along the street.
    if(!aim&&!gap&&away<8&&level&&car.speed<6&&p.back<=0){ input.gas = p.speed>1.5?-1:0; input.hand = true; p.stuck = 0 }
    if(wait) input.gas = p.speed>2?-.7:0
    drive(p,input,city,dt)
  }
  /** The place so many metres ahead on the way to the firewall: [x, y, z, heading]. */
  function ahead(far){
    let at = route[0]
    for(let i=1;i<route.length;i++){
      const p = route[i], long = Math.hypot(p[0]-at[0],p[2]-at[2])
      if(long>=far||i===route.length-1){
        const q = Math.min(1,far/(long||1)), dx = (p[0]-at[0])/(long||1), dz = (p[2]-at[2])/(long||1)
        return [mix(at[0],p[0],q)-dz*2.6,mix(at[1],p[1],q),mix(at[2],p[2],q)+dx*2.6,Math.atan2(dx,-dz)]
      }
      far -= long
      at = p
    }
    return null
  }
  function movePatrols(dt){
    let nearest = null, near = 1e9
    patrols.forEach((p,i)=>{
      const wanted = i<[0,1,2,3][stars]
      const away = Math.hypot(p.x-car.x,p.z-car.z)
      if(!wanted){ if(p.on&&away>90) p.on = false; if(!p.on) return }
      if(wanted&&(!p.on||away>240)){
        if(!appear(p)) return
        Object.assign(p,{on:true,stuck:0,back:0,age:9,tries:0})
      }
      pursue(p,dt,{wait:car.dead||mission?.phase!=='drive'})
      // A patrol that cannot get through starts again from another street.
      if(p.tries>3){ p.tries = 0; if(away>30) appear(p) }
      const level = Math.abs(p.y-car.y)<3
      for(const o of others) bump(p,o,2)
      if(level&&away<near||!nearest){ near = level?away:Math.max(away,30); nearest = p }
    })
    for(let i=0;i<patrols.length;i++) for(let j=i+1;j<patrols.length;j++) if(patrols[i].on&&patrols[j].on) bump(patrols[i],patrols[j])
    const blink = lights.time.value*5%1<.5
    siren = nearest?clamp(1.1-near/130,0,1):0
    lights.siren.value.set(nearest?.x??0,(nearest?.y??0)+1.7,nearest?.z??0,nearest?1:0)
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
      backOnRoad()
      toast(t('Quarantäne','Quarantine'),RED,`TTL −${CAUGHT}`)
      radio(say('caught'))
      sound.lose()
      plotRoute()
    }
  }
  /** Puts the car on the nearest street, in the direction it had. */
  function backOnRoad(){
    const at = roads.locate(car.x,car.z,car.y), {edge} = at, gate = edge.gate
    // Never on top of a firewall
    const s = gate&&Math.abs(at.s-gate.s)<50?gate.s+(at.s<gate.s?-50:50):at.s, p = roads.pointAt(edge,s,spot)
    const k = p.tx*Math.sin(car.h)-p.tz*Math.cos(car.h)<0?-1:1, side = p.w*.3*k
    setCar(p.x-p.tz*side,p.z+p.tx*side,Math.atan2(p.tx*k,-p.tz*k),0,p.y)
  }

  // Whoever is stuck gets a button that puts the car back on the street.
  let held_ = 0
  function rescue(){
    if(mission&&(mission.phase!=='drive'||held_<2)) return
    if(mission){ mission.ttl -= TOW; toast(t('Abgeschleppt','Towed'),AMBER,`TTL −${TOW}`) }
    held_ = 0
    $('driveRescue').hidden = true
    backOnRoad()
    plotRoute()
  }
  function watchHold(dt,gas){
    held_ = car.speed>9?0:Math.max(0,held_+(gas&&car.speed<3?dt:-dt*.12))
    const show_ = held_>2
    if($('driveRescue').hidden===show_) $('driveRescue').hidden = !show_
  }

  /* Attackers. Each stands for a danger in a real network. */

  const near = far => { const goal = target(); return goal&&Math.hypot(goal.x-car.x,goal.z-car.z)<far?goal:null }
  const threats = createThreats({t,scene,garage,city,car,lights,sound,pursue,ahead,puff,sparks,wave:show.wave,
    appear:sneak,
    blast(x,y,z,tone,paint){ explode(x,y,z,.6); sparks(x,y,z,tone,40,14); scatter(x,y,z,paint,9,9); view.shake = Math.max(view.shake,clamp(2-Math.hypot(x-car.x,z-car.z)*.04,.2,1.6)); sound.blast() },
    hurt(kind){
      if(mission?.phase!=='drive') return
      const m = mission, {state} = threats
      if(kind==='flood'){
        // A burst counts once.
        if(state.flooded>1.35) return
        state.flooded = 1.7
        m.ttl -= .5
        car.vx *= .93; car.vz *= .93
        view.shake = Math.max(view.shake,.45)
        sound.bump(.15)
        return
      }
      breakFlow()
      const kick = kind==='ransom'?.55:.65, ttl = kind==='reset'?2:STUNG
      m.ttl -= ttl
      car.vx *= kick; car.vz *= kick
      if(kind==='ransom'){ state.locked = 6; car.vy = 4; car.spin += Math.random()<.5?1.6:-1.6 }
      else if(kind==='zero'){ state.cut = 1.1; state.locked = 3; car.spin += Math.random()<.5?1.4:-1.4 }
      else if(kind==='reset'){ state.cut = 1.3; car.spin += Math.random()<.5?1.2:-1.2 }
      else{ car.nitro = 0; car.spin += Math.random()<.5?2.2:-2.2 }
      scatter(car.x,car.y+.7,car.z,wagons[wagon].color,4,6)
      view.shake = Math.max(view.shake,1.4)
      flash(RED)
      sound.blast()
      const [title,effect] = {zero:[t('Impuls!','Pulse!'),t('Elektronik aus','Electronics down')],ransom:[t('Verschlüsselt!','Encrypted!'),t('Nitro gesperrt','Nitro locked')],reset:['Connection reset',t('Motor aus','Engine off')],
        phish:[t('Köder geschluckt!','You took the bait!'),t('Nitro weg','Nitro gone')]}[kind]
      toast(title,KINDS[kind].tone,`${effect} · TTL −${ttl}`)
    },
    down(kind,how,p){
      if(!mission) return
      const k = KINDS[kind]
      if(kind==='zero'){
        if(how==='lost'){ mission.zero = p.life; mission.raid = 6; return }
        if(how==='gate') return
        mission.zero = 0
        show.wave(p.x,p.y,p.z,'#dfe9ff',46,1.3)
        for(let i=0;i<3;i++) explode(p.x+(Math.random()-.5)*5,p.y+1+i,p.z+(Math.random()-.5)*5,1)
        view.shake = 2.6
        slow = .16; wantSlow = 1
        car.nitro = 1
        mission.bossed = true
        // What was learned from it repairs the car.
        if(mission.shields<SHIELDS){ mission.shields++; wagons[wagon].damage(dents()) }
        banner('PATCHED',GREEN)
        trick(k.points,t(...k.name),AMBER,{drop:'DROP',wall:'REJECT',ram:t('Gerammt','Rammed')}[how])
        radio(say('boss'),7)
        return
      }
      if(how==='lost'){ if(!threats.active) toast(t('Abgeschüttelt','Shaken off'),GREEN,'+50'),add(50); return }
      if(how==='gate') return
      const won = trick(k.points,'')
      car.nitro = Math.min(1,car.nitro+.35)
      toast({drop:'DROP',wall:'REJECT',ram:t('Gerammt','Rammed')}[how],AMBER,`${t(...k.name)} · +${won}`)
      // A moment to enjoy it
      if(mission.phase==='drive'){ slow = .35; wantSlow = 1 }
    },
    // The space in front of the firewall is for reading: nobody shoots there, and the pursuers fall back.
    safe:()=>near(QUIET)
  })
  function raid(){
    // The last order is the worst.
    const m = mission, boss = shift.boss&&m.at===m.orders.length-1&&!m.bossed, kind = boss?'zero':m.plan[m.raids%m.plan.length], k = KINDS[kind]
    if(!threats.call(kind,boss?m.zero:0)) return
    if(boss&&!m.known.has(kind)){ threats.supply(); showArms(); banner('ZERO-DAY','#dfe9ff') }
    m.raids++
    m.risk = 0
    m.raid = 0
    sound.alarm()
    if(!boss) toast(t(...k.name),k.tone,t('Angriff! E feuert, Q baut eine Mauer','Attack! E fires, Q builds a wall'))
    if(!m.known.has(kind)){ m.known.add(kind); radio(t(...k.talk),9) }
  }
  function arm(use){
    if(mission?.phase!=='drive'||mission.paused||car.dead) return
    const result = threats[use]()
    if(result==='none') toast(t('Kein Ziel','No target'),AMBER)
    if(result==='empty') toast(use==='fire'?t('Keine DROP-Regel mehr','No DROP rule left'):t('Keine Steine mehr','No bricks left'),RED,t('Nachschub am nächsten richtigen Tor','More at the next right gate'))
    showArms()
  }

  /* Orders. A wrong port dents the car, and Ziggy explains the rule. */

  let mission = null, talked = null
  const told = new Set()
  const seen = new Set()
  const progress = createProgress('nutaflow_drive_levels')
  let shift = SHIFTS[0]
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
  gates.forEach(g=>Object.assign(g,{open:[0,0,0],wanted:[0,0,0],before:0}))
  // The firewalls that take part, and what each of them protects
  let stops = []
  function layGates(links){
    stops = []
    let last = START()
    for(const link of links){
      const left = gates.filter(g=>!stops.some(s=>s.gate===g))
      if(!left.length) break
      const cost = g => Math.abs(Math.hypot(g.x-last.x,g.z-last.z)-240)+Math.random()*90
      const gate = left.map(g=>[cost(g),g]).sort((a,b)=>a[0]-b[0])[0][1]
      last = gate
      stops.push({gate,link,color:page.colorOf(page.rows()[link.indices[0]])})
    }
    for(const g of gates){
      const stop = stops.find(s=>s.gate===g)
      Object.assign(g,{link:stop?.link||null,color:stop?.color||'#6b7680',before:0})
      g.open.fill(1); g.wanted.fill(1); g.blocked.fill(false)
      g.title.draw(stop?stop.link.b.name:'Firewall',stop?`${stop.link.a.name} → ${stop.link.b.name}`:null,g.color)
      const ports = stop?[...stop.link.ports]:[]
      g.names.forEach((board,k)=>board.draw(ports[k]||'·  ·  ·',null,TONE[k]))
      g.fields.forEach((f,k)=>f.material.uniforms.color.value.set(TONE[k]))
    }
  }
  const START = () => roads.pointAt(roads.edgeOf(...shift.start),22,{})
  function toStart(){ const p = START(); setCar(p.x-p.tz*3.6,p.z+p.tx*3.6,Math.atan2(p.tx,-p.tz)) }
  const target = () => mission&&mission.phase!=='over'&&mission.phase!=='finale'?stops[mission.at].gate:null
  const add = points => { if(mission) mission.score += points; showScore() }
  /** A trick counts more the longer the chain is. Returns what it was worth. */
  function trick(points,name,color=TEAL,more=''){
    const m = mission
    if(m){
      if(m.flowing>0&&m.flow<MOST){ m.flow++; if(m.flow>2) sound.flow(m.flow) }
      m.flowing = FLOW
      m.bestFlow = Math.max(m.bestFlow,m.flow)
      points = Math.round(points*(1+(m.flow-1)*.5)/10)*10
      again($('driveFlow'))
    }
    if(name) toast(name,color,[`+${points}`,more].filter(Boolean).join(' · '))
    add(points)
    return points
  }
  function breakFlow(){ if(mission){ mission.flow = 1; mission.flowing = 0 } }

  /** The questions of a shift: first those of its product, and no way twice as long as there are others. */
  function pickOrders(){
    const all = buildQuestions(page.bundles(),allowedFor,999), fits = q => !shift.product||shift.product.test(rowOf(q.link,q.answer).Product)
    const used = new Set(), out = []
    for(const test of [q=>fits(q)&&!used.has(q.link),fits,q=>!used.has(q.link),()=>true]) for(const q of all){
      if(out.length===shift.orders) return out
      if(!out.includes(q)&&test(q)){ out.push(q); used.add(q.link) }
    }
    return out
  }
  function startMission(key=shift.key){
    shift = SHIFTS.find(s=>s.key===key)||SHIFTS[0]
    const questions = pickOrders()
    if(!questions.length){ toast(t('Für diese Auswahl gibt es keine Ports zum Abfragen.','This selection has no ports to ask for.'),RED); return }
    sound.wake()
    keys.clear()
    chooser.hide()
    document.body.classList.remove('cinema')
    $('driveToast').classList.remove('on')
    dress(shift); pace.renew()
    layGates(questions.map(q=>q.link))
    const orders = questions.slice(0,stops.length).map(q=>({...q,row:rowOf(q.link,q.answer),denied:new Set(),tries:0,solved:false}))
    mission = {shift,phase:told.has(shift.key)?'drive':'intro',clock:0,at:0,orders,ttl:shift.ttl,shields:SHIELDS,score:0,first:0,streak:0,bestStreak:0,elapsed:0,paused:false,warned:false,chase:0,reason:'',
      flow:1,flowing:0,bestFlow:1,zero:0,bossed:false,risk:0,rest:9,raid:0,raids:0,known:new Set(),plan:shift.plan}
    told.add(shift.key)
    city.dark()
    life.tidy()
    dismiss()
    threats.clear()
    threats.reload(true)
    for(const p of patchAt) p.taken = false
    lights.power.value = 0
    car.nitro = 1
    toStart()
    for(const o of others) settle(o,30,240)
    repairLamps()
    document.body.classList.add('mission')
    panel(null)
    radio('')
    showOrder(true)
    part('#driveTitle h2').textContent = t(...shift.name)
    part('#driveTitle p').textContent = t(`Firewall City · Schicht ${SHIFTS.indexOf(shift)+1}`,`Firewall City · Shift ${SHIFTS.indexOf(shift)+1}`)
    $('driveTitle').style.setProperty('--tone',shift.tone)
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
    toast(t('Los!','Go!'),AMBER,t('WASD fahren · Umschalt Nitro · E feuern · Q Mauer','WASD drive · Shift nitro · E fire · Q wall'))
    radio(t(...shift.talk),8)
  }
  function showOrder(fresh){
    const o = mission.orders[mission.at], goal = target()
    // The firewalls of later orders stand open until it is their turn.
    goal.wanted.fill(0)
    goal.open.fill(0)
    names = o.options
    mission.since = mission.elapsed
    names.forEach((name,k)=>goal.names[k].draw(name,null,TONE[k]))
    choose(wagon,true)
    city.shine(goal.x,goal.z)
    plotRoute()
    showWagons()
    showCard()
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
  function arrive(gate,k,way){
    if(gate.wanted[k]||gate.blocked[k]) return
    if(gate!==target()||mission.phase!=='drive') return
    const order = mission.orders[mission.at], port = names[k], right = port===order.answer
    order.tries++
    if(!right){ crash(gate,order,k,way); return }
    gate.wanted[k] = 1
    gate.open[k] = .25
    order.solved = true
    const clean = order.tries===1
    if(clean){ mission.first++; mission.streak++; mission.bestStreak = Math.max(mission.bestStreak,mission.streak) }
    const won = (clean?200:80)+(clean?mission.streak*25:0)
    mission.score += won
    mission.ttl = Math.min(255,mission.ttl+WON)
    slow = .28
    wantSlow = 1
    flash()
    sound.allow()
    sparks(car.x,car.y+1,car.z,GREEN,46,10)
    show.wave(car.x,car.y,car.z,GREEN,34,1.1)
    if(mood.grid) city.relight(gate.x,gate.z)
    if(mission.flowing>0) mission.flowing = FLOW
    if(stars) dismiss()
    const stopped = threats.bounce(gate)
    if(stopped){ mission.score += stopped*50; mission.risk = 0 }
    threats.reload()
    showArms()
    const {service} = meaning(port)
    toast('ALLOW',GREEN,[port,order.row.ServiceText||service].filter(Boolean).join(' · ')+` · +${won}`)
    car.nitro = 1
    if(mission.at===mission.orders.length-1){ finale(); return }
    mission.at++
    showOrder(true)
    mission.rest = 6
    const long = mission.orders.length>4
    if(stopped) radio(say('gate'))
    else if(mission.at===mission.orders.length-1) radio(say('last'))
    else if(mood.grid&&mission.at===1) radio(say('power'))
    // Now and then the intrusion detection gets nervous without a reason. The attackers come on some orders in any case.
    if(mission.at===(long?3:2)) mission.chase = 4
    else if(mission.at!==2||!long) mission.raid = mission.at===mission.orders.length-1?2:3.5
  }
  function crash(gate,order,k,way){
    mission.phase = 'wreck'
    mission.clock = 0
    mission.shields--
    mission.streak = 0
    breakFlow()
    order.denied.add(names[k])
    // This gate stays shut from now on.
    gate.blocked[k] = true
    gate.names[k].draw(names[k],null,RED,true)
    gate.fields[k].material.uniforms.color.value.set(RED)
    gate.fields[k].material.uniforms.hit.value = 1.6
    const s = Math.sin(gate.h), c = Math.cos(gate.h), total = mission.shields<=0, paint = wagons[wagon].color
    threats.clear()
    wagons[wagon].damage(dents())
    if(total){
      const hard = clamp(car.speed,14,34)
      Object.assign(car,{dead:true,total,vx:-s*way*hard*.4+(Math.random()-.5)*5,vz:c*way*hard*.4+(Math.random()-.5)*5,vy:8.5,spin:4.5*(Math.random()<.5?-1:1)})
      explode(car.x,car.y+.8,car.z)
      scatter(car.x,car.y+.8,car.z,paint,30,12)
      slow = .16
      wantSlow = .3
    }else{
      // The car bounces back and stays on its wheels.
      Object.assign(car,{dead:true,total,vx:-s*way*11,vz:c*way*11,vy:2.4,spin:Math.random()<.5?-.55:.55})
      const x = car.x+Math.sin(car.h)*2.2, z = car.z-Math.cos(car.h)*2.2
      sparks(x,car.y+.7,z,'#ffb347',60,12)
      scatter(x,car.y+.7,z,paint,10+dents()*2,8)
      for(let i=0;i<12;i++) puff(x,car.y+.6,z,'#4a4d52',{life:1+Math.random(),size:1,grow:2.4,a:.4,vx:(Math.random()-.5)*6,vz:(Math.random()-.5)*6,vy:1+Math.random()*2})
      slow = .12
      wantSlow = 1
    }
    view.shake = 2.4
    sound.boom()
    flash(RED)
    banner('DENY',RED)
    keys.clear()
    showScore()
    showWagons()
  }
  function explain(){
    const order = mission.orders[mission.at], port = [...order.denied].at(-1), {service,about} = meaning(port)
    if(mission.shields<=0){ finish('dropped'); return }
    mission.phase = 'card'
    const left = mission.shields
    const text = document.createDocumentFragment(), {a,b} = order.link
    line(text,'h2',`DENY · ${port}`)
    line(text,'p',(service?t(`${port} gehört zu ${service}.`,`${port} belongs to ${service}.`)+' ':'')+(about||''))
    line(text,'p',t(`Zwischen ${a.name} und ${b.name} steht dafür keine Regel in der Matrix. Was nicht erlaubt ist, verwirft die Firewall.`,
      `The matrix has no rule for it between ${a.name} and ${b.name}. The firewall drops what is not allowed.`),'drive-rule')
    line(text,'p',guide.hint(order.row).join(' '),'drive-hint')
    line(text,'p',t(`Noch offen: ${names.filter(n=>!order.denied.has(n)).join(' und ')}.`,`Still possible: ${names.filter(n=>!order.denied.has(n)).join(' and ')}.`))
    line(text,'p',left===1?t('Dein Wagen hält noch genau eins aus. Beim nächsten DENY ist er Schrott.','Your car can take one more. The next DENY turns it into scrap.'):
      t(`Dein Wagen hält noch ${left} DENY aus.`,`Your car can take ${left} more DENY.`),'drive-hull')
    panel(text,[[t('Verbeult weiterfahren','Drive on with the dents'),restart]])
  }
  function restart(){
    if(mission?.phase!=='card') return
    // Back to the side the player came from, with room to choose a gate
    const gate = target(), side = roads.local(gate,car.x,car.z)[0]>0?1:-1, [x,z] = roads.beside(gate,side*56,-side*3)
    panel(null)
    mission.phase = 'drive'
    setCar(x,z,gate.h+(side>0?Math.PI:0),8)
    mission.rest = 8
    plotRoute()
    showWagons()
    alarm(1)
    radio(say(mission.shields===1?'scrap':'wrong'))
    plotRoute()
    $('scene').focus({preventScroll:true})
  }
  function finale(){
    threats.clear()
    mission.phase = 'finale'
    mission.clock = 0
    city.shine(10,-20,'#8dffc0')
    if(mood.grid) city.relight(10,-20,900)
    radio(say('done'),7)
    sound.win()
    document.body.classList.add('cinema')
  }
  function finish(reason){
    if(!mission||mission.phase==='over') return
    threats.clear()
    mission.phase = 'over'
    mission.reason = reason
    document.body.classList.remove('cinema')
    dismiss()
    radio('')
    keys.clear()
    const done = reason==='delivered'
    if(done) mission.score += Math.round(mission.ttl)*5+mission.shields*100
    else sound.lose()
    showScore()
    const text = document.createDocumentFragment()
    let rank = '', count = 0
    if(done){
      const share = mission.first/mission.orders.length*60+mission.shields/SHIELDS*20+Math.min(1,mission.ttl/(shift.ttl*.9))*14+(mission.bossed||!shift.boss?6:0)
      rank = share>=94?'S':share>=80?'A':share>=64?'B':share>=45?'C':'D'
      count = starsOf(share/100)
      line(text,'span',rank,'drive-rank').dataset.rank = rank
    }
    line(text,'p',t(`Schicht ${SHIFTS.indexOf(shift)+1} · ${shift.name[0]}`,`Shift ${SHIFTS.indexOf(shift)+1} · ${shift.name[1]}`),'drive-shift')
    const record = progress.note(shift.key,{score:mission.score,stars:count,rank}), top = progress.of(shift.key).score
    line(text,'h2',{delivered:t('Alle Pakete zugestellt','All packets delivered'),dropped:t('Totalschaden, Paket verworfen','Car wrecked, packet dropped'),expired:t('TTL abgelaufen','TTL expired')}[reason])
    if(done) text.append(starRow(count,t(`${count} von 3 Sternen`,`${count} of 3 stars`)))
    line(text,'p',`${mission.score} ${t('Punkte','points')}`+(record?` · ${t('neuer Bestwert','new best')}`:` · ${t('Bestwert','best')} ${top}`),'game-total')
    line(text,'p',t(`${mission.first} von ${mission.orders.length} Ports auf Anhieb · beste Serie ${mission.bestStreak} · ${Math.round(mission.elapsed)} Sekunden`,
      `${mission.first} of ${mission.orders.length} ports at first try · best streak ${mission.bestStreak} · ${Math.round(mission.elapsed)} seconds`)
      +(mission.bestFlow>1?` · Flow ×${1+(mission.bestFlow-1)*.5}`.replace('.',t(',','.')):'')+(mission.bossed?t(' · Zero-Day gestoppt',' · zero-day stopped'):''))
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
    const next = SHIFTS[SHIFTS.indexOf(shift)+1], again_ = [t('Nochmal fahren','Drive again'),()=>startMission()]
    panel(text,[...done&&next?[[t(`Weiter: ${next.name[0]}`,`Next: ${next.name[1]}`),()=>startMission(next.key)],again_]:[again_],[t('Schichten','Shifts'),chooseShift],[t('Frei fahren','Free ride'),()=>leave()]])
  }
  /** The page with the shifts, in front of a flight over the city. */
  function chooseShift(){
    if(mission) leave(true)
    radio('')
    document.body.classList.add('choosing')
    chooser.show('Firewall City',t('Jede Schicht hat ihr eigenes Wetter, ihre eigenen Angreifer und einen Teil der Matrix. Du bist das Paket.','Every shift has its own weather, its own attackers and a part of the matrix. You are the packet.'),
      [[t('Frei fahren','Free ride'),()=>{ view.orbit = 0; radio(say('free'),7) }],[t('Zurück zum Rundgang','Back to the walkthrough'),()=>page.leaveCity()]])
  }
  /** Ends the mission. The city stays open for a free ride. */
  function leave(quiet){
    mission = null
    city.dark()
    dress(shift)
    // Whoever rides freely wants to see something.
    if(mood.grid) city.relight(10,-20,900)
    threats.clear()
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
    names = ['','','']
    car.nitro = 1
    choose(wagon,true)
    toStart()
    for(const o of others) settle(o,30,240)
    repairLamps()
    city.shine(null)
    route = []
    showCard()
    showWagons()
    showScore()
    buttons()
    if(!quiet) radio(say('free'),7)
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
    panel(text,[[t('Weiter','Resume'),()=>pause(false)],[t('Neu starten','Restart'),()=>startMission()],[t('Schichten','Shifts'),chooseShift],[t('Frei fahren','Free ride'),()=>leave()]])
  }
  function crossings(){
    for(const g of gates){
      const [a,c] = roads.local(g,car.x,car.z)
      if(Math.abs(a)<60&&Math.abs(c)<17){
        const way = Math.sign(car.vx*Math.sin(g.h)-car.vz*Math.cos(g.h))||1, k = c<-5.5?0:c>5.5?2:1
        if(mission&&Math.abs(a)<4.4&&a*way<0) arrive(g,k,way)
        if(!mission&&g.link&&g.before*a<0){
          seen.add(pathKey(g.link))
          talked = guide.route(g.link,page.rows()).join(' ')
          toast(`${g.link.a.name} → ${g.link.b.name}`,g.color,[...g.link.ports].slice(0,6).join(' · '))
          radio(talked,10)
          showCard()
        }
        g.before = a
      }else g.before = 0
    }
  }

  /* Lanterns fall when a car hits them. */

  const fallen = []
  const lampMesh = [new T.MeshStandardMaterial({vertexColors:true,roughness:.5,metalness:.6})]
  function repairLamps(){
    for(const f of fallen){
      f.mesh.removeFromParent()
      for(const m of [city.lampPosts,city.lampHeads]) m.setMatrixAt(f.i,f.matrix)
      show.lampOn(f.i)
    }
    fallen.length = 0
    for(const m of [city.lampPosts,city.lampHeads]) m.instanceMatrix.needsUpdate = true
  }
  function hitLamps(){
    if(car.speed<5||Math.abs(car.y)>1) return
    for(let i=0;i<city.posts.length;i++){
      const [x,y,z,turn] = city.posts[i]
      if(y||Math.abs(x-car.x)>3||Math.abs(z-car.z)>3) continue
      const dx = x-car.x, dz = z-car.z, a = dx*Math.sin(car.h)-dz*Math.cos(car.h), c = dx*Math.cos(car.h)+dz*Math.sin(car.h)
      if(Math.abs(a)>2.5||Math.abs(c)>1.2||fallen.some(f=>f.i===i)) continue
      const matrix = new T.Matrix4(), mesh = new T.Mesh(city.lampPost,lampMesh[0])
      city.lampPosts.getMatrixAt(i,matrix)
      place.scale.setScalar(0); place.updateMatrix()
      for(const m of [city.lampPosts,city.lampHeads]){ m.setMatrixAt(i,place.matrix); m.instanceMatrix.needsUpdate = true }
      show.lampOff(i)
      mesh.position.set(x,.1,z); mesh.rotation.order = 'YXZ'; mesh.rotation.y = turn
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

  let drift = 0, airtime = 0, heard = 0, brushed = 0, pressed = 0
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
      const held_ = b(2)>.5?1:b(3)>.5?2:0
      if(held_&&held_!==pressed) arm(held_===1?'fire':'build')
      pressed = held_
    }
    return {steer,gas:nitro&&gas>=0?1:gas,hand,nitro}
  }
  function step(dt){
    const phase = mission?.phase
    if(chooser.open||phase==='intro'||phase==='card'||phase==='over'){ moveTraffic(dt); return }
    const p = car, controls_ = phase==='wreck'||phase==='finale'?{steer:0,gas:0,hand:phase==='finale',nitro:false}:input()
    if(!phase||phase==='drive') watchHold(dt,controls_.gas)
    // Without a hand on the wheel the car follows the street.
    if(!controls_.steer&&p.speed>8&&!p.dead&&p.air===0){
      const at = roads.locate(p.x,p.z,p.y), q = roads.pointAt(at.edge,clamp(at.s+Math.sign(Math.sin(p.h)*roads.pointAt(at.edge,at.s,spot).tx-Math.cos(p.h)*spot.tz)*p.speed*.18,0,at.edge.long),spot)
      let off = bend(Math.atan2(q.tx,-q.tz)-p.h)
      if(Math.abs(off)>Math.PI/2) off = bend(off+Math.PI)
      if(Math.abs(off)<.4) controls_.steer = clamp(off*2.6,-.45,.45)
    }
    const boosted = p.boost
    p.hand = controls_.hand
    if(threats.state.locked) controls_.nitro = false
    if(threats.state.cut){ controls_.nitro = false; controls_.gas = Math.min(0,controls_.gas) }
    if(!p.dead) follow(dt)
    controls_.top = TOP*(1-.02*dents())*(threats.state.flooded?.74:1)*(drafting>.25?1.1:1)
    const hit = drive(p,controls_,city,dt)
    if(!p.dead&&p.air===0&&p.speed>6&&show.boosted(p,dt)){
      // Straight on, but a good deal faster
      const s = Math.sin(p.h), c = Math.cos(p.h), f = Math.max(p.vx*s-p.vz*c+12,58)
      p.vx = s*f; p.vz = -c*f
      view.shake = Math.max(view.shake,.5)
      sound.strip()
      show.wave(p.x,p.y,p.z,TEAL,12,.5)
      trick(20,'Boost')
    }
    if(p.boost&&!boosted) sound.boost()
    p.nitro = clamp(p.nitro+(p.boost?-.27:.05)*dt,0,1)
    if(hit>4&&!p.dead){
      sound.bump(clamp(hit/25,0,1))
      view.shake = Math.max(view.shake,hit*.055)
      if(hit>7){ sparks(p.x+Math.sin(p.h)*1.8,p.y+.6,p.z-Math.cos(p.h)*1.8,'#ffc46a',Math.round(hit),7); drift = 0 }
    }
    const flown = life.knock(p,dt)
    if(flown&&!p.dead){
      sound.bump(.12)
      sparks(p.x+Math.sin(p.h)*2.2,p.y+.4,p.z-Math.cos(p.h)*2.2,'#ffc46a',4,4)
      p.vx *= .99; p.vz *= .99
    }
    moveTraffic(dt)
    for(const o of others){
      const force = bump(p,o)
      if(force>3&&!p.dead){ sound.bump(clamp(force/25,0,1)); view.shake = Math.max(view.shake,force*.05); sparks((p.x+o.x)/2,p.y+.7,(p.z+o.z)/2,'#ffc46a',Math.round(force),6); drift = 0 }
    }
    movePatrols(dt)
    for(const o of patrols) if(o.on){
      const force = bump(p,o)
      if(force>4){ sound.bump(clamp(force/25,0,1)); view.shake = Math.max(view.shake,force*.05); sparks((p.x+o.x)/2,p.y+.7,(p.z+o.z)/2,'#ffc46a',Math.round(force),6) }
    }
    if(!mission||phase==='drive') threats.step(dt,phase==='drive')
    for(const o of threats.list) if(o.on){
      const force = o.k.size?bump(o,p,3):bump(p,o)
      if(force>3){ sound.bump(clamp(force/25,0,1)); view.shake = Math.max(view.shake,force*.05); sparks((p.x+o.x)/2,p.y+.7,(p.z+o.z)/2,'#ffc46a',Math.round(force)+6,7) }
      o.hitAgo = (o.hitAgo||0)+dt
      if(force>8&&o.hitAgo>1){ o.hitAgo = 0; threats.strike(o,'ram') }
      for(const q of others) bump(o,q,2)
      for(const q of threats.list) if(q!==o&&q.on&&q.i>o.i&&q.kind===o.kind) bump(o,q)
    }
    if(!p.dead){ hitLamps(); crossings(); closeCalls(dt) }
    // Drifting and flying fill the nitro.
    if(Math.abs(p.slip)>5&&p.speed>10&&p.air===0){ drift += dt; p.nitro = Math.min(1,p.nitro+dt*.3) }
    else if(drift>0&&p.air===0){
      if(drift>.7&&Math.abs(p.slip)<3){ trick(Math.round(drift*4)*10,'Drift') }
      if(Math.abs(p.slip)<3) drift = 0
    }
    if(p.air>0){ if(!airtime) sound.jump(); airtime += dt }
    else if(airtime){
      if(airtime>.55&&!p.dead){ trick(Math.round(airtime*10)*10,t('Sprung','Jump')); p.nitro = Math.min(1,p.nitro+.3) }
      if(airtime>.3){ view.shake = Math.max(view.shake,.5); sound.bump(.3) }
      airtime = 0
    }
    patchAt.forEach(c=>{
      if(c.taken||phase!=='drive'||!dents()||Math.abs(p.y-c.y)>1.8||Math.hypot(c.x-p.x,c.z-p.z)>3) return
      c.taken = true
      mission.shields++
      wagons[wagon].damage(dents())
      sound.allow()
      sparks(c.x,c.y+1,c.z,GREEN,40,8)
      toast('Patch',GREEN,t('Eine Beule weniger','One dent less'))
      radio(say('patch'))
      showScore()
    })
    canAt.forEach(c=>{
      c.back = Math.max(0,c.back-dt)
      if(!c.back&&Math.abs(p.y-c.y)<1.6&&Math.hypot(c.x-p.x,c.z-p.z)<2.6){ c.back = 25; p.nitro = 1; sound.pick(); sparks(c.x,c.y+1,c.z,TEAL,18,6); add(20) }
    })
    if(p.air===0&&(Math.abs(p.slip)>5||p.hand&&p.speed>9)&&Math.random()<dt*46)
      puff(p.x-Math.sin(p.h)*1.5+(Math.random()-.5)*1.8,p.y+.25,p.z+Math.cos(p.h)*1.5+(Math.random()-.5)*1.8,'#7d8590',{life:.9,size:.7,grow:2.6,a:.2,vx:p.vx*.25,vz:p.vz*.25,vy:.9})
    // The wet street throws up a mist behind the wheels.
    if(p.air===0&&p.speed>15&&p.y>-1&&Math.random()<dt*Math.min(46,p.speed*1.3))
      puff(p.x-Math.sin(p.h)*2+Math.cos(p.h)*(Math.random()<.5?-.85:.85),p.y+.2,p.z+Math.cos(p.h)*2+Math.sin(p.h)*(Math.random()<.5?-.85:.85),'#8ea0b8',{life:.55,size:.45,grow:3.2,a:.085,vx:p.vx*.42,vz:p.vz*.42,vy:1.3})
    if(p.boost) for(const s of [-.4,.4]) if(Math.random()<dt*70)
      puff(p.x-Math.sin(p.h)*2.6+Math.cos(p.h)*s,p.y+.35,p.z+Math.cos(p.h)*2.6+Math.sin(p.h)*s,Math.random()<.5?'#48c8ff':'#8f7bff',{life:.2,size:.75,grow:-1.5,a:1.6,hot:1,vx:p.vx*.86,vz:p.vz*.86})
    // The engine of a battered car smokes, and in the end it burns.
    if(!p.total&&dents()>1&&Math.random()<dt*[0,0,7,14,24][Math.min(4,dents())])
      puff(p.x+Math.sin(p.h)*1.5,p.y+.95,p.z-Math.cos(p.h)*1.5,dents()>2?'#26241f':'#6d7278',{life:1.1,size:.45,grow:1.7,a:.24,vx:p.vx*.45,vz:p.vz*.45,vy:1.7})
    if(!p.total&&dents()>3&&Math.random()<dt*34)
      puff(p.x+Math.sin(p.h)*1.7+(Math.random()-.5)*.7,p.y+.95,p.z-Math.cos(p.h)*1.7+(Math.random()-.5)*.7,Math.random()<.5?'#ff7a1c':'#ffc04a',{life:.3,size:.5,grow:-.6,a:.9,hot:1,vx:p.vx*.8,vz:p.vz*.8,vy:1.6})
    if(p.total&&Math.random()<dt*60) puff(p.x,p.y+.9,p.z,Math.random()<.4?'#ff7a1c':'#191716',{life:1,size:.9,grow:2.4,a:.5,vy:2.2,hot:Math.random()<.3?1:0})
    // A car that crashed turns over in the air.
    if(p.total) tumble += (p.air>0?5.2:0)*dt
    if(phase!=='drive') return
    const m = mission
    m.elapsed += dt
    m.ttl -= dt
    if(m.flowing>0&&(m.flowing -= dt)<=0) breakFlow()
    if(m.chase>0&&(m.chase -= dt)<=0){ alarm(2); radio(say('chase')) }
    // Dawdling draws attention. In front of a firewall everybody may take their time.
    m.rest -= dt
    const busy = stars||threats.active, reading = near(QUIET+35)
    if(!busy&&m.rest<0&&p.speed<SLOW&&!reading){ if(m.risk<.3&&m.risk+dt/6>=.3&&!m.slowed){ m.slowed = true; radio(say('slow')) } m.risk += dt/6 }
    else m.risk = Math.max(0,m.risk-dt/(busy?3:8))
    if(m.raid>0&&!busy) m.raid = Math.max(.001,m.raid-dt)
    if(!busy&&!reading&&(m.risk>=1||m.raid===.001)) raid()
    if(m.ttl<20&&!m.warned){ m.warned = true; radio(say('time')) }
    if(m.ttl>40) m.warned = false
    if(m.ttl<10&&Math.ceil(m.ttl)!==heard){ heard = Math.ceil(m.ttl); sound.tick() }
    if(m.ttl<=0) finish('expired')
  }

  /** Close behind somebody there is less wind. That fills the nitro. */
  let drafting = 0
  function follow(dt){
    const s = Math.sin(car.h), c = Math.cos(car.h)
    const lead = car.speed>17&&car.air===0&&others.some(o=>{
      const dx = o.x-car.x, dz = o.z-car.z, a = dx*s-dz*c
      return !o.free&&a>4&&a<21&&Math.abs(dx*c+dz*s)<1.9&&Math.abs(o.y-car.y)<2&&Math.cos(o.h-car.h)>.86
    })
    const before = drafting
    drafting = lead?drafting+dt:Math.max(0,drafting-dt*2)
    if(drafting>.25) car.nitro = Math.min(1,car.nitro+dt*.34)
    if(before<.7&&drafting>=.7) trick(20,t('Windschatten','Slipstream'))
    if(drafting>1) drafting = lead?1:drafting
  }
  /** Passing somebody closely gives nitro. */
  function closeCalls(dt){
    brushed = Math.max(0,brushed-dt)
    const s = Math.sin(car.h), c = Math.cos(car.h)
    for(const o of others){
      const dx = o.x-car.x, dz = o.z-car.z
      if(o.free||Math.abs(dx)>9||Math.abs(dz)>9||Math.abs(o.y-car.y)>2){ o.near = false; continue }
      const a = dx*s-dz*c, side = Math.abs(dx*c+dz*s)
      if(a>0) o.near = true
      else if(o.near){
        o.near = false
        const pass = car.speed-o.v*Math.cos(o.h-car.h)
        if(side>3.4||car.speed<21||pass<9||brushed) continue
        brushed = .7
        car.nitro = Math.min(1,car.nitro+.16)
        sound.close()
        trick(30,t('Knapp vorbei','Close call'),TEAL,'Nitro')
      }
    }
  }

  /* Pictures */

  const where = new T.Vector3(), gaze = new T.Vector3()
  function film(from,to,fov){
    lens.position.set(...from)
    lens.lookAt(...to)
    view.fov = fov
  }
  /** Behind the page with the shifts the camera circles over the roofs. */
  function hover(dt){
    view.orbit += dt*.035
    const a = view.orbit+2.2, r = 250
    film([10+Math.sin(a)*r,92+Math.sin(view.orbit*2)*14,-20+Math.cos(a)*r],[10,62,-20],50)
    wagons[wagon].group.visible = true
  }
  // The opening: over the roofs, along a wet street, around the car
  const OPENING = 11
  function opening(dt){
    const m = mission, q = m.clock += dt, goal = target()
    const title = $('driveTitle')
    title.dataset.part = q<3.8?1:q<7.4?2:3
    if(q<3.8){
      const k = q/3.8, a = Math.atan2(goal.x,-goal.z)
      film([Math.sin(a+Math.PI+.35-k*.25)*(400-k*70),150-k*22,-Math.cos(a+Math.PI+.35-k*.25)*(400-k*70)],[goal.x*.4,86,goal.z*.4],52)
    }else if(q<7.4){
      const k = (q-3.8)/3.6
      // Over the wet road of the elevated ring, with the towers around
      const edge = edges.find(e=>e.strip.road==='elevated ring'), p = roads.pointAt(edge,8+k*44,{}), a = roads.pointAt(edge,70+k*40,{})
      film([p.x-p.tz*4,p.y+1.3+k*1.6,p.z+p.tx*4],[a.x,a.y+4-k*2,a.z],50)
    }else{
      const k = smooth((q-7.4)/3.4), a = mix(2.5,0,k), r = mix(5.4,7,k)
      film([car.x-Math.sin(a+car.h)*r,mix(.8,2.5,k),car.z+Math.cos(a+car.h)*r],[car.x+Math.sin(car.h)*k*3,mix(.7,1.4,k),car.z-Math.cos(car.h)*k*3],mix(42,62,k))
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
      film([Math.sin(a)*r,130+k*7,Math.cos(a)*r],[10,105+k*3,-20],56)
    }
    if(q>9.5) finish('delivered')
    return q>1.6
  }
  function look(dt,real){
    const p = car, phase = mission?.phase
    cockpit.group.visible = false
    if(chooser.open) return hover(real)
    if(phase==='intro') return opening(real)
    if(phase==='finale'&&ending(real)) return
    const crashed = phase==='wreck'||phase==='card'
    // After the bang the camera shows the damage from the front, next to the card with the rule.
    if(crashed&&!p.total&&mission.clock>1.15){
      view.show = ease(view.show,phase==='card'&&main.clientWidth>900?1:0,3,real)
      view.orbit += real*.05
      const a = p.h+.5+view.orbit*.6, side = p.h+Math.PI/2
      let far = 5.4+view.show*1.3
      for(;far>3.4;far -= .4) if(city.clear(p.x+Math.sin(a)*far,p.z-Math.cos(a)*far,p.y+1.5)) break
      const push = -view.show*2.1
      lens.position.set(p.x+Math.sin(a)*far,Math.max(p.y+1.5,city.heightAt(p.x+Math.sin(a)*far,p.z-Math.cos(a)*far,p.y+1)+.7),p.z-Math.cos(a)*far)
      lens.lookAt(p.x+Math.sin(side)*push,p.y+.62,p.z-Math.cos(side)*push)
      view.fov = 50
      view.shake = 0
      wagons[wagon].group.visible = true
      return
    }
    view.show = 0
    // Seen from the bonnet, the paint must not outshine the street.
    scene.environmentIntensity = shine*(view.cam===2&&!crashed?.4:1)
    if(p.total&&crashed||phase==='over'||mission?.paused) view.orbit += real*.32
    else view.orbit = ease(view.orbit,0,4,real)
    const s = Math.sin(p.h), c = Math.cos(p.h)
    if(view.near&&!crashed&&phase!=='over'){
      const nod = p.pitch*1.4, inside = view.cam===3&&!keys.has('c'), at = (x,y,z) => [p.x+c*x-s*z,p.y+y,p.z+s*x+c*z]
      wagons[wagon].group.visible = !inside
      cockpit.group.visible = inside
      if(inside){
        // From the dashboard back to whoever drives; the city passes behind the windows.
        cockpit.group.position.copy(wagons[wagon].group.position); cockpit.group.rotation.copy(wagons[wagon].group.rotation)
        cockpit.move(p,real)
        const sway = clamp(p.slip*.008-p.spin*.03,-.07,.07)
        lens.position.set(...at(.5+sway,1.09+nod*.05,-.74)); lens.lookAt(...at(-.3+sway*.4,.97,.5))
      }else{
        const a = p.h+game.angle+(keys.has('c')?Math.PI:0), ahead = keys.has('c')?-1.9:.62, high = wagons[wagon].m.sport?1.3:1.72
        lens.position.set(p.x+s*ahead,p.y+high+nod*.4,p.z-c*ahead)
        lens.lookAt(p.x+Math.sin(a)*20,p.y+high-1.1+nod*8+(game.horizon-.44)*20,p.z-Math.cos(a)*20)
      }
    }else{
      wagons[wagon].group.visible = true
      // The camera hangs on a soft arm and looks where the car slides.
      const slide = p.speed>6&&!p.dead?clamp(Math.atan2(p.slip,Math.max(6,p.vx*s-p.vz*c)),-.6,.6):0
      const want = p.dead?view.yaw:p.h+slide*.55
      // A spring without a swing: the camera starts and stops turning softly, whatever the steering does.
      const firm = p.speed>4?7.5:4
      view.turn += (bend(want-view.yaw)*firm*firm-2*firm*view.turn)*dt
      view.yaw = bend(view.yaw+view.turn*dt)
      const a = view.yaw+game.angle+view.orbit+(keys.has('c')&&!crashed?Math.PI:0)
      view.y = ease(view.y,p.y,p.air?3.5:8,dt)
      const tilt = clamp((game.horizon-.44)*4,-.9,2.4)
      let far = (crashed?8.5:(view.cam===1?8.6:5.7)+p.speed*.026)/zoom*(lens.aspect<1?1.9-lens.aspect*.9:1)
      // Never behind a wall
      for(;far>2.2;far -= .5) if(city.clear(p.x-Math.sin(a)*far,p.z+Math.cos(a)*far,p.y+2.4)) break
      // It comes closer at once and moves away again slowly, and it climbs over a kerb instead of jumping.
      far = view.far = ease(view.far,far,far<view.far?12:2.4,real)
      const deck = city.heightAt(p.x-Math.sin(a)*far,p.z+Math.cos(a)*far,view.y+2), high = Math.max((crashed?1.7:view.cam===1?3:1.95)+tilt,deck+.8-view.y)
      view.high = ease(view.high,high,high>view.high?10:4,real)
      lens.position.set(p.x-Math.sin(a)*far,view.y+view.high,p.z+Math.cos(a)*far)
      lens.lookAt(p.x+Math.sin(a)*3.4,view.y+1.25-tilt*.15+(crashed?0:.1),p.z-Math.cos(a)*3.4)
    }
    // It leans into the bend.
    if(!reduce.matches&&!p.dead) lens.rotateZ(roll*.42)
    if(view.shake>.01&&!reduce.matches){
      const time = performance.now()/1000
      lens.position.x += Math.sin(time*43)*Math.min(1.6,view.shake)*.07
      lens.position.y += Math.sin(time*37)*Math.min(1.6,view.shake)*.07
    }
    view.shake = ease(view.shake,0,6,real)
    const fast = reduce.matches?0:clamp((p.speed-12)/50,0,1)
    view.fov = ease(view.fov,crashed?52:(view.cam===3?56:view.near?68:57)+(view.cam===3?0:fast*20+(p.boost?11:0)),p.boost?5.5:3.4,real)
  }
  let zoom = 1
  function animate(dt,real){
    const p = car, time = lights.time.value, still = reduce.matches
    const s = Math.sin(p.h), c = Math.cos(p.h), w = wagons[wagon]
    const f = p.vx*s-p.vz*c
    swapped = Math.max(0,swapped-real*3)
    const lean = clamp(p.spin*p.speed*.0032+p.slip*.012,-.11,.11)
    roll = ease(roll,lean,6,dt)
    w.group.position.set(p.x,p.y+(p.total?Math.abs(Math.sin(tumble/2))*.9:0),p.z)
    w.group.rotation.set(0,0,0)
    w.group.rotation.order = 'YXZ'
    w.group.rotation.y = -p.h
    w.group.rotation.x = p.pitch
    w.group.rotation.z = p.total?tumble:0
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
    lights.beam.value = (p.total?.1:dents()>2&&Math.sin(time*23)*Math.sin(time*7.3)>.55?.25:dents()?.72:1)*mood.beam
    // Lanterns sweep over the paint as the car passes them.
    let by = 40, bx = 0, bz = 0
    for(const [x,y,z] of city.posts){ const dx = x-p.x, dz = z-p.z, d = Math.hypot(dx,dz); if(d<by&&Math.abs(y-p.y)<4){ by = d; bx = dx; bz = dz } }
    if(p.y<-5){ by = Math.abs((p.x+p.z)%9-4.5)*2; bx = 0; bz = 1 }
    lamp.intensity = (.35+2.2/(1+by*by*.012))*Math.max(mood.lamps,lights.grid.value&&lights.cells.value.some(c=>c.z&&Math.hypot(c.x-p.x,c.y-p.z)<c.z)?1:0)
    lamp.target.position.set(p.x,p.y,p.z)
    lamp.position.set(p.x+bx,p.y+8,p.z+bz)
    // A work light for the look at the dents
    if(!p.total&&['wreck','card'].includes(mission?.phase)&&mission.clock>1.15){ lamp.intensity = 4.2; lamp.position.set(lens.position.x+c*3,p.y+4.5,lens.position.z+s*3) }
    moon.target.position.copy(lamp.target.position)
    moon.position.copy(lamp.target.position).addScaledVector(lights.moon.value,30)
    const slope = o => { const s = Math.sin(o.h)*2, c = Math.cos(o.h)*2; return Math.atan2(city.heightAt(o.x+s,o.z-c,o.y+.4)-city.heightAt(o.x-s,o.z+c,o.y+.4),4) }
    let n = 0
    const shade = (x,y,z,h,size=1) => {
      place.position.set(x,y+.03,z); place.rotation.set(0,-h,0); place.scale.setScalar(size); place.updateMatrix()
      shadows.setMatrixAt(n++,place.matrix)
    }
    shade(p.x,city.heightAt(p.x,p.z,p.y+.3),p.z,p.h,clamp(1-(p.air>0?.25:0),.5,1))
    for(const o of others){
      fleets[o.kind].put(o.i,o.x,o.y,o.z,o.h,o.turning||o.free?0:slope(o))
      shade(o.x,o.y,o.z,o.h)
    }
    for(const o of patrols){
      fleets.patrol.put(o.i,o.x,o.on?o.y:-9,o.z,o.h,o.pitch,clamp(o.spin*o.speed*.003,-.08,.08),o.on?1:0)
      shade(o.x,o.on?o.y:-9,o.z,o.h,o.on?1:0)
    }
    for(const o of threats.list) shade(o.x,o.on?o.y:-9,o.z,o.h,o.on?1.05:0)
    threats.animate(real,time)
    for(const fleet of Object.values(fleets)) fleet.done(lens,Math.max(220,city.sight))
    shadows.count = n
    shadows.instanceMatrix.needsUpdate = true
    canAt.forEach((can,i)=>{
      place.position.set(can.x,can.y+1.1+Math.sin(time*2+i)*.15,can.z); place.rotation.set(0,time*2+i,0); place.scale.set(can.back?0:1,can.back?0:1.35,can.back?0:1); place.updateMatrix()
      cans.setMatrixAt(i,place.matrix)
    })
    cans.instanceMatrix.needsUpdate = true
    patchAt.forEach((c,i)=>{
      place.position.set(c.x,c.y+1.3+Math.sin(time*2+i)*.15,c.z); place.rotation.set(0,time*1.6+i,0); place.scale.setScalar(mission&&!c.taken?1:0); place.updateMatrix()
      patches.setMatrixAt(i,place.matrix)
    })
    patches.instanceMatrix.needsUpdate = true
    for(const g of gates) g.fields.forEach((field,k)=>{
      // Only the firewall of the order is closed.
      if(!mission||g!==target()) g.wanted[k] = 1
      if(!mission||g!==target()) g.blocked[k] = false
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
    moveScraps(dt)
    layTrails()
    show.animate(real,lens,p,p.pitch,pace.level,view.near&&!p.dead)
    life.animate(dt,p,pace.level,mood.rain>0||mood.snow>0)
    if((routeAge += real)>.35){ plotRoute(); if(mission?.phase==='drive'&&sideOf(target())!==seenFrom) showWagons() }
    arrows.visible = mission?.phase==='drive'
    if(arrows.visible) layArrows(time)
    look(dt,real)
    // Just before a crash is over the card with the rule appears.
    if(mission?.phase==='wreck'&&(mission.clock += real)>2.5) explain()
    if(Math.abs(lens.fov-view.fov)>.01){ lens.fov = view.fov; lens.updateProjectionMatrix() }
    const flashBefore = lights.flash.value
    city.animate(real,lens,still)
    neon.animate(dt,car)
    if(!daemon&&mission?.phase==='drive'&&radioTime<=0&&neon.flying.on&&Math.hypot(neon.flying.x-car.x,neon.flying.z-car.z)<80){ daemon = true; radio(say('daemon'),6) }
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
    uniforms:{tDiffuse:{value:null},rush:{value:0},time:lights.time,grey:{value:0},low:{value:new T.Vector3(.93,1,1.1)},high:{value:new T.Vector3(1.06,1,.92)},strong:{value:1}},
    vertexShader:'varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position.xy,0.,1.);}',
    fragmentShader:`uniform sampler2D tDiffuse;uniform float rush,time,grey,strong;uniform vec3 low,high;varying vec2 vUv;
      float hash(vec2 p){return fract(sin(dot(p,vec2(12.98,78.2)))*43758.5);}
      void main(){
        vec2 d=vUv-vec2(.5,.52);float r=dot(d,d)*4.;vec3 c;
        if(rush>.01){c=vec3(0.);float o=hash(gl_FragCoord.xy);for(int i=0;i<8;i++)c+=texture2D(tDiffuse,vUv-d*r*rush*.07*(float(i)+o)/8.).rgb;c/=8.;
          // Colours drift apart at the edge.
          c.r=mix(c.r,texture2D(tDiffuse,vUv-d*r*rush*.022).r,.5);c.b=mix(c.b,texture2D(tDiffuse,vUv+d*r*rush*.012).b,.5);}
        else c=texture2D(tDiffuse,vUv).rgb;
        float l=dot(c,vec3(.3,.59,.11));
        c=mix(vec3(l),c,strong);c=mix(c*low,c*high,smoothstep(.02,.5,l));
        c=mix(c,vec3(l)*vec3(1.15,.72,.66),grey);
        c*=1.-.3*smoothstep(.35,2.,r);
        c+=(hash(gl_FragCoord.xy+fract(time)*91.)-.5)*.012;
        gl_FragColor=vec4(max(c,0.),1.);
      }`
  }))
  thrifty(composer)
  composer.addPass(new T.RenderPass(scene,lens))
  composer.addPass(bloom)
  composer.addPass(grade)
  composer.addPass(new T.OutputPass())
  // Pixels per point, bloom, size of the mirror in the street, how far small parts of the houses are drawn
  const LEVELS = [[2,true,.5,360],[1.4,true,.45,260],[1,true,.38,200],[.85,true,.25,150],[.7,false,0,110]]
  const ULTRA = [2,true,.8,760]
  const pace = createPace(renderer,LEVELS.map(([most])=>most),()=>render())
  let sized = ''
  function render(){
    const w = main.clientWidth, h = main.clientHeight
    if(!w||!h) return
    const [,glow,mirror,sight] = pace.ultra?ULTRA:LEVELS[pace.level], ratio = pace.ratio(w,h), key = [w,h,ratio].join()
    if(key!==sized){
      sized = key
      smoothing(composer,pace.level,ratio)
      renderer.setPixelRatio(ratio)
      renderer.setSize(w,h,false)
      composer.setPixelRatio(ratio)
      composer.setSize(w,h)
      lens.aspect = w/h
      lens.updateProjectionMatrix()
      cloud.material.uniforms.high.value = h*ratio
      city.flakes.material.uniforms.high.value = h*ratio
    }
    bloom.enabled = glow
    city.sight = sight
    city.rich = pace.ultra
    city.taps = pace.level<2?5:3
    grade.uniforms.rush.value = reduce.matches?0:ease(grade.uniforms.rush.value,mission&&['intro','finale'].includes(mission.phase)?0:clamp((car.speed-30)/32,0,1)*(car.boost?1.8:.75),.2,1)
    grade.uniforms.grey.value = ease(grade.uniforms.grey.value,['wreck','card'].includes(mission?.phase)?mission.clock>1.15&&!car.total?.12:.8:0,.12,1)
    city.reflect(renderer,lens,[city.rain,city.flakes,...life.hidden,cloud,shadows,marks,arrows,...threats.list.map(p=>p.label),...show.hidden],Math.round(w*ratio*mirror),Math.round(h*ratio*mirror))
    composer.render()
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
      <span class="game-buttons"><button id="driveHint"></button><button id="driveRescue" hidden></button><button id="driveStart"></button><button id="driveLeave"></button></span></div>
    <div id="driveScore"><span id="driveStars" role="img"></span><span><b></b> <i></i></span><div id="driveFlow" hidden><b></b><span></span></div></div>
    <div id="driveMap"><div class="drive-round"><canvas width="320" height="320" aria-hidden="true"></canvas><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="48.4"/><g class="north"><circle cx="50" cy="2" r="5"/><path d="M48 4.2V-.2L52 4.2V-.2"/></g></svg></div><div id="drivePlace"></div><div id="driveTtl"><span id="driveShields" role="img"></span><i>TTL</i><b></b></div><div id="driveClock"><span></span></div></div>
    <div id="driveWagons"></div><div id="driveFar"></div>
    <div id="driveArms"><button data-arm="fire"><kbd>E</kbd><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M27 5c-8 0-14 5-17 11l-5 2 4 1 4 4 1 4 2-5c6-3 11-9 11-17z" fill="currentColor"/></svg><b></b><small>DROP</small></button><button data-arm="build"><kbd>Q</kbd><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 7h12v7H3zM17 7h12v7H17zM3 16h6v7H3zM11 16h10v7H11zM23 16h6v7h-6z" fill="currentColor"/></svg><b></b><small></small></button></div>
    <div id="driveSpeed"><svg viewBox="0 0 200 176" aria-hidden="true"></svg><p><s></s><b></b></p><i>km/h</i><em></em></div>
    <div id="driveState"></div>
    <div id="driveNear" aria-hidden="true"></div>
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
  const controls = () => t('WASD fahren · Leertaste Handbremse · Umschalt Nitro · E DROP-Rakete · Q Mauer nach hinten · 1, 2, 3 Wagen wechseln · C zurückschauen · V Ansicht',
    'WASD drive · Space handbrake · Shift nitro · E DROP rocket · Q wall behind you · 1, 2, 3 change car · C look back · V view')
  // A round speedometer: ticks, the arc of the speed, the arc of the nitro, a needle
  const FULL = 240, dial = (r,q) => { const a = (135+270*q)/180*Math.PI; return [100+Math.cos(a)*r,100+Math.sin(a)*r].map(v=>v.toFixed(1)).join(' ') }
  {
    const arc = (r,name) => `<path class="${name}" pathLength="100" d="M${dial(r,0)}A${r} ${r} 0 1 1 ${dial(r,1)}"/>`
    let ticks = ''
    // Revs in thousands, and a ring of fine bars that fills up
    for(let v=0;v<=8;v++) ticks += `<text x="${dial(64,v/8).split(' ')[0]}" y="${dial(64,v/8).split(' ')[1]}">${v}</text>`
    let bars = ''
    for(let i=0;i<=62;i++) bars += `M${dial(75,i/62)}L${dial(87,i/62)}`
    part('#driveSpeed svg').innerHTML = `<defs><mask id="driveBars"><path d="${bars}" stroke="#fff" stroke-width="2.6"/></mask></defs><g mask="url(#driveBars)">`+arc(81,'rim')+arc(81,'redline')+arc(81,'fast')+'</g>'+arc(94,'tank')+arc(94,'nitro')+ticks+`<path class="needle" d="M98.6 27L100 8L101.4 27Z"/>`
  }
  const dialFast = part('#driveSpeed .fast'), dialNitro = part('#driveSpeed .nitro'), needle = part('#driveSpeed .needle')
  for(const button of hud.querySelectorAll('[data-arm]')) button.onclick = () => { arm(button.dataset.arm); $('scene').focus({preventScroll:true}) }
  function showArms(){
    $('driveArms').hidden = !mission
    for(const [use,count,name] of [['fire',threats.ammo.drop,t('DROP-Rakete','DROP rocket')],['build',threats.ammo.wall,t('Mauer','Wall')]]){
      const button = part(`[data-arm=${use}]`)
      button.querySelector('b').textContent = count
      if(use==='build') button.querySelector('small').textContent = t('MAUER','WALL')
      button.classList.toggle('empty',!count)
      button.setAttribute('aria-label',`${name}: ${count}`)
    }
  }
  part('#driveTitle small').textContent = t('Beliebige Taste zum Überspringen','Press any key to skip')
  $('driveStart').onclick = chooseShift
  const chooser = createChooser({host:hud,t,levels:SHIFTS,progress,pictures:'levels',run:key=>startMission(key),closed(){ document.body.classList.remove('choosing'); $('scene').focus({preventScroll:true}) }})
  $('driveLeave').onclick = () => page.leaveCity()
  $('driveRescue').onclick = () => { rescue(); $('scene').focus({preventScroll:true}) }
  $('driveHint').onclick = () => { hint(); $('scene').focus({preventScroll:true}) }
  function buttons(){
    $('driveStart').hidden = Boolean(mission)
    $('driveStart').textContent = t('▶ Schicht wählen','▶ Choose a shift')
    $('driveLeave').hidden = Boolean(mission)
    $('driveRescue').textContent = t('Zurück auf die Straße (0)','Back on the road (0)')+(mission?` · TTL −${TOW}`:'')
    $('driveLeave').textContent = t('Zurück zum Rundgang','Back to the walkthrough')
    $('driveHint').textContent = mission?t(`Tipp (I) · TTL −${HINT}`,`Hint (I) · TTL −${HINT}`):t('Erklären (I)','Explain (I)')
  }
  function showCard(){
    const o = mission?.orders[mission.at]
    part('.drive-count').textContent = o?t(`Auftrag ${mission.at+1} von ${mission.orders.length}`,`Order ${mission.at+1} of ${mission.orders.length}`):t('Freie Fahrt','Free ride')
    part('#driveCard strong').textContent = o?`${o.link.a.name} → ${o.link.b.name}`:'Firewall City'
    part('.drive-ask').textContent = o?t('Durch welches Tor darfst du?','Which gate may you take?'):
      t(`${seen.size} von ${stops.length} Firewalls besucht`,`${seen.size} of ${stops.length} firewalls visited`)
  }
  // During an order the three gates, in the order in which the player sees them. Otherwise the cars.
  let seenFrom = 0, forged = false
  const WAYS = [['M6 26C16 26 20 12 34 8M25 6l10 2-5 9','Rampe','ramp'],['M20 28V6M12 14l8-9 8 9','geradeaus','straight on'],['M6 8c10 0 14 14 28 18M25 28l10-2-5-9','Unterführung','underpass']]
  function showWagons(){
    const o = mission?.orders[mission.at], box = $('driveWagons')
    box.classList.toggle('gates',Boolean(o))
    box.classList.toggle('forged',forged&&Boolean(o))
    if(o){
      seenFrom = sideOf(target())
      const list = [0,1,2]
      if(seenFrom<0) list.reverse()
      box.replaceChildren(...list.map(k=>{
        const card = document.createElement('div'), no = o.denied.has(names[k])
        card.innerHTML = `<svg viewBox="0 0 40 34" aria-hidden="true"><path d="${WAYS[k][0]}" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/></svg>`
        card.style.setProperty('--tone',TONE[k])
        card.classList.toggle('no',no)
        // A man in the middle shows the wrong port. The signs on the gates are always right.
        line(card,'b',forged?names[(k+1)%3]:names[k])
        line(card,'small',no?'DENY':t(WAYS[k][1],WAYS[k][2]))
        return card
      }))
      return
    }
    box.replaceChildren(...wagons.map((w,i)=>{
      const button = document.createElement('button')
      button.innerHTML = shape(w.name)
      button.style.setProperty('--tone',w.accent)
      line(button,'kbd',String(i+1))
      line(button,'b',w.title)
      button.setAttribute('aria-pressed',String(i===wagon))
      button.onclick = () => { pickWagon(i); $('scene').focus({preventScroll:true}) }
      return button
    }))
  }
  function pickWagon(i){
    if(car.dead||mission&&(mission.phase!=='drive'||mission.paused)) return
    choose(i)
  }
  function showScore(){
    showArms()
    const star = $('driveStars')
    star.replaceChildren(...[0,1,2].map(i=>{ const node = document.createElement('i'); node.className = i<stars?'on':''; return node }))
    star.setAttribute('aria-label',t(`Fahndung ${stars} von 3`,`Wanted level ${stars} of 3`))
    star.classList.toggle('hot',stars>0)
    part('#driveScore b').textContent = mission?mission.score:''
    part('#driveScore i').textContent = mission?.streak>1?`×${mission.streak}`:''
    const shields = $('driveShields')
    shields.replaceChildren(...Array.from({length:mission?SHIELDS:0},(_,i)=>{ const node = document.createElement('i'); if(i>=mission.shields) node.className = 'off'; return node }))
    shields.dataset.left = mission?.shields??''
    shields.setAttribute('aria-label',mission?t(`Karosserie ${mission.shields} von ${SHIELDS}`,`Bodywork ${mission.shields} of ${SHIELDS}`):'')
    $('driveTtl').hidden = $('driveClock').hidden = !mission
  }
  function panel(content,actions=[]){
    const box = $('drivePanel')
    box.hidden = !content
    box.classList.toggle('aside',mission?.phase==='card')
    if(!content) return
    box.firstElementChild.replaceChildren(content)
    box.setAttribute('aria-label',box.querySelector('h2').textContent)
    box.lastElementChild.replaceChildren(...actions.map(([name,run])=>{ const button = document.createElement('button'); button.textContent = name; button.onclick = run; return button }))
    box.querySelector('p:last-child button').focus({preventScroll:true})
  }
  $('drivePanel').onkeydown = e => {
    if(e.key==='Escape'&&mission?.paused){ e.preventDefault(); pause(false) }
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
  function banner(text,color){ const node = $('driveBanner'); node.textContent = text; node.style.color = color; node.classList.toggle('long',text.length>5); again(node) }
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
    // Water, land and streets come from the same numbers as the city, bridges lie on top.
    const {SIZE,fields} = roads, g = plan.getContext('2d')
    plan.width = plan.height = SIZE
    const picture = g.createImageData(SIZE,SIZE)
    for(let i=0;i<SIZE*SIZE;i++) picture.data.set(fields.land[i]<0?[9,26,40,255]:fields.road[i]>0?[196,206,226,255]:fields.road[i]>-3?[34,52,66,255]:[20,38,50,255],i*4)
    g.putImageData(picture,0,0)
    g.scale(SIZE/(2*SPAN),SIZE/(2*SPAN)); g.translate(SPAN,SPAN)
    g.lineCap = 'round'
    for(const {strip} of edges){
      if(strip.kind!=='high') continue
      const below = strip.road==='tunnel'
      g.setLineDash(below?[10,12]:[])
      for(const [wide,colour] of below?[[8,'#3f7f97']]:[[19,'#0f1318'],[13,'#e0a860']]){
        g.lineWidth = wide; g.strokeStyle = colour
        g.beginPath(); strip.pts.forEach((p,i)=>i?g.lineTo(p.x,p.z):g.moveTo(p.x,p.z)); g.stroke()
      }
    }
  }
  let shown = '', chips = ''
  const view_ = new T.Vector3()
  /** What is going on, and where the attackers are that the camera does not show. */
  function showDanger(){
    const m = mission, {state} = threats, live = m?.phase==='drive', list = []
    if(live){
      if(state.flooded) list.push(['flood',t('SYN-Flood: Leitung voll','SYN flood: line is full'),state.flooded/1.7])
      if(state.cut) list.push(['reset',threats.list.some(p=>p.on&&p.kind==='zero')?t('Impuls: Elektronik aus','Pulse: electronics down'):t('Connection reset: Motor aus','Connection reset: engine off'),state.cut/1.3])
      const boss = threats.list.find(p=>p.on&&p.charge>0)
      if(boss) list.push(['zero',t('Impuls lädt! Mauer (Q) oder Abstand','Pulse charging! Wall (Q) or distance'),1-boss.charge/PULSE.warn])
      if(state.locked) list.push(['ransom',threats.list.some(p=>p.on&&p.kind==='zero')?t('Nitro gesperrt','Nitro locked'):t('Nitro verschlüsselt','Nitro encrypted'),state.locked/6])
      if(state.forged) list.push(['mitm',t('Anzeige gefälscht! Lies die Schilder','Display forged! Read the signs'),1])
      if(!list.length&&m.risk>.12) list.push(['slow',t('Zu langsam! Angreifer orten dich','Too slow! Attackers are locating you'),m.risk])
    }
    const key = list.map(c=>c[0]).join()
    if(key!==chips){
      chips = key
      $('driveState').replaceChildren(...list.map(([kind,text])=>{ const node = document.createElement('div'); node.style.setProperty('--tone',KINDS[kind]?.tone||AMBER); line(node,'b',text); line(node,'i',''); return node }))
    }
    list.forEach(([,,q],i)=>{ $('driveState').children[i].lastElementChild.style.transform = `scaleX(${clamp(q,0,1).toFixed(2)})` })
    if(Boolean(state.forged)!==forged){ forged = Boolean(state.forged); if(m) showWagons() }
    const box = $('driveNear'), marks_ = []
    if(live) for(const o of [...threats.list.filter(p=>p.on),...threats.shots.filter(p=>p.kind==='lock'||p.kind==='rst')]){
      view_.set(o.x,o.y+1,o.z).applyMatrix4(lens.matrixWorldInverse)
      const wide = Math.tan(lens.fov/360*Math.PI)*lens.aspect*-view_.z
      if(view_.z<0&&Math.abs(view_.x)<wide) continue
      marks_.push([o,view_.z>0?clamp(50+view_.x*2.6,27,73):view_.x<0?10:90,view_.z>0?92:50])
    }
    // Side by side they would cover each other.
    marks_.forEach((m,i)=>{ while(marks_.slice(0,i).some(q=>Math.abs(q[1]-m[1])<16&&Math.abs(q[2]-m[2])<4)) m[2] -= 4.4 })
    while(box.children.length<marks_.length) line(box,'span','')
    ;[...box.children].forEach((node,i)=>{
      const mark = marks_[i]
      node.hidden = !mark
      if(!mark) return
      const [o,x,y] = mark
      node.style.cssText = `left:${x.toFixed(1)}%;top:${y}%;--tone:${(o.kind==='lock'?KINDS.ransom:o.kind==='rst'?KINDS.reset:KINDS[o.kind]).tone}`
      node.classList.toggle('shot',!o.k)
      node.textContent = `${y>66?'▼':x<50?'◀':'▶'} ${o.kind==='lock'?t('Schloss','Lock'):o.kind==='rst'?'RST':t(...o.k.name)} ${Math.round(Math.hypot(o.x-car.x,o.z-car.z))} m`
    })
  }
  let farther = ''
  /** The three ports appear large as soon as an order starts and again on the way to the gates, with the distance. */
  function showPorts(){
    const goal = mission?.phase==='drive'&&target(), long = goal?route.reduce((sum,p,i)=>i?sum+Math.hypot(p[0]-route[i-1][0],p[2]-route[i-1][2]):0,0):0
    const close = goal&&near(SIGHT), large = Boolean(goal&&(close||mission.elapsed-mission.since<7))
    $('driveWagons').classList.toggle('large',large)
    hud.classList.toggle('large',large)
    const text = goal?close?t(`Firewall in ${Math.round(long/10)*10} m: Welches Tor?`,`Firewall in ${Math.round(long/10)*10} m: which gate?`):t(`Noch ${Math.round(long/10)*10} m`,`${Math.round(long/10)*10} m to go`):''
    if(text!==farther){ farther = text; $('driveFar').textContent = text }
  }
  let drawn = false, revs = 0, district = ''
  const GEARS = [9,17,26,36,48]
  const DISTRICTS = {docks:['Hafen','Docks'],centre:['Core','Core'],'old town':['Altstadt','Old town'],neon:['Neon-Viertel','Neon quarter'],north:['Nordstadt','North end']}
  function dash(){
    showDanger()
    showPorts()
    const p = car, m = mission
    const speed = String(Math.round(p.speed*3.6))
    if(speed!==shown){ shown = speed; part('#driveSpeed b').textContent = speed; part('#driveSpeed s').textContent = '000'.slice(speed.length) }
    // The needle shows the revs: they climb within a gear and fall with the next one.
    const gear = GEARS.filter(v=>p.speed>v).length, low = GEARS[gear-1]||0, high = GEARS[gear]||66
    revs = ease(revs,clamp(.14+(p.speed<.5?Math.max(0,p.throttle)*.1:.2+.58*(p.speed-low)/(high-low))+(p.air?.16:0),0,1),.16,1)
    const pace = revs
    dialFast.style.strokeDasharray = `${(pace*100).toFixed(1)} 200`
    dialNitro.style.strokeDasharray = `${(p.nitro*100).toFixed(1)} 200`
    needle.style.transform = `rotate(${(-135+pace*270).toFixed(1)}deg)`
    $('driveSpeed').classList.toggle('locked',Boolean(threats.state.locked))
    part('#driveSpeed em').textContent = p.vx*Math.sin(p.h)-p.vz*Math.cos(p.h)<-.5?'R':p.speed<.5?'N':String(1+gear)
    $('driveSpeed').classList.toggle('boost',p.boost)
    if(m){
      const left = Math.max(0,Math.ceil(m.ttl))
      if(part('#driveTtl b').textContent!==String(left)){
        part('#driveTtl b').textContent = left
        $('driveMap').classList.toggle('low',left<=20)
      }
      const flow = $('driveFlow')
      flow.hidden = m.flow<2
      if(m.flow>1){
        const text = `Flow ×${1+(m.flow-1)*.5}`.replace('.',t(',','.'))
        if(flow.firstElementChild.textContent!==text) flow.firstElementChild.textContent = text
        flow.lastElementChild.style.transform = `scaleX(${clamp(m.flowing/FLOW,0,1).toFixed(2)})`
      }
      part('#driveClock span').style.transform = `scaleX(${clamp(m.ttl/shift.ttl,0,1).toFixed(3)})`
    }
    // The map needs only every other picture.
    if(drawn = !drawn) return
    pen.setTransform(1,0,0,1,0,0)
    pen.fillStyle = '#0c1c2a'
    pen.fillRect(0,0,320,320)
    part('#driveMap .north').style.transform = `rotate(${(-view.yaw*57.2958).toFixed(1)}deg)`
    const name = t(...DISTRICTS[city.quarter(p.x,p.z).name])
    if(name!==district) $('drivePlace').textContent = district = name
    const size = 1.35-Math.min(.45,p.speed*.009)
    pen.translate(160,172)
    pen.scale(size,size)
    pen.rotate(-view.yaw)
    pen.translate(-p.x,-p.z)
    pen.drawImage(plan,-SPAN,-SPAN,2*SPAN,2*SPAN)
    if(route.length>1&&m?.phase==='drive'){
      pen.strokeStyle = AMBER; pen.lineWidth = 9; pen.lineJoin = pen.lineCap = 'round'
      pen.beginPath()
      route.forEach(([x,,z],i)=>i?pen.lineTo(x,z):pen.moveTo(x,z))
      pen.stroke()
    }
    const dot = (x,z,r,color,edge) => {
      pen.beginPath(); pen.arc(x,z,r/size,0,7); pen.fillStyle = color; pen.fill()
      if(edge){ pen.strokeStyle = edge; pen.lineWidth = 3/size; pen.stroke() }
    }
    for(const g of gates) if(!m&&g.link) dot(g.x,g.z,8,g.color,'#0b0d10')
    const goal = target()
    if(goal){
      // At the edge of the map when it is farther away
      const dx = goal.x-p.x, dz = goal.z-p.z, far = Math.hypot(dx,dz), k = Math.min(1,125/size/far)
      dot(p.x+dx*k,p.z+dz*k,12,AMBER,'#0b0d10')
    }
    if(dents()) for(const c of patchAt) if(!c.taken) dot(c.x,c.z,8,GREEN,'#0b0d10')
    for(const o of threats.list) if(o.on) dot(o.x,o.z,9,o.k.tone,'#0b0d10')
    for(const o of patrols) if(o.on) dot(o.x,o.z,9,lights.time.value*5%1<.5?'#ff3a2c':'#3d7bff','#fff')
    pen.translate(p.x,p.z)
    pen.rotate(p.h)
    pen.scale(1/size,1/size)
    pen.beginPath(); pen.moveTo(0,-15); pen.lineTo(11,13); pen.lineTo(0,7); pen.lineTo(-11,13); pen.closePath()
    pen.fillStyle = '#fff'; pen.fill()
    pen.strokeStyle = '#0b0d10'; pen.lineWidth = 2; pen.stroke()
  }

  /* What the page calls. The walkthrough has the same interface. */

  let last = 0, ready = false
  const game = {
    keys,angle:0,horizon:.44,current:null,lift:null,visited:()=>false,
    show,neon,scene,lens,get mission(){return mission},get gates(){return gates},get stars(){return stars},get wagon(){return wagon},
    get info(){return renderer.info},
    car,city,roads,others,get names(){return names},get stops(){return stops},patrols,threats,patches:patchAt,get damage(){return wagons[wagon].worn},raid,arm,arrows,lights,view,startMission,chooseShift,chooser,dress,get shift(){return shift},life,pause,leave,choose:pickWagon,alarm,
    get route(){return route},
    stop(){ keys.clear(); last = 0; sound.quiet() },
    // The rules or the filter have changed.
    prepareRoute(){ page.classic.prepareRoute(); leave(true); ready = true },
    reset:rescue,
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
      else if(k==='e'){ if(!e.repeat) arm('fire') }
      else if(k==='q'){ if(!e.repeat) arm('build') }
      else if(k==='i'){ if(!e.repeat) hint() }
      else if(k==='v'){ if(!e.repeat) this.nextView() }
      else if(k==='n') $('sound').click()
      else if(k==='f') $('full').click()
      else if(k==='-'||k==='+'||k==='=') this.zoom(k==='-'?.85:1.18)
      else if(k==='enter'){ if(!mission&&!e.repeat) chooseShift() }
      else if(k==='0') this.reset()
      else return
      e.preventDefault()
    },
    /** Behind the car, farther away, on the bonnet, or at the driver. */
    nextView(){ view.cam = (view.cam+1)%4; toast([t('Verfolger','Chase'),t('Weit','Wide'),t('Haube','Bonnet'),t('Fahrer','Driver')][view.cam],'#eef1f1') },
    // The jump key of the touch controls
    jump(){ sound.wake(); keys.add('shift'); setTimeout(()=>keys.delete('shift'),1500) },
    move(){},
    /** Moves the world on by a number of seconds, in fixed steps. */
    advance(seconds){
      if(mission?.paused){ dash(); return }
      slow = ease(slow,wantSlow,mission?.phase==='wreck'?1.2:2.6,seconds)
      const dt = seconds*(['drive','wreck'].includes(mission?.phase)?slow:1)
      // Whole steps for every picture. A rest carried over to the next one would move the car unevenly.
      const steps = Math.max(1,Math.round(dt*120))
      if(dt>0) for(let i=0;i<steps;i++) step(dt/steps)
      // Let go of the camera and it returns behind the car.
      if(!page.dragging()&&car.speed>3){ this.angle = ease(this.angle,0,2.2,seconds); this.horizon = ease(this.horizon,.44,2.2,seconds) }
      animate(dt,seconds)
    },
    frame(at){
      if(!ready) return
      const ms = last?at-last:16
      // A picture that stands still needs less power.
      if(pace.early(ms)||(mission?.paused||['card','over'].includes(mission?.phase))&&ms<32) return
      last = at
      pace.judge(ms)
      this.advance(Math.min(.05,ms/1000))
      const phase = mission?.phase, quiet = mission?.paused||phase==='over'
      sound.music(quiet?0:phase==='finale'?3:stars||threats.active||mission?.ttl<20?2:1)
      sound.ride({speed:car.speed,throttle:Math.max(0,car.throttle),boost:car.boost,skid:car.air?0:clamp((Math.abs(car.slip)-3.5)/9,0,1),siren,active:!quiet&&!car.dead&&phase!=='intro'&&phase!=='card'})
      render()
    },
    render,
    draw(){},
    // Sound button and full screen belong to the page.
    get soundOn(){return sound.on},
    toggleSound(){ sound.toggle() },
    enter(){ sound.wake(); last = 0; pace.refresh(); if(!mission) chooseShift() },
    pace
  }
  window.addEventListener('blur',()=>{ if(document.body.classList.contains('drive')) pause() })
  document.addEventListener('visibilitychange',()=>{ if(document.hidden&&document.body.classList.contains('drive')) pause() })
  surface.addEventListener('webglcontextlost',e=>{ e.preventDefault(); page.cityLost() })
  return game
}
