"""Bottle (Wine prefix) management.

A bottle is an isolated Windows environment (a WINEPREFIX) stored under:

    ~/.local/share/wineplus/bottles/<bottle-id>/

Each bottle keeps a meta.json with its name, backend, created time and the
Windows apps installed inside it.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from typing import Optional

STORE_DIR = os.path.expanduser("~/.local/share/wineplus")
BOTTLES_DIR = os.path.join(STORE_DIR, "bottles")


@dataclass
class BottleApp:
    name: str
    exe: str  # path inside the bottle (e.g. drive_c/Program Files/Foo/Foo.exe)
    icon: str = ""


@dataclass
class Bottle:
    id: str
    name: str
    backend: str = "wine"  # wine | proton | umu
    created: float = field(default_factory=time.time)
    prefix: str = ""  # absolute path, defaults to the bottle dir
    apps: list[BottleApp] = field(default_factory=list)


def _ensure_dirs():
    os.makedirs(BOTTLES_DIR, exist_ok=True)


def _meta_path(bottle: Bottle) -> str:
    return os.path.join(bottle.prefix, "wineplus-meta.json")


def list_bottles() -> list[Bottle]:
    _ensure_dirs()
    bottles: list[Bottle] = []
    if not os.path.isdir(BOTTLES_DIR):
        return bottles
    for entry in sorted(os.listdir(BOTTLES_DIR)):
        full = os.path.join(BOTTLES_DIR, entry)
        meta_file = os.path.join(full, "wineplus-meta.json")
        if os.path.exists(meta_file):
            try:
                with open(meta_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                apps = [BottleApp(**a) for a in data.pop("apps", [])]
                b = Bottle(**data, apps=apps)
                b.prefix = full
                bottles.append(b)
            except (json.JSONDecodeError, TypeError, OSError):
                continue
    return bottles


def get_bottle(bottle_id: str) -> Optional[Bottle]:
    for b in list_bottles():
        if b.id == bottle_id:
            return b
    return None


def create_bottle(name: str, backend: str = "wine") -> Bottle:
    _ensure_dirs()
    safe = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in name.strip()) or "bottle"
    bid = safe
    counter = 1
    while os.path.exists(os.path.join(BOTTLES_DIR, bid)):
        bid = f"{safe}-{counter}"
        counter += 1

    bottle_dir = os.path.join(BOTTLES_DIR, bid)
    os.makedirs(bottle_dir, exist_ok=True)

    bottle = Bottle(id=bid, name=name, backend=backend, prefix=bottle_dir)
    save_bottle(bottle)
    return bottle


def save_bottle(bottle: Bottle):
    bottle.prefix = os.path.join(BOTTLES_DIR, bottle.id)
    os.makedirs(bottle.prefix, exist_ok=True)
    data = asdict(bottle)
    data.pop("prefix", None)
    with open(_meta_path(bottle), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def delete_bottle(bottle: Bottle):
    if os.path.isdir(bottle.prefix):
        shutil.rmtree(bottle.prefix, ignore_errors=True)


def prefix_for(bottle: Bottle) -> str:
    return bottle.prefix
