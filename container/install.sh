#!/bin/bash
# Installs NutaStack as a service on Debian 13 or Ubuntu 24.04, in a VM or an LXC container.
#
#   bash install.sh [branch or tag]
#
# Run it again to update. Projects, access key, certificate and settings stay.
#   /opt/nutastack       program, one folder per installed version
#   /var/lib/nutastack   projects and access key
#   /etc/nutastack       port, names and certificate
set -euo pipefail
# "pct exec" can pass a shorter search path.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
# The service user has to read the program, whatever the caller has set.
umask 022

# Inside a function, so a download that breaks off never runs half a script.
main() {
ref="${1:-main}"
repo="https://github.com/martinlause/NutaStack"
app=/opt/nutastack
data=/var/lib/nutastack
conf=/etc/nutastack

step() { printf '\n\033[1m%s\033[0m\n' "$*"; }
# Shows the output of a command only when it fails.
quiet() {
  local log; log="$(mktemp)"
  "$@" >"$log" 2>&1 || { tail -n 40 "$log" >&2; rm -f "$log"; fail "Dieser Schritt ist fehlgeschlagen: $1"; }
  rm -f "$log"
}
fail() { printf '\nAbbruch: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || fail "Bitte als root ausführen."
command -v pveversion >/dev/null && fail "Das ist der Proxmox-Host selbst. Bitte in einem eigenen Container oder einer VM ausführen."
command -v apt-get >/dev/null || fail "Das Skript braucht Debian 13 oder Ubuntu 24.04."
[ -d /run/systemd/system ] || fail "Das Skript braucht systemd."

step "1/5 Systempakete"
export DEBIAN_FRONTEND=noninteractive
quiet apt-get update -q
quiet apt-get install -yq --no-install-recommends python3 python3-venv ca-certificates curl openssl fonts-dejavu-core fonts-noto-cjk
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' ||
  fail "NutaStack braucht Python 3.12 oder neuer, hier ist $(python3 -V). Nimm Debian 13 oder Ubuntu 24.04."

step "2/5 NutaStack laden ($ref)"
id nutastack >/dev/null 2>&1 || useradd --system --user-group --home-dir "$data" --shell /usr/sbin/nologin nutastack
install -d -m 0755 "$app" "$app/releases"
install -d -m 0700 -o nutastack -g nutastack "$data"
install -d -m 0750 -o root -g nutastack "$conf"
new="$app/releases/$(date +%Y%m%d-%H%M%S)"
mkdir "$new"
# A version that never ran is removed again when anything below fails.
trap '[ "$(readlink -f "$app/current" 2>/dev/null)" = "$new" ] || rm -rf "$new"' EXIT
curl -fsSL --retry 3 "$repo/archive/$ref.tar.gz" | tar -xz --strip-components=1 --no-same-owner -C "$new"

step "3/5 Python-Pakete"
python3 -m venv "$new/venv"
python3 "$new/container/requirements.py" >"$new/venv/requirements.txt"
quiet "$new/venv/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -r "$new/venv/requirements.txt"
"$new/venv/bin/python" -m compileall -q "$new/desktop/src" "$new/live-source" "$new/nutadoc" "$new/container" >/dev/null || true

step "4/5 Selbsttest"
cd "$new"
quiet runuser -u nutastack -- env -i PATH="$PATH" LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH="$new/desktop/src:$new/live-source:$new/nutadoc" "$new/venv/bin/python" -m container.check
cd /

step "5/5 Dienst einrichten"
if [ ! -e "$conf/server.env" ]; then
  cat >"$conf/server.env" <<ENV
# Port im Browser. Nach einer Änderung: systemctl restart nutastack
NUTASTACK_PORT=443
# Namen, unter denen der Server erreichbar ist, mit Komma getrennt. IP-Adressen gehen immer.
NUTASTACK_HOSTS=$(hostname),$(hostname).local
ENV
fi
if [ ! -e "$conf/tls.crt" ] || { [ -e "$conf/self-signed" ] && ! openssl x509 -checkend 2592000 -noout -in "$conf/tls.crt" >/dev/null; }; then
  names="DNS:$(hostname),DNS:$(hostname).local,DNS:localhost"
  for ip in $(hostname -I); do names="$names,IP:$ip"; done
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 820 -subj "/CN=NutaStack" \
    -addext "subjectAltName=$names" -addext "extendedKeyUsage=serverAuth" -addext "basicConstraints=critical,CA:FALSE" \
    -keyout "$conf/tls.key" -out "$conf/tls.crt" 2>/dev/null
  touch "$conf/self-signed"
fi
chown root:nutastack "$conf"/*
chmod 0640 "$conf"/*

old="$(readlink -f "$app/current" 2>/dev/null || true)"
start() {
  ln -sfn "$1" "$app/current.new" && mv -T "$app/current.new" "$app/current"
  install -m 0644 "$1/container/nutastack.service" /etc/systemd/system/nutastack.service
  systemctl daemon-reload
  systemctl enable --quiet nutastack
  systemctl restart nutastack
  for _ in $(seq 40); do
    curl -fsk --noproxy '*' -o /dev/null "https://127.0.0.1:$port/healthz" && return 0
    sleep 1
  done
  return 1
}
port="$(sed -n 's/^NUTASTACK_PORT=//p' "$conf/server.env")"
if ! start "$new"; then
  journalctl -u nutastack -n 30 --no-pager >&2 || true
  if [ -n "$old" ] && [ -d "$old" ]; then
    start "$old" && fail "Die neue Version startet nicht. Die bisherige läuft wieder."
  fi
  systemctl disable --now --quiet nutastack || true
  rm -f "$app/current"
  fail "NutaStack startet nicht. Die Meldungen stehen oben."
fi
# Keep the version before this one, remove older ones.
find "$app/releases" -mindepth 1 -maxdepth 1 -type d ! -path "$new" ! -path "${old:-$new}" -exec rm -rf {} +

suffix=""
[ "$port" = 443 ] || suffix=":$port"
step "NutaStack läuft und startet ab jetzt automatisch."
for ip in $(hostname -I); do case "$ip" in *:*) ;; *) echo "  Adresse:           https://$ip$suffix" ;; esac; done
echo "  Zugangsschlüssel:  $(cat "$data/access-key")"
echo
echo "Der Browser warnt beim ersten Aufruf, weil das Zertifikat vom Server selbst stammt."
}

main "$@" </dev/null
