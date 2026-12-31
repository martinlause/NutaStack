"use strict";
// Chat-Oberfläche für NutaLLM. Kein Framework, keine externen Ressourcen. Alle Adressen sind relativ,
// damit die App unter /nutallm/ (Cluster) und unter / (lokal) gleich funktioniert.

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};

// Mehrsprachigkeit (Kit nutastack-i18n.js): T() uebersetzt in JS erzeugte Texte, die nicht ueber das DOM laufen
// (Exporte). TP() fuer PDF: die selbst gebaute PDF-Schrift (WinAnsi) kann keine CJK-Zeichen -> dort Englisch statt Chinesisch.
const T = (s) => (window.NutaStackI18n ? NutaStackI18n.t(s) : s);
const TP = (s) => (window.NutaStackI18n ? NutaStackI18n.tIn(NutaStackI18n.lang() === "zh" ? "en" : NutaStackI18n.lang(), s) : s);
const LOC = () => (window.NutaStackI18n ? NutaStackI18n.locale() : "de-DE");

let convId = null;
let lastRenderedUserPrompt = "";
let ME = null; // Antwort von /api/me (Benutzer, Modell, Info-Kachel)
let CLUSTERS = [];
let CLUSTER_PROFILES = [];
let clusterId = null; // gewählter Cluster (null = Standard)
try { clusterId = localStorage.getItem("nutallm_cluster") || null; } catch (e) { /* ohne Speicher: Standard */ }
let controller = null; // AbortController des laufenden Streams
let suggestionIndex = 0;

const COMPLETIONS = [
  { tool: "cluster_overview", text: "Cluster-Übersicht anzeigen", hint: "Cluster" },
  { tool: "ops_health_check", text: "Health-Check für den Cluster ausführen", hint: "Betriebscheck" },
  { tool: "alert_triage", text: "Alerts gruppieren und priorisieren", hint: "Alert-Triage" },
  { tool: "cluster_compare", text: "Cluster vergleichen", hint: "Clustervergleich" },
  { tool: "vm_list", text: "VMs auflisten", hint: "VMs" },
  { tool: "vm_get", text: "VM-Details anzeigen", hint: "VM-Details" },
  { tool: "vm_snapshots_list", text: "VM-Snapshots anzeigen", hint: "Snapshots" },
  { tool: "alerts_list", text: "offene Alerts anzeigen", hint: "Alerts" },
  { tool: "alert_triage", text: "Alerts gruppieren und priorisieren", hint: "Alert-Triage" },
  { tool: "ops_health_check", text: "Health-Check für den Cluster ausführen", hint: "Betriebscheck" },
  { tool: "cluster_compare", text: "Cluster vergleichen", hint: "Clustervergleich" },
  { tool: "tasks_list", text: "laufende Tasks anzeigen", hint: "Tasks" },
  { tool: "flow_policies_list", text: "Flow-Policies anzeigen", hint: "Flow Security" },
  { tool: "flow_policies_list", text: "Flow-Regeln und gesicherte Gruppen anzeigen", hint: "Flow Security" },
  { tool: "storage_containers_list", text: "Storage Container anzeigen", hint: "Storage" },
  { tool: "storage_containers_list", text: "Storage Container nach IOPS und Latenz auswerten", hint: "Storage-Statistik" },
  { tool: "storage_containers_list", text: "Storage-Belegung und freien Speicher anzeigen", hint: "Storage-Statistik" },
  { tool: "subnets_list", text: "Subnetze und VLANs anzeigen", hint: "Netzwerk" },
  { tool: "images_list", text: "Images im Image Store anzeigen", hint: "Images" },
  { tool: "nutadoc_inventory", text: "Authentifizierung und Verzeichnisdienste anzeigen", hint: "Nutadoc · Auth" },
  { tool: "nutadoc_inventory", text: "Alert-Konfiguration anzeigen", hint: "Nutadoc · Alerts" },
  { tool: "nutadoc_inventory", text: "Lizenzen anzeigen", hint: "Nutadoc · Lizenzen" },
  { tool: "nutadoc_inventory", text: "Disk-Inventar anzeigen", hint: "Nutadoc · Hardware" },
  { tool: "nutadoc_inventory", text: "Software- und Lifecycle-Inventar anzeigen", hint: "Nutadoc · Lifecycle" },
  { tool: "nutadoc_inventory", text: "Netzwerk-Topologie anzeigen", hint: "Nutadoc · Netzwerk" },
  { tool: "nutadoc_inventory", text: "Flow-Policies, Kategorien und Service-Gruppen anzeigen", hint: "Nutadoc · Governance" },
  { tool: "nutadoc_inventory", text: "Nutanix Files Server und Shares anzeigen", hint: "Nutadoc · Files" },
  { tool: "nutadoc_inventory", text: "Host-Hardware anzeigen", hint: "Nutadoc · Hardware" },
  { tool: "nutadoc_inventory", text: "SNMP- und SMTP-Konfiguration anzeigen", hint: "Nutadoc · Benachrichtigungen" },
  { tool: "nutadoc_inventory", text: "Prism Central Backup-Ziele anzeigen", hint: "Nutadoc · Backup" },
  { tool: "pe_users_list", text: "Lokale Prism-Element-Konten anzeigen", hint: "Nutzer & Rollen · read-only" },
  { tool: "vcenter_overview", text: "VMware-vCenter-Überblick anzeigen", hint: "VMware · vCenter" },
  { tool: "vcenter_vm_list", text: "VMware-VMs auflisten", hint: "VMware · VMs" },
  { tool: "vcenter_hosts_list", text: "ESXi-Hosts im vCenter auflisten", hint: "VMware · Hosts" },
  { tool: "vcenter_datastores_list", text: "vCenter-Datastores mit Belegung anzeigen", hint: "VMware · Storage" },
  { tool: "vcenter_networks_list", text: "vCenter-Netzwerke und Portgruppen anzeigen", hint: "VMware · Netzwerke" },
  { tool: "vcenter_vm_power", text: "VMware-VM ein- oder ausschalten", hint: "VMware · Freigabe nötig" },
  { tool: "vcenter_vm_resize", text: "CPU und RAM einer VMware-VM ändern", hint: "VMware · Freigabe nötig" },
  { tool: "export_csv", text: "CSV exportieren", hint: "Export · CSV" },
  { tool: "export_markdown", text: "Markdown exportieren", hint: "Export · Markdown" },
  { tool: "export_pdf", text: "PDF exportieren", hint: "Export · PDF" },
  { tool: "export_csv", text: "ich will das exportieren", hint: "CSV · Markdown · PDF" },
  { tool: "export_csv", text: "Ergebnisse exportieren", hint: "CSV · Markdown · PDF" },
];

function availableCompletions() {
  const tools = ME?.tools || [];
  const before = $("input").value.slice(0, $("input").selectionStart);
  const match = before.match(/(?:^|\s)([^\s]*)$/);
  const prefix = match?.[1] || "";
  if (prefix.length < 2) return { prefix, candidates: [], replaceLength: prefix.length };
  const normalized = prefix.toLocaleLowerCase("de");
  let replaceLength = prefix.length;
  let candidates = COMPLETIONS.filter((item) => {
    const first = item.text.split(/\s+/)[0].toLocaleLowerCase("de");
    return tools.includes(item.tool) && first.startsWith(normalized) && item.text.toLocaleLowerCase("de") !== normalized;
  });
  if (!candidates.length) {
    const phrase = before.match(/(?:^|\s)(zeige|zeig|liste|list|show|prüfe|pruefe|check)\s+([^\n]*)$/i);
    if (phrase) {
      const typed = phrase[2];
      replaceLength = typed.length;
      const needle = typed.toLocaleLowerCase("de");
      candidates = COMPLETIONS.filter((item) => {
        const matchAt = item.text.toLocaleLowerCase("de").indexOf(needle);
        return tools.includes(item.tool) && matchAt >= 0 && matchAt < 18;
      });
    }
  }
  if (!candidates.length && /^(ex|exp|expo|export|ich|möchte|moechte|will)$/i.test(prefix)) {
    candidates = COMPLETIONS.filter((item) => item.tool.startsWith("export_"));
    replaceLength = prefix.length;
  }
  return { prefix, candidates: candidates.slice(0, 5), replaceLength };
}

function renderSuggestions() {
  const box = $("suggestions");
  const { candidates, replaceLength } = availableCompletions();
  box.replaceChildren();
  suggestionIndex = Math.min(suggestionIndex, Math.max(0, candidates.length - 1));
  candidates.forEach((item, index) => {
    const option = el("button", "suggestion");
    option.type = "button";
    option.setAttribute("role", "option");
    option.setAttribute("aria-selected", index === suggestionIndex ? "true" : "false");
    option.append(el("span", "", item.text), el("small", "", item.hint));
    option.addEventListener("mousedown", (event) => event.preventDefault());
    option.addEventListener("click", () => acceptSuggestion(item.text, replaceLength));
    box.appendChild(option);
  });
  box.hidden = candidates.length === 0;
  $("input").setAttribute("aria-expanded", String(candidates.length > 0));
  return candidates;
}

function acceptSuggestion(text, replaceLength = availableCompletions().replaceLength) {
  const input = $("input");
  const start = input.selectionStart - replaceLength;
  const end = input.selectionEnd;
  const next = input.value.slice(0, start) + text + input.value.slice(end);
  input.value = next;
  const cursor = start + text.length;
  input.setSelectionRange(cursor, cursor);
  input.focus();
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight, 180) + "px";
  renderSuggestions();
}

function telemetryContext() {
  const select = $("clusterSel");
  return select?.selectedOptions?.[0]?.textContent?.trim() || "Standard-Cluster";
}

function downloadBlob(name, blob) {
  const url = URL.createObjectURL(blob);
  const link = el("a"); link.href = url; link.download = name; link.hidden = true;
  document.body.appendChild(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function conversationExportRows() {
  return [...document.querySelectorAll("#messages .msg, #messages details.tool")].map((node) => ({
    roleKey: node.classList.contains("user") ? "Du" : node.classList.contains("assistant") ? "NutaLLM" : "Werkzeug",
    role: node.classList.contains("user") ? T("Du") : node.classList.contains("assistant") ? "NutaLLM" : T("Werkzeug"),
    text: node.matches("details.tool")
      ? [node.querySelector("summary")?.textContent, node.querySelector("pre")?.textContent].filter(Boolean).join("\n").trim()
      : (node.querySelector(".body")?.innerText || node.innerText || "").trim(),
  })).filter((row) => row.text);
}

function currentSourceContext() {
  const cluster = telemetryContext();
  return { cluster, exportedAt: new Date().toLocaleString(LOC()) };
}

function sourceFootnote(tr = T) {
  const { cluster, exportedAt } = currentSourceContext();
  return `\n\n` + tr(`Datenquellen: Live-Abfragen stammen aus Prism Central, Prism Element oder dem ausgewählten VMware vCenter; Wissensartikel aus NutaVault. Verbindung: ${cluster}. Exportiert: ${exportedAt}.`);
}

function parseSubnetRows(text) {
  return text.split(/\r?\n/).flatMap((line) => {
    const match = line.match(/^\s*-\s*(.*?)\s*\|\s*VLAN\s+([^|]+?)\s*\|\s*(.*?)\s*$/i);
    return match ? [{ name: match[1].trim(), vlan: match[2].trim(), ipam: match[3].trim() }] : [];
  });
}

function subnetExportRows() {
  return [...document.querySelectorAll("#messages details.tool")]
    .filter((node) => /subnets_list/.test(node.querySelector("summary")?.textContent || ""))
    .flatMap((node) => parseSubnetRows(node.querySelector("pre")?.textContent || ""));
}

function parseVmInventoryRows(text, toolName) {
  return text.split(/\r?\n/).flatMap((line) => {
    let match;
    if (toolName === "vcenter_vm_list") {
      match = line.match(/^\s*-\s*(.*?)\s*\|\s*(POWERED_ON|POWERED_OFF|SUSPENDED|\?)\s*\|\s*(\d+|\?)\s*vCPU\s*\|\s*(\d+(?:\.\d+)?|\?)\s*GiB\s*\|\s*VM-ID\s*(\S+)\s*$/i);
      return match ? [{ name: match[1].trim(), state: match[2], cpu: match[3], memory: match[4], vmId: match[5] }] : [];
    }
    if (toolName === "vm_list") {
      match = line.match(/^\s*-\s*(.*?)\s*\|\s*(POWERED_ON|POWERED_OFF|SUSPENDED|\?)\s*\|\s*Host\s+(.*?)\s*\|\s*(\d+|\?)\s*vCPU,\s*(.*?)\s*\|\s*IP\s+(.*?)(?:\s*\|\s*(GPU))?\s*$/i);
      return match ? [{ name: match[1].trim(), state: match[2], host: match[3], cpu: match[4], memory: match[5], ip: match[6], gpu: Boolean(match[7]) }] : [];
    }
    return [];
  });
}

function vmInventoryExportRows() {
  return [...document.querySelectorAll("#messages details.tool")].flatMap((node) => {
    const name = node.dataset.toolName || "";
    if (name !== "vm_list" && name !== "vcenter_vm_list") return [];
    return parseVmInventoryRows(node.querySelector("pre")?.textContent || "", name).map((row) => ({ ...row, tool: name }));
  });
}

function exportVmInventory(format, rows) {
  const date = new Date().toISOString().slice(0, 10);
  const vcenter = rows[0]?.tool === "vcenter_vm_list";
  const headers = vcenter ? ["VM Name", "Power State", "vCPU", "RAM", "VM ID"] : ["VM Name", "Power State", "Host", "vCPU", "RAM", "IP", "GPU"];
  const values = (vm) => vcenter
    ? [vm.name, vm.state, vm.cpu, vm.memory + (vm.memory === "?" ? "" : " GiB"), vm.vmId]
    : [vm.name, vm.state, vm.host, vm.cpu, vm.memory, vm.ip, vm.gpu ? T("Ja") : T("Nein")];
  if (format === "csv") {
    const quote = (value) => '"' + String(value ?? "").replace(/"/g, '""') + '"';
    const content = [headers, ...rows.map(values)].map((row) => row.map(quote).join(",")).join("\r\n") + "\r\n";
    downloadBlob(`nutallm-vms-${date}.csv`, new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }));
  } else if (format === "md") {
    const table = [headers, headers.map(() => "---"), ...rows.map(values)].map((row) => "| " + row.join(" | ") + " |").join("\n");
    downloadBlob(`nutallm-vms-${date}.md`, new Blob([table + "\n"], { type: "text/markdown;charset=utf-8" }));
  } else {
    const lines = [TP("VM-Inventar"), "", headers.join(" | "), "-".repeat(Math.min(110, headers.join(" | ").length))];
    rows.forEach((vm) => lines.push(values(vm).join(" | ")));
    downloadBlob(`nutallm-vms-${date}.pdf`, createTextPdf(lines));
  }
  const note = el("div", "notice", `${format.toUpperCase()}-Datei mit ${rows.length} VM-Datensätzen erstellt.`); // DOM-Text: wird vom Kit uebersetzt
  note.dataset.exportNotice = "true"; $("messages").appendChild(note); scrollDown();
}

function exportConversation(format) {
  const vms = vmInventoryExportRows();
  if (vms.length) { exportVmInventory(format, vms); return; }
  const rows = conversationExportRows();
  const subnets = format === "csv" ? subnetExportRows() : [];
  if (!rows.length && !subnets.length) { showBanner("In diesem Gespräch gibt es noch keine exportierbaren Inhalte."); return; }
  const date = new Date().toISOString().slice(0, 10);
  if (format === "csv") {
    const quote = (s) => '"' + String(s).replace(/"/g, '""') + '"';
    const content = (subnets.length
      ? T("Name,VLAN,IPAM") + "\r\n" + subnets.map((row) => [row.name, row.vlan, row.ipam].map(quote).join(",")).join("\r\n") + "\r\n"
      : T("Rolle,Inhalt") + "\r\n" + rows.map((row) => quote(row.role) + "," + quote(row.text)).join("\r\n") + "\r\n")
      + quote(sourceFootnote().trim()) + "\r\n";
    downloadBlob(`nutallm-export-${date}.csv`, new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }));
  } else if (format === "md") {
    const content = `${T("# NutaLLM-Gespräch")}\n\n${T("**Exportiert:**")} ${new Date().toLocaleString(LOC())}\n\n` +
      rows.map((row) => `## ${row.role}\n\n${row.text}`).join("\n\n---\n\n") + sourceFootnote() + "\n";
    downloadBlob(`nutallm-export-${date}.md`, new Blob([content], { type: "text/markdown;charset=utf-8" }));
  } else {
    const lines = [TP("NutaLLM-Gespraech"), TP("Exportiert:") + " " + new Date().toLocaleString(LOC()), ""];
    rows.forEach((row) => lines.push(TP(row.roleKey) + ":", ...row.text.split(/\r?\n/), ""));
    lines.push(TP("Datenquellen und Export"), ...sourceFootnote(TP).trim().split(/\r?\n/), "");
    downloadBlob(`nutallm-export-${date}.pdf`, createTextPdf(lines));
  }
  const label = format === "md" ? "Markdown" : format.toUpperCase();
  const note = el("div", "notice", subnets.length && format === "csv"
    ? `CSV-Datei mit ${subnets.length} VLAN-/Subnetz-Zeilen erstellt.`
    : `${label}-Datei mit ${rows.length} Gesprächsbeiträgen erstellt.`);
  note.dataset.exportNotice = "true"; $("messages").appendChild(note); scrollDown();
}

function createTextPdf(lines) {
  const cp1252 = (char) => {
    const code = char.codePointAt(0);
    if (code <= 0x7e || (code >= 0xa0 && code <= 0xff)) return code;
    const special = { 0x20ac: 0x80, 0x201a: 0x82, 0x192: 0x83, 0x201e: 0x84, 0x2026: 0x85, 0x2020: 0x86,
      0x2021: 0x87, 0x2c6: 0x88, 0x2030: 0x89, 0x160: 0x8a, 0x2039: 0x8b, 0x152: 0x8c, 0x17d: 0x8e,
      0x2018: 0x91, 0x2019: 0x92, 0x201c: 0x93, 0x201d: 0x94, 0x2022: 0x95, 0x2013: 0x96,
      0x2014: 0x97, 0x2dc: 0x98, 0x2122: 0x99, 0x161: 0x9a, 0x203a: 0x9b, 0x153: 0x9c,
      0x17e: 0x9e, 0x178: 0x9f };
    return special[code] || 0x3f;
  };
  const ascii = (text) => Uint8Array.from([...text].map((c) => c.charCodeAt(0) & 255));
  const concat = (arrays) => {
    const out = new Uint8Array(arrays.reduce((sum, part) => sum + part.length, 0));
    let offset = 0; arrays.forEach((part) => { out.set(part, offset); offset += part.length; }); return out;
  };
  const wrap = (text) => {
    const result = [];
    (text || " ").split(/\s+/).forEach((word) => {
      if (!word) return;
      if (!result.length || (result[result.length - 1] + " " + word).length > 100) result.push(word);
      else result[result.length - 1] += " " + word;
    });
    return result.length ? result : [""];
  };
  const pageLines = lines.flatMap(wrap);
  const pages = [];
  for (let i = 0; i < pageLines.length; i += 48) pages.push(pageLines.slice(i, i + 48));
  const pageCount = Math.max(1, pages.length), fontId = 3 + pageCount * 2, objects = [];
  objects[1] = ascii("<< /Type /Catalog /Pages 2 0 R >>");
  objects[2] = ascii(`<< /Type /Pages /Kids [${pages.map((_, i) => `${3 + i} 0 R`).join(" ")}] /Count ${pageCount} >>`);
  pages.forEach((page, i) => {
    const pageId = 3 + i, streamId = 3 + pageCount + i;
    objects[pageId] = ascii(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 ${fontId} 0 R >> >> /Contents ${streamId} 0 R >>`);
    const commands = ["BT", "/F1 9 Tf", "50 750 Td", "12 TL"];
    page.forEach((line) => {
      const escaped = [...line].map(cp1252).map((c) => c === 0x28 || c === 0x29 || c === 0x5c ? "\\" + String.fromCharCode(c) : String.fromCharCode(c)).join("");
      commands.push("(" + escaped + ") Tj", "T*");
    });
    commands.push("ET");
    const stream = ascii(commands.join("\n"));
    objects[streamId] = concat([ascii(`<< /Length ${stream.length} >>\nstream\n`), stream, ascii("\nendstream")]);
  });
  objects[fontId] = ascii("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>");
  const chunks = [ascii("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n")], offsets = [0];
  let length = chunks[0].length;
  for (let id = 1; id < objects.length; id++) {
    offsets[id] = length;
    const object = concat([ascii(`${id} 0 obj\n`), objects[id], ascii("\nendobj\n")]); chunks.push(object); length += object.length;
  }
  const xrefOffset = length;
  let xref = `xref\n0 ${objects.length}\n0000000000 65535 f \n`;
  for (let id = 1; id < objects.length; id++) xref += String(offsets[id]).padStart(10, "0") + " 00000 n \n";
  xref += `trailer\n<< /Size ${objects.length} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF`;
  chunks.push(ascii(xref));
  return new Blob([concat(chunks)], { type: "application/pdf" });
}

function showExportChoices() {
  const rows = conversationExportRows();
  if (!rows.length) { showBanner("In diesem Gespräch gibt es noch keine exportierbaren Inhalte."); return; }
  const card = el("div", "export-choices");
  card.dataset.exportChoices = "true";
  card.appendChild(el("strong", "", "Welches Format möchtest du exportieren?"));
  const choices = el("div", "export-buttons");
  [["csv", "CSV"], ["md", "Markdown"], ["pdf", "PDF"]].forEach(([format, label]) => {
    const button = el("button", "btn secondary small", label); button.type = "button";
    button.addEventListener("click", () => exportConversation(format)); choices.appendChild(button);
  });
  card.appendChild(choices); $("messages").appendChild(card); scrollDown();
}

function wantsExport(text) {
  return /\b(exportier(?:en|e)?|export|ausgeben)\b/i.test(text);
}

function requestedExportFormat(text) {
  if (/\bcsv\b/i.test(text)) return "csv";
  if (/\b(markdown|md)\b/i.test(text)) return "md";
  if (/\bpdf\b/i.test(text)) return "pdf";
  return null;
}

function showSavedReports() {
  document.querySelector("[data-report-panel]")?.remove();
  const panel = el("section", "report-panel"); panel.dataset.reportPanel = "true";
  panel.appendChild(el("strong", "", "Gespeicherte Betriebsberichte"));
  panel.appendChild(el("p", "", "Berichte aus gespeicherten Live-Abfragen. Neue Berichte speicherst du über „Diesen Bericht speichern“ unter einer Werkzeugantwort."));
  const list = el("div", "report-list", "Lade Berichte …"); panel.appendChild(list);
  $("messages").appendChild(panel);
  api("reports").then((reports) => {
    list.replaceChildren();
    if (!reports.length) { list.appendChild(el("p", "", "Noch keine Berichte gespeichert.")); return; }
    reports.forEach((report) => {
      const row = el("div", "report-row"), details = el("div", "report-details"), controls = el("div", "report-controls");
      details.append(el("strong", "", report.title), el("small", "", `${describeSource(report.tool)} · ${report.cluster || "Standard-Cluster"} · ${new Date(report.created * 1000).toLocaleString(LOC())}`));
      [["CSV", "csv"], ["MD", "md"], ["PDF", "pdf"]].forEach(([label, format]) => {
        const button = el("button", "btn secondary small", label); button.type = "button";
        button.addEventListener("click", () => exportSavedReport(report, format)); controls.appendChild(button);
      });
      row.append(details, controls); list.appendChild(row);
    });
  }).catch((error) => { list.textContent = error.message; });
  scrollDown();
}

function showTrendReports() {
  document.querySelector("[data-trend-panel]")?.remove();
  const panel = el("section", "report-panel"); panel.dataset.trendPanel = "true";
  panel.append(el("strong", "", "Kapazitäts- und Health-Trends"), el("p", "", "Trends entstehen aus manuell gespeicherten Health-Check-Snapshots. Bitte dieselbe Cluster-Auswahl regelmäßig prüfen; der Snapshot enthält Zeitstempel und Rohzusammenfassung."));
  const list = el("div", "trend-list", "Lade Snapshots …"); panel.appendChild(list); $("messages").appendChild(panel);
  api("trends?cluster=" + encodeURIComponent(telemetryContext())).then((items) => {
    list.replaceChildren();
    if (!items.length) { list.appendChild(el("p", "", "Noch keine Trendpunkte. Zuerst Health-Check starten und danach „Datenpunkt für Trend speichern“ anklicken.")); return; }
    const chronological = items.slice().reverse();
    let previous = null;
    chronological.forEach((item) => {
      const row = el("details", "trend-row");
      const values = [...item.content.matchAll(/Belegung[^\n]*?\(([0-9]+(?:[.,][0-9]+)?)%\)/g)].map((match) => Number(match[1].replace(",", ".")));
      let change = "";
      if (previous && previous.values.length === values.length && values.length) {
        const deltas = values.map((value, index) => value - previous.values[index]);
        const average = deltas.reduce((sum, delta) => sum + delta, 0) / deltas.length;
        change = ` · Ø Belegungsänderung ${average >= 0 ? "+" : ""}${average.toFixed(1).replace(".", ",")} Prozentpunkte seit ${new Date(previous.created * 1000).toLocaleDateString(LOC())}`;
      }
      row.append(el("summary", "", `${new Date(item.created * 1000).toLocaleString(LOC())} · ${item.cluster}${change}`), el("pre", "", item.content)); list.appendChild(row);
      previous = { created: item.created, values };
    });
  }).catch((error) => { list.textContent = error.message; }); scrollDown();
}

function showSchedules() {
  openModal("Berichtsvorlagen & Zeitpläne", (body) => {
    body.appendChild(el("p", "note", "Die Vorlagen speichern Abfrage, Cluster und Rhythmus. Diese Einzel-Pod-Version führt sie nicht automatisch im Hintergrund aus; starte die Vorlage manuell. Für echte automatische Zustellung braucht es einen separaten persistenten Scheduler."));
    const form = el("div", "schedule-form"), label = el("input"), prompt = el("input"), cadence = el("select"), add = el("button", "btn", "Vorlage speichern");
    label.placeholder = "Name, z. B. Montag Health-Check"; prompt.placeholder = "Abfrage, z. B. Health-Check für den Cluster";
    [["daily", "Täglich"], ["weekly", "Wöchentlich"], ["monthly", "Monatlich"]].forEach(([value, text]) => { const option = el("option", "", text); option.value = value; cadence.appendChild(option); });
    add.type = "button"; add.addEventListener("click", async () => {
      if (!label.value.trim() || !prompt.value.trim()) return showBanner("Bitte Name und Abfrage angeben.");
      try { await api("schedules", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: label.value, prompt: prompt.value, cadence: cadence.value, cluster: telemetryContext() }) }); label.value = prompt.value = ""; load(); }
      catch (error) { showBanner(error.message); }
    });
    form.append(label, prompt, cadence, add); body.appendChild(form);
    const list = el("div", "schedule-list", "Lade Vorlagen …"); body.appendChild(list);
    async function load() {
      try {
        const rows = await api("schedules"); list.replaceChildren();
        if (!rows.length) { list.appendChild(el("p", "", "Noch keine Berichtsvorlagen.")); return; }
        rows.forEach((item) => {
          const row = el("div", "report-row"), details = el("div", "report-details"), actions = el("div", "report-controls");
          details.append(el("strong", "", item.label), el("small", "", `${item.cadence} · ${item.cluster || "alle/Standard"} · manuell startbar`));
          const run = el("button", "btn secondary small", "Jetzt starten"); run.type = "button"; run.addEventListener("click", () => { $("modal").hidden = true; $("input").value = item.prompt; send(); });
          const del = el("button", "btn secondary small", "Löschen"); del.type = "button"; del.addEventListener("click", async () => { await api("schedules/" + item.id, { method: "DELETE" }); load(); });
          actions.append(run, del); row.append(details, actions); list.appendChild(row);
        });
      } catch (error) { list.textContent = error.message; }
    }
    load();
  });
}

function exportSavedReport(report, format) {
  const date = new Date(report.created * 1000).toISOString().slice(0, 10);
  const meta = `${describeSource(report.tool)} · ${report.cluster || T("Standard-Cluster")} · ${new Date(report.created * 1000).toLocaleString(LOC())}`;
  if (format === "csv") {
    const quote = (value) => '"' + String(value ?? "").replace(/"/g, '""') + '"';
    const content = T("Titel,Quelle,Cluster,Erstellt,Inhalt") + "\r\n" + [report.title, report.tool, report.cluster || "", meta, report.content].map(quote).join(",") + "\r\n";
    downloadBlob(`nutallm-bericht-${date}.csv`, new Blob(["\ufeff", content], { type: "text/csv;charset=utf-8" }));
  } else if (format === "md") {
    downloadBlob(`nutallm-bericht-${date}.md`, new Blob([`# ${report.title}\n\n${T("Quelle:")} ${meta}\n\n${report.content}\n`], { type: "text/markdown;charset=utf-8" }));
  } else {
    downloadBlob(`nutallm-bericht-${date}.pdf`, createTextPdf([report.title, meta, "", ...report.content.split(/\r?\n/)]));
  }
}

function wantsReport(text) {
  return /\b(berichte?|reports?|regelmäßig|regelmaessig)\b/i.test(text) && !wantsExport(text);
}

// ---- Markdown (klein, sicher): erst alles escapen, dann nur bekannte Muster ersetzen -------------------
function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function renderMarkdown(src) {
  const blocks = [];
  let text = escapeHtml(src.replace(/\u0000/g, "")).replace(/```[^\n]*\n([\s\S]*?)```/g, (_, code) => {
    blocks.push("<pre><code>" + code.replace(/\n$/, "") + "</code></pre>");
    return "\u0000" + (blocks.length - 1) + "\u0000";
  });
  // offener (noch nicht geschlossener) Codeblock während des Streamings
  text = text.replace(/```[^\n]*\n([\s\S]*)$/, (_, code) => {
    blocks.push("<pre><code>" + code + "</code></pre>");
    return "\u0000" + (blocks.length - 1) + "\u0000";
  });
  const inline = (t) =>
    t
      .replace(/\[([^\]\n]+)\]\((\/nutavault\/kb\/\d{3,6})\)/g, '<a class="source-link" href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>");
  const out = [];
  let list = null; // "ul" | "ol"
  const closeList = () => {
    if (list) { out.push("</" + list + ">"); list = null; }
  };
  for (const line of text.split("\n")) {
    let m;
    if ((m = line.match(/^\u0000(\d+)\u0000$/))) { closeList(); out.push(blocks[+m[1]]); continue; }
    if ((m = line.match(/^\s*[-*]\s+(.*)$/))) {
      if (list !== "ul") { closeList(); out.push("<ul>"); list = "ul"; }
      out.push("<li>" + inline(m[1]) + "</li>"); continue;
    }
    if ((m = line.match(/^\s*\d+[.)]\s+(.*)$/))) {
      if (list !== "ol") { closeList(); out.push("<ol>"); list = "ol"; }
      out.push("<li>" + inline(m[1]) + "</li>"); continue;
    }
    closeList();
    if ((m = line.match(/^#{1,4}\s+(.*)$/))) { out.push("<h4>" + inline(m[1]) + "</h4>"); continue; }
    if (line.trim() === "") { out.push(""); continue; }
    out.push("<p>" + inline(line) + "</p>");
  }
  closeList();
  return out.join("\n");
}

// ---- Anzeige ----------------------------------------------------------------------------------------
function scrollDown() {
  const m = $("messages");
  m.scrollTop = m.scrollHeight;
}

function clearEmpty() {
  const e = document.querySelector(".empty");
  if (e) e.remove();
}

function addMessage(role, text, messageId = null) {
  clearEmpty();
  const wrap = el("div", "msg " + role);
  if (messageId) wrap.dataset.messageId = String(messageId);
  if (role === "user") lastRenderedUserPrompt = text;
  if (role === "assistant") wrap.dataset.sourcePrompt = lastRenderedUserPrompt;
  wrap.appendChild(el("div", "who", role === "user" ? "Du" : "NutaLLM"));
  const body = el("div", "body");
  if (role === "user") body.textContent = text;
  else body.innerHTML = renderMarkdown(text);
  wrap.appendChild(body);
  if (role === "assistant" && convId) {
    const controls = el("div", "message-controls");
    [["Gut", 5], ["Nicht hilfreich", 1]].forEach(([label, rating]) => {
      const button = el("button", "feedback-button", label); button.type = "button";
      button.addEventListener("click", () => submitFeedback(button, Number(wrap.dataset.messageId || 0) || null, rating)); controls.appendChild(button);
    });
    const save = el("button", "feedback-button", "★ Als Schnellabfrage speichern"); save.type = "button";
    save.addEventListener("click", () => saveCurrentPrompt(save)); controls.appendChild(save);
    wrap.appendChild(controls);
  }
  $("messages").appendChild(wrap);
  scrollDown();
  return body;
}

function addYesNoChoices(body, question) {
  // Only offer buttons when the assistant ends with a direct yes/no question.
  // Keep the choice beside the question so it is faster than typing a reply.
  if (!/(?:möchtest du|moechtest du|willst du|soll ich|sollen wir|would you like|do you want)\b[^?]*\?\s*$/i.test(question || "")) return;
  const choices = el("span", "yes-no-choices");
  [["Ja", "Ja, bitte."], ["Nein", "Nein, danke."]].forEach(([label, reply]) => {
    const button = el("button", "yes-no-choice", label);
    button.type = "button";
    button.addEventListener("click", () => {
      choices.querySelectorAll("button").forEach((item) => { item.disabled = true; });
      $("input").value = reply;
      send();
    });
    choices.appendChild(button);
  });
  const lastBlock = body.lastElementChild;
  if (lastBlock?.tagName === "P") lastBlock.appendChild(choices);
  else body.appendChild(choices);
}

async function submitFeedback(button, messageId, rating) {
  const note = rating === 1 ? window.prompt("Was war nicht hilfreich? (optional)") || "" : "";
  try {
    await api("feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message_id: messageId, rating, note }) });
    button.closest(".message-controls").querySelectorAll(".feedback-button").forEach((b) => { b.disabled = true; });
    button.textContent = "Danke für dein Feedback";
  } catch (error) { showBanner(error.message); }
}

async function saveCurrentPrompt(button) {
  const prompt = button.closest(".msg.assistant")?.dataset.sourcePrompt?.trim();
  if (!prompt) return;
  try {
    await api("favorites", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label: prompt.slice(0, 60), prompt }) });
    button.textContent = "★ Gespeichert"; await loadFavorites();
  } catch (error) { showBanner(error.message); }
}

function toolSourceHint(name) {
  if (name === "kb_search" || name === "kb_read") return " · NutaVault KB";
  if (name === "cvm_diag" || name === "pe_users_list") return " · Quelle: CVM per SSH";
  if (name.startsWith("vcenter_")) return " · Quelle: VMware vCenter live";
  if (["cluster_overview", "alerts_list", "alert_triage", "ops_health_check", "cluster_compare", "tasks_list", "vm_list", "vm_get", "images_list", "subnets_list", "flow_policies_list", "vm_snapshots_list", "storage_containers_list", "nutadoc_inventory"].includes(name)) return " · Quelle: Prism Central live";
  return "";
}

function renderToolSourceLinks(container, name, output) {
  container.replaceChildren();
  if (name === "kb_search" || name === "kb_read") {
    container.appendChild(el("span", "source-stamp", `Quelle: NutaVault KB · ${new Date().toLocaleString(LOC())}`));
  } else if (name.startsWith("vcenter_")) {
    container.appendChild(el("span", "source-stamp", `Quelle: VMware vCenter live · ${new Date().toLocaleString(LOC())}`));
  } else if (["cluster_overview", "alerts_list", "alert_triage", "ops_health_check", "cluster_compare", "tasks_list", "vm_list", "vm_get", "images_list", "subnets_list", "flow_policies_list", "vm_snapshots_list", "storage_containers_list", "nutadoc_inventory"].includes(name)) {
    container.appendChild(el("span", "source-stamp", `Quelle: Prism Central live · ${new Date().toLocaleString(LOC())}`));
  } else if (name === "cvm_diag" || name === "pe_users_list") {
    const source = name === "pe_users_list" ? "Prism-Element-CVM SSH" : "CVM/PCVM SSH";
    container.appendChild(el("span", "source-stamp", `Quelle: ${source} · ${new Date().toLocaleString(LOC())}`));
  }
  if (name !== "kb_search" && name !== "kb_read") return;
  const ids = [...new Set([...String(output || "").matchAll(/\bKB[- ](\d{3,6})\b/gi)].map((match) => match[1]))];
  if (!ids.length) return;
  container.appendChild(el("span", "", "NutaVault-Artikel: "));
  ids.forEach((id, index) => {
    if (index) container.appendChild(document.createTextNode(" · "));
    const link = el("a", "source-link", "KB-" + id);
    link.href = "/nutavault/kb/" + id; link.target = "_blank"; link.rel = "noopener noreferrer";
    container.appendChild(link);
  });
}

function renderFollowups(container, name, output) {
  container.replaceChildren();
  const actions = {
    ops_health_check: [["Alerts gruppieren", "Gruppiere offene Alerts nach Schwere und betroffener Entität"], ["Cluster vergleichen", "Vergleiche die Cluster"]],
    alert_triage: [["KB dazu suchen", "Suche passende NutaVault KB-Artikel zu diesen Alerts"], ["Health-Check starten", "Führe einen Health-Check für den Cluster aus"]],
    cluster_compare: [["Health-Check starten", "Führe einen Health-Check für den Cluster aus"], ["Bericht speichern", "Speichere den Clustervergleich als Betriebsbericht"]],
    cluster_overview: [["Alerts prüfen", "Welche kritischen Alerts gibt es gerade?"], ["Storage auswerten", "Storage Container nach Belegung, IOPS und Latenz auswerten"]],
    alerts_list: [["Betroffene VMs ansehen", "Zeige Details zu den betroffenen VMs der Alerts"], ["KB dazu suchen", "Suche passende NutaVault KB-Artikel zu diesen Alerts"]],
    vm_list: [["Snapshots prüfen", "Zeige Snapshots der angezeigten VMs"], ["Export auswählen", "Ergebnisse exportieren"]],
    vm_get: [["Snapshots ansehen", "Zeige Snapshots dieser VM"], ["Export auswählen", "Ergebnisse exportieren"]],
    vcenter_vm_list: [["Datastores prüfen", "Zeige die Datastores und ihre Belegung im ausgewählten vCenter"], ["Ergebnisse exportieren", "Ergebnisse exportieren"]],
    vcenter_vm_get: [["ESXi-Hosts anzeigen", "Zeige die ESXi-Hosts im ausgewählten vCenter"], ["Ergebnisse exportieren", "Ergebnisse exportieren"]],
    flow_policies_list: [["Flow-Wissen suchen", "Suche NutaVault Artikel zu den angezeigten Flow Policies"]],
    storage_containers_list: [["Daten exportieren", "Ergebnisse exportieren"], ["Kapazitätsrisiko einschätzen", "Bewerte die Storage-Belegung und nenne die Datenquelle"]],
    kb_search: [["Artikel lesen", "Lies die relevantesten gefundenen NutaVault Artikel"]],
    kb_read: [["Ergebnisse exportieren", "Ergebnisse exportieren"]],
  };
  const available = actions[name] || [];
  if (!available.length || !output || String(output).startsWith("Fehler:")) return;
  container.appendChild(el("span", "followup-label", "Weiter:"));
  available.forEach(([label, prompt]) => {
    const button = el("button", "btn secondary small followup", label);
    button.type = "button";
    button.addEventListener("click", () => { $("input").value = prompt; send(); });
    container.appendChild(button);
  });
}

function describeSource(name) {
  if (["kb_search", "kb_read"].includes(name)) return "NutaVault KB";
  if (name.startsWith("vcenter_")) return "VMware vCenter live";
  if (name === "cvm_diag") return "Live-SSH CVM/PCVM";
  if (name === "pe_users_list") return "Lokale Prism-Element-Konten · read-only";
  if (["cluster_overview", "alerts_list", "alert_triage", "ops_health_check", "cluster_compare", "tasks_list", "vm_list", "vm_get", "images_list", "subnets_list", "flow_policies_list", "vm_snapshots_list", "storage_containers_list"].includes(name)) return "Prism Central live";
  return name || "NutaLLM";
}

function appendReportAction(container, name, output) {
  if (!name || !output || String(output).startsWith("Fehler:")) return;
  const row = el("div", "report-action");
  const button = el("button", "btn secondary small", "Diesen Bericht speichern"); button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true; button.textContent = "Speichere …";
    try {
      await api("reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        title: `${TOOL_LABELS[name] || name} · ${new Date().toLocaleDateString(LOC())}`,
        tool: name, content: String(output).slice(0, 20000), cluster: currentSourceContext().cluster,
      }) });
      button.textContent = "Bericht gespeichert";
      const link = el("button", "btn secondary small", "Berichte öffnen"); link.type = "button"; link.addEventListener("click", showSavedReports); row.appendChild(link);
    } catch (error) { button.disabled = false; button.textContent = error.message || "Speichern fehlgeschlagen"; }
  });
  row.appendChild(button); container.appendChild(row);
}

function addTool(name, args, output) {
  clearEmpty();
  const d = el("details", "tool");
  d.dataset.toolName = name;
  const s = el("summary", "", "Werkzeug: " + name + toolSourceHint(name) + (output === undefined ? " …" : ""));
  d.appendChild(s);
  const pre = el("pre");
  pre.textContent = "Aufruf: " + name + "(" + (args || "") + ")" + (output !== undefined ? "\n\n" + output : "");
  d.appendChild(pre);
  const sources = el("div", "tool-sources");
  d.appendChild(sources);
  if (output !== undefined) renderToolSourceLinks(sources, name, output);
  const followups = el("div", "tool-followups");
  d.appendChild(followups);
  if (output !== undefined) renderFollowups(followups, name, output);
  const reportAction = el("div", "report-action-wrap"); d.appendChild(reportAction);
  if (output !== undefined) appendReportAction(reportAction, name, output);
  $("messages").appendChild(d);
  scrollDown();
  return { d, s, pre, sources, followups, reportAction };
}

// Freigabe-Karte für ändernde Aktionen. Die Vorschau stammt vom Server (nicht vom Modell) und zeigt den genauen Befehl.
const approvals = {};

function addApproval(ev) {
  clearEmpty();
  const card = el("div", "approval");
  const head = el("h4", "", "Freigabe nötig: " + ev.tool);
  if (ev.cluster) head.appendChild(el("span", "cl", "Cluster: " + ev.cluster.name));
  card.appendChild(head);
  if (ev.risk) card.appendChild(el("pre", "approval-risk", ev.risk));
  card.appendChild(el("pre", "", ev.preview));
  card.appendChild(el("p", "approval-guidance", "Bitte Ziel und konkrete Vorschau prüfen. Erst „Freigeben“ führt die Änderung aus; Ablehnen oder Zeitablauf verändert nichts."));
  const status = el("div", "status", "Es wird nichts ausgeführt, bis du entscheidest. Ohne Antwort verfällt die Anfrage nach 10 Minuten.");
  const row = el("div", "row");
  const yes = el("button", "btn primary", "Freigeben");
  const no = el("button", "btn", "Ablehnen");
  yes.type = no.type = "button";
  const send = async (decision) => {
    yes.disabled = no.disabled = true;
    status.textContent = "Entscheidung wird gesendet …";
    try {
      await api("approvals/" + ev.id, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision }) });
    } catch (e) {
      status.textContent = e.message;
    }
  };
  yes.addEventListener("click", () => send("approve"));
  no.addEventListener("click", () => send("deny"));
  row.appendChild(yes);
  row.appendChild(no);
  card.appendChild(row);
  card.appendChild(status);
  $("messages").appendChild(card);
  approvals[ev.id] = { card, status, yes, no };
  scrollDown();
}

function finishApproval(ev) {
  const a = approvals[ev.id];
  if (!a) return;
  a.yes.disabled = a.no.disabled = true;
  a.card.classList.add(ev.decision === "freigegeben" ? "ok" : "no");
  a.status.textContent = "Entscheidung: " + ev.decision;
}

function showBanner(msg) {
  const b = $("banner");
  b.textContent = msg || "";
  b.hidden = !msg;
}

const TOOL_LABELS = {
  cluster_overview: "Cluster-Überblick (Hosts, GPU, Speicher)", alerts_list: "Offene Alerts", tasks_list: "Tasks (laufend/fehlgeschlagen)",
  ops_health_check: "Health-Check (Cluster, Alerts, Tasks, Storage)", alert_triage: "Alert-Triage", cluster_compare: "Clustervergleich",
  ops_health_check: "Health-Check (Cluster, Alerts, Tasks, Storage)", alert_triage: "Alert-Triage", cluster_compare: "Clustervergleich",
  vm_list: "VMs auflisten", vm_get: "VM-Details", images_list: "Images", subnets_list: "Netze",
  cvm_diag: "CVM-Diagnose per SSH (nur lesend, feste Prüfungen)", kb_search: "Nutanix-KB durchsuchen (NutaVault)", kb_read: "KB-Artikel lesen",
  nutadoc_inventory: "Nutadoc-Inventar (Prism Central live, read-only)",
  pe_users_list: "Prism-Element-Konten (CVM/nCLI, read-only)",
  vcenter_overview: "VMware-vCenter-Überblick", vcenter_vm_list: "VMware-VMs", vcenter_vm_get: "VMware-VM-Details",
  vcenter_hosts_list: "ESXi-Hosts", vcenter_datastores_list: "vCenter-Datastores", vcenter_networks_list: "vCenter-Netzwerke",
  vcenter_vm_power: "VMware-VM ein-/ausschalten", vcenter_vm_resize: "CPU/RAM einer VMware-VM ändern",
  file_delete_cvm: "Aufräum-Dateien auf CVMs löschen", task_abort: "Hängenden Task abbrechen", vm_power: "VM ein-/ausschalten", vm_resize: "CPU/RAM einer VM ändern", subnet_create: "Subnetz (VLAN) anlegen", subnets_create_batch: "Viele Subnetze auf einmal anlegen (eine Freigabe)", subnets_delete: "Subnetze löschen (eine Freigabe)", cvm_cleanup_candidates: "CVM: Aufräum-Kandidaten laut KB 1540 (lesend)",
  recovery_plans_list: "Recovery Plans auflisten", rp_netmap_report: "Recovery-Plan-Netzwerkmapping: Abgleich der Subnetze (Quelle ↔ Ziel)", rp_netmap_apply: "Recovery-Plan-Netzwerkmapping schreiben (Freigabe, ggf. fehlende VLANs anlegen)",
};

// Werkzeuge in sinnvoller Reihenfolge (die Reihenfolge von TOOL_LABELS), nicht alphabetisch
function ordered(names) {
  return Object.keys(TOOL_LABELS).filter((n) => names.includes(n));
}

function tile(title, build) {
  const t = el("div", "card tile");
  t.appendChild(el("h3", "", title));
  build(t);
  return t;
}

function listOf(items) {
  const ul = el("ul");
  for (const i of items) ul.appendChild(el("li", "", i));
  return ul;
}

function moreButton(text, fn) {
  const b = el("button", "btn secondary small more", text);
  b.type = "button";
  b.addEventListener("click", fn);
  return b;
}

function showEmpty() {
  const m = $("messages");
  m.textContent = "";
  const home = el("div", "home");
  home.appendChild(el("h2", "", "Wie kann ich helfen?"));
  home.appendChild(el("p", "lead", "Beschreibe ein Problem oder stelle eine Frage zu Nutanix. Ich schaue bei Bedarf selbst im Cluster und in der Wissensdatenbank nach."));
  const tiles = el("div", "tiles");
  const info = ME && ME.info;
  tiles.appendChild(tile("Worauf basiert NutaLLM?", (t) => {
    t.appendChild(el("p", "", info ? info.summary : "Informationen werden geladen …"));
    if (info) {
      t.appendChild(listOf(info.facts.slice(0, 3).map((f) => f[0] + ": " + f[1].split(" – ")[0])));
      t.appendChild(moreButton("Alle Details", showInfo));
    }
  }));
  tiles.appendChild(tile("Was kann ich tun?", (t) => {
    const tools = (ME && ME.info && ME.info.tools) || { reading: [], changing: [] };
    const shown = ordered(tools.reading).map((n) => TOOL_LABELS[n]);
    if (shown.length) t.appendChild(listOf(shown.slice(0, 3)));
    else t.appendChild(el("p", "", "Hier ist gerade keine Verbindung zu Cluster oder Wissensdatenbank eingerichtet – ich kann nur aus meinem allgemeinen Wissen antworten."));
    const changing = ordered(tools.changing).map((n) => TOOL_LABELS[n]);
    const remaining = Math.max(0, shown.length - 3) + changing.length;
    if (remaining) {
      const more = el("details", "available-tools");
      const summary = el("summary");
      summary.append(el("span", "", "Weitere Optionen"), el("span", "", "+" + remaining));
      more.appendChild(summary);
      if (shown.length > 3) more.appendChild(listOf(shown.slice(3)));
      if (changing.length) {
        more.appendChild(el("p", "", "Änderungen nur nach deiner Freigabe:"));
        more.appendChild(listOf(changing));
      }
      t.appendChild(more);
    }
  }));
  tiles.appendChild(tile("Grenzen", (t) => {
    t.appendChild(listOf(info ? info.limits.slice(0, 3) : []));
    if (info) t.appendChild(moreButton("Einschätzung lesen", showInfo));
  }));
  home.appendChild(tiles);
  const row = el("div", "pillrow");
  for (const q of [
    "Was ist der Unterschied zwischen RF2 und RF3?",
    "Welche kritischen Alerts gibt es gerade?",
    "Eine CVM meldet 90 % belegt auf /home. Wie gehe ich vor?",
    "Gibt es hängende oder fehlgeschlagene Tasks?",
  ]) {
    const b = el("button", "pill", q);
    b.type = "button";
    b.addEventListener("click", () => { $("input").value = q; send(); });
    row.appendChild(b);
  }
  home.appendChild(row);
  m.appendChild(home);
}

// ---- Dialoge: Info, Protokoll ----------------------------------------------------------------------
function openModal(title, build) {
  $("modal").dataset.view = "";
  $("modal").dataset.dismissOnOutside = "true";
  $("modalTitle").textContent = title;
  const body = $("modalBody");
  body.textContent = "";
  build(body);
  $("modal").hidden = false;
}

function showInfo() {
  const info = ME && ME.info;
  openModal("Worauf basiert NutaLLM?", (b) => {
    if (!info) { b.appendChild(el("p", "", "Die Informationen sind noch nicht geladen.")); return; }
    b.appendChild(el("p", "", info.summary));
    const table = el("table", "facts");
    for (const [k, v] of info.facts) {
      const tr = el("tr");
      tr.appendChild(el("td", "", k));
      tr.appendChild(el("td", "", v));
      table.appendChild(tr);
    }
    b.appendChild(table);
    b.appendChild(el("h4", "", "Das kann es gut"));
    b.appendChild(listOf(info.strengths));
    b.appendChild(el("h4", "", "Grenzen"));
    b.appendChild(listOf(info.limits));
    b.appendChild(el("h4", "", "Einschätzung"));
    b.appendChild(el("p", "", info.assessment));
    b.appendChild(el("h4", "", "Werkzeuge"));
    const names = (list) => ordered(list).map((n) => TOOL_LABELS[n]);
    b.appendChild(listOf(names(info.tools.reading)));
    if (info.tools.changing.length) {
      b.appendChild(el("p", "", "Ändernd – nur nach deiner ausdrücklichen Freigabe im Chat, jede Aktion wird protokolliert:"));
      b.appendChild(listOf(names(info.tools.changing)));
    }
  });
}

async function showAudit() {
  let rows = [];
  try { rows = await api("audit"); } catch (e) { showBanner(e.message); return; }
  openModal("Protokoll deiner Freigaben", (b) => {
    if (!rows.length) { b.appendChild(el("p", "", "Noch keine ändernden Aktionen angefragt.")); return; }
    const t = el("table", "audit");
    const head = el("tr");
    for (const h of ["Zeit", "Aktion", "Entscheidung", "Ergebnis"]) head.appendChild(el("th", "", h));
    t.appendChild(head);
    for (const r of rows) {
      const tr = el("tr");
      tr.appendChild(el("td", "", new Date(r.ts * 1000).toLocaleString(LOC())));
      tr.appendChild(el("td", "", r.tool + " – " + r.preview.split("\n").slice(0, 2).join(" / ")));
      tr.appendChild(el("td", "", r.decision));
      tr.appendChild(el("td", "", (r.outcome || "").slice(0, 160)));
      t.appendChild(tr);
    }
    b.appendChild(t);
  });
}

// ---- API ----------------------------------------------------------------------------------------------
async function api(path, opts) {
  let r;
  try {
    r = await fetch("api/" + path, opts);
  } catch (e) {
    throw new Error("Keine Verbindung zum Server. Ist die App erreichbar und bist du noch angemeldet?");
  }
  if (r.status === 401) throw new Error("Du bist nicht (mehr) angemeldet. Seite neu laden, dann meldet dich Kommander an.");
  if (!r.ok) {
    let d = "";
    try { d = (await r.json()).detail; } catch (e) { /* kein JSON */ }
    throw new Error(d || "Fehler " + r.status);
  }
  return r.json();
}

async function loadList() {
  const list = await api("conversations");
  const ul = $("convList");
  ul.textContent = "";
  for (const c of list) {
    const li = el("li", c.id === convId ? "active" : "");
    const open = el("button", "t", c.title);
    open.type = "button";
    if (c.id === convId) open.setAttribute("aria-current", "true");
    li.appendChild(open);
    const del = el("button", "del", "×");
    del.title = "Gespräch löschen";
    del.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      if (!confirm("Dieses Gespräch löschen?")) return;
      await api("conversations/" + c.id, { method: "DELETE" });
      if (c.id === convId) newChat();
      loadList();
    });
    li.appendChild(del);
    li.addEventListener("click", () => openConversation(c.id));
    ul.appendChild(li);
  }
}

async function openConversation(id) {
  showBanner("");
  const data = await api("conversations/" + id);
  convId = id;
  $("messages").textContent = "";
  const calls = {};
  for (const m of data.messages) {
    if (m.role === "user") addMessage("user", m.content, m.id);
    else if (m.role === "assistant") {
      if (m.content) addMessage("assistant", m.content, m.id);
      for (const tc of m.tool_calls || []) calls[tc.id] = tc.function;
    } else if (m.role === "tool") {
      const f = calls[m.tool_call_id] || { name: m.name, arguments: "" };
      addTool(f.name, f.arguments, m.content);
    }
  }
  if (!data.messages.length) showEmpty();
  loadList();
  $("side").classList.remove("open");
  scrollDown();
}

function newChat() {
  convId = null;
  showBanner("");
  showEmpty();
  loadList().catch(() => {});
  $("side").classList.remove("open");
  $("input").focus();
}

function setBusy(busy) {
  $("send").hidden = busy;
  $("stop").hidden = !busy;
  $("input").disabled = busy;
}

async function loadFavorites() {
  const root = $("favoriteList"); if (!root) return;
  try {
    const favorites = await api("favorites"); root.replaceChildren();
    favorites.forEach((favorite) => {
      const row = el("div", "favorite-item");
      const run = el("button", "favorite-run", favorite.label); run.type = "button";
      run.title = favorite.prompt; run.addEventListener("click", () => { $("input").value = favorite.prompt; send(); });
      const del = el("button", "favorite-delete", "×"); del.type = "button"; del.title = "Favorit entfernen";
      del.addEventListener("click", async () => { await api("favorites/" + favorite.id, { method: "DELETE" }); loadFavorites(); });
      row.append(run, del); root.appendChild(row);
    });
    if (!favorites.length) root.appendChild(el("small", "favorite-empty", "Noch keine Favoriten"));
  } catch (error) { root.textContent = error.message; }
}

function addTrendAction(toolNode, messageId, content) {
  if (toolNode.querySelector(".trend-action")) return;
  const wrap = el("div", "trend-action");
  const button = el("button", "btn secondary small", "Datenpunkt für Trend speichern"); button.type = "button";
  button.addEventListener("click", async () => {
    button.disabled = true; button.textContent = "Speichere Snapshot …";
    try {
      await api("trends", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
        cluster: telemetryContext(), content: String(content).slice(0, 20000), message_id: messageId,
      }) });
      button.textContent = "Trend-Snapshot gespeichert";
    } catch (error) { button.disabled = false; button.textContent = error.message || "Fehler"; }
  });
  wrap.appendChild(button); toolNode.appendChild(wrap);
}

function showHistorySearch() {
  openModal("⌕ Verlauf durchsuchen", (body) => {
    const input = el("input", "history-search"); input.type = "search"; input.placeholder = "VM, Cluster, Alert, KB-Nummer …";
    const results = el("div", "history-results", "Suchbegriff eingeben."); body.append(input, results);
    let timer;
    input.addEventListener("input", () => {
      clearTimeout(timer); const query = input.value.trim();
      timer = setTimeout(async () => {
        if (query.length < 2) { results.textContent = "Mindestens zwei Zeichen eingeben."; return; }
        try {
          const hits = await api("search?q=" + encodeURIComponent(query)); results.replaceChildren();
          if (!hits.length) { results.textContent = "Keine passenden Gespräche."; return; }
          hits.forEach((hit) => {
            const button = el("button", "history-hit");
            button.append(el("strong", "", hit.title), el("small", "", new Date(hit.updated * 1000).toLocaleString(LOC())));
            button.addEventListener("click", async () => { await openConversation(hit.id); $("modal").hidden = true; }); results.appendChild(button);
          });
        } catch (error) { results.textContent = error.message; }
      }, 200);
    });
    setTimeout(() => input.focus(), 50);
  });
}

function showFavoritePicker() {
  api("favorites").then((items) => {
    if (!items.length) return showBanner("Noch keine Favoriten gespeichert.");
    openModal("Schnellabfrage starten", (body) => {
      items.forEach((item) => {
        const row = el("div", "favorite-picker-row");
        const run = el("button", "history-hit"); run.append(el("strong", "", item.label), el("small", "", item.prompt));
        run.addEventListener("click", () => { $("input").value = item.prompt; $("modal").hidden = true; send(); });
        const del = el("button", "btn secondary small", "Entfernen"); del.type = "button";
        del.addEventListener("click", async () => { await api("favorites/" + item.id, { method: "DELETE" }); $("modal").hidden = true; loadFavorites(); });
        row.append(run, del); body.appendChild(row);
      });
    });
  }).catch((error) => showBanner(error.message));
}

let slowHintTimer = null;
function clearSlowHint() { clearTimeout(slowHintTimer); slowHintTimer = null; }
function armSlowHint() {  // eingebautes CPU-Modell: bei langer Wartezeit auf Claude/ChatGPT/eigenes Modell hinweisen
  clearSlowHint();
  if (!(ME && ME.appliance && ME.appliance.builtin_active)) return;
  slowHintTimer = setTimeout(() => {
    if (!controller || document.querySelector(".slow-hint")) return;
    const box = el("div", "slow-hint");
    box.appendChild(el("span", "", "Das eingebaute Modell rechnet auf der CPU und braucht dafür etwas länger (mehr Kerne in ESXi/AHV helfen). Mit Claude, ChatGPT oder einem eigenen Modell kommt die Antwort in Sekunden. "));
    const open = el("button", "btn small", "KI-Anbindung öffnen"); open.type = "button";
    open.addEventListener("click", () => showAppliance(false));
    box.appendChild(open);
    $("messages").appendChild(box);
    scrollDown();
  }, 45000);
}

async function send(run = null) {
  if (run && !run.url) run = null; // als Ereignis-Handler wird ein Event übergeben
  const input = $("input");
  const text = run ? run.text : input.value.trim();
  if (!text || controller) return;
  const exportRequest = run ? false : wantsExport(text);
  const reportRequest = run ? false : wantsReport(text);
  if (!run) {
    input.value = "";
    input.style.height = "auto";
  }
  $("suggestions").hidden = true;
  input.setAttribute("aria-expanded", "false");
  showBanner("");
  if (exportRequest) {
    const format = requestedExportFormat(text);
    if (format) exportConversation(format);
    else showExportChoices();
    return;
  }
  if (reportRequest) { showSavedReports(); return; }
  addMessage("user", text);
  let body = null;
  let acc = "";
  let tools = {};
  controller = new AbortController();
  streamStart = performance.now();
  streamTokens = 0;
  startTelemetry();
  setBusy(true);
  armSlowHint();
  try {
    const r = await fetch(run ? run.url : "api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(run ? { ...run.body, conversation_id: convId, cluster_id: clusterId } : { message: text, conversation_id: convId, cluster_id: clusterId, lang: window.NutaStackI18n ? NutaStackI18n.lang() : "de" }),
      signal: controller.signal,
    });
    if (r.status === 401) throw new Error("Du bist nicht (mehr) angemeldet. Seite neu laden.");
    if (!r.ok) {
      let d = "";
      try { d = (await r.json()).detail; } catch (e) { /* */ }
      throw new Error(typeof d === "string" && d ? d : "Fehler " + r.status);
    }
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i);
        buf = buf.slice(i + 2);
        if (!chunk.startsWith("data:")) continue;
        let ev;
        try { ev = JSON.parse(chunk.slice(5)); } catch (e) { continue; }
        if (ev.type === "conversation") convId = ev.id;
        else if (ev.type === "assistant_message") {
          const assistants = document.querySelectorAll("#messages .msg.assistant");
          const latest = assistants[assistants.length - 1];
          if (latest) latest.dataset.messageId = String(ev.message_id);
        }
        else if (ev.type === "token") {
          setTelemetryPhase("Modell antwortet", "busy");
          setTelemetryStage("answer");
          if (!body) { body = addMessage("assistant", ""); body.classList.add("cursor"); }
          acc += ev.text;
          liveTick();
          body.innerHTML = renderMarkdown(acc);
          scrollDown();
        } else if (ev.type === "tool_call") {
          TELEMETRY.tools += 1;
          updateTelemetryStats();
          setTelemetryPhase("Werkzeug: " + ev.name, "busy");
          setTelemetryStage(["kb_search", "kb_read"].includes(ev.name) ? "retrieve" : "cluster");
          if (body) { body.classList.remove("cursor"); body = null; acc = ""; }
          tools[ev.id] = addTool(ev.name, ev.arguments);
        } else if (ev.type === "tool_result") {
          setTelemetryPhase("Werkzeug abgeschlossen · Modell wertet aus", "busy");
          setTelemetryStage("answer");
          const t = tools[ev.id];
          if (t) {
            if (run && t.d) t.d.open = true; // bei Vorlagen ist das Ergebnis die Antwort: gleich aufgeklappt zeigen
            t.s.textContent = "Werkzeug: " + ev.name + toolSourceHint(ev.name);
            t.pre.textContent += "\n\n" + ev.output;
            renderToolSourceLinks(t.sources, ev.name, ev.output);
            renderFollowups(t.followups, ev.name, ev.output);
            appendReportAction(t.reportAction, ev.name, ev.output);
            if (ev.message_id && ev.name === "ops_health_check") addTrendAction(t.d, ev.message_id, ev.output);
          }
        } else if (ev.type === "approval_required") {
          setTelemetryPhase("Wartet auf deine Freigabe", "busy");
          if (body) { body.classList.remove("cursor"); body = null; acc = ""; }
          addApproval(ev);
        } else if (ev.type === "approval_result") {
          setTelemetryPhase(ev.decision === "freigegeben" ? "Freigabe erteilt · Aktion läuft" : "Aktion abgelehnt", ev.decision === "freigegeben" ? "busy" : "done");
          finishApproval(ev);
        } else if (ev.type === "usage") {
          onUsage(ev);
          streamStart = performance.now();
          streamTokens = 0;
        } else if (ev.type === "ping") {
          setTelemetryPhase("Wartet auf deine Freigabe", "busy");
        } else if (ev.type === "notice") {
          clearEmpty();
          $("messages").appendChild(el("div", "notice", ev.message));
        } else if (ev.type === "error") {
          setTelemetryPhase("Anfrage mit Fehler beendet", "error");
          showBanner(ev.message);
          if (ev.message.indexOf("nicht mehr verbunden") >= 0) { setCluster(null); loadClusters(); }
        }
        else if (ev.type === "done") {
          if (ev.message_id) {
            const assistants = document.querySelectorAll("#messages .msg.assistant");
            const latest = assistants[assistants.length - 1];
            if (latest) latest.dataset.messageId = String(ev.message_id);
          }
          if (body) addYesNoChoices(body, acc);
          setTelemetryPhase("Antwort abgeschlossen", "done"); setTelemetryStage("complete");
        }
      }
    }
  } catch (e) {
    if (e.name === "AbortError") setTelemetryPhase("Anfrage gestoppt", "done");
    else setTelemetryPhase("Verbindung fehlgeschlagen", "error");
    if (e.name !== "AbortError") showBanner(e.message || String(e));
  } finally {
    clearSlowHint();
    if (body) body.classList.remove("cursor");
    controller = null;
    streamStart = 0;
    stopTelemetryTimer();
    updateTelemetryDuration();
    setBusy(false);
    input.focus();
    loadList().catch(() => {});
  }
}


// ---- Token-Verbrauch (Echtzeit) ---------------------------------------------------------------------------
const fmtN = (n) => Math.round(n).toLocaleString(LOC());
let usageTimer = null;
let LAST_USAGE = null; // letzte Anfrage dieser Sitzung (aus dem Chat-Stream)
let streamStart = 0;
let streamTokens = 0;
const TELEMETRY = { points: Array(32).fill(0), tools: 0, output: 0, started: 0, lastSample: 0, sampleEvents: 0, context: null, active: false, timer: null };

function setLive(text) { $("liveTok").textContent = text; }

function liveTick() {
  if (!streamStart) return;
  streamTokens += 1;
  TELEMETRY.output += 1;
  TELEMETRY.sampleEvents += 1;
  const s = (performance.now() - streamStart) / 1000;
  if (s > 0.5) {
    const rate = streamTokens / s;
    setLive(rate.toFixed(1).replace(".", ",") + " Updates/s");
    $("telemetryRate").textContent = rate.toFixed(1).replace(".", ",");
    $("telemetryRateUnit").textContent = "Stream-Updates/s · live";
  }
  $("telemetryOutput").textContent = fmtN(TELEMETRY.output) + " Updates";
  sampleTelemetry();
}

function onUsage(ev) {
  LAST_USAGE = ev;
  TELEMETRY.output = ev.completion;
  TELEMETRY.context = { prompt: ev.prompt, max: ev.context, estimated: ev.estimated };
  setLive(ev.tps.toFixed(1).replace(".", ",") + " Tok/s · " + fmtN(ev.prompt + ev.completion) + " Tok");
  $("telemetryRate").textContent = ev.tps.toFixed(1).replace(".", ",");
  $("telemetryRateUnit").textContent = (ev.estimated ? "geschätzte" : "gemessene") + " Tokens/s";
  $("telemetryOutput").textContent = fmtN(ev.completion) + " Tok" + (ev.estimated ? " · ca." : "");
  const pct = Math.min(100, Math.round((ev.prompt / ev.context) * 100));
  $("telemetryContextLabel").textContent = fmtN(ev.prompt) + " / " + fmtN(ev.context) + " · " + pct + "%";
  $("telemetryContextGauge").style.width = pct + "%";
  $("telemetryContextGauge").classList.toggle("hot", pct >= 85);
  pushTelemetryPoint(ev.tps);
}

function startTelemetry() {
  TELEMETRY.points.fill(0);
  TELEMETRY.tools = 0;
  TELEMETRY.output = 0;
  TELEMETRY.started = performance.now();
  TELEMETRY.lastSample = TELEMETRY.started;
  TELEMETRY.sampleEvents = 0;
  TELEMETRY.context = null;
  TELEMETRY.active = true;
  $("telemetryRate").textContent = "0";
  $("telemetryRateUnit").textContent = "Warte auf erstes Token";
  $("telemetryOutput").textContent = "0 Tok";
  $("telemetryTools").textContent = "0";
  $("telemetryContextLabel").textContent = "Warte auf Messung";
  $("telemetryContextGauge").style.width = "0%";
  setTelemetryPhase("Anfrage wird gesendet", "busy");
  document.querySelectorAll(".telemetry-stage").forEach((stage) => stage.classList.remove("active", "complete"));
  setTelemetryStage("understand");
  drawTelemetryChart();
  stopTelemetryTimer();
  TELEMETRY.timer = setInterval(() => {
    updateTelemetryDuration();
    sampleTelemetry();
  }, 250);
}

function setTelemetryStage(stage) {
  const order = ["understand", "retrieve", "cluster", "answer"];
  const current = order.indexOf(stage);
  document.querySelectorAll(".telemetry-stage").forEach((node) => {
    const index = order.indexOf(node.dataset.stage);
    node.classList.toggle("active", index === current);
    node.classList.toggle("complete", index >= 0 && index < current);
  });
}

function stopTelemetryTimer() {
  TELEMETRY.active = false;
  if (TELEMETRY.timer) clearInterval(TELEMETRY.timer);
  TELEMETRY.timer = null;
}

function setTelemetryPhase(text, state) {
  const led = $("telemetryLed");
  if (!led) return;
  $("telemetryPhase").textContent = text;
  led.className = "telemetry-led" + (state ? " " + state : "");
}

function updateTelemetryStats() {
  $("telemetryTools").textContent = String(TELEMETRY.tools);
}

function updateTelemetryDuration() {
  const seconds = TELEMETRY.started ? Math.floor((performance.now() - TELEMETRY.started) / 1000) : 0;
  $("telemetryDuration").textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function sampleTelemetry() {
  if (!TELEMETRY.active) return;
  const now = performance.now();
  const elapsed = now - TELEMETRY.lastSample;
  if (elapsed < 450) return;
  const rate = TELEMETRY.sampleEvents / (elapsed / 1000);
  TELEMETRY.sampleEvents = 0;
  TELEMETRY.lastSample = now;
  pushTelemetryPoint(rate);
  if (streamStart && rate > 0) {
    $("telemetryRate").textContent = rate.toFixed(1).replace(".", ",");
    $("telemetryRateUnit").textContent = "Stream-Updates/s · live";
    setLive(rate.toFixed(1).replace(".", ",") + " Updates/s");
  }
}

function pushTelemetryPoint(value) {
  TELEMETRY.points.push(Math.max(0, Number(value) || 0));
  TELEMETRY.points.shift();
  drawTelemetryChart();
}

function drawTelemetryChart() {
  const line = $("telemetryLine"), area = $("telemetryArea");
  if (!line || !area) return;
  const values = TELEMETRY.points;
  const max = Math.max(1, ...values) * 1.12;
  const points = values.map((v, i) => [i * (240 / (values.length - 1)), 65 - (v / max) * 54]);
  const d = points.map(([x, y], i) => (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1)).join(" ");
  line.setAttribute("d", d);
  area.setAttribute("d", d + " L240 70 L0 70 Z");
}

function sparkline(buckets) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("class", "spark");
  svg.setAttribute("viewBox", "0 0 300 100");
  svg.setAttribute("preserveAspectRatio", "none");
  const max = Math.max(1, ...buckets.map((b) => b.prompt + b.completion));
  const w = 300 / buckets.length;
  buckets.forEach((b, i) => {
    const hp = (b.prompt / max) * 86, hc = (b.completion / max) * 86;
    for (const [cls, y, h] of [["bp", 92 - hp - hc, hp], ["bc", 92 - hc, hc]]) {
      if (h <= 0) continue;
      const r = document.createElementNS(NS, "rect");
      r.setAttribute("class", cls);
      r.setAttribute("x", String(i * w + 1));
      r.setAttribute("y", String(y));
      r.setAttribute("width", String(w - 2));
      r.setAttribute("height", String(h));
      svg.appendChild(r);
    }
  });
  return svg;
}

function kpi(value, label, cls) {
  const k = el("div", "kpi" + (cls ? " " + cls : ""));
  k.appendChild(el("b", "", value));
  k.appendChild(el("span", "", label));
  return k;
}

function renderUsage(b, d) {
  b.textContent = "";
  const row = el("div", "kpis");
  row.appendChild(kpi(String(d.active), "Anfragen jetzt aktiv", d.active ? "live" : ""));
  row.appendChild(kpi(d.live_tps.toFixed(1).replace(".", ","), "Tokens/s live", d.active ? "live" : ""));
  row.appendChild(kpi(d.avg_tps.toFixed(1).replace(".", ","), "Ø Tokens/s (letzte 20)"));
  row.appendChild(kpi(fmtN(d.windows["1m"].prompt + d.windows["1m"].completion), "Tokens letzte Minute"));
  b.appendChild(row);

  const t = el("table", "audit");
  const head = el("tr");
  for (const h of ["Zeitraum", "Anfragen", "Prompt-Token", "Antwort-Token", "Summe"]) head.appendChild(el("th", "", h));
  t.appendChild(head);
  for (const [k, label] of [["1m", "1 Minute"], ["5m", "5 Minuten"], ["1h", "1 Stunde"], ["24h", "24 Stunden"]]) {
    const w = d.windows[k];
    const tr = el("tr");
    for (const v of [label, fmtN(w.requests), fmtN(w.prompt), fmtN(w.completion), fmtN(w.prompt + w.completion)]) tr.appendChild(el("td", "", v));
    t.appendChild(tr);
  }
  b.appendChild(t);

  b.appendChild(el("h4", "", "Tokens pro Minute, letzte 30 Minuten"));
  b.appendChild(sparkline(d.buckets));
  const mx = Math.max(0, ...d.buckets.map((x) => x.prompt + x.completion));
  b.appendChild(el("p", "legend", "Links: vor 30 Minuten, rechts: jetzt. Höchster Balken: " + fmtN(mx) + " Token pro Minute."));
  const lg = el("div", "legend");
  lg.appendChild(el("i", "bp")); lg.appendChild(document.createTextNode("Prompt (Frage, Verlauf, Werkzeuge)"));
  lg.appendChild(el("i", "bc")); lg.appendChild(document.createTextNode("Antwort des Modells"));
  b.appendChild(lg);

  if (LAST_USAGE) {
    const ctx = LAST_USAGE.context;
    const pct = Math.min(100, Math.round((LAST_USAGE.prompt / ctx) * 100));
    b.appendChild(el("h4", "", "Kontext der letzten Anfrage in dieser Sitzung"));
    const g = el("div", "gauge");
    g.appendChild(el("div", "w" + Math.round(pct / 10) * 10 + (pct >= 85 ? " hot" : "")));
    b.appendChild(g);
    b.appendChild(el("p", "legend", fmtN(LAST_USAGE.prompt) + " von " + fmtN(ctx) + " Token Kontext belegt (" + pct + " %), Antwort " + fmtN(LAST_USAGE.completion) + " Token."));
  }

  b.appendChild(el("h4", "", "Deine letzten Anfragen"));
  if (!d.recent.length) b.appendChild(el("p", "legend", "Noch keine Anfrage seit dem Start."));
  else {
    const r = el("table", "audit");
    const h2 = el("tr");
    for (const h of ["Zeit", "Prompt", "Antwort", "Dauer", "Tok/s"]) h2.appendChild(el("th", "", h));
    r.appendChild(h2);
    for (const x of d.recent) {
      const tr = el("tr");
      const vals = [new Date(x.ts * 1000).toLocaleTimeString("de-DE"), fmtN(x.prompt) + (x.estimated ? " (geschätzt)" : ""), fmtN(x.completion), x.secs.toFixed(1).replace(".", ",") + " s", x.tps.toFixed(1).replace(".", ",")];
      for (const v of vals) tr.appendChild(el("td", "", v));
      r.appendChild(tr);
    }
    b.appendChild(r);
  }
  b.appendChild(el("p", "legend", "Quelle: die usage-Angaben, die das NAI-Gateway zu jeder Antwort von NutaLLM liefert (live alle 2 Sekunden aktualisiert). Der Gesamtverkehr anderer Clients am Gateway ist hier nicht enthalten. Die Summen bleiben nach einem Neustart erhalten (40 Tage)."));
}

async function showTokens() {
  const stop = () => { if (usageTimer) { clearInterval(usageTimer); usageTimer = null; } };
  stop();
  let first;
  try { first = await api("usage"); } catch (e) { showBanner(e.message); return; }
  openModal("Token-Verbrauch am NAI-Gateway", (b) => renderUsage(b, first));
  $("modal").dataset.view = "tokens";
  const body = $("modalBody");
  usageTimer = setInterval(async () => {
    if ($("modal").hidden || $("modal").dataset.view !== "tokens") { stop(); return; }
    try { renderUsage(body, await api("usage")); } catch (e) { stop(); }
  }, 2000);
}

// ---- Start --------------------------------------------------------------------------------------------
$("composer").addEventListener("submit", (e) => { e.preventDefault(); send(); });
$("stop").addEventListener("click", () => { if (controller) controller.abort(); });
$("newChat").addEventListener("click", newChat);
$("menu").addEventListener("click", () => $("side").classList.toggle("open"));
$("input").addEventListener("keydown", (e) => {
  const { candidates, replaceLength } = availableCompletions();
  if (e.key === "ArrowDown" && candidates.length) {
    e.preventDefault(); suggestionIndex = (suggestionIndex + 1) % candidates.length; renderSuggestions(); return;
  }
  if (e.key === "ArrowUp" && candidates.length) {
    e.preventDefault(); suggestionIndex = (suggestionIndex + candidates.length - 1) % candidates.length; renderSuggestions(); return;
  }
  if (e.key === "Escape" && !$("suggestions").hidden) {
    e.preventDefault(); $("suggestions").hidden = true; $("input").setAttribute("aria-expanded", "false"); return;
  }
  if (e.key === "Tab" && candidates.length) {
    e.preventDefault(); acceptSuggestion(candidates[suggestionIndex].text, replaceLength); return;
  }
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); }
});
$("input").addEventListener("input", (e) => {
  e.target.style.height = "auto";
  e.target.style.height = Math.min(e.target.scrollHeight, 180) + "px";
  suggestionIndex = 0;
  renderSuggestions();
});


// ---- Vorlagen (feste Verfahren für wiederkehrende Aufgaben; laufen ohne Sprachmodell) -------------------
let TEMPLATES = null;
async function loadTemplates() {
  if (!TEMPLATES) TEMPLATES = await api("templates");
  return TEMPLATES;
}

async function showTemplates() {
  let list;
  try { list = await loadTemplates(); } catch (e) { showBanner(e.message); return; }
  openModal("Vorlagen", (b) => {
    b.appendChild(el("p", "note", "Feste Verfahren für Aufgaben, die in einer Nutanix-Umgebung immer wieder vorkommen. Sie laufen ohne Sprachmodell (schnell, ohne Token). Lesende Schritte laufen sofort, jede Änderung geht über die Freigabe-Karte mit Vorschau. Das Ergebnis landet im Gespräch; danach kannst du Rückfragen stellen."));
    const grid = el("div", "tiles tpl-grid");
    for (const t of list) {
      const tile = el("div", "tile");
      tile.appendChild(el("h3", "", t.title));
      tile.appendChild(el("p", "", t.summary));
      if (t.two_clusters) tile.appendChild(el("span", "badge", "zwei Prism Centrals möglich"));
      const cr = creditLine(t); if (cr) tile.appendChild(cr);
      const open = el("button", "btn small", "Öffnen"); open.type = "button";
      open.addEventListener("click", () => showTemplateForm(t));
      tile.appendChild(open);
      grid.appendChild(tile);
    }
    b.appendChild(grid);
  });
}

function creditLine(t) {
  if (!t.credit) return null;
  const p = el("p", "note credit");
  p.appendChild(document.createTextNode(t.credit.text + ": "));
  const a = el("a", "", t.credit.label);
  a.href = t.credit.url; a.target = "_blank"; a.rel = "noopener noreferrer";
  p.appendChild(a);
  return p;
}

function nutanixClusters() { return CLUSTERS.filter((c) => c.provider !== "vmware"); }

function showTemplateForm(tpl, preset = {}) {
  openModal("" + tpl.title, (b) => {
    const back = el("button", "btn secondary small", "← Alle Vorlagen"); back.type = "button";
    back.addEventListener("click", showTemplates);
    b.appendChild(back);
    b.appendChild(el("p", "note", tpl.summary));
    const credit = creditLine(tpl); if (credit) b.appendChild(credit);
    const form = el("div", "formgrid");
    b.appendChild(form);
    const clusters = nutanixClusters();
    if (!clusters.length) { b.appendChild(el("p", "formstatus err", "Es ist kein Nutanix-Cluster verbunden. Verbinde oben zuerst einen Prism Central.")); return; }
    const fields = {};
    const advanced = el("details", "adv"); advanced.appendChild(el("summary", "", "Weitere Optionen"));
    const advForm = el("div", "formgrid"); advanced.appendChild(advForm);
    const place = (p) => (p.advanced ? advForm : form);

    // Quelle = aktiver Cluster der Oberfläche (dort läuft das Verfahren)
    const srcWrap = el("div", "full"); srcWrap.appendChild(el("label", "", tpl.two_clusters ? "Quell-Prism-Central (dort liegt der Plan)" : "Cluster"));
    const src = el("select", "form-select"); src.id = "tplSource";
    for (const c of clusters) { const o = el("option", "", c.name + " · " + c.host + (c.default ? " (Standard)" : "")); o.value = c.id; src.appendChild(o); }
    const wanted = preset.source || (clusterId && clusters.some((c) => c.id === clusterId) ? clusterId : (clusters.some((c) => c.id === "default") ? "default" : clusters[0].id));
    src.value = wanted;
    srcWrap.appendChild(src); form.appendChild(srcWrap);

    const planOptions = el("datalist"); planOptions.id = "tplPlans";
    const planHint = el("div", "note");
    const loadPlans = async () => {
      planOptions.textContent = ""; planHint.textContent = "";
      if (!fields.plan) return;
      planHint.textContent = "Lade Recovery Plans …";
      try {
        const d = await api("templates/plans?cluster_id=" + encodeURIComponent(src.value === "default" ? "" : src.value));
        for (const n of d.plans) { const o = el("option"); o.value = n; planOptions.appendChild(o); }
        planHint.textContent = d.plans.length ? d.plans.length + " Recovery Plan(s) gefunden – Namen tippen oder aus der Liste wählen." : "Auf diesem Prism Central gibt es keine Recovery Plans.";
      } catch (e) { planHint.textContent = "Recovery Plans konnten nicht geladen werden: " + e.message; }
    };

    for (const p of tpl.params) {
      const wrap = el("div", p.kind === "bool" ? "full" : "");
      if (p.kind === "bool") {
        const l = el("label", "note"); const cb = el("input"); cb.type = "checkbox"; cb.checked = preset[p.name] ?? Boolean(p.default);
        l.appendChild(cb); l.appendChild(document.createTextNode(" " + p.label)); wrap.appendChild(l); fields[p.name] = cb;
      } else if (p.kind === "target_cluster") {
        wrap.className = "full";
        wrap.appendChild(el("label", "", p.label));
        const sel = el("select", "form-select"); sel.id = "tplTarget"; fields[p.name] = sel;
        wrap.appendChild(sel);
        const fill = () => {
          const keep = preset.target || sel.value;
          sel.textContent = "";
          const same = el("option", "", "Gleicher Prism Central (Plan innerhalb eines Prism Central)"); same.value = "gleich"; sel.appendChild(same);
          for (const c of clusters) if (c.id !== src.value) { const o = el("option", "", c.name + " · " + c.host); o.value = c.name; sel.appendChild(o); }
          const other = [...sel.options].find((o) => o.value !== "gleich");
          sel.value = [...sel.options].some((o) => o.value === keep) ? keep : (other ? other.value : "gleich");
          preset.target = null;
        };
        fill(); src.addEventListener("change", fill);
        const connect = el("button", "btn secondary small", "＋ Zweiten Prism Central verbinden"); connect.type = "button";
        connect.addEventListener("click", () => showConnect(null, { keepActive: true, after: (d) => showTemplateForm(tpl, { ...preset, source: src.value, target: d.name }) }));
        wrap.appendChild(connect);
        if (p.help) wrap.appendChild(el("p", "note", p.help));
      } else if (p.kind === "plan") {
        wrap.className = "full";
        wrap.appendChild(el("label", "", p.label));
        const i = el("input"); i.type = "text"; i.setAttribute("list", "tplPlans"); i.value = preset[p.name] || p.default || ""; i.autocomplete = "off"; i.spellcheck = false;
        wrap.appendChild(i); wrap.appendChild(planOptions); wrap.appendChild(planHint); fields[p.name] = i;
        if (p.help) wrap.appendChild(el("p", "note", p.help));
      } else {
        wrap.appendChild(el("label", "", p.label));
        const i = el("input"); i.type = p.kind === "number" ? "number" : "text"; i.value = preset[p.name] ?? p.default ?? ""; i.autocomplete = "off"; i.spellcheck = false;
        if (p.placeholder) i.placeholder = p.placeholder;
        wrap.appendChild(i); fields[p.name] = i;
        if (p.help) wrap.appendChild(el("p", "note", p.help));
      }
      place(p).appendChild(wrap);
    }
    if (advForm.children.length) b.appendChild(advanced);
    src.addEventListener("change", loadPlans); loadPlans();

    const status = el("div", "formstatus"); b.appendChild(status);
    const row = el("div", "row tpl-actions"); b.appendChild(row);
    const collect = () => {
      const params = {};
      for (const p of tpl.params) {
        const f = fields[p.name]; if (!f) continue;
        params[p.name] = p.kind === "bool" ? f.checked : (p.kind === "number" ? (f.value === "" ? null : Number(f.value)) : f.value);
      }
      return params;
    };
    for (const a of tpl.actions) {
      const btn = el("button", a.primary ? "btn" : "btn secondary", a.label); btn.type = "button";
      if (!a.available) { btn.disabled = true; btn.title = "In dieser Installation nicht aktiviert."; }
      btn.addEventListener("click", () => {
        const params = collect();
        const missing = tpl.params.filter((p) => (p.required || (p.required_for || []).includes(a.id)) && (!p.only_for?.length || p.only_for.includes(a.id)) && (params[p.name] === "" || params[p.name] === null));
        if (missing.length) { status.className = "formstatus err"; status.textContent = "Bitte ausfüllen: " + missing.map((p) => p.label).join(", "); return; }
        $("modal").hidden = true;
        if (src.value !== (clusterId || "default")) { setCluster(src.value); renderClusters(); }
        const summary = "Vorlage „" + tpl.title + "“ · " + a.label.replace(/ …$/, "");
        send({ url: "api/templates/run", text: summary, body: { template: tpl.id, action: a.id, params } });
      });
      row.appendChild(btn);
    }
  });
}

// ---- Cluster-Auswahl und -Verbindung ------------------------------------------------------------------
function setCluster(id) {
  clusterId = id && id !== "default" ? id : null;
  try { if (clusterId) localStorage.setItem("nutallm_cluster", clusterId); else localStorage.removeItem("nutallm_cluster"); } catch (e) { /* egal */ }
}

function renderClusters() {
  const sel = $("clusterSel");
  sel.textContent = "";
  const active = el("optgroup"); active.label = "Aktive Verbindungen";
  if (!CLUSTERS.length) { const empty = el("option", "", "Kein Cluster verbunden"); empty.value = ""; active.appendChild(empty); }
  for (const c of CLUSTERS) {
    const platform = c.provider === "vmware" ? "VMware vCenter" : "Nutanix";
    const o = el("option", "", platform + " · " + c.name + " · " + c.host + (c.default ? " (Standard)" : ""));
    o.value = c.id;
    active.appendChild(o);
  }
  sel.appendChild(active);
  if (CLUSTER_PROFILES.length) {
    const saved = el("optgroup"); saved.label = "Gespeichert · Passwort erneut eingeben";
    for (const p of CLUSTER_PROFILES) {
      const platform = p.provider === "vmware" ? "VMware vCenter" : "Nutanix Prism Central";
      const o = el("option", "", "↻ " + platform + " · " + p.name + " · " + p.host);
      o.value = "profile:" + p.id; saved.appendChild(o);
    }
    sel.appendChild(saved);
  }
  const ids = CLUSTERS.map((c) => c.id);
  const want = clusterId && ids.includes(clusterId) ? clusterId : (ids.includes("default") ? "default" : ids[0]);
  if (clusterId && !ids.includes(clusterId)) setCluster(null);
  if (want) sel.value = want;
  const cur = CLUSTERS.find((c) => c.id === sel.value);
  $("btnDisconnect").hidden = !cur || cur.default;
  $("btnConnect").hidden = !(ME && ME.custom_clusters);
  sel.title = cur ? (cur.provider === "vmware" ? "Aktives vCenter: " : "Aktiver Nutanix-Cluster: ") + cur.name + (cur.cli_pc || cur.default ? " · CLI Prism Central" : "") + (cur.cli_pe || cur.default ? " · CLI Prism Element" : "") : "";
}

async function loadClusters() {
  try {
    const d = await api("clusters");
    CLUSTERS = d.clusters; CLUSTER_PROFILES = d.profiles || [];
    if (ME) ME.custom_clusters = d.custom_enabled;
    renderClusters();
  } catch (e) { showBanner(e.message); }
}

function field(form, id, label, type, value, full, placeholder) {
  const wrap = el("div", full ? "full" : "");
  const l = el("label", "", label);
  l.id = id + "Label";
  l.setAttribute("for", id);
  const i = el("input");
  i.id = id; i.type = type; i.value = value || ""; i.autocomplete = type === "password" ? "new-password" : "off"; i.spellcheck = false;
  if (placeholder) i.placeholder = placeholder;
  wrap.appendChild(l); wrap.appendChild(i);
  form.appendChild(wrap);
  return i;
}

function showConnect(profile = null, opts = {}) {
  openModal("＋ Nutanix-Cluster oder vCenter verbinden", (b) => {
    b.appendChild(el("p", "note", "Anbieter, Anzeigename, Host und Benutzername werden für dein persönliches Dropdown gespeichert. Passwörter und Sitzungstoken werden nie gespeichert oder dem Sprachmodell gezeigt; beim Wiederverbinden Passwort erneut eingeben. Aktive Sitzungen verfallen nach 12 Stunden oder beim Neustart."));
    const typeWrap = el("div", "full");
    const typeLabel = el("label", "", "Systemtyp"); typeLabel.htmlFor = "cnProvider";
    const type = el("select", "form-select"); type.id = "cnProvider";
    [["nutanix", "Nutanix Prism Central"], ["vmware", "VMware vCenter"]].forEach(([value, label]) => {
      const option = el("option", "", label); option.value = value; type.appendChild(option);
    });
    if (profile?.provider) type.value = profile.provider;
    typeWrap.append(typeLabel, type); b.appendChild(typeWrap);
    const f = el("div", "formgrid");
    field(f, "cnName", "Anzeigename (optional)", "text", profile?.name || "", true, "z. B. Kunde X Produktion");
    field(f, "cnHost", "Adresse", "text", profile?.host || "", true, "Hostname oder IP-Adresse");
    b.appendChild(f);
    const nutanix = el("div", "connection-type-fields");
    const nf = el("div", "formgrid");
    field(nf, "cnUser", "Prism-Benutzer", "text", profile?.provider === "nutanix" ? profile.username : "admin");
    field(nf, "cnPw", "Prism-Passwort", "password", "");
    field(nf, "cnApiKey", "Prism-API-Schlüssel (alternativ)", "password", "");
    nutanix.appendChild(nf);
    const fs = el("fieldset", "cli");
    fs.appendChild(el("legend", "", "Nutanix-CLI-Zugang per SSH (optional, für Diagnosen auf den VMs)"));
    const g = el("div", "formgrid");
    field(g, "cnPcUser", "Prism Central · CLI-Benutzer", "text", profile?.pc_cli_user || "nutanix");
    field(g, "cnPcPw", "Prism Central · CLI-Passwort", "password", "");
    field(g, "cnPeUser", "Prism Element (CVM) · CLI-Benutzer", "text", profile?.pe_cli_user || "nutanix");
    field(g, "cnPePw", "Prism Element (CVM) · CLI-Passwort", "password", "");
    fs.appendChild(g);
    fs.appendChild(el("p", "note", "Leer lassen = keine Diagnose per SSH auf diesem Cluster. Ohne CLI-Zugang kann NutaLLM trotzdem Alerts, Tasks, VMs und Netze lesen und ändern (Freigabe nötig)."));
    nutanix.appendChild(fs);
    b.appendChild(nutanix);
    const vmware = el("div", "connection-type-fields");
    const vf = el("div", "formgrid");
    field(vf, "cnVcenterUser", "vCenter-Benutzer", "text", profile?.provider === "vmware" ? profile.username : "", false, "z. B. svc-nutallm@vsphere.local");
    field(vf, "cnVcenterPw", "vCenter-Passwort", "password", "");
    vmware.appendChild(vf);
    vmware.appendChild(el("p", "note", "Ein vCenter-Lesekonto genügt für Bestandsfragen. Änderungen benötigen pro Vorgang eine separate Freigabe; CPU/RAM werden nur an ausgeschalteten VMs geändert."));
    b.appendChild(vmware);
    const updateType = () => {
      const isVmware = type.value === "vmware";
      nutanix.hidden = isVmware; vmware.hidden = !isVmware;
      $("cnHostLabel").textContent = isVmware ? "vCenter-Adresse" : "Prism-Central-Adresse";
      $("cnHost").placeholder = isVmware ? "vcenter.kunde.local oder 10.0.0.5" : "pc.kunde.local oder 10.0.0.5";
    };
    type.addEventListener("change", updateType); updateType();
    const tls = el("label", "note");
    const cb = el("input"); cb.type = "checkbox"; cb.id = "cnTls"; cb.checked = profile ? Boolean(profile.verify_tls) : true;
    tls.appendChild(cb); tls.appendChild(document.createTextNode(" Zertifikat prüfen (bei selbstsigniertem Zertifikat aus lassen)"));
    b.appendChild(tls);
    const status = el("div", "formstatus");
    b.appendChild(status);
    const row = el("div", "row");
    const go = el("button", "btn", "Verbinden");
    go.type = "button";
    row.appendChild(go);
    if (profile?.id) {
      const forget = el("button", "btn secondary", "Profil vergessen"); forget.type = "button";
      forget.addEventListener("click", async () => {
        if (!confirm(`Gespeichertes Profil „${profile.name}“ entfernen? Die aktive Verbindung bleibt davon unberührt.`)) return;
        try { await api("cluster-profiles/" + encodeURIComponent(profile.id), { method: "DELETE" }); $("modal").hidden = true; await loadClusters(); }
        catch (error) { status.className = "formstatus err"; status.textContent = error.message; }
      });
      row.appendChild(forget);
    }
    b.appendChild(row);
    const wipe = () => { for (const id of ["cnPw", "cnApiKey", "cnPcPw", "cnPePw", "cnVcenterPw"]) $(id).value = ""; };
    go.addEventListener("click", async () => {
      go.disabled = true; status.className = "formstatus"; status.textContent = "Verbinde und prüfe die Anmeldung … (bis zu ca. 30 s)";
      try {
        const isVmware = type.value === "vmware";
        const endpoint = isVmware ? "api/clusters/vcenter" : "api/clusters";
        const payload = isVmware ? {
          name: $("cnName").value, host: $("cnHost").value, username: $("cnVcenterUser").value, password: $("cnVcenterPw").value, verify_tls: $("cnTls").checked,
        } : {
          name: $("cnName").value, host: $("cnHost").value, prism_user: $("cnApiKey").value ? "" : $("cnUser").value, prism_password: $("cnPw").value, prism_api_key: $("cnApiKey").value, verify_tls: $("cnTls").checked,
          pc_cli_user: $("cnPcUser").value, pc_cli_password: $("cnPcPw").value, pe_cli_user: $("cnPeUser").value, pe_cli_password: $("cnPePw").value,
        };
        const r = await fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
        if (r.status === 401) throw new Error("Du bist nicht (mehr) angemeldet. Seite neu laden.");
        let d = {};
        try { d = await r.json(); } catch (e) { /* kein JSON */ }
        if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Fehler " + r.status + " – Eingaben prüfen (Adresse, Benutzer, Passwort).");
        wipe();
        const previous = clusterId;
        setCluster(d.id);
        if (opts.keepActive) setCluster(previous); // z. B. zweiten Prism Central für eine Vorlage verbinden: Quelle bleibt aktiv
        await loadClusters();
        $("modal").hidden = true;
        showBanner("");
        if (opts.after) opts.after(d); else newChat();
      } catch (e) {
        status.className = "formstatus err"; status.textContent = e.message; go.disabled = false;
      }
    });
    setTimeout(() => $("cnHost").focus(), 50);
  });
  // Connection forms contain credentials: accidental clicks outside or Escape must not discard them.
  $("modal").dataset.dismissOnOutside = "false";
}

// Appliance (OVA beim Kunden): Sprachmodell eintragen. Der Schlüssel wird nie zurückgegeben, nur "ist gesetzt".
async function showAppliance(first = false) {
  let cfg;
  try { cfg = await api("appliance/llm"); } catch (e) { showBanner(e.message); return; }
  openModal("KI-Anbindung", (b) => {
    b.appendChild(el("p", "note", first
      ? "Willkommen. Damit NutaLLM antworten kann, trage hier das Sprachmodell ein: Claude, ChatGPT oder ein lokales Modell im eigenen Netz. Beim Speichern wird eine Testfrage gestellt; nur wenn sie klappt, wird gespeichert."
      : "Welches Sprachmodell soll NutaLLM nutzen? Beim Speichern wird eine Testfrage gestellt; nur wenn sie klappt, wird gespeichert und sofort umgestellt."));
    const pw = el("div", "full");
    const pl = el("label", "", "Anbieter"); pl.htmlFor = "apProvider";
    const prov = el("select", "form-select"); prov.id = "apProvider";
    Object.entries(cfg.providers).forEach(([id, p]) => { const o = el("option", "", p.label); o.value = id; prov.appendChild(o); });
    prov.value = cfg.provider && cfg.providers[cfg.provider] ? cfg.provider : (cfg.providers.builtin ? "builtin" : "anthropic");
    pw.append(pl, prov); b.appendChild(pw);
    const f = el("div", "formgrid");
    const url = field(f, "apUrl", "Adresse (API)", "text", cfg.configured ? cfg.base_url : "", true);
    const model = field(f, "apModel", "Modellname", "text", cfg.configured ? cfg.model : "", true);
    const key = field(f, "apKey", "API-Schlüssel", "password", "", true, cfg.api_key_set ? "gesetzt – leer lassen, um ihn zu behalten" : "sk-…");
    const ctx = field(f, "apCtx", "Kontextfenster (Token)", "text", String(cfg.context_tokens), false);
    b.appendChild(f);
    const hint = el("p", "note"); b.appendChild(hint);
    const ca = el("details"); ca.appendChild(el("summary", "", "Erweitert: eigene CA (Zertifikat des Modell-Servers)"));
    const caArea = el("textarea", "form-select"); caArea.id = "apCa"; caArea.rows = 5; caArea.spellcheck = false;
    caArea.placeholder = cfg.has_ca ? "Eine CA ist hinterlegt. Zum Ersetzen neues PEM einfügen." : "-----BEGIN CERTIFICATE-----";
    ca.appendChild(caArea);
    const tls = el("label", "note"); const cb = el("input"); cb.type = "checkbox"; cb.id = "apTls"; cb.checked = cfg.verify_tls;
    tls.append(cb, document.createTextNode(" Zertifikat des Servers prüfen (nur für Tests ausschalten)")); ca.appendChild(tls);
    b.appendChild(ca);
    const builtinStatus = el("p", "note"); b.appendChild(builtinStatus);
    let poll = null;
    const refreshBuiltin = async () => {
      try { const d = await api("appliance/builtin"); builtinStatus.textContent = "Zustand: " + d.status + " · " + d.threads + " CPU-Kerne werden genutzt (mehr Kerne in ESXi/AHV zuweisen = schneller)."; }
      catch (e) { builtinStatus.textContent = ""; }
    };
    const defaults = () => {
      const p = cfg.providers[prov.value];
      const isBuiltin = prov.value === "builtin";
      for (const i of [url, model, key, ctx]) { i.disabled = isBuiltin; i.parentElement.hidden = isBuiltin; }
      builtinStatus.hidden = !isBuiltin; ca.hidden = isBuiltin;
      clearInterval(poll); if (isBuiltin) { refreshBuiltin(); poll = setInterval(() => { if ($("modal").hidden) clearInterval(poll); else refreshBuiltin(); }, 4000); }
      const untouched = !cfg.configured || cfg.provider !== prov.value;
      if (untouched && !isBuiltin) { url.value = p.base_url; model.value = p.model; ctx.value = String(p.context); }
      if (isBuiltin) { hint.textContent = "Ein kleines Modell (Qwen3-4B) läuft direkt in dieser Appliance auf der CPU. Kein Internet und kein Schlüssel nötig; die Fragen verlassen das Netz nicht. Langsamer und weniger zuverlässig als Claude oder ein großes Modell: Fragen mit Cluster-Abfrage dauern mit 8 Kernen rund 1,5 bis 2,5 Minuten, mit 16 Kernen rund 1 bis 1,5 Minuten. Je mehr Kerne, desto schneller."; return; }
      hint.textContent = prov.value === "openai-compatible"
        ? "Für ein lokales Modell (Ollama, vLLM, LM Studio, NAI …): Adresse bis /v1, Modellname wie im Server. Ein Schlüssel ist oft nicht nötig; dann irgendeinen Text eintragen (z. B. none). Die Fragen bleiben im eigenen Netz."
        : "Schlüssel aus dem Konto des Kunden. Fragen und gelesene Cluster-Daten gehen an den Anbieter; die Appliance braucht dafür ausgehendes HTTPS.";
    };
    prov.addEventListener("change", () => { cfg = { ...cfg, configured: false }; defaults(); }); defaults();
    const status = el("div", "formstatus"); b.appendChild(status);
    const row = el("div", "row"); const go = el("button", "btn", "Testen und speichern"); go.type = "button"; row.appendChild(go); b.appendChild(row);
    go.addEventListener("click", async () => {
      go.disabled = true; status.className = "formstatus"; status.textContent = "Teste das Modell … (bis zu ca. 60 s)";
      try {
        const r = await fetch("api/appliance/llm", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
          provider: prov.value, base_url: prov.value === "builtin" ? "builtin" : url.value, model: prov.value === "builtin" ? "builtin" : model.value, api_key: key.value, verify_tls: cb.checked,
          ca_pem: caArea.value, context_tokens: prov.value === "builtin" ? 20480 : (parseInt(ctx.value, 10) || 0) }) });
        let d = {}; try { d = await r.json(); } catch (e) { /* kein JSON */ }
        if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : Array.isArray(d.detail) ? "Bitte alle Felder prüfen (Kontextfenster: Zahl ab 4096)." : "Fehler " + r.status);
        key.value = ""; $("modal").hidden = true; ME = await api("me");
        $("meta").textContent = ME.user + " · " + ME.info.name + " · " + (ME.context_tokens / 1000).toFixed(0) + "k Kontext";
        showBanner("");
      } catch (e) { status.className = "formstatus err"; status.textContent = e.message; go.disabled = false; }
    });
  });
  $("modal").dataset.dismissOnOutside = "false";
}
$("btnAppliance").addEventListener("click", () => showAppliance(false));

// Im Cluster: NutaLLM als Appliance (OVA) zum Mitnehmen zum Kunden
async function showOffline() {
  let st;
  try { st = await api("appliance-download/status"); } catch (e) { showBanner(e.message); return; }
  openModal("NutaLLM als Appliance", (b) => {
    b.appendChild(el("p", "note", "Dieselbe Oberfläche als virtuelle Maschine (OVA) zum Mitnehmen: läuft beim Kunden auf VMware ESXi/vCenter und Nutanix AHV und fragt dessen Prism Central und vCenter ab. Es wird nichts aus unserem Lab mitgeliefert (keine Schlüssel, keine Gespräche)."));
    const files = st.files || [];
    if (!files.length) { b.appendChild(el("p", "formstatus err", "Die Appliance ist in dieser Umgebung noch nicht hinterlegt.")); return; }
    files.forEach((f) => {
      const box = el("div", "tpl"); box.style.marginTop = "10px";
      box.appendChild(el("strong", "", f.cpu ? "Variante mit eingebautem CPU-Modell" : "Variante ohne Modell (Claude, ChatGPT oder eigenes Modell des Kunden)"));
      const facts = el("ul", "note");
      const lines = [`Datei: ${f.name} (${f.size_mb} MB)`, f.cpu ? "Bedarf: 8 vCPU (16 für den Einsatz empfohlen, mehr Kerne = schneller), 8 GiB RAM, 10 GiB Disk; beim ersten Start lädt die VM das Modell (2,5 GB) aus dem Internet" : "Bedarf: 2 vCPU, 4 GiB RAM, 10 GiB Disk; beim ersten Start Internetzugang für die Paketquellen"];
      lines.forEach((t) => facts.appendChild(el("li", "", t)));
      box.appendChild(facts);
      if (f.sha256) { const c = el("p", "note", "SHA-256: "); const code = el("code", "", f.sha256); code.style.wordBreak = "break-all"; c.appendChild(code); box.appendChild(c); }
      const row = el("div", "row");
      [["Herunterladen (OVA)", "api/appliance-download?file=" + encodeURIComponent(f.name), true], ["Prüfsumme", "api/appliance-download/checksum?file=" + encodeURIComponent(f.name), false]].forEach(([t, href, main]) => {
        const a = el("a", "btn" + (main ? "" : " secondary"), t); a.href = href; a.download = ""; row.appendChild(a);
      });
      box.appendChild(row); b.appendChild(box);
    });
    const g = el("div", "row"); const a = el("a", "btn secondary", "Installationsanleitung"); a.href = "api/appliance-download/guide"; a.download = ""; g.appendChild(a); b.appendChild(g);
  });
}
$("btnOffline").addEventListener("click", showOffline);

// Theme und Wechsler kommen aus dem gemeinsamen Skript nutastack-switch.js (Schlüssel nutastack_theme für alle Tools).
const SUN = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
const MOON = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
function paintTheme() { $("btnTheme").innerHTML = (document.documentElement.dataset.stackMode || 'dark') === "light" ? MOON : SUN; }
$("btnTheme").addEventListener("click", () => { const mode=document.querySelector('.suite-mode');mode.value=mode.value==='light'?'dark':'light';mode.dispatchEvent(new Event('change')); paintTheme(); });
paintTheme();
function toggleSwitch() { /* der Wechsler schließt sich selbst (Escape/Klick daneben) */ }
$("btnInfo").addEventListener("click", showInfo);
$("btnTemplates").addEventListener("click", showTemplates);
$("btnTokens").addEventListener("click", showTokens);
$("btnConnect").addEventListener("click", showConnect);
$("clusterSel").addEventListener("change", (e) => {
  const value = e.target.value;
  if (value.startsWith("profile:")) {
    const profile = CLUSTER_PROFILES.find((item) => item.id === value.slice(8));
    renderClusters();
    if (profile) showConnect(profile);
    return;
  }
  setCluster(value); renderClusters(); newChat();
});
$("btnDisconnect").addEventListener("click", async () => {
  if (!clusterId || !confirm("Diese aktive Sitzung trennen? Das passwortfreie Verbindungsprofil bleibt im Dropdown gespeichert.")) return;
  try { await api("clusters/" + clusterId, { method: "DELETE" }); } catch (e) { showBanner(e.message); }
  setCluster(null);
  await loadClusters();
  newChat();
});
$("btnAudit").addEventListener("click", showAudit);
$("btnFavorites").addEventListener("click", showFavoritePicker);
$("btnSearch").addEventListener("click", showHistorySearch);
$("btnReports").addEventListener("click", showSavedReports);
$("btnTrends").addEventListener("click", showTrendReports);
$("btnSchedule").addEventListener("click", showSchedules);
$("modalClose").addEventListener("click", () => { $("modal").hidden = true; });
$("modal").addEventListener("click", (e) => { if (e.target.id === "modal" && $("modal").dataset.dismissOnOutside !== "false") $("modal").hidden = true; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") { if ($("modal").dataset.dismissOnOutside !== "false") $("modal").hidden = true; toggleSwitch(false); } });

showEmpty();
loadFavorites();
api("me")
  .then((me) => {
    ME = me;
    renderSuggestions();
    loadClusters();
    $("meta").textContent = me.user + " · " + me.info.name + " · " + (me.context_tokens / 1000).toFixed(0) + "k Kontext";
    $("telemetryModel").textContent = me.info.name;
    if (!me.appliance) api("appliance-download/status").then((st) => { if (st.available) $("btnOffline").hidden = false; }).catch(() => {});
    if (me.appliance) {  // Kunden-Appliance: kein NutaStack, kein NAI-Zähler; Modell einrichten
      $("btnAppliance").hidden = false; $("btnTokens").hidden = true;
      const sw = $("stackSwitch"); if (sw) sw.hidden = true;
      if (!me.appliance.configured) showAppliance(true);
      if (me.appliance.builtin_active) {  // eingebautes CPU-Modell: Zustand anzeigen, bis es antwortet
        const tick = async () => {
          try {
            const d = await api("appliance/builtin");
            if (d.ready) { showBanner(""); return; }
            showBanner("Eingebautes Modell: " + d.status + " (Fragen gehen erst, wenn es bereit ist)");
            setTimeout(tick, 5000);
          } catch (e) { /* kein Banner */ }
        };
        tick();
      }
    }
    if (!convId && !document.querySelector(".msg")) showEmpty();
    if (location.hash === "#info") showInfo();
    if (location.hash === "#tokens") showTokens();
    if (location.hash === "#connect") showConnect();
    if (location.hash === "#templates") showTemplates();
    return loadList();
  })
  .catch((e) => showBanner(e.message));
