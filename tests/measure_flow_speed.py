"""Times the pictures of the three games on this computer. Needs Playwright, CHROME and the smoke-test PYTHONPATH.
SIZE=1512x860 and DOTS=2 pretend another screen, HEADLESS=0 shows the window."""
import os, re, sys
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
    args = ["--ignore-gpu-blocklist"]+(["--use-angle=metal"] if sys.platform=="darwin" else [])
    browser = playwright.chromium.launch(headless=os.getenv("HEADLESS","1")=="1", executable_path=os.getenv("CHROME"), args=args)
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
    wide,high=map(int,os.getenv("SIZE","1512x860").split("x"))
    page=browser.new_page(viewport={"width":wide,"height":high},device_scale_factor=float(os.getenv("DOTS","2")))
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
    print('chip',scene.evaluate("""()=>{const g=document.createElement('canvas').getContext('webgl2'),i=g.getExtension('WEBGL_debug_renderer_info');return g.getParameter(i?i.UNMASKED_RENDERER_WEBGL:g.RENDERER)}"""))
    # The game fills the window, like in full screen.
    page.evaluate("()=>{const f=document.querySelector('#nf3dFrame');f.style.cssText='position:fixed;inset:0;width:100vw;height:100vh;z-index:99999;border:0';for(let p=f.parentElement;p&&p!==document.body;p=p.parentElement)p.style.cssText+=';transform:none;filter:none;contain:none;overflow:visible;z-index:99999'}")
    def measure(name):
        """Time for a picture at each quality, then what the automatic one settles for with the game running"""
        for mode in ('ultra','high','low'):
            result=scene.evaluate("(_,mode)=>{tour.pace.mode=mode;for(let i=0;i<90;i++)tour.pace.judge(16);return tour.pace.report}",mode)
            print(f"{name:14}{mode:6}{result['ms']:7.1f} ms at {result['ratio']:.2f} pixels per point",flush=True)
        scene.evaluate("()=>{tour.pace.mode='auto'}")
        page.wait_for_timeout(9000)
        result=scene.evaluate("()=>tour.pace.report")
        print(f"{name:14}auto  {result['ms']:7.1f} ms at {result['ratio']:.2f} pixels per point, level {result['level']}{' ultra' if result['ultra'] else ''}, {result['rate']} pictures a second",flush=True)
    scene.evaluate("()=>tour.startMission()")
    measure('Walkthrough')
    scene.evaluate("()=>{tour.leave()}")
    for button,name,level,ready in (('#driveMode','Firewall City','night',"tour.mission.phase='drive'"),('#cryptMode','Dæmon','crypt','tour.begin()')):
        frame.locator(button).evaluate('el=>el.click()')
        frame.locator('.levels:visible').wait_for(timeout=60000)
        scene.evaluate("(_,[level,ready])=>{tour.startMission(level);eval(ready)}",[level,ready])
        page.wait_for_timeout(1500)
        measure(name)
        scene.evaluate("()=>{tour.leave?.(true)}")
        frame.locator('body').evaluate("()=>world.leaveCity?.()")
        frame.locator('body').evaluate("()=>world.leaveCrypt?.()")
    assert not errors, errors
    browser.close()
    service.should_exit=True
