#!/usr/bin/env python3
"""The Cat Is Innocent -- one single-frame gag, drawn deterministically.

A perfectly composed orange cat sits primly on a chessboard, eyes serenely
closed, one paw resting delicately on the toppled king. Every other piece
lies scattered on its side; one lone pawn still stands. No caption: the
alibi and the evidence are the same picture.

Standard library only. Writes a 1024x1024 PNG to $OUTPUT_DIR/entry.png
(default /output/entry.png), mode 0644, byte-identical on every run.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor, downsampled by box average at the end

# Palette: warm cream room, deep teal board, one loud orange cat.
WALL_TOP = (250, 236, 205)
WALL_BOT = (240, 214, 168)
SUN = (252, 244, 214)
FLOOR = (38, 84, 86)
BOARD_DARK = (43, 92, 94)
BOARD_LIGHT = (246, 231, 199)
BOARD_FRAME = (94, 58, 38)
CAT = (242, 140, 52)
CAT_DARK = (205, 102, 34)
CAT_CREAM = (255, 238, 214)
INK = (43, 32, 28)
PINK = (238, 130, 140)
PIECE_WHITE = (250, 246, 238)
PIECE_BLACK = (45, 42, 52)
GOLD = (232, 184, 74)


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.px = bytearray(self.w * self.h * 3)

    def _set_span(self, y, x0, x1, rgb):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        base = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        self.px[base:base + n * 3] = bytes(rgb) * n

    def fill_rect(self, x0, y0, x1, y1, rgb):
        s = self.ss
        for y in range(int(y0 * s), int(y1 * s)):
            self._set_span(y, int(x0 * s), int(x1 * s) - 1, rgb)

    def poly(self, pts, fill=None, stroke=None, width=4):
        s = self.ss
        P = [(x * s, y * s) for x, y in pts]
        if fill is not None:
            ys = [p[1] for p in P]
            for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
                yc = y + 0.5
                xs = []
                for i in range(len(P)):
                    x1, y1 = P[i]
                    x2, y2 = P[(i + 1) % len(P)]
                    if (y1 <= yc < y2) or (y2 <= yc < y1):
                        xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
                xs.sort()
                for i in range(0, len(xs) - 1, 2):
                    self._set_span(y, int(math.ceil(xs[i] - 0.5)),
                                   int(math.floor(xs[i + 1] - 0.5)), fill)
        if stroke is not None:
            for i in range(len(pts)):
                self.line(pts[i], pts[(i + 1) % len(pts)], stroke, width)

    def line(self, a, b, rgb, width):
        s = self.ss
        ax, ay, bx, by = a[0] * s, a[1] * s, b[0] * s, b[1] * s
        r = width * s / 2.0
        x0 = int(min(ax, bx) - r - 1)
        x1 = int(max(ax, bx) + r + 1)
        y0 = int(min(ay, by) - r - 1)
        y1 = int(max(ay, by) + r + 1)
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy or 1.0
        for y in range(max(0, y0), min(self.h, y1 + 1)):
            span_start = None
            for x in range(max(0, x0), min(self.w, x1 + 1)):
                t = ((x - ax) * dx + (y - ay) * dy) / length2
                t = 0.0 if t < 0 else 1.0 if t > 1 else t
                ex, ey = ax + t * dx - x, ay + t * dy - y
                inside = ex * ex + ey * ey <= r * r
                if inside and span_start is None:
                    span_start = x
                elif not inside and span_start is not None:
                    self._set_span(y, span_start, x - 1, rgb)
                    span_start = None
            if span_start is not None:
                self._set_span(y, span_start, min(self.w - 1, x1), rgb)

    def ellipse(self, cx, cy, rx, ry, fill=None, stroke=None, width=4, rot=0.0):
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(72):
            a = 2 * math.pi * i / 72
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        self.poly(pts, fill=fill, stroke=stroke, width=width)

    def arc(self, cx, cy, rx, ry, a0, a1, rgb, width):
        steps = 48
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev, p, rgb, width)
            prev = p

    def downsample(self):
        s, w, h = self.ss, self.w // self.ss, self.h // self.ss
        out = bytearray(w * h * 3)
        area = s * s
        for y in range(h):
            for x in range(w):
                r = g = b = 0
                for dy in range(s):
                    base = ((y * s + dy) * self.w + x * s) * 3
                    for dx in range(s):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                o = (y * w + x) * 3
                out[o] = r // area
                out[o + 1] = g // area
                out[o + 2] = b // area
        return bytes(out), w, h


def write_png(path, rgb, w, h):
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw.extend(rgb[y * w * 3:(y + 1) * w * 3])

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)


def xform(pts, cx, cy, scale, rot_deg):
    a = math.radians(rot_deg)
    cr, sr = math.cos(a), math.sin(a)
    return [(cx + (x * cr - y * sr) * scale, cy + (x * sr + y * cr) * scale)
            for x, y in pts]


# Chess piece silhouettes in local coords: base at y=0, crown up (negative y).
PAWN = [(-26, 0), (26, 0), (22, -12), (12, -18), (10, -42), (20, -50),
        (20, -62), (-20, -62), (-20, -50), (-10, -42), (-12, -18), (-22, -12)]
ROOK = [(-30, 0), (30, 0), (26, -14), (16, -20), (16, -58), (30, -58),
        (30, -84), (16, -84), (16, -70), (-16, -70), (-16, -84), (-30, -84),
        (-30, -58), (-16, -58), (-16, -20), (-26, -14)]
QUEEN = [(-32, 0), (32, 0), (27, -14), (14, -22), (18, -58), (30, -92),
         (14, -76), (6, -104), (-6, -76), (-14, -92), (-30, -92),
         (-18, -58), (-14, -22), (-27, -14)]
KING = [(-34, 0), (34, 0), (29, -15), (15, -24), (19, -62), (28, -88),
        (10, -96), (10, -112), (22, -112), (22, -126), (8, -126),
        (8, -142), (-8, -142), (-8, -126), (-22, -126), (-22, -112),
        (-10, -112), (-10, -96), (-28, -88), (-19, -62), (-15, -24),
        (-29, -15)]


def draw_piece(cv, shape, cx, cy, scale, rot, fill):
    # soft shadow first, then the piece with a confident ink outline
    shadow = xform(shape, cx + 8, cy + 10, scale, rot)
    cv.poly(shadow, fill=(30, 64, 66))
    pts = xform(shape, cx, cy, scale, rot)
    cv.poly(pts, fill=fill, stroke=INK, width=5)
    # collar band so the silhouette reads as a chess piece, not a blob
    band = xform([(-24, -16), (24, -16), (24, -8), (-24, -8)],
                 cx, cy, scale, rot)
    cv.poly(band, fill=GOLD if fill == PIECE_WHITE else BOARD_LIGHT)


def draw():
    cv = Canvas(W, H, SS)

    # Room: warm wall gradient, pale sun disc behind the cat, teal floor.
    for y in range(0, 660, 4):
        t = y / 660.0
        rgb = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        cv.fill_rect(0, y, W, y + 4, rgb)
    cv.ellipse(512, 400, 330, 330, fill=SUN)
    cv.fill_rect(0, 660, W, H, FLOOR)

    # Chessboard in perspective: the stage, and the evidence.
    top_y, bot_y = 648, 984
    top_l, top_r, bot_l, bot_r = 168, 856, 44, 980
    cv.poly([(top_l - 22, top_y - 14), (top_r + 22, top_y - 14),
             (bot_r + 16, bot_y + 18), (bot_l - 16, bot_y + 18)],
            fill=BOARD_FRAME, stroke=INK, width=5)
    rows = 5
    for r in range(rows):
        t0, t1 = r / rows, (r + 1) / rows
        # ease the rows so far squares are shorter (perspective)
        y0 = top_y + (bot_y - top_y) * (t0 ** 1.35)
        y1 = top_y + (bot_y - top_y) * (t1 ** 1.35)
        lx0 = top_l + (bot_l - top_l) * t0
        rx0 = top_r + (bot_r - top_r) * t0
        lx1 = top_l + (bot_l - top_l) * t1
        rx1 = top_r + (bot_r - top_r) * t1
        for c in range(8):
            u0, u1 = c / 8, (c + 1) / 8
            quad = [(lx0 + (rx0 - lx0) * u0, y0), (lx0 + (rx0 - lx0) * u1, y0),
                    (lx1 + (rx1 - lx1) * u1, y1), (lx1 + (rx1 - lx1) * u0, y1)]
            cv.poly(quad, fill=BOARD_LIGHT if (r + c) % 2 == 0 else BOARD_DARK)

    # Tail first: curled neatly around the left side, stripes and all.
    tail = [(352, 700), (292, 724), (252, 772), (244, 824), (282, 862),
            (348, 876), (416, 874)]
    for i in range(len(tail) - 1):
        cv.line(tail[i], tail[i + 1], INK, 58)
    for i in range(len(tail) - 1):
        cv.line(tail[i], tail[i + 1], CAT, 46)
    for p in [(262, 786), (292, 842), (356, 866)]:
        cv.line((p[0] - 6, p[1] - 20), (p[0] + 10, p[1] + 18), CAT_DARK, 13)

    # Body: one big prim pear, cream belly, sitting ON the board.
    cv.ellipse(512, 606, 218, 196, fill=CAT, stroke=INK, width=6)
    cv.ellipse(512, 660, 118, 128, fill=CAT_CREAM)
    for sx in (356, 668):
        cv.arc(sx, 560, 44, 74, math.radians(200), math.radians(330),
               CAT_DARK, 13)

    # Ears, then head.
    cv.poly([(372, 268), (348, 118), (478, 196)], fill=CAT, stroke=INK, width=6)
    cv.poly([(652, 268), (676, 118), (546, 196)], fill=CAT, stroke=INK, width=6)
    cv.poly([(386, 238), (374, 156), (448, 204)], fill=PINK)
    cv.poly([(638, 238), (650, 156), (576, 204)], fill=PINK)
    cv.ellipse(512, 348, 186, 168, fill=CAT, stroke=INK, width=6)

    # Forehead stripes.
    for dx in (-64, 0, 64):
        cv.line((512 + dx, 196), (512 + dx, 240), CAT_DARK, 14)
    # Cheek stripes.
    for sx, sgn in ((356, 1), (668, -1)):
        cv.line((sx, 392), (sx + 52 * sgn, 404), CAT_DARK, 11)
        cv.line((sx + 6 * sgn, 432), (sx + 54 * sgn, 436), CAT_DARK, 11)

    # The alibi: eyes serenely shut, tiny smug smile, blush. Too calm.
    cv.arc(438, 356, 42, 30, math.radians(15), math.radians(165), INK, 10)
    cv.arc(586, 356, 42, 30, math.radians(15), math.radians(165), INK, 10)
    cv.ellipse(512, 428, 74, 48, fill=CAT_CREAM)
    cv.poly([(492, 402), (532, 402), (512, 426)], fill=PINK, stroke=INK, width=4)
    cv.arc(490, 424, 24, 18, math.radians(10), math.radians(150), INK, 7)
    cv.arc(534, 424, 24, 18, math.radians(30), math.radians(170), INK, 7)
    cv.ellipse(398, 428, 34, 18, fill=(246, 168, 140))
    cv.ellipse(626, 428, 34, 18, fill=(246, 168, 140))
    for sgn in (-1, 1):
        for dy, tilt in ((-16, -14), (6, 2), (28, 18)):
            x0 = 512 + sgn * 92
            cv.line((x0, 420 + dy), (x0 + sgn * 118, 420 + dy + tilt), INK, 5)

    # Scattered casualties of the "game": every piece on its side.
    draw_piece(cv, QUEEN, 238, 756, 1.25, -96, PIECE_BLACK)
    draw_piece(cv, PAWN, 300, 900, 1.15, 82, PIECE_WHITE)
    draw_piece(cv, ROOK, 826, 764, 1.2, 94, PIECE_BLACK)
    draw_piece(cv, PAWN, 168, 916, 1.1, -78, PIECE_BLACK)
    draw_piece(cv, ROOK, 876, 908, 1.05, -88, PIECE_WHITE)
    # The lone survivor, still standing, far right.
    draw_piece(cv, PAWN, 876, 712, 0.9, 0, PIECE_WHITE)

    # Front legs: left paw neat and prim; right paw extended, resting
    # with great delicacy on the fallen king. Checkmate, allegedly.
    cv.line((438, 690), (430, 806), INK, 64)
    cv.line((438, 690), (430, 806), CAT, 52)
    cv.ellipse(428, 822, 52, 34, fill=CAT_CREAM, stroke=INK, width=5)
    for dx in (-20, 0, 20):
        cv.line((428 + dx, 806), (428 + dx, 828), INK, 5)

    draw_piece(cv, KING, 726, 892, 1.38, 97, PIECE_WHITE)
    cv.line((592, 682), (688, 838), INK, 64)
    cv.line((592, 682), (688, 838), CAT, 52)
    cv.ellipse(700, 852, 56, 36, fill=CAT_CREAM, stroke=INK, width=5,
               rot=math.radians(24))
    for dx in (-22, 0, 22):
        cv.line((700 + dx, 834), (706 + dx, 858), INK, 5)

    return cv


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError:
        out_dir = "."
    rgb, w, h = draw().downsample()
    write_png(os.path.join(out_dir, "entry.png"), rgb, w, h)


if __name__ == "__main__":
    main()
