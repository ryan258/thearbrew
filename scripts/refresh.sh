#!/bin/zsh
# Local auto-refresh (spec.md section 7.4). launchd runs this; it is also safe to run by hand.
set -euo pipefail
cd "${0:A:h}/.."
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
echo "--- $(date '+%Y-%m-%d %H:%M %Z')"
envargs=()
if [[ -f .env ]]; then envargs=(--env-file .env); fi
notify() { osascript -e "display notification \"$1\" with title \"The AR Brew\"" || true; }
uv run "${envargs[@]}" scripts/ops.py auto-backup || notify "Backup failed. Run arb log."
if uv run "${envargs[@]}" scripts/ingest.py; then
  if [[ -f data/.refresh-failed ]]; then
    rm -f data/.refresh-failed
    notify "Refresh is working again."
  fi
else
  touch data/.refresh-failed
  notify "Refresh failed. Run arb status."
  exit 1
fi
