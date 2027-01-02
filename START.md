# NutaStack Standalone mit Docker

NutaFlow, NutaDoc inklusive NutaView, NutAPI und NutaLLM laufen in einem Linux-Container.
Diese Edition ist für eine Person gedacht. Sie benötigt weder Kubernetes noch eine lokale Python-Installation.
Ein KI-Modell ist separat bereitzustellen. Clusterzugriffe benötigen eine Netzwerkverbindung vom Container zum Ziel.

## 3D-Rundgang in NutaFlow

Im Flow-Diagramm **3D-Ansicht → Rundgang** wählen. Jedes Tor bündelt die geplanten Firewallregeln für eine Richtung zwischen zwei Endpunkten. Die Szene übernimmt die Produktauswahl und die Filter. Die Pakete veranschaulichen die Regeln. Sie zeigen keinen gemessenen Datenverkehr.

Geschwungene Stege verbinden die Plattformen. Je größer die Portnummer, desto höher liegt die Plattform. Durch die logarithmische Skala sind auch 53, 443 und 9440 gut zu unterscheiden. Bei Bereichen zählt der erste Port. Regeln ohne numerischen Port liegen auf der Grundebene. Wähle einen anderen Port, um die Höhe des Pfads zu ändern. Auf größeren Bildschirmen zeigt der gelbe Punkt im Höhenprofil den aktuellen Pfad.

Du läufst als kleines Datenpaket durch die Szene. Tore öffnen sich, wenn du näher kommst, und die Anzeige zählt die besuchten Pfade.

- In die Szene klicken und mit WASD oder den Pfeiltasten laufen. Die Leertaste springt, Umschalt sprintet. Zum Umsehen ziehen oder mit Q und E drehen. V wechselt zwischen Verfolgerkamera und Ich-Ansicht, F schaltet das Vollbild ein, N den Ton an oder aus.
- Mit M die Karte öffnen und direkt zu einem Pfad springen. Bild auf und Bild ab wechseln die Station. Auf Touchscreens gibt es dafür Schaltflächen.
- Einen Port wählen und über **Einzelpfad** die Verbindung isolieren. Orange Globen kennzeichnen Internetziele.
- Mit 0 die Kamera zurücksetzen oder mit Escape zum Überblick zurückkehren.

**Port-Mission starten** macht aus den Regeln ein Spiel. An bis zu zehn Firewalls stehen je drei Ports, nur einer ist zwischen den beiden Endpunkten freigegeben. Ein falscher Port kostet einen von drei Schilden. Die TTL läuft ab, richtige Antworten verlängern sie. Dazwischen liegen Lücken, Schranken, bewegliche und drehende Sperren und Sprungfedern. Das Ergebnis zeigt eine Note von S bis D und die Ports mit ihren Diensten. P oder Escape hält das Spiel an.

**Real Game Mode** (G) macht daraus ein Jump-and-Run: Du kannst vom Pfad fallen, jeder Port hängt als ?-Block über dem Tor und wird von unten angesprungen, auf den Rampen liegen Münzen und laufen Bugs, und am Ende einer Mission steht eine Fahne. Ziggy, der Wächter an jeder Firewall, erklärt, wer mit wem spricht und wofür jeder Port gut ist (I). Drückst du in der Luft noch einmal die Leertaste, springst du ein zweites Mal. Das rettet dich auch, wenn du die Kante verpasst hast. C ist ein kurzer Dash durch Bugs hindurch, X lässt dich aus der Luft auf den Boden krachen und erwischt alle Bugs in der Nähe. Münzen in schneller Folge sind immer mehr wert. Ein Ring auf dem Boden zeigt, wo du landest. Eine Mission beginnt mit 64 Sekunden TTL, ein Tipp von Ziggy kostet fünf davon.

Der Real Game Mode spielt in einem tiefen Kanal in der Oberfläche eines riesigen Monolithen, am Himmel darüber tobt eine Raumschlacht. Mit R steigst du in einen Gleiter und wieder aus. **Kanalflug starten** ist die große Mission: drei Firewalls zu Fuß, dann der Flug durch den Kanal, vorbei an Balken, Spam-Kanonen und Bugs, durch den freigegebenen Port von sechs weiteren Firewalls, und am Ende der Schuss, der den Netzwerkstecker in den richtigen Port am Core bringt. Der Gleiter fliegt ruhig und wird vor jeder Firewall noch langsamer, damit du die Ports in Ruhe lesen kannst. Umschalt gibt Gas, T schaltet das Profi-Tempo ein, das ist doppelt so schnell. WASD steuert, die Leertaste schießt, Q und E rollen. Beim Einsteigen wird die TTL auf 255 Sekunden aufgefüllt. Ein falscher Port kostet einen von drei Schilden.

**Firewall City** ist die Alternative zum Laufen: eine Autofahrt durch eine nächtliche Stadt im Regen. Die Insel hat geschwungene Straßen, einen Fluss, einen Ring aus Hochstraßen, darüber einen Skyway und darunter einen Tunnel. Jeder Auftrag führt zu einer Firewall mit drei Toren auf drei Höhen: über eine Rampe, geradeaus oder durch eine Unterführung. Jedes Tor steht für einen Port, und nur das mit dem freigegebenen geht auf. Beim falschen gibt es einen Crash, das Spiel erklärt die Regel und mauert das Tor zu, und du fährst mit dem verbeulten Wagen weiter, verfolgt von einer Streife des IDS. Beim fünften DENY ist er Schrott, ein grüner Patch nimmt eine Beule weg. Die drei Ports stehen von Anfang an im Bild und werden vor den Toren größer, du kannst also schon unterwegs überlegen. Wer trödelt, wird angegriffen: Ein Botnetz bremst dich mit SYN-Floods, gefälschte RST-Pakete stellen den Motor ab, Ransomware sperrt das Nitro, ein Man in the Middle fälscht die Anzeige, und ein Phisher wirft Köder aus. E feuert eine DROP-Regel ab, Q baut eine Mauer hinter dir. Vor einer Firewall greift niemand an. Beim letzten Auftrag kommt ein Zero-Day: Sein Impuls legt die Elektronik lahm, eine Mauer dazwischen hält ihn ab. Leuchtende Streifen auf der Straße beschleunigen, und wer Driften, Sprünge und knappe Überholmanöver schnell aneinanderreiht, bekommt mit **Flow** bis zu 4,5-fache Punkte. Am Ende gibt es eine Note. Pfeile auf der Straße, die Karte und das Lichtsignal am Himmel zeigen den Weg.

**Dæmon** ist das dritte Spiel, ein düsteres Action-Rollenspiel von schräg oben. Unter dem Rechenzentrum liegt ein Verlies, und jede Kammer gehört zu einem Weg der Matrix. Der Codex oben links zeigt, welche Ports dort freigegeben sind. Verhüllte Dienste tragen ihren Port zum Altar: Steht er im Codex, lass sie durch, das heilt dich. Steht er nicht drin, ist es ein verkleideter Daemon, und ein Schlag nimmt ihm die Tarnung. Wer einen erlaubten Dienst trifft, hat einen False Positive und verliert Leben. Die Feuerwand (Rechtsklick oder 1) kennt die Regeln und verbrennt nur, was nicht freigegeben ist. Dazu kommen DROP, Traceroute und RST als Zauber (2 bis 4), Ausweichen mit der Leertaste, Kaffee mit Q, Beute in vier Seltenheiten und die Tasche mit I. Linksklick geht und schlägt, WASD geht auch. Auf **Normal** schlagen höchstens zwei Gegner gleichzeitig zu, Leben kommt nach drei Sekunden ohne Treffer langsam zurück, und ein übriger Kaffee rettet dich vor einem tödlichen Treffer. Wer es härter mag, stellt in der Ebenenauswahl auf **Schwer** um und bekommt mehr Punkte. Fünf Ebenen mit je einem Endgegner, von der Gruft der Altsysteme bis Port 0. In den tieferen Ebenen sind Zeilen im Codex verbrannt, bis du die Regelrolle findest. Stufe, Ausrüstung, Sterne und Bestwerte bleiben im Browser gespeichert. Am Ende steht jeder Port mit seiner Regel in der Liste.

Die Taste **Grafik** wählt in allen drei Spielen zwischen Auto, Ultra, Hoch und Sparsam und zeigt die Bilder pro Sekunde. Auto misst beim Start eines Levels kurz, wie viele Bildpunkte der Rechner auf diesem Bildschirm schafft, und folgt danach dem Tempo. Ultra zeichnet das Bild bis zu doppelt so fein wie der Bildschirm, mit schärferen Spiegelungen und weiterer Sicht, und ist für starke Grafikkarten gedacht. Starke Karten bekommen es unter Auto von selbst.

- WASD fährt, die Leertaste ist die Handbremse, Umschalt gibt Nitro. Driften und Springen füllen es wieder auf.
- 1, 2 und 3 wechseln den Wagen. I holt einen Tipp und kostet fünf Sekunden TTL.
- C schaut zurück, V wechselt die Ansicht, P hält an. Ein Gamepad geht auch.
- Ohne Auftrag fährst du frei durch die Stadt. An jeder Firewall erzählt Ziggy, wer dort mit wem spricht.

Die Szene braucht WebGL. Ohne WebGL öffnet sich eine einfachere Fassung des Rundgangs ohne Mission.

Der ASCII-Weihnachtsbaum steht auf der Startseite. Der Grinch-Modus blendet ihn aus. Bei reduzierter Bewegung bleibt der Baum statisch.

## Installation mit Docker Compose v2

Docker Engine für Linux oder Docker Desktop im Linux-Container-Modus starten.
Auf Windows die Shell-Befehle in WSL ausführen. Auf macOS und Linux das Terminal verwenden.
Der Standardport 8080 muss frei sein.

### Aus der Registry

```sh
mkdir -p nutastack && cd nutastack
curl -fL https://github.com/martinlause/NutaStack/releases/download/v0.6.5/compose.yaml -o compose.yaml
docker compose pull
docker compose up -d --wait
docker compose exec nutastack cat /data/access-key
```

[Anmeldung öffnen](http://127.0.0.1:8080) und den Zugangsschlüssel aus dem Terminal einfügen.
Den Schlüssel privat halten. Er gilt für den gesamten Datenbestand. Nach zwölf Stunden oder einem Neustart
über die Startseite erneut anmelden. Die Adresse `localhost` ist alternativ möglich. Beim gewählten Hostnamen bleiben.

### Aus einem Release-Archiv

Unter [Releases](https://github.com/martinlause/NutaStack/releases/tag/v0.6.5) die Datei
`compose.yaml`, das passende Image und die Datei `SHA256SUMS-containers.txt` in denselben Ordner laden.
Das Image nicht entpacken.

| Plattform des Docker-Hosts | Archiv |
| --- | --- |
| Linux auf Intel oder AMD, Intel-Mac, Windows x64 mit Docker Desktop | `nutastack-0.6.5-linux-amd64.tar.gz` |
| Linux ARM64, Apple Silicon | `nutastack-0.6.5-linux-arm64.tar.gz` |

Im Download-Ordner ausführen. Für ARM64 in der ersten Zeile `amd64` durch `arm64` ersetzen.
Bei einem Prüffehler abbrechen.

```sh
arch=amd64
file="nutastack-0.6.5-linux-$arch.tar.gz"
grep -F "  $file" SHA256SUMS-containers.txt | shasum -a 256 -c - &&
grep -F '  compose.yaml' SHA256SUMS-containers.txt | shasum -a 256 -c - &&
docker load -i "$file" &&
docker tag nutastack-standalone:0.6.5 ghcr.io/martinlause/nutastack:0.6.5 &&
docker compose up --pull never -d --wait &&
docker compose exec nutastack cat /data/access-key
```

### Aus Quellcode bauen

Im Checkout mit Dockerfile und compose.yaml ausführen.
Der Build lädt das Basisimage, Debian-Pakete und Python-Abhängigkeiten und prüft die Anwendung mit temporären Daten.

```sh
docker build -t nutastack-standalone:0.6.5 .
NUTASTACK_IMAGE=nutastack-standalone:0.6.5 docker compose up --pull never -d --wait
docker compose exec nutastack cat /data/access-key
```

## Betrieb und Schutz der Daten

- Die Portfreigabe ist auf 127.0.0.1 beschränkt. Keine direkte Freigabe im LAN oder Internet. Für einen entfernten Docker-Host etwa `ssh -N -L 8080:127.0.0.1:8080 user@server` nutzen. Für die Bedienung im eigenen Netz über HTTPS gibt es die [Installation als Dienst](docs/proxmox-de.md).
- Vor dem Start kann in einer Datei `.env` mit `NUTASTACK_PORT=8787` ein anderer freier Port festgelegt werden. Im Browser und SSH-Tunnel denselben Port verwenden.
- Das Volume `nutastack_data` enthält Projekte, Profile, die lokale Datenbank und den Zugangsschlüssel. Nur eine Instanz pro Volume betreiben. Browserdaten können an Hostname und Port gebunden sein.
- Der zentrale Profilstore hält Prism-Passwörter und KI-Schlüssel nur im Arbeitsspeicher. Nach einem Neustart erneut eingeben. Das gilt auch, wenn die Oberfläche Speichern anbietet.
- Status mit `docker compose ps` prüfen. Bei Startproblemen `docker compose logs --tail=80 nutastack` verwenden. Protokolle vor Weitergabe auf interne Daten prüfen.
- Zum Stoppen `docker compose down` verwenden. **Die Option -v löscht auch das Datenvolume.**

## Backup und Updates

Vor einem Wechsel laufende Arbeiten speichern, den Dienst stoppen und das gesamte Volume sichern.
Das folgende Beispiel erzeugt ein vertrauliches Archiv im aktuellen Ordner. Den Sicherungspfad außerhalb des Build-Kontexts aufbewahren.

```sh
umask 077
docker compose stop
docker compose run --rm --no-deps -T --entrypoint tar nutastack -C /data -czf - . > "nutastack-$(date +%Y%m%d-%H%M%S).tar.gz"
docker compose start
```

Die Compose-Datei verwendet standardmäßig die feste Version 0.6.5. Für ein Upgrade die Compose-Datei des neuen Releases verwenden oder in `.env` die gewünschte Image-Version als `NUTASTACK_IMAGE=ghcr.io/martinlause/nutastack:latest` festlegen. Anschließend diese Befehle ausführen.

```sh
docker compose pull
docker compose up -d --wait
docker compose ps
```

`latest` wird erst beim Abruf aktualisiert. Die automatische Desktop-Installation gilt nur für die Desktop-App.
Bei Offline-Installationen stattdessen das neue Archiv mit der passenden Compose-Datei laden.
Für einen Rückwechsel das vorherige Image mit der dazugehörigen Datensicherung verwenden.

## Veröffentlichung auf GitHub

Der [Container-Workflow](.github/workflows/container.yml) baut für Linux AMD64 und ARM64 bei Veröffentlichung eines stabilen GitHub-Releases. Das Release-Tag muss zur Version in pyproject.toml passen. Alternativ ist der manuelle Start auf main möglich. Beide Plattformen durchlaufen den Build und einen Compose-Starttest. Erst danach veröffentlicht der Workflow die Versionsnummer und latest als gemeinsame Plattformliste unter ghcr.io/martinlause/nutastack.

Vor einer neuen Version auch die feste Version in compose.yaml anpassen. Die Offline-Archive liegen sieben Tage als Workflow-Artefakte bereit. Für die dauerhafte Bereitstellung die Archive mit compose.yaml und den SHA-256-Prüfsummen separat an das Release anhängen.
