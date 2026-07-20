"""Generate the Moon Spike alert anatomy poster.

Disposable script — run, tweak, re-run.
Same 'Quiet Surveillance' design language as the main poster.
All status glyphs are drawn primitives — no emoji deps.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ── Output / dimensions ─────────────────────────────────────
W, H = 1080, 1350
OUT = Path(r"C:\Users\Chek\Desktop\market-scanner\moon-spike-anatomy.png")
FONTS = Path(
    r"C:\Users\Chek\AppData\Roaming\Claude\local-agent-mode-sessions\skills-plugin"
    r"\dfec174b-db29-484f-b144-36b4b4802f4f\9ea541a2-abfc-4ba7-bf51-016f8fa819d3"
    r"\skills\canvas-design\canvas-fonts"
)

# ── Palette ─────────────────────────────────────────────────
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
WHITE    = (240, 246, 252)


def F(name, size):
    return ImageFont.truetype(str(FONTS / name), size=size)


TITLE   = F("BigShoulders-Bold.ttf",        84)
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


# ── Glyph primitives (no emoji deps) ──────────────────────
def dot(d, cx, cy, r, color):
    d.ellipse((cx-r, cy-r, cx+r, cy+r), fill=color)


def tri_up(d, cx, cy, size, color):
    d.polygon([(cx, cy-size), (cx-size, cy+size), (cx+size, cy+size)], fill=color)


def tri_down(d, cx, cy, size, color):
    d.polygon([(cx, cy+size), (cx-size, cy-size), (cx+size, cy-size)], fill=color)


def diamond(d, cx, cy, size, color):
    d.polygon([(cx, cy-size), (cx+size, cy), (cx, cy+size), (cx-size, cy)], fill=color)


def warn_tri(d, cx, cy, size, color):
    # Yellow triangle with a vertical exclamation
    d.polygon([(cx, cy-size), (cx-size, cy+size-1), (cx+size, cy+size-1)],
              outline=color, width=2)
    # !  bar
    d.line((cx, cy-3, cx, cy+3), fill=color, width=2)
    d.ellipse((cx-1, cy+5, cx+1, cy+7), fill=color)


def reverse_arrows(d, cx, cy, size, color):
    # Two opposing arrowheads — simple "swap" mark
    # right arrow on top
    d.polygon([(cx-size, cy-3), (cx+size-3, cy-3), (cx+size-3, cy-7),
               (cx+size, cy-1), (cx+size-3, cy+5), (cx+size-3, cy+1),
               (cx-size, cy+1)], fill=color)
    # left arrow on bottom, mirrored
    d.polygon([(cx+size, cy+3), (cx-size+3, cy+3), (cx-size+3, cy-1),
               (cx-size, cy+5), (cx-size+3, cy+11), (cx-size+3, cy+7),
               (cx+size, cy+7)], fill=color)


# ── Faint background grid ──────────────────────────────────
for gx in range(0, W, 60):
    d.line([(gx, 0), (gx, H)], fill=GRID)

MARGIN = 70

# ── Top register ───────────────────────────────────────────
TOP = 56
# tiny crescent
cx, cy, cr = MARGIN + 8, TOP + 6, 7
d.ellipse((cx-cr, cy-cr, cx+cr, cy+cr), fill=PANEL_2, outline=BORDER, width=1)
d.ellipse((cx-cr+4, cy-cr, cx+cr+4, cy+cr), fill=BG)
draw_tracked(d, MARGIN + 28, TOP, "MOON SPIKE  //  GUIDE 002", CAPTION, FG_FAINT)
rl = "ALERT ANATOMY"
draw_tracked(d, W - MARGIN - tracked_w(rl, CAPTION), TOP, rl, CAPTION, FG_FAINT)
hrule(TOP + 22)

# ── Masthead ────────────────────────────────────────────────
title_y = 88
title = "READ AN ALERT"
tw = text_w(title, TITLE)
d.text(((W - tw) // 2, title_y), title, font=TITLE, fill=WHITE)

sub = "how to use a Moon Spike signal"
sw = text_w(sub, SUB)
d.text(((W - sw) // 2, title_y + 96), sub, font=SUB, fill=FG_DIM)
hrule(title_y + 136)


# ── Section I: SPECIMEN ─────────────────────────────────────
y = title_y + 164
draw_tracked(d, MARGIN, y, "I.  SPECIMEN", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "A real Moon Spike alert as it lands in Discord.",
       font=SMALL, fill=FG_DIM)
y += 26

# Discord-style message box
box_w = W - 2 * MARGIN
box_h = 120
bx0, by0 = MARGIN, y
bx1, by1 = bx0 + box_w, by0 + box_h
d.rectangle((bx0, by0, bx1, by1), fill=DISCORD, outline=BORDER, width=1)

# avatar — crescent
av_cx, av_cy, av_r = bx0 + 36, by0 + 36, 17
d.ellipse((av_cx-av_r, av_cy-av_r, av_cx+av_r, av_cy+av_r), fill=PANEL_2, outline=BORDER, width=1)
d.ellipse((av_cx-9, av_cy-9, av_cx+9, av_cy+9), fill=(218, 224, 230))
d.ellipse((av_cx-9+5, av_cy-9, av_cx+9+5, av_cy+9), fill=DISCORD)

# header: "Moon Spike  APP  14:01 ET"
hx = bx0 + 72
hy = by0 + 12
d.text((hx, hy), "Moon Spike", font=BODY_B, fill=WHITE)
hx2 = hx + text_w("Moon Spike", BODY_B) + 10
d.rectangle((hx2, hy + 3, hx2 + 36, hy + 20), fill=(88, 101, 242))
d.text((hx2 + 6, hy + 3), "APP", font=SMALL_B, fill=WHITE)
d.text((hx2 + 48, hy + 3), "Today at 14:01 ET", font=SMALL, fill=FG_FAINT)

# Alert line 1: ● META @ $628.50 (14:01 ET)   [POP] [CONT]
ax = bx0 + 72
ay = by0 + 46
dot(d, ax + 8, ay + 15, 8, GREEN)
d.text((ax + 26, ay), "META", font=MONO_B, fill=WHITE)
tw_t = text_w("META", MONO_B)
d.text((ax + 26 + tw_t + 10, ay), "@ $628.50", font=MONO, fill=FG)
pw = text_w("@ $628.50", MONO)
d.text((ax + 26 + tw_t + 10 + pw + 12, ay), "(14:01 ET)", font=MONO_S, fill=FG_DIM)

# two tags — right aligned: POP (yellow) + CONT (green)
tag2_x1 = bx1 - 16
tag2_x0 = tag2_x1 - 86
d.rectangle((tag2_x0, ay + 1, tag2_x1, ay + 25), outline=GREEN, width=1)
dot(d, tag2_x0 + 14, ay + 13, 4, GREEN)
d.text((tag2_x0 + 24, ay + 3), "CONT", font=SMALL_B, fill=GREEN)

tag1_x1 = tag2_x0 - 8
tag1_x0 = tag1_x1 - 76
d.rectangle((tag1_x0, ay + 1, tag1_x1, ay + 25), outline=YELLOW, width=1)
# little lightning bolt
lx, ly = tag1_x0 + 14, ay + 13
d.line((lx+2, ly-6, lx-2, ly+1), fill=YELLOW, width=2)
d.line((lx-2, ly+1, lx+3, ly+1), fill=YELLOW, width=2)
d.line((lx+3, ly+1, lx-1, ly+7), fill=YELLOW, width=2)
d.text((tag1_x0 + 24, ay + 3), "POP", font=SMALL_B, fill=YELLOW)

# Alert line 2: metrics
ay += 30
d.text((ax + 26, ay),
       "+1.72% bar  ·  day +2.4%  ·  RVOL 5.4x  ·  z 4.1  ·  range 2.8x ATR",
       font=MONO_S, fill=FG)


# ── Section II: ALERT TYPES ────────────────────────────────
y = by1 + 26
draw_tracked(d, MARGIN, y, "II.  TWO KINDS OF ALERT", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "Every alert is one of two trigger types. Trade them differently.",
       font=SMALL, fill=FG_DIM)
y += 26

# two type cards side by side
card_gap = 20
card_w = (box_w - card_gap) // 2
ty0 = y
ty1 = y + 80

def type_card(x, glyph_fn, name, col, line1):
    d.rectangle((x, ty0, x + card_w, ty1), fill=PANEL, outline=col, width=1)
    glyph_fn(x + 22, ty0 + 24)
    d.text((x + 40, ty0 + 14), name, font=H2, fill=col)
    d.text((x + 18, ty0 + 56), line1, font=SMALL, fill=FG_DIM)

def bolt(cx, cy):
    d.line((cx+2, cy-8, cx-3, cy+1), fill=YELLOW, width=3)
    d.line((cx-3, cy+1, cx+4, cy+1), fill=YELLOW, width=3)
    d.line((cx+4, cy+1, cx-2, cy+9), fill=YELLOW, width=3)

def bars_glyph(cx, cy):
    # three rising bars
    d.rectangle((cx-8, cy+2, cx-3, cy+8), fill=BLUE)
    d.rectangle((cx-1, cy-2, cx+4, cy+8), fill=BLUE)
    d.rectangle((cx+6, cy-7, cx+11, cy+8), fill=BLUE)

type_card(MARGIN, bolt, "POP", YELLOW,
          "Explosive — news / halt / big flow.")
type_card(MARGIN + card_w + card_gap, bars_glyph, "GRIND", BLUE,
          "Confirmed trend, momentum building.")

y = ty1 + 26
hrule(y); y += 18


# ── Section III: PARTS ─────────────────────────────────────
draw_tracked(d, MARGIN, y, "III.  PARTS", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "Each piece of an alert, in order.", font=SMALL, fill=FG_DIM)
y += 24

# rows: (drawer_fn, sample_text, sample_color, label, description)
def empty(d, cx, cy): pass

rows = [
    # token | sample | description
    ("dir",      "▲ ▼ ◆",                 "DIRECTION",   "up / down / flat bar"),
    ("text",     "META",                  "TICKER",      "stock symbol from your watchlist"),
    ("text",     "$628.50",               "PRICE",       "close of the firing minute bar"),
    ("text",     "(14:01 ET)",            "TIME",        "end of the 1-min bar, Eastern Time"),
    ("type",     "POP",                   "TYPE",        "POP or GRIND (see section II)"),
    ("bias",     "CONT",                  "BIAS",        "follow / fade call (see section IV)"),
    ("text",     "+1.72% bar",            "BAR MOVE",    "open-to-close % move on this minute"),
    ("text",     "day +2.4%",             "DAY CONTEXT", "% from today's open — extension check"),
    ("text",     "RVOL 5.4x",             "REL VOLUME",  "vs typical volume for this minute of day"),
    ("text",     "z 4.1",                 "Z-SCORE",     "std-deviations above recent volume"),
    ("text",     "range 2.8x ATR",        "RANGE",       "bar high-low vs recent avg true range"),
]
row_h = 25

col1_x = MARGIN + 4
col2_x = MARGIN + 200
col3_x = MARGIN + 345

for kind, sample, name, desc in rows:
    if kind == "dir":
        # render three glyphs side by side
        tri_up(d, col1_x + 10, y + 12, 7, GREEN)
        tri_down(d, col1_x + 40, y + 12, 7, RED)
        diamond(d, col1_x + 70, y + 12, 7, YELLOW)
    elif kind == "bias":
        # mini bias badge
        d.rectangle((col1_x, y + 3, col1_x + 76, y + 20), outline=GREEN, width=1)
        dot(d, col1_x + 11, y + 12, 4, GREEN)
        d.text((col1_x + 20, y + 3), "CONT", font=SMALL_B, fill=GREEN)
    elif kind == "type":
        # mini type badge (POP, yellow)
        d.rectangle((col1_x, y + 3, col1_x + 70, y + 20), outline=YELLOW, width=1)
        lx, ly = col1_x + 12, y + 12
        d.line((lx+2, ly-5, lx-2, ly+1), fill=YELLOW, width=2)
        d.line((lx-2, ly+1, lx+3, ly+1), fill=YELLOW, width=2)
        d.line((lx+3, ly+1, lx-1, ly+6), fill=YELLOW, width=2)
        d.text((col1_x + 22, y + 3), "POP", font=SMALL_B, fill=YELLOW)
    else:
        d.text((col1_x, y), sample, font=MONO_S, fill=FG)

    draw_tracked(d, col2_x, y + 1, name, LABEL, FG, track=2)
    d.text((col3_x, y), desc, font=SMALL, fill=FG_DIM)
    y += row_h

y += 8
hrule(y); y += 18


# ── Section IV: BIAS ───────────────────────────────────────
draw_tracked(d, MARGIN, y, "IV.  BIAS  —  THE FOLLOW/FADE CALL", LABEL, BLUE)
y += 22
d.text((MARGIN, y), "Moon Spike's read on whether the move has more room or is exhausting.",
       font=SMALL, fill=FG_DIM)
y += 26

bias_rows = [
    ("CONT", "dot",  GREEN,
     "Aligned with day, momentum building, day move 0.5%–4%.",
     "Ride it — move has room."),
    ("EXH",  "warn", YELLOW,
     "Same direction but day already extended (>=4%), climactic volume.",
     "Fade or skip — likely the top/bottom tick."),
    ("REV",  "rev",  CYAN,
     "Counter-trend bar on an extended day (>=3% in opposite direction).",
     "Snap-back forming — scalp the bounce."),
    ("—",    "none", FG_DIM,
     "Doesn't fit any clean pattern.",
     "Use your own read — context-dependent."),
]
br_h = 52
for tag, glyph, col, desc, action in bias_rows:
    bx = MARGIN
    # tag badge
    d.rectangle((bx, y + 4, bx + 96, y + 32), outline=col, width=1)
    if glyph == "dot":
        dot(d, bx + 18, y + 19, 5, col)
        d.text((bx + 32, y + 10), tag, font=SMALL_B, fill=col)
    elif glyph == "warn":
        warn_tri(d, bx + 18, y + 21, 9, col)
        d.text((bx + 36, y + 10), tag, font=SMALL_B, fill=col)
    elif glyph == "rev":
        # double-arrow swap
        d.polygon([(bx+10, y+15), (bx+22, y+15), (bx+22, y+12),
                   (bx+28, y+18), (bx+22, y+24), (bx+22, y+21),
                   (bx+10, y+21)], fill=col)
        d.text((bx + 36, y + 10), tag, font=SMALL_B, fill=col)
    else:
        d.line((bx + 14, y + 19, bx + 30, y + 19), fill=col, width=2)
        d.text((bx + 38, y + 10), tag, font=SMALL_B, fill=col)

    d.text((bx + 116, y + 4), desc, font=SMALL, fill=FG)
    d.text((bx + 116, y + 24), action, font=SMALL, fill=FG_DIM)
    y += br_h

# ── Footer ─────────────────────────────────────────────────
y += 6
hrule(y); y += 14
d.text((MARGIN, y), "moon spike  //  quiet surveillance", font=CAPTION, fill=FG_FAINT)
end = "FIG. 002"
d.text((W - MARGIN - text_w(end, CAPTION), y), end, font=CAPTION, fill=FG_FAINT)


img.save(OUT, "PNG", optimize=True)
print(f"wrote {OUT} ({W}x{H})")
