#!/usr/bin/env python3
"""LiTOS - generator plaskich, gestych obrazow masek fotolitograficznych.

Wynik: PNG i/lub SVG (wektorowy). Parametry z flag albo z interaktywnego kreatora.

Przyklady:
  python litos.py                                  # kreator (pyta o wszystko)
  python litos.py --cols 10 --rows 7 --seed 5 -p fire -o maska.png
  python litos.py --bw --patterns maze,comb --svg maska.svg --preview
  python litos.py --chrome "#ffcc00" --glass "#05080f" -o zloto.png
  python litos.py -i --palette ocean               # kreator z podpowiedziami z flag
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

SS = 2            # supersampling maski (antyaliasing)
MAX_SIDE = 6000   # maksymalny bok obrazu w pikselach

PATTERNS = {
    "grating-h": "siatka pozioma (gruba)",
    "grating-v": "siatka pionowa (gruba)",
    "grating-h-fine": "siatka pozioma (drobna)",
    "grating-mixed": "siatka pionowa + pozioma (drobna)",
    "contacts": "tablica kwadratowych kontaktow (duze)",
    "contacts-fine": "tablica kwadratowych kontaktow (drobne)",
    "serpentine": "serpentyna",
    "comb": "grzebienie (interdigitated)",
    "concentric": "koncentryczne kwadraty",
    "maze": "labirynt (gruby)",
    "maze-fine": "labirynt (drobny)",
    "crosses": "znaczniki pasowania (krzyze w ramkach)",
}

# nazwa -> (barwa poczatkowa, rozpietosc barwy, nasycenie); barwa w skali 0..1 (kolo HSV)
PALETTES = {
    "rainbow": (0.00, 1.00, 0.88),
    "ocean": (0.42, 0.12, 0.88),
    "fire": (-0.02, 0.07, 0.95),
    "gold": (0.075, 0.03, 0.90),
    "neon": (0.50, 0.20, 0.90),
    "forest": (0.20, 0.10, 0.85),
}


# ====================== narzedzia ======================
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
    t = v * (1 - s * (1 - f))
    r = np.choose(i, [v, q, p, p, t, v])
    g = np.choose(i, [t, v, v, q, p, p])
    b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], axis=-1)


def parse_hex(s):
    s = s.strip().lstrip("#")
    if re.fullmatch(r"[0-9a-fA-F]{3}", s):
        s = "".join(c * 2 for c in s)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", s):
        raise ValueError(f"niepoprawny kolor HEX: {s!r} (oczekiwano np. #ffcc00)")
    return tuple(int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(max(0, min(1, c)) * 255)) for c in rgb)


# ====================== maska (rysowanie + zapis prostokatow) ======================
class Mask:
    """Wszystko jest suma prostokatow; ten sam zapis sluzy do rastra i do SVG."""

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
    t = max(1, int(pitch * duty))
    for i in range(n):
        o = i * pitch
        if vertical:
            m.rect(x0 + o, y0, x0 + o + t, y0 + h)
        else:
            m.rect(x0, y0 + o, x0 + w, y0 + o + t)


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
    k = min(cw / 579.0, ch / 512.0)   # skala elementow wzgledem ukladu domyslnego
    if cw < 60 or ch < 60 or k <= 0:
        raise ValueError("komorki sa za male: zmniejsz --cols/--rows/--gap/--margin albo zwieksz rozmiar obrazu")

    def S(v):
        return max(1, int(round(v * k)))

    iw, ih = cw - 2 * S(50), ch - S(62) - S(50)
    if iw < 20 or ih < 20:
        raise ValueError("komorki sa za male na wzory: zmniejsz --cols/--rows albo zwieksz rozmiar obrazu")

    m = Mask(W, H)
    HO = np.zeros((o.height, o.width), np.float32)   # przesuniecie barwy na komorke
    sel = o.patterns
    order = [sel[i % len(sel)] for i in range(cols * rows)]
    rng.shuffle(order)

    # pasy ciecia wypelnione drobna siatka, ramka dookola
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


# ====================== kolory ======================
def colorize(Cs, Ba, HO, o):
    """Zwraca (chrome, glass): tuple RGB 0..1 dla koloru jednolitego albo tablica HxWx3."""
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


# ====================== podglad w terminalu ======================
def terminal_preview(img):
    if os.name == "nt":
        os.system("")   # wlacza sekwencje ANSI w konsoli Windows
    if not sys.stdout.isatty():
        print("(podglad pominiety: standardowe wyjscie nie jest terminalem)")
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


# ====================== generowanie ======================
def generate(o):
    t0 = time.time()
    rng = np.random.default_rng(o.seed)
    print(f"Generuje {o.width}x{o.height}, siatka {o.cols}x{o.rows}, seed {o.seed}, "
          f"{'czarno-biale' if o.bw else 'paleta ' + o.palette}...")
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
        print(f"Zapisano PNG: {o.png_path}")
    if o.svg_path:
        write_svg(o.svg_path, m, chrome, glass, o)
        print(f"Zapisano SVG: {o.svg_path} ({len(m.rects)} prostokatow, {os.path.getsize(o.svg_path) // 1024} KB)")
    if o.preview:
        if img is None:
            img = composite(Cs, chrome, glass)
        terminal_preview(img)
    print(f"Gotowe w {time.time() - t0:.1f} s.")


# ====================== CLI ======================
def build_parser():
    p = argparse.ArgumentParser(
        prog="litos",
        description="Generator plaskich, gestych obrazow masek fotolitograficznych (PNG/SVG). "
                    "Bez argumentow uruchamia interaktywny kreator.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Przyklady:")[1].join(["Przyklady:", ""]),
    )
    g = p.add_argument_group("rozmiar i siatka")
    g.add_argument("--width", type=int, default=2400, help="szerokosc w px (domyslnie 2400)")
    g.add_argument("--height", type=int, default=1600, help="wysokosc w px (domyslnie 1600)")
    g.add_argument("--cols", type=int, default=8, help="liczba kolumn komorek (domyslnie 8)")
    g.add_argument("--rows", type=int, default=6, help="liczba wierszy komorek (domyslnie 6)")
    g.add_argument("--gap", type=int, default=10, help="odstep miedzy komorkami w px (domyslnie 10)")
    g.add_argument("--margin", type=int, default=7, help="margines wokol siatki w px (domyslnie 7)")
    g.add_argument("-s", "--seed", type=int, default=None, help="seed; ten sam seed = ten sam obraz (domyslnie losowy)")
    g.add_argument("--patterns", default="all",
                   help="lista wzorow po przecinku albo 'all' (zob. --list-patterns)")
    c = p.add_argument_group("kolory")
    c.add_argument("-p", "--palette", default="rainbow", choices=sorted(PALETTES), help="paleta (domyslnie rainbow)")
    c.add_argument("--intensity", type=float, default=1.0,
                   help="intensywnosc tecz 0..3: 0 = jedna barwa, 1 = pelna paleta (domyslnie 1)")
    c.add_argument("--chrome", metavar="HEX", help="wlasny kolor chromu, np. '#ffcc00' (nadpisuje palete)")
    c.add_argument("--glass", metavar="HEX", help="wlasny kolor szkla, np. '#05080f'")
    c.add_argument("--bw", action="store_true", help="tryb czarno-bialy: bialy chrom na czarnym szkle")
    w = p.add_argument_group("wyjscie")
    w.add_argument("-o", "--output", default="litos.png", help="plik wynikowy PNG (albo .svg) (domyslnie litos.png)")
    w.add_argument("--svg", metavar="PLIK", help="dodatkowo zapisz wektorowy SVG")
    w.add_argument("--preview", action="store_true", help="pokaz miniature w terminalu po wygenerowaniu")
    p.add_argument("-i", "--interactive", action="store_true", help="kreator z wartosciami z flag jako domyslnymi")
    p.add_argument("--list-patterns", action="store_true", help="wypisz dostepne wzory i zakoncz")
    p.add_argument("--list-palettes", action="store_true", help="wypisz dostepne palety i zakoncz")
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
            print(f"  ! {e}" if str(e) else "  ! niepoprawna wartosc")


def ask_bool(prompt, default):
    d = "t" if default else "n"
    while True:
        raw = input(f"{prompt} (t/n) [{d}]: ").strip().lower()
        if raw == "":
            return default
        if raw in ("t", "tak", "y", "yes"):
            return True
        if raw in ("n", "nie", "no"):
            return False
        print("  ! odpowiedz t albo n")


def in_range(lo, hi):
    def chk(v):
        if not lo <= v <= hi:
            raise ValueError(f"wartosc musi byc w zakresie {lo}..{hi}")
    return chk


def check_palette(s):
    if s not in PALETTES:
        raise ValueError("nieznana paleta, dostepne: " + ", ".join(sorted(PALETTES)))


def wizard(o):
    print("=== LiTOS: kreator (Enter = wartosc w nawiasie) ===")
    o.width = ask("Szerokosc obrazu (px)", o.width, int, in_range(100, MAX_SIDE))
    o.height = ask("Wysokosc obrazu (px)", o.height, int, in_range(100, MAX_SIDE))
    o.cols = ask("Liczba kolumn komorek", o.cols, int, in_range(1, 200))
    o.rows = ask("Liczba wierszy komorek", o.rows, int, in_range(1, 200))
    o.gap = ask("Odstep miedzy komorkami (px)", o.gap, int, in_range(0, 500))
    o.margin = ask("Margines (px)", o.margin, int, in_range(0, 500))
    o.seed = ask("Seed (Enter = losowy)", o.seed, int)
    print("Dostepne wzory: " + ", ".join(PATTERNS))
    o.patterns = ask("Wzory po przecinku albo 'all'", o.patterns, str, lambda s: parse_patterns(s))
    o.bw = ask_bool("Tryb czarno-bialy?", o.bw)
    if not o.bw:
        print("Palety: " + ", ".join(sorted(PALETTES)))
        o.palette = ask("Paleta", o.palette, str, check_palette)
        o.intensity = ask("Intensywnosc teczy 0..3", o.intensity, float, in_range(0, 3))
        o.chrome = ask("Wlasny kolor chromu HEX (Enter = z palety)", o.chrome, str, parse_hex)
        o.glass = ask("Wlasny kolor szkla HEX (Enter = domyslny)", o.glass, str, parse_hex)
    o.output = ask("Plik wynikowy PNG", o.output)
    o.svg = ask("Dodatkowy SVG - sciezka (Enter = nie)", o.svg)
    o.preview = ask_bool("Pokazac podglad w terminalu?", o.preview)
    print()


def parse_patterns(s):
    if s.strip().lower() == "all":
        return list(PATTERNS)
    names = [x.strip() for x in s.split(",") if x.strip()]
    bad = [n for n in names if n not in PATTERNS]
    if bad or not names:
        raise ValueError("nieznane wzory: %s (zob. --list-patterns)" % ", ".join(bad or ["(pusta lista)"]))
    return names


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


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    parser = build_parser()
    o = parser.parse_args()
    if o.list_patterns:
        for k, v in PATTERNS.items():
            print(f"  {k:16s} {v}")
        return 0
    if o.list_palettes:
        print("  " + ", ".join(sorted(PALETTES)) + "  (oraz --bw, --chrome, --glass)")
        return 0
    try:
        if o.interactive or len(sys.argv) == 1:
            wizard(o)
        finalize(o, parser)
        generate(o)
    except (KeyboardInterrupt, EOFError):
        print("\nPrzerwano.")
        return 130
    except ValueError as e:
        print(f"Blad: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
