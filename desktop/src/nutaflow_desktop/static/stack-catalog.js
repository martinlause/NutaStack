/* Every function of the desktop tools, once. The sidebar, the start page, the page heads and the search all read this list.
   Texts are [German, English]; the other languages come from suite-text.js. `words` are extra search terms, `next` is the function a page head leads on to. */
window.StackCatalog = [
  {
    key: 'check', name: 'NutaCheck', url: '/nutacheck/',
    groups: [
      {name: ['Prüfen', 'Check'], items: [
        {id: 'install', name: ['Neu installieren', 'New installation'], text: ['Freie Adressen, IPMI, DNS, Zeit und Netze vor der Installation prüfen.', 'Check free addresses, IPMI, DNS, time and networks before the installation.'], words: 'Installation Foundation IPMI DNS NTP VLAN Ports'},
        {id: 'update', name: ['Updaten', 'Update'], text: ['Cluster, Prism Central und LCM-Quellen vor dem Update prüfen.', 'Check the cluster, Prism Central and LCM sources before the update.'], words: 'Upgrade LCM AOS Dark Site DNS NTP Ports'},
      ]},
    ],
  },
  {
    key: 'flow', name: 'NutaFlow', url: '/nutaflow/',
    groups: [
      {name: ['Daten erfassen', 'Enter data'], items: [
        {id: 'products', next: 'network', name: ['Produkte', 'Products'], text: ['Nutanix-Produkte und Backup-Software der Umgebung auswählen.', 'Choose the Nutanix products and backup software in this environment.'], words: 'AOS AHV Prism Files NKP NAI Move ONTAP Veeam Rubrik Cohesity Backup'},
        {id: 'network', next: 'diagram', name: ['Netzwerk-Werte', 'Network values'], text: ['IPs, Subnetze, FQDNs und VLANs je Rolle eintragen.', 'Enter IPs, subnets, FQDNs and VLANs for each role.'], words: 'IP CVM AHV IPMI DNS NTP VLAN FQDN Subnet'},
        {id: 'extract', next: 'network', name: ['Aus Text übernehmen', 'Extract from text'], text: ['Mail, Fragebogen oder Excel-Mappe per KI auslesen und die Werte bestätigen.', 'Let AI read an email, questionnaire or workbook, then confirm the values.'], words: 'KI AI Mail Excel Import'},
        {id: 'pcimport', next: 'network', name: ['Prism Central Import', 'Prism Central import'], text: ['Nodes, IPs, DNS und NTP aus einem Bestandscluster übernehmen.', 'Read nodes, IPs, DNS and NTP from an existing cluster.'], words: 'Cluster Collector JSON'},
        {id: 'foundation', next: 'hardware', name: ['Foundation-Editor', 'Foundation editor'], text: ['Blöcke, Nodes und Cluster für das Imaging vorbereiten.', 'Prepare blocks, nodes and clusters for imaging.'], words: 'IPMI Imaging Nodes AOS JSON'},
      ]},
      {name: ['Planen', 'Plan'], items: [
        {id: 'diagram', next: 'rules', name: ['Flow-Diagramm', 'Flow diagram'], text: ['Verbindungen zwischen den Rollen als 2D-Karte oder 3D-Rundgang ansehen.', 'See the connections between roles as a 2D map or a 3D walkthrough.'], words: '3D 2D Ports SVG PNG'},
        {id: 'hardware', next: 'rack', name: ['Hardware und Nodes', 'Hardware and nodes'], text: ['Chassis, VLANs und IPs aller Nodes auf einer Karte ansehen.', 'See chassis, VLANs and IPs of all nodes on one map.'], words: 'Chassis Block Server'},
        {id: 'rack', next: 'review', name: ['Rack und Verkabelung', 'Racks and cabling'], text: ['Geräte platzieren, Anschlüsse prüfen und das Einbau-Handout erstellen.', 'Place devices, check ports and create the installation handout.'], words: 'Switch Port Uplink PDU Handout'},
      ]},
      {name: ['Prüfen', 'Check'], items: [
        {id: 'rules', next: 'review', name: ['Regel-Vorschau', 'Rule preview'], text: ['Alle erzeugten Firewall-Regeln filtern und nachvollziehen.', 'Filter and trace every generated firewall rule.'], words: 'Matrix Firewall Ports CSV'},
        {id: 'reconcile', next: 'review', name: ['Ist-Soll-Abgleich', 'Compare existing rules'], text: ['Das vorhandene Regelwerk des Kunden gegen die Soll-Matrix prüfen.', 'Check the customer’s current rules against the planned matrix.'], words: 'CSV Firewall Audit'},
        {id: 'flowdiscovery', next: 'rules', name: ['Flow Discovery', 'Flow Discovery'], text: ['Konfigurierte Flow-Network-Security-Policies auslesen und ansehen.', 'Read and view configured Flow Network Security policies.'], words: 'FNS Mikrosegmentierung Microsegmentation Policy'},
      ]},
      {name: ['Übergeben', 'Hand over'], items: [
        {id: 'options', next: 'review', name: ['Exportoptionen', 'Export options'], text: ['Spalten, Firewall-Hersteller und Aufbereitung der Regeln festlegen.', 'Set columns, firewall vendor and how rules are written.'], words: 'Palo Alto FortiGate Check Point Cisco Juniper'},
        {id: 'review', name: ['Prüfen und exportieren', 'Review and export'], text: ['Offene Punkte klären und Excel, Word, CSV oder HTML erzeugen.', 'Resolve open points and create Excel, Word, CSV or HTML files.'], words: 'Excel Word CSV HTML Markdown Export Download'},
      ]},
    ],
  },
  {
    key: 'doc', name: 'NutaDoc', url: '/nutadoc/',
    groups: [
      {name: ['Daten sammeln', 'Collect data'], items: [
        {id: 'prism', name: ['Prism Central dokumentieren', 'Document Prism Central'], text: ['Cluster, VMs und Netze auslesen und als Kundendokumentation ausgeben.', 'Read clusters, VMs and networks and turn them into customer documentation.'], words: 'As-Built Word PDF Bericht Report'},
        {id: 'vcenter', name: ['vCenter dokumentieren', 'Document vCenter'], text: ['Eine VMware-Umgebung auslesen und dokumentieren.', 'Read and document a VMware environment.'], words: 'VMware ESXi Migration'},
      ]},
      {name: ['Snapshots', 'Snapshots'], items: [
        {id: 'snapshot', name: ['Snapshot laden', 'Load snapshot'], text: ['Einen gespeicherten Stand als Bericht, Übergabepaket oder Excel-Inventar ausgeben.', 'Turn a saved state into a report, handover package or Excel inventory.'], words: 'JSON NutaView Excel Übergabe Handover'},
        {id: 'compare', name: ['Snapshots vergleichen', 'Compare snapshots'], text: ['Zwei Datenstände vergleichen und die Änderungen sehen.', 'Compare two states and see what changed.'], words: 'Diff'},
      ]},
      {name: ['Kennenlernen', 'Explore'], items: [
        {id: 'demo', name: ['Demo-Doku', 'Demo document'], text: ['Ein vollständiges Beispiel mit erfundenen Daten und allen Kapiteln ansehen und exportieren.', 'View and export a complete example with invented data and every chapter.'], words: 'Beispiel Muster Vorschau example sample preview'},
      ]},
      {name: ['Automatik', 'Automation'], items: [
        {id: 'auto', name: ['Automatisch dokumentieren', 'Document automatically'], text: ['Die Umgebung nach Plan erfassen, Änderungen verfolgen und das Dokument aktuell halten.', 'Collect the environment on a schedule, follow changes and keep the document up to date.'], words: 'Zeitplan nächtlich Verlauf Historie schedule history Timeline'},
      ]},
    ],
  },
  {
    key: 'api', name: 'NutAPI', url: '/nutapi/',
    groups: [
      {name: ['Abfragen', 'Queries'], items: [
        {id: 'simulation', url: '/nutapi/', name: ['Abfrage simulieren', 'Simulate a query'], text: ['Einen API-Aufruf mit Beispieldaten bauen und als Code kopieren.', 'Build an API call with sample data and copy it as code.'], words: 'cURL Python PowerShell REST v4'},
        {id: 'live', url: '/nutapi/live/', name: ['Live abfragen', 'Query live'], text: ['Prism Central nur lesend abfragen und das Ergebnis als Excel, CSV oder JSON speichern.', 'Query Prism Central read-only and save the result as Excel, CSV or JSON.'], words: 'REST v4 Export'},
      ]},
    ],
  },
  {
    key: 'llm', name: 'NutaLLM', url: '/nutallm/',
    groups: [
      {name: ['Fragen', 'Ask'], items: [
        {id: 'new', button: 'newChat', name: ['Neues Gespräch', 'New conversation'], text: ['Eine Frage zu Nutanix, deinem Cluster oder vCenter stellen.', 'Ask about Nutanix, your cluster or vCenter.'], words: 'Chat KI AI Support'},
        {id: 'connect', button: 'btnConnect', name: ['Cluster verbinden', 'Connect a cluster'], text: ['Prism Central oder vCenter für Fragen an die eigene Umgebung verbinden.', 'Connect Prism Central or vCenter to ask about your own environment.'], words: 'Prism vCenter Login'},
        {id: 'history', button: 'btnSearch', name: ['Verlauf', 'History'], text: ['Frühere Gespräche nach VM, Alarm oder KB-Nummer durchsuchen.', 'Search past conversations for a VM, alert or KB number.'], words: 'Suche Search'},
      ]},
      {name: ['Wiederverwenden', 'Reuse'], items: [
        {id: 'templates', button: 'btnTemplates', name: ['Vorlagen', 'Templates'], text: ['Feste Verfahren für wiederkehrende Nutanix-Aufgaben starten.', 'Start fixed procedures for recurring Nutanix tasks.'], words: 'Prompt Health-Check'},
        {id: 'favorites', button: 'btnFavorites', name: ['Favoriten', 'Favorites'], text: ['Gespeicherte Schnellabfragen starten.', 'Start your saved quick queries.'], words: 'Schnellabfragen Quick'},
        {id: 'schedules', button: 'btnSchedule', name: ['Zeitpläne', 'Schedules'], text: ['Berichtsvorlagen mit Rhythmus speichern und von Hand starten.', 'Save report templates with an interval and start them by hand.'], words: 'Report täglich daily'},
      ]},
      {name: ['Auswerten', 'Evaluate'], items: [
        {id: 'reports', button: 'btnReports', name: ['Berichte', 'Reports'], text: ['Gespeicherte Betriebsberichte als CSV, Markdown oder PDF ausgeben.', 'Export saved operations reports as CSV, Markdown or PDF.'], words: 'PDF Markdown Export'},
        {id: 'trends', button: 'btnTrends', name: ['Trends', 'Trends'], text: ['Die Belegung aus gespeicherten Health-Checks vergleichen.', 'Compare usage across saved health checks.'], words: 'Kapazität Capacity'},
        {id: 'audit', button: 'btnAudit', name: ['Protokoll', 'Log'], text: ['Angefragte Änderungen und deine Freigaben nachsehen.', 'See requested changes and your approvals.'], words: 'Audit'},
        {id: 'tokens', button: 'btnTokens', name: ['Token-Verbrauch', 'Token usage'], text: ['Verbrauch und Geschwindigkeit des Modells ansehen.', 'See model usage and speed.'], words: 'Kosten Cost'},
      ]},
    ],
  },
];
