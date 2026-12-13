# NutaLLM Appliance installieren

**Zwei Varianten:** `NutaLLM-Appliance-0.1.2.ova` (ohne Modell: Claude, ChatGPT oder ein eigenes Modell des Kunden) und `NutaLLM-Appliance-CPU-0.2.1.ova` (mit eingebautem Modell, das auf der CPU läuft, siehe Abschnitt „Variante CPU“ am Ende). Alles andere gilt für beide.

Diese Kurzanleitung gilt für `NutaLLM-Appliance-0.1.2.ova`. NutaLLM ist ein Support-Assistent, der Nutanix-Cluster (Prism Central) und
VMware vCenter abfragt und Fragen dazu beantwortet. Änderungen am System macht er nur nach ausdrücklicher Freigabe im Chat.
Als Sprachmodell nutzt die Appliance **Claude**, **ChatGPT/OpenAI** oder ein **lokales Modell** des Kunden mit OpenAI-kompatibler Schnittstelle
(zum Beispiel Ollama, vLLM, LM Studio oder Nutanix Enterprise AI). Ein Modell selbst ist nicht in der Appliance enthalten.

**Nutanix-Wissensdatenbank dabei:** Beide Varianten bringen rund 2.700 Nutanix-KB-Artikel (Stand der Sammlung siehe Antwort unter „Quelle“) als zweite, kleine Platte mit. NutaLLM durchsucht sie bei Fachfragen zuerst und nennt die KB-Nummer als Link; der Link öffnet die lokale Kopie, dort steht der Link zum Originalartikel im Nutanix-Portal (verbindlich ist immer das Original). Interne Nutanix-Notizen sind nicht enthalten. Die Platte (20 MB, Name `NUTAKB`) muss beim Import dranbleiben; ohne sie arbeitet NutaLLM wie bisher, nur ohne KB-Belege.

**Voraussetzungen**

- 2 vCPU, 4 GiB RAM, 10 GiB Disk, eine Netzwerkkarte (DHCP oder feste IP per DHCP-Reservierung).
- Beim **ersten Start** braucht die VM DNS und HTTPS-Zugriff auf die Ubuntu- und Python-Paketquellen
  (`archive.ubuntu.com`, `security.ubuntu.com`, `pypi.org`, `files.pythonhosted.org`). Danach nicht mehr.
- Für Claude oder OpenAI später ausgehendes HTTPS zum Anbieter (`api.anthropic.com` beziehungsweise `api.openai.com`).
  Bei einem lokalen Modell reicht die Verbindung zum Modell-Server.
- Die Appliance muss Prism Central (TCP 9440) beziehungsweise das vCenter (TCP 443) erreichen. Der Browser der Anwender braucht TCP 443 zur Appliance.

## Vor dem Import

1. OVA und `.sha256`-Datei gemeinsam übertragen.
2. Prüfsumme kontrollieren:

   ```sh
   shasum -a 256 -c NutaLLM-Appliance-0.1.2.ova.sha256
   ```

## VMware ESXi / vCenter

1. Im vSphere Client Datacenter, Cluster oder Host auswählen, **Actions → Deploy OVF Template**.
2. **Local file**, die OVA hochladen.
3. Name, Ziel und Datastore wählen (Thin Provisioning genügt).
4. Das OVA-Netz **VM Network** der Management-Portgruppe zuordnen.
5. Die Vorgaben im Schritt **Customize template** beibehalten; die eingebetteten Eigenschaften (cloud-init `user-data`) nicht entfernen.
6. Fertigstellen, VM einschalten, Konsole öffnen.

Alternativ mit dem OVF Tool:

```sh
ovftool --acceptAllEulas --diskMode=thin --name="NutaLLM" --datastore="DATASTORE" \
  --network="MANAGEMENT-PORTGROUP" NutaLLM-Appliance-0.1.2.ova \
  'vi://BENUTZER@VCENTER/DATACENTER/host/CLUSTER/ESXI-HOST'
```

## Nutanix AHV / Prism Central

Voraussetzung ist eine Prism-Central-Version mit **OVA Management**.

1. In Prism Central **Infrastructure → Compute & Storage → OVAs → Upload OVA**, Zielcluster wählen und die OVA hochladen.
2. Nach dem Upload die OVA markieren, **Actions → Deploy as VM**.
3. 2 vCPU und 4 GiB RAM beibehalten, die Netzwerkkarte dem AHV-Subnetz zuordnen.
4. Die Customization-Einstellungen unverändert lassen (sie enthalten die cloud-init-Daten). BIOS-Modus beibehalten, Secure Boot nicht aktivieren.
5. VM erstellen, einschalten, Konsole öffnen.

Ohne den Bereich **OVAs** in Prism Central ist ein reiner Disk-Import kein Ersatz: Die eingebetteten cloud-init-Daten gingen verloren.

## Erster Start

Cloud-init installiert beim ersten Start die Software. Das dauert je nach Internetanbindung **5 bis 10 Minuten**.
Fertig ist es, wenn die Konsole (VM-Konsole, Anmeldebildschirm) **„NutaLLM ist bereit“** mit URL, Benutzer `admin` und einem zufälligen Passwort anzeigt
(auch in `/root/NUTALLM_INITIAL_CREDENTIALS`). Alternativ nach 5 bis 10 Minuten die IP-Adresse der VM (Prism/vCenter) im Browser öffnen; das Passwort steht dann nur in dieser Datei beziehungsweise auf der Konsole.

1. Die URL im Browser öffnen. Das Zertifikat ist selbstsigniert (Warnung ist erwartbar); später durch ein Kundenzertifikat ersetzen (siehe unten).
2. Mit `admin` und dem Konsolen-Passwort anmelden.
3. Beim ersten Öffnen erscheint **KI-Anbindung**. Anbieter wählen und eintragen:
   - **Claude:** API-Schlüssel aus der Anthropic Console, Modellname (zum Beispiel `claude-sonnet-5-5`).
   - **OpenAI / ChatGPT:** API-Schlüssel, Modellname.
   - **Lokales Modell:** Adresse bis `/v1` (zum Beispiel `http://10.0.0.5:11434/v1` bei Ollama), Modellname wie im Server,
     Schlüssel oft egal (dann irgendein Text). Bei einem eigenen Zertifikat unter *Erweitert* die CA einfügen.
   - **Kontextfenster:** so groß wie das Modell es unterstützt (Claude 200000, lokale Modelle oft 8192 bis 32768).
4. **Testen und speichern.** Es wird eine Testfrage gestellt; gespeichert wird nur, wenn sie klappt. Der Schlüssel liegt danach verschlüsselt auf der Appliance.
5. Oben **Verbinden**: Prism Central oder vCenter mit einem **Lese-Konto** eintragen. Passwörter bleiben nur im Arbeitsspeicher und gehen nie an das Modell.

## Betrieb

- **Weitere Benutzer** anlegen oder Passwort ändern (an der VM-Konsole oder per SSH als Administrator der VM):
  `sudo nutallm-passwd <benutzer>`. Jeder Benutzer hat eigene Gespräche.
- **Eigenes Zertifikat:** `/etc/nginx/nutallm.crt` und `/etc/nginx/nutallm.key` ersetzen, dann `sudo systemctl reload nginx`.
- **Modell wechseln:** jederzeit in der Oberfläche unter **KI-Anbindung**.
- **Daten:** Gespräche und Protokoll liegen in `/data/nutallm.db`. Sichern: VM-Snapshot oder diese Datei kopieren.
- **Datenschutz:** Bei Claude und OpenAI gehen die Fragen samt gelesener Cluster-Daten an den Anbieter. Wer das nicht möchte, nimmt ein lokales Modell.

## Fehlersuche

```sh
sudo cloud-init status --long
sudo journalctl -u cloud-final -u nutallm -u nginx --no-pager
sudo systemctl status nutallm nginx
sudo cat /root/NUTALLM_INITIAL_CREDENTIALS
```

Bleibt cloud-init beim Paketdownload hängen, zuerst DNS, Gateway, Proxy und die HTTPS-Freigaben prüfen.
Ohne übernommene OVF-/cloud-init-Daten wird die Anwendung nicht installiert.

## Variante CPU: eingebautes Modell ohne GPU

Die Datei `NutaLLM-Appliance-CPU-0.2.1.ova` bringt ein kleines Sprachmodell (Qwen3-4B, 4-Bit) mit `llama.cpp` mit, das direkt in der VM auf der CPU läuft.
Kein Schlüssel, kein Anbieter-Konto, keine Daten verlassen das Kundennetz. Unter **KI-Anbindung** bleibt jederzeit der Wechsel zu Claude, ChatGPT oder einem anderen Modell möglich.

**Ressourcen:** 8 vCPU und 8 GiB RAM sind voreingestellt. **Mehr Kerne zuweisen und die VM neu starten macht das Lesen der Anfragen fast linear schneller**
(Messung Prompt-Verarbeitung mit Qwen3-4B bei 4096 Token: 4 Kerne etwa 40 Token/s, 8 Kerne etwa 75, 16 Kerne etwa 130). Das Schreiben der Antwort wird dagegen vom Arbeitsspeicher begrenzt
(4 Kerne etwa 7 Token/s, 16 Kerne etwa 16) und gewinnt weniger. Die VM nutzt immer alle zugewiesenen Kerne.
Die CPU sollte AVX2 mitbringen und an die VM durchgereicht werden (bei ESXi nicht den EVC-Modus einer sehr alten CPU-Generation wählen, bei AHV den Host-CPU-Typ lassen).

**Erster Start:** Nach etwa 2 Minuten ist die Weboberfläche da. Das Modell (2,5 GB) lädt die VM danach aus dem Internet (`huggingface.co`, `github.com`), prüft die Prüfsumme und startet es,
je nach Leitung 2 bis 10 Minuten. Oben in NutaLLM steht dazu der Zustand („Lade Modell ... 42 %“), Fragen gehen erst, wenn es bereit ist.
Bei einem Fehler zeigt dort ein roter Hinweis die Ursache; nach Behebung `sudo systemctl start nutallm-llm-setup`.

**Ohne Internet in der VM:** Die beiden Dateien (`llama-b11552-bin-ubuntu-x64.tar.gz`, `Qwen3-4B-Q4_K_M.gguf`) am Rechner laden, nach `/data/models/` in der VM kopieren
(das Tarball unter dem Namen `llama.tgz`) und `sudo systemctl start nutallm-llm-setup` ausführen. Die Prüfsummen stehen in `/etc/nutallm/llm.env`.

**Wartezeiten (gemessen im Lab auf AHV, Intel Cascade Lake, Qwen3-4B, Anfragen mit Cluster-Abfrage):**

| vCPU | erste Frage nach dem Start | weitere Fragen mit Werkzeugen | Frage ohne Werkzeug |
|---|---|---|---|
| 8 | rund 3 Minuten | 1,5 bis 2,5 Minuten | rund 6 Sekunden |
| 16 | rund 2 Minuten | 1 bis 1,5 Minuten | rund 3 Sekunden |

Mit 4 vCPU dauert es etwa doppelt so lange wie mit 8 und ist nur zum Ausprobieren gedacht. **Für den echten Einsatz 16 vCPU oder mehr.** Der Grund: Jede Anfrage trägt die Beschreibung der Werkzeuge
(rund 7.000 Token) mit, und die muss die CPU lesen; das wird mit mehr Kernen fast linear schneller. Danach wird dieser gleichbleibende Anfang zwischengespeichert. Das Schreiben der Antwort wird vom Arbeitsspeicher
begrenzt und gewinnt nur wenig durch Kerne.

**Qualität:** Das kleine Modell beantwortet einfache Bestandsfragen (Hosts, Alerts, VMs) meist brauchbar, lässt aber bei offenen Fragen auch einmal das passende Werkzeug aus und liefert dann eine unvollständige Antwort
(im Test: „Wie viele VMs laufen?“ ohne Zählung). Bei mehrstufigen Analysen und Änderungen ist es deutlich unzuverlässiger als Claude oder ein großes Modell. Alle Änderungen brauchen weiterhin Ihre Freigabe.
Für schwierige Fälle auf Claude/ChatGPT umstellen.

**Größeres Modell:** In `/etc/nutallm/llm.env` `MODEL_URL`, `MODEL_FILE`, `MODEL_SHA256`, `MODEL_SIZE` und `MODEL_ALIAS` ändern (zum Beispiel Qwen3-8B Q4_K_M, 5 GB, etwa halb so schnell, 12 GiB RAM empfohlen), dann `sudo systemctl start nutallm-llm-setup`.
