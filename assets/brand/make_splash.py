"""Ve man hinh cho (--splash) luc dong goi: anh tinh, khong gia lap tien trinh.

Theo Brand Book ZPS v1.2: nen Navy Deep, luoi hexagon nhat, Logo Mark ban trang,
chu Montserrat (lay tu node_modules, vi npm build da chay truoc buoc nay); thieu thi
lui ve Segoe UI. Fontsource tach font theo bo ky tu,
nen moi ky tu duoc ve bang file chua no (tieng Viet / latin).
"""
from pathlib import Path
import math
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from apps.app_version import APP_VERSION

SCALE = 3
WIDTH, HEIGHT = 640, 380
FONT_DIR = ROOT / "app-desktop" / "zps-voice-app" / "node_modules" / "@fontsource" / "montserrat" / "files"
# unicode-range cua bo "vietnamese" trong @fontsource/montserrat.
VI_RANGES = (
    (0x0102, 0x0103), (0x0110, 0x0111), (0x0128, 0x0129), (0x0168, 0x0169),
    (0x01A0, 0x01A1), (0x01AF, 0x01B0), (0x0300, 0x0309), (0x0323, 0x0323),
    (0x1EA0, 0x1EF9), (0x20AB, 0x20AB),
)


def _is_vi(ch: str) -> bool:
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in VI_RANGES)


def _fonts(weight: int, size: int):
    """(font latin, font tieng Viet) cho mot co chu."""
    px = size * SCALE
    latin = FONT_DIR / f"montserrat-latin-{weight}-normal.woff"
    vi = FONT_DIR / f"montserrat-vietnamese-{weight}-normal.woff"
    try:
        return ImageFont.truetype(str(latin), px), ImageFont.truetype(str(vi), px)
    except OSError:
        name = "segoeuib.ttf" if weight >= 600 else "segoeui.ttf"
        font = ImageFont.truetype("C:/Windows/Fonts/" + name, px)
        return font, font


def _text(draw, x, y, value, size, color, weight=400, anchor_right=False):
    latin, vi = _fonts(weight, size)
    runs = [(ch, vi if _is_vi(ch) else latin) for ch in value]
    total = sum(font.getlength(ch) for ch, font in runs)
    cx = x * SCALE - (total if anchor_right else 0)
    for ch, font in runs:
        # Neo theo baseline de hai file font khop dong.
        draw.text((cx, y * SCALE), ch, font=font, fill=color, anchor="ls")
        cx += font.getlength(ch)


NAVY_DEEP = (8, 18, 48)
NAVY = (13, 27, 61)
TEAL = "#16B1B5"


def _background() -> Image.Image:
    h, w = HEIGHT * SCALE, WIDTH * SCALE
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32) / SCALE
    t = (yy / HEIGHT)[..., None]
    rgb = np.array(NAVY) * (1 - t) + np.array(NAVY_DEEP) * t
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")


def _hex_grid(canvas: Image.Image) -> None:
    """Luoi hexagon outline rat nhat goc phai - ngon ngu hinh hoc cua ZPS (muc 33)."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    r = 26
    dx, dy = math.sqrt(3) * r, 1.5 * r
    for row in range(-1, 12):
        for col in range(-1, 16):
            cx = col * dx + (dx / 2 if row % 2 else 0)
            cy = row * dy
            fade = max(0.0, 1 - math.hypot(cx - WIDTH, cy) / 520)
            if fade <= 0:
                continue
            pts = [(cx + r * math.cos(math.radians(60 * k - 90)), cy + r * math.sin(math.radians(60 * k - 90))) for k in range(6)]
            draw.polygon([(x * SCALE, y * SCALE) for x, y in pts], outline=(255, 255, 255, round(34 * fade)), width=SCALE)
    canvas.alpha_composite(layer)


def _logo(canvas: Image.Image, x: int, y: int, height: int) -> None:
    logo = Image.open(ROOT / "assets" / "brand" / "zps-mark-white.png").convert("RGBA")
    w = round(logo.width * height / logo.height)
    logo = logo.resize((w * SCALE, height * SCALE), Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo, (x * SCALE, y * SCALE))


def render(output: Path = ROOT / "assets" / "splash.png") -> Path:
    canvas = _background()
    _hex_grid(canvas)
    draw = ImageDraw.Draw(canvas)
    s = SCALE

    _logo(canvas, 48, 64, 44)
    _text(draw, 48, 176, "ZPS VOICE TTS", 30, "#ffffff", 700)
    _text(draw, 49, 204, "Chuyển văn bản thành giọng nói tự nhiên", 13, "#94A3B8", 400)

    draw.line((48 * s, 316 * s, 592 * s, 316 * s), fill="#1F2D52", width=s)
    draw.ellipse((48 * s, 340 * s, 55 * s, 347 * s), fill=TEAL)
    _text(draw, 64, 348, "Đang khởi động…", 12, "#E2E8F0", 600)
    _text(draw, 592, 348, f"v{APP_VERSION}  ·  From Zero To Possibilities.", 11, "#64748B", 400, anchor_right=True)

    canvas.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS).save(output)
    return output


if __name__ == "__main__":
    print(render())
