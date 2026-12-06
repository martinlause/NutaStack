"""Standalone Prism Central collector -- see docs/pc-collector.md for the full
security-relevant description (what this does and, more importantly, does not do).

Deliberately separate from the FastAPI application (app.main) and importable/
runnable with ONLY the core dependencies (httpx, pydantic) -- see pyproject.toml's
`server` extra split. No web server, no listening port, no browser, no local
storage beyond the one JSON file the caller names. One command:

    connect to Prism Central -> run the read-only collectors -> write Snapshot JSON

The resulting file is the exact same `Snapshot` schema the full NutaDoc application
consumes (its "load a snapshot file" step in the result screen) -- this tool is
only the Collect half of NutaDoc's own "Collect -> Snapshot -> Render" pipeline,
deliberately with the Render half (and everything server/auth/DB-related) left out
entirely, not just disabled.

Password handling: never accepted as a plain command-line argument (would land in
shell history and `ps` output on multi-user systems) -- either an interactive,
non-echoing prompt (`getpass`) or the `NUTADOC_COLLECT_PASSWORD` environment
variable for scripted use. Never written to disk, never logged, never included in
the output file (see app.models.snapshot.SnapshotMetadata -- it has no credential
fields at all).
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime

import httpx

from app.collectors.orchestrator import run_collection
from app.collectors.vmware.orchestrator import run_collection as run_vmware_collection
from app.models.snapshot import Snapshot, SnapshotMetadata
from app.models.vmware_snapshot import VmwareSnapshot, VmwareSnapshotMetadata
from app.prism.client import PrismClient, PrismCredentials
from app.prism.errors import PrismError
from app.vmware.client import VmwareClient, VmwareCredentials
from app.vmware.errors import VmwareError

_PASSWORD_ENV_VAR = "NUTADOC_COLLECT_PASSWORD"  # noqa: S105 -- this is an env var name, not a secret


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="nutadoc-collect",
        description=(
            "Connects to one Prism Central, collects a read-only inventory snapshot, "
            "and writes it as a JSON file -- nothing else. See docs/pc-collector.md."
        ),
    )
    parser.add_argument(
        "--platform",
        choices=("nutanix", "vmware"),
        default="nutanix",
        help=(
            "What to collect: a Prism Central (nutanix, default) or a vCenter Server "
            "(vmware, see docs/vcenter-collector.md)."
        ),
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help=(
            "Open a small form in your browser instead of using command-line arguments "
            "(local only: listens on 127.0.0.1, see docs/collector-gui.md)."
        ),
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="With --gui: print the address instead of opening the browser.",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="With --gui: folder the snapshot file is written to (default: current directory).",
    )
    parser.add_argument(
        "--host",
        default=None,
        help=(
            "Prism Central or vCenter address (hostname or IP, no scheme). Prism Central: "
            "no port; comma-separated list for a scale-out PC with multiple VIPs -- the "
            "first reachable one is used. vCenter: one host, optional :port."
        ),
    )
    parser.add_argument(
        "--username",
        default=None,
        help=(
            "Prism Central / vCenter username (read-only is enough). vCenter needs the SSO "
            "domain, e.g. user@vsphere.local."
        ),
    )
    parser.add_argument(
        "--customer",
        default=None,
        help="Customer/environment name, stored in the snapshot metadata only.",
    )
    parser.add_argument(
        "--output",
        "-o",
        default=None,
        help=(
            "Output file path (default: nutadoc-<platform>-<customer>-<YYYYMMDD-HHMMSS>"
            ".snapshot.json in the current directory, so repeated runs never overwrite each other)."
        ),
    )
    parser.add_argument(
        "--created-by",
        default=None,
        help="Name recorded as the snapshot's author (default: current OS username).",
    )
    parser.add_argument(
        "--include-vms",
        action="store_true",
        help="Also collect the VM inventory (off by default, same as the full application).",
    )
    parser.add_argument(
        "--audit-mode",
        action="store_true",
        help="Create an audit-ready JSON snapshot with VM, image and coverage evidence.",
    )
    parser.add_argument(
        "--skip-vms",
        action="store_true",
        help="vmware only: do not collect the VM inventory (it is on by default for vCenter).",
    )
    parser.add_argument(
        "--skip-soap",
        action="store_true",
        help=(
            "vmware only: skip the extended SOAP collection (host hardware/network, HA/DRS/EVC, "
            "vDS, alarms, roles, licenses) -- it needs the optional pyVmomi package."
        ),
    )
    parser.add_argument(
        "--verify-ssl",
        action="store_true",
        help=(
            "Verify Prism Central's TLS certificate (off by default: Prism Central ships "
            "with a self-signed certificate out of the box in most real deployments -- "
            "pass this flag only if a real, trusted certificate is installed)."
        ),
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Per-request timeout in seconds (default: 20).",
    )
    args = parser.parse_args(argv)
    if not args.gui:
        missing = [f"--{n}" for n in ("host", "username", "customer") if not getattr(args, n)]
        if missing:
            parser.error("the following arguments are required: " + ", ".join(missing))
    return args


def _print_progress(name: str) -> None:
    print(f"  ... {name} fertig")


def default_output_name(platform: str, customer: str, now: datetime | None = None) -> str:
    """nutadoc-vmware-kunde-gmbh-20261005-153012.snapshot.json: platform, customer and time are
    readable from the name, and `*.snapshot.json` is what .gitignore (and NutaDoc's own
    downloads) already use for snapshot files."""
    slug = re.sub(r"[^a-z0-9]+", "-", customer.lower()).strip("-")[:30].strip("-") or "kunde"
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    return f"nutadoc-{platform}-{slug}-{stamp}.snapshot.json"


def _read_password() -> str:
    env_password = os.environ.get(_PASSWORD_ENV_VAR)
    if env_password:
        return env_password
    return getpass.getpass("Password: ")


async def _collect(
    args: argparse.Namespace,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    on_progress: Callable[[str], None] | None = None,
    announce: Callable[[str], None] = print,
) -> Snapshot:
    credentials = PrismCredentials(
        host=args.host,
        username=args.username,
        password=password,
        verify_ssl=args.verify_ssl,
    )
    client = PrismClient(credentials, timeout=args.timeout, transport=transport)
    try:
        session = await client.connect()
        announce(f"Verbunden mit Prism Central {session.used_host} (Version {session.pc_version}).")
        progress = on_progress or _print_progress

        metadata = SnapshotMetadata(
            customer_name=args.customer,
            created_at=datetime.now(UTC),
            created_by=args.created_by or getpass.getuser(),
            pc_version=session.pc_version,
        )
        return await run_collection(
            client,
            metadata,
            collect_vms=args.include_vms,
            audit_mode=args.audit_mode,
            on_progress=progress,
        )
    finally:
        await client.aclose()


async def _collect_vmware(
    args: argparse.Namespace,
    password: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    on_progress: Callable[[str], None] | None = None,
    announce: Callable[[str], None] = print,
) -> VmwareSnapshot:
    credentials = VmwareCredentials(
        host=args.host.strip(),
        username=args.username,
        password=password,
        verify_ssl=args.verify_ssl,
    )
    client = VmwareClient(credentials, timeout=args.timeout, transport=transport)
    try:
        session = await client.connect()
        announce(f"Verbunden mit vCenter {session.used_host} (Version {session.version}).")
        progress = on_progress or _print_progress

        metadata = VmwareSnapshotMetadata(
            customer_name=args.customer,
            created_at=datetime.now(UTC),
            created_by=args.created_by or getpass.getuser(),
            vcenter_version=session.version,
        )
        return await run_vmware_collection(
            client,
            metadata,
            collect_vms=not args.skip_vms,
            collect_soap=not args.skip_soap,
            on_progress=progress,
        )
    finally:
        await client.aclose()


def main(
    argv: list[str] | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    if args.gui:
        from app.collect_gui import run_gui

        return run_gui(
            output_dir=args.output_dir,
            open_browser=not args.no_browser,
            verify_ssl=args.verify_ssl,
            timeout=args.timeout,
            transport=transport,
        )
    if args.output is None:
        args.output = default_output_name(args.platform, args.customer)
    password = _read_password()
    try:
        if args.platform == "vmware":
            vmware_snapshot = asyncio.run(_collect_vmware(args, password, transport=transport))
            return _write(
                args.output,
                vmware_snapshot,
                vmware_snapshot.collection_errors,
                (
                    f"{len(vmware_snapshot.clusters)} Cluster, {len(vmware_snapshot.hosts)} Hosts, "
                    f"{len(vmware_snapshot.vms)} VMs"
                ),
            )
        snapshot = asyncio.run(_collect(args, password, transport=transport))
    except (PrismError, VmwareError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Abgebrochen.", file=sys.stderr)
        return 130

    host_count = sum(len(c.hosts) for c in snapshot.clusters)
    return _write(
        args.output,
        snapshot,
        snapshot.collection_errors,
        f"{len(snapshot.clusters)} Cluster, {host_count} Hosts",
    )


def _write(output: str, snapshot: Snapshot | VmwareSnapshot, errors: list, summary: str) -> int:
    with open(output, "w", encoding="utf-8") as f:
        f.write(snapshot.model_dump_json(indent=2))
    print(f"Geschrieben: {output} ({summary}).")
    if errors:
        print(f"Hinweis: {len(errors)} Bereich(e) mit Sammelfehlern:")
        for error in errors:
            print(f"  - {error.namespace}: {error.message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
