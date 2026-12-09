#!/usr/bin/env python3
"""Mock LP3 screens and turn real screenshots plus mocks into a captioned storyboard and GIF.

  python3 mockflow.py spec.json            writes <out>/<name>-storyboard.png, <name>.gif, frame PNGs
  python3 mockflow.py spec.json --check    prints each frame's text widths against the screen

With "layout": "flow" the storyboard is a flowchart: each frame sits at its "at": [column, row] and
"edges" draw labelled arrows between frame "id"s, for branches, loops and two-phone interactions.

The spec is JSON (see ../SKILL.md, "Spec"). Needs Pillow. Text is drawn in the device font
(--font, or spec "font"; pull it once with `adb -s <serial> pull /system/fonts/Roboto-Regular.ttf`).
Sizes are calibrated to a 1080x1240 LightOS screencap; mocks are approximations, never evidence.
"""
import json, sys, os
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1240
WHITE, GREY, DIM, BLACK = (255, 255, 255), (187, 187, 187), (110, 110, 110), (0, 0, 0)
MARGIN = 73
# Widest label one of two bar buttons can show, in screencap pixels: 153 dp of half the bar on the
# LP3 (light-chess ActionBarFitTest), at the scale where CANCEL and DECLINE match a real screencap.
BAR_HALF = 364
CAPTION = (255, 214, 120)


def load_font(path, size, weight=None):
    f = ImageFont.truetype(path, size)
    if weight:
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
    return f


class Screen:
    def __init__(self, font, title=None, back=True):
        self.font = font
        self.im = Image.new("RGB", (W, H), BLACK)
        self.d = ImageDraw.Draw(self.im)
        self.body = load_font(font, 54)
        self.title_f = load_font(font, 47)
        self.big = load_font(font, 62)
        self.huge = load_font(font, 96)
        self.small = load_font(font, 40)
        self.bar_f = load_font(font, 50, "Medium")
        self.y = 150
        self.overflow = []
        self.spots = {}  # text -> (x, y) of where a finger would touch it, for "tap"
        if back:
            self.d.line([(82, 35), (55, 60), (82, 85)], fill=WHITE, width=7, joint="curve")
        if title:
            self.d.text((W / 2, 60), title, font=self.title_f, fill=WHITE, anchor="mm")

    def wrap(self, text, font, width=W - MARGIN - 70):
        lines, cur = [], ""
        for word in text.split():
            nxt = (cur + " " + word).strip()
            if self.d.textlength(nxt, font=font) <= width:
                cur = nxt
            else:
                lines.append(cur)
                cur = word
        return lines + [cur]

    def para(self, text, colour, font, gap, lh):
        first = self.wrap(text, font)[0]
        self.spots.setdefault(text, (MARGIN + min(self.d.textlength(first, font=font) / 2, 260), self.y + lh / 2 - 4))
        for ln in self.wrap(text, font):
            self.d.text((MARGIN, self.y), ln, font=font, fill=colour)
            self.y += lh
        self.y += gap

    def item(self, it):
        if "row" in it:      # tappable white row (lists you pick from)
            self.para(it["row"], DIM if it.get("lightened") else WHITE, self.body, 70, 70)
        elif "line" in it:   # lightened Copy line (status, notes)
            self.para(it["line"], WHITE if it.get("white") else GREY, self.body, 42, 66)
        elif "question" in it:  # centred question screen
            y = it.get("y", 360)
            for ln in self.wrap(it["question"], self.big):
                self.d.text((W / 2, y), ln, font=self.big, fill=WHITE, anchor="mm")
                y += 88
            if it.get("sub"):
                self.d.text((W / 2, y + 55), it["sub"], font=self.small, fill=GREY, anchor="mm")
        elif "big" in it:
            self.d.text((W / 2, it.get("y", 470)), it["big"], font=self.huge, fill=WHITE, anchor="mm")
            if it.get("sub"):
                self.d.text((W / 2, it.get("y", 470) + 95), it["sub"], font=self.body, fill=GREY, anchor="mm")
        elif "gap" in it:
            self.y += it["gap"]

    def spaced(self, text, x, align):
        track = 0.22 * self.bar_f.size
        width = sum(self.d.textlength(c, font=self.bar_f) for c in text) + track * (len(text) - 1)
        if align == "right":
            x -= width
        elif align == "center":
            x = (W - width) / 2
        self.spots.setdefault(text, (x + width / 2, 1160))
        for c in text:
            self.d.text((x, 1135), c, font=self.bar_f, fill=WHITE)
            x += self.d.textlength(c, font=self.bar_f) + track
        return width

    def bar(self, spec):
        if not spec:
            return
        half = BAR_HALF
        if isinstance(spec, list):
            for label, x, align in ((spec[0], 85, "left"), (spec[1], W - 85, "right")):
                if self.spaced(label, x, align) > half:
                    self.overflow.append(f"bar label {label!r} is wider than half the bar")
        else:
            self.spaced(spec["center"], 0, "center")


def mock(spec, font):
    s = Screen(font, spec.get("title"), spec.get("back", True))
    for it in spec.get("items", []):
        s.item(it)
    s.bar(spec.get("bar"))
    if s.y > 1090:
        s.overflow.append("page text runs into the bottom bar")
    return s.im, s.overflow, s.spots


def touched(im, tap, spots):
    """The frame with Android's "Show taps" dot where the finger lands: [x, y], or the text of a row,
    line or bar label on the frame (the first one drawn with that text)."""
    if tap == "back":
        tap = [68, 60]
    if isinstance(tap, str):
        if tap not in spots:
            return None
        x, y = spots[tap]
    else:
        x, y = tap
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    r = 52
    d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 120), outline=(255, 255, 255, 220), width=4)
    return Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")


def edited(path, edits, font):
    im = Image.open(path).convert("RGB").resize((W, H))
    d = ImageDraw.Draw(im)
    for e in edits or []:
        x0, y0, x1, y1 = e["box"]
        d.rectangle((x0, y0, x1, y1), fill=BLACK)
        f = load_font(font, e.get("size", 60))
        d.text(((x0 + x1) / 2, (y0 + y1) / 2), e["text"], font=f, fill=WHITE, anchor="mm")
    return im


def captioned(im, text, font):
    c = Image.new("RGB", (W, H + 160), (28, 28, 28))
    c.paste(im, (0, 0))
    d = ImageDraw.Draw(c)
    f = load_font(font, 40)
    lines, cur = [], ""
    for word in (text or "").split():
        nxt = (cur + " " + word).strip()
        if d.textlength(nxt, font=f) < W - 80:
            cur = nxt
        else:
            lines.append(cur)
            cur = word
    for i, ln in enumerate(lines + [cur]):
        d.text((40, H + 22 + i * 52), ln, font=f, fill=CAPTION)
    return c


FW, FH = 540, 700          # a frame on the sheet, caption included
GX, GY = 260, 170          # gaps between columns and rows, room for arrows and their labels
EDGE = (120, 190, 255)


def _arrow(d, pts, label, f):
    d.line(pts, fill=EDGE, width=6, joint="curve")
    (x0, y0), (x1, y1) = pts[-2], pts[-1]
    if x0 == x1:
        s = 1 if y1 > y0 else -1
        head = [(x1, y1), (x1 - 16, y1 - 26 * s), (x1 + 16, y1 - 26 * s)]
    else:
        s = 1 if x1 > x0 else -1
        head = [(x1, y1), (x1 - 26 * s, y1 - 16), (x1 - 26 * s, y1 + 16)]
    d.polygon(head, fill=EDGE)
    if label:
        # The label sits on the arrow's longest segment, on a dark plate so it reads over the line.
        segs = list(zip(pts, pts[1:]))
        (a, b) = max(segs, key=lambda sg: abs(sg[0][0] - sg[1][0]) + abs(sg[0][1] - sg[1][1]))
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        words, lines, cur = label.split(), [], ""
        for w in words:
            nxt = (cur + " " + w).strip()
            if d.textlength(nxt, font=f) <= GX - 30 or not cur:
                cur = nxt
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        lh = f.size + 6
        tw = max(d.textlength(l, font=f) for l in lines)
        top = my - lh * len(lines) / 2
        d.rectangle((mx - tw / 2 - 10, top - 6, mx + tw / 2 + 10, top + lh * len(lines) + 2), fill=(25, 25, 25))
        for i, l in enumerate(lines):
            d.text((mx, top + i * lh + lh / 2), l, font=f, fill=EDGE, anchor="mm")


def flowchart(spec, frames, font):
    """The frames as a flowchart: spec frames' "at" places them, spec "edges" join them."""
    at, ids = {}, {}
    for i, fr in enumerate(spec["frames"]):
        at[i] = tuple(fr.get("at", (i, 0)))
        ids[fr.get("id", str(i + 1))] = i
    cols = max(c for c, _ in at.values()) + 1
    rows = max(r for _, r in at.values()) + 1
    sheet = Image.new("RGB", (cols * (FW + GX) - GX + 80, rows * (FH + GY) - GY + 80), (40, 40, 40))
    box = {}
    for i, f in enumerate(frames):
        c, r = at[i]
        x, y = 40 + c * (FW + GX), 40 + r * (FH + GY)
        sheet.paste(f.resize((FW, FH)), (x, y))
        box[i] = (x, y, x + FW, y + FH)
    d = ImageDraw.Draw(sheet)
    f = load_font(font, 30)
    for e in spec.get("edges", []):
        a, b = box[ids[str(e["from"])]], box[ids[str(e["to"])]]
        if a[1] == b[1]:                      # same row: straight across, at the screen's middle
            y = a[1] + FH * 0.42
            pts = [(a[2], y), (b[0], y)] if b[0] > a[0] else [(a[0], y), (b[2], y)]
        elif a[0] == b[0]:                    # same column: straight down or up
            x = (a[0] + a[2]) / 2
            pts = [(x, a[3]), (x, b[1])] if b[1] > a[1] else [(x, a[1]), (x, b[3])]
        else:                                 # elsewhere: down into the gap, across, then down
            x0, x1 = (a[0] + a[2]) / 2, (b[0] + b[2]) / 2
            if b[1] > a[1]:
                mid = b[1] - GY / 2
                pts = [(x0, a[3]), (x0, mid), (x1, mid), (x1, b[1])]
            else:
                mid = a[1] - GY / 2
                pts = [(x0, a[1]), (x0, mid), (x1, mid), (x1, b[3])]
        _arrow(d, pts, e.get("label", ""), f)
    return sheet


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    spec_path = args[0]
    spec = json.load(open(spec_path))
    base = os.path.dirname(os.path.abspath(spec_path))
    font = os.path.expanduser(spec.get("font", "~/.cache/lp3-mock/Roboto-Regular.ttf"))
    if not os.path.exists(font):
        sys.exit(f"font missing: {font} (adb -s <serial> pull /system/fonts/Roboto-Regular.ttf {os.path.dirname(font)}/)")
    out = os.path.join(base, spec.get("out", "."))
    name = spec.get("name", "flow")
    os.makedirs(out, exist_ok=True)
    frames, problems, clean = [], [], {}
    for i, fr in enumerate(spec["frames"], 1):
        spots = {}
        if "screenshot" in fr:
            im = edited(os.path.join(base, os.path.expanduser(fr["screenshot"])), fr.get("edits"), font)
        else:
            im, over, spots = mock(fr["mock"], font)
            problems += [f"frame {i}: {p}" for p in over]
        if fr.get("tap") is not None:
            dotted = touched(im, fr["tap"], spots)
            if dotted is None:
                problems.append(f"frame {i}: tap {fr['tap']!r} matches no row, line or bar label")
            else:
                clean[len(frames)] = captioned(im, fr.get("caption", ""), font)
                im = dotted
        im.save(os.path.join(out, f"{name}-{i:02d}.png"))
        frames.append(captioned(im, fr.get("caption", ""), font))
    for p in problems:
        print("WARN", p)
    if check:
        return
    small = [f.resize((540, 700)) for f in frames]
    hold, tap_ms = int(spec.get("seconds", 3.2) * 1000), int(spec.get("tap_seconds", 0.9) * 1000)
    gif, durations = [], []
    for i, f in enumerate(small):
        if i in clean:  # the screen as read, then the touch
            gif += [clean[i].resize((540, 700)), f]
            durations += [max(hold - tap_ms, 500), tap_ms]
        else:
            gif.append(f)
            durations.append(hold)
    gif[0].save(os.path.join(out, f"{name}.gif"), save_all=True, append_images=gif[1:], duration=durations, loop=0)
    if spec.get("layout") == "flow":
        flowchart(spec, frames, font).save(os.path.join(out, f"{name}-storyboard.png"))
        print(os.path.join(out, f"{name}-storyboard.png"))
        print(os.path.join(out, f"{name}.gif"))
        return
    per_row = spec.get("per_row", len(small))
    rows = (len(small) + per_row - 1) // per_row
    sheet = Image.new("RGB", (per_row * 560 + 20, rows * 720 + 20), (40, 40, 40))
    for i, f in enumerate(small):
        sheet.paste(f, (20 + (i % per_row) * 560, 20 + (i // per_row) * 720))
    sheet.save(os.path.join(out, f"{name}-storyboard.png"))
    print(os.path.join(out, f"{name}-storyboard.png"))
    print(os.path.join(out, f"{name}.gif"))


if __name__ == "__main__":
    main()
