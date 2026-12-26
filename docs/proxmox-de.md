# NutaStack als Dienst auf Proxmox

NutaStack läuft in einem eigenen kleinen Container (LXC) und startet mit dem Server. Bedient wird es im Browser, auf dem Mac oder PC wird nichts installiert.

Getestet ist die Installation mit Ubuntu 24.04. Eine VM mit Ubuntu 24.04 geht genauso, dann beginnt die Anleitung bei Schritt 2.

## 1. Container anlegen

In der Proxmox-Oberfläche:

1. Beim Speicher `local` unter **CT-Templates → Templates** die Vorlage `ubuntu-24.04-standard` laden.
2. **Erstelle CT** wählen: Hostname `nutastack`, ein Passwort, 8 GB Disk, 2 Kerne, 2048 MB Speicher, Netzwerk mit DHCP oder einer festen Adresse.
3. **Unprivilegierter Container** und **Nesting** bleiben eingeschaltet. Ubuntu braucht Nesting für seine Dienste.
4. Unter **Optionen → Beim Booten starten** den Autostart einschalten und den Container starten.

Oder in der Shell des Proxmox-Hosts. Speicher (`local-lvm`) und Netzwerkbrücke (`vmbr0`) an die eigene Umgebung anpassen:

```sh
pveam update
vorlage=$(pveam available --section system | awk '/ubuntu-24.04-standard/ {print $2}' | tail -n 1)
pveam download local "$vorlage"
id=$(pvesh get /cluster/nextid)
pct create "$id" "local:vztmpl/$vorlage" --hostname nutastack --unprivileged 1 --features nesting=1 \
  --cores 2 --memory 2048 --rootfs local-lvm:8 --net0 name=eth0,bridge=vmbr0,ip=dhcp --onboot 1 --start 1
pct enter "$id"
```

## 2. NutaStack installieren

In der Konsole des Containers als `root`:

```sh
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/martinlause/NutaStack/main/container/install.sh -o install.sh
bash install.sh
```

Eine bestimmte Version oder einen Entwicklungsstand installiert der Name dahinter, zum Beispiel `bash install.sh v0.7.0`.

Am Ende stehen die Adresse und der Zugangsschlüssel. Beides im Passwortmanager ablegen.

## 3. Im Browser öffnen

`https://` und die angezeigte Adresse öffnen, den Hinweis zum Zertifikat bestätigen und den Zugangsschlüssel eingeben. Der Hinweis erscheint, weil der Server sein Zertifikat selbst ausgestellt hat. Ein eigenes Zertifikat kommt nach `/etc/nutastack/tls.crt` und `/etc/nutastack/tls.key`, danach `systemctl restart nutastack`.

## Gut zu wissen

- **Eine Person.** Es gibt einen Zugangsschlüssel für den gesamten Datenbestand. Die Anmeldung gilt zwölf Stunden.
- **Nur im eigenen Netz oder über VPN.** Den Port nicht ins Internet freigeben.
- **Prism Central** wird vom Container aus abgefragt. Er braucht also selbst eine Verbindung dorthin. Ein VPN auf dem Mac oder PC reicht dafür nicht.
- **Passwörter für Prism und KI-Schlüssel** liegen nur im Arbeitsspeicher. Nach einem Neustart des Dienstes neu eingeben.
- **Projekte mitnehmen:** in der Desktop-App **Projekte sichern**, im Browser **Kopien importieren**.
- **Port oder Name ändern:** `/etc/nutastack/server.env` bearbeiten, danach `systemctl restart nutastack`. Einen eigenen DNS-Namen dort eintragen, sonst lehnt der Server ihn ab. IP-Adressen gehen immer.

## Aktualisieren, sichern, prüfen

| Aufgabe | Befehl im Container |
| --- | --- |
| Aktualisieren | Schritt 2 wiederholen. Projekte und Zugangsschlüssel bleiben. Startet die neue Version nicht, läuft die bisherige weiter. |
| Status | `systemctl status nutastack` |
| Meldungen | `journalctl -u nutastack -n 80` |
| Zugangsschlüssel anzeigen | `cat /var/lib/nutastack/access-key` |

Zum Sichern den ganzen Container in Proxmox unter **Datensicherung** aufnehmen. Alle Projekte liegen in `/var/lib/nutastack`.
