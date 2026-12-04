#!/usr/bin/env bash
# Manage the M28 loopback deployment in the current Linux user session.
set -euo pipefail
umask 077
root=$(cd "$(dirname "$0")/.." && pwd)
state="${XDG_STATE_HOME:-$HOME/.local/state}/enterprise-agent-m28"
python="${M28_PYTHON:-$root/.venv-wsl/bin/python}"
nginx="${M28_NGINX:-$root/runs/v4-packages/root/usr/sbin/nginx}"
if [[ ! -x "$nginx" ]]; then nginx=$(command -v nginx || true); fi
api=enterprise-agent-m28-api
proxy=enterprise-agent-m28-proxy

case "${1:-}" in
  stop)
    for unit in "$proxy" "$api"; do
      if systemctl --user is-active --quiet "$unit"; then systemctl --user stop "$unit"; fi
    done
    exit ;;
  status)
    systemctl --user show "$api" "$proxy" -p Id -p ActiveState -p SubState
    exit ;;
  check)
    exec "$python" "$root/scripts/check_m28_https.py" "$state" ;;
  start|serve) ;;
  *) echo "Usage: $0 {serve|start|check|status|stop}" >&2; exit 2 ;;
esac

[[ -x "$python" && -x "$nginx" ]] || { echo "Set M28_PYTHON and M28_NGINX to installed executables." >&2; exit 1; }
mkdir -p "$state"
[[ -O "$state" && ! -L "$state" && $(stat -c '%a' "$state") == 700 ]] || { echo "Expected a private state directory." >&2; exit 1; }
exec 9>"$state/setup.lock"
flock -x 9
if [[ ! -f "$state/cert.pem" ]]; then
  openssl req -x509 -newkey rsa:2048 -nodes -days 30 -sha256 -subj /CN=localhost \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -addext 'basicConstraints=critical,CA:FALSE' -addext 'extendedKeyUsage=serverAuth' \
    -addext 'keyUsage=critical,digitalSignature,keyEncipherment' \
    -keyout "$state/tls.key" -out "$state/cert.pem" 2>"$state/cert-generation.log"
fi
openssl x509 -in "$state/cert.pem" -checkend 60 -noout >/dev/null
"$python" - "$state" <<'PY'
import hashlib, json, secrets, sys, time
from pathlib import Path
state = Path(sys.argv[1])
token = state / "support.token"
if not token.exists():
    with token.open("x") as stream:
        stream.write(secrets.token_urlsafe(32))
identity = dict(subject="local-reviewer", department="demo", role="support",
                token_sha256=hashlib.sha256(token.read_bytes()).hexdigest(), expires_at=int(time.time())+7*86400)
(state / "service.env").write_text("SERVICE_IDENTITIES='" + json.dumps([identity]) + "'\n")
PY
# Use the same proxy locations, forwarding headers and size limit as the host template.
sed -e 's/listen 443 ssl;/listen 127.0.0.1:18743 ssl;/' \
    -e 's/service.example.org/localhost/' -e "s|/etc/nginx/tls/fullchain.pem|$state/cert.pem|" \
    -e "s|/etc/nginx/tls/privkey.pem|$state/tls.key|" -e 's/127.0.0.1:8000/127.0.0.1:18744/' \
    "$root/deploy/nginx-service.conf" > "$state/site.conf"
cat > "$state/nginx.conf" <<EOF
daemon off;
worker_processes 1;
pid $state/nginx.pid;
error_log stderr warn;
events { worker_connections 128; }
http {
    access_log off;
    client_body_temp_path $state/body;
    proxy_temp_path $state/proxy;
    fastcgi_temp_path $state/fastcgi;
    uwsgi_temp_path $state/uwsgi;
    scgi_temp_path $state/scgi;
    include $state/site.conf;
}
EOF
"$nginx" -t -e stderr -p "$state" -c "$state/nginx.conf"
if ! systemctl --user is-active --quiet "$api"; then
  systemd-run --user --collect --unit="$api" --working-directory="$root" \
    --property=Restart=on-failure --property=RestartSec=2 --property=UMask=0077 \
    --property="EnvironmentFile=$state/service.env" \
    /usr/bin/env -u SERVICE_POSTGRES_DSN -u SERVICE_REDIS_URL SERVICE_ALLOW_PROVIDER=0 \
    MANUAL_MODEL_MODE=lexical SERVICE_KNOWLEDGE_MODE=lexical SERVICE_DATA_DIR="$state/data" \
    "$python" -m uvicorn enterprise_agent.api:app --workers 2 --host 127.0.0.1 --port 18744 --no-access-log
fi
curl --noproxy '*' -fsS --retry 35 --retry-connrefused --retry-delay 1 --max-time 4 http://127.0.0.1:18744/ready >/dev/null
if ! systemctl --user is-active --quiet "$proxy"; then
  systemd-run --user --collect --unit="$proxy" --property=Restart=on-failure --property=UMask=0077 \
    "$nginx" -e stderr -p "$state" -c "$state/nginx.conf"
fi
"$python" "$root/scripts/check_m28_https.py" "$state"
if [[ "$1" == serve ]]; then
  flock -u 9
  # WSL may suspend when its last foreground session exits, even with active user units.
  exec 8>"$state/session.lock"
  flock -n 8 || exit 0
  while systemctl --user is-active --quiet "$proxy"; do sleep 5; done
fi
