"""The details a line rests on (dates, amounts, counts, form and statute numbers), and whether a page still has them.

Anchors only ever send work to Claude: a missing one means "look again", never "fine"."""
from __future__ import annotations

import re

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")
_ABBR = {m[:3]: m for m in MONTHS} | {"sept": "september"}
_MONTH = "|".join(MONTHS)

DATE = re.compile(rf"\b(?:{_MONTH}) \d{{1,2}}(?: \d{{4}})?\b|\b\d{{4}}-\d{{2}}-\d{{2}}\b")
MONEY = re.compile(r"\$\d+(?:\.\d+)?")
_NUM = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|thirty)"
COUNT = re.compile(rf"\b{_NUM} (?:calendar |business |working |full )?(?:days?|weeks?|months?|years?|hours?|workers|employees|"
                   r"contacts?|activities|activity|employers?|job contacts?|applications?)\b")
PERCENT = re.compile(r"\b\d+(?:\.\d+)?%")
FORM_RAW = re.compile(r"\b[A-Z]{2,}[- ]?\d+[A-Z]?\b|\b\d{3,}-[A-Z]\b")   # NUCS-4139, UIB-1241A, DD 214, 1099-G
STATUTE = re.compile(r"\b\d+(?:\.\d+)?[a-z]?-\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)*\b")


def normalize(text: str) -> str:
    t = text.lower().replace("–", "-").replace("—", "-").replace("‑", "-")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(?<=\d),(?=\d)", "", t)   # 1,033 -> 1033
    t = t.replace(",", "")                 # December 15, 2026 -> december 15 2026
    t = re.sub(r"\b(jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)\b\.?", lambda m: _ABBR[m.group(1)], t)
    return t


def anchors(text: str) -> set[str]:
    found = {re.sub(r"^([a-z]+)(\d)", r"\1-\2", m.group(0).lower().replace(" ", "-")) for m in FORM_RAW.finditer(text)}
    t = normalize(text)
    for rx in (DATE, MONEY, COUNT, PERCENT, STATUTE):
        found |= {m.group(0) for m in rx.finditer(t)}
    return found


def missing(anchor_set: set[str], page_text: str) -> set[str]:
    page = normalize(page_text)
    def has(a: str) -> bool:
        pat = re.escape(a)
        if re.fullmatch(r"[a-z]+-\d+[a-z]?", a):   # a form number: NUCS-4139 = NUCS 4139 = NUCS4139
            pat = pat.replace(r"\-", "[ -]?")
        return re.search(rf"(?<![\w$]){pat}(?![\w%])" if not a.endswith("%") else rf"(?<![\w$]){pat}", page) is not None
    return {a for a in anchor_set if not has(a)}
