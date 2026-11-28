#!/bin/zsh
# Double-click to open the planner app (builds it first if it's missing).
DIR="$(cd "$(dirname "$0")" && pwd)"
APP="/Applications/Vincent Planner.app"
[ -d "$APP" ] || "$DIR/build_app.sh"
open "$APP"
