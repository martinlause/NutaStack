(() => {
const $=selector=>document.querySelector(selector);
function hsGet(key){try{return parseInt(localStorage.getItem(key)||'0',10)||0}catch{return 0}}
function hsSet(key,value){try{localStorage.setItem(key,String(value))}catch{}}
function submitGlobalScore(){}
  function startGame(mount){
    // Größere Kacheln machen die Beschriftungen auch im Spielfeld gut lesbar.
    const COLS=12, ROWS=22, SIZE=40;
    mount.innerHTML = '<canvas id="tcv" width="'+(COLS*SIZE)+'" height="'+(ROWS*SIZE)+'" style="background:#0b1320;border:1px solid #1f2937;"></canvas>'
      + '<div class="hint">←→ bewegen · ↑ drehen · ↓ fallen · SPACE Hard Drop</div>'
      + '<div class="minigame-hud" id="tscore">Score: 0 · Highscore: 0</div>'
      + '<div class="hint">← → bewegen · ↑ drehen · ↓ fallen · SPACE Hard Drop</div>';
    const canvas = mount.querySelector('#tcv'), ctx = canvas.getContext('2d');
    ctx.scale(SIZE/12, SIZE/12);
    const names=['Basic VM','DC','Exchange','Citrix','Omnissa','Oracle','SAP'];
    const colors=['#60a5fa','#34d399','#f59e0b','#a78bfa','#f472b6','#fb7185','#22d3ee'];
    const pieces={I:[[1,1,1,1]],J:[[2,0,0],[2,2,2]],L:[[0,0,3],[3,3,3]],O:[[4,4],[4,4]],S:[[0,5,5],[5,5,0]],T:[[0,6,0],[6,6,6]],Z:[[7,7,0],[0,7,7]]};
    const order=['I','J','L','O','S','T','Z'], shapeName={I:names[0],J:names[1],L:names[2],O:names[3],S:names[4],T:names[5],Z:names[6]};
    const createMatrix=(w,h)=>{const m=[];while(h--)m.push(new Array(w).fill(0));return m;};
    const arena=createMatrix(COLS,ROWS);
    // 3D-/Bevel-Optik statt flacher Fläche: vier Rand-Dreiecke (hell oben/links, dunkel
    // unten/rechts) plus eine minimal aufgehellte Innenfläche — klassischer "Kissen"-Look.
    function drawCell(x,y,val,label){ if(!val) return; ctx.save(); ctx.translate(x*12,y*12);
      const base = colors[(val-1)%colors.length], b = 1.8;
      ctx.fillStyle = base; ctx.fillRect(0,0,12,12);
      ctx.fillStyle='rgba(255,255,255,.5)';
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(12,0); ctx.lineTo(12-b,b); ctx.lineTo(b,b); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(0,0); ctx.lineTo(0,12); ctx.lineTo(b,12-b); ctx.lineTo(b,b); ctx.closePath(); ctx.fill();
      ctx.fillStyle='rgba(0,0,0,.4)';
      ctx.beginPath(); ctx.moveTo(0,12); ctx.lineTo(12,12); ctx.lineTo(12-b,12-b); ctx.lineTo(b,12-b); ctx.closePath(); ctx.fill();
      ctx.beginPath(); ctx.moveTo(12,0); ctx.lineTo(12,12); ctx.lineTo(12-b,12-b); ctx.lineTo(12-b,b); ctx.closePath(); ctx.fill();
      ctx.fillStyle='rgba(255,255,255,.08)'; ctx.fillRect(b,b,12-2*b,12-2*b);
      ctx.fillStyle='rgba(4,10,18,.88)'; ctx.font='bold 4px system-ui'; ctx.textAlign='center'; ctx.textBaseline='middle'; ctx.shadowColor='rgba(255,255,255,.65)'; ctx.shadowBlur=.35; ctx.fillText(label,6,6,10); ctx.restore(); }
    const drawM=(m,o,l)=> m.forEach((row,y)=>row.forEach((v,x)=>drawCell(x+o.x,y+o.y,v,l)));
    const merge=(a,p)=> p.matrix.forEach((row,y)=>row.forEach((v,x)=>{ if(v) a[y+p.pos.y][x+p.pos.x]=v; }));
    function collide(a,p){ const m=p.matrix,o=p.pos; for(let y=0;y<m.length;y++)for(let x=0;x<m[y].length;x++){ if(m[y][x] && (a[y+o.y] && a[y+o.y][x+o.x])!==0) return true; } return false; }
    // Die alte In-Place-Transponierung ([m[x][y],m[y][x]]=... + reverse) funktioniert nur bei
    // QUADRATISCHEN Matrizen richtig. Nur der O-Stein ist quadratisch (2×2) — I (1×4), J/L/S/T/Z
    // (2×3) sind es nicht, dadurch verzerrte sich ihre Form beim Drehen. Jetzt: liefert eine NEUE
    // Matrix mit vertauschten Dimensionen (Standard-90°-Rotationsformel), mutiert nichts in-place.
    function rotate(m,dir){
      const h=m.length, w=m[0].length, res=[];
      for(let x=0;x<w;x++) res.push(new Array(h).fill(0));
      for(let y=0;y<h;y++) for(let x=0;x<w;x++){
        if(dir>0) res[x][h-1-y]=m[y][x]; else res[w-1-x][y]=m[y][x];
      }
      return res;
    }

    // Score/Highscore über die geteilten hsGet()/hsSet()-Helfer (siehe Abschnitt 10 oben) —
    // geräteweit im Browser gespeichert, übersteht also ein Schließen/Neuöffnen des Spiels.
    const HS_KEY = 'nutaflow_tetris_highscore';
    let score = 0, highscore = hsGet(HS_KEY);
    const LINE_SCORE = {1:100, 2:300, 3:500, 4:800};
    function updateScoreHud(){
      const el = mount.querySelector('#tscore');
      if (el) el.textContent = 'Score: '+score+' · Highscore: '+Math.max(score,highscore);
    }
    function addLineScore(n){
      score += LINE_SCORE[n] || (n*100);
      if (score > highscore) { highscore = score; hsSet(HS_KEY, highscore); submitGlobalScore('tetris', highscore); }
      updateScoreHud();
    }
    updateScoreHud();

    let dropCounter=0, lastTime=0, raf=0, running=true;
    const player={pos:{x:0,y:0},matrix:null,type:'I'};
    function reset(){ const t=order[(Math.random()*order.length)|0]; player.type=t; player.matrix=pieces[t].map(r=>r.slice()); player.pos.y=0; player.pos.x=(COLS/2|0)-(player.matrix[0].length/2|0); if(collide(arena,player)){ arena.forEach(r=>r.fill(0)); score=0; updateScoreHud(); } }

    // Volle Reihen verschwinden nicht mehr sofort, sondern blitzen kurz auf ("gehen groß weg")
    // — bei 4 Reihen gleichzeitig (echtes Tetris) zusätzlich ein "TETRIS!"-Banner samt
    // Punkte-Bonus. sweep() erkennt nur noch volle Reihen, finishClear() entfernt sie danach in
    // einem Rutsch (Filter + neue Leerzeilen oben) statt der alten Splice/Unshift-Schleife —
    // die war beim gleichzeitigen Entfernen mehrerer Reihen fehleranfällig (Indizes verschieben
    // sich nach jedem Entfernen).
    let clearingRows = null, clearFrames = 0;
    const CLEAR_FRAMES = 14;
    function sweep(){
      const full = [];
      for (let y=arena.length-1; y>=0; --y) {
        let ok = true;
        for (let x=0; x<arena[y].length; ++x) if (arena[y][x]===0) { ok=false; break; }
        if (ok) full.push(y);
      }
      return full;
    }
    function finishClear(){
      const removed = new Set(clearingRows);
      const keep = arena.filter((row,y) => !removed.has(y));
      const blank = clearingRows.map(()=> new Array(COLS).fill(0));
      arena.length = 0;
      Array.prototype.push.apply(arena, blank.concat(keep));
      addLineScore(clearingRows.length);
      clearingRows = null;
      reset();
    }
    function drawFlash(){
      const alpha = 0.35 + 0.65 * Math.abs(Math.sin((clearFrames/CLEAR_FRAMES)*Math.PI*3));
      clearingRows.forEach(y => { ctx.save(); ctx.globalAlpha=alpha; ctx.fillStyle='#ffffff'; ctx.fillRect(0,y*12,COLS*12,12); ctx.restore(); });
      if (clearingRows.length >= 4) {
        ctx.save();
        ctx.fillStyle='rgba(11,19,32,.75)'; ctx.fillRect(0, ROWS*12/2-10, COLS*12, 20);
        ctx.font='bold 20px system-ui'; ctx.textAlign='center'; ctx.textBaseline='middle';
        ctx.fillStyle='#facc15'; ctx.globalAlpha=alpha;
        ctx.fillText('TETRIS!', COLS*12/2, ROWS*12/2);
        ctx.restore();
      }
    }
    function drop(){ player.pos.y++; if(collide(arena,player)){ player.pos.y--; merge(arena,player); const full=sweep(); if(full.length){ clearingRows=full; clearFrames=CLEAR_FRAMES; } else reset(); } dropCounter=0; }
    function update(t=0){ if(!running) return; const d=t-lastTime; lastTime=t;
      if (clearingRows) { if (--clearFrames<=0) finishClear(); }
      else { dropCounter+=d/16; if (dropCounter>50) drop(); }
      ctx.clearRect(0,0,canvas.width,canvas.height); drawM(arena,{x:0,y:0},'');
      if (clearingRows) drawFlash(); else drawM(player.matrix,player.pos,shapeName[player.type]);
      raf=requestAnimationFrame(update); }
    // Pfeiltasten/Space verhindern jetzt IMMER das Standard-Browserverhalten (vorher nur Space)
    // — sonst scrollt die Seite im Hintergrund beim Spielen mit, weil ←→↑↓ ohne preventDefault()
    // Scroll-Shortcuts des Browsers sind.
    function key(e){
      if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Space'].includes(e.code)) e.preventDefault();
      if (clearingRows) return;  // während des Blitz-Effekts keine Eingaben verarbeiten
      if(e.code==='ArrowLeft'){player.pos.x--; if(collide(arena,player))player.pos.x++;}
      else if(e.code==='ArrowRight'){player.pos.x++; if(collide(arena,player))player.pos.x--;}
      else if(e.code==='ArrowDown') drop();
      else if(e.code==='ArrowUp'){
        const px=player.pos.x, original=player.matrix; let off=1;
        player.matrix = rotate(player.matrix,1);
        while(collide(arena,player)){ player.pos.x+=off; off=-(off+(off>0?1:-1)); if(off>player.matrix[0].length){ player.matrix=original; player.pos.x=px; break; } } }
      else if(e.code==='Space'){ while(!collide(arena,player)) player.pos.y++; player.pos.y--; merge(arena,player); const full=sweep(); if(full.length){ clearingRows=full; clearFrames=CLEAR_FRAMES; } else reset(); } }
    document.addEventListener('keydown', key);
    reset(); update();
    return ()=>{ running=false; cancelAnimationFrame(raf); document.removeEventListener('keydown', key); };
  }

  // Original-2048: 4×4-Raster, Kacheln mit gleichem Wert verschmelzen beim Verschieben zur
  // doppelten Zahl. slideLine() ist die eine Kernregel (links schieben + verschmelzen), alle vier
  // Richtungen nutzen sie nur mit gedrehter/gespiegelter Sicht auf dieselbe Zeile/Spalte.
  function start2048(mount){
    const SIZE = 4, HS_KEY = 'nutaflow_2048_highscore';
    mount.innerHTML = '<div class="hint">←↑→↓ bewegen · gleiche Zahlen verschmelzen zur doppelten</div>'
      + '<div class="minigame-stage"><div class="minigame-hud" id="g2048score">Score: 0 · Highscore: '+hsGet(HS_KEY)+' <span>Pfeiltasten bewegen</span></div>'
      + '<div class="g2048-gridwrap"><div class="g2048-grid" id="g2048grid"></div><div class="g2048-over" id="g2048over"></div></div></div>';
    const gridEl = mount.querySelector('#g2048grid'), overEl = mount.querySelector('#g2048over');
    const COLORS = {2:'#334155',4:'#3b4a63',8:'#60a5fa',16:'#38bdf8',32:'#34d399',64:'#22d3ee',128:'#f59e0b',256:'#fb923c',512:'#f472b6',1024:'#a78bfa',2048:'#facc15'};
    let grid, score, highscore = hsGet(HS_KEY), running = true;

    function emptyGrid(){ const g=[]; for(let y=0;y<SIZE;y++) g.push(new Array(SIZE).fill(0)); return g; }
    function spawn(){
      const empties = [];
      for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) if(!grid[y][x]) empties.push([y,x]);
      if (!empties.length) return;
      const pos = empties[(Math.random()*empties.length)|0];
      grid[pos[0]][pos[1]] = Math.random()<0.9 ? 2 : 4;
    }
    function updateHud(){
      const el = mount.querySelector('#g2048score');
      if (el) el.textContent = 'Score: '+score+' · Highscore: '+Math.max(score,highscore);
    }
    function render(){
      gridEl.innerHTML = '';
      for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
        const v = grid[y][x], cell = document.createElement('div');
        cell.className = 'g2048-cell';
        if (v) { cell.textContent = String(v); cell.style.background = COLORS[v] || '#facc15'; cell.style.color = v<=4 ? '#c3cbd6' : '#0b1320'; }
        gridEl.appendChild(cell);
      }
      updateHud();
    }
    // Eine Zeile/Spalte (bereits in "nach links schieben"-Blickrichtung) verschmelzen: Lücken
    // raus, gleiche Nachbarn zur doppelten Zahl zusammenfassen (jede Kachel verschmilzt höchstens
    // einmal pro Zug — daher i++ nach einem Merge), mit Nullen auf SIZE auffüllen.
    function slideLine(vals){
      const nz = vals.filter(v=>v);
      const out = []; let gained = 0;
      for (let i=0;i<nz.length;i++){
        if (nz[i] && nz[i]===nz[i+1]) { out.push(nz[i]*2); gained += nz[i]*2; i++; }
        else out.push(nz[i]);
      }
      while (out.length < SIZE) out.push(0);
      return { line: out, gained };
    }
    function move(dir){
      let anyMoved = false, gainedTotal = 0;
      if (dir==='left' || dir==='right') {
        for (let y=0;y<SIZE;y++) {
          let r = grid[y].slice();
          if (dir==='right') r.reverse();
          const res = slideLine(r);
          if (dir==='right') res.line.reverse();
          for (let x=0;x<SIZE;x++) if (res.line[x]!==grid[y][x]) anyMoved = true;
          gainedTotal += res.gained;
          grid[y] = res.line;
        }
      } else {
        for (let x=0;x<SIZE;x++) {
          let col = []; for (let y=0;y<SIZE;y++) col.push(grid[y][x]);
          if (dir==='down') col.reverse();
          const res = slideLine(col);
          if (dir==='down') res.line.reverse();
          for (let y=0;y<SIZE;y++) if (res.line[y]!==grid[y][x]) anyMoved = true;
          gainedTotal += res.gained;
          for (let y=0;y<SIZE;y++) grid[y][x] = res.line[y];
        }
      }
      if (!anyMoved) return;
      score += gainedTotal;
      if (score > highscore) { highscore = score; hsSet(HS_KEY, highscore); submitGlobalScore('2048', highscore); }
      spawn();
      render();
      if (!movesLeft()) showGameOver();
    }
    function movesLeft(){
      for (let y=0;y<SIZE;y++) for (let x=0;x<SIZE;x++) {
        if (!grid[y][x]) return true;
        if (x<SIZE-1 && grid[y][x]===grid[y][x+1]) return true;
        if (y<SIZE-1 && grid[y][x]===grid[y+1][x]) return true;
      }
      return false;
    }
    function showGameOver(){
      overEl.innerHTML = '<div style="font-weight:700;font-size:16px;color:#facc15;">Game Over</div>'
        + '<div class="hint" style="margin:0;">Score: '+score+'</div>'
        + '<button type="button" class="btn secondary small" id="g2048restart">Nochmal</button>';
      overEl.style.display = 'flex';
      overEl.querySelector('#g2048restart').addEventListener('click', startRound);
    }
    function startRound(){
      overEl.style.display = 'none';
      grid = emptyGrid(); score = 0; spawn(); spawn(); render();
    }
    function key(e){
      const map = {ArrowLeft:'left',ArrowRight:'right',ArrowUp:'up',ArrowDown:'down'};
      if (!map[e.code]) return;
      e.preventDefault();
      if (overEl.style.display === 'flex') return;
      move(map[e.code]);
    }
    document.addEventListener('keydown', key);
    startRound();
    return ()=>{ running=false; document.removeEventListener('keydown', key); };
  }

  // Snake — drittes Mini-Game (frei gewählt): Gitter-basiert auf Canvas, gleiches
  // preventDefault()-Muster für Pfeiltasten wie bei Tetris, damit die Seite nicht mitscrollt.
  // Richtungswechsel nur senkrecht zur aktuellen Richtung erlaubt (verhindert Umkehr in sich
  // selbst hinein in einem Frame).
  // Spiel 4: Dino — wie der T-Rex aus Chrome, wenn das Internet weg ist. Der Dino läuft von selbst, Leertaste/↑
  // (oder Klick/Tippen) springt, ↓ duckt. Hindernisse sind Nutanix-HCI-Stacks: unten die Hardware (HW), darauf der
  // Hypervisor (AHV) und die Controller-VM (CVM) — je höher der Stapel, desto genauer muss der Sprung sitzen.
  // Ab Score 300 kommen "Alert!"-Meldungen angeflogen, unter denen man durchducken muss.
  // Auto-Modus (Taste A oder Knopf): ein Bot spielt zum Zuschauen — er springt/duckt anhand des echten Spielzustands,
  // startet nach einem Game Over von selbst neu und zählt NICHT für Highscore/Bestenliste (Läufe mit Auto bleiben ungewertet). Zeitbasiert (dt), damit es
  // auf 60-/120-Hz-Bildschirmen gleich schnell läuft. Highscore wie bei den anderen Spielen (lokal + global).
  function startDino(mount){
    const W=640, H=200, GROUND=164, HS_KEY='nutaflow_dino_highscore';
    const DX=44, STAND_H=44, DUCK_H=26, STACK_W=46, LAYER_H=16;
    const LAYERS=[{t:'HW',c:'#64748b'},{t:'AHV',c:'#2dd4bf'},{t:'CVM',c:'#38bdf8'}];
    mount.innerHTML = '<div class="minigame-stage"><div class="minigame-hud"><strong>HCI RUNNER</strong><span>Leertaste/↑ springen · ↓ ducken · A Auto-Modus</span></div><canvas id="dnc" width="'+W+'" height="'+H+'" style="background:#0b1320;border:1px solid #1f2937;max-width:100%;cursor:pointer;"></canvas>'
      + '<div class="hint">Leertaste / ↑ springen · ↓ ducken · über die HCI-Stacks springen, unter den Alerts durchducken</div>'
      + '<div class="row" style="margin-top:6px;"><button type="button" class="btn secondary small" id="dnauto">🤖 Auto-Modus: aus</button></div>'
      + '<div class="hint">Taste A oder Knopf: Auto-Modus zum Zuschauen — zählt nicht für den Highscore</div>'
      + '<div class="minigame-hud" id="dnscore">Score: 0 · Highscore: '+hsGet(HS_KEY)+'</div></div>';
    const canvas = mount.querySelector('#dnc'), ctx = canvas.getContext('2d');
    let highscore = hsGet(HS_KEY), raf = 0, running = true, lastTime = 0;
    let dy, vy, ducking, speed, score, obstacles, nextSpawn, dist, frame, over, flash, ground;
    let auto = false, autoRun = false, overFrames = 0;   // autoRun: in diesem Lauf war der Bot aktiv -> ungewertet

    function updateHud(){
      const el = mount.querySelector('#dnscore');
      if (el) el.textContent = 'Score: '+Math.floor(score)+' · Highscore: '+Math.max(Math.floor(score),highscore);
    }
    function reset(){
      dy = 0; vy = 0; ducking = false; speed = 6; score = 0; obstacles = []; dist = 0; frame = 0;
      nextSpawn = 520; over = false; flash = 0; ground = 0; overFrames = 0; autoRun = auto;
      updateHud();
    }
    function spawn(){
      if (score > 300 && Math.random() < 0.3) {
        obstacles.push({type:'alert', x:W+20, w:30, h:20, lift:28});
      } else {
        const r = Math.random(), n = r < 0.45 ? 1 : r < 0.8 ? 2 : 3;
        obstacles.push({type:'stack', x:W+20, w:STACK_W, h:n*LAYER_H, n});
      }
      nextSpawn = dist + speed*26 + Math.random()*speed*34 + 120;
    }
    function jump(){
      if (over) { reset(); return; }
      if (dy === 0) { vy = -11.8; ducking = false; }
    }
    function hitbox(){
      const h = ducking && dy === 0 ? DUCK_H : STAND_H;
      return {x:DX+6, y:GROUND-dy-h+4, w:28, h:h-6};
    }
    function collides(o){
      const d = hitbox();
      const ox = o.x+3, ow = o.w-6;
      const oy = o.type==='alert' ? GROUND-o.lift-o.h : GROUND-o.h;
      return d.x < ox+ow && d.x+d.w > ox && d.y < oy+o.h-2 && d.y+d.h > oy+2;
    }
    // Bot: Anflug des naechsten Hindernisses aus dem echten Zustand. Sprung so timen, dass der Scheitelpunkt (Flugzeit
    // T = 2*11,8/0,62 Frames) ueber der Hindernismitte liegt; Alerts werden unterducken, solange sie nah sind.
    const AIR = 2*11.8/0.62;
    function bot(){
      const dinoMid = DX + 20;
      let next = null;
      for (const o of obstacles) { if (o.x + o.w > DX - 4 && (!next || o.x < next.x)) next = o; }
      let wantDuck = false;
      if (next) {
        const frames = (next.x + next.w/2 - dinoMid) / speed;      // Frames bis die Hindernismitte beim Dino ist
        if (next.type === 'alert') wantDuck = next.x - (DX + 34) < speed*10 && next.x + next.w > DX - 8;
        else if (dy === 0 && frames <= AIR/2 && frames > -6) { vy = -11.8; ducking = false; return; }
      }
      ducking = wantDuck && dy === 0;
    }
    function setAuto(on){
      auto = on;
      if (on) autoRun = true;
      const b = mount.querySelector('#dnauto');
      if (b) b.textContent = on ? '🤖 Auto-Modus: an' : '🤖 Auto-Modus: aus';
      if (!on) ducking = false;
    }
    function step(f){
      if (auto) bot();
      frame += f;
      const g = 0.62*(ducking && dy>0 ? 2.4 : 1);   // ducken in der Luft = schneller runter
      if (dy > 0 || vy < 0) {
        vy += g*f; dy -= vy*f;
        if (dy <= 0) { dy = 0; vy = 0; }
      }
      speed = Math.min(15, speed + 0.0016*f);
      dist += speed*f; ground = (ground + speed*f) % 24;
      score += speed*f*0.12;
      if (Math.floor(score/100) !== Math.floor((score-speed*f*0.12)/100)) flash = 14;
      if (flash > 0) flash -= f;
      if (dist >= nextSpawn) spawn();
      obstacles.forEach(o => { o.x -= speed*f; });
      obstacles = obstacles.filter(o => o.x + o.w > -10);
      if (obstacles.some(collides)) {
        over = true;
        const s = Math.floor(score);
        if (!autoRun && s > highscore) { highscore = s; hsSet(HS_KEY, highscore); submitGlobalScore('dino', highscore); }
      }
      updateHud();
    }
    function drawDino(){
      const ducked = ducking && dy === 0, h = ducked ? DUCK_H : STAND_H, top = GROUND - dy - h, x = DX;
      ctx.fillStyle = over ? '#f87171' : '#e2e8f0';
      if (ducked) {
        ctx.fillRect(x+2, top+5, 34, 14);           // Körper (gestreckt)
        ctx.fillRect(x+34, top, 18, 12);            // Kopf
        ctx.fillRect(x-6, top+8, 10, 6);            // Schwanz
      } else {
        ctx.fillRect(x+10, top+14, 22, 20);         // Körper
        ctx.fillRect(x+18, top, 24, 16);            // Kopf
        ctx.fillRect(x+4, top+18, 8, 6); ctx.fillRect(x-2, top+24, 8, 5);  // Schwanz
        ctx.fillRect(x+30, top+24, 7, 3);           // Ärmchen
      }
      const legTop = top + h - 10, leg1 = Math.floor(frame/5) % 2 === 0;
      if (ducked) { ctx.fillRect(x+8, top+h-6, 6, 6); ctx.fillRect(x+22, top+h-6, 6, 6); }
      else {
        const air = dy > 0;
        ctx.fillRect(x+13, legTop, 6, air || leg1 ? 10 : 6);
        ctx.fillRect(x+24, legTop, 6, air || !leg1 ? 10 : 6);
      }
      ctx.fillStyle = '#0b1320';                    // Auge
      if (ducked) ctx.fillRect(x+44, top+3, 3, 3); else ctx.fillRect(x+36, top+3, 3, 3);
    }
    function drawStack(o){
      ctx.font = 'bold 9px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      for (let i = 0; i < o.n; i++) {
        const y = GROUND - (i+1)*LAYER_H;
        ctx.fillStyle = LAYERS[i].c; ctx.fillRect(o.x, y, o.w, LAYER_H-1);
        ctx.fillStyle = '#0b1320'; ctx.fillText(LAYERS[i].t, o.x+o.w/2, y+LAYER_H/2-0.5);
      }
    }
    function drawAlert(o){
      const y = GROUND - o.lift - o.h, pulse = Math.floor(frame/8) % 2 === 0;
      ctx.fillStyle = pulse ? '#ef4444' : '#f97316'; ctx.fillRect(o.x, y, o.w, o.h);
      ctx.fillStyle = '#fff'; ctx.font = 'bold 14px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.fillText('!', o.x+o.w/2, y+o.h/2+1);
      ctx.fillStyle = '#7f1d1d'; ctx.fillRect(o.x-6, y+7, 6, 6);   // "Flügel"
    }
    function draw(){
      ctx.clearRect(0, 0, W, H);
      ctx.strokeStyle = '#334155'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(0, GROUND+1); ctx.lineTo(W, GROUND+1); ctx.stroke();
      ctx.fillStyle = '#334155';
      for (let x = -ground; x < W; x += 24) ctx.fillRect(x, GROUND+8, 8, 2);
      obstacles.forEach(o => o.type === 'alert' ? drawAlert(o) : drawStack(o));
      drawDino();
      ctx.font = 'bold 14px ui-monospace,Menlo,monospace'; ctx.textAlign = 'right'; ctx.textBaseline = 'top';
      ctx.fillStyle = flash > 0 && Math.floor(flash/3) % 2 === 0 ? '#facc15' : '#94a3b8';
      ctx.fillText(String(Math.floor(score)).padStart(5, '0'), W-12, 10);
      ctx.fillStyle = '#64748b'; ctx.fillText('HI '+String(Math.max(Math.floor(score),highscore)).padStart(5, '0'), W-80, 10);
      if (auto) { ctx.font = 'bold 12px system-ui'; ctx.textAlign = 'left'; ctx.textBaseline = 'top'; ctx.fillStyle = '#34d399'; ctx.fillText('🤖 AUTO', 12, 10); }
      if (over) {
        ctx.save(); ctx.fillStyle = 'rgba(11,19,32,.75)'; ctx.fillRect(0, 0, W, H);
        ctx.fillStyle = '#facc15'; ctx.font = 'bold 20px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText('Game Over — Score: '+Math.floor(score), W/2, H/2-14);
        ctx.font = '14px system-ui'; ctx.fillStyle = '#c3cbd6';
        ctx.fillText(auto ? window.suiteText('Neustart …','Restarting …') : window.suiteText('SPACE für Neustart','SPACE to restart'), W/2, H/2+14);
        ctx.restore();
      }
    }
    function update(t=0){
      if (!running) return;
      const f = lastTime ? Math.min(2.5, (t-lastTime)/16.667) : 1; lastTime = t;
      if (!over) step(f);
      else if (auto && ++overFrames > 90) reset();
      draw();
      raf = requestAnimationFrame(update);
    }
    function keyDown(e){
      if (e.code === 'KeyA') { if (!e.repeat) setAuto(!auto); return; }
      if (['ArrowUp','ArrowDown','Space'].includes(e.code)) e.preventDefault();
      if (auto) return;   // im Auto-Modus ignoriert das Spiel die Steuerung (A schaltet zurueck)
      if (e.code === 'Space' || e.code === 'ArrowUp') { if (!e.repeat) jump(); }
      else if (e.code === 'ArrowDown') ducking = true;
    }
    function keyUp(e){ if (e.code === 'ArrowDown') ducking = false; }
    function tap(e){ e.preventDefault(); if (!auto) jump(); }
    document.addEventListener('keydown', keyDown); document.addEventListener('keyup', keyUp);
    canvas.addEventListener('pointerdown', tap);
    mount.querySelector('#dnauto').addEventListener('click', ()=> setAuto(!auto));
    reset(); update();
    return ()=>{ running = false; cancelAnimationFrame(raf); document.removeEventListener('keydown', keyDown); document.removeEventListener('keyup', keyUp); };
  }

  function startSnake(mount){
    const COLS=20, ROWS=20, SIZE=20, STEP_MS=90, HS_KEY='nutaflow_snake_highscore';
    mount.innerHTML = '<div class="minigame-stage"><div class="minigame-hud"><strong>SNAKE</strong><span>← → ↑ ↓ steuern</span></div><canvas id="scv" width="'+(COLS*SIZE)+'" height="'+(ROWS*SIZE)+'" style="background:#0b1320;border:1px solid #1f2937;"></canvas>'
      + '<div class="minigame-hud" id="sscore">Score: 0 · Highscore: '+hsGet(HS_KEY)+'</div></div>';
    const canvas = mount.querySelector('#scv'), ctx = canvas.getContext('2d');
    let snake, dir, nextDir, food, score, highscore = hsGet(HS_KEY), running = true, over = false, acc = 0, lastTime = 0, raf = 0;

    function placeFood(){
      let p;
      do { p = {x:(Math.random()*COLS)|0, y:(Math.random()*ROWS)|0}; }
      while (snake.some(s=>s.x===p.x && s.y===p.y));
      food = p;
    }
    function updateHud(){
      const el = mount.querySelector('#sscore');
      if (el) el.textContent = 'Score: '+score+' · Highscore: '+Math.max(score,highscore);
    }
    function reset(){
      snake = [{x:(COLS/2)|0, y:(ROWS/2)|0}];
      dir = {x:1,y:0}; nextDir = dir;
      placeFood(); score = 0; over = false;
      updateHud();
    }
    function step(){
      dir = nextDir;
      const head = {x:snake[0].x+dir.x, y:snake[0].y+dir.y};
      if (head.x<0 || head.x>=COLS || head.y<0 || head.y>=ROWS || snake.some(s=>s.x===head.x && s.y===head.y)) {
        over = true;
        if (score > highscore) { highscore = score; hsSet(HS_KEY, highscore); submitGlobalScore('snake', highscore); }
        updateHud();
        return;
      }
      snake.unshift(head);
      if (head.x===food.x && head.y===food.y) {
        score += 10;
        if (score > highscore) { highscore = score; hsSet(HS_KEY, highscore); submitGlobalScore('snake', highscore); }
        updateHud();
        placeFood();
      } else snake.pop();
    }
    function draw(){
      ctx.clearRect(0,0,canvas.width,canvas.height);
      ctx.fillStyle='#ef4444'; ctx.fillRect(food.x*SIZE+2, food.y*SIZE+2, SIZE-4, SIZE-4);
      snake.forEach((s,i)=>{ ctx.fillStyle = i===0 ? '#34d399' : '#22d3ee'; ctx.fillRect(s.x*SIZE+1, s.y*SIZE+1, SIZE-2, SIZE-2); });
      if (over) {
        ctx.save(); ctx.fillStyle='rgba(11,19,32,.8)'; ctx.fillRect(0,0,canvas.width,canvas.height);
        ctx.fillStyle='#facc15'; ctx.font='bold 18px system-ui'; ctx.textAlign='center'; ctx.textBaseline='middle';
        ctx.fillText('Game Over — Score: '+score, canvas.width/2, canvas.height/2-12);
        ctx.font='14px system-ui'; ctx.fillStyle='#c3cbd6';
        ctx.fillText(window.suiteText('SPACE für Neustart','SPACE to restart'), canvas.width/2, canvas.height/2+14);
        ctx.restore();
      }
    }
    function update(t=0){
      if (!running) return;
      const d=t-lastTime; lastTime=t;
      if (!over) { acc+=d; if (acc>STEP_MS) { acc=0; step(); } }
      draw();
      raf=requestAnimationFrame(update);
    }
    function key(e){
      if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Space'].includes(e.code)) e.preventDefault();
      if (over) { if (e.code==='Space') reset(); return; }
      if (e.code==='ArrowLeft' && dir.x===0) nextDir={x:-1,y:0};
      else if (e.code==='ArrowRight' && dir.x===0) nextDir={x:1,y:0};
      else if (e.code==='ArrowUp' && dir.y===0) nextDir={x:0,y:-1};
      else if (e.code==='ArrowDown' && dir.y===0) nextDir={x:0,y:1};
    }
    document.addEventListener('keydown', key);
    reset(); update();
    return ()=>{ running=false; cancelAnimationFrame(raf); document.removeEventListener('keydown', key); };
  }


window.StackGames={tetris:startGame,'2048':start2048,snake:startSnake,dino:startDino};
})();
