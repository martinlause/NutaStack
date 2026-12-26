"""Checks of Firewall City, the drive in NutaFlow 3D. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
import os, re
from pathlib import Path
from tempfile import TemporaryDirectory
import threading, time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import bound_loopback_socket, load_nutadoc
from nutaflow_desktop.projects import ProjectStore

class MemorySecrets:
    def __init__(self):self.values={}
    def get_password(self,service,account):return self.values.get((service,account))
    def set_password(self,service,account,value):self.values[service,account]=value
    def delete_password(self,service,account):self.values.pop((service,account),None)

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as temp, sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"),
                                         args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    state = Path(temp)
    def server():
        listener, port = bound_loopback_socket()
        host = f"127.0.0.1:{port}"
        app = create_app(
            config_store=ConfigStore(data_dir=state,secrets=MemorySecrets()),
            project_store=ProjectStore(state / "projects.sqlite3"),
            frontend_path=root / "live-source/static-index.html",
            vendor_path=root / "public-release/nutaflow-standalone/vendor",
            nutapi_path=root / "nutapi-web",
            nutapi_design_css=root / "assets/nutastack-design.css",
            nutapi_live_path=root / "nutapi-live/static",
            nutadoc_app=load_nutadoc(),
            session_token="browser-check",
            allowed_hosts={host},
        )
        service = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True).start()
        for attempt in range(100):
            if service.started: return f"http://{host}", service
            time.sleep(.05)
        raise RuntimeError("Server did not start")

    base, service = server()
    page=browser.new_page(viewport={"width":1366,"height":890})
    page.set_default_timeout(20000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.goto(base+"/desktop/session?token=browser-check")
    page.goto(base+"/nutaflow/")
    page.evaluate("""()=>{
      for(const [role,value] of Object.entries({
        PE:'10.0.0.11',PC:'10.0.0.51',Admin:'10.99.0.0/24',AHV:'10.0.0.1'
      })){
        const field=document.querySelector('#in-'+role)
        field.value=value
        for(const name of ['input','change'])field.dispatchEvent(new Event(name,{bubbles:true}))
      }
    }""")
    page.locator('.side-features a[href$="#diagram"]').click()
    page.locator('#nf3d3d').click()
    frame=page.frame_locator('#nf3dFrame')
    frame.locator('[data-mode="walk"]').click()
    expect(frame.locator('body')).to_have_class(re.compile(r'\bgame\b'))
    scene=frame.locator('#scene')
    # Software rendering is slow, so the checks move the world on by themselves. Only the drawing stops.
    scene.evaluate("()=>{tour.frame=()=>{}}")
    # Follows the arrows with the keys of a player.
    autopilot="""(seconds,opt={})=>{
  const p=tour.car,k=tour.keys;let hits=0
  const bend=a=>Math.atan2(Math.sin(a),Math.cos(a))
  for(let i=0;i<seconds*60;i++){
    const m=tour.mission
    if(!m||m.phase!=='drive')break
    const g=tour.gates[m.at],o=m.orders[m.at],pick=opt.wrong?o.options.findIndex(n=>n!==o.answer&&!o.denied.has(n)):o.options.indexOf(o.answer)
    if(tour.wagon!==pick)tour.choose(pick)
    const r=tour.route;let j=1;while(j<r.length-1&&Math.hypot(r[j][0]-p.x,r[j][1]-p.z)<17)j++
    let [tx,tz]=r[j]||[g.x,g.z]
    const s=Math.sin(g.h),c=Math.cos(g.h),a=(p.x-g.x)*s-(p.z-g.z)*c,q=(p.x-g.x)*c+(p.z-g.z)*s
    const next=r[j-1]||[p.x,p.z]
    if(j>=r.length-1){const way=a>0?-1:1,want=o.options[pick].startsWith('TCP')?5.9:-5.7,ahead=Math.abs(a)>42?a+way*12:a+way*14;tx=g.x+s*ahead+c*want;tz=g.z-c*ahead+s*want}
    else{const dx=tx-p.x,dz=tz-p.z,l=Math.hypot(dx,dz)||1;tx-=dz/l*4;tz+=dx/l*4}
    const t=bend(Math.atan2(tx-p.x,-(tz-p.z))-p.h),far=Math.hypot(tx-p.x,tz-p.z)
    k.clear()
    if(t>.05)k.add('d');if(t<-.05)k.add('a')
    const v=j<r.length-1?Math.max(13,Math.min(34,far*.55)):18
    if(Math.abs(t)>1.2&&p.speed>9||p.speed>v+3)k.add('s');else if(p.speed<v)k.add('w')
    window.stuck=p.speed<1.5?(window.stuck||0)+1:0
    if(window.stuck>70){window.back=50;window.stuck=0}
    if(window.back>0){window.back--;k.clear();k.add('s');k.add(t>0?'a':'d')}
    tour.advance(1/60)
    if(opt.until&&eval(opt.until))break
  }
  k.clear();const m=tour.mission;return m&&{phase:m.phase,at:m.at,ttl:Math.round(m.ttl),shields:m.shields,first:m.first,score:m.score,elapsed:Math.round(m.elapsed),stars:tour.stars,x:Math.round(p.x),z:Math.round(p.z),speed:p.speed.toFixed(1)}
}"""
    def ride(seconds,**options):
        return scene.evaluate("(_,[seconds,options])=>("+autopilot+")(seconds,options)",[seconds,options])

    # The walkthrough stays as it is until somebody asks for the city.
    expect(frame.locator('#city')).to_be_hidden()
    frame.locator('#driveMode').click()
    # Building the city takes a moment without a graphics card.
    expect(frame.locator('body')).to_have_class(re.compile(r'\bdrive\b'),timeout=60000)
    for hidden in ('#world','.portline','#realMode','#products'):
        expect(frame.locator(hidden)).to_be_hidden()
    scene.evaluate("""()=>{
      window.draw=tour.frame.bind(tour)
      tour.frame=()=>{}
      window.go=seconds=>{for(let i=0;i<seconds*60;i++)tour.advance(1/60)}
      // A fixed order of questions and streets keeps the result the same in every run.
      let n=23757
      Math.random=()=>(n=n*16807%2147483647)/2147483647
    }""")
    # Free ride: every firewall opens, and Ziggy explains it.
    scene.evaluate("""()=>{
      const g=tour.gates[0],s=Math.sin(g.h),c=Math.cos(g.h)
      Object.assign(tour.car,{x:g.x-s*36+c*5.9,z:g.z+c*36+s*5.9,h:g.h,vx:s*18,vz:-c*18})
      tour.keys.add('w');go(3);tour.keys.clear()
    }""")
    expect(frame.locator('.drive-ask')).to_contain_text('1 von')
    expect(frame.locator('#driveRadio p')).to_contain_text('eine Verbindung zu')
    # Nobody drives through a house, and a kerb does not throw the car into the air.
    inside=scene.evaluate("""()=>{
      let bad=0,high=0
      for(let k=0;k<24;k++){
        Object.assign(tour.car,{x:0,z:0,y:0,h:k*.26,vx:Math.sin(k*.26)*40,vz:-Math.cos(k*.26)*40,vy:0,spin:0})
        tour.keys.add('w')
        for(let i=0;i<90;i++){
          tour.advance(1/60)
          const m=v=>Math.abs(((v+45)%90+90)%90-45)
          if(m(tour.car.x)>17&&m(tour.car.z)>17)bad++
          // The upper level of a firewall is a way up that counts as none.
          if(!tour.gates.some(g=>Math.hypot(g.x-tour.car.x,g.z-tour.car.z)<60))high=Math.max(high,tour.car.y)
        }
      }
      tour.keys.clear()
      return [bad,high<3]
    }""")
    assert inside==[0,True], inside

    # The orders: an opening that any key skips, then three cars with one allowed port.
    frame.locator('#driveStart').click()
    expect(frame.locator('#driveTitle')).to_be_visible()
    scene.press('x')
    expect(frame.locator('#driveTitle')).to_be_hidden()
    expect(frame.locator('#driveWagons button')).to_have_count(3)
    wrong=scene.evaluate("""()=>tour.mission.orders.filter(o=>{
      const allowed=rows.filter(r=>endpoint(r,'Source').id===o.link.a.id&&endpoint(r,'Destination').id===o.link.b.id).flatMap(channels)
      return o.options.length!==3||o.options.some(name=>allowed.includes(name)!==(name===o.answer))
    }).length""")
    assert wrong==0, wrong
    # A hint names the service, never the port.
    ttl=scene.evaluate("()=>tour.mission.ttl")
    scene.press('i')
    expect(frame.locator('#driveRadio p')).to_contain_text('Gesucht ist')
    assert scene.evaluate("()=>tour.mission.ttl")==ttl-5
    # The wrong level costs time, but no shield.
    level=scene.evaluate("""()=>{
      const g=tour.gates[0],o=tour.mission.orders[0],s=Math.sin(g.h),c=Math.cos(g.h),up=o.answer.startsWith('TCP')
      tour.choose(o.options.indexOf(o.answer))
      Object.assign(tour.car,{x:g.x-s*9+c*(up?-5.7:5.9),z:g.z+c*9+s*(up?-5.7:5.9),y:up?0:5.6,h:g.h,vx:s*15,vz:-c*15})
      go(.6)
      return [tour.mission.shields,tour.mission.at,Math.hypot(tour.car.x-g.x,tour.car.z-g.z)>25]
    }""")
    assert level==[3,0,True], level
    expect(frame.locator('#driveToast')).to_contain_text(re.compile('fährt (oben|unten)'))
    # A wrong port wrecks the car. The game explains the rule and goes on with another one.
    result=ride(80,wrong=True)
    assert result['phase']=='wreck' and result['shields']==2, result
    scene.evaluate("()=>go(4)")
    expect(frame.locator('#drivePanel h2')).to_contain_text('DENY')
    expect(frame.locator('.drive-rule')).to_contain_text('keine Regel')
    expect(frame.locator('#drivePanel>p button')).to_have_count(2)
    frame.locator('#drivePanel>p button').first.click()
    expect(frame.locator('#drivePanel')).to_be_hidden()
    assert scene.evaluate("()=>[tour.mission.phase,tour.stars].join()")=='drive,1'
    # The patrol comes, and whoever stands still ends up in quarantine.
    caught=scene.evaluate("""()=>{
      const ttl=tour.mission.ttl
      tour.keys.add(' ')
      let time=0
      while(tour.stars&&time<30){go(.5);time+=.5}
      tour.keys.clear()
      return [tour.stars,Math.round(ttl-tour.mission.ttl-time)]
    }""")
    assert caught[0]==0 and 11<=caught[1]<=13, caught
    # Pause stops the clock.
    scene.press('Escape')
    expect(frame.locator('#drivePanel h2')).to_have_text('Pause')
    assert scene.evaluate("()=>{const t=tour.mission.ttl;go(1);return t-tour.mission.ttl}")==0
    frame.locator('#drivePanel').get_by_role('button',name='Weiter').click()

    # All orders with the real physics.
    scene.evaluate("()=>{tour.startMission()}")
    result=ride(200)
    print(result)
    assert result['phase']=='finale' and result['first']==6 and result['shields']==3, result
    scene.evaluate("()=>go(11)")
    expect(frame.locator('#drivePanel h2')).to_have_text('Alle Pakete zugestellt')
    expect(frame.locator('#drivePanel li')).to_have_count(6)
    scene.evaluate("()=>draw(performance.now())")
    page.set_viewport_size({'width':390,'height':808})
    assert frame.locator('body').evaluate('el=>el.scrollWidth<=el.clientWidth')
    page.set_viewport_size({'width':1366,'height':890})
    # A result leads back to its rule in the walkthrough.
    port=frame.locator('#drivePanel li b').nth(2).text_content()
    frame.locator('#drivePanel li button').nth(2).click()
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\b(drive|mission)\b'))
    expect(frame.locator('#world')).to_be_visible()
    expect(frame.locator('#ports [aria-pressed=true]')).to_have_text(port)
    # A filter during a mission ends it cleanly, and Escape leaves the city.
    scene.evaluate("()=>{tour.frame=()=>{}}")
    frame.locator('#driveMode').click()
    expect(frame.locator('body')).to_have_class(re.compile(r'\bdrive\b'))
    frame.locator('#driveStart').click()
    scene.evaluate("()=>{$('query').value='443';filter()}")
    expect(frame.locator('body')).not_to_have_class(re.compile(r'\bmission\b'))
    scene.press('Escape')
    expect(frame.locator('#city')).to_be_hidden()
    assert not errors, errors
    service.should_exit=True
    print('Firewall City checks passed')
