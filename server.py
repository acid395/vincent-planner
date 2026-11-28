#!/usr/bin/env python3
"""Cute Planner local web server.  Run:  python3 server.py   then open http://localhost:5151"""
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.utils import secure_filename

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from planner import classroom, ocr, phone, spotify, storage  # noqa: E402

PORT = 5151
ROOT = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(ROOT, "static")
CHARACTERS = os.path.join(STATIC, "characters")
INBOX = os.path.join(storage.DATA_DIR, "inbox")
AUTO_SYNC_MINUTES = 10
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".tiff")

app = Flask(__name__, static_folder=STATIC, static_url_path="/static")


@app.after_request
def no_stale(resp):
    """Phones (Safari) cache pages hard; make them re-check so updates show up."""
    if request.method == "GET" and not request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache"
    return resp
_started = time.time()


# ---------- pages ----------

LOGIN_DONE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width">
<title>Spotify</title><body style="font-family:-apple-system,sans-serif;background:#fdf6ee;color:#4a3426;display:grid;place-items:center;height:90vh;text-align:center">
<div><div style="font-size:54px">{icon}</div><h2>{title}</h2><p>{msg}</p><p><a href="/">back to the planner</a></p></div>"""


@app.get("/")
def index():
    # Spotify sends you back here after "Connect Spotify account" (this is the app's registered redirect URI)
    if request.args.get("state") and spotify.is_login_callback(request.args.get("state")):
        if request.args.get("error"):
            return LOGIN_DONE.format(icon="😿", title="Not connected", msg="Spotify said: " + request.args.get("error", ""))
        try:
            u = spotify.finish_login(request.args.get("code", ""), request.args.get("state"))
        except Exception as e:
            return LOGIN_DONE.format(icon="😿", title="Not connected", msg=str(e)[:200])
        return LOGIN_DONE.format(icon="🎧", title="Spotify connected" + (f" as {u.get('name')}" if u.get("name") else ""),
                                 msg="You can close this tab. Try typing: queue let down (playlist)")
    return send_from_directory(STATIC, "index.html")


@app.get("/focus")
def focus_page():
    return send_from_directory(STATIC, "focus.html")


@app.get("/manifest.webmanifest")
def manifest():
    return send_from_directory(STATIC, "manifest.webmanifest", mimetype="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return send_from_directory(STATIC, "sw.js", mimetype="application/javascript")


# ---------- phone ----------

@app.get("/api/phone")
def phone_info():
    return jsonify({"ip": phone.lan_ip(), "url": phone.url(PORT), "ip_url": phone.ip_url(PORT), **phone.settings()})


@app.get("/api/phone/qr.png")
def phone_qr():
    return Response(phone.qr_png(phone.url(PORT)), mimetype="image/png")


@app.post("/api/phone/settings")
def phone_settings():
    body = request.get_json(force=True) or {}
    changes = {}
    if body.get("ntfy_topic", "").strip():
        changes["ntfy_topic"] = body["ntfy_topic"].strip()
    if "nag_minutes" in body:
        changes["nag_minutes"] = max(5, int(body["nag_minutes"]))
    if "nag_enabled" in body:
        changes["nag_enabled"] = bool(body["nag_enabled"])
    if "nag_today_from" in body:
        changes["nag_today_from"] = int(body["nag_today_from"])
    storage.set_state(**changes)
    return jsonify(phone.settings())


@app.post("/api/phone/test")
def phone_test():
    s = phone.settings()
    try:
        phone.push(s["ntfy_topic"], "Vincent Planner", "Notifications are working!", click=phone.url(PORT) + "?focus=1", tags=["tada"])
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


def _things_left():
    """Overdue tasks always; today's unfinished ones from the evening on."""
    tasks = storage.load_tasks()
    today = storage.today_str()
    left = [t for t in tasks if not t["done"] and t["date"] < today]
    if datetime.now().hour >= phone.settings()["nag_today_from"]:
        left += [t for t in tasks if not t["done"] and t["date"] == today]
    return left


def _nag_loop():
    last = 0
    while True:
        time.sleep(30)
        try:
            s = phone.settings()
            if not s["nag_enabled"] or time.time() - last < s["nag_minutes"] * 60:
                continue
            left = _things_left()
            if not left:
                continue
            titles = "\n".join(f"• {t['title']}" for t in left[:8])
            if len(left) > 8:
                titles += f"\n…and {len(left) - 8} more"
            phone.push(s["ntfy_topic"], f"{len(left)} thing{'s' if len(left) != 1 else ''} still to do",
                       titles, click=phone.url(PORT) + "?focus=1", priority="high", tags=["pleading_face"])
            last = time.time()
        except Exception:
            traceback.print_exc()


# ---------- tasks ----------

@app.get("/api/tasks")
def list_tasks():
    tasks = storage.load_tasks()
    start, end = request.args.get("from"), request.args.get("to")
    if start:
        tasks = [t for t in tasks if t["date"] >= start]
    if end:
        tasks = [t for t in tasks if t["date"] <= end]
    return jsonify(sorted(tasks, key=lambda t: (t["date"], t["done"], t["created"])))


@app.get("/api/tasks/version")
def tasks_version():
    """Cheap change marker so every open screen (Mac, phone, focus mode) can stay in sync."""
    try:
        return jsonify({"v": os.stat(storage.TASKS_FILE).st_mtime_ns})
    except OSError:
        return jsonify({"v": 0})


@app.post("/api/tasks")
def create_task():
    body = request.get_json(force=True) or {}
    title, day = (body.get("title") or "").strip(), body.get("date")
    if not title or not day:
        return jsonify({"error": "title and date required"}), 400
    return jsonify(storage.add_task(title, day)), 201


@app.patch("/api/tasks/<task_id>")
def patch_task(task_id):
    t = storage.update_task(task_id, request.get_json(force=True) or {})
    return (jsonify(t), 200) if t else (jsonify({"error": "not found"}), 404)


@app.delete("/api/tasks/<task_id>")
def remove_task(task_id):
    ok = storage.delete_task(task_id)
    return (jsonify({"ok": True}), 200) if ok else (jsonify({"error": "not found"}), 404)


@app.get("/api/overdue")
def overdue():
    return jsonify(storage.overdue_tasks())


@app.post("/api/overdue/popup")
def trigger_popup():
    """Lets the web page (or you) force the always-on-top popup to show now."""
    subprocess.Popen([sys.executable, os.path.join(ROOT, "overdue_popup.py"), "--force"])
    return jsonify({"ok": True})


# ---------- characters / themes ----------

@app.get("/api/characters")
def characters():
    """Image files in static/characters/ -> {name: url}."""
    out = {}
    if os.path.isdir(CHARACTERS):
        for fn in sorted(os.listdir(CHARACTERS)):
            name, ext = os.path.splitext(fn)
            if ext.lower() in IMAGE_EXT + (".svg",):
                out[name.lower()] = f"/static/characters/{fn}"
    return jsonify(out)


# ---------- screenshots -> tasks ----------

def _record_import(result, name, before_ids):
    created = [t["id"] for t in result["tasks"] if t["id"] not in before_ids]
    storage.set_state(last_import={
        "at": datetime.now().isoformat(timespec="seconds"), "file": name,
        "found": result["found"], "tasks": result["tasks"], "created_ids": created, "seen": False,
    })


def _import_file(path, name):
    before_ids = {t["id"] for t in storage.load_tasks()}
    result = ocr.import_screenshot(path)
    if result["found"]:
        _record_import(result, name, before_ids)
    return result


@app.post("/api/screenshot")
def upload_screenshot():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify({"error": "no file"}), 400
    os.makedirs(INBOX, exist_ok=True)
    name = secure_filename(f.filename) or "screenshot.png"
    path = os.path.join(INBOX, f"{int(time.time())}_{name}")
    f.save(path)
    _mark_processed(path)
    try:
        result = _import_file(path, name)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"could not read screenshot: {e}"}), 400
    return jsonify(result)


@app.get("/api/import/last")
def import_last():
    return jsonify(storage.load_state().get("last_import"))


@app.post("/api/import/seen")
def import_seen():
    li = storage.load_state().get("last_import")
    if li:
        li["seen"] = True
        storage.set_state(last_import=li)
    return jsonify({"ok": True})


@app.post("/api/import/undo")
def import_undo():
    li = storage.load_state().get("last_import") or {}
    for tid in li.get("created_ids", []):
        storage.delete_task(tid)
    storage.set_state(last_import=None)
    return jsonify({"ok": True, "removed": len(li.get("created_ids", []))})


def _screenshot_dirs():
    dirs = [INBOX, os.path.expanduser("~/Desktop")]
    try:
        loc = subprocess.run(["defaults", "read", "com.apple.screencapture", "location"],
                             capture_output=True, text=True, timeout=3).stdout.strip()
        if loc:
            dirs.append(os.path.expanduser(loc))
    except Exception:
        pass
    return list(dict.fromkeys(d for d in dirs if d))


_processed = set()


def _mark_processed(path):
    try:
        _processed.add(f"{path}:{int(os.stat(path).st_mtime)}")
    except OSError:
        pass


def _watch_loop():
    """Auto-import new screenshots that mention due dates (Classroom-looking)."""
    os.makedirs(INBOX, exist_ok=True)
    dirs = _screenshot_dirs()
    while True:
        time.sleep(4)
        for d in dirs:
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for fn in names:
                if fn.startswith(".") or not fn.lower().endswith(IMAGE_EXT):
                    continue
                path = os.path.join(d, fn)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                key = f"{path}:{int(st.st_mtime)}"
                if key in _processed:
                    continue
                if st.st_mtime < _started:          # existed before we started
                    _processed.add(key)
                    continue
                if time.time() - st.st_mtime < 2:   # still being written
                    continue
                _processed.add(key)
                try:
                    lines = ocr.ocr_lines(path)
                    if not any(ocr.DUE_RE.search(l) for l in lines):
                        continue
                    found = ocr.extract_tasks(lines)
                    if not found:
                        continue
                    before_ids = {t["id"] for t in storage.load_tasks()}
                    tasks = ocr.import_tasks(found)
                    _record_import({"lines": lines, "found": found, "tasks": tasks}, fn, before_ids)
                    print(f"📸 imported {len(found)} task(s) from {fn}")
                except Exception:
                    traceback.print_exc()


# ---------- spotify ----------

@app.get("/api/spotify/now")
def spotify_now():
    d = spotify.now_playing()
    d["queue"] = spotify.get_queue()
    return jsonify(d)


@app.post("/api/spotify/ask")
def spotify_ask():
    text = (request.get_json(force=True) or {}).get("text", "")
    try:
        return jsonify(spotify.ask(text))
    except Exception as e:
        traceback.print_exc()
        return jsonify({"ok": False, "say": f"Spotify didn't answer: {str(e)[:120]}"}), 400


@app.get("/api/spotify/keys")
def spotify_keys():
    k = spotify.keys()
    return jsonify({"set": bool(k), "client_id": k["client_id"] if k else ""})


@app.post("/api/spotify/keys")
def spotify_keys_save():
    body = request.get_json(force=True) or {}
    spotify.save_keys(body.get("client_id", ""), body.get("client_secret", ""))
    try:
        spotify.search("test", "track")
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)[:200]}), 400


@app.get("/api/spotify/queue")
def spotify_queue():
    return jsonify({"items": spotify.get_queue()})


@app.post("/api/spotify/queue")
def spotify_queue_add():
    text = (request.get_json(silent=True) or {}).get("text", "").strip()
    if not text:
        return jsonify({"ok": False, "say": "type a song to queue"})
    text = re.sub(r"^\s*(?:queue(?: up)?|add)\s+", "", text, flags=re.I)     # typed "queue X" then tapped ＋
    try:
        return jsonify(spotify.ask("queue " + text))
    except Exception as e:
        return jsonify({"ok": False, "say": str(e)[:160]})


@app.get("/api/spotify/account")
def spotify_account():
    return jsonify({**spotify.account(), "redirect": spotify.REDIRECT})


@app.post("/api/spotify/login")
def spotify_login():
    """Opens Spotify's login page in the Mac's browser (also when tapped on the phone)."""
    url = spotify.login_url()
    if not url:
        return jsonify({"ok": False, "say": "save your API keys first"})
    subprocess.Popen(["open", url])
    return jsonify({"ok": True, "url": url})


@app.post("/api/spotify/disconnect")
def spotify_disconnect():
    spotify.disconnect()
    return jsonify({"ok": True})


@app.post("/api/spotify/queue/clear")
def spotify_queue_clear():
    spotify.clear_queue()
    return jsonify({"ok": True})


@app.delete("/api/spotify/queue/<int:index>")
def spotify_queue_remove(index):
    return jsonify({"ok": spotify.remove_from_queue(index)})


@app.post("/api/spotify/queue/play/<int:index>")
def spotify_queue_play(index):
    """Tap a queued song: play it now."""
    items = spotify.get_queue()
    if not 0 <= index < len(items):
        return jsonify({"ok": False})
    spotify.remove_from_queue(index)
    spotify.play_uri(items[index]["uri"])
    return jsonify({"ok": True})


@app.post("/api/spotify/<cmd>")
def spotify_cmd(cmd):
    try:
        if cmd == "next" and spotify.play_next_in_queue():   # ⏭ goes to your queue first
            return jsonify({"ok": True})
        spotify.command(cmd)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400


# ---------- google classroom ----------

@app.get("/api/classroom/status")
def classroom_status():
    return jsonify({
        "has_credentials": classroom.has_credentials(),
        "connected": classroom.is_connected(),
        "last_sync": storage.load_state().get("last_sync"),
    })


@app.post("/api/classroom/connect")
def classroom_connect():
    try:
        classroom.connect()
        summary = classroom.sync()
        return jsonify({"ok": True, "summary": summary})
    except Exception as e:  # surfaced in the UI
        traceback.print_exc()
        return jsonify({"ok": False, "error": str(e)}), 400


@app.post("/api/classroom/disconnect")
def classroom_disconnect():
    classroom.disconnect()
    return jsonify({"ok": True})


@app.post("/api/classroom/sync")
def classroom_sync():
    try:
        return jsonify({"ok": True, "summary": classroom.sync()})
    except Exception as e:
        traceback.print_exc()
        return jsonify({"ok": False, "error": str(e)}), 400


def _auto_sync_loop():
    while True:
        time.sleep(AUTO_SYNC_MINUTES * 60)
        if classroom.is_connected():
            try:
                classroom.sync()
            except Exception:
                traceback.print_exc()


def run():
    threading.Thread(target=_auto_sync_loop, daemon=True).start()
    threading.Thread(target=_watch_loop, daemon=True).start()
    threading.Thread(target=_nag_loop, daemon=True).start()
    print(f"\n  ⚡ Vincent Planner running at http://localhost:{PORT}  (phone: {phone.url(PORT)})\n", flush=True)
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)


if __name__ == "__main__":
    run()
