#!/bin/zsh
# Removes the launchd agents (your tasks in data/ are kept).
for label in com.cuteplanner.server com.cuteplanner.overdue; do
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  rm -f "$HOME/Library/LaunchAgents/$label.plist"
done
echo "Removed Cute Planner background agents."
