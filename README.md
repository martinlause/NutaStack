# NutaStack

NutaStack combines NutaFlow, NutaDoc, NutAPI and NutaLLM in a desktop app or a standalone Linux container.

- NutaFlow creates firewall matrices and imports Prism Central inventories.
- NutaDoc documents Prism Central and VMware vCenter environments as PDF, Word, Markdown and an interactive HTML file with search, zoomable plans and a 3D view of the data center. Plans can be edited in draw.io. It can repeat the collection on a schedule and keep the document up to date ([details](docs/nutadoc.md)).
- NutAPI builds, simulates and runs read-only Prism queries.
- NutaLLM connects to a separately configured AI provider.

## NutaFlow 3D walkthrough

Open the flow diagram and select **3D → Walkthrough**. Each gate groups planned firewall rules for one directed pair of endpoints. The scene uses the selected products and filters. Packets illustrate the rules and do not measure traffic.

The walkway curves between platforms. Higher port numbers put a platform higher up. A logarithmic scale keeps ports such as 53, 443 and 9440 distinguishable. A range uses its first port. Rules without a numeric port sit at the base. Choose a different port to change the height of that path. The elevation profile on larger screens marks your current path in yellow.

You run through the scene as a small data packet. Gates open as you come near, and the display counts the paths you have visited.

- Click the scene, then run with WASD or the arrow keys. Space jumps, Shift sprints. Drag to look around or turn with Q and E. V switches between the camera behind the packet and its own view. F fills the screen, N turns the sound on or off.
- Press M to jump to a path on the map. Page Up and Page Down step between paths. Touch controls are available on the scene.
- Select a port to inspect its rule. Switch to **Single path** to isolate it. Orange globes identify Internet endpoints.
- Press 0 to reset the camera or Escape to return to the overview.

**Start port mission** turns the rules into a game. Each of up to ten firewalls has three ports, and only one is allowed between the two endpoints. A wrong port costs one of three shields. The TTL counts down, right answers add to it. Between the firewalls there are gaps, beams, moving and turning barriers and springs. The result shows a rank from S to D and lists the ports with their services. P or Escape pauses.

**Real Game Mode** (G) adds the platform game: you can fall off the path, every port hangs above the gate as a question block to hit from below, coins and bugs wait on the ramps, and a flag marks the end of a mission. Ziggy, the guard at each firewall, explains who talks to whom and what each port is for (I). Press Space again in the air for a second jump, which also saves you when you missed the edge. C is a short dash that runs through bugs, X dives to the ground and squashes every bug nearby. Coins in quick succession are worth more and more. A ring on the ground shows where you will land. A mission starts with 64 seconds of TTL, and a hint from Ziggy costs five of them.

The Real Game Mode is set in a deep trench on the surface of a giant monolith, with a battle in the sky above it. R takes off with a glider and lands again. **Start trench run** is the big mission: three firewalls on foot, then a flight through the trench past beams, spam cannons and bugs, through the allowed port of six more firewalls, and finally the shot of a network plug into the right port of the core. The glider flies calmly and slows down even more in front of a firewall, so there is time to read the ports. Shift gives thrust, T switches to the pro speed, which is twice as fast. WASD steers, Space shoots, Q and E roll. The TTL is filled up to 255 seconds when you board. A wrong port costs one of three shields.

**Firewall City** is the alternative to running: a drive through a rainy city at night. The island has winding streets, a river, a ring of elevated roads, a skyway above it and a tunnel below. Every order leads to a firewall with three gates on three levels: over a ramp, straight on, or through an underpass. Each gate stands for a port, and only the allowed one opens. A wrong one ends in a crash, the game explains the rule and walls that gate up, and you go on in the dented car with an IDS patrol behind you. The fifth DENY turns the car into scrap, a green patch takes a dent out. Whoever dawdles is attacked: a botnet slows you down with SYN floods, forged RST packets cut the engine, ransomware locks the nitro, a man in the middle forges the display, and a phisher drops bait. E fires a DROP rule, Q puts a wall behind the car, and nobody attacks in front of a firewall. A zero-day waits on the last order: its pulse knocks out the electronics, and a wall in between keeps it away. Glowing strips on the street speed the car up, and drifts, jumps and close calls in quick succession build **Flow**, which multiplies points by up to 4.5. The result shows a rank. The three ports are on the screen from the start of an order and grow on the way to the gates. Arrows on the street, the map and the signal in the sky show the way. WASD drives, Space is the handbrake, Shift gives nitro, 1 to 3 change the car, I asks for a hint, C looks back, V changes the view, P pauses. A gamepad works too. Without an order you drive freely, and Ziggy explains each firewall you pass.

**Dæmon** is the third game, a dark action role-playing game seen from above. A dungeon lies below the data centre, and every room belongs to one way of the matrix. The codex shows which ports are allowed there. Cloaked services carry their port to the altar: if it is in the codex, let them pass and be healed. If not, it is a daemon in disguise, and a blow takes the cloak away. Hitting an allowed service is a false positive and costs life. The wall of fire (right click or 1) knows the rules and burns only what is not allowed. DROP, Traceroute and RST are further spells (2 to 4), Space dashes, Q drinks a coffee, I opens the bag, E puts on what was found, Escape pauses. A left click walks and strikes, WASD works too. On **Normal** at most two enemies strike at a time, life slowly returns after three seconds without a hit, and a coffee left over saves you from a deadly blow. **Hard** can be chosen with the floors and gives more points. Five floors end with a boss each, from the crypt of legacy systems to Port 0. On deeper floors lines of the codex are burnt until somebody finds the rule scroll. The knight, stars and best scores stay in the browser, and the result lists every port with its rule.

The **Graphics** button in all three games chooses between automatic, ultra, high and low picture quality and shows the pictures per second. Automatic times a few pictures at the start of a level, picks what this computer can draw on this screen, and follows the speed afterwards. Ultra draws up to twice as fine as the screen, with sharper mirrors and a wider view, for strong graphics cards. Automatic turns it on by itself where it fits.

The scene needs WebGL. Without it, a simpler version of the walkthrough without the mission opens.

The home screen shows an ASCII Christmas tree. Grinch mode hides it across the suite. Reduced motion keeps the tree still.

## Standalone container

[Docker setup, backup and updates (Deutsch)](START.md) · [Service on Proxmox or Ubuntu (Deutsch)](docs/proxmox-de.md) · [Kubernetes on NKP (Deutsch)](docs/nkp-de.md) · [Release downloads](https://github.com/martinlause/NutaStack/releases/tag/v0.6.5)

Docker Compose v2 selects Linux AMD64 or ARM64 automatically. Run these commands from a new directory:

```sh
curl -fL https://github.com/martinlause/NutaStack/releases/download/v0.6.5/compose.yaml -o compose.yaml
docker compose pull
docker compose up -d --wait
docker compose exec nutastack cat /data/access-key
```

Open [NutaStack](http://127.0.0.1:8080) and enter the key privately. This is a single-user workspace bound to loopback.
Projects persist in the `nutastack_data` volume. Shared profile passwords and AI keys must be re-entered after restart.
Back up the volume before changing versions. Container upgrades use Docker Compose, independently of desktop updates.

## Desktop

Download the macOS or Windows archive from GitHub Releases. Extract it and
open the NutaStack application. Windows uses the Microsoft Edge WebView2 runtime.
The desktop service listens on a local loopback address. External AI
connections are configured under **Einstellungen · Externe KI**.

To build from source with Python 3.12:

```sh
python -m pip install ".[desktop]"
python -m PyInstaller --noconfirm desktop/NutaFlow.spec
```

Project code is available under the [MIT License](LICENSE). See the
[third-party notices](THIRD_PARTY_NOTICES.md) for bundled components.

### Automatische Desktop-Updates

NutaStack prüft beim Start im Hintergrund auf neue signierte Releases für macOS (Apple Silicon und Intel) sowie Windows x64, wenn das installierte Paket den öffentlichen Update-Schlüssel enthält. Ein vollständig geladenes und geprüftes Paket wird beim nächsten Start verwendet. Die Projektdateien und Einstellungen liegen weiterhin im bestehenden Anwendungsdatenordner. Die Schaltfläche für die manuelle Update-Prüfung bleibt verfügbar.

Für Release-Builds enthält die GitHub-Variable `NUTASTACK_UPDATE_PUBLIC_KEY` den Base64-kodierten rohen Ed25519-Schlüssel (32 Bytes). Der private Schlüssel bleibt außerhalb von GitHub und der Anwendung. Die Release-Workflows erzeugen plattformspezifische ZIPs und SHA-256-Dateien. Die Version der Builds stammt aus `CURRENT_TAG` in `updates.py`. Nach der Prüfung jedes ZIPs erzeugt das Signierskript die zugehörige `.zip.sig`:

```sh
PYTHONPATH=desktop/src python packaging/sign_desktop_update.py \
  v0.2.1-desktop.4 macOS-arm64 NutaStack-0.2.1-desktop.4-macOS-arm64.zip \
  --private-key /path/to/offline-signing-key.pem
```

Der veröffentlichte GitHub-Release benötigt pro Plattform das ZIP sowie die gleichnamigen `.sha256`- und `.sig`-Dateien. Für die Funktionsprüfung muss ein Paket mit eingebettetem Schlüssel einmal installiert und gegen einen neueren signierten Release getestet werden.

### Start auf macOS · Starting on macOS

Wenn macOS den Start blockiert, folge der [deutschen Anleitung mit Terminal-Befehl](docs/macos-de.md).

If macOS blocks the app from opening, see the [English instructions with the Terminal command](docs/macos-en.md).

Nach der Update-Prüfung lässt sich ein signiertes Update direkt über **Update installieren und neu starten** anwenden. NutaStack prüft das Paket, beendet die laufende App und startet die neue Version. Der bisherige Startpunkt führt beim nächsten Öffnen ebenfalls zur neuen Version.


## NutaLLM in der Standalone-App / NutaLLM in the standalone app

NutaLLM läuft lokal in NutaStack und verwendet die gemeinsame KI-Anbindung. In der gemeinsamen Navigation „KI-Anbindung“ öffnen. Die Einrichtung liegt zentral im NutaStack-Arbeitsbereich. Anbieter, Basis-URL und Modell auswählen, Verbindung testen und speichern. Für Ollama die lokale Anwendung separat installieren und starten, das gewünschte Modell herunterladen und „Ollama (lokal)“ auswählen. Die Standardadresse ist http://127.0.0.1:11434/v1. Der Modellname muss einem installierten Modell entsprechen. Ein Modell wird nicht mit NutaStack ausgeliefert. OpenAI-kompatible Modelle müssen Werkzeugaufrufe unterstützen, um die Diagnosewerkzeuge im Chat zu nutzen.

Gespräche liegen lokal im NutaStack-Datenordner. Die ausgewählte KI erhält die Chatnachrichten und die für die Anfrage benötigten Werkzeugergebnisse. Bei einer externen KI verlassen diese Daten den Rechner. Diagnose und lesende Abfragen sind direkt nutzbar. Änderungen erfordern eine ausdrückliche Freigabe im Chat. Ohne zusätzliche Wissensquelle steht keine vollständige NutaVault-KB zur Verfügung.

NutaLLM runs locally inside NutaStack and uses the shared AI connection. Open “AI connection” in the shared navigation. Setup lives in the central NutaStack workspace. Then choose the provider, base URL and model, test and save. For Ollama, separately install and start Ollama and download your model. Choose “Ollama (local)” with http://127.0.0.1:11434/v1 and the exact installed model name. NutaStack does not bundle model weights. OpenAI-compatible models need tool calling support to use the diagnostic tools in chat.

Conversations are stored in the local NutaStack data folder. The selected model receives chat messages and relevant tool results. With a remote provider, this data leaves your computer. Diagnostics and read-only queries are available directly. Changes require explicit approval in chat. The full NutaVault knowledge base requires a separate knowledge source.

NutAPI links directly to the German and English documentation at https://nutastack.de/api-bible/ in both the simulator and live view.


## Gemeinsames Menü / Shared menu

Minigames, Saison-Effekte und technische Details stehen im Drei-Punkte-Menü der gemeinsamen NutaStack-Navigation. Die Spiele öffnen im NutaStack-Arbeitsbereich. Tetris, 2048, Snake und Dino laufen lokal. Doom und seine versteckte Freischaltung sind in den Standalone-Paketen nicht enthalten. Das Workflow-Lab öffnet über dasselbe Menü die aktuelle NutaFlow-Projektansicht.

Minigames, seasonal effects and technical details are available from the three-dot menu in the shared NutaStack navigation. Games open in the NutaStack workspace. Tetris, 2048, Snake and Dino run locally. Standalone packages do not contain Doom or its hidden unlock. The same menu opens the workflow lab in the current NutaFlow project view.
