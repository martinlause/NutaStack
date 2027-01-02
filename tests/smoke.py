"""Exercise the desktop routes using local synthetic data."""
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import load_nutadoc
from nutaflow_desktop.projects import ProjectStore
from nutaflow_desktop.updates import CURRENT_TAG

root = Path(__file__).resolve().parents[1]
with TemporaryDirectory() as state:
    path = Path(state)
    app = create_app(
        config_store=ConfigStore(data_dir=path),
        project_store=ProjectStore(path / "projects.sqlite3"),
        frontend_path=root / "live-source/static-index.html",
        nutapi_path=root / "nutapi-web",
        nutapi_live_path=root / "nutapi-live/static",
        nutadoc_app=load_nutadoc(),
        session_token="smoke",
    )
    with TestClient(app) as client:
        for route, expected in {
            "/": "MIT-Lizenz",
            "/license": "MIT License",
            "/nutaflow/": "const APP_VERSION = '2.78.2';",
            "/nutaflow/nutaflow-logo-full.webp": "",
            "/nutaflow/3d/index.html": "NutaFlow · 3D",
            "/nutaflow/3d/flow-game.js": "createGame",
            "/nutaflow/3d/flow-guide.js": "createGuide",
            "/nutaflow/3d/flow-sound.js": "createSound",
            "/nutaflow/3d/flow-trench.js": "createTrench",
            "/nutaflow/3d/flow-flight.js": "createFlight",
            "/nutaflow/3d/flow-drive.js": "createDrive",
            "/nutaflow/3d/flow-city.js": "createCity",
            "/nutaflow/3d/flow-threats.js": "createThreats",
            "/nutaflow/3d/flow-map.js": "createMap",
            "/nutaflow/3d/flow-show.js": "createShow",
            "/nutaflow/3d/flow-quality.js": "createPace",
            "/nutaflow/3d/flow-car.js": "createGarage",
            "/nutaflow/3d/flow-drive-sound.js": "createDriveSound",
            "/nutaflow/3d/flow-levels.js": "createChooser",
            "/nutaflow/3d/flow-worlds.js": "WORLDS",
            "/nutaflow/3d/flow-signs.js": "shopBoards",
            "/nutaflow/3d/flow-neon.js": "createNeon",
            "/nutaflow/3d/flow-glider.js": "buildGlider",
            "/nutaflow/3d/flow-life.js": "createLife",
            "/nutaflow/3d/flow-crypt.js": "createCrypt",
            "/nutaflow/3d/flow-crypt-map.js": "createDungeon",
            "/nutaflow/3d/flow-crypt-look.js": "createHalls",
            "/nutaflow/3d/flow-crypt-beings.js": "createBeings",
            "/nutaflow/3d/flow-crypt-loot.js": "writeCodex",
            "/nutaflow/3d/flow-crypt-sound.js": "createCryptSound",
            "/nutaflow/3d/flow-levels.css": ".levels",
            "/nutaflow/3d/flow-drive.css": "#driveCard",
            "/nutaflow/3d/flow-crypt.css": "#cryptHud",
            "/nutaflow/3d/flow-game.css": "#gameCard",
            "/nutaflow/3d/three.min.js": "three.js 0.188.0",
            "/nutadoc/": "NutaDoc",
            "/nutacheck/": "Was hast du vor?",
            "/nutapi/": "Prism live abfragen",
            "/nutapi/live/": "Gemeinsames Prism-Profil",
            "/desktop.js": "Aktuelles Projekt als JSON exportieren",
        }.items():
            response = client.get(route)
            assert response.status_code == 200 and expected in response.text, route
        flow = client.get("/nutaflow/").text
        for product in ("ontap-external-nfs", "foundation-central-appliance", "foundation-central-appliance-v2"):
            assert f"id:'{product}'" in flow

        assert '/stack-extras.js' in flow
        assert 'id="helpModal"' not in flow
        assert 'lokalen SQLite-Datenbanken' in client.get('/stack-extras.js').text
        assert all(term not in flow for term in (
            "nkp-mla-2", "kommander-forwardauth", "cncf-distribution-registry",
            "CloudNativePG", 'id="releaseNotes"', "internes Sprachmodell in NKP",
        ))
        assert client.post("/nutapi/api/query", json={}).status_code == 403
        assert client.post("/nutacheck/api/run", json={}).status_code == 403
        assert client.put("/api/desktop/language", json={"language": "fr"}).status_code == 403
        assert client.post("/api/desktop/updates/install").status_code == 403
        assert 'data-stack-language' in client.get("/").text
        assert client.get("/stack-shell.css").status_code == 200
        for route, current in (("/", "/"), ("/nutaflow/", "/nutaflow/"), ("/nutacheck/", "/nutacheck/"),
                               ("/nutadoc/", "/nutadoc/"), ("/nutapi/", "/nutapi/"),
                               ("/nutapi/live/", "/nutapi/")):
            page = client.get(route).text
            assert 'class="stack-navigation"' in page
            assert f'<span class="stack-version-number">{CURRENT_TAG[1:]}</span>' in page
            assert f'href="{current}" aria-current="page"' in page

        for route in ("/nutaflow/", "/nutadoc/", "/nutapi/", "/nutapi/live/"):
            assert 'src="/stack-language.js"' in client.get(route).text, route
        client.get("/desktop/session?token=smoke", follow_redirects=False)
        assert client.put("/api/desktop/language", json={"language": "wrong"}).status_code == 422
        assert client.post("/api/desktop/updates/install").status_code == 409
        assert client.put("/api/desktop/language", json={"language": "fr"}).status_code == 204
        assert (path / "language.txt").read_text(encoding="utf-8").strip() == "fr"
        assert '"saved": "fr"' in client.get("/stack-language.js").text
        fixture = {"app": "NutaFlow", "customerName": "Test", "environments": [],
                   "foundationExport": {"ipmiPassword": "fixture"}}
        result = client.post("/api/desktop/projects", json={"name": "Test", "data": fixture})
        assert result.status_code == 201
        exported = client.get(f"/api/desktop/projects/{result.json()['id']}/export")
        assert exported.json() == {**fixture, "foundationExport": {}}
        assert client.post("/nutapi/api/query", json={}).status_code == 400
        assert client.get("/api/desktop/ai").status_code == 200
        active = result.json()["id"]
        workspace = "/api/desktop/workspace"
        other = client.post("/api/desktop/projects", json={"name":"Beta","data":fixture}).json()["id"]
        assert client.put(workspace,json={"id":"unknown"}).status_code == 404
        assert client.put(workspace,json={"id":active}).status_code == 204
        template = dict(title="VMs",resource="vms",field="name",op="eq",value="test",sort="",limit="25",fields=["name"])
        assert client.put(workspace,json={"id":active,"templates":[dict(template,password="test")]}).status_code == 422
        assert client.put(workspace,json={"id":active,"templates":[template]}).status_code == 204
        assert client.get(workspace).json()["templates"] == [template]
        assert client.put(workspace,json={"id":other}).status_code == 204
        assert client.get(workspace).json()["templates"] == []
        assert client.get(workspace).json()["active"]["name"] == "Beta"
        assert client.put(workspace,json={"id":active}).status_code == 204
        assert client.get(workspace).json()["templates"] == [template]

        import io, zipfile
        from xml.etree import ElementTree as ET
        from app.models.snapshot import Snapshot
        from app.renderers.excel import render_excel
        timestamp = "2026-12-01T10:00:00Z"
        before = Snapshot(metadata=dict(customer_name="Example",created_at=timestamp,
            created_by="test",pc_version="test"),vms=[dict(uuid="vm-1",name="old",
            mac_addresses=["00:00:00:00:00:00"],source=dict(namespace="vmm",api_version="v4.0",collected_at=timestamp))])
        after = before.model_copy(deep=True)
        after.vms[0].name="new"
        with zipfile.ZipFile(io.BytesIO(render_excel(after,before))) as book:
            for name in book.namelist():
                ET.fromstring(book.read(name))
            assert b"Dashboard" in book.read("xl/workbook.xml")
            assert b"Changes" in book.read("xl/workbook.xml")
            assert b"hyperlink " in book.read("xl/worksheets/sheet1.xml")
            assert any(b"Changed" in book.read(n) and b"old" in book.read(n) for n in book.namelist())
            assert any(b"&apos;VMs&apos;!A2" in book.read(n) for n in book.namelist())
print("Desktop routes, MIT notice, project export and authentication passed.")
