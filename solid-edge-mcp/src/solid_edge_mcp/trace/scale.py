"""Drawing scale strings -> real length per paper length."""
from __future__ import annotations

import re
from fractions import Fraction

from . import TraceError

_RATIO = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)\s*$")
_NOT_TO_SCALE = re.compile(r"(?i)^\s*(n\.?\s*t\.?\s*s\.?|not to scale)\s*$")


def _length_in(text: str) -> Fraction:
    """A paper / real length like 3/4", 1 1/2", 1-1/2", 6", 1'-0", 1', 0.75" -> inches."""
    t = text.strip().replace("’", "'").replace("”", '"').replace("''", '"')
    feet = Fraction(0)
    m = re.match(r"^(\d+(?:\.\d+)?)\s*'", t)
    if m:
        feet = Fraction(m.group(1))
        t = t[m.end():].strip().lstrip("-").strip()
    t = t.rstrip('"').strip()
    inches = Fraction(0)
    if t:
        m = re.match(r"^(?:(\d+(?:\.\d+)?)(?:\s+|\s*-\s*))?(\d+)\s*/\s*(\d+)$", t)
        if m:
            whole = Fraction(m.group(1)) if m.group(1) else Fraction(0)
            inches = whole + Fraction(int(m.group(2)), int(m.group(3)))
        elif re.match(r"^\d+(?:\.\d+)?$", t):
            inches = Fraction(t)
        else:
            raise TraceError(f"Can't read the length {text!r} in the scale.")
    return feet * 12 + inches


def parse_scale(text: str) -> float:
    """Real length per paper length: "1:16" -> 16, '3/4"=1\'-0"' -> 16, '1 1/2"=1\'-0"' -> 8."""
    if not isinstance(text, str) or not text.strip():
        raise TraceError("scale must be text such as \"1:16\" or \"3/4\\\"=1'-0\\\"\".")
    if _NOT_TO_SCALE.match(text):
        raise TraceError("The drawing is not to scale: pass width / height (the drawn overall dimensions) instead.")
    m = _RATIO.match(text)
    if m:
        paper, real = float(m.group(1)), float(m.group(2))
    elif text.count("=") == 1:
        left, right = text.split("=")
        paper, real = float(_length_in(left)), float(_length_in(right))
    else:
        raise TraceError(f"Can't read the scale {text!r}: use \"1:16\" or \"3/4\\\"=1'-0\\\"\".")
    if paper <= 0 or real <= 0:
        raise TraceError(f"The scale {text!r} has a zero length.")
    return real / paper
