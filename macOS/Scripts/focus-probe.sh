#!/bin/bash
# Temporary: focus-probe.sh path/to/Sutty.app. Starts the app many times and prints where the keyboard was.
set -uo pipefail
app="$(cd "$1" && pwd)"
run() { # fix mode name
  data="$(mktemp -d)"
  echo '{"Language":"en","RightPanelOpen":false,"RestoreWorkspaceOnStartup":false}' > "$data/settings.json"
  open -n --env "SUTTY_DATA=$data" --env "SUTTY_FOCUS_FIX=$1" --env "SUTTY_FOCUS_PROBE=$2" "$app" --args -AppleLanguages "(en)" -ApplePersistenceIgnoreState YES
  for _ in $(seq "$4"); do sleep 1; if [ -s "$data/focus.log" ] && ! pgrep -f "$app/Contents/MacOS/Sutty" >/dev/null; then break; fi; done
  pkill -f "$app/Contents/MacOS/Sutty" || true
  sed "s/^/PROBE fix=$1 $3 /" "$data/focus.log" 2>/dev/null || echo "PROBE fix=$1 $3 no log"
}
for fix in 0 1; do
  for round in $(seq 30); do run $fix launch "launch$round" 40; done
  for round in 1 2 3; do run $fix tabs "tabs$round" 180; done
done
