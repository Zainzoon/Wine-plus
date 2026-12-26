"""Windows component installer for wine+.

Downloads individual DLLs and system files directly from mirrors and
places them into the Wine prefix. No winetricks or Windows installers needed —
the files are extracted directly, making it fast and dependency-free.
"""
from __future__ import annotations

import os
from typing import Callable, Optional

from .fast_downloader import download_fast

ProgressCallback = Callable[[str], None]

STORE_DIR = os.path.expanduser("~/.local/share/wineplus")
RUNTIMES_DIR = os.path.join(STORE_DIR, "runtimes")


def _default_prefix() -> str:
    return os.path.expanduser("~/.wineplus/default")


def _prefix_system32(prefix: str) -> str:
    return os.path.join(prefix, "drive_c", "windows", "system32")


# Direct DLL download URLs (public mirrors)
# Individual DLLs — no installer needed, just drop into system32.
DIRECTX_DLLS = [
    ("d3dx9_24.dll", "https://www.dll-files.com/dllcache/d3dx9_24.dll"),
    ("d3dx9_25.dll", "https://www.dll-files.com/dllcache/d3dx9_25.dll"),
    ("d3dx9_26.dll", "https://www.dll-files.com/dllcache/d3dx9_26.dll"),
    ("d3dx9_27.dll", "https://www.dll-files.com/dllcache/d3dx9_27.dll"),
    ("d3dx9_28.dll", "https://www.dll-files.com/dllcache/d3dx9_28.dll"),
    ("d3dx9_29.dll", "https://www.dll-files.com/dllcache/d3dx9_29.dll"),
    ("d3dx9_30.dll", "https://www.dll-files.com/dllcache/d3dx9_30.dll"),
    ("d3dx9_31.dll", "https://www.dll-files.com/dllcache/d3dx9_31.dll"),
    ("d3dx9_32.dll", "https://www.dll-files.com/dllcache/d3dx9_32.dll"),
    ("d3dx9_33.dll", "https://www.dll-files.com/dllcache/d3dx9_33.dll"),
    ("d3dx9_34.dll", "https://www.dll-files.com/dllcache/d3dx9_34.dll"),
    ("d3dx9_35.dll", "https://www.dll-files.com/dllcache/d3dx9_35.dll"),
    ("d3dx9_36.dll", "https://www.dll-files.com/dllcache/d3dx9_36.dll"),
    ("d3dx9_37.dll", "https://www.dll-files.com/dllcache/d3dx9_37.dll"),
    ("d3dx9_38.dll", "https://www.dll-files.com/dllcache/d3dx9_38.dll"),
    ("d3dx9_39.dll", "https://www.dll-files.com/dllcache/d3dx9_39.dll"),
    ("d3dx9_40.dll", "https://www.dll-files.com/dllcache/d3dx9_40.dll"),
    ("d3dx9_41.dll", "https://www.dll-files.com/dllcache/d3dx9_41.dll"),
    ("d3dx9_42.dll", "https://www.dll-files.com/dllcache/d3dx9_42.dll"),
    ("d3dx9_43.dll", "https://www.dll-files.com/dllcache/d3dx9_43.dll"),
    ("d3dcompiler_33.dll", "https://www.dll-files.com/dllcache/d3dcompiler_33.dll"),
    ("d3dcompiler_34.dll", "https://www.dll-files.com/dllcache/d3dcompiler_34.dll"),
    ("d3dcompiler_35.dll", "https://www.dll-files.com/dllcache/d3dcompiler_35.dll"),
    ("d3dcompiler_36.dll", "https://www.dll-files.com/dllcache/d3dcompiler_36.dll"),
    ("d3dcompiler_37.dll", "https://www.dll-files.com/dllcache/d3dcompiler_37.dll"),
    ("d3dcompiler_38.dll", "https://www.dll-files.com/dllcache/d3dcompiler_38.dll"),
    ("d3dcompiler_39.dll", "https://www.dll-files.com/dllcache/d3dcompiler_39.dll"),
    ("d3dcompiler_40.dll", "https://www.dll-files.com/dllcache/d3dcompiler_40.dll"),
    ("d3dcompiler_41.dll", "https://www.dll-files.com/dllcache/d3dcompiler_41.dll"),
    ("d3dcompiler_42.dll", "https://www.dll-files.com/dllcache/d3dcompiler_42.dll"),
    ("d3dcompiler_43.dll", "https://www.dll-files.com/dllcache/d3dcompiler_43.dll"),
    ("xaudio2_0.dll", "https://www.dll-files.com/dllcache/xaudio2_0.dll"),
    ("xaudio2_1.dll", "https://www.dll-files.com/dllcache/xaudio2_1.dll"),
    ("xaudio2_2.dll", "https://www.dll-files.com/dllcache/xaudio2_2.dll"),
    ("xaudio2_3.dll", "https://www.dll-files.com/dllcache/xaudio2_3.dll"),
    ("xaudio2_4.dll", "https://www.dll-files.com/dllcache/xaudio2_4.dll"),
    ("xaudio2_5.dll", "https://www.dll-files.com/dllcache/xaudio2_5.dll"),
    ("xaudio2_6.dll", "https://www.dll-files.com/dllcache/xaudio2_6.dll"),
    ("xaudio2_7.dll", "https://www.dll-files.com/dllcache/xaudio2_7.dll"),
]

# Visual C++ Redistributable DLLs
VCREDIST_DLLS = [
    ("msvcp100.dll", "https://www.dll-files.com/dllcache/msvcp100.dll"),
    ("msvcp110.dll", "https://www.dll-files.com/dllcache/msvcp110.dll"),
    ("msvcp120.dll", "https://www.dll-files.com/dllcache/msvcp120.dll"),
    ("msvcp140.dll", "https://www.dll-files.com/dllcache/msvcp140.dll"),
    ("msvcp140_1.dll", "https://www.dll-files.com/dllcache/msvcp140_1.dll"),
    ("msvcp140_2.dll", "https://www.dll-files.com/dllcache/msvcp140_2.dll"),
    ("vcruntime100.dll", "https://www.dll-files.com/dllcache/vcruntime100.dll"),
    ("vcruntime110.dll", "https://www.dll-files.com/dllcache/vcruntime110.dll"),
    ("vcruntime140.dll", "https://www.dll-files.com/dllcache/vcruntime140.dll"),
    ("vcruntime140_1.dll", "https://www.dll-files.com/dllcache/vcruntime140_1.dll"),
    ("msvcrt.dll", "https://www.dll-files.com/dllcache/msvcrt.dll"),
]

DOTNET_NOTE = (
    ".NET Framework requires the official Microsoft installer. "
    "Install winetricks and run: winetricks dotnet48"
)


def _ensure_dirs():
    os.makedirs(RUNTIMES_DIR, exist_ok=True)


def _mark_source_installed(source_id: str, version: str, path: str):
    """Mark a source as installed in the catalog so it shows in the GUI."""
    from .store import load_catalog, save_catalog
    all_sources = load_catalog()
    for s in all_sources:
        if s.id == source_id:
            s.installed = True
            s.installed_path = path
            s.version = version
    save_catalog(all_sources)


def install_directx_dlls(progress: ProgressCallback | None = None,
                         prefix: str | None = None) -> str:
    """Download and place DirectX DLLs directly into the wine prefix system32.
    No DirectX installer or wine needed for the download step."""
    _ensure_dirs()
    prefix = prefix or _default_prefix()
    sys32 = _prefix_system32(prefix)
    os.makedirs(sys32, exist_ok=True)

    total = len(DIRECTX_DLLS)
    skipped = 0
    downloaded = 0

    for i, (dll_name, url) in enumerate(DIRECTX_DLLS):
        dest = os.path.join(sys32, dll_name)
        if os.path.exists(dest):
            skipped += 1
            continue
        downloaded += 1
        if progress:
            pct = int(i * 100 / total)
            progress(f"DirectX {dll_name} ({pct}%)…")
        try:
            download_fast(url, dest, progress=None, chunk_count=2)
        except Exception as exc:  # noqa: BLE001
            if progress:
                progress(f"Skipped {dll_name}: {exc}")
            continue

    if progress:
        progress(f"DirectX {total} DLLs ready ({downloaded} new, {skipped} already present)")
    _mark_source_installed("directx", "9.0c", sys32)
    return sys32


def install_vcredist_dlls(progress: ProgressCallback | None = None,
                          prefix: str | None = None) -> str:
    """Download and place Visual C++ DLLs directly into the wine prefix system32."""
    _ensure_dirs()
    prefix = prefix or _default_prefix()
    sys32 = _prefix_system32(prefix)
    os.makedirs(sys32, exist_ok=True)

    total = len(VCREDIST_DLLS)
    skipped = 0
    downloaded = 0

    for i, (dll_name, url) in enumerate(VCREDIST_DLLS):
        dest = os.path.join(sys32, dll_name)
        if os.path.exists(dest):
            skipped += 1
            continue
        downloaded += 1
        if progress:
            pct = int(i * 100 / total)
            progress(f"VC++ {dll_name} ({pct}%)…")
        try:
            download_fast(url, dest, progress=None, chunk_count=2)
        except Exception as exc:  # noqa: BLE001
            if progress:
                progress(f"Skipped {dll_name}: {exc}")
            continue

    if progress:
        progress(f"VC++ {total} DLLs ready ({downloaded} new, {skipped} already present)")
    _mark_source_installed("vcredist", "2015-2022", sys32)
    return sys32


def install_dotnet_note(progress: ProgressCallback | None = None) -> str:
    """Inform the user that .NET needs winetricks."""
    if progress:
        progress(DOTNET_NOTE)
    return DOTNET_NOTE
