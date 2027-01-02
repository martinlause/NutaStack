"""NutAPI: one resource list, the practice cluster, API versions, the way back to the old API, and every resource clicked once.

Runs against a rebuilt Prism Central. It is no substitute for a run against a real one.
"""
import asyncio
import os
import re
import threading
import time
from tempfile import TemporaryDirectory
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from app.collectors.orchestrator import run_collection
from app.demo import lab
from app.demo.nutanix import snap
from app.models.snapshot import SnapshotMetadata
from app.prism.client import PrismClient, PrismCredentials
from nutaflow_desktop.nutapi import NEWEST, RESOURCES, QueryError, build_params, nested, run_query

ROOT = Path(__file__).resolve().parents[1]
DATA = lab.build()
PATHS = {re.sub(r"/v4\.\d+/", "/", r["path"]): key for key, r in RESOURCES.items() if r["target"] == "Prism Central"}


def prism(versions, seen, *, v3=True, status=404):
    """A Prism Central with these minor versions per v4 area. Areas that are missing answer with `status`."""
    def answer(request):
        path = request.url.path
        seen.append((request.method, path))
        if "wrong" in request.headers["authorization"]:
            return httpx.Response(401)
        if path.startswith("/api/nutanix/v3/"):
            if not v3:
                return httpx.Response(404)
            row = lambda uid, name, resources, cluster=None: {"metadata": {"uuid": uid}, "status": {"name": name, "resources": resources, "cluster_reference": {"uuid": cluster}}}  # noqa: E731
            rows = {
                "vms/list": [row(f"v{i}", f"{'web' if i % 2 else 'db'}-{i}", {"memory_size_mib": 1024 * i, "num_sockets": i, "num_vcpus_per_socket": 1, "power_state": "ON"}, "c1") for i in range(1, 7)],
                "clusters/list": [row("c1", "NTX-A", {"config": {"service_list": ["AOS"]}})],
                "hosts/list": [row("h1", "AHV1", {"num_cpu_cores": 48}, "c1")],
            }.get(path.removeprefix("/api/nutanix/v3/"))
            return httpx.Response(200, json={"entities": rows, "metadata": {"total_matches": len(rows)}}) if rows else httpx.Response(404)
        area = path.split("/")[2]
        if area not in versions:
            return httpx.Response(status, text="<html>")
        if request.method == "OPTIONS":
            return httpx.Response(200, json={"data": f"v4.{versions[area]}"})
        asked = re.search(r"/v4\.(\d+)/", path)
        key = PATHS.get(path.replace(asked[0], "/"))
        if key is None or int(asked[1]) > versions[area]:
            return httpx.Response(404)
        page, size = int(request.url.params["$page"]), int(request.url.params["$limit"])
        rows = DATA[key]
        return httpx.Response(200, json={"data": rows[page * size:(page + 1) * size], "metadata": {"totalAvailableResults": len(rows)}})
    return httpx.MockTransport(answer)


def ask(resource, transport, **more):
    body = {"resource": resource, "target": RESOURCES[resource]["target"], "url": "https://prism.example.test:9440",
            "username": "read", "password": "only", **more}
    return asyncio.run(run_query(body, transport))


# The practice cluster: up to date, consistent, and NutaDoc reads the same environment out of it
text = (ROOT / "nutapi-web/lab.js").read_text(encoding="utf-8")
assert text == lab.script(), "nutapi-web/lab.js is old: PYTHONPATH=nutadoc python -m app.demo.lab nutapi-web/lab.js"
assert set(DATA) == set(PATHS.values()), set(DATA) ^ set(PATHS.values())
assert (len(DATA["clusters"]) - 1, len(DATA["hosts"]), len(DATA["vms"])) == (3, 11, 60)
ids = {key: {x.get("extId") or x.get("containerExtId") for x in rows} for key, rows in DATA.items()}
assert all(len(ids[key]) == len(rows) and None not in ids[key] for key, rows in DATA.items())
for vm in DATA["vms"]:
    assert vm["cluster"]["extId"] in ids["clusters"] and ("host" in vm) == (vm["powerState"] == "ON")
    assert not vm.get("host") or vm["host"]["extId"] in ids["hosts"]
    assert all(n["networkInfo"]["subnet"]["extId"] in ids["subnets"] for n in vm["nics"])
    assert all(d["backingInfo"]["storageContainer"]["extId"] in ids["storage"] for d in vm["disks"])
    assert {c["extId"] for c in vm["categories"]} <= ids["categories"]
assert all(p["vmRecoveryPoints"][0]["vmExtId"] in ids["vms"] for p in DATA["recovery"])
assert all(a["clusterUUID"] in ids["clusters"] for a in DATA["alerts"])
assert all(set(p["securedGroups"]) <= ids["categories"] for p in DATA["policies"])
for resource in DATA:
    assert RESOURCES[resource]["path"].split("/")[2] in NEWEST, resource
    for column in RESOURCES[resource]["columns"]:
        assert any(nested(row, column) is not None for row in DATA[resource]), (resource, column)


async def documented():
    seen = []
    client = PrismClient(PrismCredentials(host="192.0.2.10", username="read", password="only"), transport=prism(dict.fromkeys(NEWEST, 0), seen, v3=False))
    await client.connect()
    meta = SnapshotMetadata(customer_name="Test", created_at=snap.metadata.created_at, created_by="Test", pc_version="x")
    found = await run_collection(client, meta, collect_vms=True)
    await client.aclose()
    return found
found = asyncio.run(documented())
assert [c.name for c in found.clusters] == [c.name for c in snap.clusters]
assert sorted((v.name, v.memory_bytes, tuple(v.ip_addresses)) for v in found.vms) == sorted((v.name, v.memory_bytes, tuple(v.ip_addresses)) for v in snap.vms)
assert [(s.name, s.vlan_id, s.ip_prefix) for s in found.networking.subnets] == [(s.name, s.vlan_id, s.ip_prefix) for s in snap.networking.subnets]
print("Practice cluster OK: 3 clusters, 11 hosts, 60 VMs, and NutaDoc reads the same from it")

# The version: the lower of both sides, and v4.0 if Prism does not say
for versions, wanted in (({"vmm": 9}, "v4.4"), ({"vmm": 2}, "v4.2"), ({"vmm": 0}, "v4.0")):
    seen = []
    answer = ask("vms", prism(versions, seen), limit=50)
    assert answer["path"] == f"/api/vmm/{wanted}/ahv/config/vms" and answer["fallback"] is None and len(answer["items"]) == 60, answer["path"]
    assert answer["request"].endswith("?%24page=0&%24limit=50") and not any("v3" in p for _, p in seen)
for resource, r in RESOURCES.items():
    if resource in DATA:
        assert len(ask(resource, prism(dict.fromkeys(NEWEST, 1), []))["items"]) == len(DATA[resource]), resource
assert len(ask("vms", prism({"vmm": 1}, []), limit=10, all_pages=False)["items"]) == 10

# Without v4 the old API answers, with the same filters, order and fields
for status in (404, 403, 503, 200):
    answer = ask("vms", prism({}, [], status=status), fields=["name", "memorySizeBytes"], order="memorySizeBytes desc",
                 filters=[{"field": "name", "op": "startswith", "value": "web"}, {"field": "memorySizeBytes", "op": "ge", "value": str(3 << 30)}])
    assert answer["fallback"] == "v3" and answer["items"] == [{"name": "web-5", "memorySizeBytes": 5 << 30}, {"name": "web-3", "memorySizeBytes": 3 << 30}], answer
assert ask("hosts", prism({}, []))["items"][0]["cluster"] == {"uuid": "c1", "name": "NTX-A"}
for resource, versions in (("recovery", {}), ("vms", {})):
    try:
        ask(resource, prism(versions, [], v3=False))
        raise AssertionError("no API at all must be an error")
    except QueryError as error:
        assert error.status == 404
# A wrong password is tried once and a wrong question stays visible
seen = []
def locked(request):
    seen.append(request.url.path)
    return httpx.Response(401)
try:
    ask("vms", httpx.MockTransport(locked))
    raise AssertionError
except QueryError as error:
    assert error.status == 401 and len(seen) == 1, seen
try:
    ask("vms", httpx.MockTransport(lambda r: httpx.Response(400)))
    raise AssertionError
except QueryError as error:
    assert error.status == 400
for bad in ({"filters": [{"field": "secret", "op": "eq", "value": "1"}]}, {"order": "password asc"}, {"fields": ["x"]}, {"limit": 101},
            {"filters": [{"field": "memorySizeBytes", "op": "ge", "value": "1 or 1"}]}):
    try:
        build_params({"resource": "vms", **bad})
        raise AssertionError(bad)
    except ValueError:
        pass
assert build_params({"resource": "vms", "filters": [{"field": "name", "op": "eq", "value": "O'Neil"}]})["$filter"] == "name eq 'O''Neil'"
assert build_params({"resource": "tasks", "filters": [{"field": "name", "op": "contains", "value": "VM"}]})["$filter"] == "contains(operationDescription,'VM')"
print("API versions and the way back to the old API OK")

# Nobody keeps a second list
for file in ("nutapi-web/app.js", "nutapi-live/static/app.js", "nutapi-live/static/extras.js", "desktop/src/nutaflow_desktop/nutapi.py", "desktop/src/nutaflow_desktop/static/workspace.js"):
    assert not re.search(r"/api/[a-z]+/v4\.\d", (ROOT / file).read_text(encoding="utf-8")), file

# The simulation as the website shows it, without a server behind it
import uvicorn
from nutaflow_desktop import nutapi
from nutaflow_desktop.app import create_app
from nutaflow_desktop.config_store import ConfigStore
from nutaflow_desktop.launcher import bound_loopback_socket, load_nutadoc
from nutaflow_desktop.projects import ProjectStore
from playwright.sync_api import expect, sync_playwright


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
server = ThreadingHTTPServer(("127.0.0.1", 0), lambda *a: Quiet(*a, directory=str(ROOT)))
threading.Thread(target=server.serve_forever, daemon=True).start()
with TemporaryDirectory() as temp, sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.getenv("CHROME"))
    page = browser.new_page()
    page.set_default_timeout(5000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    base = f"http://127.0.0.1:{server.server_port}"
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base) else r.abort())
    page.goto(base + "/nutapi-web/index.html")
    assert page.locator("#resource option").evaluate_all("o=>o.map(x=>x.value)") == [k for k in RESOURCES if k in DATA]
    page.select_option("#limit", "100")
    for resource in DATA:
        page.select_option("#resource", resource)
        page.click("#simulate")
        expect(page.locator("#results tbody tr")).to_have_count(min(len(DATA[resource]), 100))
        assert page.locator("#results th").all_inner_texts() == RESOURCES[resource]["columns"], resource
        assert RESOURCES[resource]["path"] in page.locator("#endpoint").inner_text(), resource
        for field, kind in RESOURCES[resource]["filters"].items():
            for op in ("eq", "ge", "le") if kind == "number" else ("eq", "startswith", "contains"):
                page.select_option("#filter-field", field)
                page.select_option("#operator", op)
                page.fill("#name", "2" if kind == "number" else "a")
                page.click("#simulate")
                assert field in page.locator("#endpoint").inner_text() and page.locator("#results table").count() == 1, (resource, field, op)
    for preset in ("web", "ram", "category", "task", "files"):
        page.select_option("#preset", preset)
        page.click("#simulate")
        assert page.locator("#results tbody tr").count(), f"example {preset} finds nothing"
    assert not errors, errors

    print(len(DATA), "resources clicked in the simulation OK")

    # The live query, with the rebuilt Prism Central behind it
    speaks = dict.fromkeys(NEWEST, 2)
    nutapi.run_query = lambda body: run_query(body, prism(speaks, []))
    listener, port = bound_loopback_socket()
    store = ConfigStore(data_dir=Path(temp))
    app = create_app(
        config_store=store, project_store=ProjectStore(Path(temp) / "p.sqlite3"), frontend_path=ROOT / "live-source/static-index.html",
        vendor_path=ROOT / "public-release/nutaflow-standalone/vendor", nutapi_path=ROOT / "nutapi-web",
        nutapi_design_css=ROOT / "assets/nutastack-design.css", nutapi_live_path=ROOT / "nutapi-live/static",
        nutadoc_app=load_nutadoc(), session_token="check", allowed_hosts={f"127.0.0.1:{port}"})
    service = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    threading.Thread(target=service.run, kwargs={"sockets": [listener]}, daemon=True).start()
    while not service.started:
        time.sleep(0.05)
    page = browser.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(f"http://127.0.0.1:{port}/desktop/session?token=check")
    page.goto(f"http://127.0.0.1:{port}/nutapi/live/")
    page.fill("#url", "https://prism.example.test:9440")
    page.fill("#username", "read")
    page.fill("#password", "only")
    for resource in DATA:
        page.select_option("#resource", resource)
        page.click("#run")
        expect(page.locator("#status")).to_have_text("Abfrage abgeschlossen.")
        assert page.locator("#table tbody tr").count() == len(DATA[resource]), resource
        minor = min(2, NEWEST[RESOURCES[resource]["path"].split("/")[2]])
        assert f"/v4.{minor}/" in page.locator("#endpoint").inner_text(), resource
    speaks.clear()
    page.select_option("#resource", "vms")
    page.locator("#filters .value").fill("web")
    page.locator("#filters .op").select_option("startswith")
    page.click("#run")
    expect(page.locator("#status")).to_have_text("API v4 antwortet nicht. Gelesen über die alte API v3, gezeigt in der Form von v4.")
    assert page.locator("#table tbody tr").count() == 3
    assert not errors, errors
    service.should_exit = True
print("Every resource asked live, and once through the old API, OK")
