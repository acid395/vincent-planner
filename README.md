# ⚡ Vincent Planner

A planner that lives only on your Mac: a calendar with to-dos for every day,
Google Classroom assignments pulled in from screenshots (or the API), what
Spotify is playing, an always-on-top popup for things left over from earlier
days, and a big cute celebration when you finish everything on a day.

Everything is stored in `data/` on this computer. Screenshots are read with
macOS's own text recognition, so nothing is uploaded anywhere.

## Open it

**Vincent Planner.app** is in `/Applications` (Finder → Applications, or Launchpad / Spotlight).
Double-click it, or drag it to the Dock. It starts the server itself.

Rebuild the app any time with `./build_app.sh`. You can also use it in a
browser at <http://localhost:5151> while the app or `python3 server.py` runs.

## Background bits (run once)

```
cd ~/VincentPlanner && ./install.sh
```
This makes the server start at login and runs the overdue check every 30 min.
`./uninstall.sh` removes both (your tasks are kept).

## Using it

- Click a day, type a task, press enter. Tick the circle when it's done.
- Finishing **every** task on a day brings in a character with confetti and a
  chime. Single ticks just get a small boing.
- Double-click a task to rename it; hover and press × to delete.
- Tasks left unfinished on earlier days show in the panel at the top
  ("→ today" moves them, "✓" finishes them) and in the popup window.
- Themes: Snoopy, Pikachu, Pusheen, Chiikawa, Rilakkuma, Cinnamoroll, or
  🎲 **Mix**, which picks a random one every time you open the app and lets any
  of them show up for the celebration. Images live in `static/characters/`;
  replace any of them with your own (`snoopy.png`, `pikachu.png`, …).

## On your phone

Click **📱 Phone** in the app. It shows a QR code for the planner's address on
your home Wi-Fi: `http://Vincents-Laptop-2.local:5151/`. That's the Mac's own
name, so it keeps working when the router gives the Mac a new number (the
number address, e.g. 10.0.0.29, is shown as a backup but can change).

The phone can only reach the planner while the Mac is awake and the server is
running. `./install.sh` (run once) starts the server at login in the
background, so it runs even when the planner window is closed, and keeps the
Mac from sleeping while it's plugged in. On battery, or with the lid closed,
the Mac can still sleep and the phone will say the address can't be reached.

On the phone:

- **Home-screen app:** Safari → Share → *Add to Home Screen* (iPhone), or
  Chrome → ⋮ → *Add to Home screen* (Android).
- **Focus mode:** tap **🎯 focus** next to "Today". The app goes full screen
  and shows only what's left (overdue + today), the timer, and nothing else.
  It ends when the last task is ticked, and it comes back on if you reopen
  the app before then. To leave early: press and hold **✕ leave** (top right)
  for 2 seconds, press Esc twice on the Mac, or hold the character in the
  top-left corner for 4 seconds. (The `/focus` address just opens focus mode.)
- **Tell Spotify what to play:** the bar under the Spotify card (also in
  focus mode) takes typed or spoken requests: *play lover by taylor swift*,
  *play the album 1989 by taylor swift*, *play playlist chill vibes*, *play some
  jj lin*, *pause*, *skip*, *back*, *louder* / *quieter* / *volume 40*,
  *shuffle on*, *what's playing*. Chinese works too, typed or spoken:
  *播放周杰伦的晴天*, *来点林俊杰的歌*, *放周杰伦的专辑范特西*, *播放歌单 学习*,
  *暂停*, *下一首*, *上一首*, *大声点*, *音量调到五十*, *随机播放*, *这是什么歌*.
  Wake word in Chinese: *皮卡丘* (or *Spotify*). The EN / 中 pill picks the voice
  language, or just say *"Chinese"* (also *"Chinese, Spotify play …"*) to switch
  and *「英文」* to switch back. Typing understands both at once. Pinyin works too:
  *play qi feng le by zhou shen* finds Zhou Shen's 起風了 (the planner finds the
  singer on Spotify and compares the pinyin of their song titles), and that
  needs `python3 -m pip install pypinyin Pinyin2Hanzi` (already installed here).
  Bare names play the singer or band: *play gao wu ren* (or a near miss like
  *gao wu shen*) plays 告五人, *play zhou jie lun* plays Jay Chou.
- **How the Mac listens:** the app uses Apple's on-device speech recognition
  directly (`planner/voice.py`, needs `pyobjc-framework-Speech` and
  `pyobjc-framework-AVFoundation`, installed here). The mic stays open in one
  steady stream, so Spotify's volume isn't dipped the way browser listening
  does it, and nothing is sent to Apple. Settings like hands-free and the voice
  language are kept between launches. On the Mac, hands-free is on by default: just start with
  a wake word, *"Spotify, play lover by taylor swift"* (also *planner* or
  *pikachu*), or say *"Spotify"*, wait for the chime, then the request. The
  hands-free pill beside the bar turns it off. Or tap 🎤 and speak (macOS asks once to
  allow Speech Recognition and the Microphone). On the phone, tap the bar and
  use the microphone key on the keyboard: phones block page mics on plain http. Without API keys a *play …* request opens the search inside
  Spotify on the Mac and you tap the top result; with keys (⚙ next to the bar,
  from developer.spotify.com/dashboard, Premium required) it plays straight away.
- **Nagging notifications:** install the free **ntfy** app, subscribe to the
  topic shown in the panel, and turn *nagging on*. The Mac then pushes a
  notification every 15–120 min (your choice) while anything is still to do:
  overdue tasks always, today's tasks from the evening (adjustable).
- **"Only this until I'm done":** no phone lets an app block the others. The
  built-in way to lock yourself to one app is **Guided Access** on iPhone
  (Settings → Accessibility → Guided Access → on; then open the Focus page and
  triple-click the side button) or **App pinning** on Android (Settings →
  Security → App pinning). You decide when to unlock, with your passcode.
- **Away from home:** install **Tailscale** (free) on the Mac and the phone and
  use the Mac's Tailscale address instead of the Wi-Fi one.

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

## Google Classroom from a screenshot

Take a screenshot of your Classroom **To-do** page (or Classwork, or the
Stream) with ⌘⇧4 (or ⌘⇧3). The planner watches your screenshots folder,
reads any image that mentions "Due …", and adds the assignments to their due
days. A panel shows what it found, with **Undo** if it misread something.

- "Due Tomorrow", "Due Monday", "Due Nov 12, 11:59 PM", "Due 12 Nov" all work.
- Items under the **Done** tab, or marked "Turned in" / "Graded", are ticked off.
  So: screenshot the Done tab after submitting and the task disappears.
- Items under **Missing** go on their (past) due date so they nag you.
- Same assignment again later → it updates the existing task instead of
  duplicating it.
- You can also click **📸 Screenshot** or drag an image onto the window.

The first time the server reads your Desktop, macOS may ask to allow
"python3" access to the Desktop folder — click Allow, or the auto-import will
only see files you drag in.

## Overdue popup

`overdue_popup.py` runs every 30 minutes (and at login) once installed. If any
task from a previous day is unfinished, it opens a window that stays on top
of everything, with **Done ✓** / **→ Today** / **Snooze 30 min** buttons.
"Show popup" in the app forces it to appear now. To change the interval,
edit `StartInterval` (seconds) in `install.sh` and re-run it.

## Google Classroom API (optional, if your school allows it)

1. <https://console.cloud.google.com/> → create a project.
2. APIs & Services → Library → **Google Classroom API** → Enable.
3. OAuth consent screen → External → app name + your email → add yourself under Test users.
4. Credentials → Create credentials → OAuth client ID → **Desktop app** → Download JSON.
5. Save it as `~/VincentPlanner/data/credentials.json`, then click **Connect** in the app.

It then re-syncs every 10 minutes and ticks off anything turned in. If Google
shows "access blocked", your school admin has disabled it; use screenshots.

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
