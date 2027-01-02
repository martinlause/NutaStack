// Picture quality of all three games. At the start of a level a few pictures are timed, which shows at once how many pixels
// this computer can draw on this screen. After that the quality follows the speed, down and up. The player can also choose it.
const KEY = 'nutaflow_walk_quality'
export const MODES = ['auto','ultra','high','low']
const SHARES = [1,.88,.76,.65,.55]   // share of the pixels per side, the first thing to go when pictures come too late
const SLOW = 21, FAST = 18.2          // milliseconds between pictures: below 48 a second is too slow, above 55 is fine
const SOON = 9.5                     // a picture after less than this can wait, see `early`
const MOST = 16e6, EXTRA = 1.3          // most pixels of a picture, and what the additions of the ultra quality cost
const ROOM = 13.5, IDLE = 5           // milliseconds of drawing that leave room for the rest, and so few that drawing is not to blame

export const quality = {
  get mode(){ try { const mode = localStorage.getItem(KEY); return MODES.includes(mode)?mode:'auto' } catch { return 'auto' } },
  set mode(value){ try { localStorage.setItem(KEY,value) } catch { /* Storage can be disabled. */ } }
}

/** The name of the graphics chip decides where to begin: 0 is a graphics card, 1 a chip in a notebook, 2 no chip at all. */
function guess(renderer){
  try {
    const gl = renderer.getContext(), info = gl.getExtension('WEBGL_debug_renderer_info')
    const name = String(gl.getParameter(info?info.UNMASKED_RENDERER_WEBGL:gl.RENDERER))
    if(/swiftshader|llvmpipe|basic render|softpipe/i.test(name)) return 2
    if(/intel|uhd|iris|radeon\(tm\) (?:graphics|vega)|vega \d|adreno|mali/i.test(name)&&!/arc\(tm\) [ab]\d/i.test(name)) return 1
  } catch { /* Some browsers hide the name. */ }
  return 0
}

/** One of the two buffers holds the scene and needs smooth edges. The other one only takes finished pictures. */
export function thrifty(composer){
  const render = composer.render
  composer.renderTarget1.samples = 0
  // The passes swap the buffers, and an odd number of them would leave the scene without smooth edges in every other picture.
  composer.render = function(...args){ this.writeBuffer = this.renderTarget1; this.readBuffer = this.renderTarget2; render.apply(this,args) }
}
/** Fine screens need less smoothing of the edges. Call it before the size of the composer changes. */
export function smoothing(composer,level,ratio){ composer.renderTarget2.samples = level>3?0:level>2||level>0&&ratio>1.2?2:4 }

/**
 * Chooses one of the levels, 0 is the best. `fine` lists the most pixels per point for each of them. Within a level the
 * number of pixels moves first, because that costs nothing but sharpness. Strong graphics cards get more than level 0: with
 * `ultra` the picture is drawn larger than the screen, and the games add to it. `draw` draws one picture, so its time can
 * be taken.
 */
export function createPace(renderer,fine,draw){
  const count = fine.length, chip = guess(renderer), first = chip===2?count-2:chip, gl = renderer.getContext(), pixel = new Uint8Array(4)
  let mode = quality.mode, step = 0, start = 0, late = 0, calm = 0, wait = 8, rest = 1, due = false, limit = SLOW
  let fixed = 0, heavy = 0, area = 1, sum = 0, seen = 0, span = 0, drawn = 0, rate = 0, last = 0
  // Steps go through the shares of a level before the next level begins at a higher share again.
  const screen = () => Math.min(2,globalThis.devicePixelRatio||1)
  const steps = SHARES.slice(0,3).filter((share,i)=>!i||2*share>screen()+.2).map(share=>[0,share,true]), best = steps.length
  for(let level=0;level<count;level++) for(const [i,share] of SHARES.entries()) if(level===count-1||i<3) steps.push([level,share])
  const begin = () => {
    start = step = mode==='ultra'?0:steps.findIndex(([level,,ultra])=>!ultra&&level===(mode==='high'?0:mode==='low'?count-2:first))
    late = calm = sum = seen = 0; wait = 8; rest = 1; limit = SLOW; due = true
  }
  // A picture with very few pixels is only for computers without a graphics chip.
  const floor = () => { let i = steps.length-1; if(chip<2) while(i>0&&ratio(i)<(chip?.5:.6)) i--; return i }
  const top = () => mode==='low'?start:chip?best:0
  const ratio = i => Math.min(Math.sqrt(MOST/area),(steps[i][2]?2:Math.min(fine[steps[i][0]],screen()))*steps[i][1])
  /** The milliseconds one picture really takes: reading a pixel waits until everything is drawn. */
  function cost(times=2){
    const finish = () => gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel)
    draw(); finish()
    let best = 1e9
    for(let i=0;i<times;i++){ const from = performance.now(); draw(); finish(); best = Math.min(best,performance.now()-from) }
    return last = best
  }
  /** What another step would take. Some of the work does not depend on the number of pixels, a third as long as nobody knows better. */
  const still = ms => Math.min(fixed||ms*.3,ms*.9)
  const would = (i,ms) => (still(ms)+(ms-still(ms))*(ratio(i)/ratio(step))**2)*(steps[i][2]?EXTRA:1)/(steps[step][2]?EXTRA:1)
  /** The best step that leaves room, going by the time of the present one. Where fewer pixels hardly help, sharpness is worth more. */
  const fitting = ms => { const room = Math.max(ROOM,still(ms)*1.3); let i = top(); while(i<floor()&&would(i,ms)>room) i++; return i }
  const settle = () => { late = calm = sum = seen = 0; rest = .5 }
  function plan(){
    due = false
    if(chip===2) return
    if(mode==='high'||mode==='ultra'){ cost(); rest = .5; return }
    fixed = 0
    let ms = cost()
    const from = step, next = steps[step+1]
    if(ms>ROOM&&next&&next[0]===steps[step][0]&&ratio(step+1)<ratio(step)){
      // Two sizes of the same picture show what the pixels cost and what they do not.
      const large = ratio(step)**2, small = ratio(++step)**2, less = cost()
      fixed = Math.max(ms*.05,(less*large-ms*small)/(large-small))
      step = from
    }
    // The estimate gets better with every look, but it never returns to something that was already too slow.
    for(let i=0;i<3;i++){
      const to = fitting(ms)
      if(to===step||to<step&&i) break
      step = to; ms = cost()
    }
    limit = SLOW; settle()
  }
  begin()
  return {
    get level(){ return steps[step][0] },
    get scale(){ return steps[step][1] },
    get ultra(){ return Boolean(steps[step][2]) },
    /** Pixels per point for a picture with this size in points. */
    ratio(width,height){ area = width*height; return ratio(step) },
    get mode(){ return mode },
    set mode(value){ mode = quality.mode = value; begin() },
    /** Screens with 120 pictures a second show every second one: steady steps look calmer than 8 and 16
     * milliseconds in turn. A strong graphics card draws them all. */
    early(ms){ return ms<(steps[step][2]&&last&&last<6?SOON/2:SOON) },
    /** Pictures per second, pixels per point, and the milliseconds of the last timed picture. */
    get report(){ return {rate,ratio:ratio(step),level:steps[step][0],ultra:Boolean(steps[step][2]),ms:last} },
    /** Another part of the page may have changed the choice. */
    refresh(){ if(mode!==quality.mode){ mode = quality.mode; begin() } rest = 1; rate = span = drawn = 0 },
    /** Another level looks different and costs something else. */
    renew(){ due = true; rest = Math.max(rest,.6) },
    /** Called with the milliseconds since the last picture. */
    judge(ms){
      if(ms>200){
        // One long gap is a break. Several in a row are a computer that is far too slow for this picture.
        if(ms<2500&&++heavy>2&&(mode==='auto'||mode==='low')){ heavy = 0; step = Math.min(floor(),step+3); settle() }
        return
      }
      heavy = 0
      span += ms; drawn++
      if(span>=1000){ rate = Math.round(drawn*1000/span); span = drawn = 0 }
      // The first pictures after a change or a break say nothing.
      if(rest>0){ rest -= ms/1000; return }
      if(due){ plan(); return }
      if(mode==='high'||mode==='ultra') return
      sum += ms; seen++
      if(ms>limit){ late += ms/1000*(ms>34?1.6:1); calm = 0 }   // More than about one late picture in six is a stutter that everybody sees.
      else{ late = Math.max(0,late-ms/1000*.35); if(ms<FAST) calm += ms/1000 }
      if(late>.55){
        const mean = sum/seen, end = floor(), now = chip===2||step>=end?mean:cost(1)
        // A browser that saves power shows 30 pictures a second, however little there is to draw. Fewer pixels would not help.
        if(now<IDLE) limit = mean*1.3
        else if(step<end) step = Math.min(end,chip===2?step+(ms>40?2:1):Math.max(step+1,Math.min(step+4,fitting(now))))
        wait = Math.min(120,wait*1.5)
        settle()
      }else if(calm>wait&&step>top()){
        // Up only if the time of a picture says that it will fit. Trying it out would make the game stumble again and again.
        if(chip===2||would(step-1,cost(1))<ROOM-1) step--
        else wait = Math.min(120,wait*1.5)
        settle()
      }
    }
  }
}
