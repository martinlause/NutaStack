"""Offline UI regression checks. Run with Playwright, CHROME and the smoke-test PYTHONPATH."""
import os
from zipfile import ZipFile
from app.models.snapshot import Snapshot
from pathlib import Path
from tempfile import TemporaryDirectory
import threading, time
import uvicorn
from playwright.sync_api import sync_playwright, expect
from nutaflow_desktop.app import create_app
from nutaflow_desktop.updates import CURRENT_TAG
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
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"))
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
    shots = Path(os.environ.get("UI_SHOTS",temp))
    shots.mkdir(parents=True, exist_ok=True)
    page=browser.new_page(viewport={"width":1366,"height":890})
    page.set_default_timeout(5000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base+"/") else route.abort())
    page.goto(base+"/desktop/session?token=browser-check")
    page.wait_for_selector(".suite-project")
    page.goto(base+'/nutaflow/')
    page.evaluate("document.querySelector('#nf3d3d').click()")
    frame=page.frame_locator('#nf3dFrame')
    expect(frame.locator('#motion')).to_have_text('Pause')
    page.evaluate("""()=>{
      const f=document.querySelector('#nf3dFrame').contentWindow
      const rows=['443','53','22'].map((Port,i)=>({SourceType:'PC',DestinationType:['CVM','DNS','AHV'][i],Port,Protocol:'TCP'}))
      f.postMessage({type:'nutaflow:matrix',version:1,project:{ruleRows:rows}},location.origin)
      f.postMessage({type:'nutaflow:focus',version:1,rule:rows[1]},location.origin)
    }""")
    expect(frame.locator('#rule')).to_have_value('1')
    page.evaluate("""()=>{for(let n=document.querySelector('#nf3dFrame');n;n=n.parentElement)n.style.setProperty('display','block','important')}""")
    graph=frame.locator('svg')
    expect(graph.locator('animateMotion')).to_have_count(1)
    before=graph.locator('g').first.get_attribute('transform')
    graph.hover()
    page.mouse.down()
    page.mouse.move(350,300,steps=6)
    page.mouse.up()
    assert graph.locator('g').first.get_attribute('transform')!=before
    frame.locator('#quiz').click()
    frame.locator('#answers button',has_text='53').click()
    expect(frame.locator('#info')).to_contain_text('✓')
    frame.locator('#quiz').click()
    frame.locator('#open').click()
    expect(page.locator('#previewFilter')).to_have_value('53')
    assert not errors, errors
    service.should_exit=True
