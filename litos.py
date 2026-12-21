#!/usr/bin/env python3
"""LiTOS - generator of flat, dense photolithography-mask images (PNG / SVG).

Parameters come from command-line flags or from an interactive wizard.
The interface is available in English (US) and Polish: see --lang.

Run `python litos.py --help` for the full option list.
"""
import argparse
import base64
import io
import os
import re
import shutil
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

SS = 2            # mask supersampling factor (anti-aliasing)
MAX_SIDE = 6000   # maximum image side in pixels
LANGS = ("en", "pl")

PATTERNS = ["grating-h", "grating-v", "grating-h-fine", "grating-mixed", "contacts", "contacts-fine",
            "serpentine", "comb", "concentric", "maze", "maze-fine", "crosses"]

# name -> (start hue, hue span, saturation); hue on the 0..1 HSV wheel
PALETTES = {
    "rainbow": (0.00, 1.00, 0.88),
    "ocean": (0.42, 0.12, 0.88),
    "fire": (-0.02, 0.07, 0.95),
    "gold": (0.075, 0.03, 0.90),
    "neon": (0.50, 0.20, 0.90),
    "forest": (0.20, 0.10, 0.85),
}

# ====================== translations ======================
STR = {
    "en": {
        "desc": "Generate flat, dense images of photolithography masks (chrome on glass) as PNG and/or SVG. "
                "Run with no arguments to start the interactive wizard.",
        "examples": "Examples:",
        "ex1": "interactive wizard",
        "ex2": "10x7 grid, fixed seed, fire palette",
        "ex3": "black & white, two pattern types, SVG + terminal preview",
        "ex4": "custom colors",
        "ex5": "wizard prefilled from flags, Polish interface",
        "g_layout": "size and grid",
        "g_colors": "colors",
        "g_output": "output",
        "h_width": "image width in px (default 2400)",
        "h_height": "image height in px (default 1600)",
        "h_cols": "number of cell columns (default 8)",
        "h_rows": "number of cell rows (default 6)",
        "h_gap": "gap between cells in px (default 10)",
        "h_margin": "margin around the grid in px (default 7)",
        "h_seed": "seed; the same seed gives the same image (default: random)",
        "h_patterns": "comma-separated pattern list or 'all' (see --list-patterns)",
        "h_palette": "color palette (default rainbow)",
        "h_intensity": "rainbow intensity 0..3: 0 = single hue, 1 = full palette (default 1)",
        "h_chrome": "custom chrome color, e.g. '#ffcc00' (overrides the palette)",
        "h_glass": "custom glass color, e.g. '#05080f'",
        "h_bw": "black & white mode: white chrome on black glass",
        "h_output": "output file: PNG (or .svg for SVG only) (default litos.png)",
        "h_svg": "also write a vector SVG file",
        "h_preview": "show a thumbnail in the terminal when done",
        "h_interactive": "run the wizard, using flag values as defaults",
        "h_list_patterns": "list the available patterns and exit",
        "h_list_palettes": "list the available palettes and exit",
        "h_lang": "interface language: en or pl (skips the language question of the wizard; "
                  "without it, non-interactive runs auto-detect the language)",
        "metavar_file": "FILE",
        "pattern.grating-h": "horizontal grating (coarse)",
        "pattern.grating-v": "vertical grating (coarse)",
        "pattern.grating-h-fine": "horizontal grating (fine)",
        "pattern.grating-mixed": "vertical + horizontal gratings (fine)",
        "pattern.contacts": "square contact array (large)",
        "pattern.contacts-fine": "square contact array (small)",
        "pattern.serpentine": "serpentine",
        "pattern.comb": "interdigitated combs",
        "pattern.concentric": "concentric squares",
        "pattern.maze": "maze (coarse)",
        "pattern.maze-fine": "maze (fine)",
        "pattern.crosses": "alignment marks (crosses in boxes)",
        "palettes_line": "Palettes: {names}  (plus --bw, --chrome, --glass)",
        "generating": "Generating {w}x{h}, grid {cols}x{rows}, seed {seed}, {mode}...",
        "mode_bw": "black & white",
        "mode_palette": "palette {p}",
        "saved_png": "Saved image: {path}",
        "saved_svg": "Saved SVG: {path} ({n} rectangles, {kb} KB)",
        "done": "Done in {s:.1f} s.",
        "preview_skipped": "(preview skipped: standard output is not a terminal)",
        "interrupted": "Interrupted.",
        "error": "Error: {msg}",
        "e_hex": "invalid HEX color: {v!r} (expected e.g. #ffcc00)",
        "e_patterns": "unknown patterns: {names} (see --list-patterns)",
        "e_patterns_empty": "(empty list)",
        "e_range": "value must be in the range {lo}..{hi}",
        "e_cells_small": "cells are too small: reduce --cols/--rows/--gap/--margin or increase the image size",
        "e_cells_small2": "cells are too small for the patterns: reduce --cols/--rows or increase the image size",
        "e_palette": "unknown palette, available: {names}",
        "e_invalid": "invalid value",
        "e_yn": "answer y or n",
        "yn_hint": "y/n",
        "yn_yes": "y",
        "yn_no": "n",
        "w_banner": "=== LiTOS: wizard (press Enter to accept the value in brackets) ===",
        "w_width": "Image width (px)",
        "w_height": "Image height (px)",
        "w_cols": "Number of cell columns",
        "w_rows": "Number of cell rows",
        "w_gap": "Gap between cells (px)",
        "w_margin": "Margin (px)",
        "w_seed": "Seed (Enter = random)",
        "w_patterns_avail": "Available patterns: {names}",
        "w_patterns": "Patterns, comma-separated, or 'all'",
        "w_bw": "Black & white mode?",
        "w_palettes": "Palettes: {names}",
        "w_palette": "Palette",
        "w_intensity": "Rainbow intensity 0..3",
        "w_chrome": "Custom chrome color as HEX (Enter = from palette)",
        "w_glass": "Custom glass color as HEX (Enter = default)",
        "w_output": "Output PNG file",
        "w_svg": "Additional SVG file path (Enter = none)",
        "w_preview": "Show a preview in the terminal?",
    },
    "pl": {
        "desc": "Generuje płaskie, gęste obrazy masek fotolitograficznych (chrom na szkle) jako PNG i/lub SVG. "
                "Uruchomiony bez argumentów startuje interaktywny kreator.",
        "examples": "Przykłady:",
        "ex1": "kreator interaktywny",
        "ex2": "siatka 10x7, stały seed, paleta fire",
        "ex3": "czarno-biały, dwa typy wzorów, SVG + podgląd w terminalu",
        "ex4": "własne kolory",
        "ex5": "kreator z podpowiedziami z flag, interfejs po polsku",
        "g_layout": "rozmiar i siatka",
        "g_colors": "kolory",
        "g_output": "wyjście",
        "h_width": "szerokość obrazu w px (domyślnie 2400)",
        "h_height": "wysokość obrazu w px (domyślnie 1600)",
        "h_cols": "liczba kolumn komórek (domyślnie 8)",
        "h_rows": "liczba wierszy komórek (domyślnie 6)",
        "h_gap": "odstęp między komórkami w px (domyślnie 10)",
        "h_margin": "margines wokół siatki w px (domyślnie 7)",
        "h_seed": "seed; ten sam seed daje ten sam obraz (domyślnie losowy)",
        "h_patterns": "lista wzorów po przecinku albo 'all' (zob. --list-patterns)",
        "h_palette": "paleta kolorów (domyślnie rainbow)",
        "h_intensity": "intensywność tęczy 0..3: 0 = jedna barwa, 1 = pełna paleta (domyślnie 1)",
        "h_chrome": "własny kolor chromu, np. '#ffcc00' (nadpisuje paletę)",
        "h_glass": "własny kolor szkła, np. '#05080f'",
        "h_bw": "tryb czarno-biały: biały chrom na czarnym szkle",
        "h_output": "plik wynikowy: PNG (albo .svg tylko dla SVG) (domyślnie litos.png)",
        "h_svg": "dodatkowo zapisz wektorowy plik SVG",
        "h_preview": "po wygenerowaniu pokaż miniaturę w terminalu",
        "h_interactive": "uruchom kreator, wartości z flag jako domyślne",
        "h_list_patterns": "wypisz dostępne wzory i zakończ",
        "h_list_palettes": "wypisz dostępne palety i zakończ",
        "h_lang": "język interfejsu: en lub pl (pomija pytanie o język w kreatorze; "
                  "bez tej flagi uruchomienia nieinteraktywne wykrywają język automatycznie)",
        "metavar_file": "PLIK",
        "pattern.grating-h": "siatka pozioma (gruba)",
        "pattern.grating-v": "siatka pionowa (gruba)",
        "pattern.grating-h-fine": "siatka pozioma (drobna)",
        "pattern.grating-mixed": "siatka pionowa + pozioma (drobna)",
        "pattern.contacts": "tablica kwadratowych kontaktów (duże)",
        "pattern.contacts-fine": "tablica kwadratowych kontaktów (drobne)",
        "pattern.serpentine": "serpentyna",
        "pattern.comb": "grzebienie (interdigitated)",
        "pattern.concentric": "koncentryczne kwadraty",
        "pattern.maze": "labirynt (gruby)",
        "pattern.maze-fine": "labirynt (drobny)",
        "pattern.crosses": "znaczniki pasowania (krzyże w ramkach)",
        "palettes_line": "Palety: {names}  (oraz --bw, --chrome, --glass)",
        "generating": "Generuję {w}x{h}, siatka {cols}x{rows}, seed {seed}, {mode}...",
        "mode_bw": "czarno-białe",
        "mode_palette": "paleta {p}",
        "saved_png": "Zapisano obraz: {path}",
        "saved_svg": "Zapisano SVG: {path} ({n} prostokątów, {kb} KB)",
        "done": "Gotowe w {s:.1f} s.",
        "preview_skipped": "(podgląd pominięty: standardowe wyjście nie jest terminalem)",
        "interrupted": "Przerwano.",
        "error": "Błąd: {msg}",
        "e_hex": "niepoprawny kolor HEX: {v!r} (oczekiwano np. #ffcc00)",
        "e_patterns": "nieznane wzory: {names} (zob. --list-patterns)",
        "e_patterns_empty": "(pusta lista)",
        "e_range": "wartość musi być w zakresie {lo}..{hi}",
        "e_cells_small": "komórki są za małe: zmniejsz --cols/--rows/--gap/--margin albo zwiększ rozmiar obrazu",
        "e_cells_small2": "komórki są za małe na wzory: zmniejsz --cols/--rows albo zwiększ rozmiar obrazu",
        "e_palette": "nieznana paleta, dostępne: {names}",
        "e_invalid": "niepoprawna wartość",
        "e_yn": "odpowiedz t lub n",
        "yn_hint": "t/n",
        "yn_yes": "t",
        "yn_no": "n",
        "w_banner": "=== LiTOS: kreator (Enter = wartość w nawiasie) ===",
        "w_width": "Szerokość obrazu (px)",
        "w_height": "Wysokość obrazu (px)",
        "w_cols": "Liczba kolumn komórek",
        "w_rows": "Liczba wierszy komórek",
        "w_gap": "Odstęp między komórkami (px)",
        "w_margin": "Margines (px)",
        "w_seed": "Seed (Enter = losowy)",
        "w_patterns_avail": "Dostępne wzory: {names}",
        "w_patterns": "Wzory po przecinku albo 'all'",
        "w_bw": "Tryb czarno-biały?",
        "w_palettes": "Palety: {names}",
        "w_palette": "Paleta",
        "w_intensity": "Intensywność tęczy 0..3",
        "w_chrome": "Własny kolor chromu HEX (Enter = z palety)",
        "w_glass": "Własny kolor szkła HEX (Enter = domyślny)",
        "w_output": "Plik wynikowy PNG",
        "w_svg": "Dodatkowy plik SVG, ścieżka (Enter = nie)",
        "w_preview": "Pokazać podgląd w terminalu?",
    },
}
LANG = "en"


def t(key, **kw):
    s = STR[LANG].get(key) or STR["en"][key]
    return s.format(**kw) if kw else s


def detect_lang():
    """LITOS_LANG, then POSIX locale variables, then the Windows UI language; fallback: en."""
    env = os.environ.get("LITOS_LANG", "").strip().lower()
    if env[:2] in LANGS:
        return env[:2]
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = os.environ.get(var, "").strip().lower()
        if val:
            return "pl" if val.startswith("pl") else "en"
    if os.name == "nt":
        try:
            import ctypes
            langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "pl" if (langid & 0x3FF) == 0x15 else "en"
        except Exception:
            pass
    return "en"


# ====================== helpers ======================
def smooth_noise(w, h, cells, seed):
    r = np.random.default_rng(seed)
    small = r.random((cells[1], cells[0])).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255.0


def hsv2rgb(h, s, v):
    h = (h % 1.0) * 6.0
    i = np.floor(h).astype(int) % 6
    f = h - np.floor(h)
    p = v * (1 - s)
    q = v * (1 - s * f)
    t_ = v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t_, v])
    g = np.choose(i, [t_, v, v, q, p, p])
    b = np.choose(i, [p, p, t_, v, v, q])
    return np.stack([r, g, b], axis=-1)


def parse_hex(s):
    s0 = s
    s = s.strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", s):
        s = "".join(c * 2 for c in s)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ValueError(t("e_hex", v=s0.strip().lstrip("#")))
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(max(0, min(1, c)) * 255)) for c in rgb)


# ====================== mask (drawing + rectangle record) ======================
class Mask:
    """Everything is a union of rectangles; the same record feeds the raster and the SVG."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = {"A": Image.new("L", (w, h), 0), "B": Image.new("L", (w, h), 0)}
        self.draw = {k: ImageDraw.Draw(v) for k, v in self.img.items()}
        self.rects = []
        self.layer = "A"

    def rect(self, x0, y0, x1, y1):
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, self.w), min(y1, self.h)
        if x1 <= x0 or y1 <= y0:
            return
        self.draw[self.layer].rectangle([x0, y0, x1 - 1, y1 - 1], fill=255)
        self.rects.append((x0, y0, x1, y1))

    def frame(self, x0, y0, x1, y1, wd):
        wd = max(1, int(wd))
        self.rect(x0, y0, x1, y0 + wd)
        self.rect(x0, y1 - wd, x1, y1)
        self.rect(x0, y0 + wd, x0 + wd, y1 - wd)
        self.rect(x1 - wd, y0 + wd, x1, y1 - wd)


def grating(m, x0, y0, w, h, pitch, duty, vertical):
    pitch = max(3, pitch)
    n = (w if vertical else h) // pitch
    t_ = max(1, int(pitch * duty))
    for i in range(n):
        o = i * pitch
        if vertical:
            m.rect(x0 + o, y0, x0 + o + t_, y0 + h)
        else:
            m.rect(x0, y0 + o, x0 + w, y0 + o + t_)


def contacts(m, x0, y0, w, h, size, gap):
    step = max(2, size + gap)
    for j in range(h // step):
        for i in range(w // step):
            m.rect(x0 + i * step, y0 + j * step, x0 + i * step + size, y0 + j * step + size)


def serpentine(m, x0, y0, w, h, lw, gap):
    step = lw + gap
    rows = h // step
    for j in range(rows):
        y = y0 + j * step
        if j % 2 == 0:
            m.rect(x0, y, x0 + w - lw - gap, y + lw)
        else:
            m.rect(x0 + lw + gap, y, x0 + w, y + lw)
        if j < rows - 1:
            if j % 2 == 0:
                m.rect(x0 + w - lw - gap, y, x0 + w - gap, y + step + lw)
            else:
                m.rect(x0 + gap, y, x0 + gap + lw, y + step + lw)


def comb(m, x0, y0, w, h, lw, gap):
    spine = lw * 2
    m.rect(x0, y0, x0 + w, y0 + spine)
    m.rect(x0, y0 + h - spine, x0 + w, y0 + h)
    step = (lw + gap) * 2
    for i in range(w // step - 1):
        x = x0 + i * step + gap
        m.rect(x, y0, x + lw, y0 + h - spine - gap)
        x2 = x + lw + gap
        m.rect(x2, y0 + spine + gap, x2 + lw, y0 + h)


def concentric(m, cx, cy, r_max, r0, step, lw):
    r = r0
    step = max(2, step)
    while r <= r_max:
        m.frame(cx - r, cy - r, cx + r + 1, cy + r + 1, lw)
        r += step


def cross(m, cx, cy, ln, lw):
    a = lw // 2
    b = lw - a
    m.rect(cx - ln, cy - a, cx + ln, cy + b)
    m.rect(cx - a, cy - ln, cx + b, cy + ln)


def maze(m, r, x0, y0, w, h, unit, lw):
    unit = max(2, unit)
    gx, gy = w // unit, h // unit
    if gx < 1 or gy < 1:
        return
    a = lw // 2
    b = lw - a
    seen = np.zeros((gy, gx), bool)
    stack = [(0, 0)]
    seen[0, 0] = True

    def node(i, j):
        return x0 + i * unit + unit // 2, y0 + j * unit + unit // 2
    while stack:
        i, j = stack[-1]
        nb = [(i + p, j + q) for p, q in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= i + p < gx and 0 <= j + q < gy and not seen[j + q, i + p]]
        if not nb:
            stack.pop()
            continue
        ni, nj = nb[int(r.integers(len(nb)))]
        seen[nj, ni] = True
        (ax, ay), (bx, by) = node(i, j), node(ni, nj)
        m.rect(min(ax, bx) - a, min(ay, by) - a, max(ax, bx) + b, max(ay, by) + b)
        stack.append((ni, nj))


def draw_pattern(m, kind, rng, x0, y0, w, h, S):
    if kind == "grating-h":
        grating(m, x0, y0, w, h, S(24), 0.5, False)
    elif kind == "grating-v":
        grating(m, x0, y0, w, h, S(20), 0.5, True)
    elif kind == "grating-h-fine":
        grating(m, x0, y0, w, h, S(12), 0.5, False)
    elif kind == "grating-mixed":
        grating(m, x0, y0, w // 2, h, S(10), 0.45, True)
        grating(m, x0 + w // 2 + S(12), y0, w // 2 - S(12), h, S(14), 0.6, False)
    elif kind == "contacts":
        contacts(m, x0, y0, w, h, S(30), S(22))
    elif kind == "contacts-fine":
        contacts(m, x0, y0, w, h, S(14), S(12))
    elif kind == "serpentine":
        serpentine(m, x0, y0, w, h, S(20), S(18))
    elif kind == "comb":
        comb(m, x0, y0, w, h, S(16), S(18))
    elif kind == "concentric":
        concentric(m, x0 + w // 2, y0 + h // 2, min(w, h) // 2 - S(6), S(16), S(24), S(10))
    elif kind == "maze":
        maze(m, rng, x0, y0, w, h, S(40), S(18))
    elif kind == "maze-fine":
        maze(m, rng, x0, y0, w, h, S(24), S(10))
    elif kind == "crosses":
        for a in range(5):
            for b in range(4):
                px, py = x0 + w * (2 * a + 1) // 10, y0 + h * (2 * b + 1) // 8
                cross(m, px, py, S(24), S(8))
                m.frame(px - S(40), py - S(40), px + S(40) + 1, py + S(40) + 1, S(6))


def build_mask(o, rng):
    W, H = o.width * SS, o.height * SS
    gap, margin = o.gap * SS, o.margin * SS
    cols, rows = o.cols, o.rows
    cw = (W - 2 * margin - (cols - 1) * gap) // cols
    ch = (H - 2 * margin - (rows - 1) * gap) // rows
    k = min(cw / 579.0, ch / 512.0)   # element scale relative to the default layout
    if cw < 60 or ch < 60 or k <= 0:
        raise ValueError(t("e_cells_small"))

    def S(v):
        return max(1, int(round(v * k)))

    iw, ih = cw - 2 * S(50), ch - S(62) - S(50)
    if iw < 20 or ih < 20:
        raise ValueError(t("e_cells_small2"))

    m = Mask(W, H)
    HO = np.zeros((o.height, o.width), np.float32)   # per-cell hue offset
    sel = o.patterns
    order = [sel[i % len(sel)] for i in range(cols * rows)]
    rng.shuffle(order)

    # scribe lanes filled with a fine grating, plus a border frame
    m.layer = "B"
    if gap > 6:
        inset = max(1, S(2))
        for i in range(cols - 1):
            x = margin + (i + 1) * cw + i * gap
            grating(m, x + inset, 0, gap - 2 * inset, H, S(6), 0.5, True)
        for j in range(rows - 1):
            y = margin + (j + 1) * ch + j * gap
            grating(m, 0, y + inset, W, gap - 2 * inset, S(6), 0.5, False)
    if margin > 3:
        e = margin - 2
        m.rect(0, 0, W, e)
        m.rect(0, H - e, W, H)
        m.rect(0, 0, e, H)
        m.rect(W - e, 0, W, H)

    tick_step = S(16)
    for idx, kind in enumerate(order):
        cx0 = margin + (idx % cols) * (cw + gap)
        cy0 = margin + (idx // cols) * (ch + gap)
        m.layer = "B"
        m.frame(cx0, cy0, cx0 + cw, cy0 + ch, S(8))
        pad, off = S(34), S(18)
        for px, py in ((cx0 + off, cy0 + off), (cx0 + cw - off - pad, cy0 + off),
                       (cx0 + off, cy0 + ch - off - pad), (cx0 + cw - off - pad, cy0 + ch - off - pad)):
            m.rect(px, py, px + pad, py + pad)
        for n, kk in enumerate(range(0, max(0, cw - S(160)), tick_step)):
            tx = cx0 + S(70) + kk
            m.rect(tx, cy0 + off, tx + S(4), cy0 + off + (S(26) if n % 5 == 0 else S(14)))
        HO[cy0 // SS:(cy0 + ch) // SS, cx0 // SS:(cx0 + cw) // SS] = rng.random() * 0.5
        m.layer = "A"
        draw_pattern(m, kind, rng, cx0 + S(50), cy0 + S(62), iw, ih, S)
    return m, HO


# ====================== colors ======================
def colorize(Cs, Ba, HO, o):
    """Return (chrome, glass): an RGB 0..1 tuple for a solid color or an HxWx3 array."""
    if o.bw:
        return (1.0, 1.0, 1.0), (0.0, 0.0, 0.0)
    chrome = parse_hex(o.chrome) if o.chrome else None
    glass = parse_hex(o.glass) if o.glass else None
    if chrome is not None and glass is not None:
        return chrome, glass
    OH, OW = Cs.shape
    u = (np.arange(OW, dtype=np.float32) / OW)[None, :]
    v = (np.arange(OH, dtype=np.float32) / OH)[:, None]
    n1 = smooth_noise(OW, OH, (6, 5), o.seed + 11)
    n2 = smooth_noise(OW, OH, (24, 18), o.seed + 12)
    f = 1.1 * u + 0.5 * v + 0.35 * n1 + 0.08 * n2 + HO * 0.7 + 0.10 * Ba
    del n1, n2
    h0, span, sat = PALETTES[o.palette]
    mean = float(f.mean())
    hue = (h0 + span * mean + span * o.intensity * (f - mean)).astype(np.float32)
    del f
    if chrome is None:
        chrome = hsv2rgb(hue, np.float32(sat), np.float32(1.0)).astype(np.float32)
    if glass is None:
        base = np.array([0.015, 0.025, 0.07], np.float32)
        glass = (base + 0.05 * hsv2rgb(hue + 0.5, np.float32(0.9), np.float32(1.0))).astype(np.float32)
    return chrome, glass


def composite(Cs, chrome, glass):
    a = Cs[..., None]
    c = np.asarray(chrome, np.float32)
    g = np.asarray(glass, np.float32)
    img = g * (1 - a) + c * a
    return Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8))


# ====================== SVG ======================
def png_b64(arr_or_color, size):
    arr = np.asarray(arr_or_color, np.float32)
    im = Image.fromarray((np.clip(arr, 0, 1) * 255).astype(np.uint8))
    im = im.resize(size, Image.BOX)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def write_svg(path, m, chrome, glass, o):
    W, H = m.w, m.h
    lo = (max(1, o.width // 4), max(1, o.height // 4))
    d = "".join("M%d %dh%dv%dh-%dz" % (x0, y0, x1 - x0, y1 - y0, x1 - x0) for x0, y0, x1, y1 in m.rects)

    def fill(c, mask=""):
        if isinstance(c, tuple):
            return '<rect width="%d" height="%d" fill="%s"%s/>' % (W, H, to_hex(c), mask)
        return ('<image width="%d" height="%d" preserveAspectRatio="none" '
                'xlink:href="data:image/png;base64,%s"%s/>' % (W, H, png_b64(c, lo), mask))

    svg = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        'width="%d" height="%d" viewBox="0 0 %d %d">\n'
        '<defs><mask id="m" maskUnits="userSpaceOnUse" x="0" y="0" width="%d" height="%d">'
        '<path fill="#fff" d="%s"/></mask></defs>\n%s\n%s\n</svg>\n'
    ) % (o.width, o.height, W, H, W, H, d, fill(glass), fill(chrome, ' mask="url(#m)"'))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)


# ====================== terminal preview ======================
def terminal_preview(img):
    if os.name == "nt":
        os.system("")   # enables ANSI escape sequences in the Windows console
    if not sys.stdout.isatty():
        print(t("preview_skipped"))
        return
    cols = max(20, min(shutil.get_terminal_size((100, 30)).columns - 1, 110))
    rows2 = max(2, int(round(cols * img.height / img.width)) // 2 * 2)
    px = np.asarray(img.resize((cols, rows2), Image.BOX))
    out = []
    for y in range(0, rows2, 2):
        line = []
        for x in range(cols):
            tr, tg, tb = px[y, x]
            br, bg, bb = px[y + 1, x]
            line.append("\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm\u2580" % (tr, tg, tb, br, bg, bb))
        out.append("".join(line) + "\x1b[0m")
    print("\n".join(out))


# ====================== generation ======================
def generate(o):
    t0 = time.time()
    rng = np.random.default_rng(o.seed)
    mode = t("mode_bw") if o.bw else t("mode_palette", p=o.palette)
    print(t("generating", w=o.width, h=o.height, cols=o.cols, rows=o.rows, seed=o.seed, mode=mode))
    m, HO = build_mask(o, rng)
    a, b = np.asarray(m.img["A"]), np.asarray(m.img["B"])
    size = (o.width, o.height)
    Cs = np.asarray(Image.fromarray(np.maximum(a, b)).resize(size, Image.BOX), np.float32) / 255.0
    Ba = np.asarray(Image.fromarray(b).resize(size, Image.BOX), np.float32) / 255.0
    chrome, glass = colorize(Cs, Ba, HO, o)

    img = None
    if o.png_path:
        img = composite(Cs, chrome, glass)
        img.save(o.png_path, optimize=True)
        print(t("saved_png", path=o.png_path))
    if o.svg_path:
        write_svg(o.svg_path, m, chrome, glass, o)
        print(t("saved_svg", path=o.svg_path, n=len(m.rects), kb=os.path.getsize(o.svg_path) // 1024))
    if o.preview:
        if img is None:
            img = composite(Cs, chrome, glass)
        terminal_preview(img)
    print(t("done", s=time.time() - t0))


# ====================== CLI ======================
def build_parser():
    p = argparse.ArgumentParser(
        prog="litos",
        description=t("desc"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n".join([
            t("examples"),
            "  python litos.py                                    # " + t("ex1"),
            "  python litos.py --cols 10 --rows 7 --seed 5 -p fire -o mask.png   # " + t("ex2"),
            "  python litos.py --bw --patterns maze,comb --svg mask.svg --preview   # " + t("ex3"),
            '  python litos.py --chrome "#ffcc00" --glass "#05080f" -o gold.png   # ' + t("ex4"),
            "  python litos.py -i --palette ocean --lang pl      # " + t("ex5"),
        ]),
    )
    g = p.add_argument_group(t("g_layout"))
    g.add_argument("--width", type=int, default=2400, help=t("h_width"))
    g.add_argument("--height", type=int, default=1600, help=t("h_height"))
    g.add_argument("--cols", type=int, default=8, help=t("h_cols"))
    g.add_argument("--rows", type=int, default=6, help=t("h_rows"))
    g.add_argument("--gap", type=int, default=10, help=t("h_gap"))
    g.add_argument("--margin", type=int, default=7, help=t("h_margin"))
    g.add_argument("-s", "--seed", type=int, default=None, help=t("h_seed"))
    g.add_argument("--patterns", default="all", help=t("h_patterns"))
    c = p.add_argument_group(t("g_colors"))
    c.add_argument("-p", "--palette", default="rainbow", choices=sorted(PALETTES), help=t("h_palette"))
    c.add_argument("--intensity", type=float, default=1.0, help=t("h_intensity"))
    c.add_argument("--chrome", metavar="HEX", help=t("h_chrome"))
    c.add_argument("--glass", metavar="HEX", help=t("h_glass"))
    c.add_argument("--bw", action="store_true", help=t("h_bw"))
    w = p.add_argument_group(t("g_output"))
    w.add_argument("-o", "--output", default="litos.png", help=t("h_output"))
    w.add_argument("--svg", metavar=t("metavar_file"), help=t("h_svg"))
    w.add_argument("--preview", action="store_true", help=t("h_preview"))
    p.add_argument("-i", "--interactive", action="store_true", help=t("h_interactive"))
    p.add_argument("--lang", choices=LANGS, default=None, help=t("h_lang"))
    p.add_argument("--list-patterns", action="store_true", help=t("h_list_patterns"))
    p.add_argument("--list-palettes", action="store_true", help=t("h_list_palettes"))
    return p


def ask(prompt, default, cast=str, check=None):
    while True:
        shown = "" if default in (None, "") else f" [{default}]"
        raw = input(f"{prompt}{shown}: ").strip()
        if raw == "":
            return default
        try:
            val = cast(raw)
            if check:
                check(val)
            return val
        except (ValueError, argparse.ArgumentTypeError) as e:
            print(f"  ! {e}" if str(e) else "  ! " + t("e_invalid"))


def ask_bool(prompt, default):
    d = t("yn_yes") if default else t("yn_no")
    while True:
        raw = input(f"{prompt} ({t('yn_hint')}) [{d}]: ").strip().lower()
        if raw == "":
            return default
        if raw in ("y", "yes", "t", "tak"):
            return True
        if raw in ("n", "no", "nie"):
            return False
        print("  ! " + t("e_yn"))


def in_range(lo, hi):
    def chk(v):
        if not lo <= v <= hi:
            raise ValueError(t("e_range", lo=lo, hi=hi))
    return chk


def check_palette(s):
    if s not in PALETTES:
        raise ValueError(t("e_palette", names=", ".join(sorted(PALETTES))))


def parse_patterns(s):
    if s.strip().lower() in ("all", "wszystkie"):
        return list(PATTERNS)
    names = [x.strip() for x in s.split(",") if x.strip()]
    bad = [n for n in names if n not in PATTERNS]
    if bad or not names:
        raise ValueError(t("e_patterns", names=", ".join(bad or [t("e_patterns_empty")])))
    return names


def wizard(o):
    print(t("w_banner"))
    o.width = ask(t("w_width"), o.width, int, in_range(100, MAX_SIDE))
    o.height = ask(t("w_height"), o.height, int, in_range(100, MAX_SIDE))
    o.cols = ask(t("w_cols"), o.cols, int, in_range(1, 200))
    o.rows = ask(t("w_rows"), o.rows, int, in_range(1, 200))
    o.gap = ask(t("w_gap"), o.gap, int, in_range(0, 500))
    o.margin = ask(t("w_margin"), o.margin, int, in_range(0, 500))
    o.seed = ask(t("w_seed"), o.seed, int)
    print(t("w_patterns_avail", names=", ".join(PATTERNS)))
    o.patterns = ask(t("w_patterns"), o.patterns, str, parse_patterns)
    o.bw = ask_bool(t("w_bw"), o.bw)
    if not o.bw:
        print(t("w_palettes", names=", ".join(sorted(PALETTES))))
        o.palette = ask(t("w_palette"), o.palette, str, check_palette)
        o.intensity = ask(t("w_intensity"), o.intensity, float, in_range(0, 3))
        o.chrome = ask(t("w_chrome"), o.chrome, str, parse_hex)
        o.glass = ask(t("w_glass"), o.glass, str, parse_hex)
    o.output = ask(t("w_output"), o.output)
    o.svg = ask(t("w_svg"), o.svg)
    o.preview = ask_bool(t("w_preview"), o.preview)
    print()


def finalize(o, parser):
    try:
        for name, lo, hi in (("width", 100, MAX_SIDE), ("height", 100, MAX_SIDE), ("cols", 1, 200),
                             ("rows", 1, 200), ("gap", 0, 500), ("margin", 0, 500)):
            in_range(lo, hi)(getattr(o, name))
        in_range(0, 3)(o.intensity)
        o.patterns = parse_patterns(o.patterns) if isinstance(o.patterns, str) else o.patterns
        if o.chrome:
            parse_hex(o.chrome)
        if o.glass:
            parse_hex(o.glass)
    except ValueError as e:
        parser.error(str(e))
    if o.seed is None:
        o.seed = int(np.random.default_rng().integers(0, 2**31 - 1))
    out = o.output or "litos.png"
    o.svg_path = o.svg or None
    o.png_path = out
    if out.lower().endswith(".svg"):
        o.png_path = None
        o.svg_path = o.svg_path or out
    elif not out.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp")):
        o.png_path = out + ".png"


def choose_language(default):
    """Bilingual start-up prompt; returns 'en' or 'pl'."""
    names = {"en": "English (US)", "pl": "Polski"}
    print("Select language / Wybierz język:")
    for n, code in enumerate(LANGS, 1):
        print(f"  {n}) {names[code]}")
    d = LANGS.index(default) + 1
    aliases = {"1": "en", "en": "en", "english": "en", "2": "pl", "pl": "pl", "polski": "pl"}
    while True:
        raw = input(f"Choice / Wybór [{d}]: ").strip().lower()
        if raw == "":
            choice = default
        else:
            choice = aliases.get(raw)
        if choice:
            print()
            return choice
        print("  ! 1 / 2 (en / pl)")


def other_args(argv):
    """Arguments left after removing --lang (which alone must still start the wizard)."""
    rest, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a == "--lang":
            skip = True
        elif not a.startswith("--lang="):
            rest.append(a)
    return rest


def main():
    global LANG
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass
    # the language must be known before the parser (and its help texts) is built
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--lang", choices=LANGS)
    try:
        known, _ = pre.parse_known_args()
    except SystemExit:
        known = argparse.Namespace(lang=None)
    LANG = known.lang or detect_lang()

    # the wizard asks for the language first, unless --lang was given explicitly
    argv = sys.argv[1:]
    wizard_expected = ("-i" in argv or "--interactive" in argv or not other_args(argv))
    info_only = any(a in argv for a in ("-h", "--help", "--list-patterns", "--list-palettes"))
    if wizard_expected and not known.lang and not info_only:
        try:
            LANG = choose_language(LANG)
        except (KeyboardInterrupt, EOFError):
            print("\nInterrupted. / Przerwano.")
            return 130

    parser = build_parser()
    o = parser.parse_args()
    if o.list_patterns:
        for k in PATTERNS:
            print(f"  {k:16s} {t('pattern.' + k)}")
        return 0
    if o.list_palettes:
        print("  " + t("palettes_line", names=", ".join(sorted(PALETTES))))
        return 0
    try:
        if o.interactive or not other_args(sys.argv[1:]):
            wizard(o)
        finalize(o, parser)
        generate(o)
    except (KeyboardInterrupt, EOFError):
        print("\n" + t("interrupted"))
        return 130
    except ValueError as e:
        print(t("error", msg=e), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
