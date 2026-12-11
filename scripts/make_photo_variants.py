#!/usr/bin/env python3
"""Creates the smaller WebP copies of every JPEG in frontend/public/photos.

    python scripts/make_photo_variants.py

For `name.jpg` it writes `w480/name.webp` and `w900/name.webp` (the page picks the right size with `srcset`);
the full-size JPEG stays as the largest option and as the fallback. Safe to re-run after adding photos.
"""

from pathlib import Path

from PIL import Image

PHOTOS = Path(__file__).resolve().parents[1] / "frontend" / "public" / "photos"
WIDTHS = {480: 72, 900: 74}  # width -> WebP quality


def main() -> None:
    made = 0
    for src in sorted(PHOTOS.glob("*.jpg")):
        with Image.open(src) as im:
            im = im.convert("RGB")
            for width, quality in WIDTHS.items():
                out = PHOTOS / f"w{width}" / f"{src.stem}.webp"
                if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
                    continue
                out.parent.mkdir(exist_ok=True)
                resized = im.copy()
                if resized.width > width:
                    resized = resized.resize((width, round(resized.height * width / resized.width)), Image.LANCZOS)
                resized.save(out, "WEBP", quality=quality, method=6)
                made += 1
    print(f"wrote {made} files")


if __name__ == "__main__":
    main()
