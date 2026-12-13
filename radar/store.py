"""Opslag van de radar (versleuteld in je GitHub-repository)."""

from __future__ import annotations

import json
from pathlib import Path

from .crypto import decrypt_json, encrypt_json
from .util import log

STATE_ENC = "data/state.enc.json"
STATE_PLAIN = "data/state.json"
CRM_ENC = "data/crm.enc.json"


def empty_state() -> dict:
    return {"version": 1, "leads": {}, "geocache": {}, "usage": {}, "google_scan": {"cursor": 0, "cycle": 1},
            "staatsblad": {"done": []}, "runs": []}


def load_state(root: Path, password: str | None) -> dict:
    enc, plain = root / STATE_ENC, root / STATE_PLAIN
    state = None
    if password and enc.exists():
        try:
            state = decrypt_json(json.loads(enc.read_text(encoding="utf-8")), password)
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"Kan {STATE_ENC} niet openen: is RADAR_PASSWORD veranderd? ({exc})") from exc
    elif plain.exists():
        state = json.loads(plain.read_text(encoding="utf-8"))
    base = empty_state()
    if state:
        base.update(state)
    return base


def save_state(root: Path, state: dict, password: str | None) -> None:
    (root / "data").mkdir(exist_ok=True)
    if password:
        (root / STATE_ENC).write_text(json.dumps(encrypt_json(state, password)), encoding="utf-8")
        if (root / STATE_PLAIN).exists():
            (root / STATE_PLAIN).unlink()
    else:
        (root / STATE_PLAIN).write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def load_crm(root: Path, password: str | None) -> dict:
    """Je statussen en notities uit de app (als je synchronisatie aanzette)."""
    path = root / CRM_ENC
    if not (password and path.exists()):
        return {}
    try:
        return decrypt_json(json.loads(path.read_text(encoding="utf-8")), password) or {}
    except Exception as exc:  # noqa: BLE001
        log.warning("Statussen uit de app konden niet gelezen worden: %s", exc)
        return {}
