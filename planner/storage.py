"""Tiny JSON-file task store shared by the web server and the overdue popup."""
import json
import os
import tempfile
import threading
import uuid
from datetime import date, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
TASKS_FILE = os.path.join(DATA_DIR, "tasks.json")
STATE_FILE = os.path.join(DATA_DIR, "state.json")

_lock = threading.Lock()


def _read_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


# ---------- tasks ----------

def load_tasks():
    with _lock:
        return _read_json(TASKS_FILE, [])


def save_tasks(tasks):
    with _lock:
        _write_json(TASKS_FILE, tasks)


def today_str():
    return date.today().isoformat()


def new_task(title, day, source="manual", **extra):
    task = {
        "id": uuid.uuid4().hex[:10],
        "title": title.strip(),
        "date": day,
        "done": False,
        "source": source,
        "created": datetime.now().isoformat(timespec="seconds"),
        "completed": None,
    }
    task.update(extra)
    return task


def add_task(title, day):
    tasks = load_tasks()
    task = new_task(title, day)
    tasks.append(task)
    save_tasks(tasks)
    return task


def update_task(task_id, changes):
    tasks = load_tasks()
    for t in tasks:
        if t["id"] == task_id:
            if "done" in changes:
                t["done"] = bool(changes["done"])
                t["completed"] = datetime.now().isoformat(timespec="seconds") if t["done"] else None
            if "title" in changes and changes["title"].strip():
                t["title"] = changes["title"].strip()
            if "date" in changes:
                t["date"] = changes["date"]
            save_tasks(tasks)
            return t
    return None


def delete_task(task_id):
    tasks = load_tasks()
    remaining = [t for t in tasks if t["id"] != task_id]
    save_tasks(remaining)
    return len(remaining) != len(tasks)


def overdue_tasks(tasks=None):
    """Unfinished tasks dated before today."""
    tasks = load_tasks() if tasks is None else tasks
    today = today_str()
    return sorted(
        [t for t in tasks if not t["done"] and t["date"] < today],
        key=lambda t: t["date"],
    )


# ---------- misc state (snooze, last sync, ...) ----------

def load_state():
    with _lock:
        return _read_json(STATE_FILE, {})


def set_state(**kv):
    with _lock:
        state = _read_json(STATE_FILE, {})
        state.update(kv)
        _write_json(STATE_FILE, state)
        return state
