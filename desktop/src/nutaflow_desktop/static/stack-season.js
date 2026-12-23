(() => {
function init(){
if(!document.querySelector('.stack-more-menu')||window.StackSeason)return;

/* NutaStack Saison-Effekte: kleine Partikel-Gags nach Datum (Schnee, Laub, Feuerwerk ...). Nur Deko:
   Canvas ohne Mausereignisse, bleibt unter Kopfzeile und Dialogen, pausiert im Hintergrund-Tab, aus bei reduzierter Bewegung.
   Vorschau: Adresse mit ?season=snow|leaves|halloween|fireworks|hearts|easter|petals|confetti|fireflies|stars */
(function () {
  'use strict';
  var KEY = 'nutastack_season';
  try {if(localStorage.getItem(KEY)===null)localStorage.setItem(KEY,localStorage.getItem('nutaflow_season')||'off')}catch{}

  var LANGS = { de: 1, en: 1, zh: 1 };
  function lang() { try { var l = window.NutaStackLanguage?.get() || localStorage.getItem('nutastack_lang') || localStorage.getItem('nutaflow_lang'); return LANGS[l] ? l : (l ? 'en' : 'de'); } catch (e) { return 'de'; } }
  function pick(o) {
    var code = window.NutaStackLanguage?.get() || lang();
    return o[code] || window.suiteText?.(o.de, o.en, code) || o.en;
  }

  function easter(y) {
    var a = y % 19, b = Math.floor(y / 100), c = y % 100, d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25),
      g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4,
      l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451),
      mo = Math.floor((h + l - 7 * m + 114) / 31), da = ((h + l - 7 * m + 114) % 31) + 1;
    return new Date(y, mo - 1, da);
  }
  function dayDiff(d, ref) { return Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - ref) / 86400000); }
  function lastFriday(y, m) { var d = new Date(y, m + 1, 0); while (d.getDay() !== 5) d.setDate(d.getDate() - 1); return d; }

  var T = {
    xmas: { de: 'Frohe Weihnachten', en: 'Merry Christmas', zh: '圣诞快乐' },
    advent: { de: 'Schöne Adventszeit', en: 'Happy holidays', zh: '节日快乐' },
    newyear: { de: 'Frohes neues Jahr', en: 'Happy New Year', zh: '新年快乐' },
    winter: { de: 'Winterzeit', en: 'Winter time', zh: '冬日时光' },
    valentine: { de: 'Alles Liebe zum Valentinstag', en: 'Happy Valentine’s Day', zh: '情人节快乐' },
    carnival: { de: 'Helau und Alaaf', en: 'Happy carnival', zh: '狂欢节快乐' },
    easter: { de: 'Frohe Ostern', en: 'Happy Easter', zh: '复活节快乐' },
    spring: { de: 'Frühlingsgefühle', en: 'Spring is here', zh: '春天来了' },
    may4: { de: 'May the 4th be with you', en: 'May the 4th be with you', zh: 'May the 4th be with you' },
    sysadmin: { de: 'Happy SysAdmin Day – Danke fürs Betreiben!', en: 'Happy SysAdmin Day – thanks for keeping it running!', zh: '系统管理员日快乐' },
    summer: { de: 'Sommer, Sonne, Rechenzentrum', en: 'Summer vibes', zh: '夏日愉快' },
    autumn: { de: 'Goldener Herbst', en: 'Golden autumn', zh: '金色的秋天' },
    halloweenWeek: { de: 'Gruselige Woche', en: 'Spooky season', zh: '万圣节季' },
    halloween: { de: 'Happy Halloween', en: 'Happy Halloween', zh: '万圣节快乐' },
    martin: { de: 'Martinstag – Laternen leuchten', en: 'St. Martin’s Day', zh: '圣马丁节' },
    eleven: { de: '11.11. – die Narren sind los', en: '11.11. – carnival begins', zh: '狂欢季开始' }
  };

  function plan(d) {
    var y = d.getFullYear(), m = d.getMonth() + 1, day = d.getDate(), md = m * 100 + day;
    var es = easter(y), toE = dayDiff(d, es);
    if (md === 1231 || md === 101) return { fx: [['fireworks', 1], ['snow', .4]], g: 'newyear' };
    if (md >= 1224 && md <= 1226) return { fx: [['snow', 1.4]], g: 'xmas' };
    if (md >= 1201) return { fx: [['snow', 1]], g: 'advent' };
    if (md <= 106) return { fx: [['snow', 1]], g: 'newyear' };
    if (md >= 212 && md <= 214) return { fx: [['hearts', 1]], g: 'valentine' };
    if (toE >= -52 && toE <= -47) return { fx: [['confetti', 1]], g: 'carnival' };
    if (toE >= -2 && toE <= 1) return { fx: [['easter', 1], ['petals', .4]], g: 'easter' };
    if (md === 504) return { fx: [['stars', 1]], g: 'may4' };
    var lf = lastFriday(y, 6);
    if (m === 7 && day === lf.getDate()) return { fx: [['confetti', 1]], g: 'sysadmin' };
    if (md === 1111) return { fx: [['confetti', .8], ['fireflies', .6]], g: 'eleven' };
    if (md === 1110) return { fx: [['fireflies', 1.2], ['leaves', .5]], g: 'martin' };
    if (md >= 1025 && md <= 1101) return { fx: [['halloween', 1]], g: md === 1031 ? 'halloween' : 'halloweenWeek' };
    if (md >= 923 && md <= 1130) return { fx: [['leaves', 1]], g: 'autumn' };
    if (md >= 621 && md <= 922) return { fx: [['fireflies', 1]], g: 'summer' };
    if (md >= 320 && md <= 620) return { fx: [['petals', 1]], g: 'spring' };
    return { fx: [['snow', .45]], g: 'winter' };
  }
  var PREVIEW = { snow: ['advent', [['snow', 1]]], leaves: ['autumn', [['leaves', 1]]], halloween: ['halloween', [['halloween', 1]]],
    fireworks: ['newyear', [['fireworks', 1]]], hearts: ['valentine', [['hearts', 1]]], easter: ['easter', [['easter', 1], ['petals', .4]]],
    petals: ['spring', [['petals', 1]]], confetti: ['carnival', [['confetti', 1]]], fireflies: ['summer', [['fireflies', 1]]], stars: ['may4', [['stars', 1]]] };

  var cur = null; // {fx, g}
  var qs = ''; try { qs = new URLSearchParams(location.search).get('season') || ''; } catch (e) { }
  if (qs && PREVIEW[qs]) cur = { fx: PREVIEW[qs][1], g: PREVIEW[qs][0], preview: true };
  else cur = plan(new Date());

  const root = document.documentElement;
  const grinch = () => root.hasAttribute('data-grinch');
  function enabled() {
    if (grinch()) return false;
    try { return localStorage.getItem(KEY) !== 'off'; } catch (e) { return false; }
  }
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const reduced = () => window.StackMotion?.calm() ?? motion.matches;
  function light() { return root.dataset.theme === 'light'; }

  // ---- Partikel ----
  var cv = document.createElement('canvas'), ctx = cv.getContext('2d');
  cv.setAttribute('aria-hidden', 'true');
  cv.style.cssText = 'position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:6;';
  var W = 0, H = 0, DPR = 1, parts = [], rockets = [], lastT = 0, raf = 0, running = false, nextRocket = 0;
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function resize() {
    DPR = Math.min(window.devicePixelRatio || 1, 1.5);
    W = window.innerWidth; H = window.innerHeight;
    cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    seed();
  }
  var COLORS = {
    leaves: ['#e07b39', '#c9482c', '#d9a441', '#9a5b2b', '#b5651d', '#c8a23a'],
    petals: ['#f9b5c9', '#ffd1dc', '#f58fb0', '#fde2ea'],
    confetti: ['#2dd4bf', '#38bdf8', '#a78bfa', '#f472b6', '#fbbf24', '#f87171', '#34d399'],
    hearts: ['#f43f5e', '#fb7185', '#ec4899', '#f9a8d4', '#e11d48'],
    eggs: ['#f9a8d4', '#fde68a', '#a7f3d0', '#bae6fd', '#ddd6fe', '#fdba74']
  };
  function count(base, cap, dens) { return Math.max(6, Math.min(cap, Math.round(W * H / base * dens))); }
  function make(type, dens, init) {
    var p = { t: type, x: rnd(0, W), y: init ? rnd(-20, H) : rnd(-60, -10), ph: rnd(0, 6.28), rot: rnd(0, 6.28) };
    switch (type) {
      case 'snow': p.r = rnd(1.1, 3.8); p.vy = 18 + p.r * 11; p.vx = rnd(-8, 8); p.sw = rnd(10, 26); p.arm = p.r > 3; break;
      case 'leaves': p.r = rnd(6, 11); p.vy = rnd(34, 70); p.vx = rnd(-14, 14); p.sw = rnd(24, 46); p.spin = rnd(-1.6, 1.6); p.c = COLORS.leaves[(Math.random() * 6) | 0]; break;
      case 'petals': p.r = rnd(3.5, 6); p.vy = rnd(22, 44); p.vx = rnd(-10, 14); p.sw = rnd(18, 36); p.spin = rnd(-2, 2); p.c = COLORS.petals[(Math.random() * 4) | 0]; break;
      case 'confetti': p.w = rnd(5, 9); p.h = rnd(3, 6); p.vy = rnd(50, 120); p.vx = rnd(-20, 20); p.sw = rnd(12, 30); p.spin = rnd(-6, 6); p.c = COLORS.confetti[(Math.random() * 7) | 0]; break;
      case 'hearts': p.y = init ? rnd(0, H) : H + 20; p.r = rnd(7, 15); p.vy = -rnd(26, 60); p.vx = rnd(-6, 6); p.sw = rnd(10, 22); p.c = COLORS.hearts[(Math.random() * 5) | 0]; break;
      case 'eggs': p.r = rnd(9, 14); p.vy = rnd(24, 48); p.vx = rnd(-8, 8); p.sw = rnd(14, 26); p.spin = rnd(-.8, .8); p.c = COLORS.eggs[(Math.random() * 6) | 0]; p.c2 = COLORS.eggs[(Math.random() * 6) | 0]; break;
      case 'fireflies': p.y = rnd(0, H); p.r = rnd(1.6, 3.2); p.vx = rnd(-12, 12); p.vy = rnd(-12, 12); p.ph = rnd(0, 6.28); p.sp = rnd(.8, 1.8); break;
      case 'orbs': p.y = rnd(0, H); p.r = rnd(10, 26); p.vx = rnd(-9, 9); p.vy = rnd(-14, -4); p.ph = rnd(0, 6.28); break;
      case 'bats': p.dir = Math.random() < .5 ? 1 : -1; p.x = p.dir > 0 ? rnd(-400, -20) : W + rnd(20, 400); p.y = rnd(40, H * .6); p.s = rnd(.7, 1.3); p.vx = p.dir * rnd(60, 120); p.base = p.y; p.amp = rnd(14, 40); break;
      case 'stars': p.y = rnd(0, H); p.r = rnd(.6, 1.8); p.ph = rnd(0, 6.28); p.sp = rnd(1, 3); break;
    }
    return p;
  }
  var MODES = [];
  function seed() {
    parts = []; MODES = [];
    cur.fx.forEach(function (f) {
      var t = f[0], d = f[1];
      if (t === 'snow') MODES.push(['snow', count(15000, 150, d)]);
      else if (t === 'leaves') MODES.push(['leaves', count(52000, 36, d)]);
      else if (t === 'petals') MODES.push(['petals', count(42000, 42, d)]);
      else if (t === 'confetti') MODES.push(['confetti', count(14000, 100, d)]);
      else if (t === 'hearts') MODES.push(['hearts', count(60000, 28, d)]);
      else if (t === 'easter') MODES.push(['eggs', count(120000, 16, d)]);
      else if (t === 'fireflies') MODES.push(['fireflies', count(60000, 30, d)]);
      else if (t === 'stars') MODES.push(['stars', count(16000, 110, d)]);
      else if (t === 'halloween') { MODES.push(['bats', 6]); MODES.push(['orbs', 12]); }
    });
    MODES.forEach(function (m) { for (var i = 0; i < m[1]; i++) parts.push(make(m[0], 1, true)); });
  }
  function heart(x, y, s, c, a) {
    ctx.save(); ctx.translate(x, y); ctx.scale(s / 14, s / 14); ctx.globalAlpha = a; ctx.fillStyle = c; ctx.beginPath();
    ctx.moveTo(0, 5); ctx.bezierCurveTo(-14, -4, -7, -14, 0, -6); ctx.bezierCurveTo(7, -14, 14, -4, 0, 5); ctx.fill(); ctx.restore();
  }
  function bat(p, t) {
    var f = Math.sin(t * 9 + p.ph) * .6;
    ctx.save(); ctx.translate(p.x, p.y); ctx.scale(p.s * p.dir, p.s);
    ctx.fillStyle = light() ? '#2a1a3c' : '#9b7bd9'; ctx.globalAlpha = .9;
    ctx.beginPath(); ctx.ellipse(0, 0, 5, 7, 0, 0, 6.28); ctx.fill();
    ctx.beginPath(); ctx.moveTo(-3, -6); ctx.lineTo(-1, -11); ctx.lineTo(1, -6); ctx.fill();
    [-1, 1].forEach(function (sd) {
      ctx.beginPath(); ctx.moveTo(sd * 3, -2);
      ctx.quadraticCurveTo(sd * 14, -14 - f * 18, sd * 26, -4 - f * 14);
      ctx.quadraticCurveTo(sd * 20, 0 - f * 6, sd * 16, 3);
      ctx.quadraticCurveTo(sd * 12, -1, sd * 8, 5);
      ctx.quadraticCurveTo(sd * 6, 1, sd * 3, 4); ctx.fill();
    });
    ctx.restore();
  }
  function launch() {
    var cs = ['#2dd4bf', '#38bdf8', '#a78bfa', '#f472b6', '#fbbf24', '#f87171'];
    rockets.push({ x: rnd(W * .15, W * .85), y: H + 10, ty: rnd(H * .18, H * .5), vy: -rnd(380, 520), c: cs[(Math.random() * 6) | 0], sp: [] });
  }
  function explode(r) {
    var n = 46, v = rnd(90, 150);
    for (var i = 0; i < n; i++) { var a = (i / n) * 6.283 + rnd(-.05, .05), s = v * rnd(.6, 1);
      rockets.push({ spark: true, x: r.x, y: r.y, vx: Math.cos(a) * s, vy: Math.sin(a) * s, life: 1, c: r.c }); }
  }
  function frame(ts) {
    raf = requestAnimationFrame(frame);
    var dt = Math.min((ts - lastT) / 1000, .05); lastT = ts; if (dt <= 0) return;
    var t = ts / 1000, L = light();
    ctx.clearRect(0, 0, W, H);
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i];
      switch (p.t) {
        case 'snow':
          p.y += p.vy * dt; p.x += (p.vx + Math.sin(t + p.ph) * p.sw) * dt;
          ctx.globalAlpha = L ? .85 : .9; ctx.strokeStyle = ctx.fillStyle = L ? '#8fb2dc' : '#ffffff';
          if (p.arm) { ctx.lineWidth = .9; ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot + t * .3); ctx.beginPath();
            for (var k = 0; k < 3; k++) { ctx.moveTo(-p.r * 1.5, 0); ctx.lineTo(p.r * 1.5, 0); ctx.rotate(1.047); } ctx.stroke(); ctx.restore(); }
          else { ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fill(); }
          if (p.y > H + 8) Object.assign(p, make('snow', 1, false));
          break;
        case 'leaves': case 'petals':
          p.y += p.vy * dt; p.x += (p.vx + Math.sin(t * .9 + p.ph) * p.sw) * dt; p.rot += p.spin * dt;
          ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot); ctx.globalAlpha = .88; ctx.fillStyle = p.c; ctx.beginPath();
          if (p.t === 'leaves') { ctx.ellipse(0, 0, p.r, p.r * .5, 0, 0, 6.283); ctx.fill(); ctx.strokeStyle = 'rgba(80,40,10,.45)'; ctx.lineWidth = .8; ctx.beginPath(); ctx.moveTo(-p.r, 0); ctx.lineTo(p.r, 0); ctx.stroke(); }
          else { ctx.ellipse(0, 0, p.r, p.r * .6, 0, 0, 6.283); ctx.fill(); }
          ctx.restore();
          if (p.y > H + 14) Object.assign(p, make(p.t, 1, false));
          break;
        case 'confetti':
          p.y += p.vy * dt; p.x += (p.vx + Math.sin(t + p.ph) * p.sw) * dt; p.rot += p.spin * dt;
          ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.rot); ctx.globalAlpha = .92; ctx.fillStyle = p.c; ctx.scale(1, Math.abs(Math.cos(p.rot * .7)) * .8 + .2); ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h); ctx.restore();
          if (p.y > H + 10) Object.assign(p, make('confetti', 1, false));
          break;
        case 'hearts':
          p.y += p.vy * dt; p.x += Math.sin(t + p.ph) * p.sw * dt;
          heart(p.x, p.y, p.r, p.c, Math.max(0, Math.min(.85, p.y / H * 1.2)));
          if (p.y < -20) Object.assign(p, make('hearts', 1, false));
          break;
        case 'eggs':
          p.y += p.vy * dt; p.x += (p.vx + Math.sin(t * .8 + p.ph) * p.sw) * dt; p.rot += p.spin * dt;
          ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(Math.sin(p.rot) * .5); ctx.globalAlpha = .92; ctx.fillStyle = p.c;
          ctx.beginPath(); ctx.ellipse(0, 0, p.r * .72, p.r, 0, 0, 6.283); ctx.fill();
          ctx.fillStyle = p.c2; ctx.globalAlpha = .75; ctx.fillRect(-p.r * .7, -p.r * .15, p.r * 1.4, p.r * .3); ctx.restore();
          if (p.y > H + 20) Object.assign(p, make('eggs', 1, false));
          break;
        case 'fireflies':
          p.x += p.vx * dt + Math.sin(t * p.sp + p.ph) * 14 * dt; p.y += p.vy * dt + Math.cos(t * p.sp * .8 + p.ph) * 14 * dt;
          if (p.x < -10) p.x = W + 10; else if (p.x > W + 10) p.x = -10; if (p.y < -10) p.y = H + 10; else if (p.y > H + 10) p.y = -10;
          var a = (Math.sin(t * p.sp * 1.6 + p.ph) + 1) / 2, g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 6);
          var col = L ? '212,160,23' : '190,255,120';
          g.addColorStop(0, 'rgba(' + col + ',' + (.9 * a + .1) + ')'); g.addColorStop(1, 'rgba(' + col + ',0)');
          ctx.globalAlpha = 1; ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, p.r * 6, 0, 6.283); ctx.fill();
          break;
        case 'orbs':
          p.x += p.vx * dt; p.y += p.vy * dt; if (p.y < -40) { p.y = H + 40; p.x = rnd(0, W); } if (p.x < -40) p.x = W + 40; else if (p.x > W + 40) p.x = -40;
          var oa = (Math.sin(t * 1.2 + p.ph) + 1) / 2 * .5 + .25, og = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r);
          og.addColorStop(0, 'rgba(255,150,40,' + oa + ')'); og.addColorStop(1, 'rgba(255,150,40,0)');
          ctx.globalAlpha = 1; ctx.fillStyle = og; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fill();
          break;
        case 'bats':
          p.x += p.vx * dt; p.y = p.base + Math.sin(t * 1.4 + p.ph) * p.amp; bat(p, t);
          if ((p.dir > 0 && p.x > W + 60) || (p.dir < 0 && p.x < -60)) { var nb = make('bats', 1, false); Object.assign(p, nb); }
          break;
        case 'stars':
          var sa = (Math.sin(t * p.sp + p.ph) + 1) / 2; ctx.globalAlpha = .25 + .7 * sa; ctx.fillStyle = L ? '#6d5ae6' : '#ffffff';
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fill();
          break;
      }
    }
    if (cur.fx.some(function (f) { return f[0] === 'fireworks'; })) {
      if (t > nextRocket) { launch(); nextRocket = t + rnd(.7, 1.6); }
      for (var j = rockets.length - 1; j >= 0; j--) {
        var r = rockets[j];
        if (r.spark) {
          r.vy += 120 * dt; r.x += r.vx * dt; r.y += r.vy * dt; r.life -= dt * .7;
          if (r.life <= 0) { rockets.splice(j, 1); continue; }
          ctx.globalAlpha = r.life; ctx.fillStyle = r.c; ctx.beginPath(); ctx.arc(r.x, r.y, 2, 0, 6.283); ctx.fill();
        } else {
          r.y += r.vy * dt; r.vy *= .985;
          ctx.globalAlpha = .9; ctx.fillStyle = r.c; ctx.beginPath(); ctx.arc(r.x, r.y, 2.2, 0, 6.283); ctx.fill();
          if (r.y <= r.ty || r.vy > -60) { explode(r); rockets.splice(j, 1); }
        }
      }
    }
    ctx.globalAlpha = 1;
  }
  function start() {
    if (running || reduced() || !enabled()) return;
    if (!cv.parentNode) document.body.appendChild(cv);
    running = true; resize(); lastT = performance.now(); raf = requestAnimationFrame(frame);
  }
  function stop() { running = false; cancelAnimationFrame(raf); rockets = []; if (cv.parentNode) cv.parentNode.removeChild(cv); }
  document.addEventListener('visibilitychange', function () { if (document.hidden) { if (running) { cancelAnimationFrame(raf); } } else if (running) { lastT = performance.now(); raf = requestAnimationFrame(frame); } });
  window.addEventListener('resize', function () { if (running) resize(); });

  // ---- Gruß-Pille und Menüpunkt ----
  var tag = document.createElement('button');
  tag.type = 'button'; tag.id = 'seasonTag'; tag.className = 'seasontag';
  var hdr = document.querySelector('.stack-more-menu'), anchor = document.getElementById('btnHelp');
  function greet() { tag.textContent = pick(T[cur.g]) + '  \u2715'; tag.hidden = !enabled(); tag.title = pick({ de: 'Saison-Effekte ausblenden', en: 'Hide seasonal effects', zh: '关闭季节特效' }) + ' (' + pick({ de: 'Klick', en: 'click', zh: '点击' }) + ')'; }
  if (hdr) hdr.insertBefore(tag, anchor || hdr.firstChild.nextSibling);
  tag.addEventListener('click', function () { toggle(false); });
  var item = document.createElement('button');
  item.type = 'button'; item.className = 'menu-item'; item.id = 'btnSeason';
  var game = document.getElementById('btnGame');
  if (game && game.parentNode) game.parentNode.insertBefore(item, game.nextSibling);
  const switchItem = document.createElement('button');
  switchItem.type = 'button';
  switchItem.className = 'grinch-toggle';
  switchItem.setAttribute('role', 'switch');
  item.before(switchItem);
  const switches = document.querySelectorAll('.grinch-toggle');
  function label() {
    for (const control of switches) {
      control.hidden = false;
      control.setAttribute('aria-checked', String(grinch()));
      if (!control.firstChild) {
        const track = document.createElement('span');
        track.className = 'switch-track';
        track.setAttribute('aria-hidden', 'true');
        control.append(document.createTextNode(''), track);
      }
      control.firstChild.textContent = pick({de:'Grinch-Modus', en:'Grinch mode'});
      control.title = pick({de:'Weihnachtsdeko ausblenden', en:'Hide festive decorations'});
    }
    item.disabled = grinch();
    item.setAttribute('aria-pressed', String(enabled()));
    item.textContent = pick({ de: 'Saison-Effekte', en: 'Seasonal effects', zh: '季节特效' }) + ': ' +
      (enabled() ? pick({ de: 'an', en: 'on', zh: '开' }) : pick({ de: 'aus', en: 'off', zh: '关' })) +
      (reduced() ? ' ' + pick({ de: '(Bewegung reduziert)', en: '(reduced motion)', zh: '(已减少动效)' }) : '');
    item.title = pick({ de: 'Je nach Datum und Jahreszeit: Schnee, Laub, Feuerwerk … (reine Deko)', en: 'By date and season: snow, leaves, fireworks … (decoration only)', zh: '按日期和季节显示:雪、落叶、烟花……(仅装饰)' });
  }
  function toggle(force) {
    var on = typeof force === 'boolean' ? force : !enabled();
    try { localStorage.setItem(KEY, on ? 'on' : 'off'); } catch (e) { }
    if (on) start(); else stop();
    greet(); label();
  }
  item.addEventListener('click', function () { toggle(); });
  function refresh() {
    if (enabled() && !reduced()) start(); else stop();
    greet(); label();
  }
  function applyGrinch(on) {
    root.toggleAttribute('data-grinch', on);
    refresh();
    window.dispatchEvent(new CustomEvent('nutastack-grinch-change'));
  }
  for (const control of switches) control.addEventListener('click', async () => {
    const next = !grinch();
    for (const button of switches) button.disabled = true;
    applyGrinch(next);
    try {
      // Desktop ports can change on restart. Store the preference alongside the theme.
      if (window.nutaStackDesktopLanguage) await window.StackWorkspace.save('', undefined, {grinch:next});
      try { localStorage.setItem('nutastack_grinch', next ? 'on' : 'off'); } catch {}
    } catch (error) {
      applyGrinch(!next);
      window.StackMotion?.toast(error.message, {kind:'error'});
    } finally {
      for (const button of switches) button.disabled = false;
    }
  });
  window.addEventListener('storage', event => {
    if (event.key === 'nutastack_grinch') applyGrinch(event.newValue === 'on');
    if (event.key === KEY) refresh();
  });
  motion.addEventListener('change', refresh);
  document.addEventListener('nutastack-look', refresh);
  window.addEventListener('nutastack-language-change',function(){greet();label()});
  greet(); label(); start();
  window.StackSeason = { plan: plan, current: function () { return cur; }, toggle: toggle };
})();

}
window.addEventListener('nutastack-extras-ready',init);
document.addEventListener('DOMContentLoaded',init);
})();
