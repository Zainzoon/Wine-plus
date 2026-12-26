"""Installed Windows app registration.

When a setup.exe is run inside a bottle, wine+ can "register" the installed
program so it appears in the store and gets its own .desktop file under:

    ~/.local/share/applications/wineplus-<bottle>-<app>.desktop

Launching that desktop file runs wine+ with the bottle + exe prefilled.
"""
from __future__ import annotations

import glob
import os
import subprocess

from .bottles import Bottle, get_bottle, list_bottles, save_bottle
from .desktop import DESKTOP_FILE  # noqa: F401

APPLICATIONS_DIR = os.path.expanduser("~/.local/share/applications")


def _app_desktop_path(bottle: Bottle, app_name: str) -> str:
    safe = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in app_name)
    return os.path.join(APPLICATIONS_DIR, f"wineplus-{bottle.id}-{safe}.desktop")


def scan_exes_in_bottle(bottle: Bottle) -> list[tuple[str, str]]:
    """Find .exe files inside the bottle's drive_c (name, path)."""
    results: list[tuple[str, str]] = []
    drive_c = os.path.join(bottle.prefix, "drive_c")
    if not os.path.isdir(drive_c):
        return results
    for root, _dirs, files in os.walk(drive_c):
        for f in files:
            if f.lower().endswith(".exe"):
                path = os.path.join(root, f)
                results.append((f, path))
    # Sort: prefer Program Files, then by name.
    results.sort(key=lambda x: (0 if "program files" in x[1].lower() else 1, x[0]))
    return results


def register_app(bottle: Bottle, exe_path: str, app_name: str | None = None):
    """Register an installed .exe as a launchable Windows app in the bottle."""
    app_name = app_name or os.path.splitext(os.path.basename(exe_path))[0]
    # Make exe path relative to bottle prefix for portability.
    try:
        rel = os.path.relpath(exe_path, bottle.prefix)
    except ValueError:
        rel = exe_path
    app = BottleApp(name=app_name, exe=rel)
    # Avoid duplicates.
    bottle.apps = [a for a in bottle.apps if a.name != app_name]
    bottle.apps.append(app)
    save_bottle(bottle)
    _write_desktop_for_app(bottle, app)
    return app


def _write_desktop_for_app(bottle: Bottle, app: BottleApp):
    os.makedirs(APPLICATIONS_DIR, exist_ok=True)
    exe = os.path.join(bottle.prefix, app.exe)
    desktop = f"""[Desktop Entry]
Name={app.name} (wine+)
GenericName=Windows Application
Comment=Run {app.name} via wine+ ({bottle.name} bottle)
Exec=wine+ --bottle {bottle.id} --exe "{exe}" --no-gui
Icon=applications-wine
Terminal=false
Type=Application
MimeType=application/x-ms-dos-executable;
Categories=Emulator;Wine;
X-WinePlus-Bottle={bottle.id}
X-WinePlus-App={app.name}
"""
    path = _app_desktop_path(bottle, app.name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(desktop)
    os.chmod(path, 0o755)


def remove_desktop_for_app(bottle: Bottle, app_name: str):
    path = _app_desktop_path(bottle, app_name)
    if os.path.exists(path):
        os.remove(path)


def install_desktop_database():
    subprocess.run(["update-desktop-database", APPLICATIONS_DIR],
                   capture_output=True)
