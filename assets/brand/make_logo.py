"""Sinh bo tai san thuong hieu ZPS tu file logo goc (Brand Book ZPS v1.2, muc 29-31).

Nguon: assets/brand/zps-symbols-source.png - ba hexagon Z (Navy) P (Teal) S (Green),
nen trong suot, lay tu bo nhan dien chinh thuc. Khong ve lai logo: chi cat, can le,
doi kich thuoc va tao ban don sac trang (dung tren nen Navy / che do toi).

Ket qua:
  assets/brand/zps-mark.png          Logo Mark (3 hexagon) - nen sang
  assets/brand/zps-mark-white.png    Logo Mark don sac trang - nen Navy / anh / che do toi
  assets/brand/zps-icon.png          Icon Mark (hexagon Z) 1024x1024
  assets/icons/*                     icon app: png, .ico (Windows), .icns (macOS)
  app-desktop/zps-voice-app/public/favicon.ico
  app-desktop/zps-voice-app/src/assets/brand/*.png   anh dung trong giao dien

Chay: python assets/brand/make_logo.py   (can Pillow; .icns can iconutil cua macOS)
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "assets" / "brand"
ICONS = ROOT / "assets" / "icons"
WEB = ROOT / "app-desktop" / "zps-voice-app"
WEB_BRAND = WEB / "src" / "assets" / "brand"

# Ba hexagon trong anh goc nam o ba dai cot nay (do bang alpha cua anh nguon).
Z_COLUMNS = (68, 433)


def _trim(img: Image.Image) -> Image.Image:
    return img.crop(img.split()[3].getbbox())


def _white(img: Image.Image) -> Image.Image:
    """Ban don sac trang: hexagon trang, chu cai duc thung (lo nen phia sau)."""
    out = Image.new("RGBA", img.size, (255, 255, 255, 0))
    px, dst = img.load(), out.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            # Chu cai trong logo la trang: cang trang thi cang trong suot.
            whiteness = max(0.0, min(1.0, (min(r, g, b) - 110) / 130))
            dst[x, y] = (255, 255, 255, round(a * (1 - whiteness)))
    return out


def _square(img: Image.Image, size: int, fill: float) -> Image.Image:
    """Dat anh vao o vuong trong suot, canh lon nhat chiem `fill` cua o."""
    scale = size * fill / max(img.size)
    w, h = round(img.width * scale), round(img.height * scale)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(img.resize((w, h), Image.Resampling.LANCZOS), ((size - w) // 2, (size - h) // 2))
    return canvas


def _resize_h(img: Image.Image, height: int) -> Image.Image:
    return img.resize((round(img.width * height / img.height), height), Image.Resampling.LANCZOS)


def main() -> None:
    src = Image.open(BRAND / "zps-symbols-source.png").convert("RGBA")
    mark = _trim(src)
    mark_white = _white(mark)
    z = _trim(src.crop((Z_COLUMNS[0], 0, Z_COLUMNS[1], src.height)))

    _resize_h(mark, 256).save(BRAND / "zps-mark.png", optimize=True)
    _resize_h(mark_white, 256).save(BRAND / "zps-mark-white.png", optimize=True)
    icon = _square(z, 1024, 0.9)
    icon.save(BRAND / "zps-icon.png", optimize=True)

    ICONS.mkdir(exist_ok=True)
    for name, size in (("32x32", 32), ("64x64", 64), ("128x128", 128), ("128x128@2x", 256), ("icon", 512)):
        icon.resize((size, size), Image.Resampling.LANCZOS).save(ICONS / f"{name}.png", optimize=True)
    ico_sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    icon.save(ICONS / "icon.ico", sizes=ico_sizes)
    icon.save(WEB / "public" / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])

    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory() as tmp:
            iconset = Path(tmp) / "icon.iconset"
            iconset.mkdir()
            for s in (16, 32, 128, 256, 512):
                icon.resize((s, s), Image.Resampling.LANCZOS).save(iconset / f"icon_{s}x{s}.png")
                icon.resize((s * 2, s * 2), Image.Resampling.LANCZOS).save(iconset / f"icon_{s}x{s}@2x.png")
            subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ICONS / "icon.icns")], check=True)
    else:
        print("Bo qua icon.icns: khong co iconutil (chi co tren macOS).", file=sys.stderr)

    WEB_BRAND.mkdir(parents=True, exist_ok=True)
    _resize_h(mark, 96).save(WEB_BRAND / "zps-mark.png", optimize=True)
    _resize_h(mark_white, 96).save(WEB_BRAND / "zps-mark-white.png", optimize=True)
    _square(z, 160, 1.0).save(WEB_BRAND / "zps-icon.png", optimize=True)
    _square(_white(z), 160, 1.0).save(WEB_BRAND / "zps-icon-white.png", optimize=True)
    print("ok")


if __name__ == "__main__":
    main()
