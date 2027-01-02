// Dæmon: the floors, the rules of their rooms, and what can be found there.
import { overlaps, parseChannel } from './flow-game.js'

/**
 * The floors. `place` is a look in flow-crypt-look.js, `foes` who lives there and how often, `services` how many cloaked
 * figures come per room, `burnt` how many lines of the codex are missing until the scroll is found.
 */
export const DEPTHS = [
  {key:'crypt',place:'crypt',tone:'#ffb45a',seed:3,rooms:4,level:1,product:/AOS/,foes:[['bug',5],['zombie',4]],services:5,burnt:0,pack:11,
    name:['Gruft der Altsysteme','Crypt of legacy systems'],topic:'AOS',facts:['Der Archivar','The Archivist'],
    text:['Hier ruhen Server, die nie jemand abgeschaltet hat. Manche ruhen nicht.','Servers rest here that nobody ever switched off. Some do not rest.'],
    boss:{kind:'zombie',size:2.3,name:['Der Archivar','The Archivist'],life:2800,moves:['slam','summon'],calls:'zombie',say:['Was willst du hier? Ich habe noch alles. Alles!','What do you want here? I still have everything. Everything!']}},
  {key:'frost',place:'frost',tone:'#8fd6ff',seed:4,rooms:4,level:3,product:/AHV|Prism Central/,foes:[['zombie',3],['imp',3],['brute',1]],services:6,burnt:0,pack:14,
    name:['Kammern der kalten Daten','Chambers of cold data'],topic:'AHV',facts:['Kryptos','Kryptos'],
    text:['Alles ist eingefroren und verschlüsselt. Der Schlüssel kostet, sagt er.','Everything is frozen and encrypted. The key has its price, he says.'],
    boss:{kind:'brute',size:1.65,name:['Kryptos, der Verschlüssler','Kryptos the Encryptor'],life:6500,moves:['slam','ring','charge'],calls:'imp',tint:[.5,.85,1.3,.7],say:['Deine Dateien gehören jetzt mir. Zahl, oder friere!','Your files are mine now. Pay, or freeze!']}},
  {key:'cables',place:'cables',tone:'#9dff6a',seed:11,rooms:4,level:5,product:/LCM/,foes:[['bug',4],['fork',3],['imp',2]],services:6,burnt:1,pack:16,
    name:['Katakomben der Kabel','Catacombs of cables'],topic:'LCM',facts:['Die Fork-Bombe','The fork bomb'],
    text:['Niemand weiß, wohin diese Kabel führen. Etwas vermehrt sich in ihnen.','Nobody knows where these cables lead. Something is multiplying in them.'],
    boss:{kind:'fork',size:3,name:['Die Fork-Bombe','The Fork Bomb'],life:11000,moves:['slam','ring'],calls:'bug',splits:2,say:[':(){ :|:& };:',':(){ :|:& };:']}},
  {key:'forge',place:'forge',tone:'#ff7a3a',seed:5,rooms:5,level:7,product:/Prism Central|AOS/,foes:[['imp',3],['brute',2],['daemon',1],['bug',3]],services:7,burnt:2,pack:18,
    name:['Schmiede der Daemons','Forge of daemons'],topic:'Prism Central',facts:['Der Schmied','The Smith'],
    text:['Hier werden sie gemacht: Dienste mit Hörnern, mit vollen Rechten und ohne Passwort.','This is where they are made: services with horns, with full rights and no password.'],
    boss:{kind:'daemon',size:1.9,name:['Der Schmied','The Smith'],life:17000,moves:['ring','slam','charge','summon'],calls:'imp',say:['Ich starte sie schneller, als du sie beenden kannst.','I start them faster than you can kill them.']}},
  {key:'abyss',place:'abyss',tone:'#ff3a6a',seed:9,rooms:5,level:9,product:null,foes:[['daemon',2],['brute',2],['fork',2],['zombie',2],['imp',2]],services:8,burnt:2,pack:20,
    name:['Port 0','Port 0'],topic:['Alle Regeln','All rules'],facts:['Root','Root'],
    text:['Der Port, den es nicht geben darf. Dahinter wartet der, dem alles gehört.','The port that must not exist. Behind it waits the one who owns everything.'],
    boss:{kind:'daemon',size:2.9,name:['Root, Herr aller Prozesse','Root, lord of all processes'],life:24000,moves:['ring','slam','summon','charge'],calls:'daemon',guard:true,tint:[1.3,.35,.75,.5],say:['Du bist nicht in der sudoers-Datei. Dieser Vorfall wird gemeldet.','You are not in the sudoers file. This incident will be reported.']}}
]

/* Rules */

const USUAL = ['TCP 21','TCP 23','TCP 25','TCP 445','TCP 1433','TCP 3306','TCP 3389','TCP 4444','TCP 5900','TCP 6667','TCP 8080','UDP 69','UDP 161','UDP 1900']
const mix = list => { const out = [...list]; for(let i=out.length-1;i>0;i--){ const j = Math.floor(Math.random()*(i+1)); [out[i],out[j]] = [out[j],out[i]] } return out }
/**
 * Gives every room a way of the matrix. `allowedFor(link)` are all ports that are allowed there, `rowOf(link,port)` the rule.
 * A codex is {link,from,to,lines:[{channel,row,known}],wrong:[…]}; `wrong` are ports that no rule allows on this way.
 */
export function writeCodex({links,allowedFor,rowOf,depth,rooms}){
  const ways = links.map(link=>({link,ports:[...new Set(allowedFor(link))]})).filter(({link,ports})=>link.a.id!==link.b.id&&ports.some(parseChannel)&&ports.every(p=>parseChannel(p)||/^ICMP$/i.test(p)))
  const weight = ({link,ports}) => (depth.product&&![...link.ports].some(p=>depth.product.test(rowOf(link,p)?.Product||''))?3:0)+(ports.length>9?4:0)+(ports.length<2?1.5:0)+Math.random()
  const list = ways.map(w=>[weight(w),w]).sort((a,b)=>a[0]-b[0]).map(([,w])=>w)
  if(!list.length) return []
  const everywhere = [...new Set([...ways.flatMap(w=>w.ports),...USUAL])].filter(parseChannel)
  return Array.from({length:rooms},(_,i)=>{
    const {link,ports} = list[i%list.length], allowed = ports.filter(parseChannel), no = name => !ports.some(rule=>overlaps(rule,name))
    const other = allowed.map(name=>{ const c = parseChannel(name); return `${c.protocol==='TCP'?'UDP':'TCP'} ${c.from}` })
    const lines = ports.map(channel=>({channel,row:rowOf(link,channel),known:true})).sort((a,b)=>(parseChannel(a.channel)?.from??0)-(parseChannel(b.channel)?.from??0)||a.channel.localeCompare(b.channel))
    // Some pages are burnt, but never all of them and never in the last room.
    if(i<rooms-1) for(const line of mix(lines).slice(0,Math.min(depth.burnt,lines.length-1))) line.known = false
    return {link,from:link.a.name,to:link.b.name,lines,allowed,wrong:mix([...new Set([...mix(everywhere.filter(no)).slice(0,10),...mix(other.filter(no)).slice(0,5)])])}
  })
}
/** Who comes to the altar of a room: {channel, good}. Never more than two of a kind in a row. */
export function procession(codex,count){
  const out = [], good = mix(codex.allowed), bad = [...codex.wrong]
  for(let i=0;i<count;i++){
    const last = out.slice(-2), same = last.length===2&&last[0].good===last[1].good
    const want = bad.length?same?!last[1].good:i===0||Math.random()<.5:true
    const list = want?good:bad, channel = list[i%list.length], c = parseChannel(channel)
    out.push({good:want,channel:c.to>c.from?`${c.protocol} ${c.from+Math.floor(Math.random()*(c.to-c.from+1))}`:channel})
  }
  return out
}

/* Loot */

export const SLOTS = ['weapon','shield','helm','armour','boots','ring']
export const RARITY = ['#c9ced3','#6f9bff','#ffd84a','#ff8a2a']
export const SLOT_NAMES = {weapon:['Waffe','Weapon'],shield:['Schild','Shield'],helm:['Helm','Helmet'],armour:['Rüstung','Armour'],boots:['Stiefel','Boots'],ring:['Ring','Ring']}
const BASES = {
  weapon:[['Patchkabel-Klinge','Patch cable blade'],['Crimpzange','Crimping tool'],['Glasfaser-Degen','Fibre rapier'],['Serverschiene','Server rail']],
  shield:[['Paketfilter','Packet filter'],['Proxy-Schild','Proxy shield'],['DMZ-Schild','DMZ shield']],
  helm:[['Admin-Helm','Admin helmet'],['Lüfterhaube','Fan hood'],['Nachtschicht-Kapuze','Night shift hood']],
  armour:[['Kettenhemd aus Jumpern','Mail of jumpers'],['Kapuzenpanzer','Hooded plate'],['19-Zoll-Harnisch','19 inch cuirass']],
  boots:[['Doppelboden-Stiefel','Raised floor boots'],['ESD-Schuhe','ESD shoes'],['Außendienst-Sohlen','Field service soles']],
  ring:[['Token-Ring','Token ring'],['Siegelring der CA','Signet ring of the CA'],['Schleifenring','Loop ring']]
}
// What a thing can do: [name after it, text, smallest, largest per level]
export const POWERS = {
  damage:[['des Root','of root'],['% Schaden','% damage'],6,2.6],life:[['der Redundanz','of redundancy'],[' Leben',' life'],8,4.5],mana:[['der Bandbreite','of bandwidth'],[' Bandbreite',' bandwidth'],6,2.6],
  crit:[['des Portscans','of the port scan'],['% kritische Treffer','% critical hits'],3,.9],speed:[['der geringen Latenz','of low latency'],['% Angriffstempo','% attack speed'],4,1.1],fire:[['der Feuerwand','of the firewall'],['% Feuerschaden','% fire damage'],8,3],
  regen:[['des Backups','of the backup'],[' Leben je Treffer',' life per hit'],1,.35],guard:[['der Härtung','of hardening'],['% weniger Schaden','% less damage'],3,.8]
}
const FITS = {weapon:['damage','crit','speed','regen'],shield:['guard','life','fire'],helm:['life','mana','crit'],armour:['life','guard','regen'],boots:['speed','life','mana'],ring:['damage','fire','crit','mana']}
// The rare ones with a name have a power of their own.
export const LEGENDS = {
  sudo:{slot:'weapon',name:['sudo','sudo'],text:['Streckt geschwächte Gegner sofort nieder.','Fells weakened enemies at once.']},
  deny:{slot:'shield',name:['Default Deny','Default Deny'],text:['Die Feuerwand ist länger und brennt länger.','The firewall is longer and burns longer.']},
  white:{slot:'helm',name:['White Hat','White Hat'],text:['Ein False Positive kostet kein Leben mehr.','A false positive no longer costs life.']},
  trust:{slot:'armour',name:['Zero Trust','Zero Trust'],text:['Ein Viertel weniger Schaden, von jedem.','A quarter less damage, from everybody.']},
  path:{slot:'boots',name:['Fast Path','Fast Path'],text:['Der Ausfallschritt ist doppelt so schnell wieder bereit.','The dash is ready again twice as fast.']},
  token:{slot:'ring',name:['Der eine Token-Ring','The one token ring'],text:['Ein Ring, sie alle zu routen: Zauber kosten ein Viertel weniger.','One ring to route them all: spells cost a quarter less.']}
}
const WORTH = {damage:1.6,life:.7,mana:.5,crit:2.4,speed:1.9,fire:.9,regen:5,guard:2.6}
let number = 1
/** Makes a thing. `luck` moves the chances towards the rare ones, `least` is the lowest rarity. */
export function forge(level,{luck=0,least=0,owned=[]}={}){
  const roll = Math.random()*100-luck, legends = Object.entries(LEGENDS).filter(([key])=>!owned.includes(key))
  const rarity = Math.max(least,roll<4&&legends.length?3:roll<17?2:roll<52?1:0)
  const legend = rarity===3&&legends.length?legends[Math.floor(Math.random()*legends.length)]:null
  const slot = legend?legend[1].slot:SLOTS[Math.floor(Math.random()*SLOTS.length)], base = BASES[slot][Math.floor(Math.random()*BASES[slot].length)]
  const powers = mix(FITS[slot]).slice(0,[1,2,3,4][rarity]), stats = {}
  // A weapon always hurts, and armour always protects.
  const main = {weapon:'damage',shield:'guard',armour:'life'}[slot]
  if(main&&!powers.includes(main)) powers[0] = main
  for(const key of powers){ const [,,least_,more] = POWERS[key]; stats[key] = Math.round((least_+more*level)*(.75+Math.random()*.4)*(1+rarity*.14)*10)/10; if(key!=='regen') stats[key] = Math.round(stats[key]) }
  const end = POWERS[powers.find(p=>p!==main)||powers[0]][0]
  return {id:`${Date.now().toString(36)}${number++}`,slot,rarity,level,stats,legend:legend?.[0]||'',
    name:legend?legend[1].name:rarity?[`${base[0]} ${end[0]}`,`${base[1]} ${end[1]}`]:base,worth:Math.round(Object.entries(stats).reduce((n,[k,v])=>n+v*WORTH[k],0)+(legend?40:0))}
}

/* The knight: kept in this browser */

const KEY = 'nutaflow_daemon_hero'
let kept = null
export const freshHero = () => ({level:1,xp:0,gear:{},bag:[]})
export function loadHero(){
  try { const found = JSON.parse(localStorage.getItem(KEY)); if(found&&Number.isFinite(found.level)&&found.gear&&Array.isArray(found.bag)) return {...freshHero(),...found} } catch { /* Storage can be disabled. */ }
  return kept||freshHero()
}
export function saveHero(hero){ kept = {level:hero.level,xp:hero.xp,gear:hero.gear,bag:hero.bag}; try { localStorage.setItem(KEY,JSON.stringify(kept)) } catch { /* Storage can be disabled. */ } }
export const need = level => Math.round(70*level**1.45)
/** What the knight can do with everything he wears. */
export function powersOf(hero){
  const sum = {damage:0,life:0,mana:0,crit:5,speed:0,fire:0,regen:0,guard:0}, legends = new Set()
  for(const item of Object.values(hero.gear)) if(item){ for(const [k,v] of Object.entries(item.stats)) sum[k] += v; if(item.legend) legends.add(item.legend) }
  return {...sum,legends,most:100+14*(hero.level-1)+sum.life,well:100+4*(hero.level-1)+sum.mana,blow:(13+3.4*(hero.level-1))*(1+sum.damage/100),guard:Math.min(60,sum.guard)}
}
