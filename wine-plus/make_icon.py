#!/usr/bin/env python3
"""Generate wine+ app icon from the Android wine emoji 🍷 using Noto Color Emoji."""
import os
import shutil

import cairo
import gi

gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Pango, PangoCairo

EMOJI = "🍷"  # android wine emoji
FONT = "Noto Color Emoji"
BASE = os.path.expanduser("~/.local/share/icons/hicolor")

os.makedirs(os.path.join(BASE, "scalable", "apps"), exist_ok=True)


def render(size):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.set_source_rgba(0, 0, 0, 0)
    cr.paint()
    cr.translate(size / 2, size / 2)

    layout = PangoCairo.create_layout(cr)
    layout.set_text(EMOJI)
    font_desc = Pango.FontDescription.from_string(f"{FONT} {int(size * 0.85)}")
    layout.set_font_description(font_desc)
    layout.set_alignment(Pango.Alignment.CENTER)

    tw, th = layout.get_size()
    cr.move_to(-tw / 2 / Pango.SCALE, -th / 2 / Pango.SCALE)
    PangoCairo.show_layout(cr, layout)

    out = os.path.join(BASE, f"{size}x{size}", "apps", "wine-plus.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    surface.write_to_png(out)
    print("wrote", out)


for s in (16, 32, 48, 64, 128, 256, 512):
    render(s)

shutil.copy(
    os.path.join(BASE, "512x512", "apps", "wine-plus.png"),
    os.path.join(BASE, "scalable", "apps", "wine-plus.png"),
)
print("done")
