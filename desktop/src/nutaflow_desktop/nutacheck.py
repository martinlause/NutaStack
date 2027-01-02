"""NutaCheck: read-only checks before an installation or an update.

Everything is measured from the computer that runs NutaStack. A rule between two
other machines (CVM to Prism Central, for example) is listed but never reported as open.
The functions return codes, the page turns them into text.
"""
from __future__ import annotations

import ipaddress
import os
import re
import secrets
import socket
import struct
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

GOALS = ("install", "update")
VERSIONS = {"7": "AOS 7.x", "6": "AOS 6.x"}
ROLES = ("PE", "ClusterVIP", "DSIP", "AHV", "IPMI", "PC", "PCVIP")
TCP_TIMEOUT = 2.5
UDP_TIMEOUT = 2.0
MAX_ADDRESSES = 128
HOSTNAME = re.compile(r"(?=.{1,253}$)[A-Za-z0-9_]([A-Za-z0-9_-]{0,62})(\.[A-Za-z0-9_]([A-Za-z0-9_-]{0,62}))*\.?$")

# (goals, versions, source, destination, protocol, ports, service)
# A short extract of the NutaFlow matrix. tests/test_nutacheck.py fails when a row no longer exists there.
BOTH, ALL = ("install", "update"), ("6", "7")
BASE_PORTS = (
    (BOTH, ALL, "Admin", "PE+ClusterVIP", "TCP", "9440", "Prism"),
    (BOTH, ALL, "Admin", "PE", "TCP", "22", "SSH"),
    (BOTH, ALL, "Admin", "AHV", "TCP", "22", "SSH"),
    (BOTH, ALL, "Admin", "PC", "TCP", "9440", "Prism"),
    (BOTH, ALL, "Admin", "PC", "TCP", "22", "SSH"),
    (BOTH, ALL, "PE+DSIP", "DNS", "TCP/UDP", "53", "DNS"),
    (BOTH, ALL, "AHV", "DNS", "TCP/UDP", "53", "DNS"),
    (BOTH, ALL, "PC", "DNS", "TCP/UDP", "53", "DNS"),
    (BOTH, ALL, "PE+DSIP", "NTP", "UDP", "123", "NTP"),
    (BOTH, ALL, "AHV", "NTP", "UDP", "123", "NTP"),
    (BOTH, ALL, "PC", "NTP", "UDP", "123", "NTP"),
    (BOTH, ALL, "PC", "PE", "TCP/UDP", "9440", "Prism"),
    (BOTH, ALL, "PE", "PC", "TCP", "9300,9301", "Mercury gRPC"),
    (BOTH, ("7",), "PE", "PC", "TCP", "2123", "Metropolis (gRPC/mTLS)"),
    (BOTH, ALL, "PE", "PC", "TCP", "2120", "Metropolis (gRPC)"),
    (("install",), ALL, "Foundation", "IPMI", "TCP", "443", "SSL"),
    (("install",), ALL, "Foundation", "IPMI", "TCP/UDP", "623", "IPMI"),
    (("install",), ALL, "Foundation", "AHV", "TCP", "22", "SSH"),
    (("install",), ALL, "Foundation", "AHV", "TCP", "443", "SSL"),
    (("install",), ALL, "Foundation", "PE", "TCP", "22", "SSH"),
    (("install",), ALL, "Foundation", "PE", "TCP", "2100", "HTTP"),
    (("install",), ALL, "Foundation", "PE", "TCP", "2200", "HTTP"),
    (("install",), ALL, "AHV", "Foundation", "TCP", "8000", "HTTP"),
    (("install",), ALL, "PE", "Foundation", "TCP", "8000", "HTTP"),
    (("install",), ALL, "IPMI", "Foundation", "TCP", "8000", "HTTP"),
    (("update",), ALL, "PC", "PE", "TCP", "2106", "LCM"),
    (("update",), ALL, "PE", "release-api.nutanix.com", "TCP", "80", "HTTP"),
    (("update",), ALL, "PE", "download.nutanix.com", "TCP", "80,443", "HTTP/HTTPS"),
    (("update",), ALL, "PC", "release-api.nutanix.com", "TCP", "80", "HTTP"),
    (("update",), ALL, "PC", "download.nutanix.com", "TCP", "80,443", "HTTP/HTTPS"),
)


class CheckInputError(ValueError):
    """Carries a code and the offending value, never a finished sentence."""

    def __init__(self, code: str, value: str = "") -> None:
        super().__init__(code)
        self.code, self.value = code, value


def base_ports(goal: str, version: str) -> list[dict[str, str]]:
    if goal not in GOALS or version not in VERSIONS:
        raise CheckInputError("selection")
    keys = ("source", "destination", "protocol", "port", "service")
    return [dict(zip(keys, row[2:])) for row in BASE_PORTS if goal in row[0] and version in row[1]]


# Input -----------------------------------------------------------------------------------------

def split(text: object) -> list[str]:
    if text in (None, ""):
        return []
    if not isinstance(text, str) or len(text) > 4000:
        raise CheckInputError("input")
    return [part for part in re.split(r"[\s,;]+", text) if part]


def addresses(text: object) -> tuple[list[str], list[str]]:
    """Single IPv4 addresses and ranges. Returns (addresses, skipped networks)."""
    found: list[str] = []
    skipped: list[str] = []
    joined = re.sub(r"\s*[-–]\s*", "-", text) if isinstance(text, str) else text
    for part in split(joined):
        try:
            if "/" in part:
                network = ipaddress.IPv4Network(part, strict=False)
                if network.prefixlen < 32:
                    skipped.append(part)
                    continue
                part = str(network.network_address)
            if "-" in part:
                first, last = part.split("-", 1)
                if last.isdigit():
                    last = first.rsplit(".", 1)[0] + "." + last
                a, b = int(ipaddress.IPv4Address(first)), int(ipaddress.IPv4Address(last))
                if not 0 <= b - a < MAX_ADDRESSES:
                    raise CheckInputError("range", part)
                found += [str(ipaddress.IPv4Address(n)) for n in range(a, b + 1)]
            else:
                found.append(str(ipaddress.IPv4Address(part)))
        except CheckInputError:
            raise
        except ValueError:
            raise CheckInputError("address", part[:80]) from None
    return list(dict.fromkeys(found)), skipped


def hosts(text: object, limit: int) -> list[str]:
    items = list(dict.fromkeys(split(text)))
    if len(items) > limit:
        raise CheckInputError("many", str(limit))
    for item in items:
        if not HOSTNAME.match(item):
            raise CheckInputError("host", item[:80])
    return items


def vlan(value: object) -> int | None:
    if value in (None, ""):
        return None
    text = str(value).strip()
    if not text.isdigit() or not 0 <= int(text) <= 4094:
        raise CheckInputError("vlan", text[:20])
    return int(text)


# Probes ----------------------------------------------------------------------------------------

def tcp(host: str, port: int) -> str:
    try:
        with socket.create_connection((host, port), timeout=TCP_TIMEOUT):
            return "open"
    except ConnectionRefusedError:
        return "refused"
    except socket.gaierror:
        return "unresolved"
    except TimeoutError:
        return "timeout"
    except OSError:
        return "unreachable"


def ping(address: str) -> bool | None:
    """True or False, None if this computer has no usable ping command."""
    options = {"win32": ["-n", "1", "-w", "1000"], "darwin": ["-c", "1", "-W", "1000"]}
    command = ["ping", *options.get(sys.platform, ["-c", "1", "-W", "1"]), address]
    try:
        result = subprocess.run(command, capture_output=True, timeout=4,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return False
    except OSError:
        return None
    if result.returncode == 0:
        # Windows also returns 0 for "destination host unreachable".
        return sys.platform != "win32" or b"TTL=" in result.stdout.upper()
    return None if result.returncode not in (1, 2) else (None if b"ermitted" in result.stderr else False)


def _udp(server: str, port: int, payload: bytes) -> bytes:
    family, kind, proto, _, target = socket.getaddrinfo(server, port, type=socket.SOCK_DGRAM)[0]
    with socket.socket(family, kind, proto) as sock:
        sock.settimeout(UDP_TIMEOUT)
        sock.connect(target)
        sock.send(payload)
        return sock.recv(4096)


def _name(data: bytes, pos: int) -> tuple[str, int]:
    labels, end, jumps = [], 0, 0
    while True:
        size = data[pos]
        if size & 0xC0 == 0xC0:
            end = end or pos + 2
            pos = (size & 0x3F) << 8 | data[pos + 1]
            jumps += 1
            if jumps > 20:
                raise ValueError("DNS pointer loop")
        elif size:
            labels.append(data[pos + 1:pos + 1 + size].decode("ascii", "replace"))
            pos += size + 1
        else:
            return ".".join(labels), end or pos + 1


def dns(server: str, name: str, kind: str = "A") -> tuple[str, list[str]]:
    number = {"A": 1, "PTR": 12}[kind]
    if kind == "PTR":
        name = ipaddress.IPv4Address(name).reverse_pointer
    ident = secrets.randbits(16)
    try:
        labels = [label.encode("idna") for label in name.rstrip(".").split(".")]
        question = b"".join(bytes([len(label)]) + label for label in labels) + b"\0"
        packet = struct.pack("!6H", ident, 0x0100, 1, 0, 0, 0) + question + struct.pack("!2H", number, 1)
        data = _udp(server, 53, packet)
        got, flags, questions, answers = struct.unpack("!4H", data[:8])
        if got != ident or not flags & 0x8000:
            return "invalid", []
        if flags & 15 == 3:
            return "missing", []
        if flags & 15:
            return "failed", []
        pos = 12
        for _ in range(questions):
            pos = _name(data, pos)[1] + 4
        found = []
        for _ in range(answers):
            pos = _name(data, pos)[1]
            rtype, _, _, size = struct.unpack("!2HIH", data[pos:pos + 10])
            pos += 10
            if rtype == number:
                found.append(socket.inet_ntoa(data[pos:pos + 4]) if number == 1 else _name(data, pos)[0])
            pos += size
        return ("ok" if found else "missing"), found
    except TimeoutError:
        return "silent", []
    except OSError:
        return "unreachable", []
    except (ValueError, IndexError, struct.error):
        return "invalid", []


def ntp(server: str) -> tuple[str, float, int]:
    """SNTP query: state, offset to this computer in seconds, stratum."""
    epoch = 2208988800
    token = os.urandom(8)
    try:
        sent = time.time()
        data = _udp(server, 123, b"\x23" + bytes(39) + token)
        received = time.time()
        if len(data) < 48 or data[24:32] != token or data[0] & 7 != 4:
            return "invalid", 0.0, 0
        stamp = lambda at: struct.unpack("!I", data[at:at + 4])[0] - epoch + struct.unpack("!I", data[at + 4:at + 8])[0] / 2**32  # noqa: E731
        offset = ((stamp(32) - sent) + (stamp(40) - received)) / 2
        if data[0] >> 6 == 3 or not 1 <= data[1] <= 15:
            return "unsynced", offset, data[1]
        return "ok", offset, data[1]
    except TimeoutError:
        return "silent", 0.0, 0
    except OSError:
        return "unreachable", 0.0, 0


# Checks ----------------------------------------------------------------------------------------

def item(group: str, state: str, code: str, target: str = "", *args: object) -> dict[str, object]:
    return {"group": group, "state": state, "code": code, "target": target, "args": [str(a) for a in args]}


def check_plan(roles: dict[str, list[str]], vlans: dict[str, int | None], nets: list[dict]) -> list[dict]:
    """The address plan on paper. A switch port cannot be checked from here."""
    out = []
    for i, net in enumerate(nets):
        cidr = str(net["net"])
        if net["gateway"] and (net["gateway"] not in net["net"] or
                               net["gateway"] in (net["net"].network_address, net["net"].broadcast_address)):
            out.append(item("net", "bad", "gateway_outside", cidr, net["gateway"]))
        for other in nets[i + 1:]:
            if net["net"].overlaps(other["net"]):
                out.append(item("net", "bad", "overlap", cidr, other["net"]))
            elif net["vlan"] and net["vlan"] == other["vlan"]:
                out.append(item("net", "warn", "same_vlan", cidr, other["net"], net["vlan"]))
    internal = ipaddress.IPv4Network("192.168.5.0/24")
    owner: dict[str, str] = {}
    place: dict[str, set[str]] = {}
    for role, found in roles.items():
        for address in found:
            ip = ipaddress.IPv4Address(address)
            if address in owner:
                out.append(item("net", "bad", "duplicate", address, owner[address], role))
            owner.setdefault(address, role)
            if ip in internal:
                out.append(item("net", "bad", "internal", address, role))
            if not nets:
                continue
            net = next((n for n in nets if ip in n["net"]), None)
            if net is None:
                out.append(item("net", "warn", "no_net", address, role))
                continue
            place.setdefault(role, set()).add(str(net["net"]))
            if ip in (net["net"].network_address, net["net"].broadcast_address) and net["net"].prefixlen < 31:
                out.append(item("net", "bad", "reserved", address, role))
            if ip == net["gateway"]:
                out.append(item("net", "bad", "is_gateway", address, role))
            if None not in (vlans.get(role), net["vlan"]) and vlans[role] != net["vlan"]:
                out.append(item("net", "bad", "vlan_mismatch", address, role, vlans[role], net["vlan"]))
    if place.get("PE") and place.get("AHV") and place["PE"] != place["AHV"]:
        out.append(item("net", "bad", "cvm_ahv", "CVM, AHV"))
    if nets and not any(r["state"] != "ok" for r in out):
        out.append(item("net", "ok", "plan_ok", ", ".join(str(n["net"]) for n in nets)))
    return out


def run(body: dict) -> dict[str, object]:
    goal, version = body.get("goal"), body.get("version")
    rules = base_ports(goal, version)
    given = body.get("roles") or {}
    rows = body.get("nets") or []
    if not isinstance(given, dict) or not isinstance(rows, list) or len(rows) > 20:
        raise CheckInputError("input")
    roles, vlans, results = {}, {}, []
    for role in ROLES:
        entry = given.get(role) or {}
        if not isinstance(entry, dict):
            raise CheckInputError("input")
        roles[role], skipped = addresses(entry.get("addresses"))
        vlans[role] = vlan(entry.get("vlan"))
        results += [item("net", "info", "network_skipped", network, role) for network in skipped]
    if sum(map(len, roles.values())) > MAX_ADDRESSES:
        raise CheckInputError("many", str(MAX_ADDRESSES))
    nets = []
    for row in rows:
        if not isinstance(row, dict):
            raise CheckInputError("input")
        if not any(row.get(k) for k in ("net", "vlan", "gateway")):
            continue
        for key in ("net", "gateway"):
            try:
                value = str(row.get(key) or "").strip()
                row = {**row, key: (ipaddress.IPv4Network(value, strict=False) if key == "net"
                                    else ipaddress.IPv4Address(value) if value else None)}
            except ValueError:
                raise CheckInputError("net", value[:80]) from None
        nets.append({"net": row["net"], "gateway": row["gateway"], "vlan": vlan(row.get("vlan"))})
    dns_servers, ntp_servers = hosts(body.get("dns"), 6), hosts(body.get("ntp"), 8)
    names = hosts(body.get("names"), 40)
    dark = hosts(body.get("darksite"), 1)
    if not (dns_servers or ntp_servers or nets or any(roles.values())):
        raise CheckInputError("empty")

    results += check_plan(roles, vlans, nets)
    everyone = [(role, address) for role in ROLES for address in roles[role]]

    with ThreadPoolExecutor(max_workers=32) as pool:
        jobs = []
        queries = names or (["release-api.nutanix.com"] if goal == "update" and not dark else [])
        for server in dns_servers:
            jobs.append(pool.submit(_check_dns, server, queries))
        for net in nets:
            if net["gateway"]:
                jobs.append(pool.submit(_check_gateway, str(net["gateway"]), str(net["net"])))
        ports: dict[tuple[str, str, int], str] = {}
        if goal == "install":
            # CVM, AHV and Prism Central do not exist yet: their addresses must be free. Only the BMC answers.
            ports.update({(address, "IPMI", 443): "HTTPS" for address in roles["IPMI"]})
            jobs += [pool.submit(_check_free, role, address) for role, address in everyone if role != "IPMI"]
        else:
            for rule in rules:
                if rule["source"] != "Admin":
                    continue
                for role in rule["destination"].split("+"):
                    virtual = roles["PCVIP"] if role == "PC" and rule["port"] == "9440" else []
                    for address in roles[role] + virtual:
                        ports[address, role, int(rule["port"])] = rule["service"]
            if dark:
                jobs.append(pool.submit(_check_any, dark[0], (443, 80)))
            else:
                for host, port in (("release-api.nutanix.com", 80), ("download.nutanix.com", 443)):
                    jobs.append(pool.submit(_check_port, host, "Internet", port, "LCM"))
        jobs += [pool.submit(_check_port, a, role, port, service) for (a, role, port), service in ports.items()]
        clocks = list(pool.map(lambda server: (server, *ntp(server)), ntp_servers))
        for job in jobs:
            results += job.result()
    results += _clock_results(clocks)
    for group, filled in (("dns", dns_servers), ("ntp", ntp_servers)):
        if not filled:
            results.append(item(group, "warn", f"{group}_empty"))
        elif len(filled) == 1:
            results.append(item(group, "warn", f"{group}_single", filled[0]))
    counts = {state: sum(r["state"] == state for r in results) for state in ("bad", "warn", "ok", "info")}
    return {"goal": goal, "version": VERSIONS[version], "results": results, "counts": counts, "ports": rules,
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def _check_dns(server: str, names: list[str]) -> list[dict]:
    if not names:
        state, _ = dns(server, "localhost")
        return [item("dns", "bad", "dns_" + state, server, "")] if state not in ("ok", "missing") \
            else [item("dns", "ok", "dns_answers", server)]
    out = []
    for name in names:
        state, found = dns(server, name)
        if state != "ok":
            out.append(item("dns", "bad", "dns_" + state, server, name))
            if state in ("silent", "unreachable"):
                break
            continue
        out.append(item("dns", "ok", "dns_ok", server, name, ", ".join(found)))
        if ipaddress.ip_address(found[0]).is_private:
            back, pointers = dns(server, found[0], "PTR")
            if back != "ok":
                out.append(item("dns", "warn", "ptr_missing", server, found[0], name))
            elif name.rstrip(".").lower() not in [p.lower() for p in pointers]:
                out.append(item("dns", "warn", "ptr_other", server, found[0], pointers[0], name))
    return out


def _check_gateway(address: str, net: str) -> list[dict]:
    answer = ping(address)
    return [item("net", {True: "ok", False: "warn", None: "info"}[answer],
                 {True: "gateway_ok", False: "gateway_silent", None: "no_ping"}[answer], address, net)]


def _check_free(role: str, address: str) -> list[dict]:
    if ping(address) or any(tcp(address, port) in ("open", "refused") for port in (22, 443, 9440)):
        return [item("address", "bad", "in_use", address, role)]
    return [item("address", "ok", "no_answer", address, role)]


def _check_port(host: str, role: str, port: int, service: str) -> list[dict]:
    state = tcp(host, port)
    level = {"open": "ok", "refused": "warn"}.get(state, "bad")
    return [item("port", level, "port_" + state, f"{host}:{port}", role, service)]


def _check_any(host: str, ports: tuple[int, ...]) -> list[dict]:
    """A dark site server needs one of the two ports, not both."""
    found = [_check_port(host, "LCM Dark Site", port, "LCM")[0] for port in ports]
    return [next((r for r in found if r["state"] == "ok"), found[0])]


def _clock_results(clocks: list[tuple[str, str, float, int]]) -> list[dict]:
    out = []
    for server, state, offset, stratum in clocks:
        if state == "ok":
            out.append(item("ntp", "ok", "ntp_ok", server, stratum, f"{offset:+.2f}"))
        else:
            out.append(item("ntp", "bad", "ntp_" + state, server, stratum))
    good = [offset for _, state, offset, _ in clocks if state == "ok"]
    if len(good) > 1 and max(good) - min(good) > 1:
        out.append(item("ntp", "bad", "ntp_spread", "", f"{max(good) - min(good):.1f}"))
    elif good and min(map(abs, good)) > 5:
        out.append(item("ntp", "warn", "ntp_local", "", f"{good[0]:+.0f}"))
    return out


def prefill(data: dict) -> dict[str, object]:
    """Addresses and VLANs from the active NutaFlow environment. Passwords are never read."""
    source = data
    for env in data.get("environments") or []:
        if isinstance(env, dict) and env.get("id") == data.get("activeEnvId") and isinstance(env.get("snapshot"), dict):
            source = env["snapshot"]
    values = source.get("values") if isinstance(source.get("values"), dict) else {}
    tags = source.get("vlans") if isinstance(source.get("vlans"), dict) else {}
    text = lambda box, key: str(box.get(key) or "")[:4000]  # noqa: E731
    return {"roles": {r: {"addresses": text(values, r), "vlan": text(tags, r)} for r in ROLES},
            "dns": text(values, "DNS"), "ntp": text(values, "NTP"), "darksite": text(values, "DarkSite")}
