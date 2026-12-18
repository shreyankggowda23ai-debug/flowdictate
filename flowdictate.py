#!/usr/bin/env python3
"""FlowDictate: hold Ctrl, speak, release - clean text appears at your cursor.

Local-first dictation for Windows:
- Global Ctrl hotkey (hold to talk, release to write; double-tap Ctrl = hands-free toggle)
- faster-whisper transcribes on-device (no audio ever leaves the PC)
- Light cleanup (fillers removed, spoken punctuation like "comma" / "new line")
- Result pasted into whatever app has focus (clipboard saved & restored)

Install:  pip install -r requirements.txt
Run:      python flowdictate.py
"""
import os
import sys
import threading
import time

try:
    import numpy as np
    import pyperclip
    import sounddevice as sd
    from pynput import keyboard
except ImportError as e:
    print(f"Missing dependency ({e}).\nInstall with:  pip install -r requirements.txt")
    sys.exit(1)

from cleanup import clean_text

MODEL_NAME = os.environ.get("FLOWDICTATE_MODEL", "base")
HOTWORDS = os.environ.get(
    "FLOWDICTATE_HOTWORDS",
    "FlowDictate, GitHub, SkillSentry, Roblox, WhatsApp, Bengaluru",
)
SAMPLE_RATE = 16000
DOUBLE_TAP_WINDOW = 0.35  # seconds

_model = None
_model_lock = threading.Lock()


def get_model():
    global _model
    with _model_lock:
        if _model is None:
            from faster_whisper import WhisperModel
            _model = WhisperModel(MODEL_NAME, device="cpu", compute_type="int8")
    return _model


def transcribe_audio(samples, raw_only=False):
    """samples: 1-D float32 numpy array at 16 kHz. Returns cleaned text
    (or the raw transcript when raw_only=True, for live previews)."""
    if samples is None or len(samples) == 0:
        return ""
    model = get_model()
    beam = int(os.environ.get("FLOWDICTATE_BEAM", "1"))
    kwargs = dict(beam_size=beam, vad_filter=True, temperature=0, condition_on_previous_text=False)
    if HOTWORDS:
        kwargs["initial_prompt"] = HOTWORDS
    segments, _info = model.transcribe(samples, **kwargs)
    raw = " ".join(seg.text for seg in segments)
    return raw if raw_only else clean_text(raw)


class Recorder:
    def __init__(self):
        self.stream = None
        self.frames = []
        self.levels = []  # rolling mic levels for the waveform UI

    def _cb(self, indata, frames, t, status):
        if status:
            print("mic:", status)
        self.frames.append(indata.copy())
        level = float(np.sqrt(np.mean(indata ** 2))) if indata.size else 0.0
        self.levels.append(min(1.0, level * 5.0))
        if len(self.levels) > 24:
            del self.levels[:-24]

    def start(self):
        self.frames = []
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._cb
        )
        self.stream.start()

    def stop(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            finally:
                self.stream = None
        if not self.frames:
            return None
        return np.concatenate(self.frames, axis=0).flatten()

    def snapshot(self):
        if not self.frames:
            return None
        return np.concatenate(list(self.frames), axis=0).flatten()


def _rrect_pts(x0, y0, x1, y1, r):
    return [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
            x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]


class Overlay:
    """Matrix capsule pill: transparent window, glow edge, falling code
    rain, rounded waveform bars. Fades smoothly, auto-hides when idle.
    All Tk calls happen on the main thread via a queue (worker-thread safe)."""

    def __init__(self):
        import random
        import tkinter as tk
        self._random = random
        self.root = tk.Tk()
        self.root.title("FlowDictate")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        try:
            self.root.overrideredirect(True)
            self.root.wm_attributes("-toolwindow", True)
        except Exception:
            pass
        key = "#ff00ff"  # transparency color-key: canvas corners become see-through
        self.root.configure(bg=key)
        try:
            self.root.attributes("-transparentcolor", key)
        except Exception:
            pass
        w, h = 260, 64
        self._w, self._h = w, h
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 28}")
        self.canvas = tk.Canvas(self.root, width=w, height=h, bg=key, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        # soft glow shell + main capsule + top highlight
        self._shell = self.canvas.create_polygon(
            _rrect_pts(1, 1, w - 1, h - 1, 30), fill="#020a04", outline="#00ff41", width=1, smooth=True)
        self.canvas.create_polygon(
            _rrect_pts(4, 4, w - 4, h - 4, 27), fill="", outline="#003b12", width=2, smooth=True)
        self.canvas.create_line(34, 5, w - 34, 5, fill="#14532d", width=1)
        # falling code rain (dimmer, slower, fewer columns - subtle)
        self._glyphs = "01<>{}[]#$%&*+=;:AXKSMNT"
        self._rain = []
        for col in range(11):
            x = 16 + col * 22
            y = random.randint(-40, 60)
            tail = self.canvas.create_text(x, y - 14, text=random.choice(self._glyphs),
                                           fill="#003613", font=("Consolas", 10))
            head = self.canvas.create_text(x, y, text=random.choice(self._glyphs),
                                           fill="#00c853", font=("Consolas", 10, "bold"))
            self._rain.append([x, y, random.uniform(2, 5), head, tail])
        # rounded waveform bars
        self._bars = []
        self._heights = [3.0] * 18
        self._bar_cy = 22
        for i in range(18):
            x = 28 + i * 12
            bar = self.canvas.create_polygon(
                _rrect_pts(x, self._bar_cy - 2, x + 5, self._bar_cy + 2, 2),
                fill="#00ff41", outline="", smooth=True)
            self._bars.append(bar)
        self._status = self.canvas.create_text(w // 2, 54, text="", fill="#00ff41",
                                               font=("Consolas", 10, "bold"))
        self.level_source = lambda: []
        self._queue = []
        self._alpha = 0.0
        self._alpha_target = 0.0
        self._visible = False
        self._recording = False
        self._pulse_t = 0
        self.root.withdraw()
        self.root.after(33, self._poll)

    def show(self):
        if not self._visible:
            self._visible = True
            self.root.deiconify()
            self.root.lift()
        self._alpha_target = 0.97

    def hide(self):
        self._alpha_target = 0.0

    def request_hide(self, delay_ms=0):
        """Thread-safe: queue a deferred hide (processed on the Tk thread)."""
        self._queue.append(("__hide__", str(int(delay_ms))))

    def _poll(self):
        while self._queue:
            text, color = self._queue.pop(0)
            if text == "__hide__":
                delay = int(color or 0)
                if delay > 0:
                    self.root.after(delay, self.hide)
                else:
                    self.hide()
                continue
            low = text.lower()
            self._recording = "listen" in low or text.startswith("…")
            if "error" in low or "fail" in low or "mic" in low:
                color = "#ff5470"
            elif "transcrib" in low:
                color = "#a3e635"
            elif "written" in low:
                color = "#baffd0"
            elif "listen" in low:
                color = "#00ff41"
            self.canvas.itemconfig(self._status, text=text, fill=color)
            self.show()
        if self._alpha != self._alpha_target:
            step = 0.07 if self._alpha_target > self._alpha else -0.07
            self._alpha = min(0.97, max(0.0, self._alpha + step))
            try:
                self.root.attributes("-alpha", self._alpha)
            except Exception:
                pass
            if self._alpha <= 0.0 and self._visible:
                self._visible = False
                self.root.withdraw()
        if self._visible:
            # recording border pulse (gentle, every ~0.5s)
            self._pulse_t += 1
            if self._recording and self._pulse_t % 15 == 0:
                cur = self.canvas.itemcget(self._shell, "outline")
                self.canvas.itemconfig(self._shell, outline="#4ade80" if cur == "#00ff41" else "#00ff41")
            elif not self._recording:
                self.canvas.itemconfig(self._shell, outline="#00ff41")
            # matrix rain
            for drop in self._rain:
                drop[1] += drop[2]
                if drop[1] > self._h + 12:
                    drop[1] = self._random.randint(-30, 0)
                x, y = drop[0], drop[1]
                self.canvas.coords(drop[3], x, y)
                self.canvas.coords(drop[4], x, y - 14)
                if self._random.random() < 0.08:
                    self.canvas.itemconfig(drop[3], text=self._random.choice(self._glyphs))
                    self.canvas.itemconfig(drop[4], text=self._random.choice(self._glyphs))
            # waveform bars (brightness follows voice level)
            levels = list(self.level_source())
            for i, bar in enumerate(self._bars):
                nb = len(self._bars)
                lvl = levels[-nb + i] if len(levels) >= nb else (levels[i] if i < len(levels) else 0.0)
                lvl = min(1.0, lvl)
                target = 3.0 + lvl * 24
                cur = self._heights[i]
                self._heights[i] = cur + (target - cur) * 0.35
                hh = self._heights[i] / 2
                x0 = 28 + i * 12
                self.canvas.coords(bar, *_rrect_pts(x0, self._bar_cy - hh, x0 + 5, self._bar_cy + hh, 2))
                gval = int(59 + (255 - 59) * lvl)
                self.canvas.itemconfig(bar, fill=f"#00{gval:02x}41")
        self.root.after(33, self._poll)

    def set_status(self, text, color="#00ff41"):
        self._queue.append((text, color))

    def run(self):
        self.root.mainloop()


class DictationApp:
    def __init__(self):
        self.recorder = Recorder()
        self.overlay = Overlay()
        self.overlay.level_source = lambda: list(self.recorder.levels)
        threading.Thread(target=get_model, daemon=True).start()  # preload: first dictation is instant
        self.ctrl_down = False
        self.chord_used = False
        self.recording = False
        self.toggle_mode = False
        self.stop_on_release = False
        self.last_release = 0.0
        self._paste_ctl = keyboard.Controller()
        self._transcribe_lock = threading.Lock()
        self._last_partial = (0, "")

    # -- recording flow -------------------------------------------------
    def start_recording(self):
        try:
            self.recorder.start()
        except Exception as e:
            self.overlay.set_status(f"Mic error: {e}", "#f87171")
            print("mic error:", e)
            return
        self.recording = True
        self._last_partial = (0, "")
        self.overlay.set_status("Listening… release Ctrl to write", "#f87171")
        threading.Thread(target=self._preview_loop, daemon=True).start()

    def _preview_loop(self):
        """Transcribe accumulated audio every ~1.4s while speaking so words
        appear live and the final paste can reuse the last partial result."""
        while self.recording:
            time.sleep(1.4)
            if not self.recording:
                break
            snap = self.recorder.snapshot()
            if snap is None or len(snap) < SAMPLE_RATE:
                continue
            try:
                with self._transcribe_lock:
                    if not self.recording:
                        break
                    raw = transcribe_audio(snap, raw_only=True)
            except Exception:
                continue
            if raw:
                self._last_partial = (len(snap), raw)
                self.overlay.set_status("… " + raw.strip()[-30:], "#00ff41")

    def stop_and_paste(self):
        self.recording = False
        self.toggle_mode = False
        samples = self.recorder.stop()
        if samples is None or len(samples) < SAMPLE_RATE // 4:
            self.overlay.set_status("Hold Ctrl and speak", "#7dd3fc")
            return
        self.overlay.set_status("Transcribing…", "#fbbf24")
        threading.Thread(target=self._transcribe_and_paste, args=(samples,), daemon=True).start()

    def cancel(self):
        self.recorder.stop()
        self.recording = False
        self.toggle_mode = False
        self.overlay.set_status("Cancelled", "#94a3b8")
        self.overlay.request_hide(900)

    def _transcribe_and_paste(self, samples):
        try:
            with self._transcribe_lock:
                count, raw = self._last_partial
                if raw and count >= int(len(samples) * 0.9):
                    text = clean_text(raw)  # reuse live preview - near-instant paste
                else:
                    text = transcribe_audio(samples)
        except Exception as e:
            print("transcribe error:", e)
            self.overlay.set_status("Transcription failed (see console)", "#f87171")
            return
        if len(text.strip()) < 2:
            self.overlay.set_status("Didn't catch that — Hold Ctrl and speak", "#94a3b8")
            return
        self._paste(text)
        self.overlay.set_status("✓ Written", "#34d399")
        self.overlay.request_hide(1100)

    def _paste(self, text):
        prev = ""
        try:
            prev = pyperclip.paste() or ""
        except Exception:
            pass
        pyperclip.copy(text)
        time.sleep(0.05)
        with self._paste_ctl.pressed(keyboard.Key.ctrl):
            self._paste_ctl.press("v")
            self._paste_ctl.release("v")
        time.sleep(0.08)
        if prev and prev != text and len(prev) < 100000:
            try:
                pyperclip.copy(prev)
            except Exception:
                pass

    # -- hotkey handling --------------------------------------------------
    def on_press(self, key):
        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r):
            if not self.ctrl_down:
                self.ctrl_down = True
                self.chord_used = False
                self.stop_on_release = False
                now = time.time()
                if self.recording and self.toggle_mode:
                    self.stop_on_release = True  # this tap ends the toggle session
                elif now - self.last_release < DOUBLE_TAP_WINDOW:
                    self.toggle_mode = True  # double-tap: hands-free until next tap
                if not self.recording:
                    self.start_recording()
        elif self.ctrl_down and self.recording and not self.toggle_mode:
            # Ctrl+<key> is a shortcut chord (Ctrl+C etc.), not dictation
            self.chord_used = True

    def on_release(self, key):
        if key in (keyboard.Key.ctrl_l, keyboard.Key.ctrl_r) and self.ctrl_down:
            self.ctrl_down = False
            self.last_release = time.time()
            if self.toggle_mode:
                if self.stop_on_release:
                    if self.chord_used:
                        self.cancel()
                    else:
                        self.stop_and_paste()
                return  # otherwise stay recording until the next Ctrl tap
            if not self.recording:
                return
            if self.chord_used:
                # toggle-off tap also lands here after a chord; treat as cancel
                self.cancel()
            else:
                self.stop_and_paste()

    def run(self):
        listener = keyboard.Listener(on_press=self.on_press, on_release=self.on_release)
        listener.start()
        print("FlowDictate running. Hold Ctrl and speak; release to write.")
        print("Double-tap Ctrl for hands-free toggle. Ctrl+<key> cancels dictation.")
        try:
            self.overlay.run()
        finally:
            listener.stop()


def main():
    app = DictationApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
