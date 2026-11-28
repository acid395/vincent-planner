"""Always-on voice listener for the Mac app (Apple's on-device speech recognition).

Why not the browser's SpeechRecognition? WebKit opens the mic in "voice
processing" mode, and macOS turns other audio down while that mode is on. It
also restarts after every sentence, so Spotify kept dipping and coming back.
Here one plain AVAudioEngine stream stays open (no voice processing, so no
ducking), and only the recognition task is restarted between sentences.

Events go to the page through `emit(dict)`:
  {"type": "partial",   "text": …}      live text while you speak
  {"type": "utterance", "text": …}      one finished sentence
  {"type": "state",     "running": bool, "lang": …}
  {"type": "error",     "error": "denied" | message}
"""
import re
import threading
import time

TRIGGER = re.compile(r"(?<![a-z])(spotify|planner|pikachu|chinese|mandarin|english)(?![a-z])|皮卡丘|皮卡|中文|英文|英语", re.I)
SILENCE = 0.9        # seconds without new words = end of sentence
GAP = 0.7            # a pause this long after the wake word ends the command (music may keep "talking")
TRIGGER_CAP = 6.0    # never wait longer than this after a wake word
IDLE_CAP = 12.0      # chatter / lyrics without a wake word: drop it and start fresh


class NativeVoice:
    def __init__(self, emit):
        self.emit = emit
        self.lang = "en-US"
        self.running = False
        self.lock = threading.RLock()
        self.engine = self.request = self.task = self.recognizer = None
        self.gen = 0
        self._reset_text()
        self._loop = None

    # ---------- public ----------
    def start(self, lang=None):
        if lang:
            self.lang = lang
        with self.lock:
            if self.running:
                self._new_task()
                return True
        if not self._authorize():
            self.emit({"type": "error", "error": "denied"})
            return False
        try:
            self._start_engine()
        except Exception as e:
            self.emit({"type": "error", "error": f"mic: {e}"})
            return False
        with self.lock:
            self.running = True
            self._new_task()
        if not self._loop or not self._loop.is_alive():
            self._loop = threading.Thread(target=self._watch, daemon=True)
            self._loop.start()
        self.emit({"type": "state", "running": True, "lang": self.lang})
        return True

    def stop(self):
        with self.lock:
            self.running = False
            self.gen += 1
            try:
                if self.task:
                    self.task.cancel()
                if self.engine:
                    self.engine.inputNode().removeTapOnBus_(0)
                    self.engine.stop()
            except Exception:
                pass
            self.engine = self.request = self.task = None
            self._reset_text()
        self.emit({"type": "state", "running": False, "lang": self.lang})

    def set_lang(self, lang):
        self.lang = lang
        with self.lock:
            if self.running:
                self.recognizer = None
                self._new_task()
        self.emit({"type": "state", "running": self.running, "lang": self.lang})

    # ---------- setup ----------
    def _authorize(self):
        import AVFoundation
        import Speech
        ok = {"speech": None, "mic": None}
        done = threading.Event()

        status = Speech.SFSpeechRecognizer.authorizationStatus()
        if status == 3:                                   # authorized
            ok["speech"] = True
        elif status in (1, 2):                            # denied / restricted
            return False
        else:
            def got_speech(st):
                ok["speech"] = (st == 3)
                done.set()
            Speech.SFSpeechRecognizer.requestAuthorization_(got_speech)
            done.wait(120)
            if not ok["speech"]:
                return False

        mic = AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(AVFoundation.AVMediaTypeAudio)
        if mic == 3:
            return True
        if mic in (1, 2):
            return False
        done.clear()

        def got_mic(granted):
            ok["mic"] = bool(granted)
            done.set()
        AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AVFoundation.AVMediaTypeAudio, got_mic)
        done.wait(120)
        return bool(ok["mic"])

    def _start_engine(self):
        import AVFoundation
        engine = AVFoundation.AVAudioEngine.alloc().init()
        node = engine.inputNode()
        fmt = node.outputFormatForBus_(0)
        if not fmt or fmt.sampleRate() <= 0:
            raise RuntimeError("no microphone input")

        def tap(buffer, when):
            req = self.request
            if req is not None:
                req.appendAudioPCMBuffer_(buffer)
        node.installTapOnBus_bufferSize_format_block_(0, 2048, fmt, tap)
        engine.prepare()
        ok, err = engine.startAndReturnError_(None)
        if not ok:
            raise RuntimeError(str(err))
        self.engine = engine

    def _get_recognizer(self):
        import Speech
        from Foundation import NSLocale
        if self.recognizer is None or self._rec_lang != self.lang:
            self.recognizer = Speech.SFSpeechRecognizer.alloc().initWithLocale_(
                NSLocale.alloc().initWithLocaleIdentifier_(self.lang))
            self._rec_lang = self.lang
        return self.recognizer

    def _reset_text(self):
        self.text = ""
        self.timeline = []          # (len(text), time first seen)
        self.started = time.time()
        self.last_change = time.time()
        self.trigger_at = None
        self.trigger_pos = None

    def _new_task(self):
        """Fresh recognition task on the same open mic stream (no audio interruption)."""
        import Speech
        with self.lock:
            self.gen += 1
            gen = self.gen
            try:
                if self.task:
                    self.task.cancel()
                if self.request:
                    self.request.endAudio()
            except Exception:
                pass
            rec = self._get_recognizer()
            req = Speech.SFSpeechAudioBufferRecognitionRequest.alloc().init()
            req.setShouldReportPartialResults_(True)
            if rec.supportsOnDeviceRecognition():
                req.setRequiresOnDeviceRecognition_(True)
            try:
                req.setAddsPunctuation_(False)
            except Exception:
                pass
            self._reset_text()

            def on_result(result, error):
                if gen != self.gen:
                    return
                if result is not None:
                    text = str(result.bestTranscription().formattedString())
                    self._update(text)
                if error is not None or (result is not None and result.isFinal()):
                    # task ended by itself (time limit, error): hand over what we have and start again
                    threading.Thread(target=self._finish, args=(gen,), daemon=True).start()

            self.request = req
            self.task = rec.recognitionTaskWithRequest_resultHandler_(req, on_result)

    # ---------- sentence splitting ----------
    def _update(self, text):
        now = time.time()
        with self.lock:
            if text == self.text:
                return
            self.text = text
            self.timeline.append((len(text), now))
            self.last_change = now
            if self.trigger_at is None:
                m = TRIGGER.search(text)
                if m:
                    self.trigger_at, self.trigger_pos = now, m.start()
        self.emit({"type": "partial", "text": text})

    def _cut_at_gap(self):
        """Text up to the first pause after the wake word (music lyrics after the command are dropped)."""
        if self.trigger_at is None:
            return self.text
        prev_t, prev_len = None, 0
        for length, t in self.timeline:
            if t >= self.trigger_at and prev_t is not None and t - prev_t >= GAP and prev_len > (self.trigger_pos or 0):
                return self.text[:prev_len]
            prev_t, prev_len = t, length
        return self.text

    def _finish(self, gen=None):
        with self.lock:
            if gen is not None and gen != self.gen:
                return
            if not self.running:
                return
            text = self._cut_at_gap().strip() if self.trigger_at else self.text.strip()
            had_trigger = self.trigger_at is not None
            self._new_task()
        if text and had_trigger:
            self.emit({"type": "utterance", "text": text})
        elif text:
            self.emit({"type": "utterance", "text": text, "plain": True})   # page decides (e.g. after "Spotify…" with a pause)

    def _watch(self):
        while True:
            time.sleep(0.15)
            with self.lock:
                if not self.running:
                    if self.engine is None:
                        return
                    continue
                if not self.text:
                    continue
                now = time.time()
                quiet = now - self.last_change
                if quiet >= SILENCE:
                    pass                                         # end of sentence
                elif self.trigger_at and now - self.trigger_at >= TRIGGER_CAP:
                    pass                                         # music never stopped: cut it off
                elif self.trigger_at and self._cut_at_gap() != self.text and quiet >= 0.25:
                    pass                                         # paused after the command, lyrics continued
                elif not self.trigger_at and now - self.started >= IDLE_CAP:
                    self._new_task()                             # just chatter / lyrics: start fresh quietly
                    continue
                else:
                    continue
            self._finish()
