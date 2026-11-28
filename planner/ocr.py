"""Screenshot -> tasks.

Reads text out of a screenshot with macOS's built-in Vision framework (no
extra installs, nothing leaves the computer) and looks for Google Classroom
style lines such as "Due Tomorrow, 11:59 PM", "Due Nov 12", "Missing",
"Turned in". Works on the To-do page, the Classwork page and the Stream.
"""
import re
from datetime import date, timedelta

from . import storage

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9
WEEKDAYS = {d: i for i, d in enumerate(
    ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}
WEEKDAYS.update({d[:3]: i for d, i in list(WEEKDAYS.items())})

MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))
WDAY_RE = "|".join(sorted(WEEKDAYS, key=len, reverse=True))

DUE_RE = re.compile(r"\b(due|missing|late)\b\s*:?", re.I)
DONE_RE = re.compile(r"\b(turned in|handed in|submitted|graded|returned|marked as done)\b", re.I)
NOISE_RE = re.compile(
    r"^(assigned|missing|done|to-?do|view all|classwork|stream|people|grades|"
    r"no due date|posted .*|edited .*|\d+ (points?|pts)|"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? \d{1,2}(, \d{4})?|"
    r"this week|next week|later|no work due|this month|earlier|yesterday|today|tomorrow|"
    r"(mon|tue|wed|thu|fri|sat|sun)\w*|all classes|google classroom|classroom|search|"
    r"\d{1,2}:\d{2}\s*(am|pm)?)$", re.I)
PREFIX_RE = re.compile(
    r"^(.*?posted (a )?new (assignment|material|question|quiz)|new assignment|assignment|"
    r"new material|material|quiz|question|new quiz)\s*:\s*", re.I)

DATE_PATTERNS = [
    (re.compile(r"\b(today|tomorrow|yesterday)\b", re.I), "rel"),
    (re.compile(rf"\b({MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I), "mdy"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTH_RE})\.?(?:,?\s+(\d{{4}}))?\b", re.I), "dmy"),
    (re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b"), "slash"),
    (re.compile(rf"\b(last\s+)?({WDAY_RE})\b", re.I), "wday"),
]


# ---------- OCR ----------

def ocr_lines(path):
    """Return the text lines of an image, top to bottom, left to right."""
    import Quartz
    import Vision
    from Foundation import NSURL

    src = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(path), None)
    if src is None:
        raise RuntimeError("could not read image")
    img = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setUsesLanguageCorrection_(True)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(img, None)
    ok, err = handler.performRequests_error_([req], None)
    if not ok:
        raise RuntimeError(f"OCR failed: {err}")

    items = []
    for obs in req.results() or []:
        cands = obs.topCandidates_(1)
        if not cands:
            continue
        box = obs.boundingBox()  # normalised, origin bottom-left
        items.append({
            "text": cands[0].string().strip(),
            "x": box.origin.x, "y": box.origin.y + box.size.height / 2, "h": box.size.height,
        })
    items.sort(key=lambda i: -i["y"])

    rows = []
    for it in items:
        if rows and abs(rows[-1]["y"] - it["y"]) < max(it["h"], rows[-1]["h"]) * 0.6:
            rows[-1]["parts"].append(it)
        else:
            rows.append({"y": it["y"], "h": it["h"], "parts": [it]})
    lines = []
    for r in rows:
        r["parts"].sort(key=lambda i: i["x"])
        lines.append("  ".join(p["text"] for p in r["parts"]).strip())
    return [l for l in lines if l]


# ---------- date parsing ----------

def parse_date(text, today=None):
    today = today or date.today()
    for rx, kind in DATE_PATTERNS:
        m = rx.search(text)
        if not m:
            continue
        try:
            if kind == "rel":
                w = m.group(1).lower()
                return (today + timedelta(days={"today": 0, "tomorrow": 1, "yesterday": -1}[w])).isoformat()
            if kind in ("mdy", "dmy"):
                mon = MONTHS[(m.group(1) if kind == "mdy" else m.group(2)).lower()]
                day = int(m.group(2) if kind == "mdy" else m.group(1))
                year = int(m.group(3)) if m.group(3) else None
                return _with_year(mon, day, year, today)
            if kind == "slash":
                a, b = int(m.group(1)), int(m.group(2))
                year = m.group(3)
                year = (int(year) + 2000 if year and len(year) == 2 else int(year)) if year else None
                mon, day = (a, b) if a <= 12 else (b, a)
                return _with_year(mon, day, year, today)
            if kind == "wday":
                wd = WEEKDAYS[m.group(2).lower()]
                ahead = (wd - today.weekday()) % 7
                if m.group(1):  # "last Monday"
                    ahead = ahead - 7 if ahead else -7
                return (today + timedelta(days=ahead)).isoformat()
        except (ValueError, KeyError):
            continue
    return None


def _with_year(mon, day, year, today):
    if year:
        return date(year, mon, day).isoformat()
    d = date(today.year, mon, day)
    if (d - today).days < -60:
        d = date(today.year + 1, mon, day)
    elif (d - today).days > 300:
        d = date(today.year - 1, mon, day)
    return d.isoformat()


# ---------- turning lines into tasks ----------

def _clean_title(s):
    s = PREFIX_RE.sub("", s.strip(" -•·|:–—\t"))
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip()


def _is_noise(line):
    return (not line) or len(line) < 3 or bool(NOISE_RE.match(line.strip())) or \
        bool(DUE_RE.match(line.strip())) or parse_date(line) is not None and len(line) < 24


def extract_tasks(lines, today=None):
    """-> [{title, date, done, course}] from OCR'd lines."""
    today = today or date.today()
    found = []
    # how often each line appears right before a "Due" line: class names repeat.
    for i, line in enumerate(lines):
        m = DUE_RE.search(line)
        if not m:
            continue
        after = line[m.end():]
        due = parse_date(after, today) or (parse_date(line, today) if m.start() > 0 else None)
        kw = m.group(1).lower()
        if due is None and kw != "missing":
            continue

        before = _clean_title(line[:m.start()])
        title, course = None, None
        done = bool(DONE_RE.search(line))
        if len(before) >= 3 and not _is_noise(before):
            title = before
            # OCR often merges "Title   Due ..." on one line; the class name is then below it
            nxt = _clean_title(lines[i + 1]) if i + 1 < len(lines) else ""
            if nxt and not DUE_RE.search(nxt) and not _is_noise(nxt) and len(nxt) <= 40:
                course = nxt
            if i + 1 < len(lines) and DONE_RE.search(lines[i + 1]):
                done = True
        else:
            # look upward for the title (and maybe class name) lines
            cands = []
            for j in range(i - 1, max(-1, i - 5), -1):
                lj = _clean_title(lines[j])
                if DUE_RE.search(lines[j]):
                    break
                if DONE_RE.search(lj):
                    done = True
                    continue
                if not _is_noise(lj):
                    cands.append(lj)
                if len(cands) == 2:
                    break
            if not cands:
                continue
            # Classroom stacks: title / class name / "Due …" — so with two
            # candidates the nearer one is the class unless it's clearly long.
            if len(cands) == 2 and (len(cands[0]) <= 40 or _looks_like_course(cands[0], lines)):
                course, title = cands[0], cands[1]
            else:
                title = cands[0]
        if not title:
            continue

        if kw == "missing":
            done = False
        if due is None:  # "Missing" without a readable date: put it on yesterday so it nags
            due = (today - timedelta(days=1)).isoformat()
        found.append({"title": title, "date": due, "done": done, "course": course})

    # de-duplicate within the screenshot
    seen, out = set(), []
    for t in found:
        key = (t["title"].lower(), t["date"])
        if key not in seen:
            seen.add(key)
            out.append(t)
    return out


def _looks_like_course(s, lines):
    if re.search(r"\b(period|grade|block|class|p\d|yr|year|\d{4}|sec(tion)?|hon(ou)?rs|ap|ib)\b", s, re.I):
        return True
    return sum(1 for l in lines if _clean_title(l) == s) >= 2


# ---------- importing ----------

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def import_tasks(found, source="screenshot"):
    """Merge extracted tasks into storage. Returns the list of affected tasks."""
    tasks = storage.load_tasks()
    affected = []
    for f in found:
        key = _norm(f["title"])
        match = next((t for t in tasks if _norm(t["title"]) == key), None)
        if match:
            changed = False
            if match["date"] != f["date"] and not match["done"]:
                match["date"] = f["date"]; changed = True
            if f["done"] and not match["done"]:
                match["done"] = True
                match["completed"] = storage.datetime.now().isoformat(timespec="seconds")
                changed = True
            if f.get("course") and not match.get("course"):
                match["course"] = f["course"]; changed = True
            if changed:
                affected.append(match)
        else:
            t = storage.new_task(f["title"], f["date"], source=source, course=f.get("course"))
            if f["done"]:
                t["done"] = True
                t["completed"] = storage.datetime.now().isoformat(timespec="seconds")
            tasks.append(t)
            affected.append(t)
    storage.save_tasks(tasks)
    return affected


def import_screenshot(path):
    lines = ocr_lines(path)
    found = extract_tasks(lines)
    affected = import_tasks(found) if found else []
    return {"lines": lines, "found": found, "tasks": affected}
