// The levels of both games: what they are called, what they ask for, how somebody did in them, and the page to choose one.
// The city has shifts with their own weather, the walkthrough has episodes named after ports. Every level leans on one part of the matrix.

/** Firewall City. `mood` names the light in flow-city.js, `product` the rules that come first, `start` a junction and the next one. */
export const SHIFTS = [
  {key:'night',mood:'night',tone:'#ffb03a',orders:4,ttl:190,plan:['flood','reset'],product:/AOS/,start:['R0','A'],grip:1,traffic:1,
    name:['Nachtschicht','Night shift'],topic:'AOS',
    text:['Regen, leere Straßen und ein Botnetz. Zum Warmwerden.','Rain, empty streets and a botnet. A gentle start.'],
    talk:['Hier Ziggy, Zentrale. Die Firewall hat drei Tore, jedes mit einem Port. Nur das mit dem freigegebenen Port geht auf.','Ziggy here, dispatch. The firewall has three gates, each with a port. Only the one with the allowed port opens.']},
  {key:'harbour',mood:'fog',tone:'#6affc0',orders:5,ttl:200,plan:['mitm','phish','flood'],product:/LCM/,start:['R2','R3'],grip:1,traffic:.7,
    name:['Nebel im Hafen','Fog in the harbour'],topic:'LCM',
    text:['Updates kommen per Schiff. Wer im Nebel funkt, lügt vielleicht.','Updates arrive by ship. Whoever calls from the fog may be lying.'],
    talk:['Die Updates sind im Hafen, und keiner sieht etwas. Trau im Nebel nur den Schildern an den Toren.','The updates are in the harbour, and nobody sees a thing. In this fog trust only the signs at the gates.']},
  {key:'rush',mood:'gold',tone:'#ff9d5c',orders:5,ttl:175,plan:['flood','reset','phish'],product:/Prism Central/,start:['R10','R11'],grip:1.08,traffic:1.9,
    name:['Goldene Stunde','Golden hour'],topic:'Prism Central',
    text:['Trockene Straßen, tiefe Sonne und Feierabendverkehr.','Dry streets, a low sun and everybody on the way home.'],
    talk:['Feierabend! Alle wollen gleichzeitig zu Prism Central. Fahr dicht vorbei, das füllt dein Nitro.','Rush hour! Everybody wants to get to Prism Central. Pass them closely, that fills your nitro.']},
  {key:'snow',mood:'snow',tone:'#a9d2ff',orders:5,ttl:215,plan:['ransom','reset','ransom'],product:/AHV/,start:['R7','R8'],grip:.52,traffic:.75,
    name:['Kaltstart','Cold start'],topic:'AHV',
    text:['Schneesturm. Die Reifen rutschen, und Ransomware friert alles ein.','A snowstorm. The tyres slip, and ransomware freezes everything.'],
    talk:['Die Hosts booten kalt. Brems früh und lenk sanft, auf Schnee greift hier gar nichts.','The hosts are on a cold start. Brake early and steer gently, nothing grips on this snow.']},
  {key:'blackout',mood:'blackout',tone:'#ff5a6e',orders:6,ttl:190,plan:['flood','ransom','mitm','reset','phish'],boss:true,product:null,start:['R0','A'],grip:1,traffic:.6,
    name:['Blackout','Blackout'],topic:['Alle Regeln','All rules'],
    text:['Ein Zero-Day hat die Stadt abgeschaltet. Jede Firewall bringt ein Viertel zurück ans Netz.','A zero-day has switched off the city. Every firewall brings a quarter back on the grid.'],
    talk:['Die ganze Stadt ist dunkel. Jede Firewall, die du schaffst, bringt ein Viertel zurück. Irgendwo da draußen wartet der Zero-Day.','The whole city is dark. Every firewall you pass brings a quarter back. The zero-day is waiting out there somewhere.']}
]

const kept = {}   // where storage is disabled the stars last as long as the page
const read = key => { try { return JSON.parse(localStorage.getItem(key))||kept[key]||{} } catch { return kept[key]||{} } }
/** What somebody has reached in the levels of a game: {key: {score, stars, rank}}. It stays in this browser. */
export function createProgress(key){
  return {
    of:name=>read(key)[name]||{score:0,stars:0,rank:''},
    /** Keeps the best of every kind. Returns whether the score is a new best one. */
    note(name,{score,stars=0,rank=''}){
      const all = read(key), old = all[name]||{score:0,stars:0,rank:''}, record = score>old.score
      all[name] = {score:Math.max(score,old.score),stars:Math.max(stars,old.stars),rank:record?rank:old.rank}
      kept[key] = all
      try { localStorage.setItem(key,JSON.stringify(all)) } catch { /* Storage can be disabled. */ }
      return record
    },
    stars:levels=>levels.reduce((sum,l)=>sum+(read(key)[l.key]?.stars||0),0)
  }
}
/** Three stars for a clean run, two for a good one, one for arriving. */
export const starsOf = share => share>=.86?3:share>=.6?2:1

const STAR = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.4l2.9 6.2 6.8.8-5 4.6 1.3 6.7L12 17.4l-6 3.3 1.3-6.7-5-4.6 6.8-.8z"/></svg>'
export function starRow(count,label){
  const row = document.createElement('span')
  row.className = 'level-stars'
  row.setAttribute('role','img')
  row.setAttribute('aria-label',label)
  row.innerHTML = STAR.repeat(3)
  ;[...row.children].forEach((star,i)=>star.classList.toggle('on',i<count))
  return row
}

/**
 * The page to choose a level. `host` holds it, `pictures` is the folder of the pictures, `run` starts a level.
 * Arrow keys walk through the cards, Enter starts one, Escape closes the page.
 */
export function createChooser({host,t,levels,progress,pictures,run,closed}){
  const node = document.createElement('section')
  node.className = 'levels'
  node.hidden = true
  node.setAttribute('role','dialog')
  node.setAttribute('aria-modal','true')
  node.innerHTML = '<div class="levels-head"><div><h2></h2><p></p></div><span class="levels-sum"></span></div><div class="levels-list"></div><div class="levels-more"></div>'
  host.append(node)
  const say = text => Array.isArray(text)?t(...text):text
  const list = node.querySelector('.levels-list')
  let at = 0
  function fill(title,text,more){
    node.querySelector('h2').textContent = title
    node.querySelector('.levels-head p').textContent = text
    node.setAttribute('aria-label',title)
    const sum = progress.stars(levels)
    node.querySelector('.levels-sum').replaceChildren(starRow(0,''),`${sum} / ${levels.length*3}`)
    node.querySelector('.levels-sum').title = t(`${sum} von ${levels.length*3} Sternen`,`${sum} of ${levels.length*3} stars`)
    // The first level without a star is the next one to try.
    const next = levels.findIndex(l=>!progress.of(l.key).stars)
    list.replaceChildren(...levels.map((level,i)=>{
      const card = document.createElement('button'), best = progress.of(level.key)
      card.type = 'button'
      card.className = 'level'
      card.dataset.level = level.key
      card.style.setProperty('--tone',level.tone)
      card.style.setProperty('--picture',`url("${pictures}/${level.key}.webp")`)
      const add = (tag,name,...content) => { const part = document.createElement(tag); part.className = name; part.append(...content); card.append(part); return part }
      add('span','level-picture')
      add('span','level-number',say(level.number)||String(i+1))
      if(i===next) add('span','level-next',t('Als Nächstes','Up next'))
      add('strong','level-name',say(level.name))
      add('span','level-text',say(level.text))
      add('span','level-facts',...[say(level.topic),say(level.facts)||t(`${level.orders} Aufträge`,`${level.orders} orders`)].map(fact=>{ const chip = document.createElement('i'); chip.textContent = fact; return chip }))
      const foot = add('span','level-foot',starRow(best.stars,t(`${best.stars} von 3 Sternen`,`${best.stars} of 3 stars`)))
      foot.append(best.score?`${best.score} ${t('Punkte','points')}`:t('Neu','New'))
      card.onclick = () => { hide(); run(level.key) }
      card.onfocus = () => { at = i }
      return card
    }))
    node.querySelector('.levels-more').replaceChildren(...more.map(([name,act])=>{
      const button = document.createElement('button')
      button.type = 'button'
      button.textContent = name
      button.onclick = () => { hide(); act() }
      return button
    }))
    at = next<0?0:next
  }
  function hide(){ if(node.hidden) return; node.hidden = true; closed?.() }
  node.onkeydown = e => {
    const step = {ArrowRight:1,ArrowDown:1,ArrowLeft:-1,ArrowUp:-1}[e.key]
    if(step&&list.contains(document.activeElement)){ list.children[(at+step+levels.length)%levels.length].focus(); e.preventDefault() }
    if(e.key==='Escape'){ hide(); e.preventDefault() }
    // Nothing behind the page hears the keys.
    e.stopPropagation()
  }
  return {
    get open(){return !node.hidden},
    show(title,text,more=[]){ fill(title,text,more); node.hidden = false; list.children[at].focus({preventScroll:true}); list.children[at].scrollIntoView({block:'nearest',inline:'nearest'}) },
    hide
  }
}
