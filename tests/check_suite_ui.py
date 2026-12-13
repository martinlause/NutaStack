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
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import bound_loopback_socket, load_nutadoc
from nutaflow_desktop.projects import ProjectStore

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as temp, sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True, executable_path=os.getenv("CHROME"))
    state = Path(temp)
    def server():
        listener, port = bound_loopback_socket()
        host = f"127.0.0.1:{port}"
        app = create_app(
            config_store=ConfigStore(data_dir=state),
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
    locales = page.evaluate("window.NutaStackLanguage.catalog.map(item=>item[0])")
    assert len(locales)==20
    for code in locales:
        page.select_option(".suite-language", code)
        expect(page.locator("html")).to_have_attribute("lang", "de" if code=="hes" else code)
        assert page.locator("h1").inner_text()==page.evaluate("suiteText('Arbeitsbereich','Workspace')")
        assert page.locator("#update-check").inner_text()==page.evaluate("suiteText('Auf Updates prüfen','Check for updates')")
    page.select_option(".suite-language","de")
    page.goto(base+"/nutallm/")
    expect(page.locator(".stack-links a[href='/nutallm/']")).to_have_attribute("aria-current","page")
    page.wait_for_timeout(1200)
    assert not errors,errors
    expect(page.locator("#meta")).to_contain_text("desktop")
    page.screenshot(path="/private/tmp/stack040/llm.png")
    for code in ['en','de']:
        page.select_option('.suite-language',code)
        expect(page.locator('html')).to_have_attribute('lang',code)
    page.get_by_role('link',name='KI-Anbindung / Ollama',exact=True).click()
    page.wait_for_selector('#nfAiProvider')
    page.select_option('#nfAiProvider','ollama')
    expect(page.locator('#nfAiUrl')).to_have_value('http://127.0.0.1:11434/v1')
    page.goto(base+'/')
    page.locator("#prism-title").click()
    expect(page.locator("#shared-prism")).to_be_visible()
    for name in ["Alpha","Beta"]:
        data={"app":"NutaFlow","values":{"PE":"192.0.2.1","PC":"192.0.2.2","ADMIN":"192.0.2.3","AHV":"192.0.2.4"},"vlans":{"PE":"110"}}
        assert page.request.post(base+"/api/desktop/projects",data={"name":name,"data":data}).ok
    page.goto(base+"/")
    page.get_by_text("Alpha → NutaFlow").click()
    page.wait_for_url(base+"/nutaflow/")
    expect(page.locator("#in-PE")).to_have_value("192.0.2.1")
    for width,theme,language in [(1366,"dark","de"),(390,"light","en"),(1024,"dark","de")]:
        page.set_viewport_size(dict(width=width,height=890))
        for slug in ("","nutaflow","nutadoc","nutapi","nutapi/live"):
            page.goto(base+"/"+(slug+"/" if slug else ""))
            expect(page.locator(".suite-project option:checked")).to_have_text("Alpha")
            page.select_option(".suite-mode",theme)
            page.select_option(".suite-language",language)
            page.wait_for_function("v=>document.documentElement.dataset.stackMode===v",arg=theme)
            expect(page.locator(".stack-links [aria-current=page]")).to_have_count(1)
            page.locator(".stack-version summary").press("Enter")
            expect(page.locator(".stack-version-number")).to_be_visible()
            page.keyboard.press("Escape")
            expect(page.locator(".stack-version-number")).not_to_be_visible()
            page.locator(".stack-version summary").blur()
            page.screenshot(path=shots/f'suite-{width}-{slug.replace("/","-") or "home"}.png')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(slug,width)
            if slug=="nutaflow":
                expect(page.locator("#btnFirewallHandoff")).to_have_text(
                    "Firewall rule package (Excel)" if language=="en" else "Firewall-Regelpaket (Excel)")
                page.locator('#sideNav [data-page="foundation"]').evaluate('button=>button.click()')
                expect(page.locator("#fmProgress")).to_contain_text("Basic settings" if language=="en" else "Basisdaten")
            if slug=="nutadoc":
                with page.expect_file_chooser() as picker:
                    page.locator(".suite-entry section").last.locator("button").first.click()
                picker.value.set_files([])
                page.locator(".suite-entry section").first.locator("button").first.click()
                expect(page.locator(".suite-entry")).not_to_be_visible()
        print(width,theme,language,"navigation, snapshot picker and connection form OK",flush=True)
    page.goto(base+"/nutadoc/")
    example=Snapshot(metadata=dict(pc_version="demo",customer_name="Example",created_by="Test",created_at="2026-12-01T10:00:00Z"))
    page.locator(".suite-entry input[type=file]").set_input_files({
        "name":"demo.json","mimeType":"application/json","buffer":example.model_dump_json().encode()
    })
    with page.expect_download() as inventory:
        page.locator(".suite-inventory button").click()
    assert inventory.value.suggested_filename.startswith("nutaview-")
    with ZipFile(inventory.value.path()) as archive:
        assert "xl/workbook.xml" in archive.namelist()
    print("NutaView snapshot to Excel OK",flush=True)
    page.goto(base+"/nutapi/")
    page.select_option("#operator","eq")
    page.fill("#name","web")
    page.on("dialog",lambda d:d.accept("Test") if d.type=="prompt" else d.accept())
    page.locator(".stack-context button").first.click()
    expect(page.locator("main .stack-context select option")).to_have_count(2)
    page.locator(".stack-context button").last.click()
    page.wait_for_url(base+"/nutapi/live/")
    expect(page.locator("#filters .value")).to_have_value("web")
    expect(page.locator("#url")).to_have_value("")
    page.evaluate("()=>{items=[{name:'example'}];render()}")
    page.locator("#table td").first.click()
    expect(page.locator("#json-path")).to_contain_text("name")
    page.goto(base+"/")
    page.get_by_text("Beta → NutaFlow").click()
    page.wait_for_url(base+"/nutaflow/")
    expect(page.locator("#in-PE")).to_have_value("192.0.2.1")
    assert not page.request.get(base+"/api/desktop/workspace").json()["templates"]
    with page.expect_download() as download:
        page.locator("#btnFirewallHandoff").evaluate("button=>button.click()")
    with ZipFile(download.value.path()) as archive:
        sheets=archive.read("xl/workbook.xml").decode()
        for name in ["Anleitung","Regeln","Parameter","Adressen","Services","Offene Punkte","Detailmatrix"]:
            assert name in sheets,name
    assert not errors,errors
    print("Template isolation, query transfer, JSON selection and firewall workbook OK")
    browser.close()
    service.should_exit=True
