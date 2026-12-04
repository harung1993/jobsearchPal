"""Each source page's text from the last run, outside the repo (~/.local/state/jsp-facts by default)."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path


def _sha(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()


class Store:
    def __init__(self, dir: Path):
        self.dir = Path(dir)
        (self.dir / "pages").mkdir(parents=True, exist_ok=True)
        f = self.dir / "store.json"
        self.data: dict = json.loads(f.read_text()) if f.exists() else {}

    def get(self, url: str) -> dict | None:
        return self.data.get(url)

    def text(self, url: str) -> str | None:
        e = self.get(url)
        if not e or not e.get("text_file"):
            return None
        p = self.dir / "pages" / e["text_file"]
        return p.read_text() if p.exists() else None

    def put(self, url: str, page) -> None:
        name = _sha(url) + ".txt"
        (self.dir / "pages" / name).write_text(page.text)
        self.data[url] = {"hash": _sha(page.text), "bad_runs": 0, "last_ok": date.today().isoformat(),
                          "text_file": name, "final_url": page.final_url}

    def mark_bad(self, url: str) -> int:
        e = self.data.setdefault(url, {"hash": None, "bad_runs": 0, "last_ok": None, "text_file": None})
        e["bad_runs"] = e.get("bad_runs", 0) + 1
        return e["bad_runs"]

    def save(self) -> None:
        tmp = self.dir / "store.json.tmp"
        tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True))
        tmp.replace(self.dir / "store.json")
