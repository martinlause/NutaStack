// Picture quality of the walkthrough and of Firewall City. It starts with a guess from the name of the graphics chip and
// then follows the speed of the computer, down and up again. The player can also choose it.
const KEY = 'nutaflow_walk_quality'
export const MODES = ['auto','high','low']
const SHARES = [1,.88,.76,.65,.55]   // share of the pixels per side, the first thing to go when pictures come too late
const SLOW = 21, FAST = 18.2          // milliseconds per picture: below 48 a second is too slow, above 55 is fine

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

/**
 * Chooses one of `count` levels, 0 is the best. Within a level the number of pixels moves first, because that costs
 * nothing but sharpness. `scale` is the share of the pixels to draw.
 */
export function createPace(renderer,count){
  const first = Math.min(count-1,guess(renderer))
  let mode = quality.mode, step = 0, start = 0, late = 0, calm = 0, wait = 12, rest = 1, climbed = false
  let sum = 0, seen = 0, falls = [], limit = SLOW
  // Steps go through the shares of a level before the next level begins at a higher share again.
  const steps = []
  for(let level=0;level<count;level++) for(const [i,share] of SHARES.entries()) if(level===count-1||i<3) steps.push([level,share])
  const begin = () => {
    start = step = steps.findIndex(([level])=>level===(mode==='high'?0:mode==='low'?count-2:first))
    late = calm = sum = seen = 0; wait = 12; rest = 1; falls = []; limit = SLOW; climbed = false
  }
  begin()
  return {
    get level(){ return steps[step][0] },
    get scale(){ return steps[step][1] },
    get mode(){ return mode },
    set mode(value){ mode = quality.mode = value; begin() },
    /** Another part of the page may have changed the choice. */
    refresh(){ if(mode!==quality.mode){ mode = quality.mode; begin() } rest = 1 },
    /** Called with the milliseconds since the last picture. */
    judge(ms){
      if(mode==='high'||ms>200) return
      // The first pictures after a change or a break say nothing.
      if(rest>0){ rest -= ms/1000; return }
      sum += ms; seen++
      if(ms>limit){ late += ms/1000*(ms>34?1.6:1); calm = 0 }
      else{ late = Math.max(0,late-ms/1000*1.5); if(ms<FAST) calm += ms/1000 }
      const mean = sum/seen
      if(late>.55&&step<steps.length-1){
        // A browser that saves power draws 30 pictures a second, however little there is to draw.
        falls.push([step,mean])
        const [from,before] = falls.at(-4)||[]
        if(before&&mean>before*.93&&mean<40){ step = from; limit = mean*1.3; falls = [] }
        else step = Math.min(step+(ms>40?2:1),steps.length-1)
        // Whoever had just climbed up waits longer before the next try.
        if(climbed) wait = Math.min(240,wait*2)
        climbed = false
        late = calm = sum = seen = 0; rest = .5
      }else if(calm>wait&&step>(mode==='low'?start:0)){ step--; climbed = true; falls = []; calm = sum = seen = 0; rest = .5 }
    }
  }
}
