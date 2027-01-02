"""NutaLLM reads Prism Central over v4, falls back to v3, and stops after a wrong password.

The same practice cluster answers once as v4 and once as v3; the tools must say the same about it.
It is no substitute for a run against a real Prism Central.
"""
import asyncio
import json
import re

import httpx
from app.demo import lab
from nutaflow_desktop.nutapi import NEWEST, RESOURCES
from nutallm import prism_v4, tools_prism as tools
from nutallm.config import Settings
from nutallm.prism import PrismClient, PrismError
from nutallm.tools import ToolError, ToolRegistry
from nutallm.tools_actions import register_action_tools
from nutallm.tools_ssh import HostDirectory

DATA = lab.build()
PATHS = {re.sub(r"/v4\.\d+/", "/", r["path"]): key for key, r in RESOURCES.items() if r["target"] == "Prism Central"}
NAMES = {"host": {x["extId"]: x["hostName"] for x in DATA["hosts"]}, "subnet": {x["extId"]: x["name"] for x in DATA["subnets"]},
         "category": {x["extId"]: (x["key"], x["value"]) for x in DATA["categories"]}}
KEYS = {"vm": "vms", "host": "hosts", "cluster": "clusters", "subnet": "subnets", "image": "images", "alert": "alerts", "task": "tasks"}
# What v3 would say about the same cluster
V3 = {kind: [prism_v4.KINDS[kind][2](row, NAMES) for row in DATA[key]] for kind, key in KEYS.items()}
V3["host"] += prism_v4.manager_hosts(V3["cluster"], V3["host"])
V3["network_security_rule"] = [{"metadata": {"uuid": "p1"}, "status": {"name": "SAP", "resources": {"app_rule": {"action": "APPLY", "target_group": {"x": 1}, "inbound_allow_list": [{}, {}]}}}}]
SERIES = lambda *values: [{"timestamp": f"2027-01-02T08:0{i}:00Z", "value": v} for i, v in enumerate(values)]  # noqa: E731


def client(versions, seen, *, v3=False, status=404, denied=()):
    def answer(request):
        path, query = request.url.path, request.url.params
        seen.append(f"{request.method} {path}")
        if path.startswith("/api/nutanix/v3/"):
            kind = {"vms": "vm", "network_security_rules": "network_security_rule"}.get(path.split("/")[4], path.split("/")[4][:-1])
            if not v3 or kind not in V3 or not path.endswith("/list"):
                return httpx.Response(404)
            body = json.loads(request.content)
            rows = [x for x in V3[kind] if body.get("filter") != "resolved==false" or x["status"]["resources"]["title"] in {a["title"] for a in DATA["alerts"] if not a["isResolved"]}]
            if kind == "task":
                rows = sorted(rows, key=lambda x: x["creation_time"], reverse=True)
            start = body.get("offset", 0)
            return httpx.Response(200, json={"entities": rows[start:start + body["length"]], "metadata": {"total_matches": len(rows)}})
        if path.startswith("/PrismGateway/"):
            rows = [{"storage_container_uuid": c["containerExtId"], "name": c["name"], "max_capacity": c["maxCapacityBytes"], "replication_factor": 2} for c in DATA["storage"]]
            return httpx.Response(200, json={"entities": rows[int(query.get("offset", 0)):]}) if v3 and "storage_containers" in path else httpx.Response(404)
        area = path.split("/")[2]
        if area not in versions:
            return httpx.Response(status, text="<html>")
        if request.method == "OPTIONS":
            return httpx.Response(200, json={"data": f"v4.{versions[area]}"})
        asked = re.search(r"/v4\.(\d+)/", path)
        assert int(asked[1]) <= versions[area], path
        plain = path.replace(asked[0], "/")
        if plain in denied:
            return httpx.Response(403)
        if "/stats/storage-containers/" in plain or "/stats/clusters/" in plain:
            assert plain.rsplit("/", 1)[1] in {x.get("containerExtId") or x["extId"] for x in DATA["storage"] + DATA["clusters"]}
            return httpx.Response(200, json={"data": {"storageCapacityBytes": SERIES(1, 4 << 40), "storageUsageBytes": SERIES(1, 1 << 40), "controllerNumIops": SERIES(7, 0), "controllerAvgIoLatencyuSecs": SERIES(900, 850)}})
        key = PATHS.get(plain)
        if key is None:
            return httpx.Response(404)
        rows = DATA[key]
        assert query.get("$filter") in (None, "isResolved eq false") and int(query["$limit"]) <= 100
        if query.get("$filter"):
            rows = [x for x in rows if not x["isResolved"]]
        if order := query.get("$orderby"):
            field, way = order.split()
            assert field in rows[0] and way == "desc"
            rows = sorted(rows, key=lambda x: x[field], reverse=True)
        page, size = int(query["$page"]), int(query["$limit"])
        return httpx.Response(200, json={"data": rows[page * size:(page + 1) * size], "metadata": {"totalAvailableResults": len(rows)}})
    return PrismClient(Settings(), httpx.MockTransport(answer), host="192.0.2.10", user="read", password="only")


ALL = dict.fromkeys(NEWEST, 9)
assert prism_v4.NEWEST == NEWEST, "prism_v4.NEWEST and nutapi-web/catalog.js name different versions"


async def main():
    questions = {
        "vms": lambda p: tools.vm_list(p, limit=100), "vm": lambda p: tools.vm_get(p, "sap-app-01"), "on": lambda p: tools.vm_list(p, "sap", "ON"),
        "alerts": tools.alerts_list, "triage": tools.alert_triage, "tasks": tools.tasks_list, "images": tools.images_list,
        "subnets": tools.subnets_list, "compare": tools.cluster_compare,
    }  # fmt: skip
    new = {}
    for name, ask in questions.items():
        seen, seen_old = [], []
        new[name] = await ask(client(ALL, seen))
        assert not any("/v3/" in x for x in seen), (name, seen)
        prism = client({}, seen_old, v3=True)
        assert new[name] == await ask(prism), name
        assert any("/v3/" in x for x in seen_old) and set(prism.read_by.values()) == {"v3"}
        for status in (403, 500, 503, 200):
            assert new[name] == await ask(client({}, [], v3=True, status=status)), (name, status)
        assert new[name] == await ask(client(dict.fromkeys(NEWEST, 0), [])), name
    assert new["vms"].startswith("60 VM(s) gefunden") and "Host -" in new["vms"] and not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-", new["vms"])
    assert "96 GiB" in new["vm"] and "10.0.110.20" in new["vm"] and "SCSI0 500 GiB" in new["vm"] and "Kategorien: keine" not in new["vm"]
    assert "ZXJn" not in new["tasks"] and "RUNNING" in new["tasks"]
    print("The same answers over v4 and v3 OK")

    seen = []
    text = await tools.cluster_overview(client(ALL, seen))
    assert text.count("  - ") == len(V3["host"]) and "1.0 TiB von 4.0 TiB (25%)" in text and not any("/v3/" in x for x in seen), text
    text = await tools.cluster_overview(client({}, [], v3=True))
    assert text.count("  - ") == len(V3["host"]) and "Speicher je" not in text
    text = await tools.storage_containers_list(client(ALL, []))
    assert "1.0 TiB / 4.0 TiB (25%)" in text and "IOPS 0 | Ø Latenz 850 µs" in text, text
    text = await tools.storage_containers_list(client({}, [], v3=True))
    assert text.count("\n- ") == len(DATA["storage"]) and "Stats nicht verfügbar" in text, text
    assert "3 Flow-Policy" in await tools.flow_policies_list(client(ALL, []))
    assert "SAP | ENFORCE | Typ APPLICATION" in await tools.flow_policies_list(client({}, [], v3=True))
    text = await tools.vm_snapshots_list(client(ALL, []), "sap-app-01")  # the lab has no vm-recovery-points, as v4.0 and v4.1
    assert "VM sap-app-01" in text, text
    text = await tools.nutadoc_inventory(client(ALL, [], denied=["/api/networking/config/vpcs"]), "networking")
    assert '"unavailable"' in text and "Management" in text
    text = await tools.nutadoc_inventory(client({}, [], v3=True), "governance")
    assert "SAP" in text and "unavailable" in text
    prism = client({"vmm": 2}, [], v3=True)
    await tools.subnets_list(prism)
    text = await tools.prism_capabilities(prism)
    assert "VMs (v4.2): verfügbar" in text and "v3 gelesen: subnet" in text, text
    assert "Flow Network Security (v4.0): Endpunkt nicht gefunden" in text
    print("Storage, policies, recovery points, inventory and capabilities OK")

    # Without the right to read names the VM list still works and does not claim that a VM has no host
    text = await tools.vm_list(client(ALL, [], denied=["/api/clustermgmt/config/hosts"]), power_state="ON")
    assert "Host -" not in text and text.startswith(str(sum(v["powerState"] == "ON" for v in DATA["vms"])))

    # SSH targets: a Prism Central VM must never count as a CVM, or the wrong login goes there
    directories = []
    for prism in (client(ALL, []), client({}, [], v3=True)):
        directory = HostDirectory(prism)
        await directory.resolve("192.0.2.10")
        directories.append((directory.pc_ips, directory._map))
    assert directories[0] == directories[1] and len(directories[0][1]) > 11
    managers = {n["cvm"] for c in V3["cluster"] if "PRISM_CENTRAL" in c["status"]["resources"]["config"]["service_list"] for n in c["status"]["resources"]["nodes"]}
    assert managers and directories[0][0] == managers, (managers, directories[0][0])

    # One wrong password is one request, and a host that is away is not asked again over v3
    for make, status in ((lambda r: httpx.Response(401), 401), (None, None)):
        seen = []

        def gone(request, make=make, seen=seen):
            seen.append(request.url.path)
            if make:
                return make(request)
            raise httpx.ConnectError("away")
        prism = PrismClient(Settings(), httpx.MockTransport(gone), host="192.0.2.10", user="read", password="wrong")
        try:
            await prism.list("cluster", length=20)
            raise AssertionError
        except PrismError as error:
            assert error.status == status and len(seen) == 1, (error.status, seen)
    try:
        await tools.flow_policies_list(client({}, [], status=403))
        raise AssertionError
    except PrismError as error:
        assert error.status == 403
    # A missing area is not asked again with every question
    seen = []
    prism = client({}, seen, v3=True)
    for _ in range(3):
        await prism.list("vm")
    assert sum("vmm" in x for x in seen) == 2, seen
    # What changes something looks where it writes: in v3, also at the VMs behind the first page of 500
    extra = [{**V3["vm"][0], "metadata": {"uuid": f"x{i}"}, "status": {"name": f"x{i}", "resources": {}}} for i in range(600)]
    last = {"metadata": {"uuid": "last"}, "status": {"name": "last-vm", "resources": {"nic_list": [{"subnet_reference": {"uuid": "free"}}]}}}
    net = {"metadata": {"uuid": "free"}, "status": {"name": "Spare", "resources": {"vlan_id": 999}}}
    before = V3["vm"], V3["subnet"], V3["cluster"]
    V3["vm"], V3["subnet"], V3["cluster"] = [*extra, last], [net], V3["cluster"][-1:]
    seen, registry = [], ToolRegistry()
    register_action_tools(registry, client(ALL, seen, v3=True), None, None)
    try:
        await registry.get("subnets_delete").preview(names=["Spare"])
        raise AssertionError("a subnet in use must not be offered for deletion")
    except ToolError as error:
        assert "last-vm" in str(error), error
    assert seen and all("/v3/" in x for x in seen), seen
    V3["vm"], V3["subnet"], V3["cluster"] = before
    print("Missing rights, wrong password, SSH targets and the check before deleting OK")


asyncio.run(main())
