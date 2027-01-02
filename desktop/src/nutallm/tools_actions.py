"""Ändernde Werkzeuge. Jedes hat (1) streng geprüfte Argumente, (2) eine Vorschau, die der SERVER erzeugt und die den
genauen Befehl bzw. Aufruf zeigt, und (3) einen Handler, der erst nach der Freigabe des Benutzers läuft (siehe agent.py).
Die Vorschau prüft vorab, ob die Aktion möglich und sinnvoll ist; wenn nicht, wird gar nicht erst gefragt."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import shlex
from typing import Any

from .prism import PrismClient
from .tools import Tool, ToolError, ToolRegistry
from .tools_ssh import CLEANUP_ROOTS, HostDirectory, Runner, validate_path

# Verzeichnisse, in denen laut Nutanix KB 1540 ("/home voll") aufgeräumt werden darf. Ein Ziel muss UNTER einem dieser
# Verzeichnisse liegen (nicht das Verzeichnis selbst). Alles andere ist tabu, auch /home/nutanix selbst.
DELETE_ROOTS = CLEANUP_ROOTS
_UUID = re.compile(r"^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$")
_FINAL = {"SUCCEEDED", "FAILED", "ABORTED"}


def validate_delete_target(path: str) -> str:
    p = validate_path(path, DELETE_ROOTS)
    if p in DELETE_ROOTS:
        raise ToolError(
            "Das Verzeichnis selbst wird nie gelöscht, nur Inhalte darin. Gib die einzelne Datei oder den Unterordner an."
        )
    return p


def register_action_tools(
    reg: ToolRegistry, prism: PrismClient, directory: HostDirectory | None, runner: Runner | None
) -> None:
    # ---- Datei/Ordner auf einer CVM löschen --------------------------------------------------------
    if directory and runner:

        async def delete_preview(host: str, path: str) -> str:
            ip = await directory.resolve(host)
            p = validate_delete_target(path)
            q = shlex.quote(p)
            info = await runner(ip, f"ls -ld --time-style=long-iso {q} 2>&1; du -sh {q} 2>&1 | tail -1", 60)
            if "No such file" in info or "cannot access" in info:
                raise ToolError(f"{p} existiert auf {ip} nicht.")
            return (
                f"Löschen auf CVM {ip}\nPfad: {p}\nBisheriger Zustand:\n{info}\n"
                f"Befehl: rm -rf -- {p}\nDas lässt sich nicht rückgängig machen."
            )

        async def delete_run(host: str, path: str) -> str:
            ip = await directory.resolve(host)
            p = validate_delete_target(path)
            q = shlex.quote(p)
            out = await runner(ip, f"rm -rf -- {q} && echo gelöscht; df -h /home | tail -1", 90)
            return out

        reg.register(
            Tool(
                "file_delete_cvm",
                "ÄNDERND (braucht Freigabe des Benutzers): Löscht eine Datei oder einen Ordner auf einer CVM, nur unterhalb der "
                "von der Nutanix-KB 1540 freigegebenen Aufräum-Verzeichnisse: "
                + ", ".join(DELETE_ROOTS)
                + ". "
                "Vorher mit cvm_diag (du_top/ls) prüfen, was dort liegt und ob es entbehrlich ist.",
                {
                    "type": "object",
                    "properties": {
                        "host": {"type": "string", "description": "CVM-IP oder Hostname"},
                        "path": {
                            "type": "string",
                            "description": "Absoluter Pfad der Datei/des Unterordners",
                        },
                    },
                    "required": ["host", "path"],
                },
                delete_run,
                requires_approval=True,
                preview=delete_preview,
            )
        )

        # ---- hängenden Ergon-Task auf "aborted" setzen ---------------------------------------------
        async def abort_preview(task_uuid: str) -> str:
            if not _UUID.match(task_uuid):
                raise ToolError("task_uuid muss die volle UUID sein (aus tasks_list).")
            t = await prism.get("task", task_uuid)
            status = t.get("status", "?")
            if status in _FINAL:
                raise ToolError(
                    f"Der Task ist schon beendet (Status {status}); da gibt es nichts abzubrechen."
                )
            return (
                f"Task auf Prism Central als abgebrochen markieren\nTask: {task_uuid}\nTyp: {t.get('operation_type')}, "
                f"Status {status}, {t.get('percentage_complete', '?')} %, seit {(t.get('creation_time') or '')[:16]}\n"
                f"Meldung: {(t.get('progress_message') or '-')[:120]}\n"
                f"Befehl (auf {prism.host}): ergon_update_task --task_uuid={task_uuid} --task_status=aborted\n"
                "Das setzt nur den Status in Ergon. Nur für wirklich hängende Tasks verwenden (z. B. 100 % und trotzdem 'laufend')."
            )

        async def abort_run(task_uuid: str) -> str:
            if not _UUID.match(task_uuid):
                raise ToolError("task_uuid muss die volle UUID sein.")
            ip = await directory.resolve(prism.host)
            out = await runner(
                ip, f"ergon_update_task --task_uuid={task_uuid} --task_status=aborted 2>&1 | tail -5", 60
            )
            await asyncio.sleep(3)
            t = await prism.get("task", task_uuid)
            return f"{out}\nStatus des Tasks jetzt: {t.get('status')}"

        reg.register(
            Tool(
                "task_abort",
                "ÄNDERND (braucht Freigabe): Setzt einen hängenden Task von Prism Central auf 'aborted'. Die volle UUID kommt aus "
                "tasks_list. Nur nutzen, wenn der Task offensichtlich hängt.",
                {
                    "type": "object",
                    "properties": {"task_uuid": {"type": "string", "description": "volle Task-UUID"}},
                    "required": ["task_uuid"],
                },
                abort_run,
                requires_approval=True,
                preview=abort_preview,
            )
        )

    # ---- VM ein-/ausschalten -----------------------------------------------------------------------
    modes = {
        "ON": ("ON", None, "Einschalten"),
        "OFF": ("OFF", "ACPI", "Herunterfahren über ACPI (sanft, das Gastsystem fährt herunter)"),
        "OFF_HARD": ("OFF", "HARD", "HARTES Ausschalten (wie Strom ziehen; Datenverlust im Gast möglich)"),
    }

    async def _find_vm(name: str) -> dict[str, Any]:
        ents = await prism.list_all("vm", old=True)
        hits = [e for e in ents if e["status"]["name"] == name]
        if not hits:
            raise ToolError(f"Keine VM mit genau dem Namen '{name}' gefunden (mit vm_list nachsehen).")
        return await prism.get("vm", hits[0]["metadata"]["uuid"])

    async def power_preview(name: str, action: str) -> str:
        state, _mech, label = modes[action]
        vm = await _find_vm(name)
        cur = (vm["spec"]["resources"].get("power_state") or "?").upper()
        if cur == state:
            raise ToolError(f"Die VM '{name}' ist bereits im Zustand {cur}.")
        host = (vm["status"]["resources"].get("host_reference") or {}).get("name") or "-"
        gpu = (
            " Achtung: die VM hat eine GPU (Passthrough), sie startet nur auf dem Host mit der Karte."
            if vm["spec"]["resources"].get("gpu_list")
            else ""
        )
        return (
            f"VM {name}: {label}\nBisher: {cur}, Host {host}.{gpu}\nAufruf: Prism Central v3 PUT /vms/{vm['metadata']['uuid']} (power_state={state}"
            + (f", Mechanismus {_mech}" if _mech else "")
            + ")"
        )

    async def power_run(name: str, action: str) -> str:
        state, mech, _label = modes[action]
        vm = await _find_vm(name)
        spec = vm["spec"]
        spec["resources"]["power_state"] = state
        if mech:
            spec["resources"]["power_state_mechanism"] = {
                "mechanism": mech,
                "guest_transition_config": (spec["resources"].get("power_state_mechanism") or {}).get(
                    "guest_transition_config", {}
                ),
            }
        await prism.put(
            "vm", vm["metadata"]["uuid"], {"api_version": "3.1.0", "metadata": vm["metadata"], "spec": spec}
        )
        for _ in range(20):  # bis zu ~60 s auf den neuen Zustand warten
            await asyncio.sleep(3)
            now = await prism.get("vm", vm["metadata"]["uuid"])
            cur = (now["status"]["resources"].get("power_state") or "?").upper()
            if cur == state:
                return f"VM {name} ist jetzt {cur}."
        return f"Der Auftrag wurde angenommen, die VM {name} ist aber nach 60 s noch nicht {state} (aktuell {cur}). Später mit vm_get prüfen."

    reg.register(
        Tool(
            "vm_power",
            "ÄNDERND (braucht Freigabe): Schaltet eine VM ein (ON), fährt sie sanft herunter (OFF, ACPI) oder schaltet sie hart aus (OFF_HARD). "
            "Nimm OFF, wenn nichts anderes verlangt ist. Vorher mit vm_get den Zustand prüfen.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "genauer VM-Name"},
                    "action": {"type": "string", "enum": list(modes)},
                },
                "required": ["name", "action"],
            },
            power_run,
            requires_approval=True,
            preview=power_preview,
        )
    )

    # ---- CPU/RAM einer ausgeschalteten VM anpassen -----------------------------------------------
    async def _find_vm_exact(name: str) -> dict[str, Any]:
        hits = [e for e in await prism.list_all("vm", old=True) if e["status"]["name"] == name]
        if not hits:
            raise ToolError(f"Keine VM mit genau dem Namen '{name}' gefunden.")
        if len(hits) > 1:
            raise ToolError(
                f"Mehrere VMs heißen '{name}'. Die Änderung wird aus Sicherheitsgründen nicht vorbereitet."
            )
        return await prism.get("vm", hits[0]["metadata"]["uuid"])

    def _validate_resize(sockets: int, vcpus_per_socket: int, memory_gib: int) -> None:
        if not 1 <= sockets <= 8:
            raise ToolError("sockets muss zwischen 1 und 8 liegen.")
        if not 1 <= vcpus_per_socket <= 64 or sockets * vcpus_per_socket > 128:
            raise ToolError(
                "vcpus_per_socket muss zwischen 1 und 64 liegen; insgesamt sind höchstens 128 vCPUs erlaubt."
            )
        if not 1 <= memory_gib <= 1024:
            raise ToolError("memory_gib muss zwischen 1 und 1024 liegen.")

    async def resize_preview(name: str, sockets: int, vcpus_per_socket: int, memory_gib: int) -> str:
        _validate_resize(sockets, vcpus_per_socket, memory_gib)
        vm = await _find_vm_exact(name)
        resources = vm["spec"]["resources"]
        state = (resources.get("power_state") or "?").upper()
        if state != "OFF":
            raise ToolError(
                f"VM '{name}' ist {state}. Für die CPU-/RAM-Änderung muss sie vorher ausgeschaltet werden; nutze vm_power separat."
            )
        old_sockets = resources.get("num_sockets", 1)
        old_vcpus = resources.get("num_vcpus_per_socket", 1)
        old_memory = resources.get("memory_size_mib", 0)
        new_memory = memory_gib * 1024
        if (old_sockets, old_vcpus, old_memory) == (sockets, vcpus_per_socket, new_memory):
            raise ToolError(f"VM '{name}' hat diese CPU- und RAM-Konfiguration bereits.")
        return (
            f"VM-Hardware ändern über Prism Central\nVM: {name}\n"
            f"Bisher: {old_sockets * old_vcpus} vCPU ({old_sockets} Sockel × {old_vcpus}) / {old_memory // 1024} GiB RAM\n"
            f"Neu: {sockets * vcpus_per_socket} vCPU ({sockets} Sockel × {vcpus_per_socket}) / {memory_gib} GiB RAM\n"
            f"Zustand: ausgeschaltet\nAufruf: Prism Central v3 PUT /vms/{vm['metadata']['uuid']}\n"
            "Die VM wird nicht gestartet. Prism Central kann die Änderung ablehnen, wenn Clusterkapazität oder VM-Konfiguration nicht ausreichen."
        )

    async def resize_run(name: str, sockets: int, vcpus_per_socket: int, memory_gib: int) -> str:
        _validate_resize(sockets, vcpus_per_socket, memory_gib)
        vm = await _find_vm_exact(name)
        resources = vm["spec"]["resources"]
        state = (resources.get("power_state") or "?").upper()
        if state != "OFF":
            raise ToolError(f"VM '{name}' ist inzwischen {state}; die Hardware wird nicht geändert.")
        resources["num_sockets"] = sockets
        resources["num_vcpus_per_socket"] = vcpus_per_socket
        resources["memory_size_mib"] = memory_gib * 1024
        await prism.put(
            "vm",
            vm["metadata"]["uuid"],
            {"api_version": "3.1.0", "metadata": vm["metadata"], "spec": vm["spec"]},
        )
        return (
            f"Änderungsauftrag an Prism Central gesendet: {name} – {sockets * vcpus_per_socket} vCPU, "
            f"{memory_gib} GiB RAM. Die VM bleibt ausgeschaltet; den Zustand vor dem Start mit vm_get prüfen."
        )

    reg.register(
        Tool(
            "vm_resize",
            "ÄNDERND (braucht Freigabe): Ändert die Anzahl CPU-Sockel, vCPUs pro Sockel und RAM einer VM über Prism Central. "
            "Die VM muss bereits ausgeschaltet sein; sie wird nicht automatisch heruntergefahren oder gestartet. "
            "Nutze vm_get für den Ist-Zustand. Wenn nur eine Gesamtzahl vCPU genannt ist, verwende einen Sockel und diese vCPU-Zahl pro Sockel. "
            "Frage fehlende Zielwerte erst beim Benutzer ab.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Exakter VM-Name"},
                    "sockets": {"type": "integer", "description": "CPU-Sockel, 1-8"},
                    "vcpus_per_socket": {
                        "type": "integer",
                        "description": "vCPUs pro Sockel, insgesamt höchstens 128",
                    },
                    "memory_gib": {"type": "integer", "description": "Ziel-RAM in GiB, 1-1024"},
                },
                "required": ["name", "sockets", "vcpus_per_socket", "memory_gib"],
            },
            resize_run,
            requires_approval=True,
            preview=resize_preview,
        )
    )

    # ---- Subnetz (VLAN) anlegen --------------------------------------------------------------------
    async def _target_cluster() -> dict[str, Any]:
        clusters = [
            c
            for c in await prism.list_all("cluster", old=True)
            if "PRISM_CENTRAL"
            not in (c["status"].get("resources", {}).get("config", {}).get("service_list") or [])
        ]
        if len(clusters) != 1:
            names = ", ".join(c["status"]["name"] for c in clusters) or "keiner"
            raise ToolError(
                f"Es gibt nicht genau einen Ziel-Cluster (gefunden: {names}); das Anlegen von Subnetzen ist hier auf Umgebungen mit einem Cluster beschränkt."
            )
        return clusters[0]

    def _ip(value: str, what: str) -> ipaddress.IPv4Address:
        try:
            return ipaddress.IPv4Address(value.strip())
        except ValueError as exc:
            raise ToolError(f"{what} '{value}' ist keine gültige IPv4-Adresse.") from exc

    def _check_subnet(
        name: str,
        vlan_id: int,
        cidr: str | None,
        gateway: str | None,
        pool_start: str | None,
        pool_end: str | None,
        dns: str | None,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,63}", name):
            raise ToolError(
                "Der Name darf 1-64 Zeichen lang sein (Buchstaben, Ziffern, Punkt, Bindestrich, Unterstrich, Leerzeichen)."
            )
        if not 0 <= vlan_id <= 4095:
            raise ToolError("Die VLAN-ID muss zwischen 0 und 4095 liegen.")
        out: dict[str, Any] = {"name": name, "vlan_id": vlan_id}
        ipam = [cidr, gateway]
        if any(ipam) and not all(ipam):
            raise ToolError(
                "Für IPAM (verwaltetes Netz) braucht es cidr UND gateway, z. B. cidr=10.42.0.0/24 gateway=10.42.0.1. Ohne beides wird ein Netz ohne IPAM angelegt."
            )
        if cidr and gateway:
            try:
                net = ipaddress.IPv4Network(cidr.strip(), strict=True)
            except ValueError as exc:
                raise ToolError(
                    f"cidr '{cidr}' ist kein gültiges IPv4-Netz (Netzadresse/Präfix, z. B. 10.42.0.0/24)."
                ) from exc
            if not 8 <= net.prefixlen <= 30:
                raise ToolError("Das Präfix muss zwischen /8 und /30 liegen.")
            gw = _ip(gateway, "Gateway")
            if gw not in net or gw in (net.network_address, net.broadcast_address):
                raise ToolError(f"Das Gateway {gw} liegt nicht als Host-Adresse im Netz {net}.")
            out.update(cidr=net, gateway=gw)
            if bool(pool_start) != bool(pool_end):
                raise ToolError("Ein Adresspool braucht pool_start UND pool_end.")
            if pool_start and pool_end:
                a, b = _ip(pool_start, "pool_start"), _ip(pool_end, "pool_end")
                if (
                    a not in net
                    or b not in net
                    or a > b
                    or a in (net.network_address,)
                    or b == net.broadcast_address
                ):
                    raise ToolError(
                        f"Der Pool {a}-{b} muss vollständig im Netz {net} liegen (a <= b, ohne Netz-/Broadcast-Adresse)."
                    )
                if a <= gw <= b:
                    raise ToolError(f"Das Gateway {gw} darf nicht im Adresspool {a}-{b} liegen.")
                out["pool"] = (a, b)
            if dns:
                out["dns"] = [_ip(x, "DNS-Server") for x in dns.split(",") if x.strip()]
        elif pool_start or pool_end or dns:
            raise ToolError("Pool und DNS gehören zu IPAM; dafür cidr und gateway angeben.")
        return out

    def _build_body(p: dict[str, Any], cluster: dict[str, Any]) -> dict[str, Any]:
        res: dict[str, Any] = {"subnet_type": "VLAN", "vlan_id": p["vlan_id"]}
        if "cidr" in p:
            ipc: dict[str, Any] = {
                "subnet_ip": str(p["cidr"].network_address),
                "prefix_length": p["cidr"].prefixlen,
                "default_gateway_ip": str(p["gateway"]),
            }
            if "pool" in p:
                ipc["pool_list"] = [{"range": f"{p['pool'][0]} {p['pool'][1]}"}]
            if p.get("dns"):
                ipc["dhcp_options"] = {"domain_name_server_list": [str(x) for x in p["dns"]]}
            res["ip_config"] = ipc
        return {
            "api_version": "3.1.0",
            "metadata": {"kind": "subnet"},
            "spec": {
                "name": p["name"],
                "cluster_reference": {"kind": "cluster", "uuid": cluster["metadata"]["uuid"]},
                "resources": res,
            },
        }

    async def subnet_preview(
        name: str,
        vlan_id: int,
        cidr: str | None = None,
        gateway: str | None = None,
        pool_start: str | None = None,
        pool_end: str | None = None,
        dns: str | None = None,
    ) -> str:
        p = _check_subnet(name, vlan_id, cidr, gateway, pool_start, pool_end, dns)
        cluster = await _target_cluster()
        existing = await prism.list_all("subnet", old=True)
        for e in existing:
            st = e["status"]
            if st["name"].lower() == name.lower():
                raise ToolError(
                    f"Ein Subnetz namens '{st['name']}' gibt es schon (VLAN {st['resources'].get('vlan_id')})."
                )
            if (
                st["resources"].get("vlan_id") == vlan_id
                and (st.get("cluster_reference") or {}).get("uuid", cluster["metadata"]["uuid"])
                == cluster["metadata"]["uuid"]
            ):
                raise ToolError(f"VLAN {vlan_id} ist schon durch das Subnetz '{st['name']}' belegt.")
            other = st["resources"].get("ip_config") or {}
            if "cidr" in p and other.get("subnet_ip"):
                try:
                    if ipaddress.IPv4Network(
                        f"{other['subnet_ip']}/{other['prefix_length']}", strict=False
                    ).overlaps(p["cidr"]):
                        raise ToolError(
                            f"Das Netz {p['cidr']} überschneidet sich mit dem Subnetz '{st['name']}' ({other['subnet_ip']}/{other['prefix_length']})."
                        )
                except (KeyError, ValueError):
                    pass
        lines = [
            f"Neues Subnetz auf Cluster {cluster['status']['name']}",
            f"Name: {name}",
            f"VLAN: {vlan_id}",
        ]
        if "cidr" in p:
            lines.append(
                f"IPAM: {p['cidr']}, Gateway {p['gateway']}"
                + (f", Pool {p['pool'][0]}-{p['pool'][1]}" if "pool" in p else ", ohne Adresspool")
                + (f", DNS {', '.join(map(str, p['dns']))}" if p.get("dns") else "")
            )
        else:
            lines.append("Ohne IPAM (die IP-Vergabe machen die VMs bzw. ein DHCP-Server im VLAN selbst)")
        lines.append(
            "Aufruf: Prism Central v3 POST /subnets. Das Subnetz lässt sich in Prism Central später wieder löschen; nichts Bestehendes wird verändert."
        )
        return "\n".join(lines)

    async def subnet_run(
        name: str,
        vlan_id: int,
        cidr: str | None = None,
        gateway: str | None = None,
        pool_start: str | None = None,
        pool_end: str | None = None,
        dns: str | None = None,
    ) -> str:
        p = _check_subnet(name, vlan_id, cidr, gateway, pool_start, pool_end, dns)
        cluster = await _target_cluster()
        body = _build_body(p, cluster)
        created = await prism.create("subnet", body)
        uuid = created["metadata"]["uuid"]
        state = "?"
        for _ in range(20):
            await asyncio.sleep(2)
            now = await prism.get("subnet", uuid)
            state = now.get("status", {}).get("state", "?")
            if state == "COMPLETE":
                return f"Subnetz '{name}' (VLAN {vlan_id}) wurde angelegt (UUID {uuid})."
            if state == "ERROR":
                msgs = "; ".join(m.get("message", "") for m in now.get("status", {}).get("message_list", []))
                raise ToolError(f"Prism Central meldet beim Anlegen einen Fehler: {msgs or 'unbekannt'}")
        return f"Der Auftrag wurde angenommen (UUID {uuid}), der Status ist nach 40 s noch {state}. Später mit subnets_list prüfen."

    reg.register(
        Tool(
            "subnet_create",
            "ÄNDERND (braucht Freigabe): Legt ein neues Subnetz (VLAN) auf dem Cluster an. Pflicht: name, vlan_id. Optional IPAM: cidr (z. B. 10.42.0.0/24) UND gateway, "
            "dazu pool_start/pool_end und dns (kommagetrennt). Fehlen Angaben, die der Benutzer nennen muss (Name, VLAN, ob mit/ohne IPAM), frag zuerst nach statt zu raten. "
            "Vorher mit subnets_list prüfen, ob VLAN/Name/Netz schon vorkommen.",
            {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "vlan_id": {"type": "integer"},
                    "cidr": {
                        "type": "string",
                        "description": "Netzadresse mit Präfix, z. B. 10.42.0.0/24 (nur mit gateway)",
                    },
                    "gateway": {"type": "string"},
                    "pool_start": {"type": "string"},
                    "pool_end": {"type": "string"},
                    "dns": {"type": "string", "description": "DNS-Server, kommagetrennt"},
                },
                "required": ["name", "vlan_id"],
            },
            subnet_run,
            requires_approval=True,
            preview=subnet_preview,
        )
    )

    # ---- Viele Subnetze auf einmal (EINE Freigabe) -------------------------------------------------
    MAX_BATCH = 40

    def _batch_items(
        name_prefix: str,
        vlan_start: int,
        count: int,
        cidr_template: str | None,
        gateway_template: str | None,
        dns: str | None,
    ) -> list[dict[str, Any]]:
        if not 2 <= count <= MAX_BATCH:
            raise ToolError(
                f"count muss zwischen 2 und {MAX_BATCH} liegen (für ein einzelnes Subnetz subnet_create nutzen)."
            )
        if vlan_start < 0 or vlan_start + count - 1 > 4095:
            raise ToolError("Die VLAN-IDs müssen zwischen 0 und 4095 liegen.")
        if bool(cidr_template) != bool(gateway_template):
            raise ToolError(
                "IPAM braucht cidr_template UND gateway_template, z. B. cidr_template=10.{vlan}.0.0/24 gateway_template=10.{vlan}.0.1."
            )
        items = []
        for vlan in range(vlan_start, vlan_start + count):
            cidr = cidr_template.replace("{vlan}", str(vlan)) if cidr_template else None
            gw = gateway_template.replace("{vlan}", str(vlan)) if gateway_template else None
            try:
                items.append(_check_subnet(f"{name_prefix}{vlan}", vlan, cidr, gw, None, None, dns))
            except ToolError as exc:
                raise ToolError(f"VLAN {vlan}: {exc}") from exc
        return items

    async def batch_preview(
        name_prefix: str,
        vlan_start: int,
        count: int,
        cidr_template: str | None = None,
        gateway_template: str | None = None,
        dns: str | None = None,
    ) -> str:
        items = _batch_items(name_prefix, vlan_start, count, cidr_template, gateway_template, dns)
        cluster = await _target_cluster()
        existing = await prism.list_all("subnet", old=True)
        pairs = {(e["status"]["name"].lower(), e["status"]["resources"].get("vlan_id")) for e in existing}
        skipped = [it for it in items if (it["name"].lower(), it["vlan_id"]) in pairs]
        items = [it for it in items if (it["name"].lower(), it["vlan_id"]) not in pairs]
        if not items:
            raise ToolError(
                f"Alle {len(skipped)} Subnetze gibt es schon (gleicher Name und gleiche VLAN-ID); es ist nichts anzulegen."
            )
        problems: list[str] = []
        taken_vlans = {e["status"]["resources"].get("vlan_id"): e["status"]["name"] for e in existing}
        taken_names = {e["status"]["name"].lower(): e["status"]["resources"].get("vlan_id") for e in existing}
        nets = [
            (
                e["status"]["name"],
                ipaddress.IPv4Network(f"{ic['subnet_ip']}/{ic['prefix_length']}", strict=False),
            )
            for e in existing
            if (ic := e["status"]["resources"].get("ip_config") or {}).get("subnet_ip")
        ]
        for it in items:
            if it["name"].lower() in taken_names:
                problems.append(
                    f"Name '{it['name']}' existiert schon mit VLAN {taken_names[it['name'].lower()]}"
                )
            if it["vlan_id"] in taken_vlans:
                problems.append(f"VLAN {it['vlan_id']} ist belegt durch '{taken_vlans[it['vlan_id']]}'")
            if "cidr" in it:
                for other_name, net in nets:
                    if net.overlaps(it["cidr"]):
                        problems.append(f"Netz {it['cidr']} überschneidet sich mit '{other_name}'")
        if problems:
            more = f" (+{len(problems) - 6} weitere)" if len(problems) > 6 else ""
            raise ToolError(
                f"Es wird nichts angelegt, weil Konflikte bestehen: {'; '.join(problems[:6])}{more}."
            )
        lines = [
            f"{len(items)} neue Subnetze auf Cluster {cluster['status']['name']} (eine Freigabe für alle)"
        ]
        for it in items:
            lines.append(
                f"- {it['name']} | VLAN {it['vlan_id']} | "
                + (f"{it['cidr']}, GW {it['gateway']}" if "cidr" in it else "ohne IPAM")
            )
        if dns:
            lines.append(f"DNS (alle): {dns}")
        if skipped:
            lines.append(f"Schon vorhanden und übersprungen: {', '.join(it['name'] for it in skipped)}")
        lines.append(
            "Sie werden nacheinander angelegt; schlägt eines fehl, wird das gemeldet und bei drei Fehlern in Folge abgebrochen. "
            "Bereits angelegte bleiben bestehen."
        )
        return "\n".join(lines)

    async def batch_run(
        name_prefix: str,
        vlan_start: int,
        count: int,
        cidr_template: str | None = None,
        gateway_template: str | None = None,
        dns: str | None = None,
    ) -> str:
        items = _batch_items(name_prefix, vlan_start, count, cidr_template, gateway_template, dns)
        cluster = await _target_cluster()
        pairs = {
            (e["status"]["name"].lower(), e["status"]["resources"].get("vlan_id"))
            for e in await prism.list_all("subnet", old=True)
        }
        skipped = [it["name"] for it in items if (it["name"].lower(), it["vlan_id"]) in pairs]
        items = [it for it in items if (it["name"].lower(), it["vlan_id"]) not in pairs]
        done: list[str] = []
        failed: list[str] = []
        streak = 0
        for it in items:
            try:
                created = await prism.create("subnet", _build_body(it, cluster))
                uuid = created["metadata"]["uuid"]
                state = "?"
                for _ in range(15):
                    await asyncio.sleep(1.5)
                    state = (await prism.get("subnet", uuid)).get("status", {}).get("state", "?")
                    if state in ("COMPLETE", "ERROR"):
                        break
                if state == "ERROR":
                    raise ToolError("Prism Central meldet einen Fehler beim Anlegen")
                done.append(it["name"])
                streak = 0
            except ToolError as exc:
                failed.append(f"{it['name']}: {exc}")
                streak += 1
                if streak >= 3:
                    failed.append("Abbruch nach drei Fehlern in Folge; die übrigen wurden nicht versucht.")
                    break
        summary = f"{len(done)} von {len(items)} Subnetzen angelegt."
        if skipped:
            summary += f" Übersprungen (gab es schon): {', '.join(skipped)}."
        if done:
            summary += f" Angelegt: {done[0]} bis {done[-1]}."
        if failed:
            summary += " Fehler: " + " | ".join(failed[:5])
        return summary

    reg.register(
        Tool(
            "subnets_create_batch",
            "ÄNDERND (braucht EINE Freigabe für alle): Legt mehrere Subnetze mit fortlaufenden VLAN-IDs an, z. B. ntx-prod-v20 bis ntx-prod-v39. "
            "Name = name_prefix + VLAN-ID (name_prefix='ntx-prod-v', vlan_start=20, count=20 ergibt ntx-prod-v20 bis ntx-prod-v39 mit VLAN 20-39). "
            "Optional IPAM über Vorlagen mit {vlan}: cidr_template='10.{vlan}.0.0/24', gateway_template='10.{vlan}.0.1'. "
            "Nutze dieses Werkzeug statt vieler subnet_create-Aufrufe. Frag nur nach, was wirklich fehlt (Präfix, Start-VLAN, Anzahl, IPAM ja/nein); "
            "die Freigabe-Karte mit der kompletten Liste ist die eigentliche Bestätigung, frag nicht zusätzlich im Text.",
            {
                "type": "object",
                "properties": {
                    "name_prefix": {"type": "string"},
                    "vlan_start": {"type": "integer"},
                    "count": {"type": "integer"},
                    "cidr_template": {"type": "string"},
                    "gateway_template": {"type": "string"},
                    "dns": {"type": "string"},
                },
                "required": ["name_prefix", "vlan_start", "count"],
            },
            batch_run,
            requires_approval=True,
            preview=batch_preview,
        )
    )

    # ---- Subnetze löschen (EINE Freigabe) ----------------------------------------------------------
    async def _delete_plan(
        names: list[str] | None, name_prefix: str | None, vlan_start: int | None, count: int | None
    ) -> tuple[list[dict[str, Any]], list[str], dict[str, list[str]]]:
        """Liefert (zu löschende Subnetze, nicht gefundene Namen, belegte Subnetze -> VMs)."""
        if names:
            if name_prefix or vlan_start is not None or count is not None:
                raise ToolError(
                    "Entweder 'names' ODER name_prefix + vlan_start + count angeben, nicht beides."
                )
            wanted = list(dict.fromkeys(n.strip() for n in names if n and n.strip()))
            pairs = None
        else:
            if not name_prefix or vlan_start is None or count is None:
                raise ToolError("Gib 'names' (genaue Namen) oder name_prefix + vlan_start + count an.")
            wanted = [f"{name_prefix}{v}" for v in range(vlan_start, vlan_start + count)]
            pairs = {f"{name_prefix}{v}": v for v in range(vlan_start, vlan_start + count)}
        if not 1 <= len(wanted) <= MAX_BATCH:
            raise ToolError(f"Es können 1 bis {MAX_BATCH} Subnetze auf einmal gelöscht werden.")
        existing = await prism.list_all("subnet", old=True)
        by_name: dict[str, list[dict[str, Any]]] = {}
        for e in existing:
            by_name.setdefault(e["status"]["name"], []).append(e)
        found: list[dict[str, Any]] = []
        missing: list[str] = []
        for n in wanted:
            hits = by_name.get(n, [])
            if pairs is not None:
                hits = [h for h in hits if h["status"]["resources"].get("vlan_id") == pairs[n]]
            if not hits:
                missing.append(n)
            elif len(hits) > 1:
                raise ToolError(
                    f"Der Name '{n}' kommt {len(hits)}-mal vor; so ist nicht eindeutig, welches gelöscht werden soll. "
                    "Bitte den Benutzer fragen."
                )
            else:
                found.append(hits[0])
        if not found:
            raise ToolError(
                f"Keines dieser Subnetze existiert: {', '.join(wanted[:10])}. Es gibt nichts zu löschen."
            )
        ids = {e["metadata"]["uuid"] for e in found}
        in_use: dict[str, list[str]] = {}
        for vm in await prism.list_all("vm", old=True):
            for nic in vm["status"]["resources"].get("nic_list") or []:
                ref = (nic.get("subnet_reference") or {}).get("uuid")
                if ref in ids:
                    in_use.setdefault(ref, []).append(vm["status"]["name"])
        return found, missing, in_use

    async def sub_del_preview(
        names: list[str] | None = None,
        name_prefix: str | None = None,
        vlan_start: int | None = None,
        count: int | None = None,
    ) -> str:
        found, missing, in_use = await _delete_plan(names, name_prefix, vlan_start, count)
        cluster = await _target_cluster()
        blocked = [e for e in found if e["metadata"]["uuid"] in in_use]
        if blocked:
            detail = "; ".join(
                f"'{e['status']['name']}' wird von {', '.join(in_use[e['metadata']['uuid']][:4])} benutzt"
                for e in blocked[:6]
            )
            raise ToolError(
                f"Es wird nichts gelöscht, weil VMs diese Subnetze noch benutzen: {detail}. "
                "Erst die VM-Netzwerkkarten umhängen oder die VMs entfernen."
            )
        lines = [
            f"{len(found)} Subnetze LÖSCHEN auf Cluster {cluster['status']['name']} (eine Freigabe für alle)"
        ]
        for e in found:
            r = e["status"]["resources"]
            ic = r.get("ip_config") or {}
            net = f"{ic['subnet_ip']}/{ic['prefix_length']}" if ic.get("subnet_ip") else "ohne IPAM"
            lines.append(
                f"- {e['status']['name']} | VLAN {r.get('vlan_id')} | {net} | UUID {e['metadata']['uuid'][:8]}"
            )
        if missing:
            lines.append(f"Nicht vorhanden und übersprungen: {', '.join(missing)}")
        lines.append(
            "Keine VM benutzt diese Subnetze. Aufruf: Prism Central v3 DELETE /subnets/<uuid>, nacheinander; bei drei Fehlern "
            "in Folge Abbruch. Das lässt sich nicht rückgängig machen (Subnetze müssten neu angelegt werden)."
        )
        return "\n".join(lines)

    async def sub_del_run(
        names: list[str] | None = None,
        name_prefix: str | None = None,
        vlan_start: int | None = None,
        count: int | None = None,
    ) -> str:
        found, missing, in_use = await _delete_plan(names, name_prefix, vlan_start, count)
        if in_use:  # zwischen Vorschau und Freigabe kann sich etwas geändert haben
            raise ToolError(
                "Inzwischen benutzen VMs eines der Subnetze; es wurde nichts gelöscht. Bitte neu prüfen."
            )
        failed: list[str] = []
        issued: dict[str, str] = {}  # uuid -> Name der Subnetze, deren Löschauftrag angenommen wurde

        async def issue(e: dict[str, Any]) -> str | None:
            name, uuid = e["status"]["name"], e["metadata"]["uuid"]
            try:
                await prism.delete("subnet", uuid)
            except ToolError as exc:
                failed.append(f"{name}: {exc}")
                return None
            issued[uuid] = name
            return uuid

        # Die ersten drei einzeln und nacheinander: bei einem grundsätzlichen Problem (Rechte, Konflikt) bricht das früh ab.
        rest = list(found)
        streak = 0
        while rest and streak < 3 and len(failed) < 3 and len(issued) + len(failed) < 3:
            streak = streak + 1 if await issue(rest.pop(0)) is None else 0
        if streak >= 3:
            failed.append("Abbruch nach drei Fehlern in Folge; die übrigen wurden nicht versucht.")
            rest = []
        # Der Rest parallel (Prism Central verarbeitet die Löschaufträge selbst nebenläufig).
        sem = asyncio.Semaphore(6)

        async def guarded(e: dict[str, Any]) -> None:
            async with sem:
                await issue(e)

        await asyncio.gather(*(guarded(e) for e in rest))
        # Danach EINMAL gemeinsam warten, bis alle weg sind (eine Listenabfrage statt je Subnetz einer).
        pending = set(issued)
        for _ in range(30):
            if not pending:
                break
            await asyncio.sleep(2)
            alive = {e["metadata"]["uuid"] for e in await prism.list_all("subnet", old=True)}
            pending &= alive
        done = [n for u, n in issued.items() if u not in pending]
        for u in pending:
            failed.append(f"{issued[u]}: nach 60 s noch vorhanden (Löschen läuft evtl. noch)")
        summary = f"{len(done)} von {len(found)} Subnetzen gelöscht."
        if done:
            summary += f" Gelöscht: {', '.join(done[:8])}{' …' if len(done) > 8 else ''}."
        if missing:
            summary += f" Nicht vorhanden: {', '.join(missing[:8])}."
        if failed:
            summary += " Fehler: " + " | ".join(failed[:5])
        return summary

    reg.register(
        Tool(
            "subnets_delete",
            "ÄNDERND (braucht EINE Freigabe für alle): Löscht ein oder mehrere Subnetze (bis 40). Entweder 'names' = Liste genauer Namen, "
            "oder name_prefix + vlan_start + count (z. B. 'ntx-prod-v', 20, 20 = ntx-prod-v20 bis ntx-prod-v39 mit passender VLAN-ID). "
            "Es gibt kein 'alle'. Subnetze, die VMs noch benutzen, werden abgelehnt. Rufe vorher NICHT subnets_list auf: Die Vorschau prüft selbst, was existiert. "
            "Bei fortlaufenden Namen immer die Präfix-Form nehmen (spart Token), nicht alle Namen einzeln aufzählen. "
            "Die Freigabe-Karte mit der kompletten Liste ist die Bestätigung; frag nicht zusätzlich im Text, außer Angaben fehlen.",
            {
                "type": "object",
                "properties": {
                    "names": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "genaue Subnetz-Namen",
                    },
                    "name_prefix": {"type": "string"},
                    "vlan_start": {"type": "integer"},
                    "count": {"type": "integer"},
                },
            },
            sub_del_run,
            requires_approval=True,
            preview=sub_del_preview,
        )
    )
