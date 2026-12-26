# wine+

**wine+** is a Windows emulator launcher for Linux. It runs Windows `.exe` applications through **Wine**, **Proton**, or **UMU** — with isolated bottles, a runtime store, and one-click "Open with" integration.

## Features

| Feature | Description |
|---------|-------------|
| 🍷 **One-click .exe launch** | Right-click any `.exe` → *Open with ▸ wine+* → it just runs. No GUI, no clicking. |
| 🎮 **Multiple backends** | Wine, Proton, GE-Proton, Wine-GE, and UMU — all detected and ready to use. |
| 🔀 **Run ALL emulators on ONE exe** | Combined mode launches a single `.exe` powered by Wine + Proton + UMU together (one process, merged environment). |
| 🍾 **Bottles** | Isolated Windows prefixes (WINEPREFIX) stored in `~/.local/share/wineplus/bottles/`. Keep games separate and clean. |
| 🛒 **Store** | Download and install additional runtimes (GE-Proton, Wine-GE, UMU) from GitHub releases — all in parallel. |
| 🚀 **Fast multi-connection downloads** | 8-connection parallel downloads (like aria2) for maximum speed on all runtimes and DLLs. |
| 📥 **Download bar** | Real-time progress bar in the Store shows download/install progress for all runtimes. |
| 📦 **Download all** | `wine+ downloadall` downloads every runtime + Microsoft component in one command. |
| 📦 **Direct DLL injection** | DirectX 9.0c and VC++ DLLs downloaded directly and placed in system32 — no wine installer needed. |
| ☁️ **Pretend as Steam Proton** | Makes `.exe` files believe they're running under Steam's Proton layer. Includes a `proton` shim so Steam uses wine+ instead of real Proton. |
| 💾 **Settings persist** | Default backend, selected bottle, prefix paths, and checkbox states save automatically. |
| 🎯 **Script & MSI support** | Launches `.bat`/`.cmd` via `cmd /c` and `.msi` via `msiexec` in addition to `.exe` files. |
| 🖥️ **Auto screen resolution** | Window auto-sizes to 90% of your screen resolution on launch. |

## Quick Start

### Direct launch (no GUI)
```bash
wine+ /path/to/game.exe
```

### GUI launcher
```bash
wine+ --gui
```
Open the **Store** tab to install runtimes, or the **Launcher** tab to pick a backend, bottle, and run your `.exe`.

## Installation

### AppImage (any distro, portable)
```bash
chmod +x wine-plus-x86_64.AppImage
./wine-plus-x86_64.AppImage
```

### RPM (Fedora, RHEL, CentOS, openSUSE)
```bash
sudo rpm -i wine-plus-1.0.0-1.fc44.noarch.rpm
# or
sudo dnf install wine-plus-1.0.0-1.fc44.noarch.rpm
```

### DEB (Debian, Ubuntu, Mint, Pop!_OS)
```bash
sudo dpkg -i wine-plus_1.0.0_all.deb
# or
sudo apt install ./wine-plus_1.0.0_all.deb
```

### Arch Linux
```bash
cd packaging/arch
makepkg -si
```

### Universal installer (any distro)
```bash
chmod +x install.sh
./install.sh
```

### From source
```bash
cd /home/zain/wine-plus
python3 -m wine_plus /path/to/game.exe
# or
./wine /path/to/game.exe
```

## Microsoft Components

The Store can download and install Microsoft components required by many Windows games:

| Component | Description |
|-----------|-------------|
| **DirectX 9.0c** | 39 DLLs (d3dx9_24-43, d3dcompiler_33-43, xaudio2_0-7) downloaded directly and placed in system32 — no installer needed. |
| **Visual C++ Redistributable 2015-2022** | 11 DLLs (msvcp100-140_2, vcruntime100-140_1, msvcrt) downloaded directly and placed in system32 — no installer needed. |
| **.NET 4.8** | Microsoft .NET Framework — requires winetricks (install via your distro, then `wine+ downloadall`). |

All components are downloaded using 8-connection parallel downloads and placed directly into your default Wine prefix (`~/.wineplus/default/drive_c/windows/system32`). Install them from the Store tab or via `wine+ downloadall`.

## Usage Examples

```bash
# Launch an .exe immediately (no GUI)
wine+ /home/zain/Block City.exe

# Launch with a specific backend
wine+ --no-gui --backend proton /home/zain/Block City.exe

# Launch detached (background)
wine+ --no-gui --detach /home/zain/Block City.exe

# Download ALL runtimes + .NET + Microsoft components in parallel
wine+ downloadall

# Launch one exe under ALL emulators combined
wine+ --gui   # Then check "Run this ONE .exe under ALL emulators" → Run

# Pretend as Steam Proton
wine+ --gui   # Then check "Pretend as Steam Proton" → Run

# List detected backends
wine+ --list-backends

# List bottles
wine+ --list-bottles
```

## How "Open with" works

1. Run `./install.sh` (sets wine+ as the default `.exe` handler)
2. Right-click any `.exe` in your file manager
3. Select **Open with ▸ wine+**
4. The `.exe` launches immediately — no GUI, no clicking

## Project Structure

```
wine-plus/
├── wine                      # Launcher executable
├── install.sh                # Universal installer
├── README.md                 # This file
├── make_icon.py              # 🍷 Wine emoji icon generator
├── wine_plus/                # Python module
│   ├── app.py                # GTK4 GUI + CLI entry point
│   ├── backends.py           # Wine / Proton / UMU detection & launching
│   ├── store.py              # Runtime store (parallel downloads)
│   ├── bottles.py            # Isolated Wine prefixes (bottles)
│   ├── apps.py               # Installed app registration
│   ├── config.py             # Persistent settings
│   ├── desktop.py            # .desktop + MIME integration
│   └── umu-run               # Bundled UMU wrapper
├── packaging/
│   ├── appdir/               # AppImage source
│   ├── arch/PKGBUILD         # Arch Linux package
│   ├── deb/                  # DEB package
│   ├── rpm/wine-plus.spec    # RPM package spec
│   ├── desktop/wine-plus.desktop
│   └── icons/                # Wine emoji icons (16×16 → 512×512)
└── .github/workflows/        # Auto-builds AppImage, RPM, DEB on tag push
```

## Requirements

- Python 3 with PyGObject (GTK4)
- One of: `wine`, `proton`, `umu-run` (or install via the store)
- Linux desktop (GNOME, KDE, XFCE, etc.)

## License

MIT

---

**wine+** — Launch Windows `.exe` apps on Linux with Wine, Proton, or UMU. One exe, one click.
