#!/usr/bin/env python3
"""THE WORLD TODAY - front page for Friday 27 November 2026.

Original program written for the make.fun News Image entry
news-image-20261127. It draws one 1024x1024 newspaper front page
summarising the world news of 27 November 2026 and writes it as
entry.png into $MAKEFUN_OUTPUT_DIR (fallback /output).

Everything is drawn by code: a supersampled raster canvas, a
hand-defined stroke typeface (serif editorial voice + sans
apparatus voice + a bold masthead), a schematic Gulf route map and
a small migration bar chart. Standard library only, no network,
fully deterministic: two runs produce byte-identical output.
"""

import math
import os
import struct
import zlib

# ------------------------------------------------------------------
# Canvas and palette (design system v2, print-faithful values)
# ------------------------------------------------------------------

OUT_W = 1024
OUT_H = 1024
SS = 2  # supersampling factor; internal canvas is 2048x2048
W = OUT_W * SS
H = OUT_H * SS

PAPER = (247, 243, 234)
PAPER_DEEP = (238, 231, 216)
INK = (26, 25, 22)
INK_SOFT = (52, 50, 45)
INK_FAINT = (122, 117, 107)
RULE_GREY = (168, 161, 148)
RED = (172, 28, 36)
NAVY = (30, 52, 84)
GREEN = (22, 106, 62)
SEA = (64, 92, 118)
SKY = (172, 184, 198)
LAND = (222, 214, 196)

MX = 40          # page margin, in final pixels
CW = 944         # content width: 40 .. 984
SEC_X = (40, 364, 688)
SEC_W = 296
SEC_RULE_X = (350, 674)
SEC_BOTTOM = 940
MARKETS_Y = 950

# ------------------------------------------------------------------
# Page content: real world news of Friday 27 November 2026.
# Every field obeys the measured budgets in DESIGN.md.
# ------------------------------------------------------------------

CONTENT = {
    "date_line": "Friday 27 November 2026",
    "folio_left": "VOL. 1 \u00b7 NO. 27",
    "folio_centre": "WORLD EDITION",
    "folio_right": "LATE CITY FINAL",
    "dateline_left": "Jakarta",
    "dateline_right": "Fair 31\u00b0C",
    "lead_kicker": "KUWAIT \u00b7 MIDDLE EAST",
    "lead_headline": "Drone strike kills two Italians in Kuwait",
    "lead_deck": (
        "Two Rheinmetall technicians died as Tehran denied blame "
        "for the hit on a Kuwait air-defence station."
    ),
    "lead_byline": "BY STAFF REPORTS",
    "lead_body": (
        "A drone hit a Kuwait air-defence detection station on "
        "Thursday, killing two Italian Rheinmetall technicians. "
        "A Kuwaiti officer and a Pakistani worker were hurt by "
        "shrapnel. Italy and Kuwait blamed Iran. Tehran denied "
        "responsibility and offered a joint inquiry. The strike "
        "raised fears of a wider Gulf confrontation."
    ),
    "lead_caption": "Schematic map of the northern Gulf, showing Kuwait and Tehran.",
    "lead_credit": "Staff illustration",
    "sec1_kicker": "ODESA \u00b7 WAR",
    "sec1_headline": "Russia hits grain ships",
    "sec1_body": (
        "Kyiv said two grain ships with 100,000 tons were hit "
        "near Odesa. Power and heating were also struck."
    ),
    "sec2_kicker": "LONDON \u00b7 MIGRATION",
    "sec2_headline": "UK migration at 30-year low",
    "sec2_body": (
        "Net migration fell to 77,000, down 62% in a year and "
        "90% below the 2023 peak."
    ),
    "chart_title": "UK NET MIGRATION (000S)",
    "chart_bars": [("2023", 944), ("2025", 204), ("2026", 77)],
    "briefs": [
        ("USA", "Black Friday sales seen topping $1 trillion"),
        ("SPAIN", "Diesel tanker capsizes off Ibiza; one dead"),
        ("CHESS", "Gukesh and Sindarov draw again; 1.5-1.5"),
        ("FRANCE", "Depardieu ordered to stand trial for rape"),
    ],
    "markets": [
        ("S&P 500", "7,182.78", -0.25),
        ("Nikkei 225", "57,499", 0.86),
        ("WTI Crude", "$84.78", 1.31),
        ("Gold", "$3,594", 1.65),
    ],
    "footer": (
        "THE WORLD TODAY - Drawn entirely by a program, no "
        "photographs - World edition, 27 November 2026"
    ),
}

# ------------------------------------------------------------------
# Raster canvas (supersampled RGB buffer)
# ------------------------------------------------------------------


class Canvas:
    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bg * (w * h))

    def put(self, x, y, col):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i] = col[0]
            self.buf[i + 1] = col[1]
            self.buf[i + 2] = col[2]

    def stamp(self, cx, cy, half, col):
        # filled square centred on (cx, cy), half-size in pixels
        x0 = int(round(cx - half))
        x1 = int(round(cx + half))
        y0 = int(round(cy - half))
        y1 = int(round(cy + half))
        if x1 < 0 or y1 < 0 or x0 >= self.w or y0 >= self.h:
            return
        x0 = max(0, x0)
        y0 = max(0, y0)
        x1 = min(self.w - 1, x1)
        y1 = min(self.h - 1, y1)
        row = bytes(col) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.buf[i:i + len(row)] = row

    def fill_rect(self, x0, y0, x1, y1, col):
        # coordinates in final pixels; converted to supersampled space
        ax = int(round(min(x0, x1) * SS))
        bx = int(round(max(x0, x1) * SS))
        ay = int(round(min(y0, y1) * SS))
        by = int(round(max(y0, y1) * SS))
        ax = max(0, ax)
        ay = max(0, ay)
        bx = min(self.w - 1, bx)
        by = min(self.h - 1, by)
        if bx < ax or by < ay:
            return
        row = bytes(col) * (bx - ax + 1)
        for y in range(ay, by + 1):
            i = (y * self.w + ax) * 3
            self.buf[i:i + len(row)] = row

    def line(self, x0, y0, x1, y1, col, width=1.0):
        # final-pixel coordinates, width in final pixels
        ax, ay = x0 * SS, y0 * SS
        bx, by = x1 * SS, y1 * SS
        half = max(0.6, width * SS * 0.5)
        dist = math.hypot(bx - ax, by - ay)
        steps = max(1, int(dist * 1.6))
        for s in range(steps + 1):
            t = s / steps
            self.stamp(ax + (bx - ax) * t, ay + (by - ay) * t, half, col)

    def polyline(self, pts, col, width=1.0, close=False):
        seq = list(pts)
        if close and len(seq) > 2:
            seq = seq + [seq[0]]
        for i in range(len(seq) - 1):
            self.line(seq[i][0], seq[i][1], seq[i + 1][0], seq[i + 1][1], col, width)
        if len(seq) == 1:
            self.stamp(seq[0][0] * SS, seq[0][1] * SS,
                       max(0.8, width * SS * 0.62), col)

    def fill_polygon(self, pts, col):
        # scanline fill, final-pixel coordinates
        sp = [(x * SS, y * SS) for (x, y) in pts]
        ys = [p[1] for p in sp]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(self.h - 1, int(math.ceil(max(ys))))
        n = len(sp)
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            nodes = []
            for i in range(n):
                x1, y1 = sp[i]
                x2, y2 = sp[(i + 1) % n]
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    nodes.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for k in range(0, len(nodes) - 1, 2):
                xa = max(0, int(math.ceil(nodes[k])))
                xb = min(self.w - 1, int(math.floor(nodes[k + 1])))
                if xb >= xa:
                    row = bytes(col) * (xb - xa + 1)
                    i0 = (y * self.w + xa) * 3
                    self.buf[i0:i0 + len(row)] = row

    def fill_circle(self, cx, cy, r, col):
        cxp, cyp, rp = cx * SS, cy * SS, r * SS
        y_lo = max(0, int(cyp - rp))
        y_hi = min(self.h - 1, int(cyp + rp))
        for y in range(y_lo, y_hi + 1):
            dy = (y + 0.5) - cyp
            if abs(dy) > rp:
                continue
            dx = math.sqrt(max(0.0, rp * rp - dy * dy))
            xa = max(0, int(cxp - dx))
            xb = min(self.w - 1, int(cxp + dx))
            if xb >= xa:
                row = bytes(col) * (xb - xa + 1)
                i0 = (y * self.w + xa) * 3
                self.buf[i0:i0 + len(row)] = row

    def ring(self, cx, cy, r, col, width=1.2):
        steps = 72
        prev = None
        for i in range(steps + 1):
            a = 2.0 * math.pi * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev is not None:
                self.line(prev[0], prev[1], p[0], p[1], col, width)
            prev = p

    def hatch_rect(self, x0, y0, x1, y1, col, gap=6.0, width=0.7):
        # diagonal hatching clipped to the rectangle
        x = x0 - (y1 - y0)
        while x < x1:
            # clip the diagonal segment to the box by sampling
            pts = []
            for t in range(41):
                px = x + (y1 - y0) * t / 40.0
                py = y1 - (y1 - y0) * t / 40.0
                if x0 <= px <= x1:
                    pts.append((px, py))
            if len(pts) >= 2:
                self.line(pts[0][0], pts[0][1], pts[-1][0], pts[-1][1], col, width)
            x += gap

    def frame(self, x0, y0, x1, y1, col, width=1.4):
        self.polyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], col, width, close=True)

    def downscale(self):
        # box-average SSxSS blocks into the final 1024x1024 RGB image
        out = bytearray(OUT_W * OUT_H * 3)
        src = self.buf
        sw = self.w
        for oy in range(OUT_H):
            sy = oy * SS
            for ox in range(OUT_W):
                sx = ox * SS
                r = g = b = 0
                for dy in range(SS):
                    base = ((sy + dy) * sw + sx) * 3
                    for dx in range(SS):
                        i = base + dx * 3
                        r += src[i]
                        g += src[i + 1]
                        b += src[i + 2]
                n = SS * SS
                o = (oy * OUT_W + ox) * 3
                out[o] = r // n
                out[o + 1] = g // n
                out[o + 2] = b // n
        return bytes(out)

# ------------------------------------------------------------------
# Stroke typeface, defined by hand for this program.
# Grid: x in glyph units, y=0 baseline, y=10 x-height, y=14 cap
# height, descenders reach y=-4. Each glyph is (advance, strokes)
# where a stroke is a list of (x, y) points joined in order; a
# one-point stroke is a dot. Two voices share these skeletons:
# "serif" adds end ticks and thick/thin contrast, "sans" is clean.
# ------------------------------------------------------------------

GLYPHS = {
    "A": (11, [[(0, 0), (5, 14), (10, 0)], [(2.2, 5), (7.8, 5)]]),
    "B": (11, [[(0, 0), (0, 14)], [(0, 14), (6, 14), (8, 11.5), (6, 8.5), (0, 8.5)],
               [(0, 8.5), (7, 8.5), (9, 5.5), (7, 0), (0, 0)]]),
    "C": (11, [[(9, 12), (6.5, 14), (3.5, 13.5), (1.5, 10), (1.5, 4), (3.5, 0.5), (6.5, 0), (9, 2)]]),
    "D": (11, [[(0, 0), (0, 14)], [(0, 14), (5, 14), (8.5, 10.5), (8.5, 3.5), (5, 0), (0, 0)]]),
    "E": (10, [[(9, 14), (0, 14), (0, 0), (9, 0)], [(0, 7), (7, 7)]]),
    "F": (10, [[(9, 14), (0, 14), (0, 0)], [(0, 7), (7, 7)]]),
    "G": (11, [[(9.5, 12), (6.5, 14), (3.5, 13.5), (1.5, 10), (1.5, 4), (3.5, 0.5), (6.5, 0), (9.5, 2), (9.5, 6), (5.5, 6)]]),
    "H": (11, [[(0, 0), (0, 14)], [(10, 0), (10, 14)], [(0, 7), (10, 7)]]),
    "I": (6, [[(3, 0), (3, 14)]]),
    "J": (9, [[(8, 14), (8, 3), (6, 0.5), (3, 0), (1, 1.5)]]),
    "K": (11, [[(0, 0), (0, 14)], [(9.5, 14), (1, 7)], [(3.2, 9), (9.5, 0)]]),
    "L": (10, [[(0, 14), (0, 0), (9, 0)]]),
    "M": (13, [[(0, 0), (0, 14), (6, 6), (12, 14), (12, 0)]]),
    "N": (11, [[(0, 0), (0, 14), (10, 0), (10, 14)]]),
    "O": (11, [[(3.5, 14), (6.5, 14), (9.5, 11), (9.5, 3), (6.5, 0), (3.5, 0), (0.5, 3), (0.5, 11), (3.5, 14)]]),
    "P": (11, [[(0, 0), (0, 14)], [(0, 14), (7, 14), (9, 11), (7, 8), (0, 8)]]),
    "Q": (11, [[(3.5, 14), (6.5, 14), (9.5, 11), (9.5, 3), (6.5, 0), (3.5, 0), (0.5, 3), (0.5, 11), (3.5, 14)],
               [(6, 3.5), (10, -1)]]),
    "R": (11, [[(0, 0), (0, 14)], [(0, 14), (7, 14), (9, 11), (7, 8), (0, 8)], [(5, 8), (9.5, 0)]]),
    "S": (10, [[(8.5, 12), (6, 14), (3, 13.5), (1.5, 10.5), (3, 8), (7, 6.5), (8.5, 4), (7.5, 1), (4.5, 0), (2, 0.5), (1, 2.5)]]),
    "T": (11, [[(0, 14), (10, 14)], [(5, 14), (5, 0)]]),
    "U": (11, [[(0, 14), (0, 3.5), (3, 0), (7, 0), (10, 3.5), (10, 14)]]),
    "V": (11, [[(0, 14), (5, 0), (10, 14)]]),
    "W": (14, [[(0, 14), (3, 0), (6.5, 9), (10, 0), (13, 14)]]),
    "X": (11, [[(0, 14), (10, 0)], [(0, 0), (10, 14)]]),
    "Y": (11, [[(0, 14), (5, 8), (10, 14)], [(5, 8), (5, 0)]]),
    "Z": (11, [[(0, 14), (10, 14), (0, 0), (10, 0)]]),
    "a": (10, [[(8, 10), (8, 0)],
               [(8, 8), (6, 10), (3, 10), (1, 7), (1, 3), (3, 0), (6, 0), (8, 2.5)]]),
    "b": (10, [[(2, 14), (2, 0)],
               [(2, 7), (5, 10), (8, 9), (9, 5), (8, 1.5), (5, 0), (2, 2)]]),
    "c": (9, [[(8, 8), (6, 10), (3, 10), (1, 7), (1, 3), (3, 0), (6, 0), (8, 2)]]),
    "d": (10, [[(8, 14), (8, 0)],
               [(8, 7), (5, 10), (2, 9), (1, 5), (2, 1.5), (5, 0), (8, 2)]]),
    "e": (9, [[(1, 5.5), (8.5, 5.5)],
              [(8.5, 5.5), (7, 9), (4, 10), (2, 8), (1, 5), (2, 2), (4, 0), (7, 0), (8.5, 2)]]),
    "f": (7, [[(6.5, 14), (4.5, 13.5), (3.5, 11), (3.5, 0)], [(1.5, 10), (6.5, 10)]]),
    "g": (10, [[(8, 8), (6, 10), (3, 10), (1, 7), (1, 3), (3, 0), (6, 0), (8, 2.5)],
               [(8, 10), (8, -1.5), (6, -4), (2.5, -4), (1, -1.5)]]),
    "h": (10, [[(2, 14), (2, 0)], [(2, 6), (4, 9.5), (7, 10), (9, 7.5), (9, 0)]]),
    "i": (5, [[(2.5, 10), (2.5, 0)], [(2.5, 13)]]),
    "j": (6, [[(4.5, 10), (4.5, -1.5), (3, -4), (0.5, -4), (0, -2)], [(4.5, 13)]]),
    "k": (10, [[(2, 14), (2, 0)], [(8.5, 10), (2, 4)], [(4, 6.5), (8.5, 0)]]),
    "l": (5, [[(2.5, 14), (2.5, 0)]]),
    "m": (14, [[(1, 10), (1, 0)], [(1, 7), (3, 10), (5.5, 10), (7, 7), (7, 0)],
               [(7, 7), (9, 10), (11.5, 10), (13, 7), (13, 0)]]),
    "n": (10, [[(2, 10), (2, 0)], [(2, 7), (4, 10), (7, 10), (9, 7), (9, 0)]]),
    "o": (10, [[(3, 10), (7, 10), (9, 7), (9, 3), (7, 0), (3, 0), (1, 3), (1, 7), (3, 10)]]),
    "p": (10, [[(2, 10), (2, -4)],
               [(2, 7), (5, 10), (8, 9), (9, 5), (8, 1.5), (5, 0), (2, 2)]]),
    "q": (10, [[(8, 10), (8, -4)],
               [(8, 7), (5, 10), (2, 9), (1, 5), (2, 1.5), (5, 0), (8, 2)]]),
    "r": (8, [[(2, 10), (2, 0)], [(2, 6), (4, 9.5), (7, 10), (7.5, 8.5)]]),
    "s": (8, [[(7.5, 8), (5.5, 10), (3, 10), (1.5, 7.5), (3, 5), (6, 4), (7.5, 2), (6, 0), (3, 0), (1.5, 2)]]),
    "t": (7, [[(3.5, 14), (3.5, 2), (4.5, 0), (6.5, 0)], [(1, 10), (6.5, 10)]]),
    "u": (10, [[(2, 10), (2, 3), (4, 0), (7, 0), (9, 3), (9, 10)], [(9, 10), (9, 0)]]),
    "v": (9, [[(1, 10), (4.5, 0), (8, 10)]]),
    "w": (12, [[(0, 10), (2.5, 0), (5.5, 7), (8.5, 0), (11, 10)]]),
    "x": (9, [[(1, 10), (8, 0)], [(1, 0), (8, 10)]]),
    "y": (9, [[(1, 10), (4.5, 2.5), (8, 10)], [(4.5, 2.5), (3.5, -2), (2, -4)]]),
    "z": (8, [[(1, 10), (7, 10), (1, 0), (7, 0)]]),
    "0": (10, [[(3, 14), (7, 14), (9, 11), (9, 3), (7, 0), (3, 0), (1, 3), (1, 11), (3, 14)]]),
    "1": (10, [[(2.5, 11), (5.5, 14), (5.5, 0)], [(2.5, 0), (8, 0)]]),
    "2": (10, [[(2, 11), (4, 14), (7, 14), (9, 11), (8, 7.5), (1, 0), (9, 0)]]),
    "3": (10, [[(2, 12), (5, 14), (8, 12.5), (8, 9.5), (5, 7.5)],
               [(5, 7.5), (8, 7), (9, 4), (7, 0.5), (3.5, 0), (1.5, 2)]]),
    "4": (10, [[(7, 0), (7, 14), (1, 5), (9.5, 5)]]),
    "5": (10, [[(8.5, 14), (2, 14), (2, 8.5), (6, 8.5), (8.5, 6), (8.5, 2.5), (6, 0), (2.5, 0), (1.5, 2)]]),
    "6": (10, [[(8, 12.5), (4.5, 14), (2, 10), (1.5, 5), (3, 1), (6, 0), (8.5, 2.5), (8.5, 6), (6, 8), (3, 7), (1.5, 5)]]),
    "7": (10, [[(1, 14), (9, 14), (4, 0)]]),
    "8": (10, [[(5, 7.5), (3, 9.5), (3, 12), (5, 14), (7, 12), (7, 9.5), (5, 7.5)],
               [(5, 7.5), (2.5, 5), (2.5, 2), (5, 0), (7.5, 2), (7.5, 5), (5, 7.5)]]),
    "9": (10, [[(2, 1.5), (5.5, 0), (8, 4), (8.5, 9), (7, 13), (4, 14), (1.5, 11.5), (1.5, 8), (4, 6), (7, 7), (8.5, 9)]]),
    " ": (6, []),
    ".": (5, [[(2.5, 1)]]),
    ",": (5, [[(3, 2), (2, -2)]]),
    ":": (5, [[(2.5, 9)], [(2.5, 2)]]),
    ";": (5, [[(2.5, 9)], [(3, 3), (2, -2)]]),
    "'": (4, [[(2.5, 14), (1.5, 10)]]),
    '"': (6, [[(2, 14), (1, 10)], [(5, 14), (4, 10)]]),
    "!": (5, [[(2.5, 14), (2.5, 4.5)], [(2.5, 1)]]),
    "?": (9, [[(2, 11), (4, 14), (7, 14), (8, 11), (5, 7), (5, 4.5)], [(5, 1)]]),
    "-": (8, [[(1, 6), (7, 6)]]),
    "\u2013": (11, [[(0.5, 6), (10.5, 6)]]),
    "\u2014": (16, [[(0.5, 6), (15.5, 6)]]),
    "\u00b7": (5, [[(2.5, 6)]]),
    "&": (11, [[(8, 12), (6, 14), (4, 13), (3, 10), (4, 7), (8, 2)],
               [(4, 7), (2, 3), (3, 0), (6, 0), (9.5, 3.5)]]),
    "%": (12, [[(8.5, 14), (2.5, 0)],
               [(2, 14), (4.5, 14), (4.5, 11), (2, 11), (2, 14)],
               [(6.5, 3), (9, 3), (9, 0), (6.5, 0), (6.5, 3)]]),
    "$": (10, [[(8, 12), (5.5, 14), (2.5, 13), (1.5, 10), (3, 8), (7, 6), (8, 3.5), (6, 0.5), (3, 0), (1.5, 2)],
               [(5, -1), (5, 15)]]),
    "\u00b0": (7, [[(2, 14), (4.5, 14), (5.5, 12.5), (4.5, 11), (2, 11), (1, 12.5), (2, 14)]]),
    "(": (6, [[(5, 14), (3, 10), (2.5, 7), (3, 4), (5, 0)]]),
    ")": (6, [[(1, 14), (3, 10), (3.5, 7), (3, 4), (1, 0)]]),
    "/": (8, [[(6.5, 14), (1.5, 0)]]),
    "+": (9, [[(4.5, 11), (4.5, 3)], [(1, 7), (8, 7)]]),
    "=": (9, [[(1, 9), (8, 9)], [(1, 5), (8, 5)]]),
    "#": (10, [[(4, 14), (3, 0)], [(7, 14), (6, 0)], [(1, 9.5), (9, 9.5)], [(1, 5), (9, 5)]]),
    "*": (8, [[(4, 14), (4, 8)], [(1.5, 12.5), (6.5, 9.5)], [(6.5, 12.5), (1.5, 9.5)]]),
    "_": (10, [[(0, -1.5), (10, -1.5)]]),
}

FALLBACK = (10, [[(1, 0), (1, 14), (9, 14), (9, 0), (1, 0)]])


def glyph_of(ch):
    return GLYPHS.get(ch, FALLBACK)


def text_width(text, size, tracking=0.0):
    """Width in final pixels. `size` is cap height in pixels."""
    scale = size / 14.0
    total = 0.0
    for ch in text:
        adv, _ = glyph_of(ch)
        total += adv * scale + tracking
    if text:
        total -= tracking
    return total


def draw_glyph(cv, ch, x, y_base, size, col, font="serif", weight=1.0):
    """Draw one glyph with its baseline at y_base (final pixels)."""
    adv, strokes = glyph_of(ch)
    scale = size / 14.0
    base_w = max(0.55, size * 0.085) * weight
    for stroke in strokes:
        if len(stroke) == 1:
            px = x + stroke[0][0] * scale
            py = y_base - stroke[0][1] * scale
            cv.stamp(px * SS, py * SS, max(0.9, base_w * SS * 0.7), col)
            continue
        for i in range(len(stroke) - 1):
            (gx1, gy1) = stroke[i]
            (gx2, gy2) = stroke[i + 1]
            w = base_w
            if font == "serif":
                dx = abs(gx2 - gx1)
                dy = abs(gy2 - gy1)
                if dy > dx * 1.6:
                    w = base_w * 1.35
                elif dx > dy * 1.6:
                    w = base_w * 0.78
            cv.line(x + gx1 * scale, y_base - gy1 * scale,
                    x + gx2 * scale, y_base - gy2 * scale, col, w)
        if font == "serif":
            # small end ticks where strokes meet cap / x-height / baseline
            tick = 1.1 * scale
            for (gx, gy) in (stroke[0], stroke[-1]):
                if gy in (0, 10, 14):
                    px = x + gx * scale
                    py = y_base - gy * scale
                    cv.line(px - tick, py, px + tick, py, col, base_w * 0.62)
    return adv * scale


def draw_text(cv, text, x, y_base, size, col, font="serif",
              tracking=0.0, weight=1.0):
    cx = x
    for ch in text:
        cx += draw_glyph(cv, ch, cx, y_base, size, col, font, weight)
        cx += tracking
    return cx - x


def draw_centred(cv, text, cx, y_base, size, col, font="serif",
                 tracking=0.0, weight=1.0):
    w = text_width(text, size, tracking)
    draw_text(cv, text, cx - w / 2.0, y_base, size, col, font, tracking, weight)
    return w


def draw_right(cv, text, x_right, y_base, size, col, font="serif",
               tracking=0.0, weight=1.0):
    w = text_width(text, size, tracking)
    draw_text(cv, text, x_right - w, y_base, size, col, font, tracking, weight)
    return w

# ------------------------------------------------------------------
# Text layout: wrapping, justified columns, headline fitting
# ------------------------------------------------------------------


def wrap_text(text, size, max_w, tracking=0.0):
    words = text.split()
    if not words:
        return []
    space_w = text_width(" ", size, tracking)
    lines = []
    cur = words[0]
    cur_w = text_width(cur, size, tracking)
    for word in words[1:]:
        ww = text_width(word, size, tracking)
        if cur_w + space_w + ww <= max_w:
            cur = cur + " " + word
            cur_w += space_w + ww
        else:
            lines.append(cur)
            cur = word
            cur_w = ww
    lines.append(cur)
    return lines


def draw_justified(cv, text, x, y_top, width, size, leading, col,
                   font="serif", max_lines=99):
    """Justified paragraph; returns y just below the last baseline.
    Lines whose slack per gap would exceed 7px are set ragged."""
    lines = wrap_text(text, size, width)
    lines = lines[:max_lines]
    space_w = text_width(" ", size)
    y = y_top + size
    for idx, line in enumerate(lines):
        words = line.split(" ")
        is_last = (idx == len(lines) - 1)
        if is_last or len(words) < 2:
            draw_text(cv, line, x, y, size, col, font)
        else:
            natural = text_width(line, size)
            slack = width - natural
            gaps = len(words) - 1
            if slack < 0 or slack / gaps > 7.0:
                draw_text(cv, line, x, y, size, col, font)
            else:
                extra = slack / gaps
                cx = x
                for wi, word in enumerate(words):
                    cx += draw_text(cv, word, cx, y, size, col, font)
                    if wi < gaps:
                        cx += space_w + extra
        y += leading
    return y - leading + size * 0.35


def draw_ragged(cv, text, x, y_top, width, size, leading, col,
                font="serif", max_lines=99):
    lines = wrap_text(text, size, width)[:max_lines]
    y = y_top + size
    for line in lines:
        draw_text(cv, line, x, y, size, col, font)
        y += leading
    return y - leading + size * 0.35


def fit_headline(text, max_w, max_lines, start_size, min_size=18.0):
    size = start_size
    while size > min_size:
        lines = wrap_text(text, size, max_w)
        if len(lines) <= max_lines:
            return size, lines
        size -= 1.5
    return min_size, wrap_text(text, min_size, max_w)[:max_lines]


def draw_headline(cv, text, x, y_top, max_w, max_lines, start_size, col=INK):
    size, lines = fit_headline(text, max_w, max_lines, start_size)
    leading = size * 1.21
    y = y_top + size
    for line in lines:
        draw_text(cv, line, x, y, size, col, "serif", weight=1.08)
        y += leading
    return (y - leading + size * 0.3), size


def hrule(cv, x0, x1, y, col, width=1.0):
    cv.line(x0, y, x1, y, col, width)


def vrule(cv, x, y0, y1, col, width=1.0):
    cv.line(x, y0, x, y1, col, width)


def draw_triangle(cv, cx, cy, half, up, col):
    if up:
        pts = [(cx, cy - half), (cx - half, cy + half * 0.8), (cx + half, cy + half * 0.8)]
    else:
        pts = [(cx, cy + half), (cx - half, cy - half * 0.8), (cx + half, cy - half * 0.8)]
    cv.fill_polygon(pts, col)


# ------------------------------------------------------------------
# Lead visual: schematic route map of the northern Gulf
# ------------------------------------------------------------------


def draw_route_map(cv, x, y, w, h):
    # sky and sea bands
    cv.fill_rect(x, y, x + w, y + h, PAPER_DEEP)
    sea_top = y + h * 0.52
    cv.fill_rect(x, sea_top, x + w, y + h, SEA)
    # hatched sky texture
    cv.hatch_rect(x + 3, y + 3, x + w - 3, sea_top - 4, SKY, gap=7.0, width=0.6)
    # land masses: Arabia (lower left) and Persia (upper right)
    arabia = [(x, y + h), (x, y + h * 0.58), (x + w * 0.30, y + h * 0.52),
              (x + w * 0.42, y + h * 0.66), (x + w * 0.34, y + h * 0.84),
              (x + w * 0.40, y + h)]
    persia = [(x + w * 0.52, y), (x + w, y), (x + w, y + h * 0.44),
              (x + w * 0.78, y + h * 0.50), (x + w * 0.60, y + h * 0.38),
              (x + w * 0.55, y + h * 0.18)]
    cv.fill_polygon(arabia, LAND)
    cv.fill_polygon(persia, LAND)
    cv.polyline(arabia, INK_SOFT, 1.1, close=True)
    cv.polyline(persia, INK_SOFT, 1.1, close=True)
    # wave ticks on the water
    for i in range(7):
        wx = x + 24 + i * 58
        wy = y + h * 0.74 + (i % 2) * 12
        cv.polyline([(wx, wy), (wx + 7, wy - 3), (wx + 14, wy), (wx + 21, wy - 3)],
                    PAPER, 1.0)
    # nodes and dashed route
    kw = (x + w * 0.26, y + h * 0.60)
    te = (x + w * 0.74, y + h * 0.24)
    steps = 26
    for i in range(steps):
        if i % 2 == 0:
            t0 = i / steps
            t1 = (i + 1) / steps
            cv.line(kw[0] + (te[0] - kw[0]) * t0, kw[1] + (te[1] - kw[1]) * t0,
                    kw[0] + (te[0] - kw[0]) * t1, kw[1] + (te[1] - kw[1]) * t1,
                    NAVY, 1.5)
    cv.fill_circle(te[0], te[1], 4.5, NAVY)
    cv.ring(te[0], te[1], 8.0, NAVY, 1.2)
    # the single red accent: strike point at Kuwait
    cv.fill_circle(kw[0], kw[1], 5.5, RED)
    cv.ring(kw[0], kw[1], 10.0, RED, 1.4)
    for dx, dy in ((-13, -13), (13, -13), (-13, 13), (13, 13)):
        cv.line(kw[0] + dx * 0.55, kw[1] + dy * 0.55, kw[0] + dx, kw[1] + dy, RED, 1.6)
    # labels
    draw_text(cv, "KUWAIT", kw[0] - 62, kw[1] + 30, 13, INK, "sans", tracking=0.6, weight=1.15)
    draw_right(cv, "TEHRAN", te[0] - 12, te[1] + 4, 13, INK, "sans", tracking=0.6, weight=1.15)
    draw_text(cv, "GULF", x + w * 0.44, y + h * 0.86, 12, PAPER, "sans", tracking=1.2, weight=1.1)
    # north arrow
    nx, ny = x + w - 26, y + 30
    cv.line(nx, ny + 10, nx, ny - 10, INK, 1.4)
    draw_triangle(cv, nx, ny - 12, 5, True, INK)
    draw_centred(cv, "N", nx, ny + 26, 11, INK, "sans", weight=1.1)
    cv.frame(x, y, x + w, y + h, INK, 1.5)


# ------------------------------------------------------------------
# Secondary visual: UK net migration bar chart
# ------------------------------------------------------------------


def draw_migration_chart(cv, x, y, w, h, bars):
    draw_text(cv, CONTENT["chart_title"], x, y + 11, 10.5, INK_FAINT, "sans", tracking=0.7)
    top = y + 36
    base = y + h - 16
    plot_h = base - top
    peak = max(v for _, v in bars)
    n = len(bars)
    slot = w / n
    bar_w = slot * 0.52
    for i, (label, val) in enumerate(bars):
        bx = x + i * slot + (slot - bar_w) / 2.0
        bh = max(3.0, plot_h * val / peak)
        col = NAVY if i < n - 1 else NAVY
        cv.fill_rect(bx, base - bh, bx + bar_w, base, col)
        if i == n - 1:
            cv.fill_circle(bx + bar_w / 2.0, base - bh - 7, 3.2, RED)
        draw_centred(cv, str(val), bx + bar_w / 2.0, base - bh - 10, 11, INK, "sans", weight=1.1)
        draw_centred(cv, label, bx + bar_w / 2.0, base + 13, 10.5, INK_FAINT, "sans")
    hrule(cv, x, x + w, base, INK, 1.4)

# ------------------------------------------------------------------
# Page composition
# ------------------------------------------------------------------


def draw_folio(cv, c):
    y = 28
    draw_text(cv, c["folio_left"], MX, y, 10.5, INK_FAINT, "sans", tracking=0.8)
    draw_centred(cv, c["folio_centre"], 512, y, 10.5, INK_FAINT, "sans", tracking=1.2)
    draw_right(cv, c["folio_right"], MX + CW, y, 10.5, INK_FAINT, "sans", tracking=0.8)
    hrule(cv, MX, MX + CW, 38, INK_SOFT, 1.0)


def draw_nameplate(cv):
    title = "THE WORLD TODAY"
    size = 92.0
    w = text_width(title, size, tracking=2.0)
    if w > CW:
        size = size * CW / w
    draw_centred(cv, title, 512, 138, size, INK, "serif", tracking=2.0, weight=1.55)
    hrule(cv, MX, MX + CW, 150, INK, 3.2)
    hrule(cv, MX, MX + CW, 156, INK, 1.0)


def draw_dateline(cv, c):
    y = 182
    draw_text(cv, c["dateline_left"], MX, y, 11, INK_FAINT, "sans", tracking=0.5)
    draw_centred(cv, c["date_line"], 512, y, 15, INK, "serif")
    draw_right(cv, c["dateline_right"], MX + CW, y, 11, INK_FAINT, "sans", tracking=0.5)
    hrule(cv, MX, MX + CW, 192, INK_SOFT, 1.0)


def draw_lead(cv, c):
    top = 202
    draw_text(cv, c["lead_kicker"], MX, top + 13, 13, RED, "sans", tracking=1.0, weight=1.1)
    head_bottom, _ = draw_headline(cv, c["lead_headline"], MX, top + 18, CW, 2, 50.0)
    deck_bottom = draw_ragged(cv, c["lead_deck"], MX, head_bottom + 4, CW,
                              20.5, 24.0, INK_SOFT, "serif", max_lines=2)
    row_top = deck_bottom + 10
    vis_w, vis_h = 444, 204
    draw_route_map(cv, MX, row_top, vis_w, vis_h)
    cap_bottom = draw_ragged(cv, c["lead_caption"], MX, row_top + vis_h + 6,
                             vis_w, 13, 16.5, INK_SOFT, "sans", max_lines=2)
    draw_text(cv, c["lead_credit"], MX, cap_bottom + 14, 10.5, INK_FAINT, "sans")
    credit_bottom = cap_bottom + 18
    # right zone: byline + two justified body columns, no stat block
    rx = MX + vis_w + 24
    rw = MX + CW - rx
    draw_text(cv, c["lead_byline"], rx, row_top + 11, 11, INK_FAINT, "sans", tracking=0.9)
    body_top = row_top + 18
    col_w = (rw - 22) / 2.0
    anchor = row_top + 250
    max_lines = max(1, int((anchor - body_top) / 18.5))
    all_lines = wrap_text(c["lead_body"], 13.5, col_w)
    half = (len(all_lines) + 1) // 2
    col1 = " ".join(all_lines[:half])
    col2 = " ".join(all_lines[half:])
    b1 = draw_justified(cv, col1, rx, body_top, col_w, 13.5, 18.5,
                        INK_SOFT, "serif", max_lines=max_lines)
    b2 = draw_justified(cv, col2, rx + col_w + 22, body_top, col_w, 13.5, 18.5,
                        INK_SOFT, "serif", max_lines=max_lines)
    lead_bottom = max(credit_bottom, b1, b2) + 8
    hrule(cv, MX, MX + CW, lead_bottom, INK, 2.6)
    return lead_bottom


def draw_secondary_story(cv, x, top, kicker, headline, body, with_chart, c):
    draw_text(cv, kicker, x, top + 12.5, 12.5, RED, "sans", tracking=0.9, weight=1.1)
    max_hl = 2 if with_chart else 3
    hb, _ = draw_headline(cv, headline, x, top + 18, SEC_W, max_hl, 26.5)
    y = hb + 5
    if with_chart:
        draw_migration_chart(cv, x, y, SEC_W, 80, c["chart_bars"])
        y = y + 84
    max_lines = max(1, int((SEC_BOTTOM - y) / 18.5))
    draw_justified(cv, body, x, y, SEC_W, 13.5, 18.5, INK_SOFT, "serif",
                   max_lines=max_lines)


def draw_in_brief(cv, x, top, briefs):
    draw_text(cv, "IN BRIEF", x, top + 14, 14, RED, "sans", tracking=1.2, weight=1.15)
    hrule(cv, x, x + SEC_W, top + 20, RED, 1.2)
    y = top + 26
    for i, (label, text) in enumerate(briefs):
        if y > SEC_BOTTOM - 30:
            break
        # label runs inline at the head of the brief (red, sans),
        # the story follows in serif; continuation lines hang flush.
        combined = label + " " + text
        lines = wrap_text(combined, 12.5, SEC_W)[:3]
        ly = y + 12.5
        for li, line in enumerate(lines):
            if li == 0 and line.startswith(label):
                lw = draw_text(cv, label, x, ly, 11, RED, "sans", tracking=0.8, weight=1.1)
                rest = line[len(label):].lstrip()
                if rest:
                    draw_text(cv, rest, x + lw + 6, ly, 12.5, INK_SOFT, "serif")
            else:
                draw_text(cv, line, x, ly, 12.5, INK_SOFT, "serif")
            ly += 15.5
        y = ly - 15.5 + 12.5 * 0.35 + 7
        if i < len(briefs) - 1 and y < SEC_BOTTOM - 18:
            hrule(cv, x, x + SEC_W, y, RULE_GREY, 0.9)
            y += 7


def draw_markets(cv, c):
    hrule(cv, MX, MX + CW, MARKETS_Y - 2, INK, 2.6)
    draw_text(cv, "MARKETS", MX, MARKETS_Y + 22, 13, INK, "sans", tracking=1.2, weight=1.15)
    entries = c["markets"][:4]
    start_x = 176
    slot = (MX + CW - start_x) / 4.0
    for i, (name, value, change) in enumerate(entries):
        ex = start_x + i * slot
        draw_text(cv, name.upper(), ex, MARKETS_Y + 14, 9.5, INK_FAINT, "sans", tracking=0.6)
        vw = draw_text(cv, value, ex, MARKETS_Y + 38, 20, INK, "serif")
        if change > 0:
            col, up = GREEN, True
            pct = "+%.2f%%" % change
        elif change < 0:
            col, up = RED, False
            pct = "%.2f%%" % change
        else:
            col, up = INK, None
            pct = "0.00%"
        ax = ex + vw + 12
        if up is None:
            cv.line(ax - 4, MARKETS_Y + 31, ax + 4, MARKETS_Y + 31, INK, 1.6)
        else:
            draw_triangle(cv, ax, MARKETS_Y + 31, 5, up, col)
        draw_text(cv, pct, ax + 8, MARKETS_Y + 36, 12, col, "sans", weight=1.05)


def draw_footer(cv, c):
    size = 10.0
    tracking = 0.8
    while text_width(c["footer"], size, tracking) > CW and size > 8.0:
        size -= 0.5
    draw_centred(cv, c["footer"], 512, 1016, size, INK_FAINT, "sans", tracking=tracking)


def build_page(c):
    cv = Canvas(W, H, PAPER)
    draw_folio(cv, c)
    draw_nameplate(cv)
    draw_dateline(cv, c)
    lead_bottom = draw_lead(cv, c)
    sec_top = lead_bottom + 10
    for rx in SEC_RULE_X:
        vrule(cv, rx, sec_top, SEC_BOTTOM, RULE_GREY, 0.9)
    draw_secondary_story(cv, SEC_X[0], sec_top, c["sec1_kicker"],
                         c["sec1_headline"], c["sec1_body"], False, c)
    draw_secondary_story(cv, SEC_X[1], sec_top, c["sec2_kicker"],
                         c["sec2_headline"], c["sec2_body"], True, c)
    draw_in_brief(cv, SEC_X[2], sec_top, c["briefs"])
    draw_markets(cv, c)
    draw_footer(cv, c)
    return cv


# ------------------------------------------------------------------
# PNG writer (stdlib only, deterministic)
# ------------------------------------------------------------------


def png_chunk(tag, data):
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def write_png(rgb, path):
    raw = bytearray()
    stride = OUT_W * 3
    for y in range(OUT_H):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", OUT_W, OUT_H, 8, 2, 0, 0, 0)
    blob = (b"\x89PNG\r\n\x1a\n"
            + png_chunk(b"IHDR", ihdr)
            + png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + png_chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(blob)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    canvas = build_page(CONTENT)
    write_png(canvas.downscale(), os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
