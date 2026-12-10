"""Generates the illustrative SVG scenes used by the demo listings (no external image service needed)."""

import random
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "demo"
PALETTES = [
    ("#fde7c8", "#f7b267", "#1f4e5f", "#2d6a4f"),
    ("#cfe8f5", "#7fb7d9", "#12435c", "#3f8f6b"),
    ("#fbd6d0", "#f08a7a", "#40305f", "#4a8a63"),
    ("#e3eed8", "#a7c98d", "#244d3b", "#5aa05a"),
    ("#d8dff7", "#8e9fe0", "#232f66", "#3f8a72"),
    ("#ffe9b0", "#f5b94a", "#5a3a1f", "#6a994e"),
    ("#d1ede7", "#6cc0ae", "#0f4c43", "#2f9e6e"),
    ("#f3d9e8", "#d98cba", "#4a2a5c", "#559a6a"),
]


def scene(i: int) -> str:
    rng = random.Random(i * 77)
    sky_top, sky_bottom, wall, leaf = PALETTES[(i - 1) % len(PALETTES)]
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" role="img" aria-label="Illustrative residential scene">',
        f'<defs><linearGradient id="s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{sky_top}"/><stop offset="1" stop-color="{sky_bottom}"/></linearGradient></defs>',
        '<rect width="1200" height="800" fill="url(#s)"/>',
        f'<circle cx="{rng.randint(180, 1000)}" cy="{rng.randint(110, 200)}" r="{rng.randint(50, 80)}" fill="#fff" opacity=".75"/>',
    ]
    x = -20
    while x < 1220:  # distant skyline
        w, h = rng.randint(70, 130), rng.randint(150, 330)
        parts.append(f'<rect x="{x}" y="{560 - h}" width="{w}" height="{h}" fill="{wall}" opacity=".22"/>')
        x += w + rng.randint(4, 24)
    parts.append(
        f'<rect y="560" width="1200" height="240" fill="{leaf}"/><rect y="560" width="1200" height="14" fill="#ffffff" opacity=".18"/>'
    )
    # hero building
    bw, bh = rng.randint(380, 520), rng.randint(300, 380)
    bx = (1200 - bw) // 2 + rng.randint(-60, 60)
    by = 600 - bh
    parts.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="{wall}"/>')
    parts.append(
        f'<rect x="{bx - 14}" y="{by - 16}" width="{bw + 28}" height="22" rx="4" fill="#0b1f1b" opacity=".85"/>'
    )
    cols, rows = 5, max(3, bh // 85)
    for r in range(rows):
        for c in range(cols):
            wx, wy = bx + 28 + c * ((bw - 56) // cols), by + 30 + r * 80
            lit = rng.random() < 0.55
            parts.append(
                f'<rect x="{wx}" y="{wy}" width="{(bw - 56) // cols - 22}" height="52" rx="4" fill="{"#ffe7a3" if lit else "#dbe9f2"}" opacity="{0.95 if lit else 0.7}"/>'
            )
    parts.append(f'<rect x="{bx + bw // 2 - 36}" y="{540}" width="72" height="60" rx="4" fill="#0b1f1b" opacity=".8"/>')
    for _ in range(rng.randint(4, 7)):  # trees
        tx = rng.randint(30, 1170)
        if bx - 30 < tx < bx + bw + 30:
            continue
        th = rng.randint(70, 130)
        parts.append(
            f'<rect x="{tx - 5}" y="{600 - th // 3}" width="10" height="{th // 3 + 30}" fill="#5b3a29"/><circle cx="{tx}" cy="{600 - th // 2}" r="{th // 2}" fill="{leaf}" stroke="#0b1f1b" stroke-opacity=".12"/>'
        )
    parts.append('<rect y="690" width="1200" height="110" fill="#0b1f1b" opacity=".16"/>')
    parts.append("</svg>")
    return "".join(parts)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for n in range(1, 9):
        (OUT / f"home-{n}.svg").write_text(scene(n))
    print(f"wrote 8 scenes to {OUT}")
