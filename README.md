# ⚡ Vincent Planner

A planner that lives only on your Mac: a calendar with to-dos for every day, what
Spotify is playing, an always-on-top popup for things left over from earlier
days, and a big celebration when you finish everything on a day.


## Focus timer

Under the Spotify card (and on the phone Focus page): 25-minute focus blocks,
5 / 15 minute breaks, tap the time to set your own (1 minute up to 6 hours;
quick picks 15 … 90, 2h, 3h, 4h, 6h). Times over an hour show as h:mm:ss. It
keeps counting if you reload, chimes when done, and sends a desktop
notification if you allow it.

## Spotify

The card under your day's tasks shows what the Spotify desktop app is playing:
album art, title, artist, progress, and play / pause / skip buttons. It talks
to the Spotify app on this Mac directly, so there's nothing to sign in to.
The first time, macOS asks whether the planner may control Spotify, click OK.
(If you clicked Don't Allow: System Settings → Privacy & Security → Automation.)

**Queue (up next).** Type a song and tap ＋, or say/type "queue lover by taylor
swift", "add qi feng le by zhou shen to the queue", "play blinding lights
next".

**Queueing your playlists.** "queue let down (playlist)", "queue playlist let
down", "queue my let down playlist", 「把歌单学习加入队列」 — or type
`let down (playlist)` and tap ＋. Every song in it goes onto the up-next list
in order, marked ♫ let down.


## Files

```
app.py               native Mac window (what Vincent Planner.app runs)
server.py            Flask server + JSON API + screenshot watcher (port 5151)
overdue_popup.py     always-on-top reminder window
planner/ocr.py       screenshot → tasks (Vision OCR + Classroom line parser)
planner/spotify.py   now playing + controls via AppleScript
planner/storage.py   task storage (data/tasks.json)
planner/classroom.py Google Classroom API sync
static/              web app (index.html, style.css, app.js, characters/, icon.png)
build_app.sh         builds /Applications/Vincent Planner.app
install.sh           launchd agents; uninstall.sh removes them
data/                tasks, imported screenshots (inbox/), tokens, logs
```
