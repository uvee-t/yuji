"""Narrow deterministic guards for conversational cart actions and explicit product constraints."""
import re
from yuji.voice_io import digits


def pin_attempt(text):
    """Distinguish an invalid spoken PIN from a place name. Never invent digits."""
    t=text.strip(' .!?')
    m=re.match(r'^(?:my\s+)?(?:pin(?:\s*code)?|postal\s+code)(?:\s+is)?\s*[: -]*\s*(.*)$',t,re.I)
    if m: return True,digits(m[1])
    d=digits(t)
    return bool(d),d
