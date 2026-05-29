#!/usr/bin/env bash
# Hermes FindMyBoat - Uninstaller
# Removes systemd services (keeps data by default)
#
# Usage: sudo ./uninstall.sh [--purge]
#
set -euo pipefail

INSTALL_DIR="/opt/hermes"
PURGE=false

if [[ "${1:-}" == "--purge" ]]; then
    PURGE=true
fi

if [[ $EUID -ne 0 ]]; then
    echo "ERROR: This script must be run as root (sudo)"
    exit 1
fi

echo "Stopping services..."
systemctl stop hermes-scanner.timer 2>/dev/null || true
systemctl stop hermes-telegram.service 2>/dev/null || true
systemctl stop hermes-weekly.timer 2>/dev/null || true
systemctl stop hermes-monthly.timer 2>/dev/null || true

echo "Disabling services..."
systemctl disable hermes-scanner.timer 2>/dev/null || true
systemctl disable hermes-telegram.service 2>/dev/null || true
systemctl disable hermes-weekly.timer 2>/dev/null || true
systemctl disable hermes-monthly.timer 2>/dev/null || true

echo "Removing systemd units..."
rm -f /etc/systemd/system/hermes-scanner.service
rm -f /etc/systemd/system/hermes-scanner.timer
rm -f /etc/systemd/system/hermes-telegram.service
rm -f /etc/systemd/system/hermes-weekly.service
rm -f /etc/systemd/system/hermes-weekly.timer
rm -f /etc/systemd/system/hermes-monthly.service
rm -f /etc/systemd/system/hermes-monthly.timer
systemctl daemon-reload

if [[ "$PURGE" == true ]]; then
    echo "Purging installation directory..."
    rm -rf "$INSTALL_DIR"
    userdel hermes 2>/dev/null || true
    echo "Complete purge done."
else
    echo "Services removed. Data preserved at $INSTALL_DIR"
    echo "Run with --purge to remove everything."
fi
