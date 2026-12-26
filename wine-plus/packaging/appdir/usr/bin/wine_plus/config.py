"""Configuration persistence for wine+."""
from __future__ import annotations

import json
import os

CONFIG_DIR = os.path.expanduser("~/.config/wineplus")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


class Config:
    """Persistent config: default backend, prefixes, UI states, selected bottle."""

    def __init__(self):
        self.default_backend: str | None = None
        self.prefixes: dict[str, str] = {}
        self.selected_bottle: str | None = None
        self.pretend_steam_proton: bool = False
        self.run_all_emulators: bool = False
        self._load()

    def _load(self):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return
        self.default_backend = data.get("default_backend")
        self.prefixes = data.get("prefixes", {})
        self.selected_bottle = data.get("selected_bottle")
        self.pretend_steam_proton = bool(data.get("pretend_steam_proton", False))
        self.run_all_emulators = bool(data.get("run_all_emulators", False))

    def save(self):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        data = {
            "default_backend": self.default_backend,
            "prefixes": self.prefixes,
            "selected_bottle": self.selected_bottle,
            "pretend_steam_proton": self.pretend_steam_proton,
            "run_all_emulators": self.run_all_emulators,
        }
        tmp = CONFIG_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, CONFIG_FILE)

    def prefix_for(self, backend_id: str, default: str) -> str:
        return self.prefixes.get(backend_id, default)

    def set_prefix(self, backend_id: str, prefix: str):
        self.prefixes[backend_id] = prefix
        self.save()

    def set_default_backend(self, backend_id: str | None):
        self.default_backend = backend_id
        self.save()

    def set_selected_bottle(self, bottle_id: str | None):
        self.selected_bottle = bottle_id
        self.save()

    def set_pretend_steam_proton(self, value: bool):
        self.pretend_steam_proton = value
        self.save()

    def set_run_all_emulators(self, value: bool):
        self.run_all_emulators = value
        self.save()
