"""Baut aus den Einstellungen die Werkzeug-Liste. Cluster-Werkzeuge arbeiten immer auf dem Cluster, den der Benutzer gewählt hat
(Standard-Cluster aus der Konfiguration oder eine selbst verbundene Verbindung, siehe connections.py)."""

from __future__ import annotations

from pathlib import Path

from .config import Settings
from .connections import ConnectionManager
from .kb_local import LocalKB
from .tools import ToolRegistry, default_registry
from .tools_actions import register_action_tools
from .tools_kb import KBClient, register_kb_tools
from .tools_prism import register_prism_tools
from .tools_recovery import register_recovery_tools
from .tools_ssh import register_ssh_tools
from .tools_vmware import register_vmware_tools
from .tools_nutanix_mcp import register_nutanix_mcp_tools


def build_registry(settings: Settings) -> tuple[ToolRegistry, list]:
    """Gibt (Registry, Objekte zum Schließen) zurück. Die Verbindungsverwaltung hängt als `registry.connections` an der Registry."""
    reg, closers = default_registry(), []
    manager = ConnectionManager(settings)
    closers.append(manager)
    reg.connections = manager  # type: ignore[attr-defined]
    if manager.default or settings.custom_clusters_enabled:
        register_vmware_tools(reg, manager.vmware, actions_enabled=settings.actions_enabled)  # type: ignore[arg-type]
    if manager.default or settings.custom_clusters_enabled:
        register_prism_tools(reg, manager.prism)  # type: ignore[arg-type]
        register_nutanix_mcp_tools(reg, manager)
        register_ssh_tools(reg, manager.directory, manager.runner)  # type: ignore[arg-type]
        register_recovery_tools(reg, manager, actions_enabled=settings.actions_enabled)
        if settings.actions_enabled:
            register_action_tools(reg, manager.prism, manager.directory, manager.runner)  # type: ignore[arg-type]
    if settings.nutavault_url:
        kb = KBClient(settings)
        closers.append(kb)
        register_kb_tools(reg, kb)
    elif settings.kb_pack_path and Path(settings.kb_pack_path).is_file():
        local_kb = LocalKB(settings.kb_pack_path)
        closers.append(local_kb)
        reg.local_kb = local_kb  # type: ignore[attr-defined]
        register_kb_tools(reg, local_kb)  # type: ignore[arg-type]
    return reg, closers
