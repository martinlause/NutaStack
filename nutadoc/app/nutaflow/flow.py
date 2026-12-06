"""Allowlisted Flow export adapter, matching NutaFlow's observed v4 export shapes.

Unknown rule forms remain visible and uninterpreted; no implicit ALLOW or ALL.
Raw envelopes and unrelated project fields never become snapshot fields.
"""

from __future__ import annotations

from typing import Any

from app.models.snapshot import FlowCategory, FlowGroup, FlowPolicy, FlowRule, FlowRulePeer


def text(value: Any) -> str:
    return (
        str(value) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    )


def mapping(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def count(value: Any) -> int:
    return max(0, value) if isinstance(value, int) else 0


def records(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def service_summary(group: dict[str, Any]) -> str:
    parts = []
    for key, protocol in (("tcpServices", "TCP"), ("udpServices", "UDP")):
        ports = []
        for port in records(group.get(key)):
            start, end = port.get("startPort"), port.get("endPort")
            ports.append(text(start) if start == end else f"{text(start)}-{text(end)}")
        if ports:
            parts.append(protocol + "/" + ", ".join(ports))
    for item in records(group.get("icmpServices")):
        parts.append(
            f"ICMP Typ {text(item.get('type')) or 'alle'} Code {text(item.get('code')) or 'alle'}"
        )
    return "; ".join(parts) or "Keine auswertbaren Dienste"


def map_flow(envelope: dict[str, Any], parsed: dict[str, Any]) -> dict[str, Any]:
    def is_default(item: dict[str, Any]) -> bool:
        return item.get("isSystemDefined") is True or item.get("systemDefined") is True

    categories = [
        FlowCategory(
            id=text(c.get("extId")),
            key=text(c.get("key")),
            value=text(c.get("value")),
            is_default=is_default(c),
        )
        for c in records(envelope.get("categories"))
    ]
    cat_by_id = {c.id: f"{c.key}: {c.value}" for c in categories}
    services = [
        FlowGroup(
            id=text(g.get("extId")),
            name=text(g.get("name")),
            details=service_summary(g),
            is_default=is_default(g),
        )
        for g in records(envelope.get("serviceGroups"))
    ]
    service_by_id = {g.id: f"{g.name}: {g.details}" for g in services}
    addresses = []
    for g in records(envelope.get("addressGroups")):
        # Never serialize arbitrary group JSON: only known network address fields.
        parts = []
        for a in records(g.get("ipv4Addresses")) + records(g.get("ipv6Addresses")):
            value = text(a.get("value"))
            if value:
                prefix = a.get("prefixLength")
                parts.append(value + (f"/{prefix}" if isinstance(prefix, int) else ""))
        addresses.append(
            FlowGroup(
                id=text(g.get("extId")),
                name=text(g.get("name")),
                details=", ".join(parts) or "Adressstruktur nicht ausgewertet",
                is_default=is_default(g),
            )
        )
    raw_policies = records(envelope.get("policies")) or records(parsed.get("policies"))
    policies = [
        FlowPolicy(
            id=text(p.get("extId")),
            name=text(p.get("name")),
            policy_type=text(p.get("type")),
            state=text(p.get("state")),
            description=text(p.get("description")),
        )
        for p in raw_policies
    ]
    rules: list[FlowRule] = []
    if isinstance(parsed.get("rules"), list):
        for r in records(parsed["rules"]):
            peer_data = mapping(r.get("peer"))
            ref = mapping(r.get("sourceRef"))
            rules.append(
                FlowRule(
                    policy_name=text(r.get("policyName")),
                    policy_type=text(r.get("policyType")),
                    policy_state=text(r.get("policyState")),
                    secured_group=text(r.get("securedGroup")),
                    protocol=text(r.get("protocol")),
                    ports=text(r.get("ports")),
                    direction=text(r.get("direction")),
                    peer=FlowRulePeer(
                        kind=text(peer_data.get("kind")), label=text(peer_data.get("label"))
                    ),
                    action=text(r.get("action")),
                    interpreted=r.get("interpreted") is True,
                    is_bidirectional=r.get("isBidirectional") is True,
                    policy_id=text(ref.get("policyExtId")),
                    rule_id=text(ref.get("ruleExtId")),
                )
            )
    else:

        def category_label(refs: Any) -> str:
            return " + ".join(
                cat_by_id.get(text(x), f"Unbekannte Kategorie ({text(x)})")
                for x in (refs if isinstance(refs, list) else [])
            )

        for policy in raw_policies:
            for rule in records(policy.get("rules")):
                spec = mapping(rule.get("spec"))
                shape = text(spec.get("$objectType"))
                secured = category_label(spec.get("securedGroupCategoryReferences")) or "Unbekannt"
                direction, kind, peer, action, protocol = (
                    "UNBEKANNT",
                    "UNBEKANNT",
                    shape or "Unbekanntes Regelformat",
                    "UNBEKANNT",
                    "UNBEKANNT",
                )
                interpreted = False
                if shape.endswith("IntraEntityGroupRuleSpec"):
                    direction, kind, peer = "INTRA", "CATEGORY", secured
                    action = text(spec.get("securedGroupAction")) or "UNBEKANNT"
                    protocol = "ALL"
                    interpreted = action in ("ALLOW", "DENY")
                elif shape.endswith("ApplicationRuleSpec"):
                    refs = spec.get("serviceGroupReferences") or []
                    if refs:
                        protocol = "; ".join(
                            service_by_id.get(text(x), f"Unbekannte Service-Group ({text(x)})")
                            for x in refs
                        )
                    elif spec.get("isAllProtocolAllowed") is True:
                        protocol = "ALL"
                    for prefix, label in (("src", "INBOUND"), ("dest", "OUTBOUND")):
                        if spec.get(prefix + "CategoryReferences") is not None:
                            direction = label
                            kind = (
                                "SUBNET"
                                if spec.get(prefix + "CategoryAssociatedEntityType") == "SUBNET"
                                else "CATEGORY"
                            )
                            peer = category_label(spec[prefix + "CategoryReferences"])
                            action, interpreted = "ALLOW", bool(peer)
                            break
                        subnet = spec.get(prefix + "Subnet")
                        if isinstance(subnet, dict):
                            direction, kind = label, "SUBNET"
                            peer = text(subnet.get("value"))
                            if subnet.get("prefixLength") is not None:
                                peer += "/" + text(subnet["prefixLength"])
                            action, interpreted = "ALLOW", bool(peer)
                            break
                        allow = spec.get(prefix + "AllowSpec")
                        if allow is not None:
                            direction, kind, peer = label, "ALL", text(allow)
                            action = {"ALL": "ALLOW", "NONE": "DENY"}.get(text(allow), "UNBEKANNT")
                            interpreted = action != "UNBEKANNT"
                            break
                    interpreted = interpreted and protocol != "UNBEKANNT"
                if "Unbekannte" in peer or "Unbekannte" in secured or "Unbekannte" in protocol:
                    interpreted = False
                rules.append(
                    FlowRule(
                        policy_id=text(policy.get("extId")),
                        rule_id=text(rule.get("extId")),
                        policy_name=text(policy.get("name")),
                        policy_type=text(policy.get("type")),
                        policy_state=text(policy.get("state")),
                        secured_group=secured,
                        protocol=protocol,
                        direction=direction,
                        peer=FlowRulePeer(kind=kind, label=peer),
                        action=action,
                        interpreted=interpreted,
                    )
                )
    return dict(
        flow_rules=rules,
        flow_policies=policies,
        flow_categories=categories,
        flow_service_groups=services,
        flow_address_groups=addresses,
        flow_policy_count=max(
            len(policies),
            len({r.policy_id or r.policy_name for r in rules}),
            count(parsed.get("policyCount")),
        ),
        flow_unrecognized_count=max(
            sum(not r.interpreted for r in rules),
            count(parsed.get("unrecognizedCount")),
        ),
    )
