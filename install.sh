#!/bin/zsh
# Installs two launchd agents:
#   com.cuteplanner.server  – keeps the web server running (starts at login) so the phone can always reach it;
#                             runs through the app's launcher so it shares the app's Spotify permission
#   com.cuteplanner.overdue – every 30 min, pops up unfinished tasks from earlier days
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="/opt/anaconda3/bin/python3"; [ -x "$PY" ] || PY="$(command -v python3)"   # same Python as the app
APP_BIN="/Applications/Vincent Planner.app/Contents/MacOS/VincentPlanner"
AGENTS="$HOME/Library/LaunchAgents"
mkdir -p "$AGENTS" "$DIR/data"

write_plist() {  # label, program args..., extra xml
  local label="$1"; shift
  local extra="$1"; shift
  local args=""
  for a in "$@"; do args="$args\n        <string>$a</string>"; done
  cat > "$AGENTS/$label.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key><string>$label</string>
    <key>ProgramArguments</key>
    <array>$(printf "$args")
    </array>
    <key>WorkingDirectory</key><string>$DIR</string>
    <key>StandardOutPath</key><string>$DIR/data/$label.log</string>
    <key>StandardErrorPath</key><string>$DIR/data/$label.log</string>
    <key>EnvironmentVariables</key>
    <dict><key>PATH</key><string>$(dirname "$PY"):/usr/bin:/bin:/usr/sbin:/sbin</string></dict>
$extra
</dict>
</plist>
EOF
}

write_plist com.cuteplanner.server \
  "    <key>RunAtLoad</key><true/>
    <key>KeepAlive</key><true/>" \
  "$APP_BIN" --server

write_plist com.cuteplanner.overdue \
  "    <key>RunAtLoad</key><true/>
    <key>StartInterval</key><integer>1800</integer>" \
  "$PY" "$DIR/overdue_popup.py"

for label in com.cuteplanner.server com.cuteplanner.overdue; do
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$AGENTS/$label.plist"
done

echo "✅ Installed. Server: http://localhost:5151  (logs in $DIR/data/)"
echo "   Overdue popup checks every 30 min. Uninstall with: ./uninstall.sh"
