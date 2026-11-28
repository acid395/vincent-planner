#!/bin/zsh
# Builds "Vincent Planner.app" in /Applications.
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3)"
APP="/Applications/Vincent Planner.app"
rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

# --- icon: Pikachu on a soft yellow rounded square ---
"$PY" - "$DIR/static/characters/pikachu.png" "$DIR/static/icon.png" <<'EOF'
import sys
from PIL import Image, ImageDraw, ImageFilter
src, out = sys.argv[1], sys.argv[2]
S = 1024
icon = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(icon)
d.rounded_rectangle((52, 52, S-52, S-52), radius=230, fill="#ffe66d")
glow = Image.new("RGBA", icon.size, (0, 0, 0, 0))
ImageDraw.Draw(glow).ellipse((120, -200, S-120, 420), fill=(255, 255, 255, 120))
glow = glow.filter(ImageFilter.GaussianBlur(90))
mask = Image.new("L", icon.size, 0)
ImageDraw.Draw(mask).rounded_rectangle((52, 52, S-52, S-52), radius=230, fill=255)
glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", icon.size, 0), mask))
icon = Image.alpha_composite(icon, glow)
pika = Image.open(src).convert("RGBA")
pika.thumbnail((760, 760))
shadow = Image.new("RGBA", icon.size, (0, 0, 0, 0))
sx = (S - pika.width) // 2; sy = (S - pika.height) // 2 + 30
shadow.paste((0, 0, 0, 110), (sx, sy + 24, sx + pika.width, sy + pika.height + 24), pika)
shadow = shadow.filter(ImageFilter.GaussianBlur(26))
icon = Image.alpha_composite(icon, shadow)
icon.paste(pika, (sx, sy), pika)
icon.save(out)
EOF

ICONSET="$DIR/data/icon.iconset"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for s in 16 32 64 128 256 512; do
  sips -z $s $s "$DIR/static/icon.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null
  sips -z $((s*2)) $((s*2)) "$DIR/static/icon.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/icon.icns"
rm -rf "$ICONSET"


cat > "$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>Vincent Planner</string>
  <key>CFBundleDisplayName</key><string>Vincent Planner</string>
  <key>CFBundleIdentifier</key><string>com.vincentplanner.app</string>
  <key>CFBundleVersion</key><string>1.1</string>
  <key>CFBundleShortVersionString</key><string>1.1</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>VincentPlanner</string>
  <key>CFBundleIconFile</key><string>icon</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppleEventsUsageDescription</key><string>Vincent Planner shows what Spotify is playing.</string>
  <key>NSMicrophoneUsageDescription</key><string>Vincent Planner listens when you tap the mic to tell Spotify what to play.</string>
  <key>NSSpeechRecognitionUsageDescription</key><string>Vincent Planner turns what you say into a Spotify request.</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSUIElement</key><true/>
</dict>
</plist>
EOF

# --- tiny native launcher ---
# macOS reads mic / speech / automation permissions from the *app* that starts
# a process. A shell script that exec's python makes macOS see bare python (no
# Info.plist) and it kills the app the moment the mic is used. This launcher is
# the app; python runs as its child and inherits its identity. The launcher
# itself stays invisible (LSUIElement); the python window owns the Dock icon.
LAUNCHER_C="$(mktemp -t vp_launcher).c"
cat > "$LAUNCHER_C" <<EOF
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
int main(int argc, char **argv) {
    char *args[64]; int n = 0;
    args[n++] = "$PY"; args[n++] = "$DIR/app.py";
    for (int i = 1; i < argc && n < 63; i++) args[n++] = argv[i];
    args[n] = NULL;
    if (chdir("$DIR") != 0) perror("chdir");
    pid_t pid;
    int err = posix_spawn(&pid, args[0], NULL, NULL, args, environ);
    if (err) { fprintf(stderr, "could not start python (%d)\\n", err); return 1; }
    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {}
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
EOF
cc -O2 -mmacosx-version-min=12.0 -sectcreate __TEXT __info_plist "$APP/Contents/Info.plist" \
   -o "$APP/Contents/MacOS/VincentPlanner" "$LAUNCHER_C"
rm -f "$LAUNCHER_C"
codesign --force --sign - "$APP" >/dev/null 2>&1 || true

touch "$APP"
echo "✅ Built: $APP   (drag it to the Dock if you like)"
