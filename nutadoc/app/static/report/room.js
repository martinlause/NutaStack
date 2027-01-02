// The data center in 3D. Runs after three.js in the same module, T holds its classes.
const {box, data, t, show, close, done, fail} = window.nutadocRoom
try {
const U = .0445, W = .6, D = 1.02, calm = matchMedia('(prefers-reduced-motion: reduce)').matches
const canvas = document.createElement('canvas')
canvas.tabIndex = 0; canvas.setAttribute('aria-label', t.room)
const renderer = new T.WebGLRenderer({canvas, antialias: true, powerPreference: 'high-performance'})
renderer.outputColorSpace = T.SRGBColorSpace; renderer.toneMapping = T.NeutralToneMapping; renderer.toneMappingExposure = 1.5
const scene = new T.Scene(); scene.background = new T.Color('#0e1113'); scene.fog = new T.Fog('#0e1113', 16, 46)
const camera = new T.PerspectiveCamera(38, 1, .05, 120)
const V = (x = 0, y = 0, z = 0) => new T.Vector3(x, y, z)
const mesh = (g, m, x = 0, y = 0, z = 0, parent = scene) => { const o = new T.Mesh(g, m); o.position.set(x, y, z); parent.add(o); return o }
const metal = (color, rough = .45, more = {}) => new T.MeshStandardMaterial({color, roughness: rough, metalness: .55, ...more})

// Light: soft boxes for reflections, one key light.
{
  const studio = new T.Scene(); studio.background = new T.Color('#1a2024')
  for (const [x, y, z, w, h, v] of [[0, 9, 0, 12, 6, 7], [-9, 4, 6, 4, 7, 3.2], [9, 4, 5, 4, 7, 2.2]]) { const p = mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({color: new T.Color(v, v, v * 1.05), side: T.DoubleSide}), x, y, z, studio); p.lookAt ? p.lookAt(V()) : 0 }
  const maker = new T.PMREMGenerator(renderer); scene.environment = maker.fromScene(studio, .03).texture; scene.environmentIntensity = 1.25; maker.dispose()
  scene.add(new T.HemisphereLight('#dfe9ee', '#3a444a', 2.1))
  const key = new T.DirectionalLight('#ffffff', 2.6); key.position.set(5, 9, 8); scene.add(key)
}

// Labels and fronts are drawn on small canvases.
const sheet = (w, h, paint) => { const c = document.createElement('canvas'); c.width = w; c.height = h; paint(c.getContext('2d'), w, h); const x = new T.CanvasTexture(c); x.colorSpace = T.SRGBColorSpace; x.anisotropy = 8; return x }
const face = '"Sofia Sans Condensed","Sofia Sans",sans-serif'
const short = (g, text, width) => { let s = String(text); while (s.length > 2 && g.measureText(s).width > width) s = s.slice(0, -2) + '…'; return s }
const label = (text, {size = .2, color = '#eef1f1', back = '#1b1e20', sub = ''} = {}) => {
  const probe = document.createElement('canvas').getContext('2d'); probe.font = `700 52px ${face}`
  const a = Math.min(760, probe.measureText(text).width); probe.font = '600 34px "Sofia Sans",sans-serif'
  const w = Math.ceil(Math.max(a, sub ? Math.min(760, probe.measureText(sub).width) : 0) + 56), h = sub ? 124 : 84
  const map = sheet(w, h, g => { g.fillStyle = back; g.beginPath(); g.roundRect(0, 0, w, h, 16); g.fill(); g.fillStyle = color; g.font = `700 52px ${face}`; g.textBaseline = 'middle'; g.fillText(short(g, text, 760), 28, 44); if (sub) { g.font = '600 34px "Sofia Sans",sans-serif'; g.fillStyle = '#a7b1b5'; g.fillText(short(g, sub, 760), 28, 92) } })
  const s = new T.Sprite(new T.SpriteMaterial({map, transparent: true, depthWrite: false, fog: false})); s.scale.set(size * w / 84, size * h / 84, 1); return s
}
const LED = {n: '#7fb6ff', s: '#5fd0c4', h: '#ff9a69', x: '#ff5a4d'}
const front = d => {
  const w = d.w === 2 ? 512 : 1024, h = Math.max(48, Math.round(w * (d.h * U - .004) / (.45 / (d.w || 1))))
  return sheet(w, h, g => {
    const steel = g.createLinearGradient(0, 0, 0, h); steel.addColorStop(0, '#4a5459'); steel.addColorStop(.5, '#363f43'); steel.addColorStop(1, '#2a3135'); g.fillStyle = steel; g.fillRect(0, 0, w, h)
    const cluster = data.clusters[d.c]
    if (cluster) { g.fillStyle = cluster.c; g.fillRect(0, 0, 22, h) }
    let free = w - 50
    if (d.d) {
      const n = d.d.length, lines = h > 110 && n > 12 ? 2 : 1, per = Math.ceil(n / lines), space = Math.min(w * .46, per * 44), bw = space / per, bh = (h - 16) / lines
      free = w - space - 60
      for (let i = 0; i < n; i++) { const x = w - space - 14 + (i % per) * bw, y = 8 + Math.floor(i / per) * bh; g.fillStyle = '#171c1f'; g.fillRect(x, y, bw - 5, bh - 5); g.strokeStyle = '#5a666c'; g.lineWidth = 2; g.strokeRect(x + 3, y + 3, bw - 11, bh - 11); g.fillStyle = LED[d.d[i]]; g.fillRect(x + 7, y + bh - 17, Math.min(14, bw - 18), 5) }
    } else if (d.t === 'switch') { const n = 24, bw = w * .6 / 12; free = w * .36; for (let i = 0; i < n; i++) { g.fillStyle = '#12171a'; g.fillRect(w * .38 + (i % 12) * bw, h * .14 + Math.floor(i / 12) * h * .38, bw - 7, h * .32) } } else for (let x = w * .55; x < w - 24; x += 16) { g.fillStyle = '#1b2124'; g.fillRect(x, h * .2, 8, h * .6) }
    const big = Math.min(54, h * (d.sub && h > 100 ? .36 : .56))
    g.textBaseline = 'middle'; g.fillStyle = '#f4f7f7'; g.font = `700 ${big}px ${face}`; g.fillText(short(g, d.n, free), 40, h * (d.sub && h > 100 ? .36 : .52))
    if (d.sub && h > 100) { g.fillStyle = '#b6c0c4'; g.font = `600 ${big * .62}px "Sofia Sans",sans-serif`; g.fillText(short(g, d.sub, free), 40, h * .7) }
  })
}

// Racks stand in rows, one island for each site.
const devices = [], byRef = new Map(), byName = new Map(), clusterAt = new Map()
const sites = [...new Set(data.racks.map(r => r.site))]
const frame = metal('#46525a', .42), inside = metal('#20282c', .7), body = metal('#5b676d', .4)
const post = new T.BoxGeometry(.045, 1, .045)
let edge = 0, deepest = 0
const rackOf = []
for (const site of sites) {
  const racks = data.racks.filter(r => r.site === site), per = racks.length > 8 ? Math.ceil(Math.sqrt(racks.length * 2.4)) : racks.length
  const lines = Math.ceil(racks.length / per), wide = per * .78 + .9, deep = lines * 2.7
  for (const [i, r] of racks.entries()) {
    const x = edge + .45 + .39 + (i % per) * .78, z = -Math.floor(i / per) * 2.7, top = Math.max(18, ...r.d.map(d => d.u + d.h)) + 1, h = top * U
    r.x = x; r.z = z; r.h = h; rackOf.push(r)
    for (const [a, b] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) { const p = mesh(post, frame, x + a * (W / 2 - .022), h / 2 + .08, z + b * (D / 2 - .022)); p.scale.y = h + .16 }
    mesh(new T.BoxGeometry(W, .05, D), frame, x, h + .165, z); mesh(new T.BoxGeometry(W, .07, D), frame, x, .035, z)
    mesh(new T.BoxGeometry(.012, h + .1, D - .1), inside, x - W / 2 + .03, h / 2 + .08, z); mesh(new T.BoxGeometry(.012, h + .1, D - .1), inside, x + W / 2 - .03, h / 2 + .08, z); mesh(new T.BoxGeometry(W - .06, h + .1, .012), inside, x, h / 2 + .08, z - D / 2 + .05)
    for (let u = 1; u < top; u += 1) if (!r.d.some(d => u >= d.u && u < d.u + d.h)) { mesh(new T.BoxGeometry(.47, U - .004, .01), inside, x, .08 + (u - .5) * U, z + D / 2 - .12) }
    const tag = label(r.n, {size: .15, sub: r.free ? t.schematic : ''}); tag.position.set(x, h + .36, z + .1); scene.add(tag)
    for (const d of r.d) {
      const w = .45 / (d.w || 1), dh = d.h * U - .004, dx = x + ((d.x || 0) - ((d.w || 1) - 1) / 2) * w, dy = .08 + (d.u - 1 + d.h / 2) * U
      const own = new T.MeshStandardMaterial({map: front(d), roughness: .45, metalness: .35, emissive: new T.Color('#ffffff'), emissiveIntensity: .28}); own.emissiveMap = own.map
      const long = d.t === 'host' ? .8 : .5, m = mesh(new T.BoxGeometry(w - .004, dh, long), [body, body, body, body, own, body], dx, dy, z + D / 2 - .09 - long / 2)
      const item = {...d, mesh: m, own, size: V(w - .004, dh, long), at: m.position, rack: r, front: V(dx, dy, z + D / 2 - .09)}
      devices.push(item); byName.set(d.n.toLowerCase(), item)
      if (d.ref) { byRef.set(d.ref, item); if (!clusterAt.has(d.c)) clusterAt.set(d.c, []); clusterAt.get(d.c).push(item) }
    }
  }
  const floor = mesh(new T.BoxGeometry(wide, .05, deep), metal('#2b3439', .5), edge + wide / 2, -.026, -(lines - 1) * 1.35 + .1)
  if (sites.length > 1) { const s = label(site || t.schematic, {size: .2, back: '#262b2e'}); s.position.set(edge + wide / 2, .16, floor.position.z + deep / 2 + .25); scene.add(s) }
  edge += wide + .7; deepest = Math.max(deepest, deep)
}
const width = edge - .7, middle = V(width / 2, 0, -(deepest / 2.7 - 1) * 1.35)
{ // A fine grid on the ground.
  const points = []; const far = 30
  for (let i = -far; i <= far; i++) points.push(middle.x + i * .6 - .0, -.055, middle.z - far * .6, middle.x + i * .6, -.055, middle.z + far * .6, middle.x - far * .6, -.055, middle.z + i * .6, middle.x + far * .6, -.055, middle.z + i * .6)
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(points), 3)); scene.add(new T.LineSegments(g, new T.LineBasicMaterial({color: '#1c2327'})))
}

// Cables: smooth tubes in one geometry for each color.
const smooth = (p, n = 7) => { const out = []; for (let i = 0; i < p.length - 1; i++) { const [a, b, c, d] = [p[i - 1] || p[i], p[i], p[i + 1], p[i + 2] || p[i + 1]]; for (let k = 0; k < n; k++) { const s = k / n, s2 = s * s, s3 = s2 * s; const f = (q, w, e, r) => .5 * (2 * w + (e - q) * s + (2 * q - 5 * w + 4 * e - r) * s2 + (3 * w - q - 3 * e + r) * s3); out.push(V(f(a.x, b.x, c.x, d.x), f(a.y, b.y, c.y, d.y), f(a.z, b.z, c.z, d.z))) } } out.push(p.at(-1).clone()); return out }
const tubes = (paths, radius) => {
  const spots = [], normals = [], index = [], sides = 6
  for (const path of paths) {
    const base = spots.length / 3
    path.forEach((p, i) => {
      const dir = (path[i + 1] || p).clone().sub(path[i - 1] || p).normalize(), side = Math.abs(dir.y) > .9 ? V(1, 0, 0) : V(0, 1, 0), a = dir.clone().cross(side).normalize(), b = dir.clone().cross(a)
      for (let k = 0; k < sides; k++) { const q = k / sides * Math.PI * 2, n = a.clone().multiplyScalar(Math.cos(q)).addScaledVector(b, Math.sin(q)); spots.push(p.x + n.x * radius, p.y + n.y * radius, p.z + n.z * radius); normals.push(n.x, n.y, n.z) }
    })
    for (let i = 0; i < path.length - 1; i++) for (let k = 0; k < sides; k++) { const a = base + i * sides + k, b = base + i * sides + (k + 1) % sides; index.push(a, a + sides, b, b, a + sides, b + sides) }
  }
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(spots), 3)); g.setAttribute('normal', new T.BufferAttribute(new Float32Array(normals), 3)); g.setIndex(index); return g
}
const CABLE = ['#5b9bf0', '#e8743c', '#12a58f', '#8f78ee', '#c79a12', '#e070a8'], wires = new T.Group(), runs = []
scene.add(wires)
{
  const paths = new Map(), lanes = new Map(), used = new Map()
  for (const c of data.cables) {
    const a = byRef.get(c.a), b = byName.get(c.b.toLowerCase()); if (!a || !b) continue
    const tone = Math.max(0, data.switches.indexOf(c.b)) % CABLE.length, lane = (lanes.get(a.rack) || 0) % 14; lanes.set(a.rack, lane + 1)
    const count = used.get(b) || 0; used.set(b, count + 1)
    const side = tone % 2 ? -1 : 1, out = .03 + .006 * lane, sx = a.rack.x + side * (.235 + .004 * (lane % 7)), az = a.front.z
    const port = V(b.front.x - .04 + .0155 * (count % 12), b.front.y + (Math.floor(count / 12) % 2 ? -.007 : .007), b.front.z)
    const start = V(a.front.x + side * a.size.x * .36, a.front.y + (tone % 2 ? -.008 : .008), az), p = [start, V(start.x + side * .02, start.y, az + out)]
    if (a.rack === b.rack) p.push(V(sx, start.y + (port.y > start.y ? .03 : -.03), az + out), V(sx, port.y + (port.y > start.y ? -.03 : .03), az + out))
    else { const tray = Math.max(a.rack.h, b.rack.h) + .24 + lane * .006, bx = b.rack.x + side * (.235 + .004 * (lane % 7)); p.push(V(sx, start.y + .03, az + out), V(sx, tray - .08, az + out), V(sx + Math.sign(bx - sx) * .05, tray, az), V(bx - Math.sign(bx - sx) * .05, tray, b.front.z), V(bx, tray - .08, b.front.z + out), V(bx, port.y + .03, b.front.z + out)) }
    p.push(V(port.x, port.y, port.z + out), port)
    const line = smooth(p); if (!paths.has(tone)) paths.set(tone, []); paths.get(tone).push(line); runs.push({line, tone, a, b})
  }
  for (const [tone, lines] of paths) wires.add(new T.Mesh(tubes(lines, .0042), new T.MeshStandardMaterial({color: CABLE[tone], roughness: .5, emissive: CABLE[tone], emissiveIntensity: .22})))
}
// Replication between clusters as arcs over the racks.
const centerOf = uid => { const list = clusterAt.get(uid) || []; if (!list.length) return null; const p = V(); for (const d of list) p.add(V(d.at.x, d.rack.h, d.rack.z)); return p.multiplyScalar(1 / list.length) }
const arcs = new T.Group(); scene.add(arcs)
for (const [i, [a, b, text]] of data.links.entries()) {
  const p = centerOf(a), q = centerOf(b); if (!p || !q) continue
  const high = Math.max(p.y, q.y) + .34 + .1 * p.distanceTo(q) + i * .1, line = []
  for (let k = 0; k <= 40; k++) { const s = k / 40, e = 4 * s * (1 - s); line.push(V(p.x + (q.x - p.x) * s, (p.y + .2) * (1 - s) + (q.y + .2) * s + (high - Math.max(p.y, q.y)) * e, p.z + (q.z - p.z) * s)) }
  arcs.add(new T.Mesh(tubes([line], .009), new T.MeshStandardMaterial({color: '#e070a8', emissive: '#e070a8', emissiveIntensity: .5, transparent: true, opacity: .8})))
  const tag = label(text, {size: .15, color: '#121516', back: '#f0a3ca'}); tag.position.copy(line[20]).add(V(0, .13, 0)); arcs.add(tag); runs.push({line, tone: 5, arc: true})
}
let crown = null
if (data.pc) {
  const p = (data.pc.on && centerOf(data.pc.on)) || V(middle.x, Math.max(...rackOf.map(r => r.h)), middle.z)
  crown = new T.Group(); crown.position.set(p.x, p.y + .95 + data.links.length * .08, p.z); scene.add(crown)
  const cone = new T.ConeGeometry(.2, .32, 4)
  crown.add(new T.Mesh(cone, new T.MeshStandardMaterial({color: '#5b9bf0', emissive: '#1f5fc4', emissiveIntensity: .25, roughness: .2, metalness: .1, transparent: true, opacity: .9, flatShading: true})))
  const tag = label(data.pc.n, {size: .15}); tag.position.copy(crown.position).add(V(0, .34, 0)); scene.add(tag)
}
// Packets travel along the cables. This is decoration, not measured traffic.
const packets = new T.InstancedMesh(new T.SphereGeometry(.0085, 8, 6), new T.MeshBasicMaterial({color: '#ffffff'}), Math.max(1, Math.min(360, runs.length * 2)))
packets.frustumCulled = false; scene.add(packets)
const dummy = new T.Object3D()
const drive = time => {
  for (let i = 0; i < packets.count; i++) {
    const run = runs[i % runs.length]; if (!run) break
    const s = ((time * (run.arc ? .22 : .3) + i * .381) % 1) * (run.line.length - 1), k = Math.floor(s), hidden = run.arc ? false : !wires.visible || run.a.out || run.b.out
    dummy.position.copy(run.line[k]).lerp(run.line[Math.min(k + 1, run.line.length - 1)], s - k); dummy.scale.setScalar(hidden ? 0 : run.arc ? 2.1 : 1); dummy.updateMatrix(); packets.setMatrixAt(i, dummy.matrix)
  }
  packets.instanceMatrix.needsUpdate = true
}

// Camera -----------------------------------------------------------------------------------
const tall = Math.max(...rackOf.map(r => r.h)) + (data.links.length || data.pc ? 1.3 : .5)
const home = () => { const tan = Math.tan(camera.fov * Math.PI / 360), dist = Math.max(tall * .62 / tan, (width + .6) / 2 / (tan * camera.aspect)) * .98 + .45; return {at: V(middle.x, tall * .47, middle.z), az: .42, el: .2, r: dist} }
let goal = home(), eye = {...goal, at: goal.at.clone(), r: goal.r * 1.9, az: 1.25, el: .55}
if (calm) eye = {...goal, at: goal.at.clone()}
let selected = null, hover = null, live = false, touched = 0
const shell = new T.LineSegments(new T.BufferGeometry(), new T.LineBasicMaterial({color: '#ffffff'})); shell.visible = false; scene.add(shell)
const outline = d => {
  shell.visible = !!d; if (!d) return
  const [x, y, z] = [d.size.x / 2 + .004, d.size.y / 2 + .004, d.size.z / 2 + .004], c = [[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z], [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]], p = []
  for (const [a, b] of [[0, 1], [1, 2], [2, 3], [3, 0], [4, 5], [5, 6], [6, 7], [7, 4], [0, 4], [1, 5], [2, 6], [3, 7]]) p.push(...c[a], ...c[b])
  shell.geometry.dispose(); shell.geometry = new T.BufferGeometry(); shell.geometry.setAttribute('position', new T.BufferAttribute(new Float32Array(p), 3)); shell.position.copy(d.at)
}
const near = d => { goal = {at: V(d.front.x + .25, d.front.y, d.front.z - .1), az: .38, el: .16, r: 2.3} }

// Failure test: one host goes dark, its VMs look for memory on the others -----------------
const say = Object.assign(document.createElement('div'), {className: 'say', hidden: true}); say.setAttribute('role', 'status')
const cubes = new T.InstancedMesh(new T.RoundedBoxGeometry(.034, .034, .034, 1, .006), new T.MeshStandardMaterial({color: '#ffffff', roughness: .35, metalness: .1}), 400)
cubes.frustumCulled = false; cubes.count = 0; scene.add(cubes)
let flights = [], clock = 0, testing = false
const recover = () => { for (const d of devices) if (d.out) { d.out = false; d.own.color.set('#ffffff'); d.own.emissive.set('#ffffff'); d.own.emissiveIntensity = .28 } flights = []; cubes.count = 0; say.hidden = true }
const size = gib => gib >= 1024 ? (gib / 1024).toFixed(1) + ' TiB' : Math.round(gib) + ' GiB'
const breakdown = d => {
  recover(); d.out = true; d.own.color.set('#5a2320'); d.own.emissive.set('#ff3b2e'); d.own.emissiveIntensity = .35
  const rest = clusterAt.get(d.c).filter(x => x !== d).map(x => ({x, free: x.mem - x.cvm - x.vms.reduce((a, b) => a + b, 0), n: 0})), lost = []
  for (const need of d.vms) { const best = rest.reduce((a, b) => b.free > (a?.free ?? -1) ? b : a, null); const fits = best && best.free >= need; if (fits) { best.free -= need; best.n++ } else lost.push(need); flights.push({to: fits ? best.x : null, slot: fits ? best.n : lost.length}) }
  flights = flights.slice(0, 400); cubes.count = flights.length; clock = 0
  const tone = data.clusters[d.c].c; flights.forEach((f, i) => cubes.setColorAt(i, new T.Color(f.to ? tone : '#ff5a4d'))); if (cubes.instanceColor) cubes.instanceColor.needsUpdate = true
  f0 = d
  say.hidden = false; say.className = 'say ' + (lost.length ? 'bad' : 'good')
  const head = document.createElement('b'); head.textContent = t.lost.replace('{0}', d.n)
  say.replaceChildren(head, !d.vms.length ? t.empty : !rest.length ? t.alone : lost.length ? t.misfit.replace('{0}', lost.length).replace('{1}', d.vms.length).replace('{2}', size(lost.reduce((a, b) => a + b, 0))) : t.fits.replace('{0}', d.vms.length).replace('{1}', size(rest.reduce((a, b) => a + b.free, 0))))
  goal = {...home(), at: V(d.rack.x, home().at.y, d.rack.z)}; goal.r = Math.max(4.2, goal.r * .8)
}
let f0 = null
const fly = () => {
  flights.forEach((f, i) => {
    const s = Math.min(1, Math.max(0, clock * .8 - i * .045)), e = s * s * (3 - 2 * s), from = f0.front, k = i % 8
    const to = f.to ? V(f.to.front.x - .2 + ((f.slot - 1) % 11) * .04, f.to.front.y, f.to.front.z + .03 + Math.floor((f.slot - 1) / 11) * .04) : V(from.x - .2 + ((f.slot - 1) % 11) * .04, .02, from.z + .4 + Math.floor((f.slot - 1) / 11) * .05)
    dummy.position.set(from.x - .18 + k * .05, from.y, from.z).lerp(to, e); dummy.position.z += Math.sin(Math.PI * e) * .55; dummy.position.y += Math.sin(Math.PI * e) * (f.to ? .18 : .05); dummy.scale.setScalar(s ? 1 : .001); dummy.rotation.y = e * 6; dummy.updateMatrix(); cubes.setMatrixAt(i, dummy.matrix); dummy.rotation.y = 0
  })
  cubes.instanceMatrix.needsUpdate = true
}

// Pointer ------------------------------------------------------------------------------------
const tip = Object.assign(document.createElement('div'), {className: 'tip', hidden: true})
const ray = e => {
  const r = canvas.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * 2 - 1, y = 1 - (e.clientY - r.top) / r.height * 2, o = camera.position, d = V(x, y, .5).unproject(camera).sub(o).normalize()
  let best = null, dist = 1e9
  for (const item of devices) {
    let near = 0, far = 1e9
    for (const k of ['x', 'y', 'z']) { const a = (item.at[k] - item.size[k] / 2 - o[k]) / d[k], b = (item.at[k] + item.size[k] / 2 - o[k]) / d[k]; near = Math.max(near, Math.min(a, b)); far = Math.min(far, Math.max(a, b)) }
    if (near <= far && near < dist) { best = item; dist = near }
  }
  return best
}
const fingers = new Map(); let travel = 0, spread = 0, middleWas = null
const wake = () => { touched = performance.now(); if (!live) { live = true; box.classList.add('live') } }
canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); fingers.set(e.pointerId, e); travel = 0; spread = 0; middleWas = null; wake() }
canvas.onpointermove = e => {
  const old = fingers.get(e.pointerId)
  if (!old) { const d = ray(e); if (d !== hover) { hover = d; canvas.classList.toggle('hot', !!d); tip.hidden = !d; if (d) { const s = document.createElement('span'); s.textContent = d.sub || (d.vms ? '' : 'HE ' + d.u); tip.replaceChildren(d.n, s) } } if (d) { const r = canvas.getBoundingClientRect(); tip.style.left = Math.min(r.width - 90, Math.max(90, e.clientX - r.left)) + 'px'; tip.style.top = Math.max(64, e.clientY - r.top) + 'px' } return }
  const dx = e.clientX - old.clientX, dy = e.clientY - old.clientY; travel += Math.abs(dx) + Math.abs(dy); fingers.set(e.pointerId, e); touched = performance.now(); tip.hidden = true; hover = null
  const pan = (x, y) => { const k = goal.r * 2 * Math.tan(camera.fov * Math.PI / 360) / canvas.clientHeight, c = Math.cos(goal.az), s = Math.sin(goal.az); goal.at.add(V(-x * k * c, y * k, x * k * s)) }
  if (fingers.size === 2) { const [a, b] = [...fingers.values()], gap = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY), m = [(a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2]; if (spread) { goal.r = Math.min(40, Math.max(.7, goal.r * spread / gap)); pan(m[0] - middleWas[0], m[1] - middleWas[1]) } spread = gap; middleWas = m } else if (e.buttons & 2 || e.shiftKey) pan(dx, dy); else { goal.az -= dx * .0055; goal.el = Math.min(1.45, Math.max(-.05, goal.el + dy * .0045)) }
}
canvas.onpointerup = canvas.onpointercancel = e => {
  fingers.delete(e.pointerId); spread = 0
  if (travel > 6 || e.type === 'pointercancel') return
  const d = ray(e)
  if (testing && d?.ref && data.sizes) { selected = d; outline(d); breakdown(d); return }
  if (d?.ref) { selected = d; outline(d); near(d); show(d.ref) } else if (d) { selected = d; outline(d); near(d) } else if (selected) { selected = null; outline(null); close() }
}
canvas.oncontextmenu = e => e.preventDefault()
canvas.addEventListener('wheel', e => { if (!live && !document.fullscreenElement) return; e.preventDefault(); touched = performance.now(); goal.r = Math.min(40, Math.max(.7, goal.r * Math.exp(e.deltaY * .0011))) }, {passive: false})
canvas.onpointerleave = () => { tip.hidden = true; hover = null }
addEventListener('pointerdown', e => { if (live && !box.contains(e.target)) { live = false; box.classList.remove('live') } })
canvas.onkeydown = e => { const k = {ArrowLeft: () => goal.az -= .15, ArrowRight: () => goal.az += .15, ArrowUp: () => goal.el = Math.min(1.45, goal.el + .1), ArrowDown: () => goal.el = Math.max(-.05, goal.el - .1), '+': () => goal.r *= .85, '-': () => goal.r *= 1.18}[e.key]; if (k) { e.preventDefault(); touched = performance.now(); k() } }

const pad = Object.assign(document.createElement('div'), {className: 'pad'})
const button = (text, run, pressed) => { const b = Object.assign(document.createElement('button'), {type: 'button', textContent: text}); if (pressed != null) b.setAttribute('aria-pressed', pressed); b.onclick = () => { touched = performance.now(); run(b) }; pad.append(b); return b }
button(t.overview, () => { goal = home(); selected = null; outline(null); if (!testing) recover() })
button(t.front, () => { goal = {...home(), az: 0, el: .03} })
button(t.top, () => { goal = {...home(), az: 0, el: 1.35} })
if (runs.some(r => !r.arc)) button(t.cables, b => { wires.visible = !wires.visible; b.setAttribute('aria-pressed', wires.visible) }, true)
if (data.sizes) button(t.test, b => { testing = !testing; b.setAttribute('aria-pressed', testing); recover(); if (testing) { goal = home(); say.hidden = false; say.className = 'say'; say.textContent = t.pick } }, false)
pad.append(Object.assign(document.createElement('span'), {className: 'gap'}))
if (box.requestFullscreen) button(t.full, () => document.fullscreenElement ? document.exitFullscreen() : box.requestFullscreen())
box.replaceChildren(canvas, say, tip, pad)

// Picture ------------------------------------------------------------------------------------
const composer = new T.EffectComposer(renderer, new T.WebGLRenderTarget(1, 1, {type: T.HalfFloatType, samples: 4}))
composer.addPass(new T.RenderPass(scene, camera)); composer.addPass(new T.UnrealBloomPass(new T.Vector2(1, 1), .2, .4, .98)); composer.addPass(new T.OutputPass())
const fit = () => { const w = box.clientWidth, h = box.clientHeight; if (!w || !h) return; const wide = camera.aspect; renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setSize(w, h, false); composer.setPixelRatio(Math.min(devicePixelRatio, 2)); composer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); if (Math.abs(wide - camera.aspect) > .05 && !selected) goal = home() }
new ResizeObserver(fit).observe(box); fit(); goal = home()
let seen = true, last = performance.now()
new IntersectionObserver(e => { seen = e.at(-1).isIntersecting }).observe(box)
const frameLoop = now => {
  requestAnimationFrame(frameLoop)
  if (!seen || document.hidden) { last = now; return }
  const dt = Math.min(.05, (now - last) / 1000); last = now; clock += dt
  const k = calm ? 1 : 1 - Math.exp(-dt * 3.4)
  if (!calm && !selected && !testing && now - touched > 9000) goal.az += dt * .045
  eye.az += (goal.az - eye.az) * k; eye.el += (goal.el - eye.el) * k; eye.r += (goal.r - eye.r) * k; eye.at.lerp(goal.at, k)
  camera.position.set(eye.at.x + Math.sin(eye.az) * Math.cos(eye.el) * eye.r, Math.max(.05, eye.at.y + Math.sin(eye.el) * eye.r), eye.at.z + Math.cos(eye.az) * Math.cos(eye.el) * eye.r); camera.lookAt(eye.at)
  if (crown && !calm) crown.rotation.y = now * .0004
  if (!calm || !packets.ready) { drive(now / 1000); packets.ready = true }
  if (flights.length) fly()
  composer.render()
}
requestAnimationFrame(frameLoop)
done({has: ref => byRef.has(ref), select: (ref, go) => { const d = byRef.get(ref); selected = d || null; outline(selected); if (d && go) { near(d); wake() } else if (d) near(d) }, test: ref => { testing = true; breakdown(byRef.get(ref)) }, view: v => { goal = {...goal, ...v} }})
} catch (error) { console.error(error); fail() }
