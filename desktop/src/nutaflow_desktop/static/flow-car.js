// The cars of the drive in NutaFlow 3D: their shapes and how they move.
import * as T from './three.min.js'
import { join, cuboid } from './flow-city.js'

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const mix = (a,b,q) => a+(b-a)*q
// A smooth line through points [place, value]
function curve(points){
  return z => {
    if(z<=points[0][0]) return points[0][1]
    for(let i=1;i<points.length;i++) if(z<=points[i][0]) return mix(points[i-1][1],points[i][1],smooth((z-points[i-1][0])/(points[i][0]-points[i-1][0])))
    return points.at(-1)[1]
  }
}

/* Shapes. The front points to -z, the wheels stand on y = 0. */

// width, top line of the body, roof line; l is the length, axles the places of the wheels
export const MODELS = {
  // Low and wide, for the first choice
  viper:{l:4.62,wheel:.37,axles:[-1.4,1.36],track:.9,floor:.15,hump:[.215,.115],sport:true,
    width:[[-2.31,.78],[-2,.95],[-1.35,1.02],[-.3,.9],[.25,.91],[1.25,1.07],[1.95,1.05],[2.31,.97]],
    top:[[-2.31,.44],[-1.95,.54],[-1.3,.64],[-.6,.76],[.4,.84],[1.3,.86],[1.95,.87],[2.31,.84]],
    roof:[[-.98,.7],[-.2,1.1],[.3,1.17],[.9,1.1],[1.9,.88]],cabin:[-.98,1.9],glassy:[-.1,.66],lean:.66,narrow:.8,wing:1.17},
  // A long bonnet and broad shoulders
  bruiser:{l:5,wheel:.4,axles:[-1.55,1.5],track:.87,floor:.22,
    width:[[-2.5,.86],[-2.2,.96],[-1.5,1],[0,.95],[1.4,1.04],[2.2,1],[2.5,.94]],
    top:[[-2.5,.72],[-2.2,.86],[-1.2,.95],[0,.97],[1.4,1.04],[2.2,1.04],[2.5,.98]],
    roof:[[-.45,.95],[.2,1.38],[.9,1.4],[1.5,1.33],[2.15,1.04]],cabin:[-.45,2.15],glassy:[.18,1.2],lean:.74,scoop:true},
  // An armoured courier
  courier:{l:5.1,wheel:.45,axles:[-1.6,1.55],track:.89,floor:.34,
    width:[[-2.55,.9],[-2.2,1],[-1.6,1.04],[0,1],[1.5,1.04],[2.3,1.01],[2.55,.97]],
    top:[[-2.55,.92],[-2.2,1.08],[-1.1,1.16],[0,1.2],[2.3,1.22],[2.55,1.16]],
    roof:[[-1.05,1.15],[-.45,1.78],[.3,1.86],[2,1.84],[2.45,1.7],[2.52,1.2]],cabin:[-1.05,2.52],glassy:[-.5,2.25],lean:.86,rack:true},
  // Traffic
  sedan:{l:4.7,wheel:.35,axles:[-1.45,1.4],track:.77,floor:.24,
    width:[[-2.35,.78],[-2,.88],[0,.9],[2,.88],[2.35,.8]],
    top:[[-2.35,.68],[-2,.8],[-1,.92],[1.4,.98],[2.1,.96],[2.35,.86]],
    roof:[[-.95,.92],[-.3,1.38],[.5,1.45],[1.1,1.38],[1.75,.97]],cabin:[-.95,1.75],glassy:[-.32,1.12],lean:.76},
  van:{l:5.3,wheel:.38,axles:[-1.75,1.6],track:.83,floor:.28,
    width:[[-2.65,.84],[-2.3,.94],[0,.96],[2.65,.95]],
    top:[[-2.65,.84],[-2.2,1.02],[-1.6,1.15],[2.65,1.18]],
    roof:[[-2,1.05],[-1.3,1.9],[-.8,2.1],[2.4,2.12],[2.63,2.02],[2.65,1.2]],cabin:[-2,2.65],glassy:[-1.35,2.66],lean:.93}
}

// The body as a loft: a ring of points for every place along the car, with arches cut out above the wheels.
function shell(m,steps=56){
  const width = curve(m.width), top = curve(m.top), roof = curve(m.roof), half = m.l/2
  const paint = [], glass = [], dark = []
  const push = (list,a,b,c,d) => list.push(...a,...b,...c,...a,...c,...d)
  const arch = z => Math.max(0,...m.axles.map(a=>{ const r = m.wheel*1.2, d = Math.abs(z-a); return d<r?m.wheel+Math.sqrt(r*r-d*d):0 }))
  const ring = z => {
    const w = width(z), t = top(z), low = Math.max(m.floor,arch(z)), round = smooth((half-Math.abs(z))/.35)
    // Shoulders rise above the wheels.
    const hump = m.hump?m.axles.reduce((sum,a,i)=>sum+m.hump[i]*Math.exp(-(((z-a)/.5)**2)),0):0
    const mid = Math.max(low+.02,mix(m.floor,t,.62)), side = Math.max(low,mix(m.floor,t,.3))
    return [[0,t+.035*round],[w*.5,t+.025*round+hump*.1],[w*.84,t-.015+hump],[w*.96,t-.07+hump*.75],[w,Math.min(t-.075,mid)],[w*.975,Math.min(mid,side)],[w*.955,low]]
      .map(([x,y])=>[x,y,z])
  }
  // More places near the wheels keep the arches round.
  const places = []
  for(let i=0;i<=steps;i++) places.push(-half+m.l*i/steps)
  for(const a of m.axles) for(let i=-7;i<=7;i++) places.push(a+Math.sin(i/7*Math.PI/2)*m.wheel*1.199)
  places.sort((a,b)=>a-b)
  const flip = p => [-p[0],p[1],p[2]]
  for(let i=1;i<places.length;i++){
    if(places[i]-places[i-1]<1e-4) continue
    const a = ring(places[i-1]), b = ring(places[i])
    for(let k=1;k<a.length;k++){ push(paint,a[k-1],b[k-1],b[k],a[k]); push(paint,flip(a[k]),flip(b[k]),flip(b[k-1]),flip(a[k-1])) }
  }
  for(const [z,front] of [[-half,true],[half,false]]){
    const r = ring(z), c = [0,(r[0][1]+m.floor)/2,z]
    const all = [...r,...r.map(flip).reverse()]
    all.forEach((p,i)=>{ const q = all[(i+1)%all.length]; paint.push(...(front?[...c,...p,...q]:[...c,...q,...p])) })
  }
  // The cabin: glass all around, a painted roof between two places
  const [from,to] = m.cabin
  const hoop = z => {
    const base = top(z)-.03, h = Math.max(base+.012,roof(z)), w = width(z)*(m.narrow?mix(.86,m.narrow,smooth((z+.4)/1.6)):.86), q = clamp((h-base)/.45,0,1), wr = w*mix(1,m.lean,q)
    return [[0,h+.03*q,z],[wr*.82,h+.012*q,z],[wr,h-.05*q,z],[w,base,z]]
  }
  const N = 28
  for(let i=1;i<=N;i++){
    const za = mix(from,to,(i-1)/N), zb = mix(from,to,i/N), a = hoop(za), b = hoop(zb), zm = (za+zb)/2
    const solid = zm>m.glassy[0]&&zm<m.glassy[1]
    // Pillars between the windows
    const post = [m.glassy[0],mix(...m.glassy,.55),m.glassy[1]].some(p=>Math.abs(zm-p)<.045)||m.l>5.2&&zm>-.4
    for(let k=1;k<a.length;k++){
      const list = k<3?(solid?paint:glass):(post?paint:glass)
      push(list,a[k-1],b[k-1],b[k],a[k]); push(list,flip(a[k]),flip(b[k]),flip(b[k-1]),flip(a[k-1]))
    }
  }
  push(dark,[-.9*width(0),m.floor+.02,-half+.1],[.9*width(0),m.floor+.02,-half+.1],[.9*width(0),m.floor+.02,half-.1],[-.9*width(0),m.floor+.02,half-.1])
  const build = list => {
    const g = new T.BufferGeometry()
    g.setAttribute('position',new T.BufferAttribute(new Float32Array(list),3))
    g.computeVertexNormals()
    return soften(g)
  }
  return {paint:build(paint),glass:build(glass),dark:build(dark),width,top,roof,half}
}
// Neighbouring faces share their normals unless there is a real edge between them.
function soften(g){
  const p = g.attributes.position.array, n = g.attributes.normal.array, near = new Map()
  const key = i => [p[i],p[i+1],p[i+2]].map(v=>Math.round(v*500)).join()
  for(let i=0;i<p.length;i+=3){ const k = key(i); near.has(k)?near.get(k).push(i):near.set(k,[i]) }
  const out = new Float32Array(n.length)
  for(const list of near.values()) for(const i of list){
    let x = 0, y = 0, z = 0
    for(const j of list) if(n[i]*n[j]+n[i+1]*n[j+1]+n[i+2]*n[j+2]>.6){ x += n[j]; y += n[j+1]; z += n[j+2] }
    const l = Math.hypot(x,y,z)||1
    out[i] = x/l; out[i+1] = y/l; out[i+2] = z/l
  }
  g.attributes.normal.array.set(out)
  return g
}

const WHITE = {color:'#fff4dc',power:4}, RED = {color:'#ff0a06',power:.95}
/** All parts of a model: what is painted, glass, dark trim and light. */
function parts(name,accent){
  const m = MODELS[name], s = shell(m), {half,width,top} = s, w = width(-half), wb = width(half)
  const trim = [[s.dark,'#08090b']], lit = [], nose = [], tail = [], eye = [], hot = accent&&{color:accent,power:2.6}
  const yf = top(-half), yb = top(half)
  const pair = (list,shape,paint,x,...rest) => { list.push([shape,paint,x,...rest],[shape,paint,-x,...rest]) }
  if(m.sport) sporty({m,half,width,top,wb,yb,trim,lit,nose,eye,tail,accent,hot,pair})
  else{
  // Nose
  nose.push([cuboid(w*1.5,yf*.34,.1),'#08090b',0,yf*.44,-half+.01],[cuboid(w*1.95,.05,.32),'#0b0c0f',0,m.floor-.02,-half+.12])
  lit.push([cuboid(w*.42,.055,.12),WHITE,-w*.7,yf*.84,-half+.05,0,.22])
  eye.push([cuboid(w*.42,.055,.12),WHITE,w*.7,yf*.84,-half+.05,0,-.22])
  // Tail
  trim.push([cuboid(wb*1.7,yb*.3,.1),'#08090b',0,m.floor+yb*.16,half-.01],[cuboid(wb*1.8,.2,.06),'#0a0b0d',0,yb*.8,half-.005])
  if(accent) lit.push([cuboid(wb*1.72,.05,.05),RED,0,yb*.84,half+.02])
  pair(lit,cuboid(wb*.4,.13,.05),RED,wb*.68,yb*.8,half+.015)
  for(const x of [-.42,.42]) trim.push([new T.CylinderGeometry(.075,.085,.2,10),'#3a3d42',x*wb,m.floor+.1,half,Math.PI/2])
  }
  // Sills
  pair(trim,cuboid(.1,.13,m.axles[1]-m.axles[0]-m.wheel*2.5),'#0b0c0f',width(0)*.97,m.floor+.05,0)
  if(accent){
    pair(lit,cuboid(.02,.025,m.axles[1]-m.axles[0]-m.wheel*2.7),hot,width(0)*.985,m.floor+.14,0)
    if(!m.sport) pair(trim,cuboid(.2,.12,.16),'#101216',width(m.cabin[0])*1.02,top(m.cabin[0])+.12,m.cabin[0]+.42)
  }
  if(m.wing&&!m.sport){
    tail.push([cuboid(1.86,.045,.4),'#0d0f12',0,m.wing,half-.2])
    pair(tail,cuboid(.05,m.wing-top(half-.25),.2),'#0d0f12',.62,(m.wing+top(half-.25))/2,half-.22)
    pair(tail,cuboid(.04,.2,.44),'#0d0f12',.93,m.wing+.02,half-.2)
  }
  if(m.scoop){ tail.push([cuboid(.62,.13,.8),'#0d0f12',0,top(-1.2)+.07,-1.25]); pair(trim,cuboid(.16,.02,m.l*.36),accent||'#0d0f12',.2,top(-1.7)+.035,-1.6,.03) }
  if(m.rack){
    pair(tail,cuboid(.06,.06,2.1),'#0d0f12',.7,1.95,1)
    lit.push([cuboid(1.1,.07,.1),WHITE,0,1.93,-.2])
    nose.push([cuboid(1.8,.3,.16),'#0d0f12',0,.62,-half-.04])
  }
  // nose, tail and eye are what a damaged car loses
  return {paint:s.paint,glass:s.glass,trim,lit,nose,tail,eye,m}
}
/** The details of the sports car: what makes it look expensive from behind, because that is how one sees it. */
function sporty({m,half,width,top,wb,yb,trim,lit,nose,eye,tail,accent,hot,pair}){
  const black = '#07080a', carbon = '#111318', steel = '#565c66', h = half
  // Front: a deep splitter, two large mouths, lights like a pair of brackets
  nose.push([cuboid(1.86,.035,.42),carbon,0,m.floor-.03,-h+.1],[cuboid(1.5,.17,.1),black,0,.29,-h+.03],[cuboid(.05,.2,.14),carbon,-.34,.29,-h],[cuboid(.05,.2,.14),carbon,.34,.29,-h])
  for(const s of [-1,1]){
    const into = s<0?lit:eye
    into.push([cuboid(.44,.03,.06),WHITE,s*.56,.47,-h+.07,0,-s*.26,s*.05],[cuboid(.03,.13,.06),WHITE,s*.775,.4,-h+.15,0,-s*.26],[cuboid(.3,.025,.05),{color:'#bfe9ff',power:2.2},s*.54,.41,-h+.075,0,-s*.26])
    nose.push([cuboid(.3,.24,.2),black,s*.74,.27,-h+.17,0,-s*.3])
  }
  // Vents in the bonnet
  for(const s of [-1,1]) for(let i=0;i<4;i++) trim.push([cuboid(.3-i*.03,.02,.045),black,s*(.36+i*.012),top(-1.55+i*.13)+.022,-1.55+i*.13,-.1,s*.28])
  // Mirrors on thin arms, blades along the sills, mouths in front of the rear wheels
  pair(trim,cuboid(.17,.1,.13),carbon,.99,.94,-.52); pair(trim,cuboid(.2,.025,.05),carbon,.86,.89,-.5,0,0,.3)
  pair(trim,cuboid(.05,.3,.46),black,.9,.56,.52,0,-.22); pair(trim,cuboid(.13,.04,1.5),carbon,.95,m.floor+.02,-.02); pair(trim,cuboid(.02,.16,.5),carbon,1,m.floor+.1,.62)
  // Roof: an intake, then blinds above the engine with light between them
  trim.push([cuboid(.46,.09,.5),carbon,0,1.19,.38,.06],[cuboid(.36,.055,.03),black,0,1.19,.12])
  for(let i=0;i<5;i++){ const z = .98+i*.19, y = curve(m.roof)(z)+.045; trim.push([cuboid(1.02-i*.05,.028,.13),carbon,0,y,z,.3]) }
  if(accent) for(const s of [-1,1]) lit.push([cuboid(.24,.016,.035),hot,s*.2,curve(m.roof)(1.84)+.066,1.86],[cuboid(.3,.016,.035),hot,s*.24,curve(m.roof)(1.3)+.075,1.27])
  // The tail: one band of light from side to side, made of many small bars
  const y = yb-.13
  trim.push([cuboid(wb*1.93,.25,.07),black,0,y,h-.005],[cuboid(wb*1.96,.03,.15),carbon,0,yb+.035,h-.05])
  lit.push([cuboid(wb*1.86,.022,.04),{color:'#ff1a10',power:1.5},0,y+.085,h+.035])
  for(let i=0;i<9;i++) pair(lit,cuboid(.062,.07,.03),{color:i>5?'#ff2a12':'#ff120a',power:i%3===2?.55:1.25},wb*.9-i*.077,y+.012-(i<3?.01:0),h+.035,0,0,.28)
  pair(lit,cuboid(wb*.42,.018,.03),{color:'#ff1a10',power:1.1},wb*.7,y-.07,h+.035)
  // Below: mesh, a diffuser with fins, four pipes that glow
  trim.push([cuboid(wb*1.8,.2,.08),'#0b0c0f',0,.45,h-.02],[cuboid(wb*1.66,.2,.44),black,0,.23,h-.14,-.34],[cuboid(wb*1.9,.05,.2),carbon,0,.35,h+.01])
  for(let i=-3;i<=3;i++) trim.push([cuboid(.028,.22,.5),carbon,i*.17,.2,h-.08,-.22])
  for(let i=0;i<9;i++) pair(trim,cuboid(.016,.15,.02),steel,.42+i*.052,.455,h+.03,0,0,.2)
  for(const s of [-1,1]) for(const x of [.56,.77]){
    trim.push([new T.CylinderGeometry(.083,.083,.2,16,1,true),steel,s*x,.335,h+.03,Math.PI/2],[new T.TorusGeometry(.083,.014,6,18),'#aab2bd',s*x,.335,h+.13],[new T.CylinderGeometry(.078,.078,.02,14),black,s*x,.335,h+.02,Math.PI/2])
    lit.push([new T.TorusGeometry(.046,.013,5,14),{color:'#ff7a22',power:1.5},s*x,.335,h+.06])
  }
  lit.push([cuboid(.2,.03,.03),{color:'#ff120a',power:1.2},0,.17,h+.13])
  // A wing that hangs from two swan necks
  tail.push([cuboid(1.92,.03,.34),carbon,0,m.wing+.02,h-.2,-.12],[cuboid(1.92,.05,.03),carbon,0,m.wing+.06,h-.03],[cuboid(1.5,.012,.05),black,0,m.wing+.045,h-.12])
  pair(tail,cuboid(.03,.24,.42),carbon,.965,m.wing,h-.2); pair(tail,cuboid(.03,.34,.1),carbon,.5,m.wing-.1,h-.4,.25); pair(tail,cuboid(.03,.03,.26),carbon,.5,m.wing+.07,h-.3)
}
function wheel(r,accent){
  const list = [
    [new T.CylinderGeometry(r,r,.27,28,1),'#0b0b0c',0,0,0,0,0,Math.PI/2],
    [new T.TorusGeometry(r*.93,.035,6,28),'#0d0d0e',.12,0,0,0,Math.PI/2],[new T.TorusGeometry(r*.93,.035,6,28),'#0d0d0e',-.12,0,0,0,Math.PI/2],
    [new T.CylinderGeometry(r*.7,r*.7,.285,24),'#17191d',0,0,0,0,0,Math.PI/2]
  ]
  for(const x of [-.145,.145]){
    list.push([new T.TorusGeometry(r*.68,.018,5,28),accent,x,0,0,0,Math.PI/2],[new T.CylinderGeometry(.05,.05,.03,10),'#9aa2ab',x,0,0,0,0,Math.PI/2])
    for(let i=0;i<5;i++){ const a = i/5*Math.PI*2; list.push([cuboid(.02,r*.62,.055),'#8c949d',x,Math.cos(a)*r*.36,Math.sin(a)*r*.36,a]) }
  }
  return join(list)
}

/* Damage. Every DENY leaves its mark: dents move the points of the body, a shader adds soot, scratches and cracks. */

// From which damage on: [x, y, z] as shares of width, height and half length, reach, push
const DENTS = [
  [1,[.75,.75,-1],1.15,[-.1,-.1,.34]],[1,[.1,1,-.72],.7,[0,.13,0]],
  [2,[-1,.75,-.12],1,[.2,-.03,0]],[2,[-.8,.8,-1],1.1,[.16,.08,.3]],[2,[.95,.8,.82],.7,[-.17,0,-.05]],
  [3,[.25,1.5,.1],.95,[0,-.19,.04]],[3,[.5,1,-.6],.7,[0,.2,.05]],[3,[1,.75,.1],.9,[-.2,0,0]],
  [4,[-.3,1,-.75],.8,[0,.24,.1]],[4,[-.4,1.5,.3],.9,[.05,-.2,0]],[4,[-.9,.9,.95],.9,[.2,-.08,-.1]],[4,[0,.6,-1],1.4,[0,0,.26]]
]
/** Splits every triangle in four, so the metal can bend. */
function finer(g){
  const from = g.attributes.position.array, out = new Float32Array(from.length*4)
  let n = 0
  for(let i=0;i<from.length;i+=9){
    const p = [0,3,6].map(k=>[from[i+k],from[i+k+1],from[i+k+2]]), half = (a,b) => a.map((v,k)=>(v+b[k])/2)
    const ab = half(p[0],p[1]), bc = half(p[1],p[2]), ca = half(p[2],p[0])
    for(const v of [p[0],ab,ca,ab,p[1],bc,ca,bc,p[2],ab,bc,ca]){ out.set(v,n); n += 3 }
  }
  const fine = new T.BufferGeometry()
  fine.setAttribute('position',new T.BufferAttribute(out,3))
  fine.computeVertexNormals()
  return soften(fine)
}
const WEAR = `
  uniform float hurt;varying vec3 vRaw;
  float wHash(vec2 p){p=fract(p*vec2(.1031,.1130));p+=dot(p,p.yx+33.33);return fract((p.x+p.y)*p.x*57.31);}
  float wNoise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return mix(mix(wHash(i),wHash(i+vec2(1,0)),f.x),mix(wHash(i+vec2(0,1)),wHash(i+vec2(1,1)),f.x),f.y);}
`
function wearing(material,hurt,glass,lines=''){
  material.onBeforeCompile = shader => {
    shader.uniforms.hurt = hurt
    shader.vertexShader = 'varying vec3 vRaw;\n'+shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nvRaw=position;')
    shader.fragmentShader = WEAR+shader.fragmentShader
      .replace('#include <color_fragment>',glass?`
        // Cracks run away from two places on the windows.
        float soot=0.;
        for(int k=0;k<2;k++){
          vec2 d=vRaw.xz-(k==0?vec2(.3,-.45):vec2(-.35,.75));float r=length(d),a=atan(d.y,d.x)*2.2+wNoise(d*7.+float(k)*9.)*1.3;
          float ray=smoothstep(.055,.0,abs(fract(a)-.5)*r*1.6),ring=smoothstep(.03,.0,abs(fract(r*4.2+wNoise(d*5.)*.7)-.5)*.24);
          diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.62,.68,.72),max(ray,ring*.7)*smoothstep(.9,.1,r)*step(k==0?.35:.7,hurt)*.75);
        }`:`
        float n=wNoise(vRaw.xz*3.1+vRaw.y*4.)*.6+wNoise(vRaw.xy*9.+vRaw.z*7.)*.4;
        float soot=smoothstep(.98-hurt*.5,1.18-hurt*.42,n+smoothstep(-.6,-2.3,vRaw.z)*.36*hurt);
        float bare=smoothstep(.93-.13*hurt,.96-.1*hurt,wNoise(vec2(vRaw.z*1.7+vRaw.x,vRaw.y*30.+vRaw.x*13.)))*step(.1,hurt)*smoothstep(.35,.6,wNoise(vRaw.zy*2.3+3.));
        ${lines}
        diffuseColor.rgb=mix(mix(diffuseColor.rgb,vec3(.46),bare),vec3(.016,.014,.013),soot*.88);`)
      .replace('#include <roughnessmap_fragment>','#include <roughnessmap_fragment>\nroughnessFactor=mix(roughnessFactor,.92,soot);')
      .replace('#include <lights_physical_fragment>','#include <lights_physical_fragment>\nmaterial.clearcoat*=1.-soot;')
  }
  material.customProgramCacheKey = () => glass?'cracked':'worn'+lines.length
  return material
}

// Joints between the panels and the dark parts of the paint, as a shader that knows the place on the car
const LINE = (d,w=.007) => `smoothstep(${w},${(w*.35).toFixed(4)},abs(${d}))`
const PAINTED = {
  viper:`
    float ax=abs(vRaw.x),up_=step(.62,vRaw.y);
    float cut=max(${LINE('vRaw.z+.62')},${LINE('vRaw.z-.5+(vRaw.y-.5)*.35')})*step(.72,ax)*step(.3,vRaw.y);
    cut=max(cut,${LINE('ax-.6+(vRaw.z+1.)*.1')}*step(vRaw.z,-.92)*step(.5,vRaw.y));
    cut=max(cut,max(${LINE('vRaw.z+2.02')},${LINE('vRaw.z-1.98')})*step(.5,vRaw.y));
    cut=max(cut,${LINE('vRaw.y-.47')}*step(.7,ax)*step(-.62,vRaw.z)*step(vRaw.z,.5)*.7);
    // Carbon below, one broad and one narrow stripe over the whole car
    float dark_=smoothstep(.335,.325,vRaw.y+.05*smoothstep(.4,1.6,abs(vRaw.z)));
    float band_=up_*(smoothstep(.014,.006,abs(vRaw.x-.02)-.15)+smoothstep(.008,.002,abs(vRaw.x-.25)-.018)),weave=.7+.6*step(.5,fract((vRaw.x+vRaw.z)*34.))*step(.5,fract((vRaw.x-vRaw.z)*34.));
    diffuseColor.rgb=mix(diffuseColor.rgb,vec3(.012,.013,.016)*weave,clamp(dark_+band_,0.,1.));
    diffuseColor.rgb*=1.-.9*cut;`,
  other:`
    float ax=abs(vRaw.x);
    float cut=max(${LINE('vRaw.z+.55')},${LINE('vRaw.z-.62')})*step(.72,ax)*step(.34,vRaw.y);
    cut=max(cut,${LINE('ax-.62')}*step(vRaw.z,-.7)*step(.7,vRaw.y));
    diffuseColor.rgb=mix(diffuseColor.rgb*(1.-.85*cut),vec3(.014),smoothstep(.35,.34,vRaw.y)*.9);`
}
export function createGarage(scene){
  const trim = new T.MeshStandardMaterial({vertexColors:true,roughness:.45,metalness:.4})
  const lit = new T.MeshBasicMaterial({vertexColors:true})
  const glass = new T.MeshPhysicalMaterial({color:'#05070a',roughness:.06,metalness:.2,clearcoat:1,clearcoatRoughness:.04})
  const lacquer = color => new T.MeshPhysicalMaterial({color,roughness:.34,metalness:.62,clearcoat:1,clearcoatRoughness:.05,envMapIntensity:1.25})

  /** One of the player's cars, with turning wheels, a plate and dents. */
  function build(name,color,accent){
    const {paint,glass:panes,trim:dark,lit:lamps,nose,tail,eye,m} = parts(name,accent)
    const group = new T.Group(), body = new T.Group(), wheels = [], hurt = {value:0}
    const coat = wearing(lacquer(color),hurt,false,PAINTED[name]||PAINTED.other), pane = wearing(glass.clone(),hurt,true)
    const skin = new T.Mesh(finer(paint),coat), cabin = new T.Mesh(panes,pane), extras = new T.Mesh(join(dark),trim), lights_ = new T.Mesh(join(lamps),lit)
    const bumper = new T.Mesh(join(nose),trim), wing = tail.length?new T.Mesh(join(tail),trim):null, lampRight = new T.Mesh(join(eye),lit)
    body.add(skin,cabin,extras,lights_,bumper,lampRight)
    if(wing) body.add(wing)
    const canvas = document.createElement('canvas')
    canvas.width = 512; canvas.height = 128
    const map = new T.CanvasTexture(canvas)
    map.colorSpace = T.SRGBColorSpace
    map.anisotropy = 8
    const plate = new T.Mesh(new T.PlaneGeometry(m.sport?.56:.8,m.sport?.14:.2),new T.MeshBasicMaterial({map,color:new T.Color(1.15,1.15,1.15)}))
    plate.position.set(0,m.sport?.475:curve(m.top)(m.l/2)*.56,m.l/2+(m.sport?.045:.05))
    // The brake lights shine brighter when they are needed.
    const brake = new T.Mesh(join(m.sport?[[cuboid(curve(m.width)(m.l/2)*1.86,.05,.03),{color:'#ff1a0e',power:3.4},0,curve(m.top)(m.l/2)-.05,m.l/2+.045],[cuboid(.7,.02,.03),{color:'#ff1a0e',power:3},0,m.wing+.09,m.l/2-.01]]:[[cuboid(curve(m.width)(m.l/2)*1.75,.09,.04),{color:'#ff1208',power:1.7},0,curve(m.top)(m.l/2)*.82,m.l/2+.04]]),lit)
    brake.visible = false
    body.add(plate,brake)
    // What bends, with the places of its points in a car that is new
    const bends = [skin,cabin,extras,lights_,bumper,lampRight,brake].map(mesh=>({shape:mesh.geometry,smooth:mesh===skin||mesh===cabin,from:mesh.geometry.attributes.position.array.slice()}))
    const wide = curve(m.width), high = curve(m.top)
    let worn = 0
    /** 0 is a new car, 4 is one that barely holds together. */
    function damage(level){
      level = clamp(level,0,4)
      if(level===worn) return
      worn = level
      hurt.value = level/4
      const dents = DENTS.filter(d=>d[0]<=level).map(([,[x,y,z],reach,push])=>[x*wide(z*m.l/2),y*high(z*m.l/2),z*m.l/2,reach,push])
      for(const {shape,smooth:round,from} of bends){
        const to = shape.attributes.position.array
        for(let i=0;i<from.length;i+=3){
          let x = from[i], y = from[i+1], z = from[i+2]
          const rough = .72+.5*Math.sin(x*6.1+z*4.3)*Math.cos(y*7.7+x*3.1)+.28*Math.sin(z*11.3-y*9.1)
          for(const [cx,cy,cz,reach,push] of dents){
            const q = 1-Math.hypot(from[i]-cx,from[i+1]-cy,from[i+2]-cz)/reach
            if(q<=0) continue
            const k = q*q*(3-2*q)*rough
            x += push[0]*k; y += push[1]*k; z += push[2]*k
          }
          to[i] = x; to[i+1] = y; to[i+2] = z
        }
        shape.attributes.position.needsUpdate = true
        if(round){ shape.computeVertexNormals(); soften(shape); shape.attributes.normal.needsUpdate = true }
      }
      lampRight.visible = level<1
      bumper.visible = level<2
      if(wing){ wing.visible = level<4; wing.rotation.z = level>2?-.13:0; wing.position.y = level>2?-.07:0 }
      wheels.forEach(({hub},i)=>{ hub.rotation.z = level>3&&i===1?-.2:level>2&&i===2?.12:0 })
    }
    const shape = wheel(m.wheel,accent)
    for(const z of m.axles) for(const s of [-1,1]){
      const hub = new T.Group(), tyre = new T.Mesh(shape,trim)
      hub.position.set(s*(m.track-.03),m.wheel,z)
      hub.add(tyre)
      group.add(hub)
      wheels.push({hub,tyre,front:z<0})
    }
    group.add(body)
    scene.add(group)
    group.visible = false
    let text = ''
    return {group,body,wheels,brake,name,accent,m,color,damage,get worn(){return worn},
      plate(label){
        if(label===text) return
        text = label
        const g = canvas.getContext('2d')
        g.fillStyle = '#e8ebe6'; g.fillRect(0,0,512,128)
        g.fillStyle = accent; g.fillRect(0,0,46,128)
        g.strokeStyle = '#15181c'; g.lineWidth = 7; g.strokeRect(4,4,504,120)
        g.fillStyle = '#15181c'; g.textAlign = 'center'; g.textBaseline = 'middle'
        g.font = '700 84px "Red Hat Mono",ui-monospace,Menlo,monospace'
        g.fillText(label,280,70,430)
        map.needsUpdate = true
      }
    }
  }
  /** Many cars of one kind in four draw calls. `parked` ones have their lights off. */
  function fleet(name,count,extra,parked){
    const {paint,glass:panes,trim:dark,lit:lamps,nose,tail,eye,m} = parts(name)
    dark.push(...nose,...tail)
    lamps.push(...eye)
    for(const z of m.axles) for(const s of [-1,1]) dark.push([new T.CylinderGeometry(m.wheel,m.wheel,.25,16),'#0b0b0c',s*(m.track-.03),m.wheel,z,0,0,Math.PI/2],
      [new T.CylinderGeometry(m.wheel*.55,m.wheel*.55,.27,10),'#5d646c',s*(m.track-.03),m.wheel,z,0,0,Math.PI/2])
    if(extra) extra(dark,lamps)
    const coat = new T.MeshStandardMaterial({roughness:.35,metalness:.5})
    const meshes = [[paint,coat],[panes,glass],[join(dark),trim],[join(lamps),parked?trim:lit]].map(([shape,material])=>{
      const mesh = new T.InstancedMesh(shape,material,count)
      mesh.frustumCulled = false
      scene.add(mesh)
      return mesh
    })
    const place = new T.Object3D(), tint = new T.Color(), way = new T.Vector3()
    place.rotation.order = 'YXZ'
    const spots = Array.from({length:count},()=>({at:new T.Matrix4(),paint:new T.Color('#fff'),on:true}))
    return {
      count,m,meshes,
      color(i,value){ spots[i].paint.set(value); meshes[0].setColorAt(i,tint.set(value)); meshes[0].instanceColor.needsUpdate = true },
      put(i,x,y,z,heading,pitch=0,roll=0,scale=1){
        place.position.set(x,y,z); place.rotation.set(pitch,-heading,roll); place.scale.setScalar(scale); place.updateMatrix()
        spots[i].at.copy(place.matrix); spots[i].on = scale>0&&y>-50
        for(const mesh of meshes) mesh.setMatrixAt(i,place.matrix)
      },
      /** With a camera only the cars that can be seen from it are drawn. */
      done(lens,sight){
        let n = 0
        if(lens){
          lens.getWorldDirection(way)
          for(const {at,paint,on} of spots){
            const dx = at.elements[12]-lens.position.x, dz = at.elements[14]-lens.position.z
            if(!on||Math.hypot(dx,dz)>sight||dx*way.x+dz*way.z<-14) continue
            for(const mesh of meshes) mesh.setMatrixAt(n,at)
            meshes[0].setColorAt(n++,paint)
          }
          if(meshes[0].instanceColor) meshes[0].instanceColor.needsUpdate = true
        }else n = count
        for(const mesh of meshes){ mesh.count = n; mesh.instanceMatrix.needsUpdate = true }
      }
    }
  }
  return {build,fleet}
}

/** What the camera on the dashboard sees: whoever is at the wheel, the seats and the cage. Shown instead of the car. */
export function createCockpit(scene){
  const group = new T.Group(), cloth = new T.MeshStandardMaterial({vertexColors:true,roughness:.72,metalness:.12}), shell = new T.MeshPhysicalMaterial({vertexColors:true,roughness:.28,metalness:.1,clearcoat:1,clearcoatRoughness:.08})
  const lit = new T.MeshBasicMaterial({vertexColors:true}), rod = (a,b,r,tone,list) => {
    // A round bar from one point to another
    const from = new T.Vector3(...a), to = new T.Vector3(...b), long = from.distanceTo(to), m = new T.Object3D()
    m.position.copy(from).lerp(to,.5); m.lookAt(to); m.updateMatrix()
    list.push([new T.CylinderGeometry(r,r,long,10).rotateX(Math.PI/2).applyMatrix4(m.matrix),tone])
  }
  const dark = '#101218', suit = '#171a24', amber = '#ff6a0c', cyan = {color:'#39e6ff',power:1.9}, x = -.36
  const fixed = [], light = [], body = [], head = [], glow = []
  // The cabin
  fixed.push([cuboid(1.62,.06,2),'#0a0b0e',0,.22,.2],[cuboid(1.5,.2,.4),dark,0,.56,-.36],[cuboid(.07,.44,1.7),dark,-.84,.5,.16],[cuboid(.03,.03,1.6),amber,-.8,.73,.16],[cuboid(1.5,.62,.07),dark,0,.52,1.06],[cuboid(.26,.3,1.1),dark,0,.38,.3],
    [cuboid(1.16,.05,1.02),'#0c0e12',0,1.27,.36],[cuboid(1.5,.05,.3),'#0c0e12',0,.84,1.12])
  for(const s of [-1,1]){ rod([s*.78,.74,-.72],[s*.56,1.24,-.1],.035,amber,fixed); rod([s*.56,1.24,-.1],[s*.56,1.24,.84],.032,amber,fixed); rod([s*.56,1.24,.84],[s*.74,.8,1.34],.04,amber,fixed); rod([s*.56,1.22,.8],[s*.76,.3,.82],.03,'#2a2e36',fixed) }
  rod([-.56,1.2,.84],[.56,1.2,.84],.03,'#2a2e36',fixed); rod([-.72,.35,.86],[.56,1.2,.86],.026,'#2a2e36',fixed)
  for(const k of [x,.38]){
    fixed.push([cuboid(.5,.14,.52),dark,k,.34,.36,-.1],[cuboid(.46,.74,.12),dark,k,.72,.72,.16],[cuboid(.3,.24,.1),dark,k,1.13,.78,.1])
    for(const s of [-1,1]) fixed.push([cuboid(.08,.6,.2),'#171a20',k+s*.24,.72,.64,.16],[cuboid(.02,.5,.02),amber,k+s*.14,.74,.65,.16])
  }
  light.push([cuboid(.3,.012,.02),cyan,x,.67,-.18],[cuboid(.018,.018,1.4),cyan,-.795,.6,.16],[cuboid(.34,.012,.05),{color:'#ffd9a8',power:1.2},0,1.243,.12],[cuboid(.1,.012,.1),{color:'#ff3d5e',power:1.6},.02,.54,.1])
  // The driver
  body.push([new T.CylinderGeometry(.2,.155,.5,14).scale(1,1,.66),suit,x,.74,.52,.12],[new T.SphereGeometry(.13,12,8).scale(1.1,.9,1),'#e9e4da',x-.215,.95,.52],[new T.SphereGeometry(.13,12,8).scale(1.1,.9,1),'#e9e4da',x+.215,.95,.52],[new T.CylinderGeometry(.075,.085,.12,10),suit,x,1.02,.53],
    [cuboid(.17,.15,.42),suit,x-.1,.42,.2],[cuboid(.17,.15,.42),suit,x+.1,.42,.2])
  for(const s of [-1,1]){ body.push([cuboid(.055,.5,.03),amber,x+s*.1,.77,.378,.12],[cuboid(.05,.02,.04),'#aab2bd',x+s*.1,.66,.362]) }
  body.push([cuboid(.1,.07,.04),'#2a2e36',x,.6,.37],[cuboid(.1,.05,.012),'#c2452c',x+.1,.9,.385])
  // Arms, from the shoulder over the elbow to the wheel
  for(const s of [-1,1]){ rod([x+s*.24,.92,.5],[x+s*.33,.72,.3],.066,suit,body); rod([x+s*.33,.72,.3],[x+s*.16,.76,.06],.054,suit,body); rod([x+s*.295,.732,.24],[x+s*.27,.737,.2],.06,'#e9e4da',body); rod([x+s*.24,.742,.16],[x+s*.23,.744,.145],.06,'#39e6ff',body); body.push([new T.SphereGeometry(.058,10,8).scale(1,1.1,1),'#0c0d11',x+s*.155,.765,.045]) }
  // The helmet: a shell, a dark visor, a lamp on the side and a stripe of bricks
  head.push([new T.SphereGeometry(.172,26,18).scale(.96,1.06,1.06),'#f0ede6',0,0,0],[new T.CylinderGeometry(.158,.14,.09,22).scale(1,1,1.05),'#dcd7cc',0,-.135,0],[cuboid(.05,.02,.3),amber,0,.176,.03,-.1],[cuboid(.17,.05,.06),'#2a2e36',0,-.13,-.14])
  for(const s of [-1,1]) head.push([new T.CylinderGeometry(.052,.052,.03,18),'#1a1d24',s*.166,-.01,.02,0,0,Math.PI/2])
  for(let i=0;i<5;i++) head.push([cuboid(.01,.022,.045),amber,.157-i%2*.002,-.075-(i%2)*.027,-.055+i*.032,0,0,-.1])
  const visor = new T.Mesh(new T.SphereGeometry(.178,26,12,Math.PI*1.16,Math.PI*.68,Math.PI*.37,Math.PI*.24).scale(.98,1.06,1.08),new T.MeshPhysicalMaterial({color:'#05070d',roughness:.05,metalness:.6,clearcoat:1,side:T.DoubleSide,envMapIntensity:1.6}))
  glow.push([new T.TorusGeometry(.036,.007,6,20),cyan,.184,-.01,.02,0,Math.PI/2],[new T.TorusGeometry(.036,.007,6,20),cyan,-.184,-.01,.02,0,Math.PI/2])
  const skull = new T.Group(), rim = new T.Group(), rings = []
  skull.add(new T.Mesh(join(head),shell),visor,new T.Mesh(join(glow),lit)); skull.position.set(x,1.16,.5)
  rings.push([new T.TorusGeometry(.165,.02,10,30),'#0c0d11'],[cuboid(.3,.05,.025),'#23272e'],[cuboid(.05,.16,.025),'#23272e',0,-.08],[cuboid(.05,.03,.03),amber,0,.165])
  rim.add(new T.Mesh(join(rings),cloth),new T.Mesh(join([[cuboid(.07,.03,.006),cyan,0,.01,-.018]]),lit)); rim.position.set(x,.75,.03); rim.rotation.x = -.35
  group.add(new T.Mesh(join(fixed),cloth),new T.Mesh(join(light),lit),new T.Mesh(join(body),cloth),skull,rim)
  group.visible = false
  scene.add(group)
  let turn = 0
  return {group,
    move(car,dt){
      turn += (car.steer-turn)*Math.min(1,dt*10)
      rim.rotation.z = -turn*1.9
      skull.rotation.set(-car.pitch*.4+Math.min(.1,Math.max(0,car.throttle)*.04),-turn*.42,car.spin*.05)
    }
  }
}

/* Driving. An arcade model: tyres hold the car on its line, the handbrake lets go of it. */

export const TOP = 43, NITRO = 66
const AXLE = 2.7, RADIUS = 1.02, REACH = 1.3

export const newCar = () => ({x:0,y:0,z:0,vx:0,vy:0,vz:0,h:0,spin:0,steer:0,pitch:0,roll:0,air:0,slip:0,speed:0,throttle:0,braking:false,hand:false,boost:false,nitro:1,dead:false})

/** Moves a car by one step. Returns how hard it hit something. */
export function drive(car,input,city,dt){
  const sin = Math.sin(car.h), cos = Math.cos(car.h)
  let f = car.vx*sin-car.vz*cos, r = car.vx*cos+car.vz*sin
  const ground = city.heightAt(car.x,car.z,car.y)
  const flying = car.y>ground+.06||car.vy>.5
  car.boost = Boolean(input.nitro&&car.nitro>0&&!car.dead&&input.gas>0)
  if(!flying){
    // On snow the tyres push, brake and turn less.
    const hold = city.grip??1
    car.throttle = input.gas
    car.braking = input.gas<0&&f>1||input.hand
    const top = (input.top??TOP)*(car.boost?NITRO/TOP:1)
    if(car.dead) f *= Math.exp(-1.3*dt)
    else if(input.gas>0) f += (f<0?34:(car.boost?36:20)*Math.max(0,1-(f/top)**2)*(1-.35*Math.min(1,Math.max(0,f)/top))*mix(.45,1,hold))*input.gas*dt
    else if(input.gas<0) f += (f>.5?-36*mix(.4,1,hold):-11*Math.max(0,1+f/11))*-input.gas*dt
    else f *= Math.exp(-.42*dt)
    if(f>top) f += (top-f)*Math.min(1,1.6*dt)
    if(input.hand) f *= Math.exp(-.75*dt)
    const v = Math.abs(f)
    // Less lock at speed, so a tap on a key does not throw the car around.
    const lock = mix(.62,.105,smooth(v/46))*(input.hand?1.55:1)
    // A key is all or nothing, so the wheel turns gently: quickly at walking pace, calmly at speed, and it eases into its place.
    const gap = input.steer-car.steer, back = Math.abs(input.steer)<Math.abs(car.steer)
    const pace = back?mix(9,5.5,smooth(v/40)):mix(4.8,2.7,smooth(v/40))
    car.steer += clamp(gap*Math.min(1,14*dt),-dt*pace,dt*pace)
    const turn = car.dead?car.spin*.99:f*Math.tan(car.steer*lock)/AXLE
    car.spin += (clamp(turn,-3,3)-car.spin)*Math.min(1,(car.dead?.8:(input.hand?6:9)*mix(.55,1,hold))*dt)
    const grip = (car.dead?1:input.hand?1.5:Math.abs(r)>7?3.6:8.5)*hold
    const before = Math.hypot(f,r)
    r *= Math.exp(-grip*dt)
    // Tyres turn most of the sideways movement into forward movement, so a drift keeps its speed.
    const after = Math.hypot(f,r)
    if(!car.dead&&after>1&&f>4) f *= 1+(before/after-1)*.62
    car.slip = r
  }else car.spin *= Math.exp(-.5*dt)
  car.air = flying?car.air+dt:0
  car.h += car.spin*dt
  const s2 = Math.sin(car.h), c2 = Math.cos(car.h)
  if(flying){ car.vy -= 21*dt }
  else{ car.vx = f*s2+r*c2; car.vz = -f*c2+r*s2 }
  car.x += car.vx*dt
  car.z += car.vz*dt
  let hit = 0
  for(const k of [1,-1,0]){
    const ox = s2*REACH*k, oz = -c2*REACH*k
    const p = city.collide(car.x+ox,car.z+oz,car.y,RADIUS)
    if(!p.hit) continue
    car.x = p.x-ox; car.z = p.z-oz
    const l = Math.hypot(p.nx,p.nz)||1, nx = p.nx/l, nz = p.nz/l, into = -(car.vx*nx+car.vz*nz)
    if(into<=0) continue
    hit = Math.max(hit,into)
    const bounce = into>7?1.32:1.02
    car.vx += nx*into*bounce; car.vz += nz*into*bounce
    // Scraping along a wall turns the car along it.
    car.spin += clamp((ox*nz-oz*nx)*into*.075,-2.4,2.4)*(k>0?1:.5)
  }
  // The street carries the car, and throws it into the air behind a jump.
  const g = city.heightAt(car.x,car.z,car.y+.3)
  if(car.y+car.vy*dt<=g||(!flying&&g>car.y-.25)){
    const lift = (g-car.y)/dt
    if(flying&&car.vy<-5) hit = Math.max(hit,-car.vy*.35)
    // A kerb is a step, not a ramp.
    car.vy = lift>2.4&&lift<car.speed*.5&&!flying?lift*.9:0
    car.y = g
  }else{ car.y += car.vy*dt }
  car.speed = Math.hypot(car.vx,car.vz)
  // Nose and flanks follow the ground.
  const front = city.heightAt(car.x+s2*1.5,car.z-c2*1.5,car.y+.7), back = city.heightAt(car.x-s2*1.5,car.z+c2*1.5,car.y+.7)
  const slope = car.air>.05?clamp(car.vy*.022,-.3,.3):Math.atan2(front-back,3)
  car.pitch += (slope-car.pitch)*Math.min(1,(car.air>.05?2.4:14)*dt)
  return hit
}
