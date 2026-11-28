#!/usr/bin/env python3
"""Always-on-top popup listing unfinished tasks from previous days.

Run by launchd every 30 min (see install.sh). Exits silently if nothing is
overdue or you pressed "snooze". Use --force to show it regardless.
"""
import os
import subprocess
import sys
import webbrowser
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from planner import storage  # noqa: E402

FORCE = "--force" in sys.argv
SNOOZE_MINUTES = 30
PLANNER_URL = "http://localhost:5151"

CHEERS = ["Yay!! ✨", "You did it! 🎉", "So proud of you 💖", "Nice one! ⭐", "Woohoo! 🌈"]


def snoozed():
    until = storage.load_state().get("snooze_until")
    return bool(until) and datetime.fromisoformat(until) > datetime.now()


def pretty(d):
    dt = datetime.fromisoformat(d)
    days = (datetime.now().date() - dt.date()).days
    when = "yesterday" if days == 1 else f"{days} days ago"
    return f"{dt.strftime('%a %-d %b')} · {when}"


def bring_to_front():
    """macOS: make our process frontmost even over full-screen apps."""
    try:
        subprocess.run(
            ["osascript", "-e",
             f'tell application "System Events" to set frontmost of '
             f'(first process whose unix id is {os.getpid()}) to true'],
            capture_output=True, timeout=3,
        )
    except Exception:
        pass


def ding():
    try:
        subprocess.Popen(["afplay", "/System/Library/Sounds/Glass.aiff"])
    except Exception:
        pass


def main():
    overdue = storage.overdue_tasks()
    if not overdue and not FORCE:
        return
    if snoozed() and not FORCE:
        return

    import tkinter as tk
    from tkinter import font as tkfont

    BG, CARD, INK, ACCENT, SOFT = "#fff5f8", "#ffffff", "#4a3b47", "#f8a5c2", "#ffe4ee"

    root = tk.Tk()
    root.title("Vincent Planner · still to do")
    root.configure(bg=BG)
    root.attributes("-topmost", True)
    root.resizable(False, False)

    title_font = tkfont.Font(family="Avenir Next", size=20, weight="bold")
    body_font = tkfont.Font(family="Avenir Next", size=13)
    small_font = tkfont.Font(family="Avenir Next", size=11)

    tk.Label(root, text="🐾  Psst… these are still waiting for you!",
             font=title_font, bg=BG, fg=INK, pady=14, padx=20).pack()

    list_frame = tk.Frame(root, bg=BG)
    list_frame.pack(fill="both", padx=20)

    rows = {}

    def mark_done(task):
        storage.update_task(task["id"], {"done": True})
        row = rows.pop(task["id"])
        for w in row.winfo_children():
            w.destroy()
        tk.Label(row, text=f"{CHEERS[hash(task['id']) % len(CHEERS)]}  {task['title']}",
                 font=body_font, bg=SOFT, fg=INK, anchor="w", padx=12, pady=8).pack(fill="x")
        root.after(900, row.destroy)
        root.after(1000, check_empty)

    def move_today(task):
        storage.update_task(task["id"], {"date": storage.today_str()})
        rows.pop(task["id"]).destroy()
        check_empty()

    def check_empty():
        if not rows:
            for w in list_frame.winfo_children():
                w.destroy()
            tk.Label(list_frame, text="All caught up! 🎉💖", font=title_font,
                     bg=BG, fg=ACCENT, pady=20).pack()
            root.after(1800, root.destroy)

    def build_rows():
        for task in overdue:
            row = tk.Frame(list_frame, bg=CARD, highlightbackground=SOFT,
                           highlightthickness=2)
            row.pack(fill="x", pady=5)
            rows[task["id"]] = row
            text = tk.Frame(row, bg=CARD)
            text.pack(side="left", fill="x", expand=True, padx=12, pady=8)
            label = task["title"]
            if task.get("course"):
                label += f"   ·  {task['course']}"
            tk.Label(text, text=label, font=body_font, bg=CARD, fg=INK,
                     anchor="w", wraplength=380, justify="left").pack(anchor="w")
            tk.Label(text, text=pretty(task["date"]), font=small_font, bg=CARD,
                     fg="#9a8a95", anchor="w").pack(anchor="w")
            btns = tk.Frame(row, bg=CARD)
            btns.pack(side="right", padx=8)
            tk.Button(btns, text="Done ✓", font=small_font, fg=INK,
                      highlightbackground=CARD,
                      command=lambda t=task: mark_done(t)).pack(side="left", padx=2)
            tk.Button(btns, text="→ Today", font=small_font, fg=INK,
                      highlightbackground=CARD,
                      command=lambda t=task: move_today(t)).pack(side="left", padx=2)

    if overdue:
        build_rows()
    else:
        tk.Label(list_frame, text="Nothing overdue — you're amazing 💖",
                 font=body_font, bg=BG, fg=INK, pady=10).pack()

    footer = tk.Frame(root, bg=BG, pady=14)
    footer.pack()

    def snooze():
        storage.set_state(snooze_until=(datetime.now() + timedelta(minutes=SNOOZE_MINUTES)).isoformat())
        root.destroy()

    def open_planner():
        app = next((a for a in ("/Applications/Vincent Planner.app", os.path.expanduser("~/Applications/Vincent Planner.app"))
                    if os.path.isdir(a)), None)
        if app:
            subprocess.Popen(["open", app])
        else:
            webbrowser.open(PLANNER_URL)
        root.destroy()

    tk.Button(footer, text=f"Snooze {SNOOZE_MINUTES} min 😴", font=small_font,
              highlightbackground=BG, command=snooze).pack(side="left", padx=6)
    tk.Button(footer, text="Open planner 🌸", font=small_font,
              highlightbackground=BG, command=open_planner).pack(side="left", padx=6)

    # center on screen
    root.update_idletasks()
    w = max(root.winfo_width(), 520)
    h = root.winfo_height()
    x = (root.winfo_screenwidth() - w) // 2
    y = (root.winfo_screenheight() - h) // 3
    root.geometry(f"{w}x{h}+{x}+{y}")

    root.lift()
    root.focus_force()
    root.after(100, bring_to_front)
    root.after(200, ding)
    # keep nudging to the front for a few seconds in case another app grabs focus
    for ms in (800, 2000, 4000):
        root.after(ms, lambda: (root.lift(), root.attributes("-topmost", True)))

    root.mainloop()


if __name__ == "__main__":
    main()
