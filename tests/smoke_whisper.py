#!/usr/bin/env python3
"""End-to-end smoke test: transcribe a wav file with the real pipeline.

Usage: python tests/smoke_whisper.py <file.wav>
Loads the wav with the stdlib wave module (no PyAV dependency path).
Downloads the faster-whisper model on first run (cached afterwards).
"""
import sys
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def load_wav(path):
    with wave.open(path, "rb") as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise SystemExit(f"expected 16-bit PCM wav, got sampwidth={sw}")
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if sr != 16000:
        idx = (np.arange(int(len(a) * 16000 / sr)) * (sr / 16000)).astype(int)
        a = a[idx]
    return a


def main():
    if len(sys.argv) < 2:
        print("usage: python tests/smoke_whisper.py <file.wav>")
        return 2
    from flowdictate import get_model
    from cleanup import clean_text
    model = get_model()
    segments, info = model.transcribe(load_wav(sys.argv[1]), beam_size=5, vad_filter=True)
    text = clean_text(" ".join(s.text for s in segments))
    print(f"language={info.language} probability={info.language_probability:.2f}")
    print(f"TRANSCRIPT: {text}")
    ok = "dictation" in text.lower()
    print("SMOKE", "PASS" if ok else "FAIL (expected the word 'dictation')")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
