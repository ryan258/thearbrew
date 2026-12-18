#!/bin/zsh
# Every refresh (spec.md section 7.4): launchd, arb build, arb rerate and the web actions all run this.
# Arguments pass through to ingest.py (--rerate). Exit 3 from ingest is a quiet news day, not a failure.
set -euo pipefail
cd "${0:A:h}/.."
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
echo "--- $(date '+%Y-%m-%d %H:%M %Z')"
envargs=()
if [[ -f .env ]]; then envargs=(--env-file .env); fi
notify() { osascript -e "display notification \"$1\" with title \"The AR Brew\"" || true; }
uv run "${envargs[@]}" scripts/ops.py auto-backup || notify "Backup failed. Run arb log."
uv run scripts/brews.py --quiet || echo "arb brews failed; the wire goes on"  # spec 7.4
code=0
uv run "${envargs[@]}" scripts/ingest.py "$@" || code=$?
if (( code == 0 || code == 3 )); then
  if [[ -f data/.refresh-failed ]]; then
    rm -f data/.refresh-failed
    notify "Refresh is working again."
  fi
else
  touch data/.refresh-failed
  notify "Refresh failed. Run arb status."
  exit 1
fi
