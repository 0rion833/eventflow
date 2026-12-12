#!/usr/bin/env python3
"""Pixel-art sprites for Nikita, the EventFlow raccoon mascot.

The artwork is built on a 64x64 logical pixel grid and exported at 128x128 by a
nearest-neighbour 2x scale, so every logical pixel becomes a crisp 2x2 block:
no anti-aliasing, no gradients, no soft edges.

Run:
    python scripts/gen_nikita_sprites.py            # writes front/public/nikita
    python scripts/gen_nikita_sprites.py --preview  # ASCII check in the console
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from PIL import Image

GRID = 64
SCALE = 2
SIZE = GRID * SCALE

# --- Palette (Night Arcade) --------------------------------------------------
INK = (12, 11, 18)  # #0c0b12  eyes
LINE = (59, 51, 80)  # #3b3350  outline + eye mask
FUR_L = (213, 208, 226)  # light grey-lilac fur
WHITE = (243, 240, 247)  # #f3f0f7  muzzle, brows
LAV = (155, 131, 232)  # #9b83e8
LAV_L = (201, 188, 255)  # #c9bcff
CYAN = (146, 216, 209)  # #92d8d1
AMBER = (231, 189, 122)  # #e7bd7a
PINK = (229, 142, 155)  # #e58e9b
SURF = (21, 20, 30)  # #15141e  tablet screen

PREVIEW = {
    None: ".",
    INK: "#",
    LINE: "x",
    FUR_L: "o",
    WHITE: "W",
    LAV: "v",
    LAV_L: "V",
    CYAN: "c",
    AMBER: "A",
    PINK: "p",
    SURF: "s",
}

# --- Canvas helpers ---------------------------------------------------------


def blank() -> list[list[tuple[int, int, int] | None]]:
    return [[None] * GRID for _ in range(GRID)]


def put(g, x: int, y: int, c) -> None:
    if 0 <= x < GRID and 0 <= y < GRID:
        g[y][x] = c


def put_clip(g, x: int, y: int, c) -> None:
    """Paint only on top of already painted pixels."""
    if 0 <= x < GRID and 0 <= y < GRID and g[y][x] is not None:
        g[y][x] = c


def rect(g, x0: int, y0: int, x1: int, y1: int, c) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            put(g, x, y, c)


def rrect(g, x0: int, y0: int, x1: int, y1: int, r: int, c) -> None:
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            if x < x0 + r and y < y0 + r:
                if (x0 + r - x) ** 2 + (y0 + r - y) ** 2 > (r + 0.5) ** 2:
                    continue
            if x > x1 - r and y < y0 + r:
                if (x - (x1 - r)) ** 2 + (y0 + r - y) ** 2 > (r + 0.5) ** 2:
                    continue
            if x < x0 + r and y > y1 - r:
                if (x0 + r - x) ** 2 + (y - (y1 - r)) ** 2 > (r + 0.5) ** 2:
                    continue
            if x > x1 - r and y > y1 - r:
                if (x - (x1 - r)) ** 2 + (y - (y1 - r)) ** 2 > (r + 0.5) ** 2:
                    continue
            put(g, x, y, c)


def ell(g, cx: float, cy: float, rx: float, ry: float, c, clip: bool = False) -> None:
    for y in range(int(math.floor(cy - ry)) - 1, int(math.ceil(cy + ry)) + 2):
        for x in range(int(math.floor(cx - rx)) - 1, int(math.ceil(cx + rx)) + 2):
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0:
                if clip:
                    put_clip(g, x, y, c)
                else:
                    put(g, x, y, c)


def poly(g, pts, c) -> None:
    ys = [p[1] for p in pts]
    for y in range(int(math.floor(min(ys))), int(math.ceil(max(ys))) + 1):
        xs = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) / (y2 - y1) * (x2 - x1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            a, b = xs[i], xs[i + 1]
            for x in range(int(math.floor(a)), int(math.ceil(b)) + 1):
                if a <= x + 0.5 <= b:
                    put(g, x, y, c)


def stroke(g, pts, c) -> None:
    """1px polyline (pixel centres)."""
    for (x1, y1), (x2, y2) in zip(pts[:-1], pts[1:]):
        steps = int(max(abs(x2 - x1), abs(y2 - y1)) * 2) + 1
        for i in range(steps + 1):
            t = i / steps
            put(g, round(x1 + (x2 - x1) * t), round(y1 + (y2 - y1) * t), c)


def path_paint(g, pts, r0: float, r1: float, c) -> None:
    """Capsule along a polyline with a lerped radius."""
    segs = list(zip(pts[:-1], pts[1:]))
    lens = [math.dist(a, b) for a, b in segs]
    total = sum(lens) or 1.0
    for y in range(GRID):
        for x in range(GRID):
            px, py = x + 0.5, y + 0.5
            best_d, best_t, acc = 1e9, 0.0, 0.0
            for (a, b), ln in zip(segs, lens):
                vx, vy = b[0] - a[0], b[1] - a[1]
                t = 0.0 if ln == 0 else ((px - a[0]) * vx + (py - a[1]) * vy) / (ln * ln)
                t = max(0.0, min(1.0, t))
                cx, cy = a[0] + vx * t, a[1] + vy * t
                d = math.hypot(px - cx, py - cy)
                if d < best_d:
                    best_d = d
                    best_t = (acc + t * ln) / total
                acc += ln
            r = r0 + (r1 - r0) * best_t
            if best_d <= r:
                g[y][x] = c if not callable(c) else c(best_t)


def outline(g, c=LINE) -> None:
    """1px silhouette outline on transparent pixels touching the figure."""
    add = []
    for y in range(GRID):
        for x in range(GRID):
            if g[y][x] is not None:
                continue
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dx == 0 and dy == 0:
                        continue
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < GRID and 0 <= ny < GRID and g[ny][nx] is not None:
                        add.append((x, y))
                        break
                else:
                    continue
                break
    for x, y in add:
        g[y][x] = c


# --- Head --------------------------------------------------------------------

# Rounded crown, wide cheeks, tapered chin. Always symmetric around x = 31.5.
HEAD_ROWS = (
    [(8, 29, 34), (9, 26, 37), (10, 24, 39), (11, 22, 41), (12, 20, 43), (13, 19, 44)]
    + [(y, 18, 45) for y in range(14, 25)]
    + [(25, 19, 44), (26, 20, 43), (27, 22, 41), (28, 25, 38), (29, 27, 36)]
)

# (outer triangle, inner triangle, warm pixel) for the left ear
EAR_UP = ([(23, 3), (29, 11), (17, 11)], [(23, 6), (26, 10), (20, 10)], (22, 8))
EAR_DOWN = ([(15, 4), (27, 7), (16, 13)], [(18, 6), (25, 8), (18, 10)], (19, 9))


def draw_head_shape(g) -> None:
    for y, x0, x1 in HEAD_ROWS:
        rect(g, x0, y, x1, y, FUR_L)
    # fluffy cheek tufts, mirrored around x = 31.5
    for y, x in ((20, 17), (21, 16), (22, 16), (23, 17)):
        put(g, x, y, FUR_L)
        put(g, 63 - x, y, FUR_L)


def draw_ears(g, droop: bool = False) -> None:
    outer, inner, warm = EAR_DOWN if droop else EAR_UP
    for flip in (False, True):
        f = (lambda x: 63 - x) if flip else (lambda x: x)
        poly(g, [(f(x), y) for x, y in outer], FUR_L)
        poly(g, [(f(x), y) for x, y in inner], LINE)
    put(g, warm[0], warm[1], PINK)
    put(g, 63 - warm[0], warm[1], PINK)


# --- Body --------------------------------------------------------------------


def draw_tail(g, kind: str) -> None:
    if kind == "up":
        pts = [(38, 45), (46, 44), (51, 41), (53, 36)]
        radii = (5.0, 3.4)
    elif kind == "limp":
        pts = [(38, 46), (43, 51), (47, 55), (52, 57)]
        radii = (4.8, 3.0)
    else:  # down
        pts = [(39, 45), (47, 50), (53, 54)]
        radii = (5.0, 3.6)

    def ring(t: float):
        for a, b in ((0.20, 0.34), (0.58, 0.74)):
            if a <= t < b:
                return LINE
        return FUR_L

    path_paint(g, pts, radii[0], radii[1], ring)


def draw_legs(g, spread: int = 0) -> None:
    top = 27.0 - spread * 0.4
    ankle = 26.5 - spread
    foot = 25.5 - spread
    path_paint(g, [(top, 44), (ankle, 54)], 3.2, 2.9, FUR_L)
    path_paint(g, [(64 - top, 44), (64 - ankle, 54)], 3.2, 2.9, FUR_L)
    ell(g, foot, 57.8, 4.2, 2.7, FUR_L)
    ell(g, 64 - foot, 57.8, 4.2, 2.7, FUR_L)


def draw_torso(g, slump: int = 0) -> None:
    rrect(g, 21, 29 + slump, 42, 47, 6, FUR_L)
    ell(g, 32.0, 42, 6.9, 7.4, WHITE, clip=True)


def draw_arms(g, pose: str) -> None:
    if pose == "tablet":
        path_paint(g, [(25, 31), (23.5, 37), (24, 41)], 2.7, 2.2, FUR_L)
        path_paint(g, [(39, 31), (40.5, 37), (40, 41)], 2.7, 2.2, FUR_L)
    elif pose == "single":
        path_paint(g, [(39, 31), (40.5, 37), (40, 41)], 2.7, 2.2, FUR_L)
        # raised waving arm (viewer left)
        path_paint(g, [(25, 31), (20, 27), (16, 22)], 2.6, 2.1, FUR_L)
    elif pose == "cheer":
        path_paint(g, [(25, 31), (20, 28), (16, 23), (15, 19)], 2.6, 2.1, FUR_L)
        path_paint(g, [(39, 31), (44, 28), (48, 23), (49, 19)], 2.6, 2.1, FUR_L)
    elif pose == "think":
        # one paw holds the tablet, the other is raised to the cheek
        path_paint(g, [(39, 31), (40.5, 37), (40, 41)], 2.7, 2.2, FUR_L)
        path_paint(g, [(25, 31), (23, 29), (21.5, 26.5)], 2.6, 1.9, FUR_L)
    elif pose == "hang":
        path_paint(g, [(24, 31), (21.5, 38), (21.5, 44)], 2.7, 2.1, FUR_L)
        path_paint(g, [(40, 31), (42.5, 38), (42.5, 44)], 2.7, 2.1, FUR_L)


def bordered_ell(g, cx, cy, rx, ry, fill=FUR_L, border=LINE) -> None:
    ell(g, cx, cy, rx + 1.0, ry + 1.0, border)
    ell(g, cx, cy, rx, ry, fill)


def draw_tablet(g, x0: int, y0: int, w: int = 18, h: int = 11) -> None:
    x1, y1 = x0 + w - 1, y0 + h - 1
    rrect(g, x0, y0, x1, y1, 2, LINE)
    rrect(g, x0 + 1, y0 + 1, x1 - 1, y1 - 1, 2, LAV)
    rrect(g, x0 + 2, y0 + 2, x1 - 2, y1 - 2, 1, SURF)
    # tiny bar chart on the screen
    sx, bottom = x0 + 5, y1 - 3
    for i, height in enumerate((2, 4, 3)):
        for k in range(height):
            put(g, sx + i * 3, bottom - k, CYAN)
            put(g, sx + i * 3 + 1, bottom - k, CYAN)


STAR7 = (
    "...#...",
    "..###..",
    "#######",
    ".#####.",
    "..###..",
    ".##.##.",
    ".#...#.",
)


def draw_badge(g, cy: int = 34) -> None:
    """Amber star pendant on a dark cord."""
    stroke(g, [(29, 29), (31, 30)], LINE)
    stroke(g, [(34, 29), (32, 30)], LINE)
    x0, y0 = 28, cy - 3
    cells = set()
    for ry, row in enumerate(STAR7):
        for rx, ch in enumerate(row):
            if ch == "#":
                cells.add((x0 + rx, y0 + ry))
    rim = set()
    for x, y in cells:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                p = (x + dx, y + dy)
                if p not in cells:
                    rim.add(p)
    for x, y in sorted(rim):
        put(g, x, y, LINE)
    for x, y in sorted(cells):
        put(g, x, y, AMBER)


# --- Face --------------------------------------------------------------------

MASK_Y0, MASK_Y1 = 15, 22
EYE_X, EYE_Y = 22, 16


def draw_mask(g) -> None:
    rrect(g, 19, MASK_Y0, 29, MASK_Y1, 2, LINE)
    rrect(g, 34, MASK_Y0, 44, MASK_Y1, 2, LINE)
    # light blaze between the eye patches (continues into the muzzle)
    rect(g, 30, MASK_Y0, 33, MASK_Y1, WHITE)


def draw_brows(g, kind: str) -> None:
    for i in range(8):
        x = 21 + i
        y = 15 if kind == "sad" and x < 26 else 14
        put(g, x, y, WHITE)
        put(g, 63 - x, y, WHITE)


def eye_oval(g, x0: int, y0: int, c) -> None:
    """5x6 rounded eye."""
    rect(g, x0 + 1, y0, x0 + 3, y0, c)
    rect(g, x0, y0 + 1, x0 + 4, y0 + 4, c)
    rect(g, x0 + 1, y0 + 5, x0 + 3, y0 + 5, c)


def draw_eye(g, x0: int, kind: str) -> None:
    y0 = EYE_Y
    if kind == "happy":
        # closed happy eyes: bright chevrons on the dark mask
        for x, y in ((x0 + 2, y0 + 1), (x0 + 1, y0 + 2), (x0 + 3, y0 + 2), (x0, y0 + 3), (x0 + 4, y0 + 3)):
            put(g, x, y, WHITE)
            put(g, 63 - x, y, WHITE)
        return
    if kind == "half":
        # lid covers the top rows, the eye sits low: looking down
        rect(g, x0, y0, x0 + 4, y0 + 1, LINE)
        rect(g, x0 + 1, y0 + 2, x0 + 3, y0 + 2, INK)
        rect(g, x0, y0 + 3, x0 + 4, y0 + 5, INK)
        rect(g, x0 + 1, y0 + 6, x0 + 3, y0 + 6, INK)
        put(g, x0 + 1, y0 + 3, WHITE)
        return
    if kind == "sad":
        # heavy lid over a narrow, downcast eye
        rect(g, x0, y0, x0 + 4, y0 + 1, LINE)
        rect(g, x0 + 1, y0 + 2, x0 + 3, y0 + 2, INK)
        rect(g, x0, y0 + 3, x0 + 4, y0 + 4, INK)
        rect(g, x0 + 1, y0 + 5, x0 + 3, y0 + 5, INK)
        put(g, x0 + 1, y0 + 3, WHITE)
        return
    # open, glossy
    eye_oval(g, x0, y0, INK)
    rect(g, x0 + 1, y0 + 1, x0 + 2, y0 + 2, WHITE)


def draw_mouth(g, kind: str) -> None:
    if kind == "smile":
        for x, y in ((29, 26), (30, 27), (31, 27), (32, 27), (33, 27), (34, 26)):
            put(g, x, y, LINE)
    elif kind == "open":
        rect(g, 29, 25, 34, 25, LINE)
        rect(g, 29, 26, 34, 26, INK)
        rect(g, 30, 27, 33, 27, PINK)
    elif kind == "frown":
        for x, y in ((29, 27), (30, 26), (31, 26), (32, 26), (33, 26), (34, 27)):
            put(g, x, y, LINE)
    elif kind == "small":
        rect(g, 31, 26, 32, 26, LINE)
    else:  # neutral
        rect(g, 30, 26, 33, 26, LINE)


def draw_face(g, st) -> None:
    draw_mask(g)
    draw_brows(g, st["brows"])
    draw_eye(g, EYE_X, st["eyes"])
    draw_eye(g, 63 - EYE_X - 4, st["eyes"])
    # white muzzle
    rrect(g, 25, 23, 38, 28, 3, WHITE)
    # pink nose
    rect(g, 31, 23, 32, 23, PINK)
    rect(g, 30, 24, 33, 24, PINK)
    draw_mouth(g, st["mouth"])


# --- States ------------------------------------------------------------------


def build(state: str) -> list:
    g = blank()

    if state == "idle":
        st = dict(tail="down", ears="up", brows="flat", eyes="open", mouth="neutral")
        draw_tail(g, st["tail"])
        draw_ears(g, droop=False)
        draw_legs(g)
        draw_torso(g)
        draw_arms(g, "tablet")
        draw_head_shape(g)
        outline(g)
        draw_face(g, st)
        draw_tablet(g, 23, 40)
        bordered_ell(g, 24.5, 41.5, 1.3, 1.2)
        bordered_ell(g, 39.5, 41.5, 1.3, 1.2)
        draw_badge(g)

    elif state == "wave":
        st = dict(tail="down", ears="up", brows="flat", eyes="open", mouth="smile")
        draw_tail(g, st["tail"])
        draw_ears(g, droop=False)
        draw_legs(g)
        draw_torso(g)
        draw_arms(g, "single")
        draw_head_shape(g)
        outline(g)
        draw_face(g, st)
        draw_tablet(g, 27, 41, w=15)
        bordered_ell(g, 39.5, 42.0, 1.3, 1.2)
        # open waving paw with toes
        bordered_ell(g, 14.5, 19.5, 2.3, 2.3)
        for dy in (18, 20, 22):
            put(g, 12, dy, FUR_L)
            put(g, 11, dy, LINE)
        draw_badge(g)

    elif state == "think":
        st = dict(tail="down", ears="up", brows="flat", eyes="half", mouth="small")
        draw_tail(g, st["tail"])
        draw_ears(g, droop=False)
        draw_legs(g)
        draw_torso(g)
        draw_arms(g, "think")
        draw_head_shape(g)
        outline(g)
        draw_face(g, st)
        draw_tablet(g, 24, 40)
        bordered_ell(g, 39.5, 41.5, 1.3, 1.2)
        # paw resting against the cheek
        bordered_ell(g, 20.5, 27.5, 1.8, 1.8)
        draw_badge(g)

    elif state == "happy":
        st = dict(tail="up", ears="up", brows="flat", eyes="happy", mouth="open")
        draw_tail(g, st["tail"])
        draw_ears(g, droop=False)
        draw_legs(g, spread=1)
        draw_torso(g)
        draw_arms(g, "cheer")
        draw_head_shape(g)
        outline(g)
        draw_face(g, st)
        # paws of the raised arms
        bordered_ell(g, 14.5, 17.0, 2.2, 2.1)
        bordered_ell(g, 49.5, 17.0, 2.2, 2.1)
        draw_badge(g)

    elif state == "sad":
        st = dict(tail="limp", ears="down", brows="sad", eyes="sad", mouth="frown")
        draw_tail(g, st["tail"])
        draw_ears(g, droop=True)
        draw_legs(g)
        draw_torso(g, slump=1)
        draw_arms(g, "hang")
        draw_head_shape(g)
        outline(g)
        draw_face(g, st)
        # paws at the ends of the lowered arms
        bordered_ell(g, 21.5, 45.0, 2.0, 1.9)
        bordered_ell(g, 42.5, 45.0, 2.0, 1.9)
        draw_badge(g)
    else:
        raise SystemExit(f"unknown state: {state}")

    return g


def inspect(g) -> str:
    return "\n".join("".join(PREVIEW.get(g[y][x], "?") for x in range(GRID)) for y in range(GRID))


def bbox(g):
    xs, ys = [], []
    for y in range(GRID):
        for x in range(GRID):
            if g[y][x] is not None:
                xs.append(x)
                ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def save(g, path: Path) -> None:
    im = Image.new("RGBA", (GRID, GRID), (0, 0, 0, 0))
    px = im.load()
    for y in range(GRID):
        for x in range(GRID):
            c = g[y][x]
            if c is not None:
                px[x, y] = (*c, 255)
    im = im.resize((SIZE, SIZE), Image.NEAREST)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path, optimize=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--state", default=None)
    ap.add_argument(
        "--out",
        default=str(Path(__file__).resolve().parent.parent / "front" / "public" / "nikita"),
    )
    args = ap.parse_args()

    states = ["idle", "wave", "think", "happy", "sad"]
    if args.state:
        states = [args.state]

    for state in states:
        g = build(state)
        bottom = max(y for y in range(GRID) for x in range(GRID) if g[y][x] is not None)
        print(f"{state}: bbox={bbox(g)} bottom={bottom}")
        if args.preview:
            print(inspect(g))
            print()
        else:
            out = Path(args.out) / f"{state}.png"
            save(g, out)
            print(f"  -> {out}")


if __name__ == "__main__":
    main()
