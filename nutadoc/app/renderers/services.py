"""Chapters for the services on the clusters, their protection, and the design decisions."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from app.renderers.art import facts, services
from app.renderers.common import join_or_dash
from app.renderers.i18n import tr as translate
from app.renderers.report import Heading, Note, Paragraph, Section, Table, pictures


@dataclass(frozen=True)
class Decision:
    id: str
    title: str
    value: str
    reason: str
    effect: str
    icon: str
    own: bool = False


def _names(snapshot) -> dict[str, str]:
    return {c.uuid: c.name for c in snapshot.clusters}


def _number(value, language) -> str:
    return "–" if value is None else f"{value:,}".replace(",", "." if language in {"de", "hes", "es"} else ",")


# Decisions ------------------------------------------------------------------------


def decisions(snapshot, language="de") -> list[Decision]:
    """What was chosen, why this is usually done and what follows from it.

    Every entry comes from a collected value. The reason is the usual one, unless the
    project wrote its own.
    """
    def tr(de, en, es):
        return translate(language, de, en, es)

    own = snapshot.metadata.decision_reasons
    found: list[Decision] = []

    def add(uid, title, value, reason, effect, icon):
        mine = (own.get(uid) or "").strip()
        found.append(Decision(uid, title, value, mine or reason, effect, icon, bool(mine)))

    def spread(values) -> str:
        """"RF 2 (A, B), RF 3 (C)": equal answers of several clusters are joined."""
        groups: dict[str, list[str]] = {}
        for cluster, value in values:
            groups.setdefault(value, []).append(cluster.name)
        if len(groups) == 1:
            return next(iter(groups))
        return ", ".join(f"{value} ({', '.join(names)})" for value, names in groups.items())

    clusters = snapshot.clusters
    if len(clusters) > 1:
        add("clusters", tr("Aufteilung", "Split", "División"), tr("{0} getrennte Cluster", "{0} separate clusters", "{0} clústeres separados").format(len(clusters)),
            tr("Trennt Standorte oder Aufgaben, damit ein Ausfall oder ein Update nicht alles betrifft.", "Separates sites or purposes, so that a failure or an update does not affect everything.", "Separa sitios o tareas para que un fallo no afecte a todo."),
            tr("Jeder Cluster braucht eigene Reserven. Freie Kapazität lässt sich nicht teilen.", "Every cluster needs its own reserves. Free capacity cannot be shared.", "Cada clúster necesita sus propias reservas."), "cluster")
    factors = [(c, c.redundancy_factor) for c in clusters if c.redundancy_factor]
    if factors:
        low = min(f for _, f in factors)
        add("redundancy", tr("Datenkopien", "Copies of data", "Copias de datos"), spread([(c, f"RF {f}") for c, f in factors]),
            tr("Zwei Kopien überstehen den Ausfall eines Hosts oder einer Disk und brauchen den wenigsten Speicher.", "Two copies survive the loss of one host or disk and need the least storage.", "Dos copias resisten la caída de un host o disco con el menor espacio.") if low == 2
            else tr("Drei Kopien überstehen zwei gleichzeitige Ausfälle.", "Three copies survive two failures at the same time.", "Tres copias resisten dos fallos simultáneos."),
            tr("Die Hälfte des Rohspeichers ist für die zweite Kopie. Fallen zwei Hosts zugleich aus, können Daten fehlen.", "Half of the raw storage holds the second copy. If two hosts fail at once, data may be missing.", "La mitad del espacio guarda la segunda copia.") if low == 2
            else tr("Zwei Drittel des Rohspeichers sind für die weiteren Kopien. Nötig sind mindestens fünf Hosts.", "Two thirds of the raw storage hold the other copies. At least five hosts are needed.", "Dos tercios del espacio son para copias. Se necesitan cinco hosts."), "storage")
    restarts = [(c, c.ahv_ha) for c in clusters if c.ahv_ha and c.ahv_ha.failover_enabled is not None]
    if restarts:
        def reserve(ha):
            if not ha.failover_enabled:
                return tr("kein automatischer Neustart", "no automatic restart", "sin reinicio automático")
            held = ha.num_host_failures_to_tolerate
            if held:
                return tr("Platz für den Ausfall von {0} Host reserviert", "Room reserved for the loss of {0} host", "Reserva para la caída de {0} host").format(held) if held == 1 else tr("Platz für den Ausfall von {0} Hosts reserviert", "Room reserved for the loss of {0} hosts", "Reserva para la caída de {0} hosts").format(held)
            return tr("Neustart, soweit Platz ist", "Restart as far as there is room", "Reinicio si hay espacio")

        promised = all(ha.failover_enabled and ha.num_host_failures_to_tolerate for _, ha in restarts)
        add("restart", tr("Neustart bei Hostausfall", "Restart after host loss", "Reinicio tras caída"), spread([(c, reserve(ha)) for c, ha in restarts]),
            tr("Alle VMs sollen nach einem Ausfall sicher wieder starten.", "All VMs should surely restart after a failure.", "Todas las VM deben reiniciarse con seguridad.") if promised
            else tr("Der ganze Arbeitsspeicher bleibt für VMs nutzbar.", "All memory stays available for VMs.", "Toda la memoria queda disponible para VM."),
            tr("Der reservierte Arbeitsspeicher steht im Alltag nicht für VMs bereit.", "The reserved memory is not available for VMs in daily use.", "La memoria reservada no está disponible a diario.") if promised
            else tr("Ist der Cluster voll, starten nach einem Ausfall nicht alle VMs.", "If the cluster is full, not all VMs restart after a failure.", "Si el clúster está lleno, no todas las VM reinician."), "power")
    modes = list(dict.fromkeys((s.bond_mode or "").upper().replace("-", "_") for s in snapshot.networking.virtual_switches if s.bond_mode))
    if modes:
        mode = modes[0]
        balanced = "TCP" in mode or "LACP" in mode or "ACTIVE_ACTIVE" in mode or mode == "BALANCE_TCP"
        add("uplinks", tr("Netzwerkanschluss der Hosts", "Host uplinks", "Enlaces de los hosts"), ", ".join(m.replace("_", "-").lower() for m in modes),
            tr("Ein zweites Kabel übernimmt sofort. Am Switch ist dafür nichts einzurichten.", "A second cable takes over at once. Nothing has to be set up on the switch.", "Un segundo cable asume al instante. No requiere ajustes en el switch.") if "ACTIVE_BACKUP" in mode
            else tr("Die Bandbreite aller Kabel wird zugleich genutzt.", "The bandwidth of all cables is used at the same time.", "Se usa el ancho de banda de todos los cables."),
            tr("Es arbeitet immer nur ein Kabel. Das zweite ist reine Reserve.", "Only one cable works at a time. The second is pure reserve.", "Solo trabaja un cable. El segundo es reserva.") if "ACTIVE_BACKUP" in mode
            else tr("Die Switches müssen LACP sprechen und passend eingerichtet sein.", "The switches must speak LACP and be configured to match.", "Los switches deben usar LACP.") if balanced
            else tr("Eine einzelne VM nutzt höchstens die Bandbreite eines Kabels.", "A single VM uses at most the bandwidth of one cable.", "Una VM usa como máximo un cable."), "network")
    links = facts.replications(snapshot)
    if links:
        names = _names(snapshot)
        sync = [x for x in links if x.rpo == 0]
        text = ", ".join(dict.fromkeys(f"{names.get(x.source, x.source)} → {names.get(x.target, x.target)}: {facts.rpo_label(x.rpo, tr)}" for x in links))
        add("replication", tr("Zweiter Standort", "Second site", "Segundo sitio"), text,
            tr("Bei synchroner Kopie geht beim Ausfall eines Standorts nichts verloren.", "With synchronous copies nothing is lost when a site fails.", "Con copia síncrona no se pierde nada.") if sync
            else tr("Die zeitversetzte Kopie belastet die Leitung wenig und bremst keine VM.", "The delayed copy needs little bandwidth and slows down no VM.", "La copia asíncrona apenas carga la línea."),
            tr("Jeder Schreibvorgang wartet auf den zweiten Standort. Nutanix verlangt dafür höchstens 5 ms Laufzeit hin und zurück.", "Every write waits for the second site. Nutanix requires a round trip of at most 5 ms.", "Cada escritura espera al segundo sitio. Nutanix exige como máximo 5 ms.") if sync
            else tr("Beim Ausfall fehlen die Änderungen seit der letzten Kopie.", "After a failure the changes since the last copy are missing.", "Faltan los cambios desde la última copia."), "recovery")
    elif len(clusters) > 1 and any(c.data_protection for c in clusters):
        add("replication", tr("Zweiter Standort", "Second site", "Segundo sitio"), tr("keine Replikation gemeldet", "no replication reported", "sin replicación informada"),
            tr("Oft übernimmt eine Backup-Lösung diesen Schutz.", "Often a backup product provides this protection.", "A menudo lo cubre una solución de copia."),
            tr("Nach einem Ausfall des Standorts müssen VMs aus der Sicherung zurückgeholt werden.", "After the loss of a site, VMs must be restored from backup.", "Tras la caída hay que restaurar las VM."), "recovery")
    saving = [(c, [label for label, on in (
        (tr("Kompression", "compression", "compresión"), any(s.compression_enabled for s in c.storage_containers)),
        (tr("Deduplizierung", "deduplication", "deduplicación"), any(s.deduplication_enabled for s in c.storage_containers)),
        ("Erasure Coding", any(s.erasure_coding_enabled for s in c.storage_containers)),
    ) if on]) for c in clusters if c.storage_containers]
    if any(x for _, x in saving):
        coding = any("Erasure Coding" in x for _, x in saving)
        add("saving", tr("Speicher sparen", "Saving storage", "Ahorro de espacio"), spread([(c, " + ".join(x) or tr("nichts davon", "none", "nada")) for c, x in saving]),
            tr("Kompression spart bei den meisten Daten Platz, ohne spürbar zu bremsen.", "Compression saves space for most data without a noticeable slowdown.", "La compresión ahorra espacio sin frenar."),
            tr("Erasure Coding lohnt sich für selten geänderte Daten. Der Neuaufbau nach einem Ausfall dauert länger.", "Erasure coding pays off for data that rarely changes. A rebuild takes longer.", "Erasure coding conviene para datos poco cambiantes.") if coding
            else tr("Wie viel gespart wird, hängt von den Daten ab. Für die Planung zählt der Wert ohne Ersparnis.", "The saving depends on the data. Plan with the value without savings.", "El ahorro depende de los datos."), "disk")
    security = snapshot.security.clusters if snapshot.security else []
    if security and any(x.encryption_options or x.encryption_in_transit is not None for x in security):
        rest = [x for x in security if x.encryption_options]
        kept = Counter(x.key_server for x in rest if x.key_server)
        where = {"EXTERNAL": tr("Schlüssel auf eigenem Server", "keys on a separate server", "claves en servidor propio"), "LOCAL": tr("Schlüssel auf dem Cluster", "keys on the cluster", "claves en el clúster"), "PRISM_CENTRAL": tr("Schlüssel in Prism Central", "keys in Prism Central", "claves en Prism Central")}
        value = tr("{0} von {1} Clustern verschlüsselt", "{0} of {1} clusters encrypted", "{0} de {1} clústeres cifrados").format(len(rest), len(security))
        if kept:
            value += ", " + ", ".join(where.get(k, k) for k in kept)
        add("encryption", tr("Verschlüsselung", "Encryption", "Cifrado"), value,
            tr("Eine ausgebaute oder gestohlene Disk ist ohne Schlüssel nicht lesbar.", "A removed or stolen disk cannot be read without the key.", "Un disco robado no se puede leer sin la clave.") if rest
            else tr("Der Schutz der Räume gilt oft als ausreichend.", "The protection of the rooms is often seen as sufficient.", "A menudo basta la protección física."),
            tr("Ist der Schlüsselserver beim Start nicht erreichbar, bleiben die Daten gesperrt. Er braucht eine eigene Ausfallsicherung.", "If the key server cannot be reached at startup, the data stays locked. It needs its own redundancy.", "Si el servidor de claves no responde al arrancar, los datos quedan bloqueados.") if "EXTERNAL" in kept
            else tr("Die Sicherung der Schlüssel gehört an einen Ort außerhalb des Clusters.", "The backup of the keys belongs in a place outside the cluster.", "La copia de las claves debe estar fuera del clúster.") if rest
            else tr("Ausgebaute Disks müssen sicher vernichtet werden.", "Removed disks must be destroyed securely.", "Los discos retirados deben destruirse."), "lock")
    for pc in snapshot.prism_centrals[:1]:
        size = len(pc.node_uuids) or (3 if pc.high_availability_enabled else 1 if pc.high_availability_enabled is False else 0)
        if size:
            add("prism-central", "Prism Central", tr("eine VM", "one VM", "una VM") if size == 1 else tr("{0} VMs im Verbund", "{0} VMs as a group", "{0} VM en grupo").format(size),
                tr("Eine VM genügt für mittlere Umgebungen und spart Arbeitsspeicher.", "One VM is enough for medium environments and saves memory.", "Una VM basta para entornos medianos.") if size == 1
                else tr("Die Verwaltung bleibt beim Ausfall einer VM erreichbar.", "Management stays available when one VM fails.", "La gestión sigue disponible si falla una VM."),
                tr("Fällt sie aus, laufen die Cluster weiter. Verwaltung, Flow-Änderungen und Umschaltpläne warten bis zum Neustart.", "If it fails, the clusters keep running. Management, Flow changes and recovery plans wait for the restart.", "Si falla, los clústeres siguen. La gestión espera al reinicio.") if size == 1
                else tr("Der Verbund braucht den dreifachen Arbeitsspeicher.", "The group needs three times the memory.", "El grupo necesita el triple de memoria."), "prism")
    policies = [p for p in snapshot.security_policies if not p.system_defined]
    if policies:
        enforced = sum(p.state.upper() == "ENFORCE" for p in policies)
        add("segmentation", tr("Trennung der VMs", "Separation of VMs", "Separación de VM"), tr("{0} Regelwerke, davon {1} durchgesetzt", "{0} policies, {1} of them enforced", "{0} políticas, {1} aplicadas").format(len(policies), enforced),
            tr("Ein befallener Server soll sich nicht im ganzen Netz ausbreiten können.", "An infected server should not be able to spread across the network.", "Un servidor infectado no debe propagarse."),
            tr("Neue Anwendungen brauchen eine Freigabe. Regelwerke im Beobachten sperren noch nichts.", "New applications need a rule. Policies in monitoring mode do not block anything yet.", "Las aplicaciones nuevas necesitan reglas.") if enforced < len(policies)
            else tr("Neue Anwendungen brauchen zuerst eine Freigabe.", "New applications need a rule first.", "Las aplicaciones nuevas necesitan reglas."), "shield")
    control = [(k, sum(n.role == "control" for n in k.nodes)) for k in snapshot.kubernetes_clusters]
    if any(n for _, n in control):
        add("kubernetes", tr("Kubernetes-Steuerung", "Kubernetes control plane", "Control de Kubernetes"),
            ", ".join(f"{k.name}: " + (tr("{0} Knoten", "{0} nodes", "{0} nodos").format(n) if n != 1 else tr("1 Knoten", "1 node", "1 nodo")) for k, n in control),
            tr("Drei Knoten halten die Steuerung beim Ausfall eines Knotens am Leben. Für Tests genügt einer.", "Three nodes keep the control plane alive when one fails. One is enough for tests.", "Tres nodos mantienen el control. Para pruebas basta uno."),
            tr("Die Knoten müssen auf verschiedenen Hosts liegen, sonst hilft die Zahl nicht.", "The nodes must be on different hosts, otherwise the number does not help.", "Los nodos deben estar en hosts distintos."), "kubernetes")
    locked = [(s, b) for s in snapshot.object_stores for b in s.buckets if b.object_lock]
    if locked:
        add("object-lock", tr("Unveränderbare Ablage", "Immutable storage", "Almacenamiento inmutable"), ", ".join(f"{b.name}" + (f" ({b.lock_days} " + tr("Tage", "days", "días") + ")" if b.lock_days else "") for _, b in locked[:4]) + (" …" if len(locked) > 4 else ""),
            tr("Sicherungen bleiben auch nach einem Angriff lesbar, weil niemand sie vorzeitig löschen kann.", "Backups stay readable after an attack, because nobody can delete them early.", "Nadie puede borrar las copias antes de tiempo."),
            tr("Der Platz wird erst nach Ablauf der Frist wieder frei.", "The space becomes free only after the period has ended.", "El espacio se libera al vencer el plazo."), "bucket")
    return found


def decision_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("entscheidungen", "Designentscheidungen")
    found = decisions(snapshot, options.language)
    if not found:
        return section
    section.blocks += [
        Paragraph(say(
            "Dieses Kapitel hält fest, was entschieden wurde und was daraus folgt. Die Werte stammen aus der Erfassung.",
            "This chapter records what was decided and what follows from it. The values come from the collection.",
            "Este capítulo recoge las decisiones y sus consecuencias. Los valores proceden de la captura.")),
        *pictures(services.decisions(found, language=options.language, accent=options.accent_color)),
        Table(
            [say("Thema", "Topic", "Tema"), say("Entscheidung", "Decision", "Decisión"), say("Grund", "Reason", "Motivo"), say("Folge", "Consequence", "Consecuencia")],
            [[d.title, d.value, d.reason if d.own else f"{d.reason}\u00a0*", d.effect] for d in found], [0.9, 1.3, 1.7, 1.7],
        ),
    ]
    if any(not d.own for d in found):
        section.blocks.append(Note(say(
            "* Üblicher Grund für diese Einstellung, nicht die Aussage des Projekts. Eigene Gründe lassen sich in NutaDoc eintragen.",
            "* The usual reason for this setting, not a statement of the project. Own reasons can be entered in NutaDoc.",
            "* Motivo habitual, no una declaración del proyecto. Se pueden añadir motivos propios en NutaDoc.")))
    return section


# Services --------------------------------------------------------------------------


def kubernetes_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("kubernetes", "Kubernetes")
    names, hosts = _names(snapshot), {h.uuid: h.name for c in snapshot.clusters for h in c.hosts}
    section.blocks += pictures(
        services.kubernetes(snapshot, language=options.language, accent=options.accent_color),
        say("Jeder Kasten unten ist ein Host. Gestrichelte Linien zeigen, auf welchem Host ein Knoten läuft.",
            "Every box at the bottom is a host. Dashed lines show which host runs a node.",
            "Cada caja es un host. Las líneas muestran dónde se ejecuta cada nodo."))
    section.blocks.append(Note(say(
        "Erkannt an der Kategorie KubernetesClusterName, die NKP und die Nutanix Cluster API an ihre VMs schreiben. Ob ein Knoten zur Steuerung gehört, folgt aus seinem Namen.",
        "Recognized by the category KubernetesClusterName, which NKP and the Nutanix Cluster API put on their VMs. Whether a node belongs to the control plane follows from its name.",
        "Reconocido por la categoría KubernetesClusterName. El rol se deduce del nombre.")))
    for item in snapshot.kubernetes_clusters:
        check = facts.kubernetes_check(item, say)
        section.blocks += [
            Heading(f"{item.name} ({names.get(item.cluster_uuid or '', '–')})"),
            Paragraph(check.text + "."),
            Table(
                [say("Knoten", "Node", "Nodo"), say("Rolle", "Role", "Rol"), "Host", "vCPU", "RAM", "IP"],
                [[n.name, {"control": say("Steuerung", "Control plane", "Control"), "worker": "Worker"}.get(n.role, "–"), hosts.get(n.host_uuid or "", "–"),
                  str(n.vcpus or "–"), facts.size(n.memory_bytes) if n.memory_bytes else "–", join_or_dash(n.ip_addresses)] for n in item.nodes],
                [1.6, 0.9, 1.4, 0.5, 0.7, 1.1],
            ),
        ]
    return section


def database_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("datenbanken", "Datenbanken (NDB)")
    section.blocks += pictures(
        services.databases(snapshot, language=options.language, accent=options.accent_color),
        say("Jeder Balken zeigt, wie weit eine Datenbank zurückgeholt werden kann. Je älter der Stand, desto gröber die Schritte.",
            "Every bar shows how far back a database can be restored. The older the state, the coarser the steps.",
            "Cada barra muestra hasta dónde se puede restaurar una base de datos."))
    for service in snapshot.database_services:
        rows = [
            [d.name, " ".join(filter(None, [d.engine, d.version])), say("Klon", "Clone", "Clon") if d.clone else say("Original", "Source", "Origen"),
             join_or_dash(d.servers), facts.size(d.size_bytes) if d.size_bytes else "–", d.sla or "–", d.status or "–"]
            for d in sorted(service.databases, key=lambda d: (d.clone, d.name.casefold()))
        ]
        section.blocks += [
            Heading(" ".join(filter(None, ["NDB", service.version, service.address]))),
            Table([say("Datenbank", "Database", "Base de datos"), "System", say("Art", "Kind", "Tipo"), "Server", say("Größe", "Size", "Tamaño"), "SLA", "Status"], rows, [1.2, 1.4, 0.7, 1.7, 0.7, 0.8, 0.8]),
        ]
        bare = [d.name for d in service.databases if not d.clone and not d.time_machine]
        if bare:
            section.blocks.append(Note(say("Ohne Time Machine, also ohne Sicherung durch NDB: ", "Without a time machine, so without protection by NDB: ", "Sin time machine, sin protección de NDB: ") + ", ".join(bare)))
    return section


def volume_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("volumes", "Nutanix Volumes")
    names = _names(snapshot)
    containers = {s.uuid: s.name for c in snapshot.clusters for s in c.storage_containers}
    vms = {v.uuid: v.name for v in snapshot.vms} | {n.uuid: n.name for k in snapshot.kubernetes_clusters for n in k.nodes}
    section.blocks += pictures(
        services.volumes(snapshot, language=options.language, accent=options.accent_color),
        say("Links der Speicher, rechts die Nutzer. Volumes aus Kubernetes sind zusammengefasst.",
            "Storage on the left, users on the right. Volumes from Kubernetes are combined.",
            "A la izquierda el almacenamiento, a la derecha los usuarios."))
    rows = []
    for cluster_uuid in sorted({v.cluster_uuid for v in snapshot.volume_groups}, key=lambda u: names.get(u or "", "")):
        single, bundles = facts.volume_users(snapshot, cluster_uuid)
        cluster = names.get(cluster_uuid or "", "–")
        rows += [
            [v.name, cluster, facts.size(v.size_bytes) if v.size_bytes else "–", str(v.disk_count if v.disk_count is not None else "–"),
             join_or_dash([containers.get(u, u) for u in v.storage_container_uuids]), join_or_dash([*(vms.get(u, u) for u in v.vm_uuids), *v.clients])]
            for v in sorted(single, key=lambda v: v.name.casefold())
        ]
        # A Kubernetes cluster easily has hundreds. The Excel file lists them one by one.
        for owner, found in sorted(bundles.items()):
            places = dict.fromkeys(containers.get(u, u) for v in found for u in v.storage_container_uuids)
            rows.append([say("{0} Volumes aus Kubernetes", "{0} volumes from Kubernetes", "{0} volúmenes de Kubernetes").format(len(found)), cluster,
                         facts.size(sum(v.size_bytes or 0 for v in found)), str(sum(v.disk_count or 0 for v in found)), join_or_dash(list(places)), owner])
    section.blocks.append(Table(
        ["Volume Group", "Cluster", say("Größe", "Size", "Tamaño"), "Disks", "Container", say("Genutzt von", "Used by", "Usado por")],
        rows, [1.6, 1, 0.7, 0.5, 1, 1.9],
    ))
    return section


def object_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("objects", "Nutanix Objects")
    section.blocks += pictures(
        services.objects(snapshot, language=options.language, accent=options.accent_color),
        say("Der Füllstand vergleicht die Buckets mit dem größten Bucket.", "The fill level compares the buckets with the largest bucket.", "El nivel compara cada bucket con el mayor."))

    def yes(value):
        return "–" if value is None else say("ja", "yes", "sí") if value else say("nein", "no", "no")

    for store in snapshot.object_stores:
        section.blocks.append(Heading(store.name))
        if store.message:
            section.blocks.append(Note(store.message))
        if store.public_ips:
            section.blocks.append(Paragraph(say("Adressen: ", "Addresses: ", "Direcciones: ") + ", ".join(store.public_ips)))
        section.blocks.append(Table(
            ["Bucket", say("Belegt", "Used", "Usado"), say("Objekte", "Objects", "Objetos"), say("Versionen", "Versions", "Versiones"), say("Löschschutz", "Delete protection", "Protección"), say("Kopie", "Copy", "Copia"), say("Ausgelagert", "Tiered", "Externalizado")],
            [[b.name, facts.size(b.used_bytes) if b.used_bytes is not None else "–", _number(b.objects, options.language),
              {"ENABLED": yes(True), "SUSPENDED": say("angehalten", "suspended", "pausado")}.get(b.versioning or "", "–" if b.versioning is None else yes(False)),
              (say("{0} Tage", "{0} days", "{0} días").format(b.lock_days) if b.lock_days else yes(True)) if b.object_lock else yes(b.object_lock), yes(b.replicated),
              facts.size(b.tiered_bytes) if b.tiered_bytes else "–"] for b in sorted(store.buckets, key=lambda b: b.name.casefold())],
            [1.7, 0.8, 1, 0.9, 1, 0.7, 0.9],
        ))
    return section


# Security and health ------------------------------------------------------------------


def security_section(snapshot, options) -> Section:
    def say(de, en, es):
        return translate(options.language, de, en, es)

    section = Section("sicherheit", "Sicherheit und Härtung")
    inventory, names = snapshot.security, _names(snapshot)
    if not inventory:
        return section
    section.blocks += pictures(
        services.security(snapshot, language=options.language, accent=options.accent_color),
        say("Rot verlangt Handeln, Gelb eine Prüfung. Grau heißt: Das Prism Central hat nichts gemeldet.",
            "Red needs action, yellow a review. Grey means that Prism Central reported nothing.",
            "Rojo exige actuar, amarillo revisar. Gris: sin datos."))
    if inventory.stigs:
        rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        words = {"CRITICAL": say("kritisch", "critical", "crítica"), "HIGH": say("hoch", "high", "alta"), "MEDIUM": say("mittel", "medium", "media"), "LOW": say("niedrig", "low", "baja")}
        section.blocks += [
            Heading(say("Offene STIG-Regeln", "Open STIG rules", "Reglas STIG abiertas")),
            Paragraph(say(
                "STIG ist ein Härtungskatalog des US-Verteidigungsministeriums. Nutanix prüft die Cluster selbst dagegen.",
                "STIG is a hardening catalog of the US Department of Defense. Nutanix checks the clusters against it.",
                "STIG es un catálogo de endurecimiento del Departamento de Defensa de EE. UU.")),
            Table(
                [say("Regel", "Rule", "Regla"), say("Schwere", "Severity", "Gravedad"), say("Befund", "Finding", "Hallazgo"), "Cluster", say("Behebung", "Fix", "Solución")],
                [[s.rule_id, words.get(s.severity.upper(), s.severity), s.title, join_or_dash([names.get(u, u) for u in s.cluster_uuids]), s.fix or "–"]
                 for s in sorted(inventory.stigs, key=lambda s: (rank.get(s.severity.upper(), 9), s.rule_id))],
                [0.9, 0.7, 1.6, 1.2, 2],
            ),
        ]
    if snapshot.certificates:
        section.blocks += [
            Heading(say("Zertifikate", "Certificates", "Certificados")),
            Table(
                [say("Name", "Name", "Nombre"), "Cluster", say("Aussteller", "Issuer", "Emisor"), say("Schlüssel", "Key", "Clave"), say("Gültig bis", "Valid until", "Válido hasta")],
                [[x.subject or "–", names.get(x.cluster_uuid or "", "–"), x.issuer or "–", x.key or "–", x.valid_until.isoformat() if x.valid_until else "–"]
                 for x in sorted(snapshot.certificates, key=lambda x: (x.valid_until is None, x.valid_until))],
                [1.7, 1.1, 1.5, 0.8, 0.9],
            ),
        ]
    accounts = [(c, p) for c in inventory.clusters for p in c.passwords]
    if accounts:
        state = {"DEFAULT": say("Werkseinstellung", "factory default", "de fábrica"), "SECURE": say("geändert", "changed", "cambiada"), "NOPASSWD": say("kein Kennwort", "no password", "sin contraseña"), "MULTIPLE_ISSUES": say("mehrere Befunde", "several findings", "varios hallazgos")}
        section.blocks += [
            Heading(say("Kennwörter der Systemkonten", "Passwords of the system accounts", "Contraseñas de las cuentas del sistema")),
            Paragraph(say("Gelesen wird nur der Zustand, nie das Kennwort.", "Only the state is read, never the password.", "Solo se lee el estado, nunca la contraseña.")),
            Table(
                ["Cluster", say("Konto", "Account", "Cuenta"), "System", say("Zustand", "State", "Estado"), say("Läuft ab", "Expires", "Vence")],
                [[names.get(c.cluster_uuid, c.name or "–"), p.username, p.system or "–", state.get(p.status, p.status or "–"), p.expires_at.date().isoformat() if p.expires_at else "–"] for c, p in accounts],
                [1.3, 1, 0.7, 1.2, 0.9],
            ),
        ]
    rows = [
        [names.get(c.cluster_uuid, c.name or "–"), join_or_dash(c.ssh_keys),
         join_or_dash([f"{s.address}:{s.port}" if s.port else s.address for s in c.syslog_servers]), c.key_backup_at.date().isoformat() if c.key_backup_at else "–"]
        for c in inventory.clusters
    ]
    section.blocks += [
        Heading(say("Zugänge und Protokolle", "Access and logs", "Accesos y registros")),
        Table(["Cluster", say("Hinterlegte SSH-Schlüssel", "Stored SSH keys", "Claves SSH"), "Syslog", say("Schlüssel gesichert am", "Keys backed up on", "Copia de claves")], rows, [1.2, 1.6, 1.4, 1.1]),
    ]
    for label, found in ((say("Schlüsselserver: ", "Key servers: ", "Servidores de claves: "), inventory.key_servers), (say("Freigabe durch eine zweite Person: ", "Approval by a second person: ", "Aprobación por otra persona: "), inventory.approval_policies)):
        if found:
            section.blocks.append(Paragraph(label + ", ".join(found)))
    return section


def health_blocks(snapshot, options) -> list:
    """Open alerts, switched-off checks and the score, in front of the alert settings."""
    def say(de, en, es):
        return translate(options.language, de, en, es)

    names = _names(snapshot)
    blocks = pictures(
        services.alerts(snapshot, language=options.language, accent=options.accent_color),
        say("Der Zeiger zeigt das Ergebnis der Nutanix-eigenen Prüfungen (NCC).", "The needle shows the result of Nutanix's own checks (NCC).", "La aguja muestra el resultado de las comprobaciones NCC."))
    waiting = facts.open_alerts(snapshot)
    if waiting:
        rank = {"critical": 0, "warning": 1, "info": 2}
        words = {"critical": say("kritisch", "critical", "crítica"), "warning": say("Warnung", "warning", "aviso"), "info": "Info"}
        ordered = sorted(waiting, key=lambda e: (rank[services._severity(e)], e.created_at.timestamp() if e.created_at else 0))
        blocks += [
            Heading(say("Offene Alarme", "Open alerts", "Alertas abiertas")),
            Table(
                [say("Schwere", "Severity", "Gravedad"), say("Alarm", "Alert", "Alerta"), "Cluster", say("Seit", "Since", "Desde"), say("Ursache und Lösung", "Cause and solution", "Causa y solución")],
                [[words[services._severity(e)], "\n".join(filter(None, [e.title or e.message, e.entity])), names.get(e.cluster_uuid or "", "Prism Central"),
                  e.created_at.strftime("%d.%m.%Y") if e.created_at else "–", "\n".join(filter(None, [e.cause, e.solution, ", ".join(e.kb_articles)])) or "–"] for e in ordered[:60]],
                [0.7, 1.7, 1, 0.8, 2.3],
            ),
        ]
        if len(ordered) > 60:
            blocks.append(Note(say("Gezeigt sind die 60 wichtigsten von {0} offenen Alarmen.", "Shown are the 60 most important of {0} open alerts.", "Se muestran las 60 más importantes de {0} alertas.").format(len(ordered))))
    health = snapshot.health
    if health and health.checks_disabled:
        blocks += [
            Heading(say("Abgeschaltete Prüfungen", "Checks switched off", "Comprobaciones desactivadas")),
            Paragraph(say("Diese Prüfungen melden nichts, auch wenn etwas nicht stimmt.", "These checks report nothing, even if something is wrong.", "Estas comprobaciones no avisan aunque algo falle.")),
            Table([say("Prüfung", "Check", "Comprobación"), "Cluster"], [[x.title, join_or_dash(x.clusters)] for x in health.checks_disabled], [2, 2]),
        ]
    return blocks


def build(snapshot, options) -> list[Section]:
    sections = [decision_section(snapshot, options), security_section(snapshot, options)]
    for data, build_one in ((snapshot.kubernetes_clusters, kubernetes_section), (snapshot.database_services, database_section),
                            (snapshot.volume_groups, volume_section), (snapshot.object_stores, object_section)):
        if data:
            sections.append(build_one(snapshot, options))
    return [s for s in sections if s.blocks]
