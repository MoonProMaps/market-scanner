"""Generate the Unusual Option Activity guide card (FIG. 003).

Companion to moon-spike-anatomy.png. Same 'Quiet Surveillance' design language.
All glyphs are drawn primitives — no emoji deps.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1350
OUT = Path(r"C:\Users\Chek\Desktop\market-scanner\moon-spike-uoa-guide.png")
FONTS = Path(
    r"C:\Users\Chek\AppData\Roaming\Claude\local-agent-mode-sessions\skills-plugin"
    r"\dfec174b-db29-484f-b144-36b4b4802f4f\9ea541a2-abfc-4ba7-bf51-016f8fa819d3"
    r"\skills\canvas-design\canvas-fonts"
)

BG       = (13, 17, 23)
PANEL    = (22, 27, 34)
PANEL_2  = (28, 33, 41)
DISCORD  = (40, 46, 56)
BORDER   = (48, 54, 61)
GRID     = (18, 23, 30)
FG       = (201, 209, 217)
FG_DIM   = (139, 148, 158)
FG_FAINT = (88, 96, 105)
GREEN    = (63, 185, 80)
RED      = (248, 81, 73)
BLUE     = (88, 166, 255)
CYAN     = (102, 217, 232)
YELLOW   = (218, 153, 34)
GOLD     = (231, 183, 60)
WHITE    = (240, 246, 252)


def F(name, size):
    return ImageFont.truetype(str(FONTS / name), size=size)


TITLE   = F("BigShoulders-Bold.ttf",        78)
SUB     = F("InstrumentSans-Regular.ttf",   19)
LABEL   = F("InstrumentSans-Bold.ttf",      13)
H2      = F("InstrumentSans-Bold.ttf",      20)
BODY    = F("InstrumentSans-Regular.ttf",   17)
BODY_B  = F("InstrumentSans-Bold.ttf",      17)
SMALL   = F("InstrumentSans-Regular.ttf",   14)
SMALL_B = F("InstrumentSans-Bold.ttf",      14)
MONO    = F("GeistMono-Regular.ttf",        18)
MONO_B  = F("GeistMono-Bold.ttf",           18)
MONO_S  = F("GeistMono-Regular.ttf",        14)
CAPTION = F("GeistMono-Regular.ttf",        12)

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)


def text_w(s, font):
    b = font.getbbox(s); return b[2] - b[0]


def text_h(font):
    a, dsc = font.getmetrics(); return a + dsc


def draw_tracked(d, x, y, s, font, fill, track=3):
    cur = x
    for ch in s:
        d.text((cur, y), ch, font=font, fill=fill)
        cur += text_w(ch, font) + track
    return cur - x


def tracked_w(s, font, track=3):
    return sum(text_w(c, font) for c in s) + (len(s) - 1) * track


def hrule(y, x0=70, x1=W-70, color=BORDER):
    d.line([(x0, y), (x1, y)], fill=color)


def dot(cx, cy, r, color):
    d.ellipse((cx-r, cy-r, cx+r, cy+r), fill=color)


def wave(cx, cy, col):
    # small stylized wave/tilde
    pts1 = [(cx-12, cy+3), (cx-6, cy-3), (cx, cy+3), (cx+6, cy-3), (cx+12, cy+3)]
    d.line(pts1, fill=col, width=2, joint="curve")
    pts2 = [(cx-12, cy+9), (cx-6, cy+3), (cx, cy+9), (cx+6, cy+3), (cx+12, cy+9)]
    d.line(pts2, fill=col, width=2, joint="curve")


for gx in range(0, W, 60):
    d.line([(gx, 0), (gx, H)], fill=GRID)

MARGIN = 70

# ── Top register ───────────────────────────────────────────
TOP = 56
cx, cy, cr = MARGIN + 8, TOP + 6, 7
d.ellipse((cx-cr, cy-cr, cx+cr, cy+cr), fill=PANEL_2, outline=BORDER, width=1)
d.ellipse((cx-cr+4, cy-cr, cx+cr+4, cy+cr), fill=BG)
draw_tracked(d, MARGIN + 28, TOP, "MOON SPIKE  //  GUIDE 003", CAPTION, FG_FAINT)
rl = "OPTIONS FLOW"
draw_tracked(d, W - MARGIN - tracked_w(rl, CAPTION), TOP, rl, CAPTION, FG_FAINT)
hrule(TOP + 22)

# ── Masthead (two lines) ───────────────────────────────────
title_y = 92
for i, line in enumerate(["UNUSUAL OPTION", "ACTIVITY"]):
    tw = text_w(line, TITLE)
    d.text(((W - tw) // 2, title_y + i * 70), line, font=TITLE, fill=WHITE)

sub = "the second Moon Spike alert type — smart-money flow"
sw = text_w(sub, SUB)
d.text(((W - sw) // 2, title_y + 150), sub, font=SUB, fill=FG_DIM)
hrule(title_y + 192)

# ── Section I: SPECIMEN ─────────────────────────────────────
y = title_y + 220
draw_tracked(d, MARGIN, y, "I.  SPECIMEN", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "A real Unusual Option Activity alert in Discord.",
       font=SMALL, fill=FG_DIM)
y += 26

box_w = W - 2 * MARGIN
box_h = 116
bx0, by0 = MARGIN, y
bx1, by1 = bx0 + box_w, by0 + box_h
d.rectangle((bx0, by0, bx1, by1), fill=DISCORD, outline=BORDER, width=1)

# avatar crescent
av_cx, av_cy, av_r = bx0 + 36, by0 + 34, 17
d.ellipse((av_cx-av_r, av_cy-av_r, av_cx+av_r, av_cy+av_r), fill=PANEL_2, outline=BORDER, width=1)
d.ellipse((av_cx-9, av_cy-9, av_cx+9, av_cy+9), fill=(218, 224, 230))
d.ellipse((av_cx-9+5, av_cy-9, av_cx+9+5, av_cy+9), fill=DISCORD)

hx = bx0 + 72
hy = by0 + 12
d.text((hx, hy), "Moon Spike", font=BODY_B, fill=WHITE)
hx2 = hx + text_w("Moon Spike", BODY_B) + 10
d.rectangle((hx2, hy + 3, hx2 + 36, hy + 20), fill=(88, 101, 242))
d.text((hx2 + 6, hy + 3), "APP", font=SMALL_B, fill=WHITE)

# line 1: 🌊 Unusual Option Activity — GOLDEN   ● AMD 502.5C
ax = bx0 + 72
ay = by0 + 42
wave(ax + 12, ay + 8, CYAN)
d.text((ax + 32, ay), "Unusual Option Activity", font=BODY_B, fill=WHITE)
lblw = text_w("Unusual Option Activity", BODY_B)
# GOLDEN pill
gx = ax + 32 + lblw + 10
d.rectangle((gx, ay, gx + 70, ay + 20), outline=GOLD, width=1)
d.text((gx + 9, ay + 2), "GOLDEN", font=SMALL_B, fill=GOLD)
# contract right side
dot(bx1 - 150, ay + 9, 7, GREEN)
d.text((bx1 - 136, ay), "AMD 502.5C", font=MONO_B, fill=WHITE)

# line 2: stats
ay += 30
d.text((ax + 32, ay), "1,898 vol  vs  93 OI  (20.4x)  ·  $3.1M premium  ·  CALLS",
       font=MONO_S, fill=FG)

# ── Section II: WHAT IT MEANS ──────────────────────────────
y = by1 + 26
draw_tracked(d, MARGIN, y, "II.  WHAT IT MEANS", LABEL, BLUE)
y += 26
for line in [
    "Someone traded far more contracts at a strike than normal — big volume",
    "against the existing open interest, with real money behind it. That's a",
    "large, fast, directional bet. Options often light up BEFORE the stock.",
]:
    d.text((MARGIN, y), line, font=BODY, fill=FG_DIM)
    y += text_h(BODY) + 3
y += 12
hrule(y); y += 20

# ── Section III: PARTS ─────────────────────────────────────
draw_tracked(d, MARGIN, y, "III.  PARTS", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "Each piece of the alert.", font=SMALL, fill=FG_DIM)
y += 26

col1_x = MARGIN + 4
col2_x = MARGIN + 230
col3_x = MARGIN + 360
row_h = 27

rows = [
    ("wave",   "",                "FLOW TAG",   "the wave icon marks an options-flow alert"),
    ("gold",   "GOLDEN",          "GOLDEN",     "premium over $1M — highest conviction"),
    ("dirdot", "",                "LEAN",       "green = calls (bullish) / red = puts (bearish)"),
    ("text",   "AMD 502.5C",      "CONTRACT",   "ticker, strike, call (C) or put (P)"),
    ("text",   "1,898 vs 93",     "VOL / OI",   "today's volume vs existing open interest"),
    ("text",   "20.4x",           "RATIO",      "vol / OI — 5x or more is unusual"),
    ("text",   "$3.1M",           "PREMIUM",    "dollars traded at the strike = size of bet"),
]
for kind, sample, name, desc in rows:
    if kind == "wave":
        wave(col1_x + 14, y + 11, CYAN)
    elif kind == "gold":
        d.rectangle((col1_x, y + 2, col1_x + 70, y + 20), outline=GOLD, width=1)
        d.text((col1_x + 9, y + 3), "GOLDEN", font=SMALL_B, fill=GOLD)
    elif kind == "dirdot":
        dot(col1_x + 10, y + 11, 6, GREEN)
        dot(col1_x + 32, y + 11, 6, RED)
    else:
        d.text((col1_x, y), sample, font=MONO_S, fill=FG)
    draw_tracked(d, col2_x, y + 1, name, LABEL, FG, track=2)
    d.text((col3_x, y), desc, font=SMALL, fill=FG_DIM)
    y += row_h

y += 8
hrule(y); y += 20

# ── Section IV: HOW TO READ ────────────────────────────────
draw_tracked(d, MARGIN, y, "IV.  HOW TO READ IT", LABEL, BLUE)
y += 28

reads = [
    (GREEN,  "Green / CALLS",  "bullish positioning — bet on the stock rising."),
    (RED,    "Red / PUTS",     "bearish positioning — bet on the stock falling."),
    (GOLD,   "GOLDEN",         "$1M+ premium — the strongest conviction signal."),
    (BLUE,   "Leading signal", "flow often shows up before the stock moves."),
    (CYAN,   "Best combo",     "this flow + a Price Spike on one ticker = top edge."),
]
for col, head, desc in reads:
    dot(MARGIN + 6, y + 10, 5, col)
    d.text((MARGIN + 24, y), head, font=BODY_B, fill=col)
    hw = text_w(head, BODY_B)
    d.text((MARGIN + 24 + hw + 12, y), "— " + desc, font=BODY, fill=FG_DIM)
    y += text_h(BODY) + 10

# ── Footer ─────────────────────────────────────────────────
y += 6
hrule(y); y += 14
d.text((MARGIN, y), "moon spike  //  quiet surveillance", font=CAPTION, fill=FG_FAINT)
end = "FIG. 003"
d.text((W - MARGIN - text_w(end, CAPTION), y), end, font=CAPTION, fill=FG_FAINT)

img.save(OUT, "PNG", optimize=True)
print(f"wrote {OUT} ({W}x{H})")
