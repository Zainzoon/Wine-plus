"""wine+ — GTK4 app: store + launcher for Wine, Proton and UMU."""
from __future__ import annotations

import os
import subprocess
import sys
import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gio, GLib, Gdk

from .backends import (
    Backend,
    detect_backends,
    launch_backend,
    scan_runtime_backends,
)
from .bottles import Bottle, BottleApp, create_bottle, delete_bottle, list_bottles, save_bottle
from .config import Config
from .desktop import install_desktop_integration, is_installed
from .store import RUNTIMES_DIR, RuntimeSource, find_asset, install_runtime, install_runtimes, load_catalog, save_catalog
from .apps import register_app, scan_exes_in_bottle, remove_desktop_for_app, install_desktop_database

APP_ID = "com.wineplus.app"
STORE_PAGE = "store"
LAUNCHER_PAGE = "launcher"


def _clear_box(box):
    """Remove all children from a Gtk.Box (GTK4 has no get_children)."""
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


def _find_backend(backends: list[Backend], backend_id: str) -> Backend | None:
    for b in backends:
        if b.id == backend_id:
            return b
    return None


# --------------------------------------------------------------------------- Launcher page
class LauncherPage(Gtk.Box):
    def __init__(self, app: "WinePlusApp"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app = app
        self.proc: threading.Thread | None = None
        self._stop_requested = False
        self.selected_backend: Backend | None = None
        self.selected_bottle: Bottle | None = None
        self._saved_bottle_id: str | None = self.app.config.selected_bottle

        self._build_ui()
        self._refresh()

    def _build_ui(self):
        root = self
        root.set_margin_top(6)
        root.set_margin_bottom(6)
        root.set_margin_start(6)
        root.set_margin_end(6)

        # Header
        hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        hb.set_halign(Gtk.Align.FILL)
        title = Gtk.Label(label="wine+ · launcher", xalign=0)
        title.set_css_classes(["title"])
        hb.append(title)
        hb.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        back = Gtk.Button(label="← Store")
        back.connect("clicked", lambda _b: self.app.show_store())
        hb.append(back)
        hb.append(Gtk.Box(hexpand=True))
        install_btn = Gtk.Button(label="Register 'Open with'")
        install_btn.connect("clicked", lambda _b: self.app.install_desktop())
        hb.append(install_btn)
        about_btn = Gtk.Button(label="About")
        about_btn.connect("clicked", lambda _b: self.app.show_about())
        hb.append(about_btn)
        root.append(hb)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        root.append(scrolled)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        content.set_margin_start(14)
        content.set_margin_end(14)
        scrolled.set_child(content)

        # Backend/runtime selection
        be_frame = Gtk.Frame()
        be_frame.set_label("Emulator runtime / backend")
        be_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        be_box.set_margin_top(10)
        be_box.set_margin_bottom(10)
        be_box.set_margin_start(12)
        be_box.set_margin_end(12)
        be_frame.set_child(be_box)
        content.append(be_box if False else be_frame)
        self.be_box = be_box

        # Bottle selection
        bo_frame = Gtk.Frame()
        bo_frame.set_label("Bottle (Wine prefix)")
        bo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        bo_box.set_margin_top(10)
        bo_box.set_margin_bottom(10)
        bo_box.set_margin_start(12)
        bo_box.set_margin_end(12)
        bo_frame.set_child(bo_box)
        content.append(bo_frame)
        self.bo_box = bo_box

        bottle_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.bottle_dropdown = Gtk.DropDown()
        self.bottle_dropdown.set_hexpand(True)
        self.bottle_dropdown.connect("notify::selected", self._on_bottle_changed)
        bottle_row.append(Gtk.Label(label="Bottle:", xalign=0))
        bottle_row.append(self.bottle_dropdown)
        new_bottle_btn = Gtk.Button(label="New bottle…")
        new_bottle_btn.connect("clicked", lambda _b: self.app.create_bottle_prompt())
        bottle_row.append(new_bottle_btn)
        bo_box.append(bottle_row)

        # Executable
        exe_frame = Gtk.Frame()
        exe_frame.set_label("Windows application (.exe)")
        exe_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        exe_box.set_margin_top(10)
        exe_box.set_margin_bottom(10)
        exe_box.set_margin_start(12)
        exe_box.set_margin_end(12)
        exe_frame.set_child(exe_box)
        content.append(exe_frame)

        exe_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.exe_entry = Gtk.Entry()
        self.exe_entry.set_hexpand(True)
        self.exe_entry.set_placeholder_text("Select a .exe file…")
        self.exe_entry.connect("changed", lambda _e: self._clear_status())
        exe_row.append(self.exe_entry)
        browse_btn = Gtk.Button(label="Browse…")
        browse_btn.connect("clicked", lambda _b: self._on_browse())
        exe_row.append(browse_btn)
        exe_box.append(exe_row)

        hint = Gtk.Label(
            label="Tip: right-click any .exe in your file manager ▸ 'Open with ▸ wine+'.",
            xalign=0,
        )
        hint.set_css_classes(["caption"])
        hint.set_wrap(True)
        exe_box.append(hint)

        # Options
        opt_frame = Gtk.Frame()
        opt_frame.set_label("Options")
        opt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        opt_box.set_margin_top(10)
        opt_box.set_margin_bottom(10)
        opt_box.set_margin_start(12)
        opt_box.set_margin_end(12)
        opt_frame.set_child(opt_box)
        content.append(opt_frame)

        prefix_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prefix_label = Gtk.Label(label="Prefix:", xalign=0)
        prefix_label.set_width_chars(10)
        self.prefix_entry = Gtk.Entry()
        self.prefix_entry.set_hexpand(True)
        self.prefix_entry.set_placeholder_text("prefix path")
        prefix_row.append(prefix_label)
        prefix_row.append(self.prefix_entry)
        opt_box.append(prefix_row)

        args_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        args_label = Gtk.Label(label="Extra args:", xalign=0)
        args_label.set_width_chars(10)
        self.args_entry = Gtk.Entry()
        self.args_entry.set_hexpand(True)
        self.args_entry.set_placeholder_text("arguments passed to the .exe")
        args_row.append(args_label)
        args_row.append(self.args_entry)
        opt_box.append(args_row)

        # Run-all-emus mode: launch the ONE selected .exe under ALL emulators at once.
        self.run_all_cb = Gtk.CheckButton(label="Run this ONE .exe under ALL emulators (Wine + Proton + UMU together)")
        self.run_all_cb.set_tooltip_text("Launch the same .exe under every detected backend simultaneously")
        self.run_all_cb.set_active(self.app.config.run_all_emulators)
        self.run_all_cb.connect(
            "toggled",
            lambda _b: (
                self.app.config.set_run_all_emulators(self.run_all_cb.get_active()),
                self._refresh_backends(),
            ),
        )
        opt_box.append(self.run_all_cb)

        # Pretend as Steam Proton: make wine+ act like Steam's Proton layer.
        self.proton_shim_cb = Gtk.CheckButton(label="Pretend as Steam Proton")
        self.proton_shim_cb.set_tooltip_text(
            "Set Proton-compatible env vars so the .exe thinks it's running under Steam Proton"
        )
        self.proton_shim_cb.set_active(self.app.config.pretend_steam_proton)
        self.proton_shim_cb.connect("toggled", lambda _b: self.app.config.set_pretend_steam_proton(self.proton_shim_cb.get_active()))
        opt_box.append(self.proton_shim_cb)

        shim_btn = Gtk.Button(label="Install 'proton' shim → ~/.local/bin/proton")
        shim_btn.set_tooltip_text(
            "Create a 'proton' wrapper that redirects to wine+, so Steam uses wine+ instead of real Proton"
        )
        shim_btn.connect("clicked", lambda _b: self._on_install_proton_shim())
        opt_box.append(shim_btn)

        # Actions
        action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.run_button = Gtk.Button(label="Run")
        self.run_button.set_css_classes(["suggested-action"])
        self.run_button.set_hexpand(True)
        self.run_button.connect("clicked", lambda _b: self._on_run())
        action_box.append(self.run_button)

        self.kill_button = Gtk.Button(label="Kill")
        self.kill_button.set_sensitive(False)
        self.kill_button.connect("clicked", lambda _b: self._on_kill())
        action_box.append(self.kill_button)

        self.detach_cb = Gtk.CheckButton(label="Detach (don't wait for app to close)")
        self.detach_cb.set_active(True)
        action_box.append(self.detach_cb)
        content.append(action_box)

        # Register app after setup
        reg_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.scan_btn = Gtk.Button(label="Scan bottle for installed .exe")
        self.scan_btn.set_sensitive(False)
        self.scan_btn.connect("clicked", lambda _b: self._on_scan())
        reg_box.append(self.scan_btn)
        reg_box.append(Gtk.Box(hexpand=True))
        self.reg_btn = Gtk.Button(label="Register this .exe as installed app")
        self.reg_btn.set_sensitive(False)
        self.reg_btn.connect("clicked", lambda _b: self._on_register())
        reg_box.append(self.reg_btn)
        content.append(reg_box)

        # Log
        log_frame = Gtk.Frame()
        log_frame.set_label("Output")
        log_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        log_box.set_margin_top(10)
        log_box.set_margin_bottom(10)
        log_box.set_margin_start(12)
        log_box.set_margin_end(12)
        log_frame.set_child(log_box)
        content.append(log_frame)

        self.log_text = Gtk.TextView()
        self.log_text.set_editable(False)
        self.log_text.set_monospace(True)
        self.log_text.set_vexpand(True)
        self.log_text.set_buffer(Gtk.TextBuffer())
        log_scroll = Gtk.ScrolledWindow()
        log_scroll.set_child(self.log_text)
        log_scroll.set_vexpand(True)
        log_box.append(log_scroll)

        clear_btn = Gtk.Button(label="Clear log")
        clear_btn.set_halign(Gtk.Align.END)
        clear_btn.connect("clicked", lambda _b: self.log_text.get_buffer().set_text(""))
        log_box.append(clear_btn)

        self.status = Gtk.Label(label="Ready", xalign=0)
        self.status.set_css_classes(["caption"])
        root.append(self.status)

        self._apply_css()

    def _apply_css(self):
        css = b"""
        frame { border: 1px solid alpha(#ffffff, 0.12); border-radius: 8px; padding: 8px; }
        label.caption { font-size: 0.9em; opacity: 0.75; }
        label.title { font-size: 1.1em; font-weight: bold; }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _refresh(self):
        self._refresh_backends()
        self._refresh_bottles()

    def _refresh_backends(self):
        _clear_box(self.be_box)

        backends = self.app.backends
        run_all = self.run_all_cb.get_active()

        if not backends:
            info = Gtk.Label(
                label="No emulator runtime found. Go to the Store to install Wine, Proton or UMU.",
                xalign=0,
            )
            info.set_wrap(True)
            info.set_css_classes(["caption"])
            self.be_box.append(info)
            self.selected_backend = None
        elif run_all:
            # Show ONE combined option instead of 3 separate backends.
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            radio = Gtk.CheckButton.new_with_label("All Emulators (Combined)")
            radio.set_active(True)
            radio.set_sensitive(False)  # locked when combined mode is on
            row.append(radio)
            label = Gtk.Label(
                label="Wine + Proton + UMU → launches ONE exe with combined environment",
                xalign=0,
            )
            label.set_hexpand(True)
            label.set_css_classes(["caption"])
            row.append(label)
            self.be_box.append(row)
            self.selected_backend = backends[0]  # primary backend for launch
            self.app.selected_backend = self.selected_backend
        else:
            self.selected_backend = self.app.selected_backend
            if not _find_backend(backends, self.selected_backend.id):
                self.selected_backend = backends[0]
                self.app.selected_backend = self.selected_backend
            radio_group = None
            for b in backends:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                radio = Gtk.CheckButton.new_with_label(b.name)
                if radio_group is None:
                    radio_group = radio
                else:
                    radio.set_group(radio_group)
                radio.set_active(b.id == self.selected_backend.id)
                radio.connect("toggled", lambda r, backend=b: self._on_backend_toggled(r, backend))
                row.append(radio)
                label = Gtk.Label(label=b.name, xalign=0)
                label.set_markup(f"<b>{b.name}</b>")
                label.set_hexpand(True)
                row.append(label)
                hint = Gtk.Label(label=f"({b.hint})", xalign=0)
                hint.set_css_classes(["caption"])
                row.append(hint)
                self.be_box.append(row)
        self.run_button.set_sensitive(True)
        self._update_prefix_entry()

    def _on_backend_toggled(self, radio, backend):
        if radio.get_active():
            self.selected_backend = backend
            self.app.selected_backend = backend
            self.app.config.set_default_backend(backend.id)
            self._update_prefix_entry()
            self._set_status(f"Runtime: {backend.name}")

    def _refresh_bottles(self):
        self.bottles = list_bottles()
        model = Gtk.StringList.new([b.id for b in self.bottles])
        self.bottle_dropdown.set_model(model)
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", self._bottle_row_setup)
        factory.connect("bind", self._bottle_row_bind)
        self.bottle_dropdown.set_factory(factory)

        if self.bottles:
            selected = self.selected_bottle
            # Restore saved bottle by ID if available.
            if not selected and self._saved_bottle_id:
                selected = next((b for b in self.bottles if b.id == self._saved_bottle_id), None)
            if not selected or not any(b.id == selected.id for b in self.bottles):
                selected = self.bottles[0]
            self.selected_bottle = selected
            idx = self.bottles.index(selected)
            self.bottle_dropdown.set_selected(idx)
        else:
            self.selected_bottle = None
            self.bottle_dropdown.set_selected(Gtk.INVALID_LIST_POSITION)
        self._update_prefix_entry()
        self.scan_btn.set_sensitive(self.selected_bottle is not None)

    def _bottle_row_setup(self, factory, item):
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        label = Gtk.Label(xalign=0)
        row.append(label)
        item.set_child(row)

    def _bottle_row_bind(self, factory, item):
        row = item.get_child()
        label = row.get_first_child()
        str_obj = item.get_item()
        bid = str_obj.get_string() if str_obj is not None else ""
        b = next((x for x in self.bottles if x.id == bid), None)
        label.set_text(b.name if b else bid)
        if b and b == self.selected_bottle:
            row.set_css_classes(["selected-row"])
        else:
            row.set_css_classes([])

    def _on_bottle_changed(self, drop, _pspec):
        idx = drop.get_selected()
        if idx == Gtk.INVALID_LIST_POSITION:
            self.selected_bottle = None
        else:
            self.selected_bottle = self.bottles[idx]
        self.app.config.set_selected_bottle(
            self.selected_bottle.id if self.selected_bottle else None
        )
        self._update_prefix_entry()
        self.scan_btn.set_sensitive(self.selected_bottle is not None)
        if self.selected_bottle:
            self._set_status(f"Bottle: {self.selected_bottle.name}")

    def _update_prefix_entry(self):
        default = self.selected_backend.default_prefix if self.selected_backend else "~/.wineplus/default"
        if self.selected_bottle:
            prefix = self.selected_bottle.prefix
        else:
            prefix = self.app.config.prefix_for(
                self.selected_backend.id if self.selected_backend else "default", default
            )
        self.prefix_entry.set_text(prefix)

    def _on_browse(self):
        dialog = Gtk.FileDialog()
        filter_ = Gtk.FileFilter()
        filter_.set_name("Windows executables")
        filter_.add_pattern("*.exe")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(filter_)
        dialog.set_filters(filters)
        dialog.open(self.get_root(), None, lambda d, res: self._on_browse_finished(d, res))

    def _on_browse_finished(self, dialog, res):
        try:
            file = dialog.open_finish(res)
        except Exception:
            return
        if file:
            self.exe_entry.set_text(file.get_path())

    def _on_run(self):
        exe_path = self.exe_entry.get_text().strip()
        if not exe_path:
            self._set_status("Select a .exe file.", error=True)
            return
        if not os.path.isfile(exe_path):
            self._set_status(f"Not a file: {exe_path}", error=True)
            return

        run_all = self.run_all_cb.get_active()
        backends = self.app.backends

        if run_all:
            if not backends:
                self._set_status("No backends available to combine.", error=True)
                return
            # ALL emulators combined into ONE backend → ONE exe
            targets = backends
            mode_label = " + ".join(b.name for b in targets) + " → ONE exe"
        else:
            if not self.selected_backend:
                self._set_status("No runtime selected.", error=True)
                return
            targets = [self.selected_backend]
            mode_label = self.selected_backend.name

        prefix = self.prefix_entry.get_text().strip()
        extra = [a for a in self.args_entry.get_text().split() if a]
        detach = self.detach_cb.get_active()

        # Save prefix/bottle defaults.
        if self.selected_bottle:
            for b in targets:
                self.app.config.set_prefix(b.id, self.selected_bottle.prefix)
        elif prefix:
            for b in targets:
                self.app.config.set_prefix(b.id, prefix)
        if targets:
            self.app.config.set_default_backend(targets[0].id)

        self.run_button.set_sensitive(False)
        self.kill_button.set_sensitive(True)
        self.reg_btn.set_sensitive(False)
        self._stop_requested = False
        self.log_text.get_buffer().set_text("")
        self._set_status(f"Launching {mode_label}…")

        def worker():
            # Pick ONE prefix for the single process.
            if self.selected_bottle:
                pfx = self.selected_bottle.prefix
            elif prefix:
                pfx = prefix
            else:
                pfx = targets[0].default_prefix

            # Build combined environment from ALL backends (merged into one).
            env = os.environ.copy()
            for b in targets:
                env.update(b.env or {})
            # Proton/Steam compat vars.
            env["STEAM_COMPAT_DATA_PATH"] = pfx
            env["STEAM_COMPAT_INSTALL_PATH"] = os.path.dirname(exe_path)
            env["STEAM_COMPAT_CLIENT_INSTALL_PATH"] = os.path.expanduser(
                "~/.steam/root"
            )
            env["WINEPREFIX"] = pfx
            env.setdefault("WINEARCH", "win64")
            if self.proton_shim_cb.get_active():
                env["SteamAppId"] = os.path.splitext(os.path.basename(exe_path))[0]
                env.setdefault("PROTON_VER", "wineplus")
                env.setdefault("PROTON", "1")

            # Use the first backend's executable to launch the single exe.
            primary = targets[0]
            cmd = [primary.executable] + primary.launch_args + [exe_path] + extra

            print(f"[wine+] {' '.join(cmd)}", flush=True)
            try:
                proc = subprocess.Popen(
                    cmd,
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                if detach:
                    GLib.idle_add(
                        self._on_launch_done,
                        0,
                        f"Launched ONE exe via {mode_label} (PID {proc.pid}, detached).",
                    )
                    return
                assert proc.stdout is not None
                for line in proc.stdout:
                    if self._stop_requested:
                        break
                    GLib.idle_add(self._append_log, line)
                rc = proc.wait()
                if not self._stop_requested:
                    GLib.idle_add(
                        self._on_launch_done,
                        rc,
                        f"ONE exe finished via {mode_label} (exit {rc}).",
                    )
            except Exception as exc:  # noqa: BLE001
                GLib.idle_add(self._on_launch_failed, str(exc))

        self.proc = threading.Thread(target=worker, daemon=True)
        self.proc.start()

    def _on_kill(self):
        self._stop_requested = True
        self.kill_button.set_sensitive(False)
        self._set_status("Stop requested…")

    def _on_install_proton_shim(self):
        """Create ~/.local/bin/proton wrapper that redirects to wine+."""
        import stat
        shim_dir = os.path.expanduser("~/.local/bin")
        os.makedirs(shim_dir, exist_ok=True)
        shim_path = os.path.join(shim_dir, "proton")
        launcher = os.path.abspath(__file__)
        shim_content = f"""#!/usr/bin/env bash
# wine+ Proton shim — redirects Steam Proton calls to wine+
set -euo pipefail
WINE_PLUS="{launcher}"
# Steam often calls: proton run <exe> [args]
if [ "${{1:-}}" = "run" ]; then
    shift
    exec "$WINE_PLUS" --no-gui --backend proton "$@"
fi
exec "$WINE_PLUS" --no-gui --backend proton "$@"
"""
        with open(shim_path, "w", encoding="utf-8") as f:
            f.write(shim_content)
        os.chmod(shim_path, os.stat(shim_path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self._set_status(f"Installed Proton shim at {shim_path}")
        dialog = Gtk.MessageDialog(
            transient_for=self.get_root(),
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text="Proton shim installed",
            secondary_message=(
                f"Created {shim_path}\n\n"
                "Steam will now use wine+ instead of real Proton. "
                "Make sure ~/.local/bin is on your PATH and restart Steam."
            ),
        )
        dialog.connect("response", lambda d, r: d.destroy())
        dialog.show()

    def _on_scan(self):
        if not self.selected_bottle:
            return
        self._set_status("Scanning bottle for .exe files…")
        exes = scan_exes_in_bottle(self.selected_bottle)
        self._scan_exes = exes
        dialog = Gtk.Dialog(title="Install .exe found in bottle", transient_for=self.get_root())
        dialog.set_default_size(600, 400)
        box = dialog.get_content_area()
        label = Gtk.Label(label=f"Found {len(exes)} executable(s) in '{self.selected_bottle.name}':")
        label.set_xalign(0)
        box.append(label)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        listbox = Gtk.ListBox()
        scrolled.set_child(listbox)
        box.append(scrolled)

        def on_install(_btn, exe_path, name):
            if self.selected_bottle:
                app = register_app(self.selected_bottle, exe_path, name)
                self._set_status(f"Registered '{app.name}'.")
                install_desktop_database()
            dialog.destroy()

        for name, path in exes:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=name, xalign=0)
            lbl.set_hexpand(True)
            row.append(lbl)
            btn = Gtk.Button(label="Install")
            btn.connect("clicked", on_install, path, name)
            row.append(btn)
            listbox.append(row)

        close_btn = Gtk.Button(label="Close")
        close_btn.connect("clicked", lambda b: dialog.destroy())
        box.append(close_btn)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        dialog.show()

    def _on_register(self):
        exe_path = self.exe_entry.get_text().strip()
        if not exe_path or not self.selected_bottle:
            return
        name = os.path.splitext(os.path.basename(exe_path))[0]
        # Resolve to bottle-relative if inside prefix.
        register_app(self.selected_bottle, exe_path, name)
        self._set_status(f"Registered '{name}' as an installed app.")
        install_desktop_database()
        self.reg_btn.set_sensitive(False)

    def _on_launch_failed(self, message):
        self.run_button.set_sensitive(True)
        self.kill_button.set_sensitive(False)
        self._set_status(f"Failed: {message}", error=True)
        self._append_log(f"ERROR: {message}\n")

    def _on_launch_done(self, returncode, extra):
        self.run_button.set_sensitive(True)
        self.kill_button.set_sensitive(False)
        self.reg_btn.set_sensitive(True)
        self._set_status(extra or f"Finished with exit code {returncode}.")
        if self.selected_bottle:
            self.scan_btn.set_sensitive(True)

    def _append_log(self, text):
        buf = self.log_text.get_buffer()
        end = buf.get_end_iter()
        buf.insert(end, text)
        mark = buf.create_mark(None, end, left_gravity=False)
        self.log_text.scroll_to_mark(mark, 0.0, True, 1.0, 0.0)
        buf.delete_mark(mark)
        return False

    def _set_status(self, message, error=False):
        self.status.set_text(message)
        self.status.set_css_classes(["caption", "error"] if error else ["caption"])

    def _clear_status(self):
        self._set_status("")

    def prefill_exe(self, path):
        self.exe_entry.set_text(path)
        self._set_status(f"Loaded: {path}")

    def get_root(self):
        win = self
        while not isinstance(win, Gtk.Window):
            win = win.get_parent()
        return win

# --------------------------------------------------------------------------- Store page
class StorePage(Gtk.Box):
    def __init__(self, app: "WinePlusApp"):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.app = app
        self._build_ui()
        self._refresh()

    def _build_ui(self):
        root = self
        root.set_margin_top(6)
        root.set_margin_bottom(6)
        root.set_margin_start(6)
        root.set_margin_end(6)

        hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        title = Gtk.Label(label="wine+ · store", xalign=0)
        title.set_css_classes(["title"])
        hb.append(title)
        hb.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        launch_btn = Gtk.Button(label="Launcher →")
        launch_btn.connect("clicked", lambda _b: self.app.show_launcher())
        hb.append(launch_btn)
        hb.append(Gtk.Box(hexpand=True))
        refresh_btn = Gtk.Button(label="Refresh")
        refresh_btn.connect("clicked", lambda _b: self._refresh())
        hb.append(refresh_btn)
        root.append(hb)

        # Global download progress bar
        self.dl_progress = Gtk.ProgressBar()
        self.dl_progress.set_show_text(True)
        self.dl_progress.set_text("Ready")
        self.dl_progress.set_hexpand(True)
        self.dl_progress.set_margin_start(6)
        self.dl_progress.set_margin_end(6)
        root.append(self.dl_progress)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_hexpand(True)
        scrolled.set_vexpand(True)
        root.append(scrolled)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_top(10)
        content.set_margin_bottom(10)
        content.set_margin_start(14)
        content.set_margin_end(14)
        scrolled.set_child(content)

        # Runtimes
        rt_frame = Gtk.Frame()
        rt_frame.set_label("Emulator runtimes")
        rt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        rt_box.set_margin_top(10)
        rt_box.set_margin_bottom(10)
        rt_box.set_margin_start(12)
        rt_box.set_margin_end(12)
        rt_frame.set_child(rt_box)
        content.append(rt_frame)
        self.rt_box = rt_box

        rt_hint = Gtk.Label(
            label="Download and install Wine / Proton / UMU runtimes from GitHub releases. "
                  "Check the ones you want, then click 'Install selected' to download them in parallel.",
            xalign=0,
        )
        rt_hint.set_css_classes(["caption"])
        rt_hint.set_wrap(True)
        rt_box.append(rt_hint)

        # Select / install controls
        ctrl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.select_all_cb = Gtk.CheckButton(label="Select all")
        self.select_all_cb.connect("toggled", self._on_select_all_toggled)
        ctrl_row.append(self.select_all_cb)
        ctrl_row.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        install_sel_btn = Gtk.Button(label="Install selected")
        install_sel_btn.set_css_classes(["suggested-action"])
        install_sel_btn.connect("clicked", lambda _b: self._install_selected_runtimes())
        ctrl_row.append(install_sel_btn)
        install_all_btn = Gtk.Button(label="Install all runtimes + .NET")
        install_all_btn.set_css_classes(["suggested-action"])
        install_all_btn.connect("clicked", lambda _b: self._install_all_runtimes())
        ctrl_row.append(install_all_btn)
        ctrl_row.append(Gtk.Box(hexpand=True))
        refresh_btn2 = Gtk.Button(label="Refresh")
        refresh_btn2.connect("clicked", lambda _b: self._refresh_runtimes())
        ctrl_row.append(refresh_btn2)
        rt_box.append(ctrl_row)

        self.runtime_rows: dict[str, dict] = {}

        # Bottles
        bo_frame = Gtk.Frame()
        bo_frame.set_label("Bottles (isolated Windows prefixes)")
        bo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        bo_box.set_margin_top(10)
        bo_box.set_margin_bottom(10)
        bo_box.set_margin_start(12)
        bo_box.set_margin_end(12)
        bo_frame.set_child(bo_box)
        content.append(bo_frame)
        self.bo_box = bo_box

        bo_new_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.bottle_name_entry = Gtk.Entry()
        self.bottle_name_entry.set_placeholder_text("bottle name…")
        self.bottle_name_entry.set_hexpand(True)
        bo_new_row.append(self.bottle_name_entry)
        new_btn = Gtk.Button(label="Create bottle")
        new_btn.connect("clicked", lambda _b: self._on_create_bottle())
        bo_new_row.append(new_btn)
        bo_box.append(bo_new_row)

        self.bottle_list_box = Gtk.ListBox()
        bo_box.append(self.bottle_list_box)

        # Installed apps
        ap_frame = Gtk.Frame()
        ap_frame.set_label("Installed Windows apps")
        ap_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        ap_box.set_margin_top(10)
        ap_box.set_margin_bottom(10)
        ap_box.set_margin_start(12)
        ap_box.set_margin_end(12)
        ap_frame.set_child(ap_box)
        content.append(ap_frame)
        self.app_list_box = Gtk.ListBox()
        ap_box.append(self.app_list_box)

        self.status = Gtk.Label(label="Ready", xalign=0)
        self.status.set_css_classes(["caption"])
        root.append(self.status)

        self._apply_css()

    def _apply_css(self):
        css = b"""
        frame { border: 1px solid alpha(#ffffff, 0.12); border-radius: 8px; padding: 8px; }
        label.caption { font-size: 0.9em; opacity: 0.75; }
        label.title { font-size: 1.1em; font-weight: bold; }
        row { padding: 4px; }
        """
        provider = Gtk.CssProvider()
        provider.load_from_data(css)
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    def _refresh(self):
        self._refresh_runtimes()
        self._refresh_bottles()
        self._refresh_installed_apps()

    def _refresh_runtimes(self):
        for row in list(self.runtime_rows.values()):
            self.rt_box.remove(row["box"])
        self.runtime_rows.clear()

        catalog = load_catalog()
        self.app.catalog = catalog
        for source in catalog:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            cb = Gtk.CheckButton()
            cb.set_active(source.installed)
            cb.set_sensitive(not source.installed)
            row.append(cb)

            label = Gtk.Label(label=source.name, xalign=0)
            label.set_hexpand(True)
            row.append(label)

            ver = Gtk.Label(label=source.version or "—", xalign=0)
            ver.set_css_classes(["caption"])
            row.append(ver)

            status = Gtk.Label(label="installed" if source.installed else "not installed", xalign=0)
            status.set_css_classes(["caption"])
            row.append(status)

            btn = Gtk.Button(label="Open in store" if source.installed else "Install")
            btn.set_sensitive(not source.installed)
            btn.connect("clicked", lambda s, b=btn, src=source: self._install_runtime(b, src))
            row.append(btn)

            self.rt_box.append(row)
            self.runtime_rows[source.id] = {
                "box": row, "cb": cb, "source": source, "btn": btn,
            }

    def _on_select_all_toggled(self, cb: Gtk.CheckButton):
        active = cb.get_active()
        for info in self.runtime_rows.values():
            info["cb"].set_active(active)

    def _selected_sources(self) -> list:
        return [info["source"] for info in self.runtime_rows.values()
                if info["cb"].get_active() and not info["source"].installed]

    def _install_selected_runtimes(self):
        sources = self._selected_sources()
        if not sources:
            self._set_status("No runtimes selected to install.", error=True)
            return
        # Disable install buttons for selected.
        for info in self.runtime_rows.values():
            if info["cb"].get_active() and not info["source"].installed:
                info["btn"].set_sensitive(False)
                info["btn"].set_label("Downloading…")
        names = ", ".join(s.name for s in sources)
        self._set_status(f"Installing {len(sources)} runtime(s) in parallel: {names}…")

        def worker():
            results = install_runtimes(
                sources,
                progress=self.app._store_progress,
                max_workers=len(sources),
            )
            GLib.idle_add(self._on_selected_installed, results)

        threading.Thread(target=worker, daemon=True).start()

    def _on_selected_installed(self, results: dict):
        any_ok = False
        any_fail = False
        for source_id, result in results.items():
            info = self.runtime_rows.get(source_id)
            if not info:
                continue
            if result.startswith("ERROR:"):
                any_fail = True
                info["btn"].set_sensitive(True)
                info["btn"].set_label("Install")
                self._set_status(f"{info['source'].name} failed: {result}", error=True)
            else:
                any_ok = True
                info["source"].installed = True
                info["source"].installed_path = result
                info["cb"].set_active(True)
                info["cb"].set_sensitive(False)
                info["btn"].set_sensitive(False)
                info["btn"].set_label("Installed")
        # Refresh backends + launcher so new runtimes show up.
        self.app.backends = detect_backends(RUNTIMES_DIR)
        self.app.launcher._refresh()
        self._refresh_runtimes()
        if any_ok and any_fail:
            self._set_status("Some runtimes installed; others failed. Check status.")
        elif any_ok:
            self._set_status("Selected runtimes installed in parallel.")
        else:
            self._set_status("All selected runtimes failed to install.", error=True)

    def _install_all_runtimes(self):
        """Install every runtime in the catalog plus .NET."""
        sources = list(self.app.catalog)
        to_install = [s for s in sources if not s.installed]
        if not to_install:
            self._set_status("All runtimes already installed.", error=True)
            return
        # Disable install buttons for all.
        for info in self.runtime_rows.values():
            if not info["source"].installed:
                info["btn"].set_sensitive(False)
                info["btn"].set_label("Downloading…")
        names = ", ".join(s.name for s in to_install)
        self._set_status(f"Installing ALL runtimes + .NET in parallel: {names}…")

        def worker():
            results = install_runtimes(
                to_install,
                progress=self.app._store_progress,
                max_workers=len(to_install),
            )
            GLib.idle_add(self._on_selected_installed, results)

        threading.Thread(target=worker, daemon=True).start()


    def _refresh_bottles(self):
        self.bottle_list_box.remove_all()
        for b in list_bottles():
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label=f"{b.name} ({b.backend})", xalign=0)
            lbl.set_hexpand(True)
            row.append(lbl)
            open_btn = Gtk.Button(label="Open in launcher")
            open_btn.connect("clicked", lambda s, bid=b.id: self.app.open_bottle_in_launcher(bid))
            row.append(open_btn)
            del_btn = Gtk.Button(label="Delete")
            del_btn.connect("clicked", lambda s, bottle=b: self._delete_bottle(bottle))
            row.append(del_btn)
            wrapper = Gtk.ListBoxRow()
            wrapper.set_child(row)
            self.bottle_list_box.append(wrapper)

    def _delete_bottle(self, bottle: Bottle):
        delete_bottle(bottle)
        self._refresh_bottles()
        self._refresh_installed_apps()
        self.app.launcher._refresh_bottles()
        self._set_status(f"Deleted bottle '{bottle.name}'.")

    def _on_create_bottle(self):
        name = self.bottle_name_entry.get_text().strip()
        if not name:
            self._set_status("Enter a bottle name.", error=True)
            return
        backend = self.app.selected_backend.id if self.app.selected_backend else "wine"
        b = create_bottle(name, backend=backend)
        self.bottle_name_entry.set_text("")
        self._refresh_bottles()
        self.app.launcher._refresh_bottles()
        self._set_status(f"Bottle '{b.name}' created.")

    def _refresh_installed_apps(self):
        self.app_list_box.remove_all()
        for b in list_bottles():
            for app in b.apps:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                lbl = Gtk.Label(label=f"{app.name} [{b.name}]", xalign=0)
                lbl.set_hexpand(True)
                row.append(lbl)
                launch_btn = Gtk.Button(label="Launch")
                launch_btn.connect("clicked", lambda s, bid=b.id, exe=app.exe: self.app.launch_installed_app(bid, exe))
                row.append(launch_btn)
                wrapper = Gtk.ListBoxRow()
                wrapper.set_child(row)
                self.app_list_box.append(wrapper)

    def _set_status(self, message, error=False):
        self.status.set_text(message)
        self.status.set_css_classes(["caption", "error"] if error else ["caption"])

    def _set_dl_progress(self, fraction: float, text: str = ""):
        """Update the global download progress bar."""
        self.dl_progress.set_fraction(fraction)
        if text:
            self.dl_progress.set_text(text)
        else:
            self.dl_progress.set_text(f"{int(fraction * 100)}%")

# --------------------------------------------------------------------------- Main window
class WinePlusWindow(Gtk.ApplicationWindow):
    def __init__(self, app: "WinePlusApp"):
        super().__init__(application=app, title="wine+")
        self.app = app

        # Auto-detect screen resolution and size window to match
        try:
            display = Gdk.Display.get_default()
            monitor = display.get_monitor(0)
            geometry = monitor.get_geometry()
            screen_w = geometry.width
            screen_h = geometry.height
            # Size window to 90% of screen, but not smaller than 800x600
            win_w = max(800, int(screen_w * 0.9))
            win_h = max(600, int(screen_h * 0.9))
        except Exception:  # noqa: BLE001
            win_w, win_h = 1000, 700

        self.set_default_size(win_w, win_h)
        self.set_icon_name("wine-plus")  # android wine emoji 🍷

        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)
        self.set_child(self.stack)

        self.store_page = StorePage(app)
        self.launcher_page = LauncherPage(app)
        self.stack.add_titled(self.store_page, STORE_PAGE, "Store")
        self.stack.add_titled(self.launcher_page, LAUNCHER_PAGE, "Launcher")

        self.stack.set_visible_child_name(STORE_PAGE)

    def show_store(self):
        self.stack.set_visible_child_name(STORE_PAGE)

    def show_launcher(self):
        self.stack.set_visible_child_name(LAUNCHER_PAGE)


# --------------------------------------------------------------------------- Application
class WinePlusApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.config = Config()
        self.backends = detect_backends(RUNTIMES_DIR)
        self.selected_backend = self.backends[0] if self.backends else None
        if self.config.default_backend:
            b = _find_backend(self.backends, self.config.default_backend)
            if b:
                self.selected_backend = b
        self.catalog: list[RuntimeSource] = []
        self.catalog = load_catalog()
        self.window: WinePlusWindow | None = None
        self._prefill_exe: str | None = None
        self._prefill_bottle: str | None = None

    # ---- store-progress callback used by install_runtime ----
    def _store_progress(self, message: str):
        GLib.idle_add(self.window.store_page._set_status, message)
        # Parse percentage from messages like "Downloading X: 50%"
        try:
            if "%" in message:
                pct = int(message.split("%")[0].split()[-1])
                GLib.idle_add(
                    self.window.store_page._set_dl_progress,
                    pct / 100.0,
                    message,
                )
        except Exception:  # noqa: BLE001
            pass

    def do_activate(self):
        if not self.window:
            self.window = WinePlusWindow(self)
        self.window.present()
        if self._prefill_exe:
            self.window.show_launcher()
            self.window.launcher_page.prefill_exe(self._prefill_exe)
            if self._prefill_bottle:
                self.window.launcher_page.selected_bottle = None
                # select by id
                for i, b in enumerate(self.window.launcher_page.bottles):
                    if b.id == self._prefill_bottle:
                        self.window.launcher_page.bottle_dropdown.set_selected(i)
                        break

    def show_store(self):
        if self.window:
            self.window.show_store()

    def show_launcher(self):
        if self.window:
            self.window.show_launcher()

    def install_desktop(self):
        results = install_desktop_integration()
        ok = all(results.values())
        lines = [f"{k}: {'OK' if v else 'failed'}" for k, v in results.items()]
        self.window.launcher_page._set_status("Desktop integration: " + ("OK" if ok else "; ".join(lines)))
        dialog = Gtk.MessageDialog(
            transient_for=self.window,
            modal=True,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK,
            text="wine+ desktop integration",
            secondary_message="\n".join(lines),
        )
        dialog.connect("response", lambda d, r: d.destroy())
        dialog.show()

    def show_about(self):
        dialog = Gtk.AboutDialog()
        dialog.set_transient_for(self.window)
        dialog.set_modal(True)
        dialog.set_program_name("wine+")
        dialog.set_version("1.0.0")
        dialog.set_comments("Launch Windows .exe files with Wine, Proton or UMU")
        dialog.set_website("https://github.com/zain/wine-plus")
        dialog.connect("response", lambda d, r: d.destroy())
        dialog.show()

    def create_bottle_prompt(self):
        self.window.show_store()
        self.window.store_page._set_status("")

    def open_bottle_in_launcher(self, bottle_id: str):
        self.window.show_launcher()
        lp = self.window.launcher_page
        for i, b in enumerate(lp.bottles):
            if b.id == bottle_id:
                lp.bottle_dropdown.set_selected(i)
                lp.selected_bottle = b
                lp._set_status(f"Bottle: {b.name}")
                break

    def launch_installed_app(self, bottle_id: str, exe_rel: str):
        self.window.show_launcher()
        lp = self.window.launcher_page
        for i, b in enumerate(lp.bottles):
            if b.id == bottle_id:
                lp.bottle_dropdown.set_selected(i)
                lp.selected_bottle = b
                break
        exe_path = os.path.join(lp.selected_bottle.prefix, exe_rel)
        lp.exe_entry.set_text(exe_path)
        lp._set_status(f"Loaded installed app: {exe_rel}")
        lp.run_button.set_sensitive(True)

    def run_headless(self, exe_path: str, bottle_id: str | None = None,
                     detach: bool = False) -> int:
        if not os.path.isfile(exe_path):
            print(f"wine+: not a file: {exe_path}", file=sys.stderr)
            return 1
        if not self.selected_backend:
            print("wine+: no emulator backend found. Install wine, proton or umu-run.", file=sys.stderr)
            return 1
        if bottle_id:
            bottle = next((b for b in list_bottles() if b.id == bottle_id), None)
            if bottle:
                prefix = bottle.prefix
            else:
                prefix = self.config.prefix_for(self.selected_backend.id, self.selected_backend.default_prefix)
        else:
            prefix = self.config.prefix_for(self.selected_backend.id, self.selected_backend.default_prefix)
        try:
            proc = launch_backend(self.selected_backend, exe_path, prefix, [], detach=detach)
        except Exception as exc:  # noqa: BLE001
            print(f"wine+: {exc}", file=sys.stderr)
            return 1
        if detach:
            return 0
        return proc.wait()


def parse_args(argv: list[str], app: WinePlusApp):
    gui = False  # default: run headless when an .exe is given ("open with" → direct launch)
    explicit_gui = False
    prefill_exe: str | None = None
    bottle_id: str | None = None
    detach = False
    download_all = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--gui":
            gui = True
            explicit_gui = True
        elif a == "--no-gui":
            gui = False
        elif a == "--detach":
            detach = True
        elif a == "downloadall":
            download_all = True
        elif a == "--backend" and i + 1 < len(argv):
            b = _find_backend(app.backends, argv[i + 1])
            if b:
                app.selected_backend = b
                app.config.set_default_backend(b.id)
            i += 1
        elif a == "--bottle" and i + 1 < len(argv):
            bottle_id = argv[i + 1]
            app._prefill_bottle = bottle_id
            i += 1
        elif a == "--prefix" and i + 1 < len(argv):
            if app.selected_backend:
                app.config.set_prefix(app.selected_backend.id, argv[i + 1])
            i += 1
        elif a == "--list-backends":
            for b in app.backends:
                print(f"{b.id:14} {b.name:16} {b.executable}")
            raise SystemExit(0)
        elif a == "--list-bottles":
            for b in list_bottles():
                print(f"{b.id:20} {b.name:20} {b.backend}")
            raise SystemExit(0)
        elif a == "--install-runtime" and i + 1 < len(argv):
            rid = argv[i + 1]
            src = next((s for s in load_catalog() if s.id == rid), None)
            if src:
                install_runtime(src)
                app.backends = detect_backends(RUNTIMES_DIR)
            i += 1
        elif a.startswith("--"):
            pass
        else:
            prefill_exe = a
        i += 1
    return gui, explicit_gui, prefill_exe, bottle_id, detach, download_all


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    app = WinePlusApp()
    gui, explicit_gui, prefill_exe, bottle_id, detach, download_all = parse_args(argv, app)
    app._prefill_exe = prefill_exe
    app._prefill_bottle = bottle_id

    # "downloadall" → download every runtime + .NET in parallel, then exit.
    if download_all:
        sources = list(app.catalog)
        to_install = [s for s in sources if not s.installed]
        if not to_install:
            print("wine+: all runtimes already installed.")
            return 0
        names = ", ".join(s.name for s in to_install)
        print(f"wine+: downloading all runtimes + .NET: {names}")
        results = install_runtimes(
            to_install,
            progress=lambda m: print(f"  {m}"),
            max_workers=len(to_install),
        )
        for sid, result in results.items():
            if result.startswith("ERROR:"):
                print(f"  {sid}: FAILED - {result}")
            else:
                print(f"  {sid}: OK - {result}")
        # Refresh backends.
        app.backends = detect_backends(RUNTIMES_DIR)
        return 0

    # "Open with" → direct launch: run the .exe immediately, no launcher GUI.
    # Use --gui to force the window even with a file.
    if gui:
        return app.run(["wine+"])
    if prefill_exe:
        return app.run_headless(prefill_exe, bottle_id=bottle_id, detach=detach)

    # No args → show the GUI.
    return app.run(["wine+"])
