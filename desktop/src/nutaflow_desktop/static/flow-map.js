// The street plan of Firewall City: an island with a harbour road, a river, winding lanes, elevated roads and a tunnel.
// No pictures here, only places and heights. The scenery, the physics, the traffic and the navigation all read from it.

export const SPAN = 460                    // the plan covers -SPAN to SPAN
export const LANES = [-11,0,11]            // the three gates of a firewall lie side by side
export const LIFT = [6,0,-5], GATE = 36    // one leads over a ramp, one straight on, one through an underpass
export const HALF = 4.5                    // half width of a gate
const SHORE = 25, WATER = 13, STEP = 3, CELL = 24

const clamp = (v,lo,hi) => Math.max(lo,Math.min(v,hi))
const smooth = v => { v = clamp(v,0,1); return v*v*(3-2*v) }
const mix = (a,b,q) => a+(b-a)*q

const NODES = {
  // Harbour road
  R0:[0,335],R1:[155,318],R2:[288,238],R3:[350,95],R4:[326,-85],R5:[228,-222],R6:[72,-306],R7:[-95,-290],R8:[-246,-228],R9:[-340,-98],R10:[-356,72],R11:[-288,220],R12:[-150,310],
  // The ring around the centre, the junctions around the great tower
  A:[-12,172],E2:[142,150],E1:[176,-38],N1:[36,-184],W2:[-122,-152],W1:[-158,12],W3:[-130,130],
  C0:[10,30],C1:[60,-20],C2:[10,-70],C3:[-40,-20],O1:[-222,-78],
  // The elevated ring
  K0:[28,108,11],K1:[122,48,12],K2:[116,-104,10],K3:[-22,-148,11],K4:[-102,-66,13],K5:[-92,62,11]
}
// A road runs smoothly through its points. '!' puts a firewall in the middle of the piece that follows.
const ROADS = [
  {name:'ring',w:11,loop:true,by:['R0','!','R1','R2','R3','!','R4','R5','R6','R7','R8','!','R9','R10','R11','!','R12']},
  {name:'inner',w:10,loop:true,by:['A','!','E2',[186,58],'E1',[128,-138],'N1',[-42,-190],'W2',[-168,-72],'W1',[-164,82],'W3',[-74,162]]},
  {name:'circle',w:10,loop:true,by:['C0',[45.4,15.4],'C1',[45.4,-55.4],'C2',[-25.4,-55.4],'C3',[-25.4,15.4]]},
  {name:'avenue',w:12,by:['R0',[-16,252],'A',[-2,98],'C0']},
  {name:'north',w:10,by:['C2',[26,-126],'N1','!','R6']},
  {name:'east',w:10,by:['C1',[118,-34],'E1',[250,-46],'R4']},
  {name:'west',w:10,by:['C3',[-96,-14],'W1','!','R10']},
  {name:'southwest',w:10,by:['W3','!','R11']},
  {name:'northwest',w:10,by:['W2','!','R8']},
  {name:'southeast',w:9,by:['E2',[214,184],'R2']},
  {name:'harbour lane',w:7,by:['E2',[136,214],[164,262],'R1']},
  {name:'chapel lane',w:7,by:['W2',[-128,-206],[-88,-236],'R7']},
  {name:'smiths lane',w:6.5,by:['W2',[-176,-122],'O1',[-236,-26],'W1']},
  {name:'river lane',w:7,by:['E1',[196,-104],[262,-142],'R5']},
  {name:'elevated ring',w:8,loop:true,by:['K0','K1','K2','K3','K4','K5'],swift:.7},
  {name:'ramp south',w:7,by:['W3','K5'],swift:.8},
  {name:'ramp east',w:7,by:['E2','K1'],swift:.8},
  {name:'ramp north',w:7,by:['W2','K3'],swift:.8},
  // Over everything
  {name:'skyway',w:8,by:['R9',[-216,-112,11],[-108,-112,22],[12,-112,25],[118,-134,19],'R5'],swift:.62},
  // Below everything
  {name:'tunnel',w:8,by:['R12',[-100,216,-9],[-34,84,-10],[34,-64,-11],[4,-190,-10],'R7'],swift:.66},
  // A railway that no car can reach
  {name:'railway',w:2.2,loop:true,rail:true,by:[[0,236,24],[138,226,24],[232,112,24],[248,-20,24],[204,-138,26],[92,-226,31],[-40,-232,31],[-168,-196,26],[-246,-60,27],[-246,60,24],[-196,166,24],[-104,226,24]]}
]
const RIVER = [[150,-420],[158,-330],[170,-262],[214,-176],[236,-90],[232,10],[222,110],[212,200],[226,300],[250,400]]

// A smooth line through points, as samples a few metres apart
function curve(points,loop){
  const n = points.length, at = i => loop?points[(i+n)%n]:points[clamp(i,0,n-1)], out = []
  for(let i=0;i<(loop?n:n-1);i++){
    const [a,b,c,d] = [at(i-1),at(i),at(i+1),at(i+2)]
    // Centripetal, so close points do not make loops
    const gap = (p,q) => Math.max(1e-3,Math.sqrt(Math.hypot(q[0]-p[0],q[1]-p[1])))
    const t1 = gap(a,b), t2 = t1+gap(b,c), t3 = t2+gap(c,d), piece = []
    const ahead = !loop&&i===0, behind = !loop&&i===n-2
    for(let k=0;k<40;k++){
      const t = t1+(t2-t1)*k/40, p = []
      for(const j of [0,1]){
        const pa = ahead?2*b[j]-c[j]:a[j], pd = behind?2*c[j]-b[j]:d[j]
        const ta = ahead?t1-gap(b,c):0, td = behind?t2+gap(b,c):t3
        const A1 = ((t1-t)*pa+(t-ta)*b[j])/(t1-ta), A2 = ((t2-t)*b[j]+(t-t1)*c[j])/(t2-t1), A3 = ((td-t)*c[j]+(t-t2)*pd)/(td-t2)
        const B1 = ((t2-t)*A1+(t-ta)*A2)/(t2-ta), B2 = ((td-t)*A2+(t-t1)*A3)/(td-t1)
        p.push(((t2-t)*B1+(t-t1)*B2)/(t2-t1))
      }
      piece.push(p)
    }
    out.push(piece)
  }
  return {pieces:out,end:loop?at(0):at(n-1)}
}

export function createMap(){
  const names = Object.keys(NODES), nodes = names.map(name=>({name,x:NODES[name][0],z:NODES[name][1],y:NODES[name][2]||0,edges:[]}))
  const strips = [], edges = [], gates = []

  function addStrip(points,options){
    // Evenly spaced samples: {x, y, z, w} with w as half the width
    const s = [0]
    for(let i=1;i<points.length;i++) s.push(s[i-1]+Math.hypot(points[i][0]-points[i-1][0],points[i][2]-points[i-1][2]))
    const long = s.at(-1), n = Math.max(2,Math.round(long/(options.step||STEP))), pts = []
    for(let i=0,k=0;i<=n;i++){
      const d = long*i/n
      while(k<s.length-2&&s[k+1]<d) k++
      const q = clamp((d-s[k])/(s[k+1]-s[k]||1),0,1), a = points[k], b = points[k+1]
      pts.push({x:mix(a[0],b[0],q),y:mix(a[1],b[1],q),z:mix(a[2],b[2],q),w:options.w,s:d})
    }
    pts.forEach((p,i)=>{
      const a = pts[Math.max(0,i-1)], b = pts[Math.min(n,i+1)], l = Math.hypot(b.x-a.x,b.z-a.z)||1
      p.tx = (b.x-a.x)/l; p.tz = (b.z-a.z)/l
    })
    const strip = {...options,pts,long,step:long/n,id:strips.length}
    strips.push(strip)
    return strip
  }
  for(const road of ROADS){
    const points = [], marks = [], fires = new Set()
    road.by.forEach((p,i)=>{
      if(p==='!'){
        // The street is straight in front of a firewall and behind it.
        const a = NODES[road.by[i-1]], b = NODES[road.by[(i+1)%road.by.length]], l = Math.hypot(b[0]-a[0],b[1]-a[1])
        const mx = (a[0]+b[0])/2, mz = (a[1]+b[1])/2, ux = (b[0]-a[0])/l, uz = (b[1]-a[1])/l, half = Math.min(50,l/2-12)
        fires.add(points.length)
        points.push([mx-ux*half,mz-uz*half,0],[mx+ux*half,mz+uz*half,0])
      }else if(typeof p==='string'){ marks[points.length] = p; points.push([NODES[p][0],NODES[p][1],NODES[p][2]||0]) }
      else points.push([p[0],p[1],p[2]||0])
    })
    const {pieces,end} = curve(points,road.loop), n = points.length
    // Cut the line at its junctions.
    let start = null, line = [], keys = [], fire = false
    const total = road.loop?n:n-1
    const close = (last,mark) => {
      line.push([last[0],0,last[1]]); keys.push([line.length-1,last[2]||0])
      const s = [0]
      for(let i=1;i<line.length;i++) s.push(s[i-1]+Math.hypot(line[i][0]-line[i-1][0],line[i][2]-line[i-1][2]))
      const long = s.at(-1), high = keys.some(([,y])=>y)
      if(high){
        // Heights between the points, level at both ends, without a kink
        const raw = d => { let k = 0; while(k<keys.length-2&&s[keys[k+1][0]]<d) k++; const a = s[keys[k][0]], b = s[keys[k+1][0]]; return mix(keys[k][1],keys[k+1][1],clamp((d-a)/(b-a),0,1)) }
        const flat = road.rail||road.loop?0:13
        const level = d => raw(clamp((d-flat)/(long-2*flat),0,1)*long)
        line.forEach((p,i)=>{ let y = 0; for(let k=-4;k<=4;k++) y += level(s[i]+k*2.5); p[1] = y/9 })
      }
      const a = start==null?-1:names.indexOf(start), b = mark==null?-1:names.indexOf(mark)
      const strip = addStrip(line,{w:road.w,rail:road.rail,road:road.name,kind:high?road.rail?'rail':'high':'ground'})
      if(a>=0&&b>=0){
        const edge = {id:edges.length,a,b,strip,long:strip.long,cost:strip.long*(road.swift||(road.w<8?1.15:1)),gate:null}
        strip.edge = edge
        edges.push(edge)
        nodes[a].edges.push(edge); nodes[b].edges.push(edge)
        if(fire){
          const p = strip.pts[Math.round((strip.pts.length-1)/2)], gate = {i:gates.length,edge,s:p.s,x:p.x,z:p.z,h:Math.atan2(p.tx,-p.tz)}
          edge.gate = gate
          gates.push(gate)
          for(const q of strip.pts) q.w = mix(road.w,17,smooth((66-Math.abs(q.s-p.s))/22))
        }
      }
      line = []; keys = []; fire = false
    }
    // A loop begins at a junction.
    const first = road.loop?Math.max(0,marks.findIndex(Boolean)):0
    for(let k=0;k<total;k++){
      const i = (first+k)%n
      if(marks[i]||k===0){ if(line.length) close(points[i],marks[i]); start = marks[i]??null }
      keys.push([line.length,points[i][2]])
      if(fires.has(i)) fire = true
      for(const p of pieces[i]) line.push([p[0],0,p[1]])
    }
    close(road.loop?points[first]:[...end.slice(0,2),end[2]],marks[road.loop?first:n-1])
  }
  /** A place beside a firewall: a along the street, c across it to the right. */
  const beside = (g,a,c) => [g.x+a*Math.sin(g.h)+c*Math.cos(g.h),g.z-a*Math.cos(g.h)+c*Math.sin(g.h)]
  /** The other way round. */
  const local = (o,x,z) => { const s = Math.sin(o.h), c = Math.cos(o.h), dx = x-o.x, dz = z-o.z; return [dx*s-dz*c,dx*c+dz*s] }
  const rise = a => smooth((GATE-Math.abs(a))/(GATE-13))
  for(const g of gates) LANES.forEach((c,k)=>{
    if(!LIFT[k]) return
    const line = []
    for(let a=-GATE;a<=GATE;a+=2) line.push([beside(g,a,c)[0],LIFT[k]*rise(a),beside(g,a,c)[1]])
    addStrip(line,{w:HALF,kind:'lane',step:2,square:true,gate:g})
  })
  // Wooden jumps on the harbour road and one on the avenue: [edge, metres, direction]
  const jumps = []
  const edgeOf = (a,b) => edges.find(e=>nodes[e.a].name===a&&nodes[e.b].name===b&&e.strip.kind==='ground')
  for(const [a,b,part,side,way] of [['R1','R2',.32,4.5,1],['R2','R3',.4,-4.5,-1],['R5','R6',.72,4.5,1],['R9','R10',.5,-4.5,-1],['R10','R11',.55,4.5,1],['R6','R7',.45,-4.5,-1]]){
    const e = edgeOf(a,b), p = pointAt(e,e.long*part), h = Math.atan2(p.tx,-p.tz)+(way<0?Math.PI:0)
    const j = {x:p.x-p.tz*side,z:p.z+p.tx*side,h,long:10,w:2.6,high:2.3}
    jumps.push(j)
    const [x0,z0] = beside(j,-5,0), [x1,z1] = beside(j,5,0)
    addStrip([[x0,0,z0],[x1,j.high,z1]],{w:j.w,kind:'jump',step:10,square:true})
  }

  function pointAt(edge,s,out={}){
    const {pts,step} = edge.strip, k = clamp(Math.floor(s/step),0,pts.length-2), q = clamp(s/step-k,0,1), a = pts[k], b = pts[k+1]
    out.x = mix(a.x,b.x,q); out.y = mix(a.y,b.y,q); out.z = mix(a.z,b.z,q); out.w = mix(a.w,b.w,q)
    const tx = mix(a.tx,b.tx,q), tz = mix(a.tz,b.tz,q), l = Math.hypot(tx,tz)||1
    out.tx = tx/l; out.tz = tz/l
    return out
  }

  /* A grid of all pieces, so a place finds what is near quickly. */

  const SIDE = Math.ceil(2*SPAN/CELL), cells = Array.from({length:SIDE*SIDE},()=>[]), pieces = []
  const cellOf = v => clamp(Math.floor((v+SPAN)/CELL),0,SIDE-1)
  for(const strip of strips) for(let k=1;k<strip.pts.length;k++){
    const a = strip.pts[k-1], b = strip.pts[k], w = Math.max(a.w,b.w)
    const piece = {strip,a,b,dx:b.x-a.x,dz:b.z-a.z,ll:(b.x-a.x)**2+(b.z-a.z)**2,first:k===1,last:k===strip.pts.length-1}
    pieces.push(piece)
    const r = w+26
    for(let i=cellOf(Math.min(a.x,b.x)-r);i<=cellOf(Math.max(a.x,b.x)+r);i++)
      for(let j=cellOf(Math.min(a.z,b.z)-r);j<=cellOf(Math.max(a.z,b.z)+r);j++) cells[j*SIDE+i].push(piece)
  }
  const nothing = []
  const around = (x,z) => Math.abs(x)<SPAN&&Math.abs(z)<SPAN?cells[cellOf(z)*SIDE+cellOf(x)]:nothing
  // Where a place lies on a piece
  const hit = {d:0,y:0,w:0,nx:0,nz:0,side:0}
  function measure(p,x,z){
    const t = ((x-p.a.x)*p.dx+(z-p.a.z)*p.dz)/p.ll
    if(p.strip.square&&(t<0&&p.first||t>1&&p.last)) return null
    const q = clamp(t,0,1), px = p.a.x+p.dx*q, pz = p.a.z+p.dz*q, dx = x-px, dz = z-pz, d = Math.hypot(dx,dz)
    hit.d = d; hit.y = mix(p.a.y,p.b.y,q); hit.w = mix(p.a.w,p.b.w,q); hit.t = t; hit.q = q
    hit.nx = d>1e-5?dx/d:-p.dz/Math.sqrt(p.ll); hit.nz = d>1e-5?dz/d:p.dx/Math.sqrt(p.ll)
    return hit
  }
  /** An underpass is open to the sky until it is deep enough for a ceiling. */
  const open = (strip,y) => y<-.04&&(strip.kind==='lane'||y>-6.4)
  /** Calls `run` for every bridge, ramp and tunnel near a place, with the nearest point of each. */
  const near_ = {strip:null,d:0,y:0,w:0,nx:0,nz:0,over:false}
  function layers(x,z,run){
    let best = null
    const done = () => { if(best) run(near_); best = null; near_.d = 1e9 }
    near_.strip = null
    for(const p of around(x,z)){
      const {kind} = p.strip
      if(kind==='ground'||kind==='rail') continue
      if(p.strip!==near_.strip){ done(); near_.strip = p.strip; near_.d = 1e9 }
      const m = measure(p,x,z)
      if(!m||m.d>=near_.d) continue
      best = p
      near_.d = m.d; near_.y = m.y; near_.w = m.w; near_.nx = m.nx; near_.nz = m.nz
      // Beyond the end of a road
      near_.over = p.first&&m.t<0||p.last&&m.t>1
    }
    done()
  }
  function inHole(x,z){
    let hole = false
    layers(x,z,m=>{ if(m.d<m.w&&!m.over&&open(m.strip,m.y)) hole = true })
    return hole
  }
  /** Height of the road below a place. A car below a bridge stays below it. */
  function heightAt(x,z,y=0){
    let best = -1e9, low = 1e9, hole = false
    layers(x,z,m=>{
      if(m.d>m.w) return
      if(open(m.strip,m.y)&&!m.over) hole = true
      if(m.y<=y+1.1&&m.y>best) best = m.y
      if(m.y<low) low = m.y
    })
    if(!hole&&y>=-1.1&&best<0) best = 0
    return best>-1e8?best:hole?low:0
  }
  /** Keeps a circle on its road: parapets of bridges, walls of tunnels, sides of ramps, edges of openings. */
  function fence(o,y,rad){
    let margin = -1e9, nx = 0, nz = 0, level = true
    layers(o.x,o.z,m=>{
      if(m.strip.kind==='jump'||m.d>m.w+rad) return
      if(Math.abs(m.y-y)<1.4){
        // Where a ramp meets the street there is no parapet yet.
        if(m.w-m.d>margin){ margin = m.w-m.d; nx = m.nx; nz = m.nz; level = Math.abs(m.y)<.5 }
      }else if(!m.over&&m.d>m.w-.6&&(m.y>y&&m.y<y+3.4||open(m.strip,m.y)&&y>-.7&&y<1.1)){
        const push = m.w+rad-m.d
        o.x += m.nx*push; o.z += m.nz*push; o.nx += m.nx; o.nz += m.nz; o.hit = true
      }
    })
    if(!level&&margin>-2.4&&margin<rad){
      const push = rad-margin
      o.x -= nx*push; o.z -= nz*push; o.nx -= nx; o.nz -= nz; o.hit = true
    }
  }
  /** The nearest road that belongs to the net: its edge and the metres along it. */
  function locate(x,z,y=0){
    let best = null, score = 1e9
    const look = list => {
      for(const p of list){
        // The ways through a firewall belong to its street.
        const {edge,gate} = p.strip, m = edge||gate?measure(p,x,z):null
        if(!m) continue
        const s = m.d+Math.abs(m.y-y)*4, run = p.a.s+(p.b.s-p.a.s)*m.q
        if(s<score){ score = s; best = gate?{edge:gate.edge,s:gate.s+run-GATE,off:m.d}:{edge,s:run,off:m.d} }
      }
    }
    look(around(x,z))
    if(!best) look(pieces)
    return best
  }
  /** Room for a building: no road at any height below its walls. */
  function free(x,z,margin=5,top=99){
    for(const p of around(x,z)){
      const m = measure(p,x,z)
      if(!m) continue
      if(m.y<-6.6||m.y>top+1.5) continue
      if(m.d<m.w+(p.strip.kind==='ground'?margin:p.strip.kind==='rail'?2:Math.min(margin,2.5))) return false
    }
    return true
  }

  /* The ground as numbers per place: streets, water, openings, light. The shader and the physics read them. */

  const SIZE = 1024, UNIT = 2*SPAN/SIZE
  const road = new Float32Array(SIZE*SIZE).fill(-30), across = new Float32Array(SIZE*SIZE), along = new Float32Array(SIZE*SIZE), rest = new Float32Array(SIZE*SIZE).fill(30)
  const hole = new Float32Array(SIZE*SIZE).fill(-4), land = new Float32Array(SIZE*SIZE).fill(-40), lamp = new Float32Array(SIZE*SIZE), neon = new Float32Array(SIZE*SIZE)
  const texel = v => (v+SPAN)/UNIT-.5
  function each(x0,z0,x1,z1,run){
    const l = Math.max(0,Math.ceil(texel(x0))), r = Math.min(SIZE-1,Math.floor(texel(x1))), t = Math.max(0,Math.ceil(texel(z0))), b = Math.min(SIZE-1,Math.floor(texel(z1)))
    for(let j=t;j<=b;j++) for(let i=l;i<=r;i++) run(j*SIZE+i,(i+.5)*UNIT-SPAN,(j+.5)*UNIT-SPAN)
  }
  const box = (a,b,r,run) => each(Math.min(a[0],b[0])-r,Math.min(a[1],b[1])-r,Math.max(a[0],b[0])+r,Math.max(a[1],b[1])+r,run)
  // Land is what the harbour road encloses, and a strip outside of it.
  const coast = strips.filter(s=>s.road==='ring').flatMap(s=>s.pts.slice(0,-1).map(p=>[p.x,p.z]))
  for(let j=0;j<SIZE;j++){
    const z = (j+.5)*UNIT-SPAN, cuts = []
    coast.forEach((a,i)=>{ const b = coast[(i+1)%coast.length]; if(a[1]>z!==b[1]>z) cuts.push(a[0]+(z-a[1])/(b[1]-a[1])*(b[0]-a[0])) })
    cuts.sort((a,b)=>a-b)
    for(let k=0;k+1<cuts.length;k+=2) for(let i=Math.max(0,Math.ceil(texel(cuts[k])));i<=Math.min(SIZE-1,texel(cuts[k+1]));i++) land[j*SIZE+i] = 40
  }
  const near = (a,b,x,z) => { const dx = b[0]-a[0], dz = b[1]-a[1], q = clamp(((x-a[0])*dx+(z-a[1])*dz)/(dx*dx+dz*dz||1),0,1); return Math.hypot(x-a[0]-dx*q,z-a[1]-dz*q) }
  coast.forEach((a,i)=>{ const b = coast[(i+1)%coast.length]; box(a,b,40,(k,x,z)=>{ if(land[k]<40) land[k] = Math.max(land[k],-near(a,b,x,z)) }) })
  for(let k=0;k<land.length;k++) land[k] = land[k]>=40?40:land[k]+SHORE
  const banks = curve(RIVER.map(p=>[...p]),false).pieces.flat()
  for(let i=5;i<banks.length;i+=5) box(banks[i-5],banks[i],40,(k,x,z)=>{ land[k] = Math.min(land[k],near(banks[i-5],banks[i],x,z)-WATER) })
  for(const p of pieces){
    const {strip} = p, trim = strip.edge?Math.max(nodes[strip.edge.a].edges.length>1?13:0,13):0
    if(strip.kind==='ground'||strip.kind==='high'){
      if(Math.abs(p.a.y)>.3&&Math.abs(p.b.y)>.3) continue
      const r = p.a.w+22
      box([p.a.x,p.a.z],[p.b.x,p.b.z],r,(k,x,z)=>{
        const m = measure(p,x,z), edge = m.w-m.d
        if(edge<=road[k]) return
        const s = p.a.s+(p.b.s-p.a.s)*m.q
        road[k] = edge
        across[k] = ((x-p.a.x)*-p.dz+(z-p.a.z)*p.dx)/Math.sqrt(p.ll)
        along[k] = s-strip.long/2
        rest[k] = Math.min(s,strip.long-s)-trim
      })
    }
  }
  for(const p of pieces) if((p.strip.kind==='high'||p.strip.kind==='lane')&&(p.a.y<-.04||p.b.y<-.04)&&(open(p.strip,p.a.y)||open(p.strip,p.b.y)))
    box([p.a.x,p.a.z],[p.b.x,p.b.z],p.a.w+3,(k,x,z)=>{ const m = measure(p,x,z); if(m&&m.t>=-.01&&m.t<=1.01&&open(p.strip,m.y)) hole[k] = Math.max(hole[k],m.w-m.d) })
  // Streets cross the river on bridges.
  for(let k=0;k<land.length;k++) if(road[k]>-6) land[k] = Math.max(land[k],road[k]+1.6)
  const read = (field,x,z) => {
    const u = clamp(texel(x),0,SIZE-1.01), v = clamp(texel(z),0,SIZE-1.01), i = Math.floor(u), j = Math.floor(v), p = u-i, q = v-j, k = j*SIZE+i
    return (field[k]*(1-p)+field[k+1]*p)*(1-q)+(field[k+SIZE]*(1-p)+field[k+SIZE+1]*p)*q
  }
  const depth = (x,z) => Math.max(Math.abs(x),Math.abs(z))>SPAN-2?-40:read(land,x,z)
  /** Nobody drives into the water. */
  function quay(o,rad){
    const d = depth(o.x,o.z)-rad
    if(d>=0) return
    const gx = depth(o.x+1,o.z)-depth(o.x-1,o.z), gz = depth(o.x,o.z+1)-depth(o.x,o.z-1), l = Math.hypot(gx,gz)
    if(l<.05) return
    o.x -= gx/l*d; o.z -= gz/l*d; o.nx += gx/l; o.nz += gz/l; o.hit = true
  }
  /** Adds the light of a lantern at a place on the ground. */
  function shed(field,x,z,reach,power,high=7){
    each(x-reach,z-reach,x+reach,z+reach,(k,px,pz)=>{
      const d = (px-x)**2+(pz-z)**2, r = d+high*high
      if(d<reach*reach) field[k] += power*(.35+.65*high/Math.sqrt(r))/(1+r*.028)*smooth((1-Math.sqrt(d)/reach)*3)
    })
  }

  return {nodes,edges,strips,gates,jumps,pieces,coast,banks,SIZE,UNIT,fields:{road,across,along,rest,hole,land,lamp,neon},
    pointAt,heightAt,fence,quay,locate,free,inHole,open,depth,read,shed,around,measure,beside,local,edgeOf}
}
