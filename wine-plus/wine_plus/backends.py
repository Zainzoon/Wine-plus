"""Backend detection and launching for Wine, Proton and UMU."""
from __future__ import annotations

import glob
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Optional

from .bottles import prefix_for


@dataclass
class Backend:
    id: str
    name: str
    executable: str
    launch_args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    default_prefix: str = "~/.wineplus/<id>"
    hint: str = ""


def _expand(path: str) -> str:
    return os.path.expanduser(path)


def _glob_first(patterns: list[str]) -> Optional[str]:
    for pat in patterns:
        matches = glob.glob(_expand(pat))
        if matches:
            # Pick the newest match (e.g. newest Proton version).
            return sorted(matches)[-1]
    return None


def detect_wine() -> Optional[Backend]:
    exe = shutil.which("wine") or shutil.which("wine64")
    if not exe:
        return None
    return Backend(
        id="wine",
        name="Wine",
        executable=exe,
        env={"WINEDEBUG": "-all"},
        default_prefix="~/.wineplus/wine",
        hint="system wine",
    )


def detect_proton() -> Optional[Backend]:
    exe = shutil.which("proton")
    # Skip the wine+ proton shim at ~/.local/bin/proton to avoid recursion.
    if exe and os.path.abspath(exe) == os.path.abspath(
        os.path.expanduser("~/.local/bin/proton")
    ):
        exe = None
    if not exe:
        exe = _glob_first(
            [
                "~/.steam/root/compatibilitytools.d/*/proton",
                "~/.local/share/Steam/compatibilitytools.d/*/proton",
                "/usr/share/steam/compatibilitytools.d/*/proton",
                "/var/lib/flatpak/app/com.valvesoftware.Steam/*/active/files/share/steam/compatibilitytools.d/*/proton",
            ]
        )
    if not exe:
        return None
    return Backend(
        id="proton",
        name="Proton",
        executable=exe,
        launch_args=["run"],
        env={},
        default_prefix="~/.wineplus/proton",
        hint="Valve Proton",
    )


def detect_umu() -> Optional[Backend]:
    exe = shutil.which("umu-run")
    if not exe:
        exe = _glob_first(
            [
                "~/.local/share/umu/umu-run",
                "/usr/bin/umu-run",
                "/usr/local/bin/umu-run",
            ]
        )
    if not exe:
        return None
    return Backend(
        id="umu",
        name="UMU",
        executable=exe,
        env={},
        default_prefix="~/.wineplus/umu",
        hint="Collabora UMU",
    )


def scan_runtime_backends(runtimes_dir: str) -> list[Backend]:
    """Discover Wine/Proton/UMU executables installed via the store."""
    backends: list[Backend] = []
    if not os.path.isdir(runtimes_dir):
        return backends
    for entry in sorted(os.listdir(runtimes_dir)):
        full = os.path.join(runtimes_dir, entry)
        if not os.path.isdir(full):
            continue
        # Determine kind by id prefix.
        kind = None
        bin_name = None
        if entry.startswith("proton-ge"):
            kind, bin_name = "proton", "proton"
        elif entry.startswith("wine-ge"):
            kind, bin_name = "wine", "wine"
        elif entry.startswith("umu"):
            kind, bin_name = "umu", "umu-run"
        if not kind or not bin_name:
            continue
        exe = _find_binary(full, bin_name)
        if not exe:
            continue
        backends.append(Backend(
            id=entry,
            name=entry,
            executable=exe,
            env={"WINEDEBUG": "-all"} if kind == "wine" else {},
            default_prefix="~/.wineplus/" + entry,
            hint=f"store runtime ({kind})",
        ))
    return backends


def _find_binary(root: str, name: str) -> Optional[str]:
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if f == name:
                return os.path.join(dirpath, f)
    return None


def detect_backends(runtimes_dir: str = "") -> list[Backend]:
    backends: list[Backend] = []
    for detector in (detect_wine, detect_proton, detect_umu):
        b = detector()
        if b:
            backends.append(b)
    if runtimes_dir:
        backends.extend(scan_runtime_backends(runtimes_dir))
    return backends


def launch_backend(
    backend: Backend,
    exe_path: str,
    prefix: str,
    extra_args: list[str],
    detach: bool = False,
    pretend_steam_proton: bool = False,
) -> subprocess.Popen:
    """Build the command and launch the file with the chosen backend."""
    exe_path = os.path.abspath(exe_path)
    prefix = os.path.abspath(_expand(prefix))
    os.makedirs(prefix, exist_ok=True)

    env = os.environ.copy()
    env.update(backend.env)

    bid = backend.id
    is_wine = bid == "wine" or bid.startswith("wine-")
    is_proton = bid == "proton" or bid.startswith("proton-")
    is_umu = bid == "umu" or bid.startswith("umu")
    lower = exe_path.lower()

    if pretend_steam_proton:
        # Make the .exe believe it's running under Steam's Proton layer.
        env["STEAM_COMPAT_DATA_PATH"] = prefix
        env["STEAM_COMPAT_INSTALL_PATH"] = os.path.dirname(exe_path)
        env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = os.path.expanduser(
            "~/.steam/root"
        )
        env["SteamAppId"] = os.path.splitext(os.path.basename(exe_path))[0]
        env.setdefault("PROTON_VER", "wineplus")
        env.setdefault("PROTON", "1")

    if lower.endswith(".msi"):
        # MSI installers need msiexec.
        if is_wine:
            cmd = [backend.executable, "msiexec", "/i", exe_path] + extra_args
        elif is_proton:
            cmd = [backend.executable, "run", "msiexec", "/i", exe_path] + extra_args
        elif is_umu:
            cmd = [backend.executable, "msiexec", "/i", exe_path] + extra_args
        else:
            cmd = [backend.executable, "msiexec", "/i", exe_path] + extra_args
    elif lower.endswith((".bat", ".cmd")):
        # Batch scripts run via cmd.exe.
        if is_wine:
            cmd = [backend.executable, "cmd", "/c", exe_path] + extra_args
        elif is_proton:
            cmd = [backend.executable, "run", "cmd", "/c", exe_path] + extra_args
        elif is_umu:
            cmd = [backend.executable, "cmd", "/c", exe_path] + extra_args
        else:
            cmd = [backend.executable, "cmd", "/c", exe_path] + extra_args
    else:
        # Regular .exe.
        if is_wine:
            env["WINEPREFIX"] = prefix
            env.setdefault("WINEARCH", "win64")
            cmd = [backend.executable] + backend.launch_args + [exe_path] + extra_args
        elif is_proton:
            # Proton uses STEAM_COMPAT_DATA_PATH as the prefix directory.
            env["STEAM_COMPAT_DATA_PATH"] = prefix
            env["STEAM_COMPAT_INSTALL_PATH"] = os.path.dirname(exe_path)
            env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = os.path.expanduser(
                "~/.steam/root"
            )
            cmd = [backend.executable] + backend.launch_args + [exe_path] + extra_args
        elif is_umu:
            env.setdefault("UMU_ID", os.path.splitext(os.path.basename(exe_path))[0])
            cmd = [backend.executable] + backend.launch_args + [exe_path] + extra_args
        else:
            cmd = [backend.executable] + backend.launch_args + [exe_path] + extra_args

    print(f"[wine+] {' '.join(cmd)}", flush=True)

    if detach:
        return subprocess.Popen(
            cmd,
            env=env,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    return subprocess.Popen(
        cmd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
