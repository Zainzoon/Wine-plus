# wine+ — Windows Emulator for Linux

**wine+** is a desktop launcher for Windows `.exe` applications on Linux. It runs them through **Wine**, **Proton**, **UMU**, or direct DLL injection — with isolated bottles, a runtime store, and one-click "Open with" integration.

---

## 🚀 Quick Start

### Extract & Run
```bash
cd ~/Downloads
unzip wine-plus.zip
cd wine-plus
chmod +x wine install.sh
```

### Direct Launch (no GUI)
```bash
./wine /path/to/game.exe
```

### GUI Launcher
```bash
./wine --gui
```

### Download All Runtimes + Components
```bash
./wine downloadall
```

---

## 📦 What's Included

| File/Folder | Purpose |
|-------------|---------|
| `wine` | Launcher executable — run `.exe`, `.bat`, `.cmd`, `.msi` files |
| `install.sh` | Universal installer for any Linux distro |
| `wine_plus/` | Python application module (9 files) |
| `packaging/` | AppImage, RPM, DEB, Arch PKGBUILD build files |
| `README.md` | This documentation |

---

## 🎯 Features

| Feature | Description |
|---------|-------------|
| **One-click .exe launch** | Right-click any `.exe` → *Open with ▸ wine+* |
| **Multiple backends** | Wine, Proton, GE-Proton, Wine-GE, UMU |
| **Run ALL emulators on ONE exe** | Combined mode launches one `.exe` under all backends simultaneously |
| **Bottles** | Isolated Windows prefixes (`~/.wineplus/bottles/`) |
| **Store** | Download runtimes (GE-Proton, Wine-GE, UMU) in parallel |
| **Fast downloads** | 2-connection parallel downloading |
| **Download bar** | Real-time progress bar in the Store GUI |
| **`wine+ downloadall`** | Download everything in one command |
| **DirectX 9.0c DLLs** | 39 DLLs placed directly — no installer needed |
| **VC++ DLLs** | 11 DLLs placed directly — no installer needed |
| **.NET support** | Via winetricks (`wine+ downloadall`) |
| **Pretend as Steam Proton** | Makes apps think they run under Steam Proton |
| **Script & MSI support** | `.bat`/`.cmd` via `cmd /c`, `.msi` via `msiexec` |
| **Auto screen resolution** | Window sizes to 90% of your screen |
| **Settings persist** | Backend, bottle, prefixes saved automatically |

---

## 🛠 Installation

### Any Linux (Universal Installer)
```bash
chmod +x install.sh
./install.sh
```

### From Source (No Install)
```bash
./wine /path/to/game.exe
./wine --gui
```

### Package Managers
- **RPM:** `sudo rpm -i wine-plus-*.rpm`
- **DEB:** `sudo dpkg -i wine-plus_*.deb`
- **Arch:** `cd packaging/arch && makepkg -si`
- **AppImage:** `chmod +x wine-plus-x86_64.AppImage && ./wine-plus-x86_64.AppImage`

---

## 📁 Files After Extraction

```
wine-plus/
├── wine                    # Launcher (run .exe files with this)
├── install.sh              # Universal installer
├── README.md               # This file
├── make_icon.py            # Wine emoji icon generator
├── wine_plus/              # Application code
│   ├── app.py              # GUI + CLI entry point
│   ├── backends.py         # Wine/Proton/UMU detection & launch
│   ├── store.py            # Runtime store (parallel downloads)
│   ├── bottles.py          # Isolated Wine prefixes
│   ├── apps.py             # Installed app registration
│   ├── config.py           # Persistent settings
│   ├── desktop.py          # .desktop + MIME integration
│   ├── fast_downloader.py  # Multi-connection fast downloads
│   ├── windows_components.py # DirectX/VC++ DLL installer
│   └── umu-run             # Bundled UMU wrapper
├── packaging/              # Build files (AppImage, RPM, DEB, Arch)
└── .github/workflows/      # Auto-builds on GitHub release
```

---

## 🎮 Usage Examples

```bash
# Launch an .exe immediately (no GUI)
./wine /home/zain/Block City.exe

# Launch with a specific backend
./wine --no-gui --backend proton /home/zain/game.exe

# Download all runtimes + components
./wine downloadall

# Open GUI (Store + Launcher)
./wine --gui

# List detected backends
./wine --list-backends

# List bottles
./wine --list-bottles
```

---

## 🍷 Microsoft Components (No Wine Installer Needed)

DirectX 9.0c and Visual C++ DLLs are downloaded directly and placed into your Wine prefix:

- `~/.wineplus/default/drive_c/windows/system32/`

No `winetricks` or Windows installer required for DirectX/VC++.

---

## 📄 License

MIT

---

**wine+** — Launch Windows `.exe` apps on Linux. One exe, one click.
