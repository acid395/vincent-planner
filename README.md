# ⚡ Vincent Planner

A planner that lives only on your Mac: a calendar with to-dos for every day,
Google Classroom assignments pulled in from screenshots (or the API), what
Spotify is playing, an always-on-top popup for things left over from earlier
days, and a big cute celebration when you finish everything on a day.

Everything is stored in `data/` on this computer. Screenshots are read with
macOS's own text recognition, so nothing is uploaded anywhere.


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
The first time, macOS asks whether the planner may control Spotify — click OK.
(If you clicked Don't Allow: System Settings → Privacy & Security → Automation.)

**Queue (up next).** Type a song and tap ＋, or say/type "queue lover by taylor
swift", "add qi feng le by zhou shen to the queue", "play blinding lights
next", 「把周杰伦的晴天加入队列」, 「下一首放告五人的爱人错过」. The list shows
under the card: tap a song to play it now, ✕ to remove, "clear" to empty it.
"What's in the queue" / 「队列里有什么」 reads it out; "clear the queue" /
「清空队列」 empties it. When the current song ends the planner starts the next
queued one, and ⏭ / "next" / 「下一首」 jumps to it. This is the planner's own
queue (Spotify's needs a Premium login), so it needs the API keys (⚙) and is
emptied if the app restarts. Albums can't be queued.

**Queueing your playlists.** "queue let down (playlist)", "queue playlist let
down", "queue my let down playlist", 「把歌单学习加入队列」 — or type
`let down (playlist)` and tap ＋. Every song in it goes onto the up-next list
in order, marked ♫ let down. If nothing is playing, the first song starts now.
"play let down (playlist)" plays your own playlist directly. This needs a
one-time ⚙ → **Connect Spotify account** (Spotify only shows your playlists
and their songs to a logged-in user). Connect opens Spotify's login in the
Mac's browser; if it says "Invalid redirect URI", add `http://127.0.0.1:5151/`
under Redirect URIs in your app on developer.spotify.com. The login is kept
in data/spotify_user.json (only readable by you); Disconnect removes it.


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
