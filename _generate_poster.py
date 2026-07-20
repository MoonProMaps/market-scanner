"""Generate the Moon Spike poster PNG.

Disposable script — run once, then delete.
Embodies the 'Quiet Surveillance' design philosophy.
"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ── Output / dimensions ─────────────────────────────────────
W, H = 1080, 1350
OUT = Path(r"C:\Users\Chek\Desktop\market-scanner\moon-spike-poster.png")
FONTS = Path(
    r"C:\Users\Chek\AppData\Roaming\Claude\local-agent-mode-sessions\skills-plugin"
    r"\dfec174b-db29-484f-b144-36b4b4802f4f\9ea541a2-abfc-4ba7-bf51-016f8fa819d3"
    r"\skills\canvas-design\canvas-fonts"
)

# ── Palette ─────────────────────────────────────────────────
BG       = (13, 17, 23)
PANEL    = (22, 27, 34)
PANEL_2  = (28, 33, 41)
BORDER   = (48, 54, 61)
GRID     = (18, 23, 30)
FG       = (201, 209, 217)
FG_DIM   = (139, 148, 158)
FG_FAINT = (88, 96, 105)
GREEN    = (63, 185, 80)
RED      = (248, 81, 73)
BLUE     = (88, 166, 255)
WHITE    = (240, 246, 252)


def F(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size=size)


# Typography — tuned to fit horizontally and breathe vertically
TITLE   = F("BigShoulders-Bold.ttf",        134)
SUB     = F("InstrumentSans-Regular.ttf",   22)
LABEL   = F("InstrumentSans-Bold.ttf",      13)
H2      = F("InstrumentSans-Bold.ttf",      24)
H_BIG   = F("BigShoulders-Bold.ttf",        40)
BODY    = F("InstrumentSans-Regular.ttf",   21)
BODY_B  = F("InstrumentSans-Bold.ttf",      21)
SMALL   = F("InstrumentSans-Regular.ttf",   17)
MONO    = F("GeistMono-Regular.ttf",        20)
MONO_B  = F("GeistMono-Bold.ttf",           20)
CAPTION = F("GeistMono-Regular.ttf",        12)


img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)


def text_w(s: str, font) -> int:
    b = font.getbbox(s); return b[2] - b[0]


def text_h(font) -> int:
    a, dsc = font.getmetrics(); return a + dsc


def draw_tracked(d, x, y, s, font, fill, track=3):
    cur = x
    for ch in s:
        d.text((cur, y), ch, font=font, fill=fill)
        cur += text_w(ch, font) + track
    return cur - x


def tracked_w(s, font, track=3) -> int:
    return sum(text_w(c, font) for c in s) + (len(s) - 1) * track


def hrule(y, x0=70, x1=W-70, color=BORDER):
    d.line([(x0, y), (x1, y)], fill=color)


# ── Faint background grid (whispered surveillance gridlines)
for gx in range(0, W, 60):
    d.line([(gx, 0), (gx, H)], fill=GRID)

MARGIN = 70

# ── Top register ───────────────────────────────────────────
TOP = 60
# tiny crescent glyph at the very start
cx, cy, cr = MARGIN + 8, TOP + 6, 7
d.ellipse((cx-cr, cy-cr, cx+cr, cy+cr), fill=PANEL_2, outline=BORDER, width=1)
d.ellipse((cx-cr+4, cy-cr, cx+cr+4, cy+cr), fill=BG)
draw_tracked(d, MARGIN + 28, TOP, "MOON SPIKE  //  INSTRUMENT 001", CAPTION, FG_FAINT)
rl = "REV. 2026·05·28"
draw_tracked(d, W - MARGIN - tracked_w(rl, CAPTION), TOP, rl, CAPTION, FG_FAINT)
hrule(TOP + 24)

# ── Masthead ────────────────────────────────────────────────
# Title centered horizontally, large but fits the canvas
title = "MOON SPIKE"
tw = text_w(title, TITLE)
title_y = 108
title_x = (W - tw) // 2
d.text((title_x, title_y), title, font=TITLE, fill=WHITE)

# Subtitle
sub = "Live spike radar  ·  327 optionable stocks"
sw = text_w(sub, SUB)
sub_y = title_y + 156
d.text(((W - sw) // 2, sub_y), sub, font=SUB, fill=FG_DIM)

# Index nav
ix_y = sub_y + 56
hrule(ix_y - 12)
nav = "I. OBSERVATION     II. CRITERIA     III. CADENCE     IV. SCOPE     V. NEGATIVE SPACE"
nw = tracked_w(nav, CAPTION)
draw_tracked(d, (W - nw) // 2, ix_y, nav, CAPTION, FG_FAINT)
hrule(ix_y + 22)

# ── Section I: OBSERVATION ─────────────────────────────────
y = ix_y + 56
draw_tracked(d, MARGIN, y, "I.  OBSERVATION", LABEL, BLUE)
y += 32

for line in [
    "A live radar that pings the moment any of 327 optionable",
    "stocks suddenly spikes — and tells me exactly why.",
]:
    d.text((MARGIN, y), line, font=BODY, fill=FG)
    y += text_h(BODY) + 2

y += 14
def dest_row(yy, label, detail):
    d.rectangle((MARGIN+2, yy+9, MARGIN+10, yy+17), fill=BLUE)
    d.text((MARGIN + 26, yy), label, font=BODY_B, fill=FG)
    lw = text_w(label, BODY_B)
    d.text((MARGIN + 26 + lw + 14, yy), detail, font=BODY, fill=FG_DIM)
dest_row(y, "Desktop dashboard", "  live table of every spike")
y += 32
dest_row(y, "Discord channel",   "  phone buzzes when away")
y += 44
hrule(y); y += 26

# ── Section II: CRITERIA ───────────────────────────────────
draw_tracked(d, MARGIN, y, "II.  CRITERIA", LABEL, BLUE)
y += 28
d.text((MARGIN, y), "A bar fires only when both happen the same minute.",
       font=BODY, fill=FG)
y += text_h(BODY) + 16

# Two-column
col_left = MARGIN
col_right = W // 2 + 28
col_top = y

def column(x, head, head_color, rows):
    d.text((x, y), head, font=H2, fill=head_color)
    yy = y + text_h(H2) + 8
    for r in rows:
        d.line((x, yy + 13, x + 12, yy + 13), fill=FG_FAINT, width=1)
        d.text((x + 22, yy), r, font=BODY, fill=FG_DIM)
        yy += text_h(BODY) + 4
    return yy

end_l = column(col_left, "HEAVY VOLUME", FG, [
    "3x typical for that time-of-day",
    "OR  z-score >= 3 on recent bars",
])
end_r = column(col_right, "REAL PRICE ACTION", FG, [
    "0.5%+ move in a single minute",
    "OR  bar range >= 2x ATR",
])

# AND badge centered between columns
mid_x = W // 2
and_y = col_top + 8
d.rectangle((mid_x - 28, and_y - 2, mid_x + 28, and_y + 28), outline=BORDER, width=1)
aw = text_w("AND", LABEL)
d.text((mid_x - aw//2, and_y + 6), "AND", font=LABEL, fill=BLUE)

y = max(end_l, end_r) + 18
phrase = "Volume alone = noise.  Price alone = noise.  Both together = something real."
pw = text_w(phrase, BODY)
d.text(((W - pw) // 2, y), phrase, font=BODY, fill=FG_DIM)
y += text_h(BODY) + 22
hrule(y); y += 26

# ── III + IV ───────────────────────────────────────────────
draw_tracked(d, MARGIN, y, "III.  CADENCE", LABEL, BLUE)
draw_tracked(d, W//2 + 28, y, "IV.  SCOPE", LABEL, BLUE)
y += 28

d.text((MARGIN, y), "60–90 seconds", font=H_BIG, fill=GREEN)
d.text((W//2 + 28, y), "9:35 – 15:55 ET", font=H_BIG, fill=GREEN)
y += 48
d.text((MARGIN, y), "from spike-start to phone-buzz.", font=SMALL, fill=FG_DIM)
d.text((W//2 + 28, y), "live during US market hours.", font=SMALL, fill=FG_DIM)
y += 24
d.text((MARGIN, y), "Catches the ignition, not the aftermath.", font=SMALL, fill=FG_DIM)
d.text((W//2 + 28, y), "Sleeps overnight & on weekends.", font=SMALL, fill=FG_DIM)
y += 34
hrule(y); y += 22

# ── V: WHAT IT IS NOT ──────────────────────────────────────
draw_tracked(d, MARGIN, y, "V.  NEGATIVE SPACE  —  WHAT IT IS NOT", LABEL, BLUE)
y += 32

nots = [
    "Doesn't trade — pure alerter.",
    "Doesn't predict direction.",
    "Doesn't say buy or sell.",
]
for n in nots:
    cx, cy = MARGIN + 8, y + 12
    d.line((cx-6, cy-6, cx+6, cy+6), fill=RED, width=2)
    d.line((cx-6, cy+6, cx+6, cy-6), fill=RED, width=2)
    d.text((MARGIN + 28, y), n, font=BODY, fill=FG)
    y += text_h(BODY) + 2

y += 8
d.text((MARGIN, y), "A radar. Not a strategy.", font=BODY_B, fill=FG)
y += text_h(BODY_B) + 14

# ── Specimen panel ─────────────────────────────────────────
panel_h = 124
panel_y0 = y
panel_y1 = y + panel_h
d.rectangle((MARGIN, panel_y0, W-MARGIN, panel_y1), fill=PANEL, outline=BORDER, width=1)
d.rectangle((MARGIN, panel_y0, W-MARGIN, panel_y0 + 24), fill=PANEL_2)

draw_tracked(d, MARGIN + 16, panel_y0 + 6, "SPECIMEN  //  LIVE ALERT", CAPTION, FG_FAINT)
for i, c in enumerate([(248,81,73),(218,153,34),(63,185,80)]):
    d.ellipse((W-MARGIN - 22 - i*16, panel_y0 + 9, W-MARGIN - 14 - i*16, panel_y0 + 17), fill=c)

ax = MARGIN + 24
ay = panel_y0 + 44
d.ellipse((ax, ay + 8, ax + 18, ay + 26), fill=GREEN)
d.text((ax + 30, ay), "META", font=MONO_B, fill=FG)
tw_t = text_w("META", MONO_B)
d.text((ax + 30 + tw_t + 14, ay), "@ $628.50", font=MONO, fill=FG_DIM)
ts = "14:01 ET"
d.text((W-MARGIN - 24 - text_w(ts, MONO), ay), ts, font=MONO, fill=FG_FAINT)

ay += 36
d.text((ax + 30, ay), "+0.82% bar    RVOL 5.4x    z 4.1    range 2.8x ATR",
       font=MONO, fill=GREEN)

# bottom register baked INTO the specimen panel's top strip
# (already drawn). Nothing more below the panel.

img.save(OUT, "PNG", optimize=True)
print(f"wrote {OUT} ({W}x{H})")
