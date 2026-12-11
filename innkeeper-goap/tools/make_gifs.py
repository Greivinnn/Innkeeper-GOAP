"""Render the demo GIFs in media/ without screen-recording anything.

How: each demo frame from goap/view.py is printed by rich into a string
of ANSI color codes, then this script paints that text onto an image with
Pillow, one character cell at a time, and saves all frames as a GIF.
The terminal-output GIF does the same with the colored output of
`python main.py scenario ...` and `python main.py stress`.

Needs:  python -m pip install rich pillow
Run from the repo folder:  python tools/make_gifs.py
Fonts: uses DejaVu Sans Mono on Linux, Consolas on Windows, Menlo on macOS.
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from rich.console import Console

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from goap.view import HEIGHT, WIDTH, frames_for, render  # noqa: E402

MEDIA = ROOT / "media"
FONT_SIZE = 15
BG = (24, 25, 33)
FG = (220, 223, 228)
# the 16 basic terminal colors (a dark theme)
BASIC = [(40, 42, 54), (236, 95, 103), (153, 199, 148), (250, 200, 99), (102, 153, 204), (197, 148, 197),
         (95, 179, 179), (205, 211, 222), (101, 115, 126), (255, 120, 120), (180, 230, 160), (255, 225, 120),
         (130, 180, 240), (220, 170, 220), (120, 210, 210), (255, 255, 255)]


def font_paths() -> tuple[str, str]:
    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),
        ("C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/consolab.ttf"),
        ("/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Menlo.ttc"),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular):
            return regular, bold
    raise SystemExit("No monospace font found; edit font_paths() in tools/make_gifs.py")


def xterm256(n: int) -> tuple[int, int, int]:
    if n < 16:
        return BASIC[n]
    if n < 232:
        n -= 16
        steps = [0, 95, 135, 175, 215, 255]
        return steps[n // 36], steps[(n // 6) % 6], steps[n % 6]
    v = 8 + (n - 232) * 10
    return v, v, v


SGR = re.compile(r"\x1b\[([0-9;]*)m")


def parse_ansi(text: str) -> list[list[tuple[str, tuple, tuple, bool]]]:
    """ANSI text -> rows of (char, fg, bg, bold) cells."""
    rows: list[list[tuple[str, tuple, tuple, bool]]] = []
    fg, bg, bold, reverse = FG, BG, False, False
    for line in text.split("\n"):
        row = []
        pos = 0
        for m in list(SGR.finditer(line)) + [None]:
            chunk = line[pos:m.start()] if m else line[pos:]
            for ch in chunk:
                f, b = (bg, fg) if reverse else (fg, bg)
                row.append((ch, f, b, bold))
            if m is None:
                break
            pos = m.end()
            codes = [int(c) if c else 0 for c in m.group(1).split(";")]
            i = 0
            while i < len(codes):
                c = codes[i]
                if c == 0:
                    fg, bg, bold, reverse = FG, BG, False, False
                elif c == 1:
                    bold = True
                elif c == 22:
                    bold = False
                elif c == 7:
                    reverse = True
                elif c == 27:
                    reverse = False
                elif 30 <= c <= 37:
                    fg = BASIC[c - 30]
                elif 90 <= c <= 97:
                    fg = BASIC[c - 90 + 8]
                elif 40 <= c <= 47:
                    bg = BASIC[c - 40]
                elif 100 <= c <= 107:
                    bg = BASIC[c - 100 + 8]
                elif c == 39:
                    fg = FG
                elif c == 49:
                    bg = BG
                elif c in (38, 48) and i + 1 < len(codes):
                    if codes[i + 1] == 5:
                        col = xterm256(codes[i + 2]); i += 2
                    else:
                        col = tuple(codes[i + 2:i + 5]); i += 4
                    if c == 38:
                        fg = col
                    else:
                        bg = col
                i += 1
        rows.append(row)
    return rows


# Box-drawing characters are drawn as lines so panel borders have no gaps.
# Each entry says which sides of the cell the line reaches: (up, down, left, right).
BOX = {"│": (1, 1, 0, 0), "─": (0, 0, 1, 1), "╭": (0, 1, 0, 1), "╮": (0, 1, 1, 0), "╰": (1, 0, 0, 1),
       "╯": (1, 0, 1, 0), "┌": (0, 1, 0, 1), "┐": (0, 1, 1, 0), "└": (1, 0, 0, 1), "┘": (1, 0, 1, 0)}


class Painter:
    def __init__(self, cols: int, rows: int):
        regular, bold = font_paths()
        self.font = ImageFont.truetype(regular, FONT_SIZE)
        self.bold = ImageFont.truetype(bold, FONT_SIZE)
        self.cw = round(self.font.getlength("M"))
        asc, desc = self.font.getmetrics()
        self.ch = asc + desc + 1
        self.cols, self.rows = cols, rows
        self.pad = 12

    def box(self, d: ImageDraw.ImageDraw, char: str, px: int, py: int, colour) -> None:
        up, down, left, right = BOX[char]
        cx, cy = px + self.cw // 2, py + self.ch // 2
        if up:
            d.line([cx, py, cx, cy], fill=colour)
        if down:
            d.line([cx, cy, cx, py + self.ch], fill=colour)
        if left:
            d.line([px, cy, cx, cy], fill=colour)
        if right:
            d.line([cx, cy, px + self.cw, cy], fill=colour)

    def paint(self, ansi: str) -> Image.Image:
        img = Image.new("RGB", (self.cols * self.cw + 2 * self.pad, self.rows * self.ch + 2 * self.pad), BG)
        d = ImageDraw.Draw(img)
        for y, row in enumerate(parse_ansi(ansi)[: self.rows]):
            for x, (char, fg, bg, bold) in enumerate(row[: self.cols]):
                px, py = self.pad + x * self.cw, self.pad + y * self.ch
                if bg != BG:
                    d.rectangle([px, py, px + self.cw - 1, py + self.ch - 1], fill=bg)
                if char in BOX:
                    self.box(d, char, px, py, fg)
                elif char != " ":
                    d.text((px, py), char, font=self.bold if bold else self.font, fill=fg)
        return img


def save_gif(frames: list[tuple[str, float]], painter: Painter, path: Path) -> None:
    # merge identical consecutive frames, then paint
    merged: list[list] = []
    for ansi, secs in frames:
        if merged and merged[-1][0] == ansi:
            merged[-1][1] += secs
        else:
            merged.append([ansi, secs])
    images = [painter.paint(a).quantize(colors=96, method=Image.Quantize.MEDIANCUT) for a, _ in merged]
    durations = [max(40, int(s * 1000)) for _, s in merged]
    images[0].save(path, save_all=True, append_images=images[1:], duration=durations, loop=0,
                   optimize=True, disposal=1)
    print(f"wrote {path.relative_to(ROOT)}  ({len(images)} frames, {path.stat().st_size // 1024} KB)")


def demo_frames(key: str) -> list[tuple[str, float]]:
    out = []
    for frame, secs in frames_for(key, step_delay=0.07):
        buf = io.StringIO()
        Console(file=buf, width=WIDTH, height=HEIGHT, force_terminal=True, color_system="truecolor",
                legacy_windows=False).print(render(frame))
        out.append((buf.getvalue().rstrip("\n"), secs))
    return out


def cli_frames(commands: list[list[str]], rows: int) -> list[tuple[str, float]]:
    """Fake a terminal session: type each command, then reveal its output line by line."""
    env = dict(os.environ, FORCE_COLOR="1")
    env.pop("NO_COLOR", None)
    screen: list[str] = []
    frames: list[tuple[str, float]] = []

    def snap(secs: float) -> None:
        frames.append(("\n".join(screen[-rows:]), secs))

    prompt = "\x1b[32minnkeeper-goap $\x1b[0m "
    for cmd in commands:
        typed = ""
        screen.append(prompt)
        text = "python main.py " + " ".join(cmd)
        for ch in text:
            typed += ch
            screen[-1] = prompt + typed
            snap(0.03)
        snap(0.5)
        out = subprocess.run([sys.executable, "main.py", *cmd], cwd=ROOT, env=env, capture_output=True,
                             text=True, encoding="utf-8").stdout
        for line in out.rstrip("\n").split("\n"):
            screen.append(line)
            snap(0.12)
        snap(2.5)
    screen.append(prompt)
    snap(4.0)
    return frames


def main() -> None:
    MEDIA.mkdir(exist_ok=True)
    painter = Painter(WIDTH, HEIGHT)
    for key, name in [("steal_flour", "demo_steal_flour.gif"), ("occupy_stove", "demo_occupy_stove.gif"),
                      ("pantry_flood", "demo_unseen_pantry_flood.gif"),
                      ("flour_and_stove", "demo_unseen_flour_and_stove.gif"), ("midrun", "demo_mid_run.gif")]:
        save_gif(demo_frames(key), painter, MEDIA / name)
    rows = 34
    save_gif(cli_frames([["scenario", "steal_flour"], ["scenario", "occupy_stove"]], rows),
             Painter(WIDTH, rows), MEDIA / "cli_required_scenarios.gif")
    save_gif(cli_frames([["stress"]], rows), Painter(WIDTH, rows), MEDIA / "cli_stress_test.gif")


if __name__ == "__main__":
    main()
