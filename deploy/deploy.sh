#!/usr/bin/env bash
# Deploy miniville on greencloud-panopticam (100.105.177.10). Idempotent; safe to re-run.
#   deploy/deploy.sh [<sha-or-ref>]      (default: origin/autodev)
set -euo pipefail

APP=/srv/miniville
REF="${1:-origin/autodev}"
LOG=/var/log/vw-deploy/miniville.log
LOCK=/var/lib/vw-deploy/miniville.lock

if [ ! -d "$(dirname "$LOCK")" ]; then
  sudo mkdir -p "$(dirname "$LOCK")"
  sudo chown ubuntu:ubuntu "$(dirname "$LOCK")"
fi
if [ ! -d "$(dirname "$LOG")" ]; then
  sudo mkdir -p "$(dirname "$LOG")"
  sudo chown ubuntu:ubuntu "$(dirname "$LOG")"
fi
[ -e "$LOCK" ] || { umask 000; : > "$LOCK" 2>/dev/null || sudo sh -c "umask 000; : > '$LOCK' && chown ubuntu:ubuntu '$LOCK'"; }
exec 9>"$LOCK"
flock -w 600 9

exec > >(tee -a "$LOG" 2>/dev/null || cat) 2>&1
echo "[$(date -u '+%a, %d %b %Y %H:%M')] deploy miniville $REF"

cd "$APP"
git fetch origin autodev
git checkout -f -B autodev "$REF"
git log -1 --format='%h %s'

if command -v uv >/dev/null; then
  [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
  uv pip install -q --python .venv/bin/python -e ".[ui]"
else
  [ -x .venv/bin/python ] || python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -e ".[ui]"
fi

sudo install -m 644 "$APP/deploy/miniville.service" /etc/systemd/system/miniville.service
sudo systemctl daemon-reload
sudo systemctl enable miniville
sudo systemctl restart miniville

URL="http://100.105.177.10:8751/api/status"
for _ in $(seq 1 30); do
  if curl -fsS -m 5 "$URL" 2>/dev/null | head -c 300; then
    echo
    exit 0
  fi
  sleep 2
done

echo "Miniville API did not answer within 60 s"
journalctl -u miniville -n 30 --no-pager || true
exit 1
