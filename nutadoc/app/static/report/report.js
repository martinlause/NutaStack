(() => {
  const $ = (s, root = document) => root.querySelector(s), $$ = (s, root = document) => [...root.querySelectorAll(s)]
  const {objects, t, icons} = JSON.parse($('#data').textContent)
  const el = (tag, props = {}, ...kids) => { const n = Object.assign(document.createElement(tag), props); n.append(...kids.filter(k => k != null)); return n }
  const symbol = name => { const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.innerHTML = icons[name] || icons.question; return s }
  const root = document.documentElement, side = $('.side')
  const look = {cluster: 'cluster', host: 'node', vm: 'vm', net: 'network', pc: 'prism'}
  const store = {get: k => { try { return localStorage.getItem(k) } catch { return null } }, set: (k, v) => { try { localStorage.setItem(k, v) } catch { /* private mode */ } }}

  // Theme --------------------------------------------------------------------------------
  const dark = () => root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches
  const themeButton = $('#theme'), label = () => themeButton.textContent = dark() ? t.light : t.dark
  if (store.get('nutadoc-theme')) root.dataset.theme = store.get('nutadoc-theme')
  label()
  themeButton.onclick = () => { root.dataset.theme = dark() ? 'light' : 'dark'; store.set('nutadoc-theme', root.dataset.theme); label() }
  $('#print').onclick = () => window.print()
  $('.menu').onclick = () => side.classList.toggle('open')

  // Chapters -----------------------------------------------------------------------------
  const links = new Map($$('.chapters a').map(a => [a.hash.slice(1), a]))
  const sections = $$('.section')
  const spy = () => {
    let now = sections[0]
    for (const s of sections) if (s.getBoundingClientRect().top < innerHeight * .3) now = s
    for (const [id, a] of links) { const on = now && id === now.id; if (on && !a.classList.contains('on')) a.scrollIntoView({block: 'nearest'}); a.classList.toggle('on', on); on ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current') }
  }
  let waiting = 0
  addEventListener('scroll', () => { waiting ||= requestAnimationFrame(() => { waiting = 0; spy() }) }, {passive: true})
  spy()
  const jump = target => { if (!target) return; side.classList.remove('open'); target.scrollIntoView({block: 'start'}) }
  for (const a of links.values()) a.onclick = e => { e.preventDefault(); jump(document.getElementById(a.hash.slice(1))) }

  // Tables: filter, sort, first rows only ------------------------------------------------
  const number = s => { const m = s.replace(/\s/g, '').match(/^-?\d+(?:[.,]\d+)?/); return m ? parseFloat(m[0].replace(',', '.')) : NaN }
  const address = s => /^\d+\.\d+\.\d+\.\d+/.test(s) ? s.match(/\d+/g).slice(0, 4).reduce((a, b) => a * 256 + +b, 0) : NaN
  const open = table => { $$('tr.rest', table).forEach(r => r.classList.remove('rest')); table.more?.remove(); table.more = null }
  for (const table of $$('table:not(.plain)')) {
    const body = table.tBodies[0], rows = [...body.rows], box = table.parentElement
    if (rows.length > 3) for (const [i, th] of [...table.tHead.rows[0].cells].entries()) {
      const button = el('button', {type: 'button', textContent: th.textContent, title: t.sort})
      th.replaceChildren(button)
      button.onclick = () => {
        const up = th.getAttribute('aria-sort') !== 'ascending'
        for (const other of table.tHead.rows[0].cells) other.removeAttribute('aria-sort')
        th.setAttribute('aria-sort', up ? 'ascending' : 'descending')
        const key = r => { const s = r.cells[i].textContent; const a = address(s); return Number.isNaN(a) ? number(s) : a }
        open(table)
        body.append(...[...body.rows].sort((a, b) => {
          const x = key(a), y = key(b)
          const d = Number.isNaN(x) || Number.isNaN(y) ? a.cells[i].textContent.localeCompare(b.cells[i].textContent, undefined, {numeric: true}) : x - y
          return up ? d : -d
        }))
      }
    }
    if (rows.length <= 15) continue
    rows.slice(12).forEach(r => r.classList.add('rest'))
    table.more = el('button', {type: 'button', className: 'more', textContent: t.all.replace('{0}', rows.length)})
    table.more.onclick = () => open(table)
    box.after(table.more)
    const input = el('input', {type: 'search', placeholder: t.filter}), info = el('span')
    input.setAttribute('aria-label', t.filter); info.setAttribute('role', 'status')
    input.oninput = () => {
      open(table)
      const want = input.value.trim().toLowerCase()
      let n = 0
      for (const r of body.rows) { const hit = !want || r.textContent.toLowerCase().includes(want); r.classList.toggle('miss', !hit); n += hit }
      info.textContent = want ? t.found.replace('{0}', n).replace('{1}', rows.length) : ''
    }
    box.before(el('div', {className: 'bar'}, input, info))
  }

  // Object panel -------------------------------------------------------------------------
  const drawer = $('.drawer')
  let back = null, current = ''
  const mark = ref => { $$('.hit').forEach(n => n.classList.remove('hit')); if (ref) $$(`[data-ref="${CSS.escape(ref)}"]`).forEach(n => n.classList.add('hit')) }
  const close = () => { drawer.classList.remove('open'); mark(''); current = ''; room?.select(''); back?.focus?.({preventScroll: true}) }
  let room = null
  const show = (ref, from) => {
    const o = objects[ref]
    if (!o) return
    if (!drawer.classList.contains('open')) back = document.activeElement
    current = ref
    drawer.replaceChildren(el('div', {className: 'top'}, symbol(look[o.k]), el('div', {}, el('h2', {textContent: o.n}), el('span', {textContent: t.kinds[o.k]})), Object.assign(el('button', {type: 'button', className: 'x', textContent: '✕', onclick: close}), {ariaLabel: t.close})))
    const list = el('dl')
    for (const [k, v] of o.r) list.append(el('dt', {textContent: k}), el('dd', {textContent: v}))
    drawer.append(list)
    for (const [name, refs] of o.l) {
      const known = refs.filter(r => objects[r])
      if (!known.length) continue
      const chips = el('div', {className: 'chips'})
      const fill = n => chips.replaceChildren(...known.slice(0, n).map(r => el('button', {type: 'button', textContent: objects[r].n, onclick: () => show(r)})), ...(known.length > n ? [el('button', {type: 'button', textContent: `+${known.length - n}`, onclick: () => fill(1e9)})] : []))
      fill(24)
      drawer.append(el('h3', {textContent: known.length > 1 ? `${name} (${known.length})` : name}), chips)
    }
    const go = el('div', {className: 'row'})
    if (o.s && document.getElementById(o.s)) go.append(el('button', {type: 'button', className: 'go', textContent: t.chapter, onclick: () => { if (zoom.open) zoom.close(); jump(document.getElementById(o.s)) }}))
    if (room?.has(ref) || (!room && o.k === 'host' && $('.room'))) go.append(el('button', {type: 'button', className: 'go', textContent: t.in3d, onclick: async () => { if (zoom.open) zoom.close(); $('.room').scrollIntoView({block: 'center'}); (await start3d())?.select(ref, true) }}))
    drawer.append(go)
    if (zoom.open) zoom.append(drawer); else if (document.fullscreenElement) document.fullscreenElement.append(drawer); else document.body.append(drawer)
    drawer.classList.add('open'); drawer.scrollTop = 0
    mark(ref)
    if (from !== 'room') room?.select(ref)
  }

  // Pictures: click an object, or open the picture large ---------------------------------
  const zoom = $('.zoom'), stage = $('.stage', zoom)
  let view = {x: 0, y: 0, k: 1}, picture = null
  const place = () => { picture.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.k})` }
  const fit = () => { const b = picture.viewBox.baseVal, k = Math.min((innerWidth - 40) / b.width, (innerHeight - 110) / b.height); picture.style.width = b.width + 'px'; picture.style.height = b.height + 'px'; view = {k, x: (innerWidth - b.width * k) / 2, y: 80 + Math.max(0, (innerHeight - 100 - b.height * k) / 2)}; place() }
  const scale = (f, x = innerWidth / 2, y = innerHeight / 2) => { const k = Math.min(12, Math.max(.15, view.k * f)); view.x = x - (x - view.x) * k / view.k; view.y = y - (y - view.y) * k / view.k; view.k = k; place() }
  const enlarge = (svg, title) => { picture = svg.cloneNode(true); stage.replaceChildren(picture); $('p', zoom).textContent = title; zoom.showModal(); fit() }
  const pointers = new Map(); let moved = 0, gap = 0
  stage.onpointerdown = e => { pointers.set(e.pointerId, e); moved = 0; gap = 0 }
  stage.onpointermove = e => {
    const old = pointers.get(e.pointerId); if (!old) return
    moved += Math.abs(e.clientX - old.clientX) + Math.abs(e.clientY - old.clientY)
    if (moved > 5 && !stage.hasPointerCapture(e.pointerId)) stage.setPointerCapture(e.pointerId)
    pointers.set(e.pointerId, e)
    if (pointers.size === 2) { const [a, b] = [...pointers.values()]; const d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY); if (gap) scale(d / gap, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2); gap = d } else { view.x += e.clientX - old.clientX; view.y += e.clientY - old.clientY; place() }
  }
  stage.onpointerup = stage.onpointercancel = e => { pointers.delete(e.pointerId); gap = 0 }
  stage.onclick = e => { const g = e.target.closest?.('[data-ref]'); if (g && moved < 6) follow(g.dataset.ref) }
  stage.addEventListener('wheel', e => { e.preventDefault(); scale(Math.exp(-e.deltaY * .0016), e.clientX, e.clientY) }, {passive: false})
  $('#in').onclick = () => scale(1.35); $('#out').onclick = () => scale(1 / 1.35); $('#fit').onclick = fit; $('#shut').onclick = () => zoom.close()
  $('#save').onclick = () => {
    const copy = picture.cloneNode(true), css = getComputedStyle(root)
    copy.removeAttribute('style'); copy.querySelectorAll('.hit').forEach(n => n.classList.remove('hit'))
    const text = new XMLSerializer().serializeToString(copy).replace(/var\((--k\w+),#\w+\)/g, (_, v) => css.getPropertyValue(v).trim())
    const a = el('a', {href: URL.createObjectURL(new Blob([text], {type: 'image/svg+xml'})), download: $('p', zoom).textContent.replace(/[^\p{L}\p{N}]+/gu, '-') + '.svg'})
    a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }
  zoom.onclose = () => { stage.replaceChildren(); document.body.append(drawer) }
  const follow = ref => { if (ref.startsWith('section:')) { if (zoom.open) zoom.close(); jump(document.getElementById(ref.slice(8))) } else show(ref) }
  document.addEventListener('click', e => {
    const at = e.target.closest?.('[data-ref]')
    if (at && !zoom.contains(at)) { if (at.dataset.ref.startsWith('section:') || objects[at.dataset.ref]) { e.preventDefault(); return follow(at.dataset.ref) } }
    const art = e.target.closest?.('.art')
    if (art) return enlarge($('svg', art), $('b', art.parentElement)?.textContent || '')
    if (drawer.classList.contains('open') && !drawer.contains(e.target) && !e.target.closest?.('.hits,.find,.zoom,.room') && e.target.isConnected) close()
    if (!e.target.closest?.('.hits,.find')) hits.hidden = true
  })

  // Search -------------------------------------------------------------------------------
  const input = $('.find input'), hits = $('.hits')
  const plain = s => s.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '')
  const bag = Object.entries(objects).map(([ref, o]) => ({ref, o, text: plain([o.n, ...o.r.map(r => r[1])].join(' \u0001 '))}))
  const places = []
  for (const s of sections) {
    const title = $('h2 span', s).textContent
    places.push({node: s, title, sub: '', text: plain(title), head: true})
    for (const n of $$('h3,h4,figcaption b,.prose,tbody tr', s)) { const text = n.tagName === 'TR' ? [...n.cells].map(c => c.textContent).join(' · ') : n.textContent; places.push({node: n, title: text, sub: title, text: plain(text), head: /^H/.test(n.tagName)}) }
  }
  const ip = s => /^\d{1,3}(\.\d{1,3}){3}$/.test(s) && s.split('.').every(x => +x < 256) ? s.split('.').reduce((a, b) => a * 256 + +b, 0) : null
  const inside = (value, range) => { const m = /^(\d+\.\d+\.\d+\.\d+)\/(\d+)/.exec(range); if (!m) return false; const size = 2 ** (32 - +m[2]); return Math.floor(value / size) === Math.floor(ip(m[1]) / size) }
  const marked = (text, want) => { const at = plain(text).indexOf(want); if (at < 0 || plain(text).length !== text.length) return [text.slice(0, 160)]; const from = Math.max(0, at - 40); return [(from ? '… ' : '') + text.slice(from, at), el('mark', {textContent: text.slice(at, at + want.length)}), text.slice(at + want.length, at + 120)] }
  const search = () => {
    const want = plain(input.value.trim())
    hits.hidden = want.length < 2
    if (hits.hidden) return
    hits.replaceChildren()
    const value = ip(want), rank = b => plain(b.o.n) === want ? 0 : plain(b.o.n).startsWith(want) ? 1 : plain(b.o.n).includes(want) ? 2 : 3
    const exact = bag.filter(b => b.text.includes(want)).sort((a, b) => rank(a) - rank(b) || a.o.n.localeCompare(b.o.n, undefined, {numeric: true}))
    const nets = value == null ? [] : bag.filter(b => b.o.k === 'net' && !exact.includes(b) && b.o.r.some(r => inside(value, r[1])))
    const add = (title, items) => { if (items.length) hits.append(el('h3', {textContent: title}), ...items) }
    add(t.objects, exact.slice(0, 14).map(b => { const row = b.o.r.find(r => plain(r[1]).includes(want)) || b.o.r[0]; return el('button', {type: 'button', onclick: () => { hits.hidden = true; show(b.ref) }}, symbol(look[b.o.k]), el('div', {}, el('b', {}, ...marked(b.o.n, want)), el('span', {}, `${t.kinds[b.o.k]}`, ...(row ? [` · ${row[0]}: `, ...marked(row[1], want)] : [])))) }))
    if (exact.length > 14) hits.append(el('p', {className: 'note', textContent: t.rest.replace('{0}', exact.length - 14)}))
    add(t.range, nets.slice(0, 6).map(b => el('button', {type: 'button', onclick: () => { hits.hidden = true; show(b.ref) }}, symbol('network'), el('div', {}, el('b', {textContent: b.o.n}), el('span', {textContent: b.o.r.map(r => r[1]).slice(0, 3).join(' · ')})))))
    add(t.places, places.filter(p => p.text.includes(want)).sort((a, b) => b.head - a.head).slice(0, 12).map(p => el('button', {type: 'button', onclick: () => { hits.hidden = true; const table = p.node.closest('table'); if (table) open(table); jump(p.node); if (p.node.tagName === 'TR') { p.node.scrollIntoView({block: 'center'}); p.node.animate([{background: 'var(--accent)'}, {background: 'transparent'}], 1400) } }}, symbol('question'), el('div', {}, el('b', {}, ...marked(p.title, want)), el('span', {textContent: p.sub})))))
    $$('button svg', hits).forEach((s, i) => { if (i >= Math.min(14, exact.length) + Math.min(6, nets.length)) s.innerHTML = icons.files })
    if (!hits.children.length) hits.append(el('p', {className: 'note', textContent: t.nothing}))
  }
  input.oninput = search; input.onfocus = search
  const step = (e, d) => { const all = $$('button', hits), i = all.indexOf(document.activeElement) + d; e.preventDefault(); i < 0 ? input.focus() : all[Math.min(i, all.length - 1)]?.focus() }
  for (const box of [input, hits]) box.addEventListener('keydown', e => { if (hits.hidden) return; if (e.key === 'ArrowDown') step(e, 1); if (e.key === 'ArrowUp') step(e, -1); if (e.key === 'Enter' && e.target === input) $('button', hits)?.click() })
  addEventListener('keydown', e => {
    if (e.key === 'Escape') { if (!hits.hidden) { hits.hidden = true; input.blur() } else if (drawer.classList.contains('open')) { if (zoom.open) e.preventDefault(); close() } }
    if (e.key === '/' && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) { e.preventDefault(); input.focus() }
  })

  // 3D room, started on demand ------------------------------------------------------------
  let starting = null
  const start3d = () => starting ||= new Promise(done => {
    const box = $('.room')
    if (!box) return done(null)
    window.nutadocRoom = {box, data: JSON.parse($('#room-data').textContent), t, show: ref => show(ref, 'room'), close, done: r => { room = r; done(r) }, fail: () => { $('.start', box)?.replaceChildren(el('b', {textContent: t.no3d})); done(null) }}
    const code = el('script', {type: 'module', textContent: $('#three').textContent})
    code.onerror = window.nutadocRoom.fail
    document.body.append(code)
  })
  $('.room .start')?.addEventListener('click', start3d, {once: true})
})()
