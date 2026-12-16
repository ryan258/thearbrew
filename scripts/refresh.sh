#!/bin/zsh
# Local auto-refresh (spec.md section 7.4). launchd runs this; it is also safe to run by hand.
set -euo pipefail
cd "${0:A:h}/.."
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
echo "--- $(date '+%Y-%m-%d %H:%M %Z')"
envargs=()
if [[ -f .env ]]; then envargs=(--env-file .env); fi
uv run "${envargs[@]}" scripts/ingest.py
