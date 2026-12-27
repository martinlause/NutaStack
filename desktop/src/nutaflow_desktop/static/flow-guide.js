// What Ziggy, the guard at the firewalls of the walkthrough, knows about services and endpoints.
// Port numbers stay out of these texts, because the same texts serve as hints in the port mission.
// [German, English]
const SERVICES = {
  'SSH':['Verschlüsselte Kommandozeile. Darüber melden sich Admins an, um zu prüfen, zu reparieren oder zu konfigurieren.','Encrypted command line. Admins use it to sign in, check, repair or configure.'],
  'Prism':['Die Weboberfläche und die API von Nutanix. Darüber wird der Cluster bedient, und darüber sprechen auch Prism Central und die Cluster miteinander.','The web console and API of Nutanix. It runs the cluster, and Prism Central and the clusters talk through it as well.'],
  'HTTPS':['Verschlüsseltes Web. Hier reden Dienste über eine gesicherte Verbindung miteinander.','Encrypted web traffic. Services talk over a secured connection.'],
  'HTTP':['Unverschlüsseltes Web, meist für Downloads oder einfache Abfragen.','Unencrypted web traffic, mostly for downloads or simple requests.'],
  'HTTP/HTTPS':['Web-Verkehr, einmal ohne und einmal mit Verschlüsselung. Typisch für Downloads von Updates.','Web traffic, without and with encryption. Typical for downloading updates.'],
  'SSL':['Eine verschlüsselte Verbindung, über die ein Dienst sicher erreichbar ist.','An encrypted connection that makes a service reachable securely.'],
  'DNS':['Das Telefonbuch im Netz. Es übersetzt Namen in IP-Adressen. Ohne DNS finden Systeme einander nur noch über nackte Adressen.','The phone book of the network. It turns names into IP addresses. Without DNS, systems only find each other by bare address.'],
  'DNS-artig':['Namensauflösung: Es werden Namen in IP-Adressen übersetzt.','Name resolution: names are turned into IP addresses.'],
  'NTP':['Die Uhr im Netz. Läuft die Zeit auseinander, passen Logs nicht mehr zusammen, und Anmeldungen oder Zertifikate können scheitern.','The clock of the network. When clocks drift, logs no longer line up, and sign-ins or certificates can fail.'],
  'NTP/Genesis':['Zeitabgleich zwischen den Systemen, damit alle Uhren gleich gehen.','Time synchronisation, so all clocks agree.'],
  'LDAP':['Abfrage des Verzeichnisdienstes: Wer ist der Benutzer, und in welchen Gruppen ist er? Unverschlüsselt.','Query to the directory: who is the user, and which groups do they belong to? Unencrypted.'],
  'LDAPS':['Wie LDAP, also die Abfrage von Benutzern und Gruppen, aber verschlüsselt.','Like LDAP, a query for users and groups, but encrypted.'],
  'LDAP GC':['Abfrage des Global Catalog im Active Directory. Er kennt die Benutzer aller Domänen.','Query to the Active Directory global catalog, which knows the users of all domains.'],
  'LDAP GC SSL':['Verschlüsselte Abfrage des Global Catalog, der die Benutzer aller Domänen kennt.','Encrypted query to the global catalog, which knows the users of all domains.'],
  'Kerberos':['Anmeldung mit Tickets. Das Active Directory stellt ein Ticket aus, und das Passwort muss nicht durchs Netz.','Sign-in with tickets. Active Directory issues a ticket, so the password does not have to cross the network.'],
  'Syslog':['Das Logbuch. Systeme schicken ihre Meldungen an einen zentralen Server, damit man sie später noch findet.','The logbook. Systems send their messages to a central server, so they can still be found later.'],
  'Syslog über TLS':['Das Logbuch in verschlüsselter Form: Meldungen gehen geschützt an den zentralen Server.','The logbook, encrypted: messages travel protected to the central server.'],
  'SNMP':['Zustandsmeldungen für die Überwachung. Geht etwas schief, landet hier der Alarm.','Status messages for monitoring. When something goes wrong, the alarm arrives here.'],
  'SMTP':['E-Mail-Versand. Der Cluster schickt darüber seine Warnungen.','Sending e-mail. The cluster uses it for its alerts.'],
  'ICMP':['Ping. Damit wird geprüft, ob die Gegenseite überhaupt antwortet. ICMP hat keine Ports.','Ping. It checks whether the other side answers at all. ICMP has no ports.'],
  'iSCSI':['Festplatten übers Netz. Ein Server bindet Speicher ein, als wäre er lokal eingebaut.','Disks over the network. A server attaches storage as if it were built in.'],
  'CSI / Volumes':['Speicher für Container. Kubernetes bindet darüber Volumes für seine Pods ein.','Storage for containers. Kubernetes uses it to attach volumes to its pods.'],
  'NFS':['Dateifreigabe aus der Unix-Welt. Verzeichnisse liegen auf dem Server und werden übers Netz eingebunden.','File sharing from the Unix world. Directories live on the server and are mounted over the network.'],
  'SMB':['Windows-Dateifreigabe. Darüber öffnen Benutzer ihre Netzlaufwerke.','Windows file sharing. Users open their network drives through it.'],
  'Portmapper':['Die Auskunft für NFS. Sie verrät, auf welchem Port ein RPC-Dienst zu finden ist.','Directory assistance for NFS. It tells which port an RPC service uses.'],
  'rpcbind / Portmapper':['Die Auskunft für NFS. Sie verrät, auf welchem Port ein RPC-Dienst zu finden ist.','Directory assistance for NFS. It tells which port an RPC service uses.'],
  'NFS mountd':['Der Türsteher von NFS. Er prüft, wer eine Freigabe einbinden darf.','The doorman of NFS. It checks who may mount a share.'],
  'NFSv3 mountd':['Der Türsteher von NFS. Er prüft, wer eine Freigabe einbinden darf.','The doorman of NFS. It checks who may mount a share.'],
  'NFS lockd':['Dateisperren für NFS, damit nicht zwei gleichzeitig dieselbe Datei überschreiben.','File locks for NFS, so two clients do not overwrite the same file at once.'],
  'NFS statd':['Merkt sich bei NFS, wer Dateien gesperrt hat, und räumt nach einem Neustart auf.','Keeps track of NFS file locks and cleans up after a restart.'],
  'IPMI':['Fernwartung direkt an der Hardware. Sie geht auch, wenn das Betriebssystem nicht läuft.','Remote control of the hardware itself. It works even when the operating system does not run.'],
  'LCM':['Life Cycle Manager, die Update-Zentrale von Nutanix. Er hält Software und Firmware aktuell.','Life Cycle Manager, the update centre of Nutanix. It keeps software and firmware current.'],
  'Genesis':['Der Nutanix-Dienst, der auf jedem Knoten die anderen Dienste startet und überwacht.','The Nutanix service that starts and watches the other services on every node.'],
  'Genesis Gateway':['Zugang zu Genesis, dem Nutanix-Dienst, der die anderen Dienste startet und überwacht.','Access to Genesis, the Nutanix service that starts and watches the other services.'],
  'Genesis Gateway Server':['Zugang zu Genesis, dem Nutanix-Dienst, der die anderen Dienste startet und überwacht.','Access to Genesis, the Nutanix service that starts and watches the other services.'],
  'Ergon':['Die Aufgabenliste des Clusters. Laufende Aufgaben werden hier verteilt und verfolgt.','The task list of the cluster. Running tasks are handed out and tracked here.'],
  'Live Migration':['Laufende VMs ziehen von einem Host auf einen anderen um, ohne auszugehen.','Running VMs move from one host to another without being switched off.'],
  'OVN/Geneve':['Ein Tunnel für virtuelle Netze. Pakete der VMs reisen darin eingepackt von Host zu Host.','A tunnel for virtual networks. VM packets travel inside it from host to host.'],
  'VXLAN':['Ein Tunnel für virtuelle Netze. Pakete reisen darin eingepackt von Knoten zu Knoten.','A tunnel for virtual networks. Packets travel inside it from node to node.'],
  'Kubernetes API':['Das Gehirn von Kubernetes. Alle Befehle und Zustände laufen über diese Schnittstelle.','The brain of Kubernetes. All commands and states pass through this interface.'],
  'Kubelet API':['Der Vorarbeiter auf jedem Kubernetes-Knoten. Über ihn werden Container gesteuert und Logs geholt.','The foreman on every Kubernetes node. It controls containers and hands out logs.'],
  'ETCD':['Das Gedächtnis von Kubernetes. Die Datenbank hält den gesamten Zustand des Clusters.','The memory of Kubernetes. This database holds the entire state of the cluster.'],
  'Calico BGP':['Die Knoten sagen einander, über welchen Weg welche Pods erreichbar sind.','The nodes tell each other which pods can be reached by which route.'],
  'SMB/RPC':['Windows-Kommunikation mit dem Active Directory, etwa beim Beitritt zur Domäne.','Windows communication with Active Directory, for example when joining the domain.'],
  'ICAP':['Der Virenscanner-Anschluss. Dateien werden zur Prüfung an den Scanner geschickt.','The connection to the virus scanner. Files are sent there to be checked.'],
  'IPFIX Exporter':['Verbindungsdaten für die Auswertung: wer mit wem gesprochen hat, nicht was.','Connection records for analysis: who talked to whom, not what was said.'],
  'Metro Witness':['Der Schiedsrichter. Verlieren zwei Standorte den Kontakt, entscheidet er mit, welcher weiterläuft.','The referee. When two sites lose contact, it helps decide which one keeps running.'],
  'Pulse':['Zustandsdaten für den Nutanix-Support, damit Probleme früh auffallen.','Health data for Nutanix support, so problems are noticed early.'],
  'OIDC/SAML/LDAP':['Anmeldung über den zentralen Identitätsdienst, zum Beispiel mit Single Sign-on.','Sign-in through the central identity service, for example with single sign-on.'],
  'WinRM-HTTP':['Fernsteuerung für Windows. Darüber werden Befehle auf Windows-Systemen ausgeführt.','Remote control for Windows. Commands run on Windows systems through it.'],
  'WinRM-HTTPS':['Fernsteuerung für Windows, verschlüsselt.','Remote control for Windows, encrypted.']
}
const ROLES = {
  PE:['die Controller-VMs des Clusters. Sie verwalten den Speicher und Prism Element','the controller VMs of the cluster. They manage storage and Prism Element'],
  ClusterVIP:['die gemeinsame Adresse des Clusters. Sie bleibt erreichbar, auch wenn ein Knoten ausfällt','the shared address of the cluster. It stays reachable when a node fails'],
  DSIP:['die gemeinsame Speicheradresse des Clusters für iSCSI','the shared storage address of the cluster for iSCSI'],
  PC:['die zentrale Verwaltung für alle Cluster','the central management for all clusters'],
  PCVIP:['die gemeinsame Adresse von Prism Central','the shared address of Prism Central'],
  Witness:['der unabhängige Schiedsrichter zwischen zwei Standorten','the independent referee between two sites'],
  AHV:['die Hosts, auf denen die VMs laufen','the hosts that run the VMs'],
  Admin:['die Rechner, von denen aus administriert wird','the machines used for administration'],
  Foundation:['das Werkzeug, das neue Knoten installiert','the tool that installs new nodes'],
  FCA:['die Zentrale für das Installieren von Knoten an mehreren Standorten','the centre for installing nodes at several sites'],
  IPMI:['die Fernwartung in der Hardware','the remote control built into the hardware'],
  DNS:['übersetzt Namen in IP-Adressen','turns names into IP addresses'],
  NTP:['gibt die genaue Uhrzeit vor','provides the exact time'],
  AD:['kennt alle Benutzer und Gruppen','knows all users and groups'],
  Syslog:['sammelt die Logs','collects the logs'],
  RemoteSyslog:['sammelt die Logs','collects the logs'],
  RemoteCollectors:['werten Verbindungsdaten aus','analyse connection records'],
  SNMP:['nimmt Alarme der Überwachung an','receives monitoring alarms'],
  Mailserver:['verschickt die Warnungen per E-Mail','sends the alerts by e-mail'],
  FilesClient:['der Dateiserver, Seite der Benutzer','the file server, user side'],
  FilesStorage:['der Dateiserver, Seite des Speichers','the file server, storage side'],
  ClientNet:['die Rechner der Benutzer','the computers of the users'],
  ICAP:['der Virenscanner für Dateien','the virus scanner for files'],
  DarkSite:['stellt Updates ohne Internet bereit','provides updates without Internet access'],
  NKPCP:['steuert den Kubernetes-Cluster','controls the Kubernetes cluster'],
  NKPWorker:['hier laufen die Container','this is where the containers run'],
  NKPLB:['der Eingang zu den Anwendungen im Kubernetes-Cluster','the entrance to the applications in the Kubernetes cluster'],
  NKPMgmt:['verwaltet die anderen Kubernetes-Cluster','manages the other Kubernetes clusters'],
  Bastion:['der Sprungrechner für die Kubernetes-Installation','the jump host for the Kubernetes installation'],
  IdP:['prüft, wer sich anmeldet','checks who is signing in'],
  Registry:['das Lager für Container-Images','the warehouse for container images'],
  NAI:['hier laufen die KI-Modelle','this is where the AI models run'],
  ModelStore:['das Lager für KI-Modelle','the warehouse for AI models'],
  MoveVM:['zieht VMs aus anderen Umgebungen um','moves VMs over from other environments'],
  MoveSrc:['die alte Umgebung, aus der VMs umziehen','the old environment that VMs leave']
}

// What Ziggy says over the radio in the trench
const RADIO = {
  board:['Anschnallen! Leertaste schießt, Umschalt gibt Gas, Q und E rollen.','Buckle up! Space shoots, Shift gives thrust, Q and E roll.'],
  slow:['Firewall voraus, ich gehe vom Gas. Lies in Ruhe die Ports. Umschalt, wenn du es eilig hast.','Firewall ahead, I am easing off. Take your time to read the ports. Shift if you are in a hurry.'],
  start:['Ab in den Kanal. Flieg durch den Port, der freigegeben ist.','Into the trench. Fly through the port that is allowed.'],
  udp:['UDP hier. Ich flieg schon mal vor, auf Antwort warte ich nie.','UDP here. I will go ahead, I never wait for an answer.'],
  icmp:['ICMP an alle: Ping?','ICMP to everyone: ping?'],
  lost:['UDP ist verloren gegangen. Hat keiner gemerkt.','UDP got lost. Nobody noticed.'],
  beams:['Querbalken voraus! Folge den Münzen, die kennen den Weg.','Beams ahead! Follow the coins, they know the way.'],
  guns:['Spam-Kanonen an den Wänden. Bloß nichts anklicken!','Spam cannons on the walls. Do not click on anything!'],
  bugs:['Bugs auf zwölf Uhr! Typisch Freitags-Deployment.','Bugs at twelve o’clock! A typical Friday deployment.'],
  tunnel:['VPN-Tunnel voraus. Ab hier ist alles verschlüsselt.','VPN tunnel ahead. Everything is encrypted from here on.'],
  rush:['Die Wände bewegen sich! Wer hat denn das freigegeben?','The walls are moving! Who approved that?'],
  core:['Da ist der Core. Zielcomputer an. Nutze die Matrix!','There is the core. Target computer on. Use the matrix!'],
  hunt:['Die Kanonen schweigen … Bug im Nacken! Bloß nicht stillhalten!','The cannons fall silent … Bug on our tail! Keep moving!'],
  saved:['Echo Reply! Dein Rücken ist frei. Jetzt steck das Ding ein!','Echo reply! Your back is clear. Now plug that thing in!'],
  locked:['Port erfasst. Leertaste, wenn du sicher bist!','Port locked. Press Space when you are sure!'],
  late:['Vorbei! Wir fliegen noch einmal an.','Missed it! We go around once more.'],
  click:['Klick. Der Link ist oben!','Click. The link is up!'],
  reset:['RST! Das war der falsche Port.','RST! That was the wrong port.']
}
const STORY = [
  ['h2','Episode 443','Episode 443'],
  ['h3','Eine neue Route','A new route'],
  ['p','Unruhe im Rechenzentrum. Ein uralter Monolith aus drei Schichten hält alle Daten fest. Seine Firewalls lassen niemanden durch, und sein letztes Update liegt sehr, sehr weit zurück.',
    'Unrest in the data centre. An ancient monolith with three tiers holds all the data. Its firewalls let nobody through, and its last update was a very, very long time ago.'],
  ['p','Nur ein kleines Datenpaket gibt nicht auf. Es kennt die Matrix und weiß, welche Ports freigegeben sind.',
    'Only one small data packet refuses to give up. It knows the matrix and which ports are allowed.'],
  ['p','Sein Auftrag: durch den Kanal zum Core fliegen und den Stecker in den richtigen Port bringen, bevor die TTL abläuft …',
    'Its mission: fly through the trench to the core and get the plug into the right port before the TTL runs out …']
]

export function createGuide(t){
  const pick = entry => entry && t(...entry)
  const serviceText = row => pick(SERVICES[row.Service])
  const noteText = row => String(row.NotesText??row.Notes??'')
  const both = / *\[Gegenrichtung, bidirektional\]/
  return {
    service:name=>pick(SERVICES[name])||'',
    radio:key=>t(...RADIO[key]),
    story:()=>STORY.map(([tag,...text])=>[tag,t(...text)]),
    // Who talks to whom, in one or two sentences.
    route(link,rows){
      const row = rows[link.indices[0]]
      const about = (node,key) => {
        const role = pick(ROLES[key])
        return role?`${node.name}: ${role}.`:node.kind==='internet'?`${node.name}: ${t('ein Ziel im Internet','a destination on the Internet')}.`:''
      }
      return [
        t(`Hier darf ${link.a.name} eine Verbindung zu ${link.b.name} aufbauen.`,`${link.a.name} may open a connection to ${link.b.name} here.`),
        about(link.a,row.SourceKey),link.a.name===link.b.name?'':about(link.b,row.DestinationKey)
      ].filter(Boolean)
    },
    // All rules behind one port of a path, without repetitions.
    port(link,name,rows,channels){
      const found = new Map()
      for(const i of link.indices){
        const row = rows[i]
        if(!channels(row).includes(name)) continue
        const raw = noteText(row)
        const note = raw.replace(both,''), key = JSON.stringify([row.Service,note])
        if(!found.has(key)) found.set(key,{index:i,service:row.ServiceText||row.Service||'',about:serviceText(row),note,products:new Set(),reverse:false})
        found.get(key).products.add(row.Product)
        if(both.test(String(row.Notes))) found.get(key).reverse = true
      }
      return [...found.values()]
    },
    // A hint for the mission names the service, never the port.
    hint(row){
      const note = noteText(row).replace(both,'')
      const about = serviceText(row) || (/\d{2,}/.test(note)?'':note) || t('Ein interner Dienst dieses Produkts.','An internal service of this product.')
      return [`${t('Gesucht ist','Look for')}: ${row.ServiceText||row.Service||row.Product}.`,about]
    }
  }
}
