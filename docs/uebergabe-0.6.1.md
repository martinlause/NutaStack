# Übergabe NutaStack 0.6.1

Für ChatGPT/Codex. Stand: 23. Dezember 2026.

## Auftrag

NutaStack 0.6.1 fertigstellen und veröffentlichen. Der Code ist vollständig, es fehlen Merge, Signatur und Release. Danach auf dem neuen `main` weiterarbeiten, nicht auf älteren lokalen Arbeitskopien.

## Was 0.6.1 enthält

| Teil | Herkunft |
| --- | --- |
| Alles aus 0.6.0: Weihnachtsedition, Hardware-Inventar, Architekturdiagramme, Übergabepaket in NutaDoc | Tag `v0.6.0` (`eab0500`) |
| Docker-Container für Linux AMD64 und ARM64 mit Anleitung | `fe97084`, `1f1c854` |
| Neue Startseite als Rack und einheitliches Aussehen aller Werkzeuge | `54384af` (PR 13) |
| Versionsnummer 0.6.1 und ein stabilerer UI-Test | dieser Branch |

An den Funktionen aus 0.6.0 wurde nichts entfernt. Die Weihnachtsgrüße, „Save the Cluster“, Suche, Projektsicherung und Import sind auf der Startseite nur neu angeordnet.

## Regeln für die Oberfläche

- Gemeinsame Farben, Schrift und Leiste stehen in `desktop/src/nutaflow_desktop/static/stack-shell.css`. Nur dort ändern, nicht je Werkzeug.
- `stack.css` und `stack-home.js` gelten für die Startseite, `stack-motion.js` enthält alle Animationen, `workspace.js` die Projektleiste und die Projektliste.
- Graphit und Metallgrau, eine Kabelfarbe je Werkzeug, Schrift Sofia Sans (lokal unter `static/fonts`). Keine Verläufe, kein Glow, keine Emojis in Überschriften.
- Animationen müssen bei „Bewegung reduzieren“ entfallen. Dafür gibt es `StackMotion.calm()`.
- Neue Texte brauchen `data-suite-de` und `data-suite-en` sowie einen Eintrag für alle übrigen Sprachen in `suite-text.js`. `check_language_catalog.mjs` prüft das.
- Ein auf der Startseite gelöschtes Projekt wird erst nach 7 Sekunden oder beim Verlassen der Seite endgültig gelöscht. Bis dahin geht „Rückgängig“.

## Veröffentlichen

1. Den Pull Request für 0.6.1 nach `main` mergen. Er enthält den Commit aus PR 13, dieser muss nicht getrennt gemergt werden. Als Merge-Commit mergen, nicht als Squash, sonst bleibt PR 13 offen.
2. Auf die Builds von macOS und Windows für den Merge-Commit warten und die drei ZIPs mit ihren `.sha256`-Dateien herunterladen. Prüfsummen vergleichen.
3. Jedes ZIP auf dem Mac mit `packaging/sign_desktop_update.py` signieren (Tag `v0.6.1`, Ziele `macOS-arm64`, `macOS-x64`, `Windows-x64`). Die Umgebungsvariable `NUTASTACK_UPDATE_PUBLIC_KEY` muss den Wert der gleichnamigen GitHub-Variable haben. Der private Schlüssel bleibt auf dem Mac und kommt weder in das Repository noch in einen Chat.
4. Release `v0.6.1` auf dem Merge-Commit anlegen, mit den neun Desktop-Dateien (je ZIP, `.sha256`, `.sig`) und `compose.yaml`.
5. Die Veröffentlichung startet den Container-Workflow. Danach die beiden Linux-Archive aus den Workflow-Artefakten und `SHA256SUMS-containers.txt` (Archive und `compose.yaml`) an das Release hängen. Die Artefakte verfallen nach sieben Tagen.
6. Prüfen: Eine installierte 0.6.0 bietet 0.6.1 an, und `docker compose pull` lädt das Image `0.6.1`.

Die Download-Links in `README.md` und `START.md` sowie das Image in `compose.yaml` zeigen schon auf 0.6.1. Sie funktionieren erst nach dem Release, deshalb Merge und Veröffentlichung zeitnah hintereinander ausführen.

## Tests

```sh
export PYTHONPATH=.:desktop/src:live-source:nutadoc
python tests/smoke.py
python tests/check_updates.py
python -m unittest discover -s tests -p 'test*.py'
python tests/check_workspace.py
python tests/check_xmas_inventory.py   # braucht pdftotext
PYTHONPATH=nutadoc:tests python tests/check_nutadoc_art.py
python -m container.check
node tests/check_language_catalog.mjs
node tests/check_matrix_locales.mjs
# Browser-Tests, brauchen Playwright; CHROME ist der Pfad zu Chrome oder Chromium
CHROME=/pfad/zu/chrome python tests/check_suite_ui.py
CHROME=/pfad/zu/chrome python tests/check_flow3d.py
CHROME=/pfad/zu/chrome python tests/check_flow_game.py
```

Alle liefen am 23. Dezember unter Linux durch.

## Noch nicht geprüft

- Die fertigen macOS- und Windows-Pakete von Hand mit der neuen Oberfläche.
- Der Docker-Build selbst. Geprüft ist nur der Selbsttest `container.check`.
- `stack-shell.css` und `workspace.js` auf NKP. Ohne die Route `/fonts/` erscheint dort die Systemschrift.

## Bei der nächsten Version

Die Nummer steht in `pyproject.toml`, `desktop/src/nutaflow_desktop/updates.py` (`CURRENT_TAG`), `desktop/NutaFlow.spec` (dazu `CFBundleVersion`), `desktop/nutaflow_app.py`, `compose.yaml`, `README.md` und `START.md`.
