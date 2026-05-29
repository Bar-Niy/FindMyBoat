#!/usr/bin/env bash
# Hermes FindMyBoat - Deployment installer
# Installs Hermes as systemd services on a Linux server
#
# Usage: sudo ./install.sh
#
set -euo pipefail

INSTALL_DIR="/opt/hermes"
SERVICE_USER="hermes"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "═══════════════════════════════════════════"
echo "  HERMES FindMyBoat - Deployment Installer"
echo "═══════════════════════════════════════════"
echo ""

# Check root
if [[ $EUID -ne 0 ]]; then
    echo "ERROR: This script must be run as root (sudo)"
    exit 1
fi

# --- 1. Create system user ---
echo "[1/7] Creating system user '${SERVICE_USER}'..."
if ! id -u "$SERVICE_USER" &>/dev/null; then
    useradd --system --shell /usr/sbin/nologin --home-dir "$INSTALL_DIR" "$SERVICE_USER"
    echo "  Created user: $SERVICE_USER"
else
    echo "  User already exists"
fi

# --- 2. Create installation directory ---
echo "[2/7] Setting up ${INSTALL_DIR}..."
mkdir -p "$INSTALL_DIR"/{data,data/reports}
cp -r "$REPO_DIR"/hermes "$INSTALL_DIR/"
cp "$REPO_DIR"/pyproject.toml "$INSTALL_DIR/"
cp "$REPO_DIR"/config.yaml "$INSTALL_DIR/"

# Copy .env if not already present (don't overwrite existing)
if [[ ! -f "$INSTALL_DIR/.env" ]]; then
    cp "$REPO_DIR/.env.example" "$INSTALL_DIR/.env"
    echo "  IMPORTANT: Edit $INSTALL_DIR/.env with your API keys!"
fi

# --- 3. Create virtual environment ---
echo "[3/7] Creating Python virtual environment..."
python3 -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/pip" install --upgrade pip wheel
"$INSTALL_DIR/.venv/bin/pip" install -e "$INSTALL_DIR"

# Install optional dependencies for browser scraping
echo "  Installing Playwright..."
"$INSTALL_DIR/.venv/bin/pip" install playwright
"$INSTALL_DIR/.venv/bin/playwright" install chromium
"$INSTALL_DIR/.venv/bin/playwright" install-deps

# --- 4. Set permissions ---
echo "[4/7] Setting permissions..."
chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
chmod 600 "$INSTALL_DIR/.env"
chmod 755 "$INSTALL_DIR/data"

# --- 5. Install systemd units ---
echo "[5/7] Installing systemd services..."
cp "$REPO_DIR/deploy/hermes-scanner.service" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-scanner.timer" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-telegram.service" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-weekly.service" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-weekly.timer" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-monthly.service" /etc/systemd/system/
cp "$REPO_DIR/deploy/hermes-monthly.timer" /etc/systemd/system/

systemctl daemon-reload

# --- 6. Enable services ---
echo "[6/7] Enabling services..."
systemctl enable hermes-scanner.timer
systemctl enable hermes-weekly.timer
systemctl enable hermes-monthly.timer
systemctl enable hermes-telegram.service

# --- 7. Start services ---
echo "[7/7] Starting services..."
systemctl start hermes-scanner.timer
systemctl start hermes-weekly.timer
systemctl start hermes-monthly.timer
systemctl start hermes-telegram.service

echo ""
echo "═══════════════════════════════════════════"
echo "  Installation complete!"
echo "═══════════════════════════════════════════"
echo ""
echo "Services installed:"
echo "  • hermes-scanner.timer  - Scans markets every 6 hours"
echo "  • hermes-telegram       - Telegram bot (always running)"
echo "  • hermes-weekly.timer   - Weekly report every Monday 9:00"
echo "  • hermes-monthly.timer  - Monthly summary on the 1st"
echo ""
echo "NEXT STEPS:"
echo "  1. Edit $INSTALL_DIR/.env with your API keys"
echo "  2. Restart: systemctl restart hermes-telegram"
echo "  3. Check status: systemctl status hermes-telegram"
echo "  4. View logs: journalctl -u hermes-telegram -f"
echo ""
echo "Manual commands:"
echo "  sudo -u hermes $INSTALL_DIR/.venv/bin/hermes scan"
echo "  sudo -u hermes $INSTALL_DIR/.venv/bin/hermes status"
echo "  sudo -u hermes $INSTALL_DIR/.venv/bin/hermes shortlist"
echo ""
