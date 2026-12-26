"""Generate BlinkMaster (点灯大师) desktop icon assets (logo.png + multi-size .ico)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def draw_icon(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Rounded dark VS Code-inspired background
    pad = int(size * 0.06)
    r = int(size * 0.22)
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=r, fill=(24, 24, 28, 255), outline=(0, 122, 204, 255), width=max(2, size // 32))

    # Subtle circuit traces
    cx, cy = size // 2, size // 2
    trace_w = max(2, size // 42)
    trace_col = (0, 152, 235, 190)
    for off in (-0.20, 0.0, 0.20):
        px = int(cx + off * size)
        d.line([(px, int(size * 0.14)), (px, int(size * 0.28))], fill=trace_col, width=trace_w)
        d.line([(px, int(size * 0.72)), (px, int(size * 0.86))], fill=trace_col, width=trace_w)
        py = int(cy + off * size)
        d.line([(int(size * 0.14), py), (int(size * 0.28), py)], fill=trace_col, width=trace_w)
        d.line([(int(size * 0.72), py), (int(size * 0.86), py)], fill=trace_col, width=trace_w)

    # MCU chip body
    m0, m1 = int(size * 0.27), int(size * 0.73)
    d.rounded_rectangle([m0, m0, m1, m1], radius=int(size * 0.06), fill=(37, 37, 42, 255), outline=(72, 184, 255, 255), width=max(2, size // 48))

    # Glowing LED ("点灯" core!)
    glow_r = int(size * 0.18)
    d.ellipse([cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r], fill=(255, 196, 46, 75))
    core_r = int(size * 0.12)
    d.ellipse([cx - core_r, cy - core_r, cx + core_r, cy + core_r], fill=(255, 210, 63, 255), outline=(255, 245, 200, 255), width=max(1, size // 64))

    # Lightning/spark highlight inside LED
    hi_r = int(size * 0.045)
    d.ellipse([cx - int(size * 0.055), cy - int(size * 0.055), cx - int(size * 0.055) + hi_r * 2, cy - int(size * 0.055) + hi_r * 2], fill=(255, 255, 255, 230))
    return img


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    img = draw_icon(256)
    png_path = ASSETS / "logo.png"
    ico_path = ASSETS / "blinkmaster.ico"
    img.save(png_path, format="PNG")
    img.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Generated {png_path} and {ico_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
