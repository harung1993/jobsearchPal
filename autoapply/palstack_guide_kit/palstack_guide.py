"""palstack-guide-kit, server side: what a person has already been shown, and the HTTP contract that saves it.

One JSON object per person, kept wherever the pal keeps per-person data (a JSON column, or a file):

    {"v": 1, "seen": {"tour:today": "2026-12-02"}, "tips_off": false, "checklist_hidden": false}

This module never knows who the person is: the pal passes ``load()`` and ``save(state)`` for the current request.
Standard library only; FastAPI and Flask are imported only by their route helpers.

Vendored from tools/palstack-guide-kit (MIT). Never edit a vendored copy: change the kit, then vendor again.
"""

import datetime as _dt
import json
from typing import Any, Callable, Iterable, Optional, Tuple

VERSION = "0.1.0"

_DEFAULT: dict[str, Any] = {"v": 1, "seen": {}, "tips_off": False, "checklist_hidden": False}
_PATCH_FIELDS = {"seen", "reset", "tips_off", "checklist_hidden"}


def state(stored: Any) -> dict:
    """The stored state with defaults filled in. Fields of the wrong type fall back; unknown fields are kept."""
    out = {**_DEFAULT, "seen": {}}
    if not isinstance(stored, dict):
        return out
    for key, value in stored.items():
        if key == "seen":
            if isinstance(value, dict):
                out["seen"] = {str(k): str(v) for k, v in value.items()}
        elif key in ("tips_off", "checklist_hidden"):
            if isinstance(value, bool):
                out[key] = value
        elif key != "v":
            out[key] = value
    return out


def apply_patch(current: dict, patch: Any, known_keys: Iterable[str], today: Optional[str] = None) -> dict:
    """The new state after a client's partial update. Raises ValueError on anything not allowed.

    Fields: ``seen`` (one known key, dated the first time), ``reset`` (only ``true``: show everything again),
    ``tips_off`` and ``checklist_hidden`` (booleans).
    """
    if not isinstance(patch, dict) or not patch:
        raise ValueError("expected an object")
    unknown = set(patch) - _PATCH_FIELDS
    if unknown:
        raise ValueError(f"unknown fields: {', '.join(sorted(unknown))}")
    known = set(known_keys)
    new = state(current)
    new["seen"] = dict(new["seen"])
    if "reset" in patch:
        if patch["reset"] is not True:
            raise ValueError("reset: only true")
        new["seen"] = {}
        new["tips_off"] = False
    if "seen" in patch:
        key = patch["seen"]
        if not isinstance(key, str) or key not in known:
            raise ValueError("seen: unknown key")
        new["seen"].setdefault(key, today or _dt.date.today().isoformat())
    for field in ("tips_off", "checklist_hidden"):
        if field in patch:
            if not isinstance(patch[field], bool):
                raise ValueError(f"{field}: expected true or false")
            new[field] = patch[field]
    return new


def mark_all_seen(current: dict, keys: Iterable[str], today: str) -> dict:
    """Every key marked seen on ``today`` (keeps earlier dates). For installs that had the app before the guide."""
    new = state(current)
    new["seen"] = {**{k: today for k in keys}, **new["seen"]}
    return new


Loader = Callable[[], Any]
Saver = Callable[[dict], None]


def _handle(load: Loader, save: Saver, known_keys, checklist, read_only, body) -> Tuple[int, dict]:
    current = state(load())
    if body is not None:
        try:
            new = apply_patch(current, body, known_keys)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        if not read_only():
            save(new)
            current = new
    return 200, {"state": current, "checklist": list(checklist())}


def fastapi_router(load: Loader, save: Saver, known_keys: Iterable[str], checklist: Callable[[], list] = lambda: [],
                   read_only: Callable[[], bool] = lambda: False, path: str = "/api/guide"):
    """``GET path`` -> {state, checklist}; ``PUT path`` with a patch -> the same, or 400 {error}."""
    from fastapi import APIRouter, Request
    from fastapi.responses import JSONResponse

    keys = tuple(known_keys)
    router = APIRouter()

    @router.get(path)
    def get_guide():
        code, out = _handle(load, save, keys, checklist, read_only, None)
        return JSONResponse(out, status_code=code)

    @router.put(path)
    async def put_guide(request: Request):
        try:
            body = json.loads(await request.body() or b"null")
        except ValueError:
            return JSONResponse({"error": "expected JSON"}, status_code=400)
        if body is None:
            return JSONResponse({"error": "expected an object"}, status_code=400)
        code, out = _handle(load, save, keys, checklist, read_only, body)
        return JSONResponse(out, status_code=code)

    return router


def flask_blueprint(load: Loader, save: Saver, known_keys: Iterable[str], checklist: Callable[[], list] = lambda: [],
                    read_only: Callable[[], bool] = lambda: False, path: str = "/api/guide", name: str = "palstack_guide"):
    """The same contract as a Flask blueprint (register it after your own auth)."""
    from flask import Blueprint, jsonify, request

    keys = tuple(known_keys)
    bp = Blueprint(name, __name__)

    @bp.route(path, methods=["GET"])
    def get_guide():
        code, out = _handle(load, save, keys, checklist, read_only, None)
        return jsonify(out), code

    @bp.route(path, methods=["PUT"])
    def put_guide():
        body = request.get_json(silent=True)
        if body is None:
            return jsonify({"error": "expected an object"}), 400
        code, out = _handle(load, save, keys, checklist, read_only, body)
        return jsonify(out), code

    return bp
