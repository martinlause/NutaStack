# NutaStack

NutaStack combines NutaFlow, NutaDoc and NutAPI in one desktop app.

- NutaFlow creates firewall matrices and imports Prism Central inventories.
- NutaDoc documents Prism Central and VMware vCenter environments.
- NutAPI builds, simulates and runs read-only Prism queries.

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
