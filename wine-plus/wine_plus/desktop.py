"""Desktop integration: .desktop launcher + MIME default for Windows files + app icon."""
from __future__ import annotations

import os
import shutil
import subprocess

APP_EXEC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "wine"))
APPLICATIONS_DIR = os.path.expanduser("~/.local/share/applications")
DESKTOP_FILE = os.path.join(APPLICATIONS_DIR, "wine-plus.desktop")
ICON_NAME = "wine-plus"
ICON_SRC_512 = os.path.expanduser(
    "~/.local/share/icons/hicolor/512x512/apps/wine-plus.png"
)
MIME_TYPE = "application/x-ms-dos-executable"
ALL_MIME_TYPES = "application/x-ms-dos-executable;application/x-bat;application/x-msdos-batch;application/x-mswinurl;application/vnd.ms-cab-compressed;"

DESKTOP_TEMPLATE = """[Desktop Entry]
Name=wine+
GenericName=Windows Emulator
Comment=Launch Windows applications (.exe, .bat, .cmd, .msi) with Wine, Proton or UMU
Exec={exec} %f
Icon={icon}
Terminal=false
Type=Application
MimeType={mime_types}
Categories=Game;Emulator;
NoDisplay=false
X-GNOME-UsesNotifications=true
"""


def _run(cmd: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            cmd, check=True, capture_output=True, text=True, timeout=30
        )
        return True, result.stdout.strip()
    except FileNotFoundError:
        return False, "command not found: " + str(cmd[0])
    except subprocess.CalledProcessError as exc:
        return False, (exc.stderr or exc.stdout or str(exc)).strip()
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def install_icon() -> tuple[bool, str]:
    """Install the wine emoji icon into the hicolor theme at all sizes."""
    if not os.path.exists(ICON_SRC_512):
        return False, "source icon not found: " + ICON_SRC_512

    base = os.path.expanduser("~/.local/share/icons/hicolor")
    sizes = [16, 32, 48, 64, 128, 256, 512]
    ok = True
    msgs = []
    for size in sizes:
        dst_dir = os.path.join(base, f"{size}x{size}", "apps")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "wine-plus.png")
        if os.path.abspath(ICON_SRC_512) == os.path.abspath(dst):
            msgs.append(f"{size}x{size} ok (source)")
            continue
        try:
            if size == 512:
                shutil.copyfile(ICON_SRC_512, dst)
            else:
                im = __import__("PIL.Image", fromlist=["Image"]).open(ICON_SRC_512)
                im = im.convert("RGBA").resize((size, size))
                im.save(dst, "PNG")
            msgs.append(f"{size}x{size} ok")
        except Exception as exc:  # noqa: BLE001
            ok = False
            msgs.append(f"{size}x{size} failed: {exc}")

    # scalable source
    sc_dir = os.path.join(base, "scalable", "apps")
    os.makedirs(sc_dir, exist_ok=True)
    try:
        shutil.copyfile(ICON_SRC_512, os.path.join(sc_dir, "wine-plus.png"))
    except Exception as exc:  # noqa: BLE001
        ok = False
        msgs.append(f"scalable failed: {exc}")

    return ok, "; ".join(msgs)


def install_desktop_integration() -> dict[str, tuple[bool, str]]:
    """Install .desktop file, icon, update databases, set .exe MIME default.

    Returns a dict of step -> (ok, message).
    """
    results: dict[str, tuple[bool, str]] = {}
    os.makedirs(APPLICATIONS_DIR, exist_ok=True)

    results["icon"] = install_icon()

    desktop = DESKTOP_TEMPLATE.format(exec=APP_EXEC, icon=ICON_NAME, mime_types=ALL_MIME_TYPES)
    with open(DESKTOP_FILE, "w", encoding="utf-8") as f:
        f.write(desktop)
    os.chmod(DESKTOP_FILE, 0o755)
    results["desktop_file"] = (True, DESKTOP_FILE)

    results["desktop_database"] = _run(
        ["update-desktop-database", APPLICATIONS_DIR]
    )

    mime_home = os.path.expanduser("~/.local/share/mime")
    os.makedirs(mime_home, exist_ok=True)
    results["mime_database"] = _run(["update-mime-database", mime_home])

    results["mime_default"] = _run(
        ["xdg-mime", "default", "wine-plus.desktop", MIME_TYPE]
    )
    # Also set default for .bat and .msi
    for mt in ["application/x-bat", "application/x-msdos-batch", "application/vnd.ms-cab-compressed"]:
        _run(["xdg-mime", "default", "wine-plus.desktop", mt])

    try:
        _run(["gtk-update-icon-cache", os.path.expanduser("~/.local/share/icons/hicolor")])
    except Exception:  # noqa: BLE001
        pass

    return results


def is_installed() -> bool:
    return os.path.exists(DESKTOP_FILE)
