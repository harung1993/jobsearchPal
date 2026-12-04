"""Every http(s) link in the two facts files, and the lines that cite it."""
from __future__ import annotations

import re
from pathlib import Path
from typing import NamedTuple

import yaml

FILES = ("next_steps.yaml", "work_search_states.yaml")
WORK_SEARCH = ("rule", "report", "weekly_minimum", "minimum_note", "must_register", "keep_records")
URL = re.compile(r"https?://[^\s\"'<>)\]]+")


class Ref(NamedTuple):
    file: str   # next_steps.yaml | work_search_states.yaml
    where: str  # steps/<id> or states/<CODE>/<field>
    text: str   # the line a person sees: a step's body, a state fact's text, or the field's own value


def urls_in(value: str) -> list[str]:
    return [u.rstrip(".,;:") for u in URL.findall(value)]


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _add(out: dict, value, ref: Ref) -> None:
    for s in _strings(value):
        for u in urls_in(s):
            if ref not in out.setdefault(u, []):
                out[u].append(ref)


def collect(root: Path) -> dict[str, list[Ref]]:
    """url -> every line citing it, from autoapply/next_steps.yaml and autoapply/work_search_states.yaml."""
    out: dict[str, list[Ref]] = {}
    steps = yaml.safe_load((root / "autoapply" / FILES[0]).read_text())
    for step in steps.get("steps", []):
        _add(out, step, Ref(FILES[0], f"steps/{step['id']}", step.get("body", "")))
    states = yaml.safe_load((root / "autoapply" / FILES[1]).read_text())
    for code, entry in (states.get("states") or {}).items():
        for field, value in entry.items():
            if field == "url":   # the agency page backs the work-search rule shown on Setup and the work-search log
                text = " ".join(str(entry.get(k) or "") for k in WORK_SEARCH)
            else:
                text = value.get("text", "") if isinstance(value, dict) else value if isinstance(value, str) else ""
            _add(out, value, Ref(FILES[1], f"states/{code}/{field}", text))
    return out
