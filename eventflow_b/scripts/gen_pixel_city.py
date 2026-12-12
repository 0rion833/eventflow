#!/usr/bin/env python3
"""Generate the pixel-art night skyline used as the EventFlow background.

The scene is a 1440x320 tile made of axis-aligned rectangles only: no
gradients, no text, palette colours from the Night Arcade theme.

The tile can be repeated horizontally: the far silhouette keeps the same
height across the left/right border and the near row leaves a narrow alley
at the seam, so column 0 and the last column are pixel-identical and the
repeat is invisible.

Run:
    python scripts/gen_pixel_city.py
"""

from __future__ import annotations

import random
from pathlib import Path

W, H = 1440, 320

BG = "#0c0b12"
SURF = "#15141e"
SURF_HI = "#1b1926"
TEXT = "#f3f0f7"
MUTED = "#b7b1c2"
LAV = "#9b83e8"
LAV_L = "#c9bcff"
CYAN = "#92d8d1"
GREEN = "#91d6b3"
AMBER = "#e7bd7a"
RED = "#e58e9b"

GROUND = H  # buildings rest on the bottom edge of the tile
EDGE = 16  # decorations keep this distance from the tile borders
ALLEY = 28  # background gap at the seam between repeats


def rects(x: int, y: int, w: int, h: int) -> str:
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}"/>'


def segments(rng: random.Random, start: int, end: int, pool) -> list[tuple[int, int]]:
    """Cover [start, end) with random widths, the last one clipped to fit."""
    out: list[tuple[int, int]] = []
    x = start
    while x < end:
        w = rng.choice(pool)
        if x + w >= end:
            w = end - x
            if out and w < 24:  # avoid a sliver at the end
                px, pw = out.pop()
                w += pw
                x = px
                out.append((x, w))
                break
        out.append((x, w))
        x += w
    return out


def far_layer(rng: random.Random):
    """Tall silhouettes with the occasional lit window and antenna."""
    body, windows, masts = [], [], []
    segs = segments(rng, 0, W, (40, 48, 56, 64, 72))
    heights = [rng.choice((120, 136, 152, 168, 184, 200, 216, 232)) for _ in segs]
    heights[-1] = heights[0]  # level silhouette across the repeat
    for (x, w), h in zip(segs, heights):
        top = GROUND - h
        body.append(rects(x, top, w, h))
        if w >= 48 and EDGE <= x and x + w <= W - EDGE:
            if rng.random() < 0.45:
                masts.append(rects(x + w // 2 - 2, top - 18, 4, 18))
            if rng.random() < 0.35:
                wx = x + rng.choice((8, w - 20))
                wy = top + rng.choice((20, 44, 68))
                windows.append(rects(wx, wy, 8, 8))
    return body, windows, masts


def near_layer(rng: random.Random):
    """Shorter foreground blocks with a grid of warm/cool windows."""
    body, seams, amber, cyan, lav, dark = [], [], [], [], [], []
    roofs = []
    segs = segments(rng, ALLEY, W - ALLEY, (56, 64, 72, 80, 88, 96))
    for x, w in segs:
        h = rng.choice((72, 88, 104, 120, 136, 152))
        top = GROUND - h
        roofs.append((x, w, top))
        body.append(rects(x, top, w, h))
        seams.append(rects(x + w - 4, top, 4, h))
        # window grid: 8x8 panes, 16px pitch, 12px from the roof
        cols = list(range(x + 8, x + w - 12, 16))
        rows = list(range(top + 14, GROUND - 24, 16))
        for wy in rows:
            for wx in cols:
                roll = rng.random()
                pane = rects(wx, wy, 8, 8)
                if roll < 0.30:
                    amber.append(pane)
                elif roll < 0.46:
                    cyan.append(pane)
                elif roll < 0.56:
                    lav.append(pane)
                elif roll < 0.74:
                    dark.append(pane)
    return body, seams, amber, cyan, lav, dark, roofs


def rooftop(roofs):
    """A neon billboard standing on one of the foreground roofs."""
    roof = min(roofs, key=lambda r: abs(r[0] + r[1] / 2 - 660))
    bx, bw, top = roof
    sign_w = min(88, bw - 16)
    sx = bx + (bw - sign_w) // 2
    legs = (
        rects(sx + 8, top - 30, 6, 30)
        + rects(sx + sign_w - 14, top - 30, 6, 30)
    )
    board = rects(sx, top - 62, sign_w, 34)
    lines = (
        rects(sx + 8, top - 54, sign_w - 30, 4)
        + rects(sx + 8, top - 46, sign_w - 16, 4)
        + rects(sx + 8, top - 38, sign_w - 40, 4)
    )
    return (
        f'<g fill="{BG}">{legs}</g>',
        f'<g fill="{SURF_HI}">{board}</g>',
        f'<g fill="{RED}">{lines}</g>',
    )


def stars():
    pts = [
        (64, 28, 6), (132, 72, 4), (228, 40, 5), (300, 96, 4),
        (372, 22, 6), (452, 62, 4), (532, 34, 5), (612, 84, 4),
        (700, 26, 6), (774, 70, 4), (846, 44, 5), (930, 98, 4),
        (1002, 30, 6), (1080, 66, 4), (1156, 38, 5), (1234, 88, 4),
        (1306, 26, 6), (1380, 58, 4),
    ]
    bright = "".join(rects(x, y, s, s) for x, y, s in pts)
    dim_pts = [(168, 108, 4), (492, 118, 4), (760, 116, 4), (1116, 112, 4)]
    dim = "".join(rects(x, y, s, s) for x, y, s in dim_pts)
    return bright, dim


def street_lamps():
    posts, lamps = [], []
    for x in (120, 384, 648, 912, 1176):
        posts.append(rects(x, 300, 4, 20))
        lamps.append(rects(x - 4, 294, 12, 6))
    return posts, lamps


def main() -> None:
    rng = random.Random(2026)
    far_body, far_win, far_mast = far_layer(rng)
    near_body, seams, amber, cyan, lav, dark, roofs = near_layer(rng)
    billboard = rooftop(roofs)
    stars_bright, stars_dim = stars()
    lamp_posts, lamp_heads = street_lamps()

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" fill="none" shape-rendering="crispEdges">',
        f'  <g fill="{LAV_L}">{stars_bright}</g>',
        f'  <g fill="{LAV}">{stars_dim}</g>',
        f'  <g fill="{SURF}">{"".join(far_body)}</g>',
        f'  <g fill="{LAV}">{"".join(far_mast)}</g>',
        f'  <g fill="{LAV_L}">{"".join(far_win)}</g>',
        f'  <g fill="{SURF_HI}">{"".join(near_body)}</g>',
        f'  <g fill="{SURF}">{"".join(seams)}</g>',
        f'  <g fill="{AMBER}">{"".join(amber)}</g>',
        f'  <g fill="{CYAN}">{"".join(cyan)}</g>',
        f'  <g fill="{LAV_L}">{"".join(lav)}</g>',
        f'  <g fill="{BG}">{"".join(dark)}</g>',
        "  " + billboard[0],
        "  " + billboard[1],
        "  " + billboard[2],
        f'  <g fill="{MUTED}">{"".join(lamp_posts)}</g>',
        f'  <g fill="{AMBER}">{"".join(lamp_heads)}</g>',
        "</svg>",
    ]
    out = Path(__file__).resolve().parent.parent / "front" / "public" / "assets" / "pixel-city.svg"
    out.write_text("\n".join(parts) + "\n", encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
