"""Scheduled documentation, text proposals and masking of the service chapters. No network needed.

PYTHONPATH=desktop/src:live-source:nutadoc:tests python tests/check_nutadoc_watch.py
"""
import asyncio
import json
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from fastapi.testclient import TestClient
from app.demo.nutanix import snap

from app.api.export import ExportRequest, _unpack
from app.models.report import ReportOptions
from app.models.snapshot import CollectionError
from app.prism.client import PrismCredentials
from app.renderers import render_excel, render_html, render_word
from app.renderers.suggest import TARGETS, decision_rows, request
from app.watch import Plan, Watches

now = [datetime(2027, 1, 2, 12, 0, tzinfo=UTC)]
LOGIN = PrismCredentials(host="pc.example.test", username="leser", password="geheim-4711")
state = snap.model_copy(deep=True)
state.history = []


# When a run is due ------------------------------------------------------------------
berlin = Plan(hour=2, minute=30, zone="Europe/Berlin")
assert berlin.last_due(datetime(2027, 1, 2, 12, tzinfo=UTC)) == datetime(2027, 1, 2, 1, 30, tzinfo=UTC)
assert berlin.last_due(datetime(2027, 7, 2, 12, tzinfo=UTC)) == datetime(2027, 7, 2, 0, 30, tzinfo=UTC), "summer time"
assert berlin.next_due(datetime(2027, 1, 2, 12, tzinfo=UTC)) == datetime(2027, 1, 3, 1, 30, tzinfo=UTC)
assert berlin.next_due(datetime(2027, 1, 2, 0, tzinfo=UTC)) == datetime(2027, 1, 2, 1, 30, tzinfo=UTC)
weekly = Plan(every="week", weekday=6, hour=3, offset_minutes=60, zone="Not/AZone")
assert weekly.last_due(datetime(2027, 1, 2, 12, tzinfo=UTC)) == datetime(2026, 12, 27, 2, 0, tzinfo=UTC)
assert weekly.next_due(datetime(2027, 1, 2, 12, tzinfo=UTC)) == datetime(2027, 1, 3, 2, 0, tzinfo=UTC)


class Client:
    fail = False

    def __init__(self, login):
        assert login.password == "geheim-4711"

    async def connect(self):
        if Client.fail:
            raise OSError("no route to host")
        return SimpleNamespace(pc_version="pc.2027.1")

    async def aclose(self):
        pass


async def collect(client, metadata, *, collect_vms):
    found = state.model_copy(deep=True)
    found.metadata = metadata
    found.vms = found.vms if collect_vms else []
    return found


class Keyring(dict):
    def get_password(self, *key): return self.get(key)
    def set_password(self, service, name, value): self[service, name] = value
    def delete_password(self, *key): del self[key]


async def schedule(folder):
    ring = Keyring()

    def make():
        found = Watches(clock=lambda: now[0], client=Client, collect=collect)
        found.configure(folder, store=ring, persistent=True)
        return found

    watches = make()
    uid = watches.add(LOGIN, Plan(hour=2, keep=3, zone="UTC"), state, ReportOptions(), False).id
    assert len(watches.list()) == 1 and not ring
    assert stat.S_IMODE((folder / uid / "watch.json").stat().st_mode) == 0o600
    await watches.tick()
    assert len(watches.get(uid).runs) == 1, "nothing is due on the first day"

    async def night(days=1):
        now[0] += timedelta(days=days)
        await watches.tick()
        return watches.get(uid).runs[-1]

    gone = state.vms.pop()
    state.clusters[0].storage_pools[0].used_bytes += 10**12
    run = await night()
    assert (run.status, run.added, run.removed, run.changed) == ("ok", 0, 1, 0), run
    assert run.items[0].name == gone.name
    await watches.tick()
    assert len(watches.get(uid).runs) == 2, "only once a night"

    # An area that could not be read must not look like a removal, tonight or tomorrow.
    kept, state.vms = state.vms, []
    state.collection_errors.append(CollectionError(namespace="vmm", message="HTTP 500", occurred_at=now[0]))
    run = await night()
    assert (run.status, run.removed, run.gaps) == ("partial", 0, ["vmm"]), run
    state.vms, state.collection_errors = kept, []
    run = await night()
    assert (run.status, run.added, run.changed) == ("ok", 0, 0), run

    # A failed night is tried again after an hour, at most three times.
    Client.fail = True
    run = await night()
    assert run.status == "failed" and "no route" in run.message
    for _ in range(6):
        now[0] += timedelta(hours=1)
        await watches.tick()
    assert sum(r.status == "failed" for r in watches.get(uid).runs) == 3
    Client.fail = False
    for _ in range(4):
        assert (await night()).status == "ok"
    watch = watches.get(uid)
    files = {r.file for r in watch.runs if r.file}
    assert watch.runs[0].file in files and len(files) == 3, files
    assert {p.name for p in (folder / uid).glob("*.gz")} == files
    newest, handover = watches.document(watch)
    assert len(newest.history) == len(watch.runs) and len(handover.vms) == len(newest.vms) + 1
    old, _ = watches.document(watch, watch.runs[0].file)
    assert len(old.history) == 1

    # Nothing on disk knows the password. After a restart it is missing, unless it was to be kept.
    for path in folder.rglob("*"):
        assert path.is_dir() or b"geheim-4711" not in path.read_bytes(), path
    watches = make()
    assert watches.login(watches.get(uid)) is None
    assert (await night()).message == "login"
    watches.set_login(watches.get(uid), LOGIN, True)
    assert ring and (await watches.run(uid)).status == "ok"
    watches = make()
    assert (await night()).status == "ok"
    watches.remove(uid)
    assert not ring and not any(folder.iterdir()) and not watches.list()


with TemporaryDirectory() as directory:
    asyncio.run(schedule(Path(directory) / "auto"))


# Masking of the new chapters -----------------------------------------------------------
full = snap
names = {c.name for c in full.clusters} | {h.name for c in full.clusters for h in c.hosts} | {v.name for v in full.volume_groups}
names |= {k.name for k in full.kubernetes_clusters} | {s.name for s in full.object_stores} | {b.name for s in full.object_stores for b in s.buckets}
names |= {d.name for s in full.database_services for d in s.databases if len(d.name) > 6} | {c.subject for c in full.certificates if "." in c.subject}
names |= {i.name for e in full.history for i in e.items if "-" in i.name} | {full.metadata.customer_name}
masked, _, options = _unpack(ExportRequest(snapshot=full, options={"masked": True}))


def clean(data: bytes, where: str):
    for name in names:
        assert name.encode() not in data, (where, name)


clean(render_html(masked, options=options).encode(), "html")
for make, kind in ((lambda: render_word(masked, options=options, byline=""), "word"), (lambda: render_excel(masked), "excel")):
    from io import BytesIO
    from zipfile import ZipFile

    with ZipFile(BytesIO(make())) as archive:
        for entry in archive.namelist():
            clean(archive.read(entry), f"{kind} {entry}")

# Proposals: the request is masked, and the page can put the names back.
rows = decision_rows(full)
assert len(rows) > 8 and sum(bool(r["reason"]) for r in rows) == len(full.metadata.decision_reasons)
for target in [*TARGETS, *(f"decision:{r['id']}" for r in rows)]:
    prepared = request(full, target)
    clean(json.dumps(prepared["messages"], ensure_ascii=False).encode(), target)
    assert prepared["names"] and len(prepared["messages"][1]["content"]) < 12000


# The suite: schedules over HTTP, and the shared AI connection ------------------------------
from nutaflow_desktop import app as suite  # noqa: E402
from nutaflow_desktop.config_store import AIConnection, ConfigStore  # noqa: E402
from nutaflow_desktop.launcher import load_nutadoc  # noqa: E402
from nutaflow_desktop.projects import ProjectStore  # noqa: E402

asked = []


async def answer(connection, messages, **_):
    asked.append((connection.model, messages))
    return " Ein Vorschlag. "


suite.call_provider = answer
with TemporaryDirectory() as directory:
    path = Path(directory)
    secrets = Keyring()
    config = ConfigStore(data_dir=path, secrets=secrets)
    doc = load_nutadoc()
    app = suite.create_app(config_store=config, project_store=ProjectStore(path / "p.sqlite3"), nutadoc_app=doc, session_token="t")
    with TestClient(app) as client:
        assert client.get("/nutadoc/api/watch").status_code == 403
        client.get("/desktop/session?token=t")
        assert client.get("/nutadoc/api/watch").json() == {"available": True, "persistent": True, "watches": []}
        assert client.get("/nutadoc/api/texts/available").json()["available"] is False
        assert client.post("/nutadoc/api/texts/suggest", json={"messages": [{"role": "user", "content": "x"}]}).status_code == 409
        config.save_ai(AIConnection(provider="openai", base_url="https://ai.example.test/v1", model="m"), "k")
        prepared = client.post("/nutadoc/api/export/suggestion", json={"snapshot": full.model_dump(mode="json"), "target": "management_summary"}).json()
        assert not asked, "preparing must not send anything"
        assert client.post("/nutadoc/api/texts/suggest", json={"messages": prepared["messages"]}).json() == {"text": "Ein Vorschlag."}
        assert asked == [("m", prepared["messages"])]

        doc.state.watches._client, doc.state.watches._collect = Client, collect
        body = {"plan": {"hour": 2}, "snapshot": full.model_dump(mode="json"), "remember": True}
        assert client.post("/nutadoc/api/watch", json=body).status_code == 401, "needs a connection"
        session = doc.state.prism_sessions.create(SimpleNamespace(credentials=LOGIN), "pc", [{"uuid": "other"}])
        headers = {"X-NutaDoc-Session": session}
        assert client.post("/nutadoc/api/watch", json=body, headers=headers).status_code == 409, "snapshot of another site"
        doc.state.prism_sessions.get(session).clusters = [{"uuid": full.clusters[0].uuid}]
        made = client.post("/nutadoc/api/watch", json=body, headers=headers)
        assert made.status_code == 200 and "geheim" not in made.text and made.json()["has_login"]
        url = f"/nutadoc/api/watch/{made.json()['id']}"
        assert client.post(url + "/run").status_code == 202
        for _ in range(100):
            view = client.get("/nutadoc/api/watch").json()["watches"][0]
            if not view["busy"]:
                break
        assert len(view["runs"]) == 2 and view["runs"][1]["status"] == "ok", view["runs"]
        page = client.get(url + "/document.html")
        assert page.status_code == 200 and "sandbox" in page.headers["content-security-policy"] and full.metadata.customer_name in page.text
        assert "allow-same-origin" not in page.headers["content-security-policy"]
        assert client.get(url + "/document.pdf").content.startswith(b"%PDF")
        assert client.get(url + "/document.pdf?file=../../desktop.json").status_code == 404
        assert client.get("/nutadoc/api/watch/..%2f..%2f/snapshot").status_code == 404
        texts = {"metadata": full.metadata.model_dump(mode="json") | {"operational_notes": "Montags nachsehen"}, "options": {"masked": True}}
        assert client.put(url + "/texts", json=texts).status_code == 200
        masked_page = client.get(url + "/document.html").text
        assert "Montags nachsehen" in masked_page and full.clusters[0].name not in masked_page
        assert client.put(url + "/plan", json={"paused": True}).json()["next"] is None
        assert client.delete(url).status_code == 204 and client.get("/nutadoc/api/watch").json()["watches"] == []
        assert not any(service.endswith("NutaDoc") for service, _ in secrets)
print("Schedules, history, masking of the new chapters and text proposals OK")
