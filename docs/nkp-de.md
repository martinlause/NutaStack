# NutaStack auf NKP ausrollen

NutaStack läuft auf einem Cluster der Nutanix Kubernetes Platform (NKP) als ein Pod mit einem Volume. Bedient wird es im Browser über den Ingress des Clusters. Die Dateien liegen in [`deploy/nkp`](../deploy/nkp).

**Stand:** Jeder Pull Request baut das Image und startet es mit genau diesen Dateien in einem Wegwerf-Cluster mit Traefik. Auf einem echten NKP-Cluster ist die Installation noch nicht gelaufen.

Der Namespace heißt `nutastack-standalone`. Ein anderes NutaStack im selben Cluster bleibt unberührt, solange es einen eigenen Namespace und einen eigenen DNS-Namen hat.

## Was du brauchst

- `kubectl` und `git`, zum Bauen zusätzlich Docker.
- Die Kubeconfig des Clusters, auf dem NutaStack laufen soll. Sinnvoll ist ein Workload-Cluster, nicht der Management-Cluster.
- Eine Registry, aus der der Cluster Images laden kann.
- Einen DNS-Namen, der auf die Ingress-Adresse des Clusters zeigt, und dafür ein Zertifikat.
- Eine Netzwerkverbindung von den Pods zu Prism Central, Port 9440.

## 1. Cluster ansehen

Diese Befehle lesen nur:

```sh
export KUBECONFIG=/pfad/zur/kubeconfig
kubectl config current-context
kubectl get nodes -o custom-columns=NAME:.metadata.name,ARCH:.status.nodeInfo.architecture
kubectl get ingressclass
kubectl get storageclass
kubectl get svc -A | grep -i traefik
```

- Bei `get storageclass` muss eine Klasse mit `(default)` stehen. Sonst in `volume.yaml` eine Zeile `storageClassName` ergänzen.
- Die Ingress-Klasse steht gleich in `settings.env`. Voreingestellt ist `kommander-traefik`.
- Die externe Adresse von Traefik ist das Ziel für den DNS-Eintrag.

## 2. Image in die eigene Registry legen

Auf einem Mac mit Apple-Chip ist `--platform` nötig, weil die Knoten meist amd64 sind:

```sh
git clone https://github.com/martinlause/NutaStack.git
cd NutaStack
docker login registry.example.com
docker buildx build --platform linux/amd64 -t registry.example.com/nutastack:0.7.0-dev11 --push .
```

Solange der Pull Request nicht gemergt ist, vorher auf seinen Branch wechseln: `git switch <branch>`.

Ohne eigenen Build geht es mit dem geprüften Image aus GitHub Actions. Im Lauf **Kubernetes check** liegt es sieben Tage lang als `nutastack-linux-amd64`:

```sh
gunzip -c nutastack-linux-amd64.tar.gz | docker load
docker tag registry.example.com/nutastack:0.7.0-dev11 <registry>/nutastack:0.7.0-dev11
docker push <registry>/nutastack:0.7.0-dev11
```

## 3. Zwei Dateien anpassen

| Datei | Was hinein muss |
| --- | --- |
| `deploy/nkp/settings.env` | `host`: der DNS-Name. `ingressClass`: die Klasse aus Schritt 1. |
| `deploy/nkp/kustomization.yaml` | `newName` und `newTag`: Registry und Version aus Schritt 2. |

Eigene Namen und Adressen gehören nicht ins öffentliche Repository. Diese Änderungen also nicht committen.

## 4. Namespace, Zertifikat und Registry-Zugang

```sh
kubectl apply -f deploy/nkp/namespace.yaml
kubectl -n nutastack-standalone create secret tls nutastack-tls --cert=tls.crt --key=tls.key
```

Fehlt das Secret, zeigt Traefik sein eigenes Zertifikat, und der Browser warnt.

Nur wenn die Registry eine Anmeldung verlangt:

```sh
kubectl -n nutastack-standalone create secret docker-registry registry-login \
  --docker-server=registry.example.com --docker-username=NAME --docker-password=PASSWORT
kubectl -n nutastack-standalone patch serviceaccount default \
  -p '{"imagePullSecrets":[{"name":"registry-login"}]}'
```

## 5. Ausrollen

Erst die Vorschau, dann die Änderung:

```sh
kubectl diff -k deploy/nkp
kubectl apply -k deploy/nkp
kubectl -n nutastack-standalone rollout status deploy/nutastack
kubectl -n nutastack-standalone exec deploy/nutastack -- cat /data/access-key
```

`https://` und den DNS-Namen öffnen und den Zugangsschlüssel eingeben. Den Schlüssel im Passwortmanager ablegen.

## 6. Am echten System prüfen

Zuerst, ob der Pod Prism Central erreicht. Die Adresse anpassen:

```sh
kubectl -n nutastack-standalone exec deploy/nutastack -- \
  python -c "import socket; socket.create_connection(('192.0.2.10', 9440), 5); print('erreichbar')"
```

Danach im Browser, am besten mit einem Zugang, der nur lesen darf:

- [ ] **NutaCheck:** einmal Installation und einmal Update durchgehen. NutaCheck misst vom Pod aus, nicht vom Mac.
- [ ] **NutAPI:** live verbinden und VMs, Hosts und Cluster abfragen. Hat die alte API geantwortet, steht das in der Statuszeile.
- [ ] **NutaLLM:** mit Prism Central verbinden, nach Clustern, VMs und Storage fragen und die Zahlen mit Prism vergleichen.
- [ ] **Flow:** in NutaLLM die Flow-Policies auflisten lassen.
- [ ] **NutaDoc:** eine Dokumentation erzeugen und in Word und PDF öffnen.

## Gut zu wissen

- **Eine Person.** Es gibt einen Zugangsschlüssel für den gesamten Datenbestand. Deshalb läuft immer genau ein Pod.
- **Passwörter für Prism und KI-Schlüssel** liegen nur im Arbeitsspeicher. Nach jedem Neustart des Pods neu eingeben, auch wenn NKP einen Knoten aktualisiert.
- **Nur im eigenen Netz.** Den Namen nicht aus dem Internet erreichbar machen.
- **Kommander-Anmeldung:** ist nicht eingebunden. NutaStack schützt sich selbst mit dem Zugangsschlüssel.

## Aktualisieren, zurückgehen, sichern, entfernen

| Aufgabe | Befehl |
| --- | --- |
| Aktualisieren | Neues Image mit neuer Version hochladen, `newTag` ändern, `kubectl apply -k deploy/nkp` |
| Zurück zur vorigen Version | `kubectl -n nutastack-standalone rollout undo deploy/nutastack` |
| Meldungen | `kubectl -n nutastack-standalone logs deploy/nutastack --tail 80` |
| Warum startet der Pod nicht | `kubectl -n nutastack-standalone describe pod` |
| Daten sichern | `kubectl -n nutastack-standalone exec deploy/nutastack -- tar cz -C /data . > nutastack-daten.tar.gz` |
| Anhalten, Daten behalten | `kubectl -n nutastack-standalone scale deploy/nutastack --replicas 0` |

Die Sicherung enthält den Zugangsschlüssel, also geschützt ablegen.

`kubectl delete -k deploy/nkp` und das Löschen des Namespace entfernen auch das Volume mit allen Projekten. Vorher sichern.
