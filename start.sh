#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is required." >&2
  exit 1
fi

echo "============================================================"
echo "  SpecInfo PhoneWipe — USB-C Phone Audit, Wipe & Zebra 50x25mm"
echo "  Open Source (MIT) • Offline • Zero Security Bypasses"
echo "============================================================"

exec python3 app.py "$@"
