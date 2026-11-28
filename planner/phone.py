"""Phone helpers: the LAN address + QR code, and push notifications via ntfy.sh.

ntfy is a free, account-less push service: install the ntfy app on the phone,
subscribe to a topic name, and anything POSTed to https://ntfy.sh/<topic>
shows up as a notification.
"""
import io
import secrets
import socket
import urllib.request

from . import storage


def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def hostname():
    """The Mac's Bonjour name (e.g. Vincents-Laptop-2.local). Unlike the Wi-Fi number, it never changes."""
    import subprocess
    try:
        name = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=3).stdout.strip()
        return f"{name}.local" if name else None
    except Exception:
        return None


def url(port):
    host = hostname()
    return f"http://{host}:{port}/" if host else ip_url(port)


def ip_url(port):
    return f"http://{lan_ip()}:{port}/"


def qr_png(data):
    import qrcode
    img = qrcode.make(data, box_size=8, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def settings():
    st = storage.load_state()
    topic = st.get("ntfy_topic")
    if not topic:  # make a hard-to-guess default so nobody else can post to it
        topic = f"vincent-planner-{secrets.token_hex(3)}"
        storage.set_state(ntfy_topic=topic)
    return {
        "ntfy_topic": topic,
        "nag_minutes": int(st.get("nag_minutes", 30)),
        "nag_enabled": bool(st.get("nag_enabled", False)),
        "nag_today_from": int(st.get("nag_today_from", 18)),
    }


def _ascii(s):
    return s.encode("latin-1", "ignore").decode("latin-1")


def push(topic, title, message, click=None, priority="high", tags=None):
    req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=message.encode("utf-8"), method="POST")
    req.add_header("Title", _ascii(title))
    req.add_header("Priority", priority)
    if click:
        req.add_header("Click", click)
    if tags:
        req.add_header("Tags", ",".join(tags))
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status
