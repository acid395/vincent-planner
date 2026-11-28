"""Google Classroom sync.

Needs data/credentials.json (an OAuth "Desktop app" client from Google Cloud
Console). First call to connect() opens a browser to sign in; the token is
saved to data/token.json and refreshed automatically afterwards.
"""
import os
from datetime import datetime, timezone

from . import storage

CREDENTIALS_FILE = os.path.join(storage.DATA_DIR, "credentials.json")
TOKEN_FILE = os.path.join(storage.DATA_DIR, "token.json")

SCOPES = [
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
    "https://www.googleapis.com/auth/classroom.student-submissions.me.readonly",
]

SUBMITTED_STATES = {"TURNED_IN", "RETURNED"}


def has_credentials():
    return os.path.exists(CREDENTIALS_FILE)


def is_connected():
    return os.path.exists(TOKEN_FILE)


def _load_creds(interactive=False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    creds = None
    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            with open(TOKEN_FILE, "w") as f:
                f.write(creds.to_json())
            return creds
        except Exception:
            creds = None
    if not interactive:
        return None
    if not has_credentials():
        raise RuntimeError(
            "data/credentials.json is missing. See README.md for how to create it."
        )
    from google_auth_oauthlib.flow import InstalledAppFlow

    flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent")
    with open(TOKEN_FILE, "w") as f:
        f.write(creds.to_json())
    return creds


def connect():
    """Interactive sign-in (opens the browser)."""
    _load_creds(interactive=True)
    return True


def disconnect():
    if os.path.exists(TOKEN_FILE):
        os.remove(TOKEN_FILE)


def _due_to_local_date(work):
    """Classroom stores due date/time in UTC pieces; convert to local YYYY-MM-DD."""
    d = work.get("dueDate")
    if not d:
        return None
    t = work.get("dueTime", {})
    dt = datetime(
        d["year"], d["month"], d["day"],
        t.get("hours", 23), t.get("minutes", 59), tzinfo=timezone.utc,
    )
    return dt.astimezone().date().isoformat()


def sync():
    """Pull assignments + submission state. Returns a summary dict."""
    from googleapiclient.discovery import build

    creds = _load_creds(interactive=False)
    if creds is None:
        raise RuntimeError("Not connected to Google Classroom yet.")

    service = build("classroom", "v1", credentials=creds, cache_discovery=False)

    courses = []
    page = None
    while True:
        resp = service.courses().list(
            courseStates=["ACTIVE"], studentId="me", pageToken=page
        ).execute()
        courses += resp.get("courses", [])
        page = resp.get("nextPageToken")
        if not page:
            break

    tasks = storage.load_tasks()
    by_cw = {t.get("classroom_id"): t for t in tasks if t.get("source") == "classroom"}
    seen = set()
    added = updated = completed = 0

    for course in courses:
        cid = course["id"]
        cname = course.get("name", "Class")

        works = []
        page = None
        while True:
            resp = service.courses().courseWork().list(
                courseId=cid, courseWorkStates=["PUBLISHED"], pageToken=page
            ).execute()
            works += resp.get("courseWork", [])
            page = resp.get("nextPageToken")
            if not page:
                break

        # One call per course for all of my submissions.
        subs = {}
        page = None
        while True:
            resp = service.courses().courseWork().studentSubmissions().list(
                courseId=cid, courseWorkId="-", userId="me", pageToken=page
            ).execute()
            for s in resp.get("studentSubmissions", []):
                subs[s["courseWorkId"]] = s.get("state", "NEW")
            page = resp.get("nextPageToken")
            if not page:
                break

        for w in works:
            due = _due_to_local_date(w)
            if not due:
                continue  # no due date: nothing to put on a calendar day
            key = f"{cid}:{w['id']}"
            seen.add(key)
            done = subs.get(w["id"], "NEW") in SUBMITTED_STATES
            existing = by_cw.get(key)
            if existing:
                changed = False
                if existing["title"] != w.get("title", "Assignment"):
                    existing["title"] = w.get("title", "Assignment")
                    changed = True
                if existing["date"] != due:
                    existing["date"] = due
                    changed = True
                if done and not existing["done"]:
                    existing["done"] = True
                    existing["completed"] = datetime.now().isoformat(timespec="seconds")
                    completed += 1
                    changed = True
                existing["course"] = cname
                existing["link"] = w.get("alternateLink")
                if changed:
                    updated += 1
            else:
                t = storage.new_task(
                    w.get("title", "Assignment"), due, source="classroom",
                    classroom_id=key, course=cname, link=w.get("alternateLink"),
                )
                if done:
                    t["done"] = True
                    t["completed"] = datetime.now().isoformat(timespec="seconds")
                tasks.append(t)
                added += 1

    # Assignments deleted from Classroom disappear here too (only unfinished ones).
    tasks = [
        t for t in tasks
        if not (t.get("source") == "classroom" and t.get("classroom_id") not in seen and not t["done"])
    ]

    storage.save_tasks(tasks)
    summary = {
        "courses": len(courses), "added": added, "updated": updated,
        "completed": completed, "at": datetime.now().isoformat(timespec="seconds"),
    }
    storage.set_state(last_sync=summary)
    return summary
