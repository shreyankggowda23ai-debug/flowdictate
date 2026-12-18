# FlowDictate

**Hold Ctrl. Speak. Release. Clean text lands exactly where your cursor is.**

A Wispr-Flow-style dictation app for Windows that runs **fully locally** —
your voice never leaves your PC. Open source, MIT, built on
[faster-whisper](https://github.com/SYSTRAN/faster-whisper).

## Install

```powershell
pip install -r requirements.txt
python flowdictate.py
```

The multilingual `base` speech model (~140 MB) downloads once in the
background at launch (preloaded, so your first dictation is already fast);
after that it's offline forever. Trade-off knobs: `FLOWDICTATE_MODEL=small`
for slower/sharper, `tiny` for fastest/rougher. A bottom-center waveform
pill animates while you speak, shows a live text preview as you talk, and
auto-hides when idle.

Optional single-file exe:

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --name FlowDictate flowdictate.py
```

## Use

| Action | Result |
|---|---|
| **Hold Ctrl** | Start listening (red dot pill, bottom-right) |
| **Release Ctrl** | Transcribe + paste clean text at cursor |
| **Double-tap Ctrl** | Hands-free toggle — tap Ctrl again to stop & write |
| **Ctrl + any key** | Treated as a shortcut chord (Ctrl+C etc.) — dictation cancels, nothing pasted |

Spoken formatting it understands: `comma`, `period` / `full stop`,
`question mark`, `exclamation mark`, `new line`, `new paragraph`.
Filler sounds (`um`, `uh`) are stripped, sentences are capitalized, and
your previous clipboard content is restored after the paste.

**Privacy:** audio is processed on-device by Whisper. The only network
traffic ever is the one-time model download (Hugging Face) and pip.
Ctrl+<key> chords are never recorded (that press cancels dictation).

## Troubleshooting

- **Nothing happens on Ctrl:** Windows Settings → Privacy & security →
  Microphone → let desktop apps use the microphone. Also check FlowDictate
  is running — the waveform pill pops up bottom-center the moment you hold
  Ctrl (it stays hidden while idle).
- **Antivirus flags keyboard hooks:** global hotkeys require a low-level
  keyboard hook (that's how every dictation app does Ctrl). The source is
  here — read it, build it yourself, or add an exclusion for just this app.
- **Wrong words:** upgrade the model (`FLOWDICTATE_MODEL=small`), add
  your name/jargon to `FLOWDICTATE_HOTWORDS`, and speak a touch closer to
  the mic.
- **Too slow on an old CPU:** local Whisper has a speed ceiling — drop to
  `FLOWDICTATE_MODEL=tiny` (fastest, roughest) or keep `base` and lean on
  the live preview (words appear while you talk; release pastes instantly
  from the preview when it covers the audio).

## Development

```powershell
python -m unittest discover -s tests   # cleanup unit tests
python tests/smoke_whisper.py test.wav # end-to-end whisper test
```

## License

MIT — see `LICENSE`. Built in public, like everything we ship.
