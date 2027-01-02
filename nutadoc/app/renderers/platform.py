"""Platform dispatch for the renderers: one place that knows whether a snapshot is a
Nutanix `Snapshot` or a `VmwareSnapshot`, so html/markdown/word stay platform-neutral."""

from __future__ import annotations

from app.models.report import ReportOptions
from app.models.snapshot import Snapshot
from app.models.vmware_snapshot import VmwareSnapshot
from app.renderers.report import Section, build_report, number_figures
from app.renderers.vmware_report import build_vmware_report

AnySnapshot = Snapshot | VmwareSnapshot


def build_sections(
    snapshot: AnySnapshot,
    *,
    baseline: AnySnapshot | None = None,
    options: ReportOptions | None = None,
) -> list[Section]:
    if isinstance(snapshot, VmwareSnapshot):
        return number_figures(build_vmware_report(
            snapshot,
            baseline=baseline if isinstance(baseline, VmwareSnapshot) else None,
            options=options,
        ))
    return number_figures(build_report(
        snapshot,
        baseline=baseline if isinstance(baseline, Snapshot) else None,
        options=options,
    ))


def product_title(snapshot: AnySnapshot) -> str:
    return "VMware As Built" if isinstance(snapshot, VmwareSnapshot) else "Nutanix As Built"
