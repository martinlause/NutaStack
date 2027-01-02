"""Requests for a language model, built from masked facts only. Nothing is sent from here."""

from __future__ import annotations

from collections import Counter

from app.models.report import ReportLanguage
from app.renderers.art import facts
from app.renderers.services import decisions
from app.renderers.workspace import mask

LANGUAGES: dict[str, str] = {
    "de": "Deutsch", "en": "English", "fr": "français", "es": "español", "it": "italiano", "pt": "português", "nl": "Nederlands",
    "pl": "polski", "cs": "čeština", "sv": "svenska", "da": "dansk", "fi": "suomi", "el": "ελληνικά", "ro": "română", "hu": "magyar",
    "uk": "українська", "tr": "Türkçe", "ru": "русский", "zh": "中文", "hes": "Hessisch",
}
TARGETS = {
    "management_summary": "Write an introduction for the management of the customer: what the environment is for, how well it is protected, and the two or three points that need a decision. 90 to 140 words, no list.",
    "operational_notes": "Write notes for the daily operation of this environment: what to check daily, weekly and monthly, derived from the facts. 6 to 10 short lines, each starting with a hyphen.",
    "startup_procedure": "Write the order in which to start this environment after a complete power loss, as numbered steps. Name the clusters. Leave out commands.",
    "shutdown_procedure": "Write the order in which to shut this environment down in a controlled way, as numbered steps. Name the clusters. Leave out commands.",
    "backup_validation_notes": "Write how the recovery of this environment can be tested twice a year, as numbered steps, derived from the facts about replication and protection.",
}


def _facts(snapshot, baseline=None) -> str:
    def tr(de, en, es):
        return en

    names = {c.uuid: c.name for c in snapshot.clusters}
    lines = []
    for c in snapshot.clusters:
        running = sum((v.power_state or "").upper() in facts.ON for v in snapshot.vms if v.cluster_uuid == c.uuid)
        pool = facts.pools(snapshot.model_copy(update={"clusters": [c]}))[0]
        parts = [f"{len(c.hosts)} hosts", f"AOS {c.aos_version}" if c.aos_version else "", f"replication factor {c.redundancy_factor}" if c.redundancy_factor else "",
                 f"{running} running VMs", f"storage {100 * pool.used / pool.total:.0f} % used of {facts.size(pool.total)}" if pool.total else ""]
        lines.append(f"- Cluster {c.name}: " + ", ".join(filter(None, parts)))
    lines += [f"- Replication {names.get(x.source, x.source)} to {names.get(x.target, x.target)}: {facts.rpo_label(x.rpo, tr)}" for x in facts.replications(snapshot)]
    words = {"good": "ok", "warn": "check", "bad": "act", "unknown": "not reported"}
    lines += [f"- Check {c.area}: {words.get(c.status, c.status)}, {c.text}" for c in facts.health(snapshot, baseline, tr)]
    lines += [f"- Setting {d.title}: {d.value}" for d in decisions(snapshot, "en")]
    alerts = Counter(a.title or a.message for a in facts.open_alerts(snapshot))
    lines += [f"- Open alert ({n}x): {text[:160]}" for text, n in alerts.most_common(8)]
    return "\n".join(lines)[:9000]


def request(snapshot, target: str, *, language: ReportLanguage = "de", extra=()) -> dict:
    """The exact messages for the model, and the real names behind the aliases in them."""
    (hidden,), originals = mask(snapshot, extra=extra)
    if target.startswith("decision:"):
        item = next((d for d in decisions(hidden, "en") if d.id == target.removeprefix("decision:")), None)
        if item is None:
            raise KeyError(target)
        task = (f"The documentation lists the design decision '{item.title}: {item.value}'. Write the reason for it in one or two sentences, "
                "as a proposal that the author checks. Base it on the facts and on what is usual for Nutanix.")
    else:
        task = TARGETS[target]
    system = (
        "You write for the technical documentation of a Nutanix environment. Use only the facts below and general knowledge about Nutanix. "
        "Never invent numbers, names or agreements. If something is not known, leave it out. Names such as Object-0001 are placeholders: "
        "keep them exactly. Write plain sentences without marketing words, without Markdown headings and without bold text. "
        "Reply only with the text itself."
    )
    text = f"{task}\n\nLanguage of the text: {LANGUAGES[language]}\n\nFacts:\n{_facts(hidden)}"
    return {
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
        "names": {alias: name for alias, name in originals.items() if alias in text},
    }


def decision_rows(snapshot, language="de") -> list[dict[str, str]]:
    own = snapshot.metadata.decision_reasons
    usual = decisions(snapshot.model_copy(update={"metadata": snapshot.metadata.model_copy(update={"decision_reasons": {}})}), language)
    return [{"id": d.id, "title": d.title, "value": d.value, "usual": d.reason, "reason": own.get(d.id, "")} for d in usual]


