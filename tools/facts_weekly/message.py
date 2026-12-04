"""The Discord text: one message a week, only plain words (2026-12-04)."""
from __future__ import annotations

from datetime import date

WIDTH = 120
CHANGES = ("fix", "hide", "no_change")


def _cut(s: str, room: int) -> str:
    return s if len(s) <= room else s[: room - 3].rstrip() + "..."


def render(items: list[dict], rows: list[dict], pr_url: str, week_of: date) -> str:
    changes = [r for r in rows if r.get("outcome") in CHANGES]
    changes.sort(key=lambda r: not r.get("urgent"))
    urgent = sum(1 for r in changes if r.get("urgent"))
    head = f"Planner facts, week of {week_of.strftime('%b')} {week_of.day}: {len(changes)} change" \
           f"{'' if len(changes) == 1 else 's'}" + (f", {urgent} urgent" if urgent else "")
    out = [head]
    for r in changes:
        lead = "  Urgent  " if r.get("urgent") else " " * 10
        out.append(lead + _cut(r["what"], WIDTH - len(lead)))
    info = sum(1 for i in items if i.get("kind") == "changed_ok")
    if info:
        out.append(f"  For info: {info} page{'' if info == 1 else 's'} changed, every detail still on them")
    for r in rows:
        if r.get("outcome") == "needs_harun":
            out.append(_cut(f"  Needs you: {r['what']} ({r.get('why', 'see the PR')})", WIDTH))
    out.append(_cut(f"  PR: {pr_url}", WIDTH))
    out.append("React ✅ to publish everywhere, ❌ to close it.")
    return "\n".join(out)


def quiet(sources: int, changed_ok: int) -> str:
    tail = f", {changed_ok} changed page{'' if changed_ok == 1 else 's'} still say the same" if changed_ok else ""
    return f"Planner check: {sources} sources, nothing changed{tail}"


def failure(reason: str) -> str:
    return _cut(f"Planner check did not run: {reason}", WIDTH * 2)
