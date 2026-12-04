"""The Monday scan (no AI): which sources broke, which changed in a way that matters, which dates are passing and
which facts are getting old. Only those go to Claude (needs_claude); a page that changed but still has every detail
its lines rest on is listed for information.

    python -m tools.facts_weekly.scan --root <clone> --state ~/.local/state/jsp-facts --out report.json [--today D]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

import yaml

from autoapply.next_steps import _gate_ok
from tools import next_steps_status
from tools.facts_weekly.anchors import anchors, missing
from tools.facts_weekly.fetch import Page
from tools.facts_weekly.sources import collect
from tools.facts_weekly.store import Store

BROKEN_RUNS = 2
SOON = timedelta(days=14)
CLAUDE_KINDS = {"broken", "anchor_missing", "date_passing", "old"}


def _item(kind, url, where, detail, urgent=False) -> dict:
    return {"kind": kind, "url": url, "where": sorted(set(where)), "detail": detail, "urgent": bool(urgent)}


def _shown(where: str, steps: dict, states: dict, today: date) -> bool:
    part = where.split("/")
    if part[0] == "steps":
        until = steps.get(part[1], {}).get("until")
        return not until or date.fromisoformat(str(until)) >= today
    value = states.get(part[1], {}).get(part[2])
    return _gate_ok(value, today) if isinstance(value, dict) else True


def _dates(steps: dict, states: dict, today: date) -> list[dict]:
    out = []
    for sid, s in steps.items():
        when = []
        if s.get("until"):
            when.append(("ends", date.fromisoformat(str(s["until"]))))
        due = s.get("due") or {}
        if due.get("from") == "fixed" and due.get("date"):
            when.append(("deadline", date.fromisoformat(str(due["date"]))))
        for what, d in when:
            if d - today > SOON:
                continue
            fields = s.get("state_field") or []
            fields = fields if isinstance(fields, list) else [fields]
            where = [f"steps/{sid}"] + [f"states/{c}/{f}" for f in fields for c, e in states.items() if f in e]
            out.append(_item("date_passing", None, where,
                             f"{sid} {what} {d.isoformat()} ({'passed' if d < today else 'in ' + str((d - today).days) + ' days'})",
                             d >= today))
    return out


def scan(root: Path, store: Store, today: date, fetcher: Callable[[str], Page]) -> list[dict]:
    steps = {s["id"]: s for s in yaml.safe_load((root / "autoapply/next_steps.yaml").read_text())["steps"]}
    states = yaml.safe_load((root / "autoapply/work_search_states.yaml").read_text())["states"]
    items: list[dict] = []
    iso = today.isocalendar()
    week = f"{iso.year}-W{iso.week:02d}"
    list_unreadable = iso.week % 4 == 0
    for url, refs in sorted(collect(root).items()):
        where = [r.where for r in refs]
        urgent = any(_shown(w, steps, states, today) for w in where)
        try:
            page = fetcher(url)
        except Exception:   # one odd page never stops the run
            page = Page(url, None, url, "", "error")
        if page.kind == "blocked":
            store.mark_answered(url)
            if list_unreadable:
                items.append(_item("unreadable", url, where, "refused by both the plain and the browser fetch"))
            continue
        if page.kind in ("gone", "error"):
            n = store.mark_bad(url, week)
            if n >= BROKEN_RUNS:
                items.append(_item("broken", url, where, f"{page.kind} ({page.status}) {n} weeks in a row; "
                                   f"now at {page.final_url}", urgent))
            continue
        before = store.text(url)
        if before is not None and before != page.text:
            lost = {}
            for r in refs:
                gone = missing(anchors(r.text) - missing(anchors(r.text), before), page.text)
                if gone:
                    lost[r.where] = sorted(gone)
            if lost:
                items.append(_item("anchor_missing", url, list(lost),
                                   "; ".join(f"{w}: {', '.join(a)}" for w, a in sorted(lost.items())),
                                   any(_shown(w, steps, states, today) for w in lost)))
            else:
                items.append(_item("changed_ok", url, where, "changed; every detail its lines rest on is still there"))
        store.put(url, page)
    store.save()
    items += _dates(steps, states, today)
    r = next_steps_status.report(root, today)
    items += [_item("old", None, [x.split(":")[0]], x, "hidden now" not in x) for x in r["due"] + r["overdue"]]
    return items


def needs_claude(items: list[dict]) -> bool:
    return any(i["kind"] in CLAUDE_KINDS for i in items)


def main(argv=None) -> int:
    import httpx
    from tools.facts_weekly.fetch import fetch, playwright_browser
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--state", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--today", default="")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    store = Store(Path(a.state))
    browser: dict = {}

    def browse(url):
        if "get" not in browser:
            browser["get"], browser["close"] = playwright_browser()
        return browser["get"](url)

    with httpx.Client(follow_redirects=True) as client:
        items = scan(Path(a.root), store, today, lambda u: fetch(u, client, browse))
    if "close" in browser:
        browser["close"]()
    out = {"today": today.isoformat(), "sources": len(collect(Path(a.root))), "needs_claude": needs_claude(items),
           "items": items}
    Path(a.out).write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("sources", "needs_claude")} | {"items": len(items)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
