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
            "/nutadoc/": "NutaDoc",
            "/nutapi/": "Prism live abfragen",
            "/nutapi/live/": "Gemeinsames Prism-Profil",
            "/desktop.js": "Aktuelles Projekt als JSON exportieren",
        }.items():
            response = client.get(route)
            assert response.status_code == 200 and expected in response.text, route
        flow = client.get("/nutaflow/").text
        for product in ("ontap-external-nfs", "foundation-central-appliance", "foundation-central-appliance-v2"):
            assert f"id:'{product}'" in flow

        assert 'id="helpTitle">Technische Details' in flow
        assert "lokalen SQLite-Datenbank" in flow
        assert all(term not in flow for term in (
            "nkp-mla-2", "kommander-forwardauth", "cncf-distribution-registry",
            "CloudNativePG", 'id="releaseNotes"', "internes Sprachmodell in NKP",
        ))
        assert client.post("/nutapi/api/query", json={}).status_code == 403
        assert client.put("/api/desktop/language", json={"language": "fr"}).status_code == 403
        assert client.post("/api/desktop/updates/install").status_code == 403
        assert 'data-stack-language' in client.get("/").text
        assert client.get("/stack-shell.css").status_code == 200
        for route, current in (("/", "/"), ("/nutaflow/", "/nutaflow/"),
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
print("Desktop routes, MIT notice, project export and authentication passed.")
