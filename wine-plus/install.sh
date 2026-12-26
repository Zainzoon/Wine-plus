#!/usr/bin/env bash
# wine+ Universal Installer - works on any Linux distribution
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_PREFIX="${WINE_PLUS_PREFIX:-$HOME/.local}"

echo "=========================================="
echo "  wine+ Universal Installer"
echo "=========================================="
echo ""

# Detect distro
if [ -f /etc/os-release ]; then
    . /etc/os-release
    DISTRO=$ID
else
    DISTRO="unknown"
fi

echo "Detected distribution: $DISTRO"
echo "Install prefix: $INSTALL_PREFIX"
echo ""

# Check dependencies
echo "Checking dependencies..."
MISSING=0
for cmd in python3 gtk4-update-icon-cache update-desktop-database; do
    if ! command -v "$cmd" &>/dev/null; then
        echo "  WARNING: $cmd not found"
        MISSING=1
    else
        echo "  OK: $cmd found"
    fi
done

if ! python3 -c "import gi; gi.require_version('Gtk','4.0')" 2>/dev/null; then
    echo "  WARNING: python3-gobject (GTK4) not found"
    MISSING=1
else
    echo "  OK: python3-gobject (GTK4) found"
fi

if [ "$MISSING" -eq 1 ]; then
    echo ""
    echo "Some dependencies are missing. Install them for your distro:"
    case "$DISTRO" in
        arch|manjaro)
            echo "  sudo pacman -S python python-gobject gtk4 wine"
            ;;
        fedora|rhel|centos)
            echo "  sudo dnf install python3 python3-gobject gtk4 wine"
            ;;
        debian|ubuntu|linuxmint|pop)
            echo "  sudo apt install python3 python3-gobject gtk4 wine"
            ;;
        *)
            echo "  Please install python3, python3-gobject, gtk4, and wine manually"
            ;;
    esac
    echo ""
    read -p "Continue anyway? (y/N) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# Install files
echo ""
echo "Installing wine+..."

# Create directories
mkdir -p "$INSTALL_PREFIX/bin"
mkdir -p "$INSTALL_PREFIX/share/applications"
mkdir -p "$INSTALL_PREFIX/share/icons/hicolor"
mkdir -p "$INSTALL_PREFIX/share/wineplus/wine_plus"

# Install launcher
install -m 755 "$APP_DIR/wine" "$INSTALL_PREFIX/bin/wine+"
echo "  Installed: $INSTALL_PREFIX/bin/wine+"

# Install Python module
cp -r "$APP_DIR/wine_plus/"* "$INSTALL_PREFIX/share/wineplus/wine_plus/"
chmod -R 755 "$INSTALL_PREFIX/share/wineplus/wine_plus/"
echo "  Installed: $INSTALL_PREFIX/share/wineplus/wine_plus/"

# Create symlink so launcher finds the module
if [ "$INSTALL_PREFIX" != "/usr" ]; then
    mkdir -p "$INSTALL_PREFIX/bin/wine_plus"
    cp -r "$APP_DIR/wine_plus/"* "$INSTALL_PREFIX/bin/wine_plus/"
    chmod -R 755 "$INSTALL_PREFIX/bin/wine_plus/"
    echo "  Installed: $INSTALL_PREFIX/bin/wine_plus/ (symlink path)"
fi

# Install .desktop file
install -m 644 "$APP_DIR/packaging/desktop/wine-plus.desktop" \
    "$INSTALL_PREFIX/share/applications/wine-plus.desktop"
echo "  Installed: $INSTALL_PREFIX/share/applications/wine-plus.desktop"

# Install icons
for size in 16x16 32x32 48x48 64x64 128x128 256x256 512x512 scalable; do
    if [ -f "$APP_DIR/packaging/icons/wine-plus-${size}.png" ]; then
        mkdir -p "$INSTALL_PREFIX/share/icons/hicolor/$size/apps"
        install -m 644 "$APP_DIR/packaging/icons/wine-plus-${size}.png" \
            "$INSTALL_PREFIX/share/icons/hicolor/$size/apps/wine-plus.png"
    fi
done
install -m 644 "$APP_DIR/packaging/icons/wine-plus-scalable.png" \
    "$INSTALL_PREFIX/share/icons/hicolor/scalable/apps/wine-plus.png" 2>/dev/null || true
install -m 644 "$APP_DIR/packaging/icons/index.theme" \
    "$INSTALL_PREFIX/share/icons/hicolor/index.theme" 2>/dev/null || true
echo "  Installed: icons"

# Update caches
if command -v update-desktop-database &>/dev/null; then
    update-desktop-database "$INSTALL_PREFIX/share/applications" 2>/dev/null || true
fi
if command -v update-mime-database &>/dev/null; then
    update-mime-database "$INSTALL_PREFIX/share/mime" 2>/dev/null || true
fi
if command -v gtk-update-icon-cache &>/dev/null; then
    gtk-update-icon-cache -f "$INSTALL_PREFIX/share/icons/hicolor" 2>/dev/null || true
fi

# Set .exe default handler
if command -v xdg-mime &>/dev/null; then
    xdg-mime default wine-plus.desktop application/x-ms-dos-executable 2>/dev/null || true
fi

# Add to PATH if not already
if ! echo "$PATH" | grep -q "$INSTALL_PREFIX/bin"; then
    echo ""
    echo "Adding $INSTALL_PREFIX/bin to PATH in ~/.profile"
    echo "export PATH=\"$INSTALL_PREFIX/bin:\$PATH\"" >> ~/.profile
fi

echo ""
echo "=========================================="
echo "  wine+ installed successfully!"
echo "=========================================="
echo ""
echo "Usage:"
echo "  wine+ /path/to/game.exe    # Direct launch (no GUI)"
echo "  wine+ --gui                # Open GUI (Store + Launcher)"
echo "  Right-click .exe -> Open with -> wine+"
echo ""
echo "Restart your shell or log out/in for PATH changes to take effect."
echo ""
