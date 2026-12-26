Name: wine-plus
Version: 1.0.0
Release: 1%{?dist}
Summary: Windows emulator launcher - Wine, Proton and UMU
License: MIT
URL: https://github.com/zain/wine-plus
Source0: %{name}-%{version}.tar.gz
BuildArch: noarch
Requires: python3
Requires: python3-gobject
Requires: gtk4
Requires: wine

%description
wine+ is a desktop launcher for Windows .exe applications on Linux.
It runs them through Wine, Proton, or UMU, with isolated bottles
(Wine prefixes) and a store to install more emulator runtimes.

Features:
- Launcher: pick a .exe, choose a runtime (Wine / Proton / UMU) and a bottle, then run
- Bottles: isolated Windows prefixes stored in ~/.local/share/wineplus/bottles/
- Store: download and install additional Wine/Proton/UMU runtimes from GitHub releases
- Installed apps: register setup.exe-installed programs with their own .desktop files
- Open with: right-click any .exe in your file manager -> Open with -> wine+

%prep
%setup -q

%build
# No compilation needed for Python script

%install
mkdir -p %{buildroot}%{_bindir}
mkdir -p %{buildroot}%{_datadir}/applications
mkdir -p %{buildroot}%{_datadir}/icons/hicolor/{16x16,32x32,48x48,64x64,128x128,256x256,512x512,scalable}/apps

# Install the launcher
install -m 755 wine %{buildroot}%{_bindir}/wine+

# Install the Python module - must be in /usr/bin/wine_plus/ so the launcher finds it
mkdir -p %{buildroot}%{_bindir}/wine_plus
cp -r wine_plus/* %{buildroot}%{_bindir}/wine_plus/
chmod -R 755 %{buildroot}%{_bindir}/wine_plus/

# Install .desktop file
install -m 644 packaging/desktop/wine-plus.desktop %{buildroot}%{_datadir}/applications/

# Install icons
for size in 16x16 32x32 48x48 64x64 128x128 256x256 512x512 scalable; do
    install -m 644 packaging/icons/wine-plus-${size}.png %{buildroot}%{_datadir}/icons/hicolor/${size}/apps/wine-plus.png 2>/dev/null || true
done
install -m 644 packaging/icons/wine-plus-scalable.png %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/wine-plus.png 2>/dev/null || true

# Install icon theme index
install -m 644 packaging/icons/index.theme %{buildroot}%{_datadir}/icons/hicolor/index.theme

%post
touch --no-create %{_datadir}/icons/hicolor &>/dev/null || :
update-desktop-database %{_datadir}/applications &>/dev/null || :
update-mime-database %{_datadir}/mime &>/dev/null || :
gtk-update-icon-cache %{_datadir}/icons/hicolor &>/dev/null || :

%postun
touch --no-create %{_datadir}/icons/hicolor &>/dev/null || :
update-desktop-database %{_datadir}/applications &>/dev/null || :
gtk-update-icon-cache %{_datadir}/icons/hicolor &>/dev/null || :

%files
%{_bindir}/wine+
%{_bindir}/wine_plus/
%{_datadir}/applications/wine-plus.desktop
%{_datadir}/icons/hicolor/*/apps/wine-plus.png
%{_datadir}/icons/hicolor/index.theme

%changelog
* Thu Dec 25 2026 wine+ <wine+@local> 1.0.0-1
- Initial release
