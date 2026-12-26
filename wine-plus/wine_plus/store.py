"""Runtime store: catalog, download and install Wine/Proton/UMU runtimes.

Runtimes are installed into:

    ~/.local/share/wineplus/runtimes/<runtime-id>-<version>/

Each runtime folder should contain the emulator executable(s) (e.g. `wine`,
`wine64`, `proton`, `umu-run`) either at the top level or inside a `bin/`
directory.
"""
from __future__ import annotations

import json
import os
import shutil
import tarfile
import threading
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Optional

from .fast_downloader import download_fast
from .windows_components import (
    install_directx_dlls,
    install_dotnet_note,
    install_vcredist_dlls,
)

STORE_DIR = os.path.expanduser("~/.local/share/wineplus")
RUNTIMES_DIR = os.path.join(STORE_DIR, "runtimes")
CATALOG_FILE = os.path.join(STORE_DIR, "catalog.json")

ProgressCallback = Callable[[str], None]


@dataclass
class RuntimeSource:
    id: str
    name: str
    kind: str  # "wine" | "proton" | "umu"
    repos: list[str]  # GitHub repos to try (in order)
    asset_match: str  # substring that must appear in the asset name
    bin_name: str  # executable to look for inside the extracted folder
    installed: bool = False
    installed_path: str = ""
    version: str = ""


@dataclass
class RuntimeVersion:
    version: str
    asset_url: str
    asset_name: str


# Known runtime sources. Multiple repo candidates per source so a 404 on one
# mirror doesn't break the store.
DEFAULT_SOURCES: list[RuntimeSource] = [
    RuntimeSource(
        id="proton-ge",
        name="GE-Proton",
        kind="proton",
        repos=[
            "GloriousEggroll/proton-ge-custom",
            "GloriousEggroll/Proton-GE",
        ],
        asset_match=".tar.gz",
        bin_name="proton",
    ),
    RuntimeSource(
        id="wine-ge",
        name="Wine-GE",
        kind="wine",
        repos=[
            "GloriousEggroll/wine-ge-custom",
        ],
        asset_match=".tar.xz",
        bin_name="wine",
    ),
    RuntimeSource(
        id="umu",
        name="UMU",
        kind="umu",
        repos=[
            "RevertedCollabora/umu",
        ],
        asset_match="-linux-x86_64",
        bin_name="umu-run",
    ),
    RuntimeSource(
        id="dotnet",
        name=".NET (via winetricks)",
        kind="dotnet",
        repos=[],
        asset_match="",
        bin_name="",
    ),
    RuntimeSource(
        id="directx",
        name="DirectX 9.0c (Microsoft)",
        kind="microsoft",
        repos=[],
        asset_match="",
        bin_name="",
    ),
    RuntimeSource(
        id="vcredist",
        name="Visual C++ Redist 2015-2022 (Microsoft)",
        kind="microsoft",
        repos=[],
        asset_match="",
        bin_name="",
    ),
]


def _ensure_dirs():
    os.makedirs(RUNTIMES_DIR, exist_ok=True)
    os.makedirs(STORE_DIR, exist_ok=True)


def _github_request(url: str, timeout: int = 20) -> Optional[dict]:
    req = urllib.request.Request(url, headers={"User-Agent": "wine+ store"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode())
    except Exception:  # noqa: BLE001
        return None


def _github_latest(repo: str) -> Optional[dict]:
    return _github_request(f"https://api.github.com/repos/{repo}/releases/latest")


def _github_assets(repo: str) -> list[dict]:
    data = _github_request(f"https://api.github.com/repos/{repo}/releases")
    return data if isinstance(data, list) else []


def _find_asset_in_repo(source: RuntimeSource, repo: str,
                        version: str | None = None) -> Optional[RuntimeVersion]:
    releases = _github_assets(repo)
    if not releases:
        release = _github_latest(repo)
        releases = [release] if release else []
    candidates: list[RuntimeVersion] = []
    for rel in releases:
        tag = rel.get("tag_name", "")
        if version and tag != version:
            continue
        for asset in rel.get("assets", []):
            name = asset.get("name", "")
            if source.asset_match in name:
                candidates.append(RuntimeVersion(
                    version=tag,
                    asset_url=asset["browser_download_url"],
                    asset_name=name,
                ))
    if not candidates:
        return None
    # Prefer the current machine's arch (x86_64 / amd64), then any match.
    def _rank(rv: RuntimeVersion) -> int:
        name = rv.asset_name.lower()
        if "x86_64" in name or "amd64" in name:
            return 2
        if "aarch64" in name or "arm64" in name:
            return 0
        return 1
    candidates.sort(key=_rank, reverse=True)
    return candidates[0]


def find_asset(source: RuntimeSource, version: str | None = None) -> Optional[RuntimeVersion]:
    """Find a downloadable asset, trying each repo candidate in order."""
    for repo in source.repos:
        rv = _find_asset_in_repo(source, repo, version)
        if rv:
            return rv
    return None


def _extract(archive: str, dest: str):
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(dest)
    elif archive.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive, "r:gz") as tf:
            tf.extractall(dest)
    elif archive.endswith(".tar.xz"):
        with tarfile.open(archive, "r:xz") as tf:
            tf.extractall(dest)
    else:
        raise ValueError(f"Unknown archive type: {archive}")


def _find_binary(root: str, name: str) -> Optional[str]:
    for dirpath, _dirs, files in os.walk(root):
        for f in files:
            if f == name:
                return os.path.join(dirpath, f)
    return None


def install_runtime(source: RuntimeSource, version: str | None = None,
                    progress: ProgressCallback | None = None) -> str:
    """Download and install a single runtime. Returns the install directory."""
    _ensure_dirs()
    # Special case: Microsoft components (DirectX, VC++, .NET DLLs — no wine needed).
    if source.kind == "microsoft":
        if source.id == "directx":
            return install_directx_dlls(progress=progress)
        if source.id == "vcredist":
            return install_vcredist_dlls(progress=progress)
        raise RuntimeError(f"Unknown Microsoft component: {source.id}")
    if source.kind == "dotnet":
        return install_dotnet_note(progress=progress)
    rv = find_asset(source, version)
    if not rv:
        # Special case: UMU isn't publicly downloadable as a simple asset.
        # Install the bundled local umu-run wrapper instead.
        if source.id == "umu":
            return install_umu_locally(progress=progress)
        raise RuntimeError(f"No matching asset for {source.name}")

    os.makedirs(RUNTIMES_DIR, exist_ok=True)
    archive = os.path.join(RUNTIMES_DIR, rv.asset_name)
    if progress:
        progress(f"Downloading {rv.asset_name}…")

    # Use fast multi-connection downloader.
    download_fast(rv.asset_url, archive, progress=progress,
                  chunk_count=8)

    if progress:
        progress("Extracting…")

    install_dir = os.path.join(RUNTIMES_DIR, f"{source.id}-{rv.version}")
    if os.path.exists(install_dir):
        shutil.rmtree(install_dir)
    os.makedirs(install_dir, exist_ok=True)
    _extract(archive, install_dir)
    os.remove(archive)

    bin_path = _find_binary(install_dir, source.bin_name)
    if not bin_path:
        raise RuntimeError(f"Could not find {source.bin_name} in {rv.asset_name}")

    os.chmod(bin_path, 0o755)

    source.installed = True
    source.installed_path = bin_path
    source.version = rv.version
    # Persist the full catalog so all sources (not just this one) survive.
    all_sources = load_catalog()
    for s in all_sources:
        if s.id == source.id:
            s.installed = True
            s.installed_path = bin_path
            s.version = rv.version
    save_catalog(all_sources)
    return install_dir


def install_umu_locally(progress: ProgressCallback | None = None) -> str:
    """Install the bundled wine+ umu-run wrapper into the runtimes dir."""
    _ensure_dirs()
    if progress:
        progress("Installing UMU (local wrapper)…")

    # Locate the bundled umu-run script (shipped with wine+).
    bundled = os.path.join(os.path.dirname(os.path.abspath(__file__)), "umu-run")
    if not os.path.exists(bundled):
        # Fallback: create a minimal umu-run wrapper inline.
        bundled = None

    install_dir = os.path.join(RUNTIMES_DIR, "umu-local")
    bin_dir = os.path.join(install_dir, "bin")
    if os.path.exists(install_dir):
        shutil.rmtree(install_dir)
    os.makedirs(bin_dir, exist_ok=True)

    dst = os.path.join(bin_dir, "umu-run")
    if bundled:
        shutil.copyfile(bundled, dst)
    else:
        # Minimal inline umu-run wrapper.
        with open(dst, "w", encoding="utf-8") as f:
            f.write(UMU_WRAPPER_SCRIPT)

    os.chmod(dst, 0o755)

    # Mark the umu source as installed.
    all_sources = load_catalog()
    for s in all_sources:
        if s.id == "umu":
            s.installed = True
            s.installed_path = dst
            s.version = "local"
    save_catalog(all_sources)
    return install_dir


UMU_WRAPPER_SCRIPT = '''#!/usr/bin/env python3
"""umu-run — UMU-compatible launcher (bundled with wine+)."""
import os, shutil, subprocess, sys


def find_proton():
    import glob
    for p in (shutil.which("proton"),):
        if p:
            return p
    for pat in ("~/.steam/root/compatibilitytools.d/*/proton",
                "~/.local/share/Steam/compatibilitytools.d/*/proton"):
        m = glob.glob(os.path.expanduser(pat))
        if m:
            return sorted(m)[-1]
    return None


def find_wine():
    return shutil.which("wine") or shutil.which("wine64")


def main(argv):
    if not argv:
        print("Usage: umu-run <path-to-.exe> [args...]", file=sys.stderr)
        return 1
    exe_path = os.path.abspath(argv[0])
    extra = argv[1:]
    if not os.path.isfile(exe_path):
        print(f"umu-run: not a file: {exe_path}", file=sys.stderr)
        return 1
    prefix = os.path.expanduser("~/.wineplus/umu")
    os.makedirs(prefix, exist_ok=True)
    env = os.environ.copy()
    env["UMU_ID"] = os.path.splitext(os.path.basename(exe_path))[0]
    env["WINEPREFIX"] = prefix
    env.setdefault("WINEARCH", "win64")
    env["STEAM_COMPAT_DATA_PATH"] = prefix
    env["STEAM_COMPAT_INSTALL_PATH"] = os.path.dirname(exe_path)
    env.setdefault("STEAM_COMPAT_CLIENT_INSTALL_PATH",
                   os.path.expanduser("~/.steam/root"))
    env["WINEDEBUG"] = "-all"
    proton = find_proton()
    wine = find_wine()
    if proton:
        cmd = [proton, "run", exe_path] + extra
    elif wine:
        cmd = [wine, exe_path] + extra
    else:
        print("umu-run: no Proton or Wine found.", file=sys.stderr)
        return 1
    return subprocess.run(cmd, env=env).returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
'''


def install_runtimes(sources: list[RuntimeSource],
                     progress: ProgressCallback | None = None,
                     max_workers: int = 3) -> dict[str, str]:
    """Install multiple runtimes concurrently (parallel downloads).

    Returns a dict mapping source.id -> install directory (or error message).
    """
    results: dict[str, str] = {}
    lock = threading.Lock()

    def worker(source: RuntimeSource):
        try:
            inst_dir = install_runtime(source, progress=progress)
            with lock:
                results[source.id] = inst_dir
        except Exception as exc:  # noqa: BLE001
            with lock:
                results[source.id] = f"ERROR: {exc}"

    threads = [threading.Thread(target=worker, args=(s,), daemon=True)
               for s in sources]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


def load_catalog() -> list[RuntimeSource]:
    _ensure_dirs()
    # Start from the full default set so all 3 emus always appear.
    sources = [RuntimeSource(**vars(s)) for s in DEFAULT_SOURCES]
    by_id = {s.id: s for s in sources}
    if os.path.exists(CATALOG_FILE):
        try:
            with open(CATALOG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data:
                item.setdefault("repos", [item.get("repo", "")])
                item.pop("repo", None)
                sid = item.get("id")
                if sid in by_id:
                    # Merge persisted state (installed/version/path) onto default.
                    default = by_id[sid]
                    default.installed = item.get("installed", default.installed)
                    default.installed_path = item.get("installed_path", default.installed_path)
                    default.version = item.get("version", default.version)
                else:
                    # Unknown/custom source from an older catalog.
                    by_id[sid] = RuntimeSource(**item)
            sources = list(by_id.values())
        except (json.JSONDecodeError, OSError, TypeError):
            pass
    # Mark installed runtimes by scanning the runtimes dir.
    _mark_installed(sources)
    return sources


def save_catalog(sources: list[RuntimeSource]):
    _ensure_dirs()
    data = [vars(s) for s in sources]
    tmp = CATALOG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, CATALOG_FILE)


def _mark_installed(sources: list[RuntimeSource]):
    if not os.path.isdir(RUNTIMES_DIR):
        return
    for entry in sorted(os.listdir(RUNTIMES_DIR)):
        full = os.path.join(RUNTIMES_DIR, entry)
        if not os.path.isdir(full):
            continue
        for s in sources:
            if entry.startswith(s.id + "-"):
                bin_path = _find_binary(full, s.bin_name)
                if bin_path:
                    s.installed = True
                    s.installed_path = bin_path
                    s.version = entry[len(s.id) + 1:]
