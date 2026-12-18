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

MODEL_NAME = os.environ.get("FLOWDICTATE_MODEL", "small")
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


def transcribe_audio(samples):
    """samples: 1-D float32 numpy array at 16 kHz. Returns cleaned text."""
    if samples is None or len(samples) == 0:
        return ""
    model = get_model()
    kwargs = dict(beam_size=3, vad_filter=False, condition_on_previous_text=False)
    if HOTWORDS:
        kwargs["initial_prompt"] = HOTWORDS
    segments, _info = model.transcribe(samples, **kwargs)
    raw = " ".join(seg.text for seg in segments)
    return clean_text(raw)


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


class Overlay:
    """Bottom-center glass pill with a live mic waveform (tkinter canvas).
    Auto-hides when idle; fades in on recording, bars jump with your voice."""

    def __init__(self):
        import tkinter as tk
        self.root = tk.Tk()
        self.root.title("FlowDictate")
        self.root.attributes("-topmost", True)
        self.root.resizable(False, False)
        try:
            self.root.overrideredirect(True)
            self.root.wm_attributes("-toolwindow", True)
        except Exception:
            pass
        bg = "#0b1220"
        self.root.configure(bg=bg)
        w, h = 340, 92
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 36}")
        self._cw, self._ch = 316, 40
        self.canvas = tk.Canvas(self.root, width=self._cw, height=self._ch, bg=bg, highlightthickness=0)
        self.canvas.pack(pady=(10, 0))
        self.label = tk.Label(self.root, text="", fg="#e2e8f0", bg=bg, font=("Segoe UI", 11, "bold"))
        self.label.pack(pady=(2, 6))
        self._bars = []
        self._heights = [3.0] * 24
        for i in range(24):
            t = i / 23
            r = int(56 + (167 - 56) * t)
            g = int(189 + (139 - 189) * t)
            b = int(248 + (250 - 248) * t)
            x = 6 + i * 13
            bar = self.canvas.create_rectangle(x, self._ch // 2 - 2, x + 6, self._ch // 2 + 2,
                                               fill=f"#{r:02x}{g:02x}{b:02x}", outline="")
            self._bars.append(bar)
        self.level_source = lambda: []
        self._queue = []
        self._alpha = 0.0
        self._alpha_target = 0.0
        self._visible = False
        self.root.withdraw()
        self.root.after(50, self._poll)

    def show(self):
        if not self._visible:
            self._visible = True
            self.root.deiconify()
            self.root.lift()
        self._alpha_target = 0.96

    def hide(self):
        self._alpha_target = 0.0

    def _poll(self):
        while self._queue:
            text, color = self._queue.pop(0)
            self.label.config(text=text, fg=color)
            self.show()
        if self._alpha != self._alpha_target:
            step = 0.12 if self._alpha_target > self._alpha else -0.12
            self._alpha = min(0.96, max(0.0, self._alpha + step))
            try:
                self.root.attributes("-alpha", self._alpha)
            except Exception:
                pass
            if self._alpha <= 0.0 and self._visible:
                self._visible = False
                self.root.withdraw()
        if self._visible:
            levels = list(self.level_source())
            for i, bar in enumerate(self._bars):
                lvl = levels[-24 + i] if len(levels) >= 24 else (levels[i] if i < len(levels) else 0.0)
                target = 3.0 + min(1.0, lvl) * (self._ch - 8)
                cur = self._heights[i]
                self._heights[i] = cur + (target - cur) * 0.45
                hh = self._heights[i] / 2
                x0 = 6 + i * 13
                self.canvas.coords(bar, x0, self._ch / 2 - hh, x0 + 6, self._ch / 2 + hh)
        self.root.after(50, self._poll)

    def set_status(self, text, color="#7dd3fc"):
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

    # -- recording flow -------------------------------------------------
    def start_recording(self):
        try:
            self.recorder.start()
        except Exception as e:
            self.overlay.set_status(f"Mic error: {e}", "#f87171")
            print("mic error:", e)
            return
        self.recording = True
        self.overlay.set_status("Listening… release Ctrl to write", "#f87171")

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
        self.overlay.root.after(900, self.overlay.hide)

    def _transcribe_and_paste(self, samples):
        try:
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
        self.overlay.root.after(1100, self.overlay.hide)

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
