# NutaStack desktop.4 auf dem Mac öffnen

Lade das passende ZIP und die gleichnamige Datei mit der Endung `.zip.sha256` aus dem [GitHub-Release](https://github.com/martinlause/NutaStack/releases/tag/v0.2.1-desktop.4). Für Macs mit Apple Silicon ist das Paket `macOS-arm64` vorgesehen, für Intel-Macs das Paket `macOS-x64`.

## Einzelne App freigeben

1. Entpacke das ZIP und versuche, NutaStack zu öffnen. Klicke bei der Meldung auf **Abbrechen**.
2. Öffne **Systemeinstellungen → Datenschutz & Sicherheit**. Wenn bei NutaStack **Dennoch öffnen** angeboten wird, klicke darauf und bestätige den Start. [Apple-Anleitung](https://support.apple.com/de-de/102445)

## Bei gibt„beschädigt“, wenn der Schalter fehlt

Die folgenden Befehle prüfen das ZIP und entpacken eine frische Kopie. Die Namen gelten für Apple Silicon. Auf einem Intel-Mac ersetze `arm64` im Dateinamen durch `x64`. Beide Downloads müssen mit ihrem ursprünglichen Namen unter `Downloads` liegen.

```sh
cd ~/Downloads
shasum -a 256 -c NutaStack-0.2.1-desktop.4-macOS-arm64.zip.sha256
```

Fahre nur fort, wenn die Prüfsumme mit `OK` bestätigt wurde.

```sh
mkdir -p ~/Applications
ziel=$(mktemp -d "$HOME/Applications/NutaStack-desktop.4.XXXXXX")
ditto -x -k "$HOME/Downloads/NutaStack-0.2.1-desktop.4-macOS-arm64.zip" "$ziel"
codesign --verify --deep --strict --verbose=2 "$ziel/NutaStack.app"
```

Fahre nur fort, wenn die Signaturprüfung erfolgreich war. Der folgende Befehl entfernt das Download-Quarantäneattribut ausschließlich von dieser geprüften Kopie, falls es vorhanden ist. Die systemweiten Einstellungen bleiben unberührt.

```sh
if xattr -r "$ziel/NutaStack.app" | grep -q 'com.apple.quarantine'; then
  xattr -dr com.apple.quarantine "$ziel/NutaStack.app"
fi
open "$ziel/NutaStack.app"
```

Dieser Ablauf ist für den eigenen, verifizierten NutaStack-Download gedacht. Für eine regulär verteilte Mac-App sind Developer-ID-Signierung und Apple-Notarisierung vorgesehen. [Apple zu Gatekeeper](https://support.apple.com/de-de/102445)

## Terminal-Kurzbefehl für eine bereits geprüfte Kopie

Wenn das ZIP wie oben geprüft wurde und die App unter `Downloads` liegt, geht es auch direkt im Terminal. Falls deine App anders heißt, passe den Pfad an.

```sh
app="$HOME/Downloads/NutaStack.app"
codesign --verify --deep --strict "$app" &&
  xattr -dr com.apple.quarantine "$app" &&
  open "$app"
```

[English instructions](macos-en.md)
