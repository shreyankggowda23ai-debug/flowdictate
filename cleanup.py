"""Text cleanup for dictated speech: fillers out, punctuation in, sentences tidy."""
import re

_FILLER_RE = re.compile(r"\b(um+|uh+|erm|hmm|uhh+)\b[,.]?\s*", re.I)

_SPOKEN_PUNCT = [
    (r"\bnew paragraph\b", "\x00PARA\x00"),
    (r"\bnew line\b", "\x00LINE\x00"),
    (r"\bfull stop\b", "."),
    (r"\bquestion mark\b", "?"),
    (r"\bexclamation (?:mark|point)\b", "!"),
    (r"\bcomma\b", ","),
    (r"\bperiod\b", "."),
]


def _capitalize(text):
    def repl(m):
        return m.group(1) + m.group(2).upper()
    text = re.sub(r"(^|[.!?]\s+)([a-z])", repl, text)
    return text


def clean_text(text: str) -> str:
    """Turn raw Whisper output into clean, paste-ready text."""
    if not text:
        return ""
    t = text.strip()
    for pat, rep in _SPOKEN_PUNCT:
        t = re.sub(pat, rep, t, flags=re.I)
    t = _FILLER_RE.sub("", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\s+([,.!?])", r"\1", t)
    t = _capitalize(t)
    t = t.replace("\x00PARA\x00", "\n\n").replace("\x00LINE\x00", "\n")
    t = re.sub(r"[ \t]+\n", "\n", t)
    t = re.sub(r"\n[ \t]+", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    t = t.strip()
    if t and t[-1].isalnum():
        t += "."
    return t
