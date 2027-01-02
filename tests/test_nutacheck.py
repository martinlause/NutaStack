"""NutaCheck against local DNS, NTP and TCP servers. No external network required."""
import re
import socket
import struct
import threading
import time
from pathlib import Path
from unittest.mock import patch

from nutaflow_desktop import nutacheck as nc

root = Path(__file__).resolve().parents[1]
codes = lambda report: {(r["code"], r["state"]) for r in report["results"]}  # noqa: E731


def serve(reply):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))

    def loop():
        while True:
            data, peer = sock.recvfrom(2048)
            sock.sendto(reply(data), peer)
    threading.Thread(target=loop, daemon=True).start()
    return sock.getsockname()[1]


def answer(data):
    name, end = nc._name(data, 12)
    kind = struct.unpack("!H", data[end:end + 2])[0]
    records = {("pc01.example.test", 1): socket.inet_aton("10.0.0.50"),
               ("50.0.0.10.in-addr.arpa", 12): b"\x04pc01\x07example\x04test\0",
               ("old.example.test", 1): socket.inet_aton("10.0.0.51"),
               ("51.0.0.10.in-addr.arpa", 12): b"\x05other\x07example\x04test\0"}
    found = records.get((name, kind))
    head = data[:2] + struct.pack("!5H", 0x8180 if found else 0x8183, 1, 1 if found else 0, 0, 0) + data[12:end + 4]
    return head + (b"\xc0\x0c" + struct.pack("!2HIH", kind, 1, 60, len(found)) + found if found else b"")


def clock(shift=0.0, first=0x24, stratum=2):
    def reply(data):
        stamp = struct.pack("!2I", int(time.time() + shift) + 2208988800, int((time.time() + shift) % 1 * 2**32))
        return bytes([first, stratum]) + bytes(22) + data[40:48] + stamp + stamp
    return reply


# The base list must stay a subset of the NutaFlow matrix.
matrix = (root / "live-source/static-index.html").read_text(encoding="utf-8")
rows = [(set(p.split(",")), proto, s, d) for p, proto, s, d in
        re.findall(r"\{port:'([^']+)', protocol:'([^']+)', source:'([^']+)', destination:'([^']+)'", matrix)]
for _, _, source, destination, protocol, ports, _ in nc.BASE_PORTS:
    for s in source.split("+"):
        for d in destination.split("+"):
            assert any(set(ports.split(",")) <= p and proto == protocol and s in src.split("+") and
                       d in re.split(r"\+|, ", dst) for p, proto, src, dst in rows), (s, d, protocol, ports)
assert any(r["port"] == "2123" for r in nc.base_ports("update", "7"))
assert not any(r["port"] == "2123" for r in nc.base_ports("update", "6"))

# Input
assert nc.addresses("10.0.0.11-13, 10.0.0.20 - 10.0.0.21\n10.0.0.11 10.1.0.0/24") == (
    ["10.0.0.11", "10.0.0.12", "10.0.0.13", "10.0.0.20", "10.0.0.21"], ["10.1.0.0/24"])
for call, code in ((lambda: nc.addresses("10.0.0.300"), "address"), (lambda: nc.addresses("10.0.0.9-2"), "range"),
                   (lambda: nc.addresses("10.0.0.0-10.9.0.0"), "range"), (lambda: nc.vlan("4095"), "vlan"),
                   (lambda: nc.hosts("-oProxy", 3), "host"), (lambda: nc.run({"goal": "x", "version": "7"}), "selection"),
                   (lambda: nc.run({"goal": "install", "version": "7"}), "empty")):
    try:
        call()
    except nc.CheckInputError as error:
        assert error.code == code, (error.code, code)
    else:
        raise AssertionError(code)

# Protocols against real sockets
dns_port, udp = serve(answer), nc._udp
with patch.object(nc, "_udp", lambda server, port, data: udp("127.0.0.1", dns_port, data)):
    assert nc.dns("x", "pc01.example.test") == ("ok", ["10.0.0.50"])
    assert nc.dns("x", "missing.example.test") == ("missing", [])
    assert [r["code"] for r in nc._check_dns("x", ["pc01.example.test"])] == ["dns_ok"]
    assert [r["code"] for r in nc._check_dns("x", ["old.example.test"])] == ["dns_ok", "ptr_other"]
for reply, state, shift in ((clock(), "ok", 0), (clock(90), "ok", 90), (clock(first=0xE4), "unsynced", 0),
                            (clock(stratum=0), "unsynced", 0), (lambda data: b"no", "invalid", 0)):
    port = serve(reply)
    with patch.object(nc, "_udp", lambda server, _, data: udp("127.0.0.1", port, data)):
        got, offset, _ = nc.ntp("x")
    assert got == state and abs(offset - shift) < .5, (got, state, offset)
with socket.create_server(("127.0.0.1", 0)) as listener:
    number = listener.getsockname()[1]
    assert nc.tcp("127.0.0.1", number) == "open"
assert nc.tcp("127.0.0.1", number) == "refused"

# Whole runs with simulated answers
plan = {"goal": "install", "version": "7", "dns": "10.0.0.5", "ntp": "10.0.0.5 10.0.0.6", "names": "pc01.example.test",
        "roles": {"PE": {"addresses": "10.0.0.11-12", "vlan": "110"}, "AHV": {"addresses": "10.0.0.21-22", "vlan": "110"},
                  "IPMI": {"addresses": "10.0.9.11", "vlan": "99"}},
        "nets": [{"net": "10.0.0.0/24", "gateway": "10.0.0.1", "vlan": "110"}, {"net": "10.0.9.0/24", "gateway": "", "vlan": "99"}, {}]}
with patch.object(nc, "ping", lambda a: a == "10.0.0.1"), patch.object(nc, "tcp", lambda a, p: "open" if a == "10.0.9.11" else "timeout"), \
        patch.object(nc, "dns", lambda s, n, k="A": ("ok", ["10.0.0.50"] if k == "A" else ["pc01.example.test"])), \
        patch.object(nc, "ntp", lambda s: ("ok", 0.01, 2)):
    good = nc.run(plan)
    assert good["counts"]["bad"] == 0, good["results"]
    assert {("plan_ok", "ok"), ("gateway_ok", "ok"), ("no_answer", "ok"), ("port_open", "ok"), ("dns_single", "warn")} <= codes(good)
    bad = nc.run({**plan, "roles": {"PE": {"addresses": "10.0.0.11 10.0.0.255 192.168.5.2", "vlan": "111"},
                                    "AHV": {"addresses": "10.0.9.20 10.0.0.11 10.0.0.1"}},
                  "nets": [*plan["nets"], {"net": "10.0.0.128/25", "gateway": "10.0.0.1", "vlan": "120"}]})
    assert {"duplicate", "reserved", "internal", "is_gateway", "vlan_mismatch", "cvm_ahv", "overlap", "gateway_outside",
            "in_use"} <= {c for c, s in codes(bad) if s == "bad"}, codes(bad)
with patch.object(nc, "ping", lambda a: None), patch.object(nc, "dns", lambda *a: ("silent", [])), \
        patch.object(nc, "ntp", lambda s: ("ok", 0 if s.endswith("5") else 9, 2)), \
        patch.object(nc, "tcp", lambda a, p: {9440: "open", 22: "refused", 443: "timeout"}.get(p, "open")):
    update = nc.run({**plan, "goal": "update"})
    assert {("port_open", "ok"), ("port_refused", "warn"), ("port_timeout", "bad"), ("dns_silent", "bad"),
            ("ntp_spread", "bad"), ("no_ping", "info")} <= codes(update), codes(update)
    assert not any(r["args"][0] == "IPMI" for r in update["results"] if r["group"] == "port")
    offline = nc.run({**plan, "goal": "update", "darksite": "lcm.example.test"})
    lcm = [r for r in offline["results"] if "lcm." in r["target"]]
    assert [(r["target"], r["state"]) for r in lcm] == [("lcm.example.test:80", "ok")]
    assert not any("nutanix.com" in r["target"] for r in offline["results"])

# Every code has a text in both languages
script = (root / "desktop/src/nutaflow_desktop/static/nutacheck.js").read_text(encoding="utf-8")
for report in (good, bad, update, offline):
    for result in report["results"]:
        assert re.search(rf"^    {result['code']}: \[", script, re.M), result["code"]

# NutaFlow values come from the active environment, credentials stay out
filled = nc.prefill({"activeEnvId": "b", "values": {"PE": "old"}, "environments": [
    {"id": "a", "snapshot": {"values": {"PE": "10.9.9.9"}}},
    {"id": "b", "snapshot": {"values": {"PE": "10.0.0.11", "DNS": "10.0.0.5"}, "vlans": {"PE": "110"},
                             "foundationExport": {"ipmiPassword": "fixture"}}}]})
assert filled["roles"]["PE"] == {"addresses": "10.0.0.11", "vlan": "110"} and filled["dns"] == "10.0.0.5"
assert "fixture" not in str(filled)
print("NutaCheck: base ports, input, DNS, NTP, TCP, plan rules, install and update passed.")
