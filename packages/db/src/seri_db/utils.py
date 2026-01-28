"""
Utility functions for database layer
"""

import re
from functools import cache

# Pre-compile regex patterns
_ANSI_PATTERN = re.compile(r'\x1b\[[0-9;]*m')
_WHITESPACE_PATTERN = re.compile(r'\s+')
_HIGH_SCORE = 80
_MID_SCORE = 50
TRUST_COLOR_HEX = {
    "high": "#10b981",
    "medium": "#f59e0b",
    "low": "#ef4444"
}

@cache
def sanitize_terminal(text: str) -> str:
    """Remove ANSI codes and clean text."""
    if not text:
        return ""
    text = _ANSI_PATTERN.sub('', text)
    text = _WHITESPACE_PATTERN.sub(' ', text)
    return text.strip()

@cache
def trust_emoji(score: int) -> str:
    if score >= _HIGH_SCORE:
        return "🟢"
    elif score >= _MID_SCORE:
        return "🟡"
    return "🔴"

@cache
def trust_color(score: int) -> str:
    if score >= _HIGH_SCORE:
        return "green"
    elif score >= _MID_SCORE:
        return "yellow"
    return "red"


def get_trust_level(score: int) -> str:
    return "high" if score >= _HIGH_SCORE else "medium" if score >= _MID_SCORE else "low"
