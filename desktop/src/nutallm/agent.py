"""Agent-Schleife: Modell -> Tool-Aufrufe -> Ergebnisse -> Modell, bis eine normale Antwort kommt.

run_turn() ist ein asynchroner Generator von Ereignissen für die Oberfläche:
 conversation | token | tool_call | tool_result | notice | approval_required | approval_result | ping | error | done
Alles Relevante wird sofort in der Datenbank gespeichert (auch bei Abbruch durch den Benutzer).

Ändernde Werkzeuge (Tool.requires_approval) laufen nie von selbst: Die App erzeugt die Vorschau (nicht das Modell),
zeigt sie dem Benutzer und wartet auf seine Entscheidung. Ablehnen, Zeitablauf oder Verbindungsabbruch = nichts passiert.
Jede Anfrage und Entscheidung landet im Audit-Log.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any, Protocol

from .approvals import ApprovalBroker
from .config import Settings
from .connections import Connection, ConnectionManager, current_connection, current_user
from .context import estimate_tokens, fit_messages, message_tokens, truncate_text
from .db import Store
from .llm import ContextOverflowError, LLMError, ToolCall
from .prompt import SYSTEM_PROMPT, language_line
from .templates import BY_ID, summary_line, validate_params
from .tools import Tool, ToolError, ToolRegistry
from .usage import UsageMeter

PING_SECONDS = 15.0
ACTION_TIMEOUT = 600.0  # Sammelaktionen (z. B. 40 Subnetze nacheinander) brauchen Zeit
PRISM_READ_TOOLS = frozenset(
    {
        "cluster_overview",
        "prism_capabilities",
        "nutanix_mcp_search",
        "nutanix_mcp_schema",
        "nutanix_mcp_read",
        "alerts_list",
        "tasks_list",
        "vm_list",
        "vm_get",
        "images_list",
        "subnets_list",
        "flow_policies_list",
        "vm_snapshots_list",
        "storage_containers_list",
        "ops_health_check",
        "alert_triage",
        "cluster_compare",
        "nutadoc_inventory",
        "recovery_plans_list",
        "rp_netmap_report",
    }
)
VMWARE_READ_TOOLS = frozenset(
    {
        "vcenter_overview",
        "vcenter_vm_list",
        "vcenter_vm_get",
        "vcenter_hosts_list",
        "vcenter_datastores_list",
        "vcenter_networks_list",
    }
)


def _source_note(tool_name: str, args: dict[str, Any], conn: Connection | None) -> str:
    stand = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    if tool_name in {"kb_search", "kb_read"}:
        return f"Datenquelle: NutaVault Knowledge Base · live abgefragt {stand}."
    if conn is None:
        return ""
    if tool_name in VMWARE_READ_TOOLS:
        return f"Datenquelle: VMware vCenter REST API · vCenter {conn.name} ({conn.host}) · live abgefragt {stand}."
    if tool_name in PRISM_READ_TOOLS and getattr(conn, "provider", "nutanix") == "nutanix":
        return f"Datenquelle: Prism Central API · Cluster {conn.name} ({conn.host}) · live abgefragt {stand}."
    if tool_name in {"cvm_diag", "pe_users_list"}:
        host = str(args.get("host") or "unbekannt")
        scope = (
            "Prism-Element-Konten per nCLI/CVM-SSH"
            if tool_name == "pe_users_list"
            else "Live-SSH auf CVM/PCVM"
        )
        return f"Datenquelle: {scope} · Cluster {conn.name} · Ziel {host} · abgefragt {stand}."
    return ""


def _change_risk(tool_name: str, args: dict[str, Any], conn: Connection | None) -> str:
    """Liefert eine strukturierte Sicherheitszusammenfassung zur serverseitigen Aktionsvorschau."""
    target = str(
        args.get("name")
        or args.get("vm_name")
        or args.get("subnet_name")
        or args.get("plan")
        or "Zielobjekt in Vorschau"
    )
    cluster = f"{conn.name} ({conn.host})" if conn else "Standard-Cluster"
    effects = {
        "vm_power": "Ändert den Laufzustand der VM; beim Ausschalten kommt es zu einer Unterbrechung.",
        "vm_resize": "Ändert die zugewiesenen vCPU-/RAM-Ressourcen; Kapazität und Performance können beeinflusst werden.",
        "subnet_create": "Legt ein Netzwerk/VLAN an; VLAN-ID, IPAM und Namenskonflikte vorher prüfen.",
        "subnets_create_batch": "Legt mehrere Netzwerke/VLANs an; Auswirkungen hängen von allen Vorschauzeilen ab.",
        "file_delete_cvm": "Löscht ausgewählte Dateien auf einer CVM; Löschung kann nicht rückgängig gemacht werden.",
        "task_abort": "Bricht einen laufenden Prism-Task ab; Ergebnis des begonnenen Vorgangs kann unvollständig sein.",
        "vcenter_vm_power": "Ändert den Laufzustand der VMware-VM; Herunterfahren unterbricht Dienste.",
        "vcenter_vm_resize": "Ändert die CPU-/RAM-Zuteilung einer ausgeschalteten VMware-VM.",
        "rp_netmap_apply": "Schreibt das Netzwerkmapping in einen Recovery Plan (und legt ggf. VLAN-Subnetze an); wirkt auf Failover und Test dieses Plans.",
    }
    effect = effects.get(tool_name, "Ändert den Clusterzustand; Auswirkungen anhand der Vorschau prüfen.")
    return f"Ziel: {target}\nCluster: {cluster}\nAuswirkung/Risiko: {effect}\nFreigabe: erst nach Prüfung der konkreten Vorschau ausführen."


class LLM(Protocol):
    def stream(self, messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[dict]: ...


class Agent:
    def __init__(
        self,
        settings: Settings,
        store: Store,
        llm: LLM,
        registry: ToolRegistry,
        broker: ApprovalBroker | None = None,
        meter: UsageMeter | None = None,
    ) -> None:
        self.settings, self.store, self.llm, self.registry = settings, store, llm, registry
        self.connections: ConnectionManager | None = getattr(registry, "connections", None)
        self.broker = broker or ApprovalBroker()
        self.meter = meter or UsageMeter(store)
        self._slots = asyncio.Semaphore(settings.llm_max_parallel)
        self.ping_seconds = PING_SECONDS

    def _limit(self, text: str) -> str:
        return truncate_text(
            str(text), self.settings.tool_output_limit, "mit gezielteren Parametern erneut abfragen"
        )

    @staticmethod
    async def _invoke(
        conn: Connection | None, fn: Any, args: dict[str, Any], timeout: float, user: str | None = None
    ) -> Any:
        """Ruft ein Werkzeug (oder dessen Vorschau) mit dem gewählten Cluster und dem Benutzer als aktivem Kontext auf."""
        token = current_connection.set(conn)
        utoken = current_user.set(user)
        try:
            return await asyncio.wait_for(fn(**args), timeout=timeout)
        finally:
            current_user.reset(utoken)
            current_connection.reset(token)

    async def _run_readonly(
        self, tool: Tool, args: dict[str, Any], conn: Connection | None = None, user: str | None = None
    ) -> str:
        try:
            result = self._limit(await self._invoke(conn, tool.handler, args, 60, user))
            source = _source_note(tool.name, args, conn)
            return f"{result}\n\n{source}" if source and not result.startswith("Fehler:") else result
        except ToolError as exc:
            return f"Fehler: {exc}"
        except TimeoutError:
            return "Fehler: Das Werkzeug hat nicht rechtzeitig geantwortet (60 s)."
        except Exception as exc:  # noqa: BLE001 - dem Modell einen lesbaren Fehler geben, nicht abstürzen
            return f"Fehler im Werkzeug {tool.name}: {type(exc).__name__}: {exc}"

    async def _handle_call(
        self, call: ToolCall, user: str, cid: str, conn: Connection | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        """Führt einen Werkzeug-Aufruf aus. Liefert Ereignisse und zuletzt {"type": "_result", "text": ...}."""
        tool = self.registry.get(call.name)
        if tool is None or tool.handler is None:
            msg = f"Fehler: Das Werkzeug '{call.name}' gibt es nicht. Verfügbar: {', '.join(self.registry.names()) or 'keine'}."
            yield {"type": "_result", "text": msg}
            return
        try:
            args = self.registry.parse_arguments(tool, call.arguments)
        except ToolError as exc:
            yield {"type": "_result", "text": f"Fehler: {exc}"}
            return

        if not tool.requires_approval:
            yield {"type": "_result", "text": await self._run_readonly(tool, args, conn, user)}
            return

        # --- ändernde Aktion: Vorschau erzeugen, Freigabe einholen ---------------------------------
        if tool.preview is None:
            yield {
                "type": "_result",
                "text": "Fehler: Für dieses ändernde Werkzeug fehlt die Vorschau; es wird nicht ausgeführt.",
            }
            return
        try:
            preview = await self._invoke(conn, tool.preview, args, 60, user)
            preview = f"{preview}\n\n{_change_risk(tool.name, args, conn)}"
            if conn is not None:
                # Die Karte (und das Protokoll) nennen immer den Cluster, auf dem etwas passieren würde.
                preview = f"Cluster: {conn.name} ({conn.host})\n{preview}"
        except ToolError as exc:
            yield {"type": "_result", "text": f"Fehler: {exc} (nichts wurde verändert)"}
            return
        except Exception as exc:  # noqa: BLE001
            yield {
                "type": "_result",
                "text": f"Fehler bei der Vorschau: {type(exc).__name__}: {exc} (nichts wurde verändert)",
            }
            return
        audit_id = self.store.audit_add(
            user, cid, tool.name, args, preview, f"{conn.name} ({conn.host})" if conn else None
        )
        try:
            approval = self.broker.create(user, tool.name, args, preview, audit_id)
        except ToolError as exc:
            self.store.audit_update(audit_id, "abgelehnt (zu viele offen)")
            yield {"type": "_result", "text": f"Fehler: {exc}"}
            return
        decision = "abgebrochen"  # gilt, wenn der Benutzer die Verbindung schließt, bevor er entscheidet
        try:
            # Die Karte wird INNERHALB des try gesendet: schließt der Benutzer genau jetzt die Seite, muss das
            # Aufräumen unten trotzdem laufen (Audit-Eintrag nicht ewig "offen", Freigabe nicht ewig gezählt).
            yield {
                "type": "approval_required",
                "id": approval.id,
                "tool": tool.name,
                "arguments": args,
                "preview": preview,
                "risk": _change_risk(tool.name, args, conn),
                "cluster": {"name": conn.name, "host": conn.host} if conn else None,
            }
            waited = 0.0
            while True:
                done, _ = await asyncio.wait({approval.future}, timeout=self.ping_seconds)
                if done:
                    decision = "freigegeben" if approval.future.result() else "abgelehnt"
                    break
                waited += self.ping_seconds
                if waited >= self.broker.timeout:
                    decision = "zeitüberschreitung"
                    break
                yield {"type": "ping"}  # Lebenszeichen, damit Proxys die Verbindung nicht kappen
        finally:
            self.broker.drop(approval.id)
            self.store.audit_update(audit_id, decision)
        yield {"type": "approval_result", "id": approval.id, "decision": decision}

        if decision != "freigegeben":
            why = {
                "abgelehnt": "Der Benutzer hat die Ausführung abgelehnt.",
                "zeitüberschreitung": "Keine Entscheidung innerhalb des Zeitlimits.",
            }.get(decision, "Abgebrochen.")
            self.store.audit_update(audit_id, outcome=why)
            yield {"type": "_result", "text": f"{why} Es wurde nichts verändert."}
            return

        try:
            out = await self._invoke(conn, tool.handler, args, ACTION_TIMEOUT, user)
            text = f"Ausgeführt (freigegeben von {user}).\n{out}"
        except ToolError as exc:
            text = f"Die Aktion ist fehlgeschlagen: {exc}"
        except TimeoutError:
            text = f"Die Aktion hat nicht rechtzeitig geantwortet ({int(ACTION_TIMEOUT)} s). Ergebnis unklar, bitte prüfen."
        except Exception as exc:  # noqa: BLE001
            text = f"Die Aktion ist fehlgeschlagen: {type(exc).__name__}: {exc}"
        self.store.audit_update(audit_id, outcome=text)
        yield {"type": "_result", "text": self._limit(text)}

    async def run_template(
        self,
        user: str,
        template_id: str,
        action: str,
        raw_params: dict[str, Any],
        conversation_id: str | None,
        cluster_id: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Führt eine Vorlage aus (siehe templates.py): feste Werkzeug-Schritte ohne Sprachmodell. Lesende Schritte laufen sofort, ändernde
        über die Freigabe-Karte. Verlauf und Ergebnisse landen im Gespräch, damit danach Rückfragen möglich sind."""
        tpl = BY_ID.get(template_id)
        if tpl is None:
            yield {"type": "error", "message": f"Die Vorlage '{template_id}' gibt es nicht."}
            return
        try:
            params = validate_params(tpl, action, raw_params or {})
            steps = tpl.build(params, action)
            missing = sorted({st.tool for st in steps} - set(self.registry.names()))
            if missing:
                raise ToolError(
                    f"Für diese Aktion fehlen Werkzeuge ({', '.join(missing)}); sie sind in dieser Installation nicht aktiviert."
                )
        except ToolError as exc:
            yield {"type": "error", "message": str(exc)}
            return
        conn: Connection | None = None
        if self.connections is not None:
            conn = self.connections.get(user, cluster_id)
            if cluster_id and conn is None:
                yield {
                    "type": "error",
                    "message": "Dieser Cluster ist nicht mehr verbunden (Verbindungen verfallen nach 12 Stunden oder beim Neustart der App).\nTipp: Oben im Cluster-Menü neu verbinden oder den Standard-Cluster wählen.",
                }
                return
        title = summary_line(tpl, action, params)
        if conversation_id:
            if not self.store.get_conversation(user, conversation_id):
                yield {
                    "type": "error",
                    "message": "Dieses Gespräch gibt es nicht (oder es gehört einem anderen Benutzer).",
                }
                return
            cid = conversation_id
        else:
            cid = self.store.create_conversation(user, tpl.title[:60])
        yield {"type": "conversation", "id": cid}
        self.store.add_message(cid, "user", title)
        stopped = False
        for i, step in enumerate(steps):
            call = ToolCall(
                id=f"tpl_{i}", name=step.tool, arguments=json.dumps(step.args, ensure_ascii=False)
            )
            self.store.add_message(cid, "assistant", "", tool_calls=[call.as_message()])
            yield {"type": "tool_call", "id": call.id, "name": call.name, "arguments": call.arguments}
            result = ""
            async for ev in self._handle_call(call, user, cid, conn):
                if ev["type"] == "_result":
                    result = ev["text"]
                else:
                    yield ev
            self.store.add_message(cid, "tool", result, tool_call_id=call.id, name=call.name)
            yield {
                "type": "tool_result",
                "id": call.id,
                "name": call.name,
                "output": result,
                "message_id": self.store.last_message_id(cid),
            }
            if result.startswith(
                (
                    "Fehler",
                    "Die Aktion ist fehlgeschlagen",
                    "Der Benutzer hat",
                    "Keine Entscheidung",
                    "Abgebrochen",
                )
            ):
                stopped = True
                break
        closing = (
            "Die Vorlage wurde nicht vollständig ausgeführt (siehe letzte Meldung oben). Es wurde nichts verändert, was nicht ausdrücklich gemeldet ist."
            if stopped
            else tpl.done
        )
        message_id = self.store.add_message(cid, "assistant", closing)
        yield {"type": "token", "text": closing}
        yield {"type": "done", "message_id": message_id}

    async def run_turn(
        self,
        user: str,
        text: str,
        conversation_id: str | None,
        cluster_id: str | None = None,
        lang: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        s = self.settings
        conn: Connection | None = None
        if self.connections is not None:
            conn = self.connections.get(user, cluster_id)
            if cluster_id and conn is None:
                yield {
                    "type": "error",
                    "message": "Dieser Cluster ist nicht mehr verbunden (Verbindungen verfallen nach 12 Stunden oder beim Neustart der App).\nTipp: Oben im Cluster-Menü neu verbinden oder den Standard-Cluster wählen.",
                }
                return
        if conversation_id:
            if not self.store.get_conversation(user, conversation_id):
                yield {
                    "type": "error",
                    "message": "Dieses Gespräch gibt es nicht (oder es gehört einem anderen Benutzer).",
                }
                return
            cid = conversation_id
        else:
            cid = self.store.create_conversation(user, " ".join(text.split())[:60] or "Neues Gespräch")
        yield {"type": "conversation", "id": cid}
        self.store.add_message(cid, "user", text)

        tools = self.registry.schemas()
        # Die Werkzeugliste ändert sich mit neuen Versionen. Ältere Antworten im Gespräch ("kann ich nicht") können deshalb
        # veraltet sein; kleine Modelle halten sich sonst an ihre eigene frühere Absage.
        if conn and conn.provider == "vmware":
            cluster_line = (
                f"\nAktiver Endpunkt: VMware vCenter {conn.name} ({conn.host}), Version "
                f"{conn.vmware.version if conn.vmware else 'unbekannt'}. Für VMware-Fragen vcenter_*-Werkzeuge nutzen. "
                "Änderungen nur über vcenter_vm_power oder vcenter_vm_resize; beide benötigen die separate Freigabe-Karte."
            )
        elif conn:
            cluster_line = (
                f"\nAktiver Cluster: {conn.name} ({conn.host}). Alle Nutanix-Werkzeuge beziehen sich auf diesen Cluster. "
                f"CLI-Zugang per SSH: Prism Central {'ja' if (conn.runner is not None and (conn.default or conn.has_pc_cli)) else 'nein'}, "
                f"Prism Element {'ja' if (conn.runner is not None and (conn.default or conn.has_pe_cli)) else 'nein'}."
            )
        else:
            cluster_line = "\nEs ist kein Cluster verbunden; Cluster-Werkzeuge melden das dann."
        system_prompt = (
            SYSTEM_PROMPT
            + cluster_line
            + language_line(lang)
            + f"\nAktuell verfügbare Werkzeuge: {', '.join(self.registry.names())}. "
            "Frühere Antworten in diesem Gespräch über fehlende Werkzeuge können veraltet sein: Gilt immer diese Liste."
        )
        tools_cost = estimate_tokens(json.dumps(tools, ensure_ascii=False)) if tools else 0
        partial = ""
        scale = 1.0  # Korrekturfaktor der Token-Schätzung, wird bei Kontext-Überlauf erhöht
        try:
            for _round in range(s.max_tool_rounds + 1):
                content, calls = "", []
                attempts = 0
                while True:
                    messages, dropped = fit_messages(
                        system_prompt,
                        self.store.messages(cid),
                        context_tokens=s.context_tokens,
                        reply_reserve=s.reply_reserve,
                        extra_tokens=tools_cost,
                        scale=scale,
                    )
                    if dropped and attempts == 0:
                        yield {
                            "type": "notice",
                            "message": f"{dropped} ältere Runde(n) passen nicht mehr in den Kontext und werden nicht berücksichtigt.",
                        }
                    sent = (
                        sum(message_tokens(m) for m in messages) + tools_cost + estimate_tokens(system_prompt)
                    )
                    meter = self.meter.begin(user, sent)
                    usage = timings = None
                    ok = False
                    try:
                        async with self._slots:
                            async for ev in self.llm.stream(messages, tools or None):
                                if ev["type"] == "content":
                                    meter.tick()
                                    content += ev["text"]
                                    partial = content
                                    yield {"type": "token", "text": ev["text"]}
                                elif ev["type"] == "tool_calls":
                                    calls = ev["calls"]
                                elif ev["type"] == "finish":
                                    usage, timings = ev.get("usage"), ev.get("timings")
                        ok = True
                        rec = meter.end(usage, timings, ok=True)
                        if rec:
                            yield {
                                "type": "usage",
                                "prompt": rec["prompt"],
                                "completion": rec["completion"],
                                "tps": rec["tps"],
                                "secs": rec["secs"],
                                "estimated": rec["estimated"],
                                "context": s.context_tokens,
                            }
                        break
                    except ContextOverflowError as exc:
                        # Unsere Schätzung war zu niedrig. Die echte Größe steht in der Antwort des Modells: damit das
                        # Budget enger setzen und neu zuschneiden, statt dem Benutzer den Fehler zu zeigen.
                        attempts += 1
                        if attempts > 2 or content:
                            raise
                        scale = max(scale, exc.prompt_tokens / max(sent, 1)) * 1.08
                    finally:
                        meter.end(
                            usage, timings, ok=ok
                        )  # bei Abbruch/Fehler: nur zählen, was wirklich verbraucht wurde
                if not calls:
                    message_id = self.store.add_message(cid, "assistant", content)
                    partial = ""
                    yield {"type": "done", "message_id": message_id}
                    return
                if _round >= s.max_tool_rounds:
                    break
                self.store.add_message(cid, "assistant", content, tool_calls=[c.as_message() for c in calls])
                partial = ""
                for call in calls:
                    yield {"type": "tool_call", "id": call.id, "name": call.name, "arguments": call.arguments}
                    result = ""
                    async for ev in self._handle_call(call, user, cid, conn):
                        if ev["type"] == "_result":
                            result = ev["text"]
                        else:
                            yield ev
                    self.store.add_message(cid, "tool", result, tool_call_id=call.id, name=call.name)
                    yield {
                        "type": "tool_result",
                        "id": call.id,
                        "name": call.name,
                        "output": result,
                        "message_id": self.store.last_message_id(cid),
                    }
            msg = f"Ich habe nach {s.max_tool_rounds} Werkzeug-Runden abgebrochen, ohne zu einer Antwort zu kommen. Formuliere die Frage enger oder nenne mir den Cluster/die VM direkt."
            self.store.add_message(cid, "assistant", msg)
            yield {"type": "token", "text": msg}
            yield {"type": "done"}
        except LLMError as exc:
            if partial:
                self.store.add_message(cid, "assistant", partial)
            yield {"type": "error", "message": str(exc)}
        except asyncio.CancelledError:
            if partial:
                self.store.add_message(cid, "assistant", partial + "\n\n[abgebrochen]")
            raise
