#!/usr/bin/env bash
#
# Deploy the Migraine Discord Bot on this VPS as a hardened systemd service.
# Mirrors the waiver-bot deployment pattern (system user + /opt + venv + systemd).
#
# Usage (as root):
#   sudo ./deploy.sh --tz America/New_York
#   sudo ./deploy.sh --tz America/New_York --csv /home/vpsadmin/migraine_log.csv
#
# Expects a filled-in .env next to this script (copy .env.example first).
# Re-running is safe: code is re-synced, data and existing CSV are preserved.
set -euo pipefail

SERVICE_USER=migrainebot
APP_DIR=/opt/migraine_discord_bot
DATA_DIR=/var/lib/migraine-discord-bot
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

TZ_NAME=""
CSV_SRC=""
FORCE_CSV=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --tz)        TZ_NAME="${2:-}"; shift 2 ;;
    --csv)       CSV_SRC="${2:-}"; shift 2 ;;
    --force-csv) FORCE_CSV=1; shift ;;
    -h|--help)
      echo "Usage: sudo $0 --tz <timezone> [--csv <path>] [--force-csv]"
      echo "  --tz        IANA timezone for the nag schedule (e.g. America/New_York)"
      echo "  --csv       Import an existing migraine_log.csv into the data dir"
      echo "  --force-csv Overwrite an existing CSV in the data dir"
      exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

[[ $EUID -eq 0 ]] || { echo "Run as root: sudo $0 --tz <timezone>" >&2; exit 1; }
[[ -n "$TZ_NAME" && -e "/usr/share/zoneinfo/$TZ_NAME" ]] || {
  echo "Provide a valid --tz (see: timedatectl list-timezones)" >&2; exit 1; }
[[ -f "$REPO_DIR/.env" ]] || {
  echo "Missing $REPO_DIR/.env - copy .env.example and fill in Discord credentials." >&2; exit 1; }
grep -qE '^DISCORD_TOKEN=.+' "$REPO_DIR/.env" || {
  echo "DISCORD_TOKEN is not set in $REPO_DIR/.env" >&2; exit 1; }

echo "==> Creating service user ($SERVICE_USER)"
if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$APP_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
fi

echo "==> Syncing code to $APP_DIR"
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 750 "$APP_DIR"
rsync -a --delete \
  --exclude '.git/' --exclude '.venv/' --exclude '__pycache__/' \
  --exclude '*.pyc' --exclude '.env' \
  "$REPO_DIR"/ "$APP_DIR"/
# rsync -a preserves the source owner (vpsadmin); hand the tree to the service user.
chown -R "$SERVICE_USER:$SERVICE_USER" "$APP_DIR"
chmod 750 "$APP_DIR"

echo "==> Installing .env"
install -o "$SERVICE_USER" -g "$SERVICE_USER" -m 600 "$REPO_DIR/.env" "$APP_DIR/.env"
# Data lives under /var/lib regardless of any Desktop paths in the local .env.
sed -i \
  -e "s|^MIGRAINE_CSV_PATH=.*|MIGRAINE_CSV_PATH=$DATA_DIR/migraine_log.csv|" \
  -e "s|^MIGRAINE_STATE_PATH=.*|MIGRAINE_STATE_PATH=$DATA_DIR/nag_state.json|" \
  "$APP_DIR/.env"
grep -q '^MIGRAINE_CSV_PATH=' "$APP_DIR/.env" || echo "MIGRAINE_CSV_PATH=$DATA_DIR/migraine_log.csv" >> "$APP_DIR/.env"
grep -q '^MIGRAINE_STATE_PATH=' "$APP_DIR/.env" || echo "MIGRAINE_STATE_PATH=$DATA_DIR/nag_state.json" >> "$APP_DIR/.env"

echo "==> Creating data dir $DATA_DIR"
install -d -o "$SERVICE_USER" -g "$SERVICE_USER" -m 750 "$DATA_DIR"

if [[ -n "$CSV_SRC" ]]; then
  [[ -f "$CSV_SRC" ]] || { echo "CSV not found: $CSV_SRC" >&2; exit 1; }
  if [[ -f "$DATA_DIR/migraine_log.csv" && $FORCE_CSV -ne 1 ]]; then
    echo "NOTE: $DATA_DIR/migraine_log.csv already exists; skipping import (--force-csv to overwrite)"
  else
    install -o "$SERVICE_USER" -g "$SERVICE_USER" -m 640 "$CSV_SRC" "$DATA_DIR/migraine_log.csv"
    echo "==> Imported CSV from $CSV_SRC"
  fi
fi

echo "==> Creating virtualenv and installing dependencies"
if [[ ! -x "$APP_DIR/.venv/bin/python" ]]; then
  su -s /bin/bash "$SERVICE_USER" -c "python3 -m venv '$APP_DIR/.venv'"
fi
su -s /bin/bash "$SERVICE_USER" -c \
  "'$APP_DIR/.venv/bin/pip' install --quiet --upgrade pip wheel && '$APP_DIR/.venv/bin/pip' install --quiet -r '$APP_DIR/requirements.txt'"

echo "==> Writing systemd unit (/etc/systemd/system/migraine-bot.service)"
cat > /etc/systemd/system/migraine-bot.service <<EOF
[Unit]
Description=Migraine Discord Bot
Wants=network-online.target
After=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python bot.py
Restart=on-failure
RestartSec=30
Environment=PYTHONUNBUFFERED=1
Environment=TZ=$TZ_NAME
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA_DIR

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
# Restart on every deployment so an already-running service loads the copied code.
systemctl enable migraine-bot.service
systemctl restart migraine-bot.service

echo "==> Waiting for startup..."
sleep 5
systemctl status migraine-bot.service --no-pager -l | head -20 || true
echo
echo "Done. Useful commands:"
echo "  sudo journalctl -u migraine-bot -f     # live logs"
echo "  sudo systemctl restart migraine-bot    # after editing code/.env"
echo "  sudo -u $SERVICE_USER cat $DATA_DIR/migraine_log.csv"
