"""Inhalt der Info-Kachel: worauf NutaLLM basiert und wie leistungsfähig es ist.

Standardtexte für das Modell im SVA DemoLab. Die Generierungsrate stammt aus dem Kurztest am 05.12.2026.
Bei einem Modellwechsel lassen sich einzelne Felder per NUTALLM_MODEL_INFO (JSON) überschreiben."""

from __future__ import annotations

from typing import Any

from .config import Settings

DEFAULT_MODEL_INFO: dict[str, Any] = {
    "name": "Qwen4-35B-A3B",
    "summary": (
        "NutaLLM nutzt Qwen4-35B-A3B im SVA DemoLab. Das Modell läuft auf einer V100-GPU und der CPU einer AHV-VM. "
        "Die Anfragen gehen nicht an einen Cloud-Dienst."
    ),
    "facts": [
        ["Modell", "Qwen4-35B-A3B, Mixture of Experts (ca. 35 Mrd. Parameter, ca. 3 Mrd. pro Token aktiv)"],
        [
            "Komprimierung",
            "GGUF Q4_K_M. Die Expertengewichte bleiben im RAM, andere Modellteile laufen auf der GPU.",
        ],
        ["Laufzeit", "llama.cpp mit CUDA, OpenAI-kompatible API"],
        ["Hardware", "1 × NVIDIA Tesla V100 (16 GB) per GPU-Passthrough in einer AHV-VM"],
        ["Anbindung", "Nutanix Enterprise AI Gateway (eigener Endpoint mit API-Schlüssel)"],
        ["Kontext", "{context_tokens} Token pro Gespräch (grob 10.000 Wörter inklusive Werkzeug-Ausgaben)"],
        [
            "Geschwindigkeit",
            "Ca. 21 Token/s bei der Textgenerierung (im Kurztest gemessen, 05.12.2026).",
        ],
        ["Parallel", "4 gleichzeitige Anfragen, weitere warten"],
    ],
    "strengths": [
        "Versteht und schreibt Deutsch und Englisch, gut für Erklärungen und Zusammenfassungen",
        "Kann Werkzeuge selbst aufrufen (Cluster abfragen, KB lesen) und aus den Ergebnissen eine Antwort bauen",
        "Hält sich an Quellen, wenn man sie ihm gibt (NutaVault-Artikel mit KB-Nummer)",
    ],
    "limits": [
        "Deutlich kleiner als die großen Cloud-Modelle: bei kniffligen, mehrstufigen Fragen kann es danebenliegen",
        "Die Quantisierung kann die Genauigkeit gegenüber dem unkomprimierten Modell verringern",
        "Kleiner Kontext: sehr lange Logs oder NCC-Ausgaben werden gekürzt",
        "Kann sich irren und Dinge erfinden – Befehle und Werte vor dem Ausführen prüfen; Änderungen passieren nur nach deiner Freigabe",
    ],
    "assessment": (
        "Einschätzung (kein Benchmark): ein solides Arbeitsmodell für Support-Fragen mit Nachschlagen und einfacher Diagnose; "
        "für schwierige Analysen ist ein größeres Modell besser. Mit stärkerer Hardware lässt sich NutaLLM per Einstellung umstellen."
    ),
}


def appliance_info(settings: Settings) -> dict[str, Any]:
    """Info-Kachel der Kunden-Appliance: beschreibt das Modell, das der Kunde eingetragen hat (nicht das Qwen-Modell des Demolabs)."""
    local = settings.llm_provider in ("openai-compatible", "builtin")
    where = {
        "anthropic": "Claude von Anthropic über die API des Kunden-Kontos",
        "openai": "ein OpenAI-Modell über die API des Kunden-Kontos",
        "openai-compatible": "ein Modell auf einem Modell-Server des Kunden (OpenAI-kompatible Schnittstelle)",
        "builtin": "ein kleines Sprachmodell, das direkt in dieser Appliance auf der CPU läuft (Qwen3-4B, kein Internet nötig)",
    }.get(settings.llm_provider, "ein Sprachmodell")
    configured = bool(settings.llm_api_key.get_secret_value())
    return {
        "name": settings.llm_model if configured else "nicht eingerichtet",
        "summary": (
            f"NutaLLM nutzt {where}. Das Modell wird in der Appliance unter „KI-Anbindung“ eingetragen."
            + (
                " Die Fragen bleiben im Netz des Kunden."
                if local
                else " Fragen und Werkzeug-Ausgaben gehen an den gewählten Anbieter."
            )
        ),
        "facts": [
            ["Modell", f"{settings.llm_model}" if configured else "noch nicht eingerichtet"],
            ["Anbieter", settings.llm_provider],
            ["Adresse", settings.llm_base_url],
            ["Kontext", "{context_tokens} Token pro Gespräch (einstellbar unter KI-Anbindung)"],
            [
                "Zugangsdaten",
                "Cluster- und vCenter-Passwörter werden nur im Arbeitsspeicher gehalten; der API-Schlüssel liegt verschlüsselt auf der Appliance",
            ],
        ],
        "strengths": [
            "Fragt Nutanix-Cluster und vCenter selbst ab und beantwortet Fragen aus den Ergebnissen",
            "Änderungen nur nach ausdrücklicher Freigabe, jede wird protokolliert",
        ],
        "limits": [
            "Die Antwortqualität hängt vom gewählten Modell ab; bei kleinen lokalen Modellen sind kniffelige Fragen unsicher",
            "Kann sich irren: Befehle und Werte vor dem Ausführen prüfen",
        ]
        + (
            []
            if local
            else ["Bei Claude/OpenAI verlassen die Fragen samt gelesenen Cluster-Daten das Kundennetz"]
        ),
        "assessment": "",
    }


def build_info(settings: Settings, tool_names: list[str]) -> dict[str, Any]:
    info = {**DEFAULT_MODEL_INFO, **settings.model_info}
    if settings.appliance:
        info = {**DEFAULT_MODEL_INFO, **appliance_info(settings), **settings.model_info}
    ctx = f"{settings.context_tokens:,}".replace(",", ".")
    info["facts"] = [[k, v.replace("{context_tokens}", ctx)] for k, v in info["facts"]]
    reading = [
        n
        for n in tool_names
        if n
        not in (
            "vm_power",
            "vm_resize",
            "task_abort",
            "file_delete_cvm",
            "subnet_create",
            "subnets_create_batch",
            "subnets_delete",
            "rp_netmap_apply",
            "flow_policies_create",
            "ops_health_check",
            "alert_triage",
            "cluster_compare",
        )
    ]
    changing = [
        n
        for n in tool_names
        if n
        in (
            "vm_power",
            "vm_resize",
            "task_abort",
            "file_delete_cvm",
            "subnet_create",
            "subnets_create_batch",
            "subnets_delete",
            "rp_netmap_apply",
            "flow_policies_create",
            "ops_health_check",
            "alert_triage",
            "cluster_compare",
        )
    ]
    info["tools"] = {"reading": reading, "changing": changing}
    return info
