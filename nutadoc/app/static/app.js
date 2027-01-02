// NutaDoc frontend -- Phase 4 (see docs/phasenplan.md). Plain Alpine.js component,
// no build step. Talks only to the JSON API already built in Phases 1-3; renders
// nothing server-side beyond the initial HTML shell.

const NUTADOC_RUNTIME = typeof window === "undefined" ? globalThis : window;
const NUTADOC_HELPER_BASE = (NUTADOC_RUNTIME.NUTADOC_HELPER_BASE || "").replace(/\/$/, "");
let nutadocSessionToken = "";

function apiUrl(path) {
  const normalized = String(path).replace(/^\//, "");
  return NUTADOC_HELPER_BASE ? `${NUTADOC_HELPER_BASE}/${normalized}` : normalized;
}

function apiFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (nutadocSessionToken) headers["X-NutaDoc-Session"] = nutadocSessionToken;
  return NUTADOC_RUNTIME.fetch(apiUrl(path), { ...options, headers });
}

const STEP_LABELS = {
  entry: "Start",
  connect: "Verbinden",
  scope: "Umfang",
  collecting: "Sammeln",
  review: "Ergebnis",
};

const COLLECTOR_LABELS = {
  clustermgmt: "Cluster / Hosts / Storage",
  networking: "Netzwerk",
  "infrastructure-policies": "Affinity, Protection Policies und Recovery Plans",
  licensing: "Lizenzen",
  vmm: "VMs",
  authentication: "Authentifizierung",
  alerts: "Alarmierung",
  governance: "Kategorien, Flow-Regeln und Files",
  security: "Sicherheit und Härtung",
  health: "Gesundheit und offene Alarme",
  platforms: "Kubernetes, Volumes und Objects",
  ndb: "Datenbanken (NDB)",
  // vCenter (VMware) collectors, see app/collectors/vmware/orchestrator.py
  appliance: "vCenter-Appliance",
  topology: "Datacenter / Cluster / Hosts",
  storage: "Datastores",
  networks: "Netzwerke",
  tags: "Tags und Kategorien",
  vms: "VMs",
};

// Report chapters per platform (ids = Section ids of app/renderers/report.py and
// app/renderers/vmware_report.py).
const NUTANIX_SECTION_OPTIONS = [
  ["aenderungen", "Änderungen seit Übergabe (mit Ausgangssnapshot)"],
  ["dokumentsteuerung", "Dokumentsteuerung und Freigabe"],
  ["entscheidungen", "Designentscheidungen"],
  ["cluster-steckbriefe", "Cluster Steckbriefe"],
  ["kapazitaet-resilienz", "Kapazität und Resilienz"],
  ["cluster", "Clusterkonfiguration"],
  ["prism-central", "Prism Central"],
  ["software", "Softwarestände"],
  ["netzwerk", "Netzwerk"],
  ["storage", "Storage"],
  ["files", "Nutanix Files"],
  ["volumes", "Nutanix Volumes"],
  ["objects", "Nutanix Objects"],
  ["kubernetes", "Kubernetes"],
  ["datenbanken", "Datenbanken (NDB)"],
  ["datensicherung", "Datensicherung"],
  ["sicherheit", "Sicherheit und Härtung"],
  ["auth", "Authentifizierung"],
  ["notifications", "SNMP und SMTP"],
  ["alerts", "Alarme und Gesundheit"],
  ["lizenzen", "Lizenzen"],
  ["vms", "VM Inventar"],
  ["categories", "Prism Kategorien"],
  ["versionsabweichungen", "Versionsabweichungen"],
  ["massnahmen", "Maßnahmenplan"],
  ["betriebspruefungen", "Betriebsprüfungen"],
  ["betriebshandbuch", "Betriebshandbuch"],
  ["datenqualitaet", "Datenqualität und Nachvollziehbarkeit"],
  ["hosts", "Anhang Hardwareinventar"],
  ["disk-inventar", "Anhang Diskinventar"],
  ["begriffe", "Anhang Begriffe und Leseschlüssel"],
  ["plattform-firewall", "Infrastruktur und Firewallregeln"],
  ["flow", "Flow Network Security und Mikrosegmentierung"],
];

const VMWARE_SECTION_OPTIONS = [
  ["aenderungen","Änderungen seit Übergabe"],
  ["vcenter", "vCenter Server"],
  ["infrastruktur", "Infrastruktur"],
  ["clusterkonfig", "Clusterkonfiguration"],
  ["host-hardware", "Host-Hardware"],
  ["storage", "Storage"],
  ["netzwerk", "Netzwerk"],
  ["vswitch", "Virtuelle Switches und VLANs"],
  ["vms", "Virtuelle Maschinen"],
  ["tags", "Tags und Kategorien"],
  ["lizenzen", "Lizenzen"],
  ["zugriff", "Rollen und Berechtigungen"],
  ["alarme", "Aktive Alarme"],
  ["massnahmen", "Maßnahmenplan"],
  ["betriebshandbuch", "Betriebshandbuch"],
  ["datenqualitaet", "Datenqualität und Nachvollziehbarkeit"],
  ["vm-disks", "Anhang VM-Disks"],
  ["vm-nics", "Anhang VM-Netzwerkkarten"],
  ["host-netzwerk", "Anhang Host-Netzwerk und Storage-Adapter"],
];
const VMWARE_PROFILES = {
  compact: ["vcenter", "infrastruktur", "clusterkonfig", "alarme", "massnahmen", "datenqualitaet"],
  handover: ["vcenter", "infrastruktur", "clusterkonfig", "host-hardware", "storage", "netzwerk", "vswitch", "vms", "tags", "lizenzen", "zugriff", "alarme", "massnahmen", "betriebshandbuch", "datenqualitaet"],
};

const STEP_ORDER = ["entry", "connect", "scope", "collecting", "review"];

const jsonRequest = (method, body) => ({method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
async function readJson(response, fallback) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : fallback);
  return body;
}

// Text proposals of a language model and the reasons behind design decisions.
const TEXT_HELP = {
  aiReady: false,
  aiSuite: false,
  aiName: "",
  aiBusy: false,
  aiError: "",
  aiTarget: "",
  aiLabel: "",
  aiRequest: null,
  aiAnswer: "",
  decisionItems: [],
  decisionsBusy: false,

  async loadTextHelp() {
    try {
      const body = await readJson(await apiFetch("api/texts/available"), "");
      this.aiReady = body.available;
      this.aiSuite = true;
      this.aiName = [body.provider, body.model].filter(Boolean).join(" · ");
    } catch (e) {
      // NutaDoc on its own has no AI connection: the buttons stay hidden
    }
  },

  // First show what would be sent, then send it on a second click.
  async prepareText(target, label) {
    this.aiTarget = target;
    this.aiLabel = label;
    this.aiRequest = null;
    this.aiAnswer = "";
    this.aiError = "";
    this.$refs.aiDialog.showModal();
    try {
      this.aiRequest = await readJson(await apiFetch("api/export/suggestion", jsonRequest("POST", {...this._exportBody(), baseline: null, target})), "Die Anfrage konnte nicht vorbereitet werden.");
    } catch (e) {
      this.aiError = String(e.message || e);
    }
  },

  async sendText() {
    const request = this.aiRequest, target = this.aiTarget;
    this.aiBusy = true;
    this.aiError = "";
    try {
      const body = await readJson(await apiFetch("api/texts/suggest", jsonRequest("POST", {messages: request.messages})), "Das KI-Modell hat nicht geantwortet.");
      if (target !== this.aiTarget || request !== this.aiRequest) return;
      this.aiAnswer = body.text.replace(/Object-\d{4,}/g, alias => request.names[alias] || alias);
    } catch (e) {
      this.aiError = String(e.message || e);
    } finally {
      this.aiBusy = false;
    }
  },

  useText() {
    const text = this.aiAnswer.trim();
    if (this.aiTarget.startsWith("decision:")) {
      const item = this.decisionItems.find(d => d.id === this.aiTarget.slice(9));
      if (item) {
        item.reason = text;
        this.saveDecision(item);
      }
    } else {
      this.snapshot.metadata[this.aiTarget] = text;
    }
    this.reportPreview = "";
    this.$refs.aiDialog.close();
  },

  async loadDecisions() {
    if (!this.snapshot || this.isVmware()) return;
    this.decisionsBusy = true;
    try {
      this.decisionItems = await readJson(await apiFetch("api/export/decisions", jsonRequest("POST", {...this._exportBody(), baseline: null})), "Entscheidungen konnten nicht geladen werden.");
    } catch (e) {
      this.error = String(e.message || e);
    } finally {
      this.decisionsBusy = false;
    }
  },

  saveDecision(item) {
    const reasons = {...(this.snapshot.metadata.decision_reasons || {})};
    if (item.reason.trim()) reasons[item.id] = item.reason.trim();
    else delete reasons[item.id];
    this.snapshot.metadata.decision_reasons = reasons;
    this.reportPreview = "";
  },
};

// Scheduled collections with a history.
const AUTOMATION = {
  autoAvailable: false,
  autoPersistent: false,
  autoItems: [],
  autoPicked: {},
  autoLogin: {},
  autoRemember: false,
  autoBusy: false,
  autoError: "",
  autoDone: "",
  autoPlan: {every: "day", weekday: 0, time: "02:00", keep: 60},
  _autoTimer: null,

  async loadAutomation() {
    try {
      const body = await readJson(await apiFetch(`api/watch?language=${this.reportLanguage}`), "Die Zeitpläne konnten nicht geladen werden.");
      this.autoAvailable = body.available;
      this.autoPersistent = body.persistent;
      this.autoItems = body.watches;
      for (const item of body.watches) this.autoLogin[item.id] ||= {username: item.username, password: "", remember: body.persistent};
    } catch (e) {
      if (this.step === "auto") this.autoError = String(e.message || e);
    }
    clearTimeout(this._autoTimer);
    if (this.step === "auto") this._autoTimer = setTimeout(() => this.loadAutomation(), this.autoItems.some(i => i.busy) ? 2000 : 30000);
  },

  goAutomation() {
    this.step = "auto";
    this.error = null;
    this.autoError = "";
    this.loadAutomation();
  },

  _plan(plan) {
    const [hour, minute] = plan.time.split(":").map(Number);
    return {
      every: plan.every, weekday: Number(plan.weekday), hour: hour || 0, minute: minute || 0, keep: Math.min(400, Math.max(2, Number(plan.keep) || 60)),
      zone: Intl.DateTimeFormat().resolvedOptions().timeZone || "", offset_minutes: -new Date().getTimezoneOffset(),
      collect_vms: plan.collect_vms ?? true, paused: !!plan.paused,
    };
  },

  async _auto(path, options, fallback) {
    this.autoBusy = true;
    this.autoError = "";
    this.autoDone = "";
    try {
      const response = await apiFetch(`api/watch${path}`, options);
      if (response.status === 204) return true;
      return await readJson(response, fallback);
    } catch (e) {
      this.autoError = String(e.message || e);
      return null;
    } finally {
      this.autoBusy = false;
      this.loadAutomation();
    }
  },

  async createAutomation() {
    const {snapshot, options} = this._exportBody();
    const made = await this._auto("", jsonRequest("POST", {
      plan: this._plan({...this.autoPlan, collect_vms: !!snapshot.vms.length}), snapshot, options, remember: this.autoRemember,
    }), "Der Zeitplan konnte nicht angelegt werden.");
    if (made) this.autoDone = made.id;
  },

  async updateAutomationTexts(item) {
    const {snapshot, options} = this._exportBody();
    if (await this._auto(`/${item.id}/texts`, jsonRequest("PUT", {metadata: snapshot.metadata, options}), "Die Texte konnten nicht übernommen werden.")) this.autoDone = item.id;
  },

  autoMatches() {
    return this.autoItems.filter(item => item.name === this.snapshot?.metadata.customer_name);
  },

  autoPause(item) {
    return this._auto(`/${item.id}/plan`, jsonRequest("PUT", {...item.plan, paused: !item.plan.paused}), "Der Zeitplan konnte nicht geändert werden.");
  },

  autoRun(item) {
    return this._auto(`/${item.id}/run`, {method: "POST"}, "Die Erfassung konnte nicht gestartet werden.");
  },

  async autoSignIn(item) {
    const login = this.autoLogin[item.id];
    if (await this._auto(`/${item.id}/login`, jsonRequest("PUT", login), "Das Passwort konnte nicht übernommen werden.")) login.password = "";
  },

  autoRemove(item) {
    if (confirm(NUTADOC_RUNTIME.suiteText?.("Zeitplan und alle gespeicherten Stände löschen?", "Delete the schedule and all stored states?") || "Zeitplan und alle gespeicherten Stände löschen?")) return this._auto(`/${item.id}`, {method: "DELETE"}, "Der Zeitplan konnte nicht gelöscht werden.");
  },

  autoDate(iso) {
    return iso ? new Date(iso).toLocaleString([], {dateStyle: "medium", timeStyle: "short"}) : "–";
  },

  autoRuns(item) {
    return item.runs.slice(-60);
  },

  autoRunOf(item) {
    const runs = this.autoRuns(item);
    return runs.find(r => r.at === this.autoPicked[item.id]) || [...runs].reverse().find(r => r.items.length) || runs[runs.length - 1];
  },

  autoBar(item, run) {
    const total = r => r.added + r.changed + r.removed;
    const most = Math.max(1, ...this.autoRuns(item).map(total));
    return total(run) ? Math.max(9, 100 * Math.sqrt(total(run) / most)) : 0;
  },

  autoLatest(item) {
    return [...item.runs].reverse().find(r => r.file);
  },

  autoLink(item, kind, run = null) {
    return apiUrl(`api/watch/${item.id}/document.${kind}${run ? `?file=${encodeURIComponent(run.file)}` : ""}`);
  },

  async autoOpen(item, run = null) {
    const body = await this._auto(`/${item.id}/snapshot${run ? `?file=${encodeURIComponent(run.file)}` : ""}`, {}, "Dieser Stand konnte nicht geöffnet werden.");
    if (!body) return;
    this.platform = "nutanix";
    this.snapshot = this._withDefaults(body.snapshot);
    this._syncReportScope();
    this.reportBaseline = body.baseline;
    this.reportBaselineName = body.baseline ? new Date(body.baseline.metadata.created_at).toLocaleDateString() : "";
    this.reportPreview = "";
    this.reviewTab = "document";
    this.jobId = null;
    this.step = "review";
    await this.inspectReport(true);
  },
};

// The built-in example: a fictitious customer with every chapter filled, see app/demo.
const DEMO = {
  demo: "", // platform of the open example
  demoBusy: false,
  _demoRequest: 0,
  _reportBeforeDemo: null,

  async openDemo(platform) {
    this.reset();
    const request = ++this._demoRequest;
    this.demoBusy = true;
    try {
      const body = await readJson(await apiFetch(`api/demo/${platform}`), "Die Demo-Doku konnte nicht geladen werden.");
      if (request !== this._demoRequest) return;
      this._reportBeforeDemo = {platform: this._reportPlatform, profile: this.reportProfile, sections: [...this.reportSections]};
      this.snapshot = this._withDefaults(body.snapshot);
      this.demo = platform;
      this._syncReportScope();
      this.reportProfile = "complete";
      this.applyReportProfile();
      this.reportBaseline = body.baseline;
      this.reportBaselineName = new Date(body.baseline.metadata.created_at).toLocaleDateString();
      this.step = "review";
      await this.inspectReport(true);
      if (request === this._demoRequest) await this.previewDocument();
    } catch (e) {
      if (request === this._demoRequest) this.error = String(e.message || e);
    } finally {
      if (request === this._demoRequest) this.demoBusy = false;
    }
  },

  // The example shows all chapters. The person's own choice comes back afterwards.
  _closeDemo() {
    ++this._demoRequest;
    this.demoBusy = false;
    this.demo = "";
    const before = this._reportBeforeDemo;
    if (!before) return;
    this._reportBeforeDemo = null;
    this._reportPlatform = before.platform;
    this.reportSectionOptions = before.platform === "vmware" ? VMWARE_SECTION_OPTIONS : NUTANIX_SECTION_OPTIONS;
    this.reportProfile = before.profile;
    this.reportSections = before.sections;
  },
};

function nutadocApp() {
  return {
    ...TEXT_HELP,
    ...AUTOMATION,
    ...DEMO,
    step: "entry",
    error: null,
    standaloneHtml: !!NUTADOC_RUNTIME.NUTADOC_STANDALONE_HTML,
    // Set only by the "render-only" Standalone build (packaging/build_standalone_html.py's
    // `render_only=True`) -- that variant is meant to run on a machine with no need to ever
    // reach Prism Central itself (the customer-site Collect step already happened separately
    // via nutadoc-collect, see docs/pc-collector.md); hides the "connect" entry point so the
    // UI only offers loading/comparing an already-collected snapshot.
    renderOnly: !!NUTADOC_RUNTIME.NUTADOC_RENDER_ONLY,
    helperOnline: null,

    // "nutanix" (Prism Central) or "vmware" (vCenter) -- what the connect/collect steps talk to.
    // Once a snapshot is loaded, isVmware() follows the snapshot's own `platform` field instead.
    platform: "nutanix",
    _reportPlatform: "nutanix", // platform the chapter list currently belongs to

    // connect form
    host: "",
    username: "",
    password: "",
    cvmCliUsername: "",
    cvmCliPassword: "",
    ndbHost: "",
    ndbUsername: "",
    ndbPassword: "",
    verifySsl: false,
    connecting: false,
    pcVersion: null,
    clusterCount: null,

    // scope form
    customerName: "",
    createdBy: "",
    collectVms: false,
    auditMode: false,

    // Phase 3b: NutaFlow-Integration (nur server-Modus, siehe app/api/nutaflow.py)
    nutaflowAvailable: false,
    nutaflowProjects: [],
    nutaflowProjectId: "",
    nutaflowError: null,
    pendingNutaflowData: null,
    _nutaflowFetch: null,

    // collection progress
    jobId: null,
    total: 0,
    completed: [],
    collectorSteps: [],

    // result
    snapshot: null,
    reviewTab: "document",
    reportPreview: "",
    previewBusy: false,
    nutaflowBusy: false,
    _nutaflowRequestId: 0,
    starting: false,

    // Phase 6: Export
    exporting: false,
    reportBaseline: null,
    reportBaselineName: "",
    baselineBusy: false,
    _baselineRequestId: 0,
    reportProfile: "handover",
    reportLanguage: "de",
    wordLayout: "standard",
    wordTemplateBase64: null,
    wordTemplateName: "",
    includeTopology: true,
    accentColor: "",
    logoBase64: "",
    includeStorageDiagram: true,
    operationalRules: ["ha", "uplink", "capacity", "pc_backup", "recovery"],
    operationalMinUplinks: 2,
    operationalCapacityThreshold: 80,
    operationalRequireRecovery: false,
    operationalRequireProtection: false,
    driftIgnoredFields: "",
    actionItems: [],
    actionItemsBusy: false,
    reportSections: [
      "dokumentsteuerung", "cluster-steckbriefe", "kapazitaet-resilienz", "cluster", "prism-central", "software", "netzwerk",
      "storage", "files", "volumes", "objects", "kubernetes", "datenbanken", "datensicherung", "sicherheit", "entscheidungen", "auth", "notifications", "alerts",
      "lizenzen", "versionsabweichungen", "massnahmen", "betriebshandbuch", "datenqualitaet", "plattform-firewall", "flow",
      "betriebspruefungen",
    ],
    reportSectionOptions: NUTANIX_SECTION_OPTIONS,

    // Phase 10: Feature-Request-Board (nur server-Modus mit DB, siehe
    // app/api/feature_requests.py)
    frAvailable: false,
    frUser: null,
    frOpen: false,
    frItems: [],
    frText: "",
    frBusy: false,
    frError: null,

    // Phase 10: NutaStack-Toolwechsler
    stackSwitchOpen: false,

    // Phase 7: Snapshot-Vergleich
    compareBefore: null,
    compareAfter: null,
    compareBeforeName: "",
    compareAfterName: "",
    extraIgnoredFields: "",
    diffResult: null,
    diffError: null,
    comparing: false,

    // Phase 5: Textbausteine
    library: [],
    previewChapters: null,
    previewError: null,

    async waitForHelper() {
      this.helperOnline = null;
      for (let attempt = 0; attempt < 60; attempt += 1) {
        try {
          const health = await apiFetch("healthz");
          if (health.ok) {
            this.helperOnline = true;
            return true;
          }
        } catch (e) {
          // A frozen first start can need several seconds to unpack. Retry below.
        }
        await new Promise((resolve) => setTimeout(resolve, 1000));
      }
      this.helperOnline = false;
      return false;
    },

    async init() {
      if (this.standaloneHtml) {
        if (!(await this.waitForHelper())) return;
      }
      try {
        const resp = await apiFetch("api/prism/status");
        const body = await resp.json();
        if (body) {
          this.pcVersion = body.pc_version;
          this.clusterCount = body.clusters.length;
        }
      } catch (e) {
        // no active session yet -- not an error, just start from the entry step
      }
      this.loadTextHelp();
      this.loadAutomation();
      try {
        const resp = await apiFetch("api/textblocks/library");
        this.library = await resp.json();
      } catch (e) {
        // library is optional -- the review step still works without it
      }
      try {
        const resp = await apiFetch("api/nutaflow/available");
        const body = await resp.json();
        this.nutaflowAvailable = !!body.available;
        if (this.nutaflowAvailable) {
          const projectsResp = await apiFetch("api/nutaflow/projects");
          if (!projectsResp.ok) throw new Error("NutaFlow-Projektliste nicht erreichbar.");
          this.nutaflowProjects = await projectsResp.json();
          const project=(await NUTADOC_RUNTIME.StackWorkspace?.state)?.active;
          if(project && !this.nutaflowProjectId && this.nutaflowProjects.some(p=>p.id===project.id))
            this.nutaflowProjectId=project.id;
        }
      } catch (e) {
        this.nutaflowError = "NutaFlow-Projekte konnten nicht geladen werden. Dateiimport ist weiterhin möglich.";
      }
      try {
        const resp = await apiFetch("api/feature-requests/available");
        const body = await resp.json();
        this.frAvailable = !!body.available;
        this.frUser = body.username || null;
      } catch (e) {
        // not available (standalone/oss, server without DB) -- button stays hidden
      }
    },

    async frOpenBoard() {
      this.frOpen = true;
      this.frError = null;
      try {
        const resp = await apiFetch("api/feature-requests");
        if (!resp.ok) throw new Error("Board nicht erreichbar (" + resp.status + ")");
        this.frItems = await resp.json();
      } catch (e) {
        this.frError = e.message;
      }
    },

    async frSubmit() {
      const text = this.frText.trim();
      if (!text) return;
      this.frBusy = true;
      this.frError = null;
      try {
        const resp = await apiFetch("api/feature-requests", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
        });
        if (!resp.ok) {
          const body = await resp.json().catch(() => ({}));
          throw new Error(body.detail || "Einreichen fehlgeschlagen (" + resp.status + ")");
        }
        this.frText = "";
        await this.frOpenBoard();
      } catch (e) {
        this.frError = e.message;
      } finally {
        this.frBusy = false;
      }
    },

    async frDelete(id) {
      if (!confirm("Feature Request wirklich löschen?")) return;
      try {
        const resp = await apiFetch(`api/feature-requests/${id}`, { method: "DELETE" });
        if (!resp.ok && resp.status !== 204) {
          throw new Error("Löschen fehlgeschlagen (" + resp.status + ")");
        }
        await this.frOpenBoard();
      } catch (e) {
        this.frError = e.message;
      }
    },

    frFormatDate(iso) {
      return new Date(iso).toLocaleString("de-DE");
    },

    formatDateTime(iso) {
      return iso ? new Date(iso).toLocaleString("de-DE") : "–";
    },

    stepLabel(s) {
      return STEP_LABELS[s] || s;
    },

    stepDone(s) {
      return STEP_ORDER.indexOf(s) < STEP_ORDER.indexOf(this.step);
    },

    collectorLabel(name) {
      return COLLECTOR_LABELS[name] || name;
    },

    expectedPsuSlots(host) {
      const reported = (host.power_supplies || []).length;
      if (reported) return reported;
      return String(host.model || "").trim().toUpperCase().startsWith("NX-") ? 2 : 0;
    },

    goEntry() {
      this.step = "entry";
      this.error = null;
    },

    goCompare() {
      this.step = "compare";
      this.error = null;
    },

    goConnect(platform) {
      if (platform) {
        this.platform = platform;
        this.collectVms = platform === "vmware"; // VMs are core to a vCenter document
        this.pcVersion = null;
        this.clusterCount = null;
      }
      this.step = "connect";
      this.error = null;
    },

    isVmware() {
      return this.snapshot ? this.snapshot.platform === "vmware" : false;
    },

    _collectionBase() {
      return this.platform === "vmware" ? "api/vmware/collection" : "api/collection";
    },

    // Report chapter list/profile follow the platform of the loaded snapshot. Only reset when
    // the platform actually changes, so a Nutanix user's own chapter selection is never touched.
    _syncReportScope() {
      const platform = this.isVmware() ? "vmware" : "nutanix";
      if (platform === this._reportPlatform) return;
      this._reportPlatform = platform;
      this.reportSectionOptions = platform === "vmware" ? VMWARE_SECTION_OPTIONS : NUTANIX_SECTION_OPTIONS;
      this.applyReportProfile();
    },

    async submitConnect() {
      this.error = null;
      this.connecting = true;
      try {
        const resp = await apiFetch(this.platform === "vmware" ? "api/vmware/connect" : "api/prism/connect", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            host: this.host,
            username: this.username,
            password: this.password,
            cvm_cli_username: this.cvmCliUsername || null,
            cvm_cli_password: this.cvmCliPassword || null,
            ndb_host: this.ndbHost || null,
            ndb_username: this.ndbUsername || null,
            ndb_password: this.ndbPassword || null,
            verify_ssl: this.verifySsl,
          }),
        });
        const body = await resp.json();
        if (!resp.ok) {
          this.error = body.detail || "Verbindung fehlgeschlagen.";
          return;
        }
        nutadocSessionToken = resp.headers.get("X-NutaDoc-Session") || "";
        this.pcVersion = body.pc_version || body.vcenter_version;
        this.clusterCount = body.clusters.length;
        this.password = ""; // never keep credentials in memory longer than needed
        this.cvmCliPassword = "";
        this.cvmCliUsername = "";
        this.ndbPassword = "";
        this.step = "scope";
      } catch (e) {
        this.error = "Netzwerkfehler: " + e;
      } finally {
        this.connecting = false;
      }
    },

    async submitScope() {
      if (this.starting) return;
      this.starting = true;
      this.error = null;
      try {
        const resp = await apiFetch(`${this._collectionBase()}/start`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            customer_name: this.customerName,
            created_by: this.createdBy,
            collect_vms: this.collectVms,
            audit_mode: this.platform === "nutanix" && this.auditMode,
          }),
        });
        const body = await resp.json();
        if (!resp.ok) {
          this.error = body.detail || "Sammeln konnte nicht gestartet werden.";
          return;
        }
        this.jobId = body.job_id;
        this.total = body.total;
        this.collectorSteps = body.steps;
        this.completed = [];
        this.step = "collecting";
        // Runs in parallel with collection -- pollStatus() awaits this same promise
        // before finishing, so a slow NutaFlow response can't be missed.
        this._nutaflowFetch = this.platform === "vmware" ? null : this.fetchNutaflowData();
        this.pollStatus();
      } catch (e) {
        this.error = "Netzwerkfehler: " + e;
      } finally {
        this.starting = false;
      }
    },

    async pollStatus() {
      try {
        const resp = await apiFetch(`${this._collectionBase()}/${this.jobId}/status`);
        const body = await resp.json();
        if (!resp.ok) throw new Error(body.detail || "Sammlungsstatus nicht erreichbar.");
        this.completed = body.completed;
        if (body.status === "running") {
          setTimeout(() => this.pollStatus(), 1000);
          return;
        }
        if (body.status === "failed") {
          this.error = body.error_message || "Sammeln fehlgeschlagen.";
          return;
        }
        const snapshotResp = await apiFetch(`${this._collectionBase()}/${this.jobId}/snapshot`);
        if (!snapshotResp.ok) throw new Error("Snapshot konnte nicht geladen werden.");
        this.snapshot = this._withDefaults(await snapshotResp.json());
        if (this._nutaflowFetch) {
          await this._nutaflowFetch; // wait for a still-running NutaFlow fetch
        }
        if (this.pendingNutaflowData && !this.isVmware()) {
          this.snapshot.nutaflow = this.pendingNutaflowData;
        }
        this._syncReportScope();
        this.step = "review";
        await this.inspectReport(true);
      } catch (e) {
        this.error = "Netzwerkfehler: " + e;
      }
    },

    async fetchNutaflowData(attach = false) {
      const requestId = ++this._nutaflowRequestId;
      const projectId = this.nutaflowProjectId;
      this.nutaflowError = null;
      this.pendingNutaflowData = null;
      this.nutaflowBusy = !!projectId;
      if (!projectId) return;
      try {
        const resp = await apiFetch(`api/nutaflow/projects/${encodeURIComponent(projectId)}`);
        const body = await resp.json();
        if (!resp.ok) throw new Error(body.detail || "NutaFlow-Projekt konnte nicht geladen werden.");
        if (requestId !== this._nutaflowRequestId) return;
        this.pendingNutaflowData = body;
        if (attach && this.snapshot) {
          this.snapshot.nutaflow = body;
          if(NUTADOC_RUNTIME.StackWorkspace){
            await NUTADOC_RUNTIME.StackWorkspace.save(projectId);
            window.dispatchEvent(new CustomEvent('stack-project',{detail:projectId}));
          }
          this.reportPreview = "";
        }
      } catch (e) {
        if (requestId === this._nutaflowRequestId) this.nutaflowError = String(e.message || e);
      } finally {
        if (requestId === this._nutaflowRequestId) this.nutaflowBusy = false;
      }
    },

    async importNutaflow(event) {
      const file = event.target.files[0];
      if (!file || !this.snapshot) return;
      const requestId = ++this._nutaflowRequestId;
      this.nutaflowBusy = true;
      this.nutaflowError = null;
      try {
        const payload = JSON.parse(await file.text());
        const resp = await apiFetch("api/nutaflow/import", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify(payload),
        });
        const result = await resp.json();
        if (!resp.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Ungültige NutaFlow-Datei.");
        if (requestId !== this._nutaflowRequestId || !this.snapshot) return;
        if (result.kind === "flow" && this.snapshot.nutaflow) {
          const previous = this.snapshot.nutaflow;
          for (const key of Object.keys(result.data)) {
            if (key.startsWith("flow_")) previous[key] = result.data[key];
          }
          previous.warnings = [...(previous.warnings || []).filter(w => !w.includes("Flow-")), ...(result.data.warnings || [])];
        } else {
          this.snapshot.nutaflow = result.data;
        }
        this.nutaflowProjectId = "";
        this.pendingNutaflowData = null;
        this.reportPreview = "";
      } catch (e) {
        this.nutaflowError = String(e.message || e);
      } finally {
        this.nutaflowBusy = false;
        event.target.value = "";
      }
    },

    maskExport:false,
    extraMasks:"",
    reviewEvidence:{},
    changeGroups:[],
    excludedChanges:[],
    reviewGeneration:0,
    reviewedCopy:"",previewInput:"",
    async inspectReport(reset=false){
      const generation=++this.reviewGeneration;
      if(reset){this.excludedChanges=[];this.changeGroups=[];}
      this.reportPreview="";
      this.reviewedCopy="";
      if(!this.snapshot)return;
      try{
        const response=await apiFetch("api/export/review",{method:"POST",
          headers:{"Content-Type":"application/json"},body:JSON.stringify(this._exportBody())});
        if(!response.ok)throw Error('Bericht konnte nicht geprüft werden.');
        const data=await response.json();
        if(generation!==this.reviewGeneration)return;
        this.reviewEvidence=data.status;
        this.changeGroups=data.groups;
      }catch(error){this.error=error.message;}
    },
    inventoryStatus(){
      const s=this.snapshot;
      if(!s)return [];
      const sources={
        "cluster-steckbriefe":"clusters", cluster:"clusters",hosts:"clusters",vms:"vms",
        "vm-disks":"vms","vm-nics":"vms",infrastruktur:"clusters",clusterkonfig:"clusters",
        "host-hardware":"hosts","host-netzwerk":"hosts",vcenter:"vcenter",vswitch:"distributed_switches",
        tags:"tags",alarme:"alarms",zugriff:"roles",lizenzen:"licenses",netzwerk:"networks",storage:"datastores",
        "plattform-firewall":"nutaflow",flow:"security_policies","kapazitaet-resilienz":"clusters"
      };
      return this.reportSectionOptions.map(([id,label])=>{
        const key=sources[id];
        const run=s.collection_runs?.find(r=>r.collector===key||r.collector===id);
        let status=this.reviewEvidence[id];
        if(!this.reportSections.includes(id))status='Bewusst ausgelassen';
        else if(id==='aenderungen')status=this.reportBaseline?'Vergleich aktiv':'Ausgangssnapshot fehlt';
        else if(!status && run?.status==='not_requested')status='Nicht abgefragt';
        else if(!status && ['failed','with_errors'].includes(run?.status))status='Erfassungsfehler';
        else if(!status && key){
          const value=s[key];
          status=(Array.isArray(value)?value.length:value)?'Daten vorhanden':
            run?.status==='completed'?'Erfasst, keine Einträge':'Keine Daten · Erfassung prüfen';
        }
        return {id,label,status:status==='Erfasst'?'Vollständig erfasst':status||'In Vorschau prüfen'};
      });
    },
    async previewChapter(id){
      this.reviewTab='document';
      await this.previewDocument();
      if(!this.reportPreview)return;
      const template=document.createElement('template');
      template.innerHTML=this.reportPreview;
      if(!template.content.querySelector('section#'+id)){
        this.error='Dieses Kapitel hat aktuell keinen eigenen Inhalt.';return;
      }
      this.reportPreview=this.reportPreview.replace('</head>','<style>section.section:not(#'+id+'){display:none}</style></head>');
    },
    residuals(){
      if(!this.maskExport||!this.reportPreview)return [];
      const template=document.createElement('template');
      template.innerHTML=this.reportPreview;
      template.content.querySelectorAll('script,style').forEach(x=>x.remove());
      const text=template.content.textContent;
      return [...new Set(text.match(/(?:[\w.+-]+@[\w.-]+|\b(?:\d{1,3}\.){3}\d{1,3}\b|\b(?:[\da-f]{1,4}:){2,}[\da-f:]+|\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b|\b(?:[\w-]+\.)+[a-z]{2,}\b)/ig)||[])];
    },

    maskedText(){
      if(!this.reportPreview)return '';
      // Keep markup, external resources and embedded metadata out of the copy.
      const template=document.createElement('template');
      template.innerHTML=this.reportPreview;
      template.content.querySelectorAll('script,style,svg,iframe,object,[hidden]').forEach(x=>x.remove());
      const values=new Set();
      function scan(obj){
        if(!obj || typeof obj!=='object')return;
        for(const [key,value] of Object.entries(obj)){
          if(typeof value==='string' && /^(name|customer_name|host_name|hostname|fqdn|project_name|contact|created_by|reviewer|approved_by|owner|escalation_contact|principal|site|ip|ip_address)$/i.test(key) && value.trim())values.add(value);
          else if(typeof value==='object')scan(value);
        }
      }
      scan(this.snapshot);scan(this.reportBaseline);
      let text=template.content.textContent;
      const aliases=new Map();
      const mask=value=>{
        const key=value.toLowerCase();
        if(!aliases.has(key))aliases.set(key,'[Objekt '+(aliases.size+1)+']');
        return aliases.get(key);
      };
      const escaped=[...values].sort((a,b)=>b.length-a.length).map(x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'));
      const pattern=[String.raw`\b(?:\d{1,3}\.){3}\d{1,3}\b`,String.raw`[\w.+-]+@[\w.-]+`,...escaped].join('|');
      return text.replace(new RegExp(pattern,'gi'),mask).trim();
    },

    _exportBody() {
      return {
        snapshot: this.snapshot,
        baseline: this.reportBaseline,
        options: {
          masked:this.maskExport,
          extra_masks:this.extraMasks.split("\n").map(v=>v.trim()).filter(Boolean),
          hidden_changes:this.excludedChanges.map(id=>JSON.parse(id)),
          profile: this.reportProfile,
          language: this.reportLanguage,
          word_layout: this.maskExport?"standard":this.wordLayout,
          included_sections: this.reportSections,
          include_topology: this.includeTopology,
          accent_color: this.accentColor,
          logo_base64: this.maskExport ? "" : this.logoBase64,
          include_storage_diagram: this.includeStorageDiagram,
          drift_ignored_fields: this.driftIgnoredFields.split(",").map(field => field.trim()).filter(Boolean),
          operational: {
            enabled_rules: this.operationalRules,
            min_uplink_members: Number(this.operationalMinUplinks),
            capacity_warning_percent: Number(this.operationalCapacityThreshold),
            require_recovery_plan: this.operationalRequireRecovery,
            require_protection_policy: this.operationalRequireProtection,
          },
        },
      };
    },

    applyReportProfile() {
      if (this.isVmware()) {
        this.reportSections = this.reportProfile === "complete"
          ? VMWARE_SECTION_OPTIONS.map(item => item[0])
          : VMWARE_PROFILES[this.reportProfile] || VMWARE_PROFILES.handover;
        this.reportPreview = "";
        return;
      }
      const core = ["aenderungen", "sicherheit", "entscheidungen", "cluster-steckbriefe", "versionsabweichungen", "betriebspruefungen", "plattform-firewall", "flow"];
      const handover = [
        ...core, "cluster", "prism-central", "software", "netzwerk", "storage", "files",
        "volumes", "objects", "kubernetes", "datenbanken",
        "datensicherung", "auth", "notifications", "alerts", "lizenzen",
      ];
      this.reportSections = this.reportProfile === "compact"
        ? core
        : this.reportProfile === "complete"
          ? this.reportSectionOptions.map(item => item[0])
          : handover;
      this.reportPreview = "";
    },

    clearReportBaseline() {
      ++this._baselineRequestId;
      this.baselineBusy = false;
      this.reportBaseline = null;
      this.changeGroups=[];this.excludedChanges=[];this.reviewGeneration++;
      this.reportBaselineName = "";
      this.reportPreview = "";
    },

    async loadReportBaseline(event) {
      const file = event.target.files[0];
      if (!file) return;
      const requestId = ++this._baselineRequestId;
      this.baselineBusy = true;
      try {
        const data = JSON.parse(await file.text());
        const response = await apiFetch("api/diff/compare", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({before: data, after: this.snapshot}),
        });
        if (!response.ok) throw new Error("Ungültiger Ausgangssnapshot.");
        if (requestId !== this._baselineRequestId) return;
        this.reportBaseline = data;
        if(!this.reportSections.includes("aenderungen"))this.reportSections.push("aenderungen");
        this.reportBaselineName = file.name;
        await this.inspectReport(true);
        this.reportPreview = "";
        this.error = null;
      } catch (e) {
        if (requestId === this._baselineRequestId) this.error = String(e.message || e);
      } finally {
        if (requestId === this._baselineRequestId) this.baselineBusy = false;
        event.target.value = "";
      }
    },

    // Chromium never draws a sandboxed frame that was filled while it was hidden, so wait until it is on the page.
    showPreview(frame, html) {
      if (!html) return frame.removeAttribute("srcdoc");
      const fill = () => {
        if (html !== this.reportPreview) return;
        if (frame.offsetParent) frame.srcdoc = html;
        else setTimeout(fill, 60);
      };
      fill();
    },

    async previewDocument() {
      this.previewBusy = true;
      this.error = null;
      try {
        const input=JSON.stringify(this._exportBody());
        const resp = await apiFetch("api/export/html", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: input,
        });
        if (!resp.ok) throw new Error("Dokumentvorschau konnte nicht erstellt werden.");
        const html=await resp.text();
        if(input!==JSON.stringify(this._exportBody()))return;
        this.reportPreview=html;
        this.previewInput=input;this.reviewedCopy="";
        this.$nextTick(() => document.getElementById("documentPreview").scrollIntoView({behavior: "smooth", block: "start"}));
      } catch (e) {
        this.error = String(e.message || e);
      } finally {
        this.previewBusy = false;
      }
    },

    async loadActionItems() {
      if (!this.snapshot || this.isVmware()) return;
      this.actionItemsBusy = true;
      this.error = null;
      try {
        const response = await apiFetch("api/export/actions", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify(this.snapshot),
        });
        if (!response.ok) throw new Error("Maßnahmen konnten nicht geladen werden.");
        this.actionItems = await response.json();
        this.snapshot.metadata.action_tracking ||= {};
        for (const item of this.actionItems) {
          this.snapshot.metadata.action_tracking[item.id] ||= {owner: "", status: "Offen"};
        }
      } catch (error) {
        this.error = String(error.message || error);
      } finally {
        this.actionItemsBusy = false;
      }
    },

    nfCounts(data) {
      if (!data) return "Noch keine Regeln übernommen";
      return `${(data.firewall_matrix || []).length} Firewallregeln · ${(data.flow_rules || []).length} Flow-Regeln · ${data.flow_policy_count || 0} Policies`;
    },

    progressPct() {
      if (!this.total) return 0;
      return Math.round((this.completed.length / this.total) * 100);
    },

    vmwareStats() {
      const s = this.snapshot;
      if (!s || s.platform !== "vmware") return [];
      return [
        ["Datacenter", s.datacenters.length],
        ["Cluster", s.clusters.length],
        ["Hosts", s.hosts.length],
        ["Datastores", s.datastores.length],
        ["Netzwerke", s.networks.length],
        ["VMs", s.vms.length],
        ["Hinweise", s.collection_errors.length],
      ];
    },

    gib(bytes) {
      return bytes == null ? "–" : (bytes / 1024 ** 3).toFixed(1);
    },

    hostName(id) {
      const host = (this.snapshot?.hosts || []).find(h => h.id === id);
      return host ? host.name : "–";
    },

    totalHosts() {
      if (!this.snapshot) return 0;
      return this.snapshot.clusters.reduce((sum, c) => sum + (c.hosts?.length || 0), 0);
    },

    bytesToGb(bytes) {
      if (bytes === null || bytes === undefined) return "–";
      return (bytes / 1024 ** 3).toFixed(1) + " GiB";
    },

    cpuSummary(host) {
      const sockets = host.cpu_sockets ?? "?";
      const cores = host.cpu_cores ?? "?";
      const model = host.cpu_model || "unbekannt";
      return `${model} (${sockets} Sockel, ${cores} Kerne gesamt)`;
    },

    downloadSnapshot() {
      const blob = new Blob([JSON.stringify(this.snapshot, null, 2)], {
        type: "application/json",
      });
      this._triggerBlobDownload(blob, `nutadoc-${this._customerSlug()}.snapshot.json`);
    },

    downloadAuditSnapshot() {
      const blob = new Blob([JSON.stringify(this.snapshot, null, 2)], { type: "application/json" });
      this._triggerBlobDownload(blob, `nutadoc-${this._customerSlug()}.audit.json`);
    },

    _customerSlug() {
      return (this.snapshot.metadata.customer_name || "snapshot").replace(/[^a-z0-9]+/gi, "-");
    },

    _triggerBlobDownload(blob, filename) {
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    },

    async selectWordTemplate(event) {
      const file = event.target.files?.[0];
      if (!file) return;
      this.error = null;
      if (!file.name.toLowerCase().endsWith(".docx") || file.size > 1000000) {
        this.error = "Bitte eine DOCX-Datei mit höchstens 1 MB auswählen.";
        event.target.value = "";
        return;
      }
      try {
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(reader.result);
          reader.onerror = () => reject(new Error("Die Word-Vorlage konnte nicht gelesen werden."));
          reader.readAsDataURL(file);
        });
        this.wordTemplateBase64 = String(data).split(",", 2)[1];
        this.wordTemplateName = file.name;
        this.wordLayout = "custom";
      } catch (error) {
        this.error = String(error.message || error);
      }
    },

    async downloadWordTemplate() {
      this.error = null;
      try {
        const response = await apiFetch(`api/export/word-template?language=${this.reportLanguage}`);
        if (!response.ok) throw new Error("Die Word-Vorlage konnte nicht geladen werden.");
        this._triggerBlobDownload(await response.blob(), "NutaDoc-Word-Vorlage-v1.docx");
      } catch (error) {
        this.error = String(error.message || error);
      }
    },

    async selectLogo(event) {
      const file = event.target.files[0];
      event.target.value = "";
      if (!file) return;
      if (file.size > 1000000) {
        this.error = "Das Logo darf höchstens 1 MB groß sein.";
        return;
      }
      this.logoBase64 = await new Promise((done, fail) => {
        const reader = new FileReader();
        reader.onload = () => done(reader.result);
        reader.onerror = fail;
        reader.readAsDataURL(file);
      });
      this.reportPreview = "";
    },

    async exportAs(format) {
      const endpoints = {
        markdown: { url: "api/export/markdown", ext: "md" },
        html: { url: "api/export/html", ext: "html" },
        word: { url: "api/export/word", ext: "docx" },
        pdf: { url: "api/export/pdf", ext: "pdf" },
        handover: { url: "api/export/handover", ext: "zip" },
        excel: { url: "api/export/excel", ext: "xlsx" },
        summary: { url: "api/export/summary", ext: "pdf" },
        plans: { url: "api/export/plans.zip", ext: "zip" },
        drawio: { url: "api/export/plans.drawio", ext: "drawio" },
      };
      const target = endpoints[format];
      this.error = null;
      if (!this.maskExport && format === "word" && this.wordLayout === "custom" && !this.wordTemplateBase64) {
        this.error = "Bitte zuerst eine eigene DOCX-Vorlage auswählen.";
        return;
      }
      this.exporting = true;
      try {
        const body = this._exportBody();
        if(this.maskExport && (!this.reportPreview || this.reviewedCopy!==JSON.stringify(body))){
          await this.previewDocument();
          this.error='Vor dem Export bitte die maskierte Vorschau prüfen und bestätigen.';
          return;
        }
        if (!this.maskExport && format === "word" && this.wordLayout === "custom") {
          body.word_template_base64 = this.wordTemplateBase64;
        }
        const resp = await apiFetch(target.url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (!resp.ok) {
          const body = await resp.json();
          this.error = body.detail || "Export fehlgeschlagen.";
          return;
        }
        const blob = await resp.blob();
        const base = format === "excel" ? "nutaview" : "nutadoc";
        this._triggerBlobDownload(blob, `${base}-${this.maskExport?"masked":this._customerSlug()}.${target.ext}`);
        const linked=this.nutaflowProjects.find(p=>p.id===this.nutaflowProjectId);
        if(linked && this.snapshot.nutaflow?.project_id===linked.id && linked.updated_at && NUTADOC_RUNTIME.StackWorkspace && this.pendingNutaflowData===this.snapshot.nutaflow)
          await NUTADOC_RUNTIME.StackWorkspace.save(linked.id,undefined,{export:linked.updated_at});
      } catch (e) {
        this.error = "Netzwerkfehler: " + e;
      } finally {
        this.exporting = false;
      }
    },

    async handleUpload(event) {
      this.error = null;
      const file = event.target.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        const data = JSON.parse(text);
        if (!data || typeof data !== "object" || !data.metadata || !("schema_version" in data)) {
          this.error = "Das ist keine gültige NutaDoc-Snapshot-Datei.";
          return;
        }
        this.clearReportBaseline();
        this.snapshot = this._withDefaults(data);
        this._syncReportScope();
        ++this._nutaflowRequestId;
        this.nutaflowProjectId = "";
        this.pendingNutaflowData = null;
        this.nutaflowError = null;
        this.nutaflowBusy = false;
        this.reportPreview = "";
        this.reviewTab = "document";
        this.jobId = null;
        this.error = null;
        this.step = "review";
        await this.inspectReport(true);
      } catch (e) {
        this.error = "Datei konnte nicht gelesen werden: " + e;
      } finally {
        event.target.value = ""; // allow re-selecting the same file later
      }
    },

    diffStatusLabel(status) {
      return { added: "Hinzugefügt", removed: "Entfernt", changed: "Geändert" }[status] || status;
    },

    async handleCompareUpload(event, which) {
      this.diffError = null;
      const file = event.target.files[0];
      if (!file) return;
      try {
        const text = await file.text();
        const data = JSON.parse(text);
        if (!data || typeof data !== "object" || !data.metadata || !("schema_version" in data)) {
          this.diffError = "Das ist keine gültige NutaDoc-Snapshot-Datei.";
          return;
        }
        if (which === "before") {
          this.compareBefore = data;
          this.compareBeforeName = file.name;
        } else {
          this.compareAfter = data;
          this.compareAfterName = file.name;
        }
        this.diffResult = null;
      } catch (e) {
        this.diffError = "Datei konnte nicht gelesen werden: " + e;
      } finally {
        event.target.value = "";
      }
    },

    _parsedIgnoredFields() {
      return this.extraIgnoredFields
        .split(",")
        .map((f) => f.trim())
        .filter((f) => f.length > 0);
    },

    async runCompare() {
      this.diffError = null;
      this.comparing = true;
      try {
        const resp = await apiFetch("api/diff/compare", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            before: this.compareBefore,
            after: this.compareAfter,
            extra_ignored_fields: this._parsedIgnoredFields(),
          }),
        });
        const body = await resp.json();
        if (!resp.ok) {
          this.diffError = body.detail || "Vergleich fehlgeschlagen.";
          return;
        }
        this.diffResult = body;
      } catch (e) {
        this.diffError = "Netzwerkfehler: " + e;
      } finally {
        this.comparing = false;
      }
    },

    async exportDiff() {
      this.diffError = null;
      try {
        const resp = await apiFetch("api/diff/export", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            before: this.compareBefore,
            after: this.compareAfter,
            extra_ignored_fields: this._parsedIgnoredFields(),
          }),
        });
        if (!resp.ok) {
          const body = await resp.json();
          this.diffError = body.detail || "Export fehlgeschlagen.";
          return;
        }
        const blob = await resp.blob();
        this._triggerBlobDownload(blob, "nutadoc-diff.md");
      } catch (e) {
        this.diffError = "Netzwerkfehler: " + e;
      }
    },

    reset() {
      this._closeDemo();
      this.step = "entry";
      this.clearReportBaseline();
      this.snapshot = null;
      this.previewInput=this.reviewedCopy=this.extraMasks="";this.reviewEvidence={};
      ++this._nutaflowRequestId;
      this.nutaflowBusy = false;
      this.reportPreview = "";
      this.wordTemplateBase64 = null;
      this.wordTemplateName = "";
      this.wordLayout = "standard";
      this.reviewTab = "document";
      this.jobId = null;
      this.error = null;
      this.completed = [];
      this.total = 0;
      this.previewChapters = null;
      this.previewError = null;
      this.nutaflowProjectId = "";
      this.nutaflowError = null;
      this.pendingNutaflowData = null;
      this._nutaflowFetch = null;
      this.compareBefore = null;
      this.compareAfter = null;
      this.compareBeforeName = "";
      this.compareAfterName = "";
      this.diffResult = null;
      this.diffError = null;
    },

    // A snapshot from an older export, or a hand-edited upload, may not carry
    // free_text_blocks at all -- default it so the Textbausteine section always
    // has something to work with, whether the snapshot just came from a fresh
    // collection or from an upload (Phase 5: both are fully equivalent here).
    _withDefaults(snapshot) {
      this.actionItems = [];
      this.decisionItems = [];
      if (!snapshot.free_text_blocks) snapshot.free_text_blocks = [];
      snapshot.collection_errors ||= [];
      snapshot.clusters ||= [];
      snapshot.vms ||= [];
      if (snapshot.platform !== "vmware") {
        snapshot.licenses ||= [];
        snapshot.networking ||= {subnets: [], virtual_switches: [], vpcs: []};
      } else {
        for (const key of ["datacenters", "folders", "hosts", "datastores", "networks", "resource_pools", "tag_categories", "tags", "host_details", "cluster_details", "distributed_switches", "alarms", "roles", "permissions", "licenses"]) {
          snapshot[key] ||= [];
        }
      }
      snapshot.metadata = {document_version: "1.0", document_status: "Entwurf", site: "", project_name: "",
        contact: "", rack_details: "", cabling_notes: "", installation_notes: "", operational_notes: "",
        reviewer: "", approved_by: "", approval_date: null, maintenance_window: "", escalation_contact: "",
        startup_procedure: "", shutdown_procedure: "", backup_validation_notes: "", certificate_notes: "",
        action_tracking: {}, management_summary: "",
        ...snapshot.metadata};
      return snapshot;
    },

    sortedBlocks() {
      if (!this.snapshot) return [];
      return [...this.snapshot.free_text_blocks].sort((a, b) => a.order - b.order);
    },

    addLibraryBlock(template) {
      let id = template.id;
      let n = 1;
      while (this.snapshot.free_text_blocks.some((b) => b.id === id)) {
        n += 1;
        id = `${template.id}-${n}`;
      }
      this.snapshot.free_text_blocks.push({
        id,
        chapter: template.chapter,
        title: template.title,
        content_markdown: template.content_markdown,
        order: template.order,
        visible: true,
      });
      this.previewChapters = null;
    },

    addCustomBlock() {
      const orders = this.snapshot.free_text_blocks.map((b) => b.order);
      const nextOrder = orders.length ? Math.max(...orders) + 10 : 0;
      this.snapshot.free_text_blocks.push({
        id: `custom-${Date.now()}`,
        chapter: "Anhang",
        title: "Neuer Baustein",
        content_markdown: "",
        order: nextOrder,
        visible: true,
      });
      this.previewChapters = null;
    },

    removeBlock(id) {
      this.snapshot.free_text_blocks = this.snapshot.free_text_blocks.filter((b) => b.id !== id);
      this.previewChapters = null;
    },

    moveBlock(id, direction) {
      const blocks = this.sortedBlocks();
      const idx = blocks.findIndex((b) => b.id === id);
      const swapIdx = idx + direction;
      if (idx === -1 || swapIdx < 0 || swapIdx >= blocks.length) return;
      const tmp = blocks[idx].order;
      blocks[idx].order = blocks[swapIdx].order;
      blocks[swapIdx].order = tmp;
      this.previewChapters = null;
    },

    async runPreview() {
      this.previewError = null;
      this.previewChapters = null;
      try {
        const resp = await apiFetch("api/textblocks/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(this.snapshot),
        });
        const body = await resp.json();
        if (!resp.ok) {
          this.previewError = body.detail || "Vorschau fehlgeschlagen.";
          return;
        }
        this.previewChapters = body;
      } catch (e) {
        this.previewError = "Netzwerkfehler: " + e;
      }
    },
  };
}

// Theme-Schalter und Logo: gemeinsamer Schlüssel nutastack_theme für alle Tools (siehe nutastack-switch.js).
(function () {
  const btn = document.getElementById("themeToggle");
  if (typeof NutaStack === "undefined" || !btn) return; // ohne das gemeinsame Skript (z. B. in Tests) bleibt alles beim Alten
  const sun = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const moon = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  const paint = () => { btn.innerHTML = NutaStack.getTheme() === "light" ? moon : sun; };
  btn.addEventListener("click", () => { NutaStack.toggleTheme(); paint(); });
  paint();
  const bm = document.getElementById("brandMark");
  if (bm) bm.innerHTML = NutaStack.mark("nutadoc", 38);
})();
