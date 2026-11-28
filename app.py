#!/usr/bin/env python3
"""Native Mac window for Vincent Planner (used by 'Vincent Planner.app').

Starts the local server if it isn't running, then opens it in a WebKit window.
"""
import os
import socket
import sys
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

import server  # noqa: E402

ICON = os.path.join(ROOT, "static", "icon.png")
STORAGE = os.path.expanduser("~/Library/Application Support/Vincent Planner/webview")


def port_open():
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", server.PORT)) == 0


def enable_microphone():
    """Let the page's 🎤 button use the mic + speech recognition.

    pywebview's WebKit view has no answer for permission requests, so WebKit
    silently denies them. Teach its delegate to say yes (macOS still asks you once).
    """
    try:
        import objc
        from Foundation import NSBundle
        from webview.platforms import cocoa

        info = NSBundle.mainBundle().infoDictionary()
        info["NSMicrophoneUsageDescription"] = "Vincent Planner listens when you tap the 🎤 to tell Spotify what to play."
        info["NSSpeechRecognitionUsageDescription"] = "Vincent Planner turns what you say into a Spotify request."

        objc.registerMetaDataForSelector(
            b"NSObject", b"webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:",
            {"arguments": {6: {"callable": {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}, 1: {"type": b"q"}}}}}})
        objc.registerMetaDataForSelector(
            b"NSObject", b"_webView:requestSpeechRecognitionPermissionForOrigin:decisionHandler:",
            {"arguments": {4: {"callable": {"retval": {"type": b"v"}, "arguments": {0: {"type": b"^v"}, 1: {"type": b"Z"}}}}}})

        base = cocoa.BrowserView.BrowserDelegate

        class PlannerDelegate(base):
            def webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_(
                    self, webview, origin, frame, kind, handler):
                handler(1)  # WKPermissionDecisionGrant (only our own local page is ever loaded)
            webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_ = objc.selector(
                webView_requestMediaCapturePermissionForOrigin_initiatedByFrame_type_decisionHandler_,
                selector=b"webView:requestMediaCapturePermissionForOrigin:initiatedByFrame:type:decisionHandler:",
                signature=b"v@:@@@q@?")

            def _webView_requestSpeechRecognitionPermissionForOrigin_decisionHandler_(self, webview, origin, handler):
                handler(True)
            _webView_requestSpeechRecognitionPermissionForOrigin_decisionHandler_ = objc.selector(
                _webView_requestSpeechRecognitionPermissionForOrigin_decisionHandler_,
                selector=b"_webView:requestSpeechRecognitionPermissionForOrigin:decisionHandler:",
                signature=b"v@:@@@?")

        cocoa.BrowserView.BrowserDelegate = PlannerDelegate
        return True
    except Exception as e:  # never stop the app from opening over this
        print("mic permission hook not installed:", e)
        return False


def serve_forever():
    """--server: just the web server, no window (started at login by launchd so the phone can always reach it).
    Runs through the app's own launcher, so it keeps the app's Spotify permission."""
    import subprocess
    # stay awake while plugged in, so the phone can reach the planner (on battery the Mac may still sleep)
    subprocess.Popen(["caffeinate", "-s", "-w", str(os.getpid())])
    server.run()


def main():
    if "--server" in sys.argv:
        while port_open():          # the planner window is serving right now: take over when it closes
            time.sleep(5)
        return serve_forever()
    import webview
    enable_microphone()

    if not port_open():
        threading.Thread(target=server.run, daemon=True).start()
        for _ in range(50):
            if port_open():
                break
            time.sleep(0.1)

    # Dock icon + menu-bar name (we're a python process pretending to be an app)
    try:
        from AppKit import NSApplication, NSImage
        from Foundation import NSBundle
        app = NSApplication.sharedApplication()
        if os.path.exists(ICON):
            app.setApplicationIconImage_(NSImage.alloc().initWithContentsOfFile_(ICON))
        info = NSBundle.mainBundle().infoDictionary()
        info["CFBundleName"] = "Vincent Planner"
    except Exception:
        pass

    api = VoiceAPI()
    win = webview.create_window(
        "Vincent Planner", f"http://127.0.0.1:{server.PORT}/?app=1",
        width=1220, height=840, min_size=(900, 620), background_color="#fff5f8", js_api=api,
    )
    api.window = win
    if "--probe-mic" in sys.argv:  # self-test: does speech recognition start without crashing?
        threading.Thread(target=_probe_mic, args=(win,), daemon=True).start()
    # private_mode=False: keep the page's saved settings (hands-free, voice language, theme…) between launches
    os.makedirs(STORAGE, exist_ok=True)
    webview.start(private_mode=False, storage_path=STORAGE)


class VoiceAPI:
    """window.pywebview.api.* for the page: Apple's on-device listener (no music ducking)."""

    def __init__(self):
        import queue
        self.window = None
        self._q = queue.Queue()
        self._voice = None
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self):                      # deliver events to the page one at a time, off the audio threads
        import json
        while True:
            ev = self._q.get()
            if ev.get("type") in ("state", "error"):
                print("voice:", ev, flush=True)
            try:
                if self.window:
                    self.window.evaluate_js(f"window.nativeVoice && window.nativeVoice({json.dumps(ev, ensure_ascii=False)})")
            except Exception:
                pass

    def _v(self):
        if self._voice is None:
            from planner.voice import NativeVoice
            self._voice = NativeVoice(self._q.put)
        return self._voice

    def voice_start(self, lang="en-US"):
        threading.Thread(target=self._v().start, args=(lang,), daemon=True).start()
        return True

    def voice_stop(self):
        self._v().stop()
        return True

    def voice_lang(self, lang):
        self._v().set_lang(lang)
        return True


def _probe_mic(win):
    time.sleep(4)
    win.evaluate_js("""window._mic='pending';try{const R=window.SpeechRecognition||window.webkitSpeechRecognition;
      const r=new R();r.onstart=()=>{window._mic='started';r.abort()};
      r.onerror=e=>{if(window._mic==='pending')window._mic='error:'+e.error};r.start()}catch(e){window._mic='throw:'+e}""")
    result = "pending"
    for _ in range(15):
        time.sleep(1)
        result = win.evaluate_js("window._mic")
        if result != "pending":
            break
    print("MIC PROBE:", result, flush=True)
    win.destroy()


if __name__ == "__main__":
    main()
