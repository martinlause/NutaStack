// Sound and music of Dæmon: a slow choir over a deep drone, drums for a fight. Made on the spot with Web Audio.
const ROOTS = [0,0,-4,-4,-5,-5,1,1]
const MELODY = [[24,10],[27,6],[26,8],[24,8],[20,16],[23,10],[24,6],[19,16],[24,8],[25,8],[31,10],[29,6],[27,16],[25,8],[24,24]]
const STEP = 60/84/4
const pitch = n => 55*2**(n/12)

export function createCryptSound(){
  let context, out, tune, hall, noise, bed, on = true, level = 0, step = 0, due = 0
  try { on = localStorage.getItem('nutaflow_walk_sound')!=='off' } catch { /* Storage can be disabled. */ }
  function wake(){
    if(!on) return
    try {
      if(!context){
        context = new AudioContext()
        out = context.createGain(); out.gain.value = .26
        const limit = context.createDynamicsCompressor()
        limit.threshold.value = -14; limit.ratio.value = 6
        out.connect(limit).connect(context.destination)
        noise = context.createBuffer(1,context.sampleRate*2,context.sampleRate)
        const data = noise.getChannelData(0)
        for(let i=0;i<data.length;i++) data[i] = Math.random()*2-1
        // A large stone hall
        const echo = context.createBuffer(2,context.sampleRate*2.6,context.sampleRate)
        for(let c=0;c<2;c++){ const d = echo.getChannelData(c); for(let i=0;i<d.length;i++) d[i] = (Math.random()*2-1)*(1-i/d.length)**3.2 }
        hall = context.createConvolver(); hall.buffer = echo
        const wet = context.createGain(); wet.gain.value = .5
        hall.connect(wet).connect(limit)
        tune = context.createGain(); tune.gain.value = .5; tune.connect(out); tune.connect(hall)
      }
      if(context.state==='suspended') context.resume()
    } catch { on = false }
  }
  const live = () => on&&context?.state==='running'
  function envelope(at,duration,volume,target,attack){
    const gain = context.createGain()
    gain.gain.setValueAtTime(0,at); gain.gain.linearRampToValueAtTime(volume,at+attack); gain.gain.exponentialRampToValueAtTime(.001,at+duration)
    gain.connect(target)
    return gain
  }
  function note(from,to,duration,type='triangle',volume=1,delay=0,target=out,attack=.006){
    if(!live()) return
    const at = context.currentTime+delay, wave = context.createOscillator()
    wave.type = type
    wave.frequency.setValueAtTime(from,at); wave.frequency.exponentialRampToValueAtTime(Math.max(1,to),at+duration)
    wave.connect(envelope(at,duration,volume,target,attack)); wave.start(at); wave.stop(at+duration+.02)
  }
  function hiss(from,to,duration,volume=1,delay=0,target=out,type='lowpass',q=1){
    if(!live()) return
    const at = context.currentTime+delay, source = context.createBufferSource(), filter = context.createBiquadFilter()
    source.buffer = noise; source.loop = true
    filter.type = type; filter.Q.value = q
    filter.frequency.setValueAtTime(from,at); filter.frequency.exponentialRampToValueAtTime(to,at+duration)
    source.connect(filter).connect(envelope(at,duration,volume,target,.005)); source.start(at,Math.random()); source.stop(at+duration+.02)
  }
  // Voices: saws through two formants of an "ah"
  function choir(n,duration,volume,delay){
    if(!live()) return
    const at = context.currentTime+delay, gain = envelope(at,duration,volume,tune,duration*.3)
    for(const [f,q,g] of [[640,6,1],[1080,8,.5],[2500,9,.12]]){
      const filter = context.createBiquadFilter(), part = context.createGain()
      filter.type = 'bandpass'; filter.frequency.value = f; filter.Q.value = q; part.gain.value = g
      filter.connect(part).connect(gain)
      for(const off of [.994,1,1.007]){ const wave = context.createOscillator(); wave.type = 'sawtooth'; wave.frequency.value = pitch(n)*off; wave.connect(filter); wave.start(at); wave.stop(at+duration+.02) }
    }
  }
  const song = (()=>{ let at = 0; return new Map(MELODY.map(([n,long])=>{ const entry = [at,[n,long]]; at += long; return entry })) })()
  function playStep(delay){
    const bar = Math.floor(step/16)%8, k = step%16, root = ROOTS[bar]
    if(k===0&&bar%2===0){ note(pitch(root-12),pitch(root-12),STEP*34,'sine',1,delay,tune,.6); note(pitch(root),pitch(root)*.998,STEP*33,'sawtooth',.06,delay,tune,1); for(const tone of [12,15+(bar===2||bar===6?1:0),19]) choir(root+tone,STEP*33,.3,delay) }
    if(level>1){
      if(k===0||k===6||k===10){ note(92,34,.42,'sine',1.9,delay,tune); hiss(300,70,.2,.6,delay,tune) }
      if(k===4||k===12) hiss(1900,500,.22,.55,delay,tune,'bandpass')
      if(k%2===0) note(pitch(root+(k%8===6?1:0)),pitch(root),STEP*1.5,'sawtooth',.22,delay,tune)
      if(level>2&&k%4===2) choir(root+24+(bar%2?1:0),STEP*2.4,.34,delay)
    }else if(k===8&&bar%4===3) note(660,655,2.4,'sine',.13,delay,tune,.01)
    const sung = song.get(step%160)
    if(sung) choir(sung[0],STEP*sung[1]*1.1,level>1?.5:.32,delay)
    step++
  }
  function startBed(){
    const loop = (type,frequency,q,volume) => { const source = context.createBufferSource(), f = context.createBiquadFilter(), g = context.createGain(); source.buffer = noise; source.loop = true; f.type = type; f.frequency.value = frequency; f.Q.value = q; g.gain.value = 0; source.connect(f).connect(g).connect(out); source.start(); return {g,volume} }
    bed = {wind:loop('bandpass',240,1.2,.5),fire:loop('highpass',1800,.3,.035),burn:loop('bandpass',700,.6,0)}
  }
  return {
    wake,
    get on(){return on},
    toggle(){ on = !on; try { localStorage.setItem('nutaflow_walk_sound',on?'on':'off') } catch { /* Storage can be disabled. */ } if(on) wake(); else this.quiet() },
    /** Called with every picture. 0 is silence, 1 the quiet halls, 2 a fight, 3 somebody large. */
    music(want){
      if(!live()||!want){ level = 0; due = 0; return }
      if(!level) step = 0
      level = want
      const now = context.currentTime
      if(due<now) due = now+.05
      while(due<now+.16){ playStep(due-now); due += STEP }
    },
    /** Wind in the halls and the fire of the wall. */
    air(active,burning=0){
      if(!live()) return
      if(!bed) startBed()
      const now = context.currentTime
      for(const {g,volume} of [bed.wind,bed.fire]) g.gain.setTargetAtTime(active?volume:0,now,.4)
      bed.burn.g.gain.setTargetAtTime(active?burning*.55:0,now,.12)
    },
    quiet(){ if(bed&&context) for(const {g} of Object.values(bed)) g.gain.setTargetAtTime(0,context.currentTime,.1); level = 0; due = 0 },
    swing(){ hiss(900,3200,.14,.5,0,out,'bandpass',1.4) },
    strike(hard){ hiss(2600,300,.13,hard?1.1:.7); note(hard?210:170,60,.16,'square',.34); if(hard) note(1500,900,.2,'triangle',.35,0,hall) },
    hurt(){ note(150,58,.3,'sawtooth',.5); hiss(800,140,.24,.6) },
    fall(big){ note(big?120:240,big?24:50,big?1.5:.42,'sawtooth',big?.7:.28,0,big?hall:out); hiss(1300,90,big?1.6:.4,big?1:.5,0,big?hall:out) },
    wall(){ hiss(260,2400,.55,1.1); hiss(3000,500,.9,.4,.1,hall); note(70,150,.5,'sawtooth',.4) },
    slam(){ note(120,26,.8,'sine',2); hiss(700,60,.7,1.3,0,hall) },
    bolt(){ for(let i=0;i<4;i++) hiss(5200-i*700,1400,.09,.7,i*.06,out,'bandpass',2); note(1800,220,.3,'square',.16,0,hall) },
    reset(){ note(420,1600,.35,'triangle',.5,0,hall); note(840,210,.9,'sine',.5,.1,hall) },
    dash(){ hiss(500,2600,.2,.55) },
    shot(){ note(520,170,.22,'sawtooth',.16); hiss(1800,600,.16,.24) },
    drink(){ for(const [i,f] of [330,392,494].entries()) note(f,f*1.05,.16,'sine',.5,i*.08) },
    pick(rare){ for(const [i,f] of (rare>1?[523,659,784,1047,1319]:[523,784]).entries()) note(f,f,.5,'triangle',.42,i*.07,rare>1?hall:out) },
    drop(rare){ note(1900,1500,.12,'triangle',.3); note(rare>1?1320:990,rare>1?1310:960,rare>1?1.4:.3,'sine',.4,.05,hall) },
    allow(){ for(const [i,f] of [392,494,587].entries()) note(f,f,.5,'sine',.45,i*.07,hall) },
    alarm(){ note(233,220,.6,'sawtooth',.4,0,hall); note(247,233,.6,'sawtooth',.4,.02,hall) },
    oops(){ note(311,207,.4,'square',.25); note(220,147,.5,'square',.25,.14) },
    gate(){ hiss(1500,120,1.4,.9,0,hall); note(64,36,1.3,'sine',1) },
    level(){ for(const [i,n] of [12,16,19,24,28].entries()) choir(n+12,1.9,.8,i*.09); note(110,110,2,'sine',.8) },
    roar(){ note(96,42,1.6,'sawtooth',.9,0,hall); note(61,33,1.8,'square',.5,.05,hall); hiss(900,120,1.5,.9,0,hall) },
    win(){ for(const [i,n] of [12,19,24,28,31].entries()) choir(n+12,3.4,.9,i*.16) },
    lose(){ for(const [i,n] of [19,18,15,12].entries()) choir(n,1.8,.9,i*.34) },
    tick(){ note(880,880,.06,'sine',.2) }
  }
}
