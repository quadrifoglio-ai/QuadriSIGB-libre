"""
SIP2 Protocol — NISO Z39.70 / 3M Standard
Parsing, building, checksum.
"""
from __future__ import annotations
from datetime import datetime, date
from typing import Optional


SIP2_DATE_FMT = "%Y%m%d    %H%M%S"   # 18 chars, 4 spaces for TZ offset


def sip_date(dt: Optional[datetime] = None) -> str:
    return (dt or datetime.now()).strftime(SIP2_DATE_FMT)


def sip_due_date(d: Optional[date]) -> str:
    if d is None:
        return " " * 18
    return datetime(d.year, d.month, d.day).strftime(SIP2_DATE_FMT)


def checksum(s: str) -> str:
    """SIP2 two's complement checksum — 4 uppercase hex chars."""
    return format((-sum(ord(c) for c in s)) & 0xFFFF, "04X")


def add_seq_ck(msg: str, seq: int) -> str:
    """Append AY<seq>AZ<checksum>\r to message."""
    msg += f"AY{seq}AZ"
    msg += checksum(msg)
    return msg + "\r"


def var(**kv) -> str:
    """Build variable-length field block."""
    out = ""
    for tag, val in kv.items():
        if val is not None:
            out += f"{tag}{val}|"
    return out


# Fixed-field lengths by command code (chars after the 2-char command code)
_FIXED_LEN = {
    "99": 8,   "93": 2,   "23": 21,  "63": 31,
    "11": 38,  "09": 37,  "29": 38,  "65": 18,
    "15": 19,  "35": 18,  "37": 25,  "01": 19,
    "19": 18,  "25": 18,  "17": 18,  "97": 0,
}


def parse_message(raw: str) -> dict:
    """Parse a SIP2 message line into structured dict."""
    raw = raw.rstrip("\r\n")
    if len(raw) < 2:
        return {"code": "??", "raw": raw, "fixed": "", "fields": {}, "seq": 0}

    code = raw[:2]
    fixed_len = _FIXED_LEN.get(code, 0)
    fixed = raw[2:2 + fixed_len]

    # Everything after the fixed section is variable fields (| separated)
    # The first var field has no leading |, subsequent ones do
    remainder = raw[2 + fixed_len:]
    parts = remainder.split("|")

    fields: dict[str, str] = {}
    seq = 0
    for part in parts:
        if len(part) < 2:
            continue
        tag, val = part[:2], part[2:]
        if tag == "AY":
            try:
                seq = int(val[0])
            except (ValueError, IndexError):
                seq = 0
        elif tag == "AZ":
            pass   # checksum — ignore
        else:
            fields[tag] = val

    return {"code": code, "raw": raw, "fixed": fixed, "fields": fields, "seq": seq}


# ── Shortcuts ─────────────────────────────────────────────────────────────────

def fv(p: dict, tag: str, default: str = "") -> str:
    """Get variable field value."""
    return p["fields"].get(tag, default)


def ff(p: dict, start: int, length: int) -> str:
    """Slice fixed section (0-indexed after command code)."""
    s = p["fixed"]
    return s[start: start + length] if len(s) >= start + length else ""


# ── Constants ─────────────────────────────────────────────────────────────────

LANGUAGE_FRENCH = "002"
CURRENCY_EUR    = "EUR"

# Circulation status → SIP2 code
STATUT_TO_CIRC = {
    "disponible":    "02",   # Available
    "pretee":        "03",   # Charged
    "reservee":      "08",   # Waiting in library
    "perdue":        "11",   # Lost
    "desincorporee": "12",   # Missing
    "en_traitement": "05",   # In process
}

# All 16 SIP2 messages supported
SUPPORTED_MESSAGES = "YYYYYYYYYYYYYYYY"
