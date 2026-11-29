#!/usr/bin/env python3
"""Generate the brand images of the integration.

Original artwork: a shield (the tunnel) holding a hub-and-spoke pattern (the
peers). Nothing is taken from the WireGuard, OpenVPN or WGDashboard marks.

Sizes follow home-assistant/brands: a square icon of 256 and 512 pixels, and a
wordmark of at most 512x256 (1024x512 for the @2x variant).

    pip install cairosvg pillow
    python scripts/generate_brand.py
"""

from __future__ import annotations

import io
import pathlib
import sys

import cairosvg
from PIL import Image

OUT = pathlib.Path(
    sys.argv[1]
    if len(sys.argv) > 1
    else pathlib.Path(__file__).resolve().parent.parent / "custom_components" / "vpn_monitor" / "brand"
)

# Shield outline drawn in a 512x512 box; a stroke of the same paint rounds the corners
SHIELD = "M256 40 L76 104 V252 C76 352 148 438 256 476 C364 438 436 352 436 252 V104 Z"
# The hub and its three peers
NODES = [(256, 128, 22), (346, 296, 22), (166, 296, 22), (256, 248, 38)]
SPOKES = [(256, 248, 256, 128), (256, 248, 346, 296), (256, 248, 166, 296)]
# Bounding box of the shield inside the reference box
SYMBOL_BOX = (76, 40, 436, 476)

GRADIENT = """
  <defs>
    <linearGradient id="shield" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#4cc3f7"/>
      <stop offset="55%" stop-color="#1f8ede"/>
      <stop offset="100%" stop-color="#1263b0"/>
    </linearGradient>
  </defs>
"""


def symbol() -> str:
    """Return the shield and its pattern, in the 512x512 reference box."""
    parts = [
        GRADIENT,
        f'<path d="{SHIELD}" fill="url(#shield)" stroke="url(#shield)" '
        'stroke-width="26" stroke-linejoin="round"/>',
        # A soft inner edge gives the shield depth without a second colour
        f'<path d="{SHIELD}" fill="none" stroke="#ffffff" stroke-opacity="0.18" '
        'stroke-width="10" stroke-linejoin="round"/>',
    ]
    parts += [
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#ffffff" '
        'stroke-width="20" stroke-linecap="round"/>'
        for x1, y1, x2, y2 in SPOKES
    ]
    parts += [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#ffffff"/>' for cx, cy, r in NODES]
    return "\n".join(parts)


ICON = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" width="512" height="512">
{symbol()}
</svg>"""


def logo(text_colour: str) -> str:
    """Return the symbol and the wordmark; the canvas is trimmed after rendering."""
    height = 232.0
    scale = height / (SYMBOL_BOX[3] - SYMBOL_BOX[1])
    tx = 24 - SYMBOL_BOX[0] * scale
    ty = 24 - SYMBOL_BOX[1] * scale
    text_x = 24 + (SYMBOL_BOX[2] - SYMBOL_BOX[0]) * scale + 34
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 280" width="1500" height="280">
  <g transform="translate({tx:.2f} {ty:.2f}) scale({scale:.4f})">
{symbol()}
  </g>
  <text x="{text_x:.0f}" y="178" font-family="Inter, Roboto, DejaVu Sans, sans-serif"
        font-size="128" font-weight="600" letter-spacing="-3" fill="{text_colour}">VPN Monitor</text>
</svg>"""


def render(svg: str, width: int) -> Image.Image:
    """Rasterise an SVG at the given width."""
    data = cairosvg.svg2png(bytestring=svg.encode(), output_width=width)
    return Image.open(io.BytesIO(data)).convert("RGBA")


def save(image: Image.Image, name: str) -> None:
    """Write one PNG and report its size."""
    path = OUT / name
    image.save(path, "PNG", optimize=True)
    print(f"{name:20} {image.size[0]}x{image.size[1]}  {path.stat().st_size // 1024} KiB")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    icon = render(ICON, 1024)
    save(icon.resize((512, 512), Image.LANCZOS), "icon@2x.png")
    save(icon.resize((256, 256), Image.LANCZOS), "icon.png")

    # The shield works on both themes; only the wordmark needs a light variant
    for name, colour in (("logo", "#13293d"), ("dark_logo", "#eaf2f8")):
        wide = render(logo(colour), 3000)
        box = wide.getbbox()
        if box:
            wide = wide.crop(box)
        ratio = wide.size[1] / wide.size[0]
        save(wide.resize((1024, round(1024 * ratio)), Image.LANCZOS), f"{name}@2x.png")
        save(wide.resize((512, round(512 * ratio)), Image.LANCZOS), f"{name}.png")

    (OUT / "icon.svg").write_text(ICON)
    (OUT / "logo.svg").write_text(logo("#13293d"))
    print("sources written: icon.svg, logo.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
