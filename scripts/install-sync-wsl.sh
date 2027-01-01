#!/usr/bin/env bash
# Run as your normal WSL/Linux user, from a trusted repository checkout.
set -euo pipefail
if [[ "$#" -gt 1 || ( "$#" -eq 1 && "$1" != "--replace-existing" ) ]]; then
  echo "Usage: bash scripts/install-sync-wsl.sh [--replace-existing]" >&2; exit 2
fi
command -v python3 >/dev/null
command -v crontab >/dev/null
state="$HOME/.parking-skill-sync"
mkdir -p "$state"
cp "$(dirname "$0")/sync-release.py" "$state/sync-release.py"
python3 "$state/sync-release.py" --target both "$@"
# Preserve unrelated jobs. Fixed path with HOME expansion; no credentials.
old="$(crontab -l 2>/dev/null || true)"
{ printf '%s\n' "$old" | grep -vF '# taiwan-parking-skill-sync' || true
  printf '%s\n' '0 10 * * * /usr/bin/env python3 "$HOME/.parking-skill-sync/sync-release.py" --target both >> "$HOME/.parking-skill-sync/sync.log" 2>&1 # taiwan-parking-skill-sync'
} | crontab -
echo 'Daily sync installed; WSL must be running with cron service enabled at 10:00.'
