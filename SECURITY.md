# Security & privacy

FlowDictate is a dictation tool, so its trust surface is explicit:

- **Audio stays on your machine.** Speech is transcribed locally by
  faster-whisper. The only network traffic is the one-time model download
  from Hugging Face and pip installs you run yourself. No telemetry,
  no accounts, no cloud fallback.
- **Keyboard hook scope.** The global Ctrl listener only watches for
  Ctrl press/release (to start/stop dictation) and cancels if you use
  Ctrl with another key. It does not log keystrokes. Key combinations
  typed while dictating are not recorded as text either — the chord
  cancels the recording.
- **Clipboard.** Around each paste, your previous clipboard contents are
  read into memory and restored afterwards. If you copied something
  sensitive right before dictating, it briefly transits process memory —
  copy it again afterwards if that matters to you.
- **Dependencies** are listed in `requirements.txt`; install with
  `pip install -r requirements.txt` in a virtual environment if you prefer.
  Run [SkillSentry](https://github.com/shreyankggowda23ai-debug/skillsentry)
  on this repo if you want a second opinion — it grades A.
- **Antivirus heuristics** may flag global keyboard hooks (pynput) because
  that mechanism resembles keyloggers. The source is here to audit; build
  the executable yourself (see README) if you prefer not to trust binaries.

Report vulnerabilities via a GitHub issue (no secrets in public issues).
