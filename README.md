# LiTOS

LiTOS is a command-line generator of **flat, dense, two-dimensional images of photolithography masks**: chrome patterns on glass, packed edge to edge with test structures such as gratings, contact arrays, serpentines, combs, mazes, concentric squares and alignment marks. It writes **PNG** (raster) and **SVG** (vector geometry), can show a **preview in the terminal**, and has a flag-driven mode as well as an **interactive wizard**. The interface is available in **English (US)** and **Polish**.

| Rainbow (default) | Black & white | Gold (custom HEX colors) |
|:---:|:---:|:---:|
| ![Rainbow palette, all patterns](examples/rainbow.png) | ![Black and white, mazes and combs](examples/black-and-white.png) | ![Custom gold chrome on dark glass, 12x9 grid](examples/gold.png) |

| Fire palette, low rainbow intensity | Ocean palette |
|:---:|:---:|
| ![Fire palette, contact arrays and alignment marks](examples/fire.png) | ![Ocean palette, concentric squares, serpentines and combs](examples/ocean.png) |

The images above are in the [`examples/`](examples) folder; the exact commands are listed in [Reproducing the example images](#reproducing-the-example-images).

---

## Table of contents

1. [Features](#features)
2. [Requirements and installation](#requirements-and-installation)
3. [Quick start](#quick-start)
4. [Two ways to run it](#two-ways-to-run-it)
5. [Command-line reference](#command-line-reference)
6. [Patterns](#patterns)
7. [Colors](#colors)
8. [Output formats](#output-formats)
9. [Reproducibility and the seed](#reproducibility-and-the-seed)
10. [Language selection](#language-selection)
11. [Terminal preview](#terminal-preview)
12. [How it works](#how-it-works)
13. [Limits and performance](#limits-and-performance)
14. [Recipes](#recipes)
15. [Reproducing the example images](#reproducing-the-example-images)
16. [Exit codes](#exit-codes)
17. [Troubleshooting](#troubleshooting)
18. [Extending LiTOS](#extending-litos)
19. [Project layout](#project-layout)

---

## Features

- **Flat 2D output.** Top-down view only: no perspective, blur, bevel or shading. Every pixel is either chrome or glass.
- **Dense layout.** A grid of cells fills the whole image. The lanes between cells are filled with a fine grating and the image is framed, so there is no empty space.
- **12 pattern types** (gratings, contact arrays, serpentine, interdigitated combs, mazes, concentric squares, alignment crosses) that you can mix or restrict.
- **Six color palettes**, a rainbow-intensity control, **custom HEX colors** for chrome and glass, and a **black & white** mode.
- **PNG and SVG export.** The SVG keeps the pattern geometry as vector shapes (see [Output formats](#output-formats)).
- **Reproducible.** The same seed and options always give the same image.
- **Interactive wizard** that asks for every setting, or plain flags for scripting.
- **Terminal preview** drawn with 24-bit color half-block characters.
- **Bilingual interface**: English (US) and Polish. The wizard asks which language to use as its very first question; with flags the language is detected automatically or set with `--lang`.
- **Small dependency set**: Python, NumPy and Pillow.

## Requirements and installation

- Python 3 (developed and tested with Python 3.12 on Windows 11).
- [NumPy](https://numpy.org/) and [Pillow](https://python-pillow.org/).

```bash
pip install -r requirements.txt
```

or, equivalently:

```bash
pip install numpy Pillow
```

There is nothing else to install. LiTOS is a single file, [`litos.py`](litos.py); run it with `python litos.py`.

## Quick start

Generate one image with all defaults (2400 x 1600 px, 8 x 6 cells, rainbow palette, random seed):

```bash
python litos.py -o mask.png
```

Run the interactive wizard (no arguments at all):

```bash
python litos.py
```

A custom grid, a fixed seed, the fire palette, plus an SVG and a preview in the terminal:

```bash
python litos.py --cols 10 --rows 7 --seed 5 -p fire -o mask.png --svg mask.svg --preview
```

List what is available:

```bash
python litos.py --list-patterns
python litos.py --list-palettes
python litos.py --help
```

## Two ways to run it

### 1. Flags

Pass any of the [options](#command-line-reference). Everything you leave out takes its default. If you do not give a seed, a random one is chosen and printed, so you can repeat the result later:

```text
Generating 2400x1600, grid 8x6, seed 1481516632, palette rainbow...
```

(The seed number differs on every run.)

### 2. Interactive wizard

The wizard starts when

- you run `litos.py` with **no arguments** (or only `--lang`), or
- you pass **`-i` / `--interactive`**. Any flags you give on the command line become the defaults shown in brackets.

**The first question is the language.** The prompt is shown in both languages, and everything after your answer (the wizard itself, the progress messages and the errors) runs in the chosen one:

```text
Select language / Wybierz język:
  1) English (US)
  2) Polski
Choice / Wybór [1]:
```

Answer `1`, `2`, `en`, `pl`, `english` or `polski`. Pressing Enter takes the preselected language, which comes from `LITOS_LANG`, your system locale or, failing that, English. If you pass `--lang`, the question is skipped.

After that, press **Enter** to accept the value in brackets. Invalid answers are rejected with a message and asked again. `Ctrl+C` aborts (exit code 130).

The wizard then asks, in order: width, height, columns, rows, gap, margin, seed (Enter = random), patterns, black & white mode, then (unless black & white) palette, rainbow intensity, custom chrome color, custom glass color, and finally the output PNG path, an optional extra SVG path and whether to show a terminal preview.

```text
=== LiTOS: wizard (press Enter to accept the value in brackets) ===
Image width (px) [2400]:
Image height (px) [1600]:
Number of cell columns [8]:
...
```

## Command-line reference

### Size and grid

| Option | Default | Range | Description |
|---|---|---|---|
| `--width N` | `2400` | 100 to 6000 | Image width in pixels. |
| `--height N` | `1600` | 100 to 6000 | Image height in pixels. |
| `--cols N` | `8` | 1 to 200 | Number of cell columns. |
| `--rows N` | `6` | 1 to 200 | Number of cell rows. |
| `--gap N` | `10` | 0 to 500 | Gap between neighboring cells, in pixels. |
| `--margin N` | `7` | 0 to 500 | Margin between the image edge and the grid, in pixels. |
| `-s N`, `--seed N` | random | any integer | Seed for the random generator. Same seed and options give the same image. |
| `--patterns LIST` | `all` | see [Patterns](#patterns) | Comma-separated pattern names, or `all`. |

### Colors

| Option | Default | Range | Description |
|---|---|---|---|
| `-p NAME`, `--palette NAME` | `rainbow` | `rainbow`, `ocean`, `fire`, `gold`, `neon`, `forest` | Color palette. |
| `--intensity X` | `1.0` | 0 to 3 | How strongly the hue varies across the image: `0` is one flat hue, `1` is the full palette, larger values stretch it further. |
| `--chrome HEX` | none | `#rgb` or `#rrggbb` | Solid chrome color. Overrides the palette for chrome. |
| `--glass HEX` | none | `#rgb` or `#rrggbb` | Solid glass color. |
| `--bw` | off | | White chrome on black glass. Overrides every other color option. |

### Output

| Option | Default | Description |
|---|---|---|
| `-o FILE`, `--output FILE` | `litos.png` | Output image. The format follows the extension: `.png`, `.jpg`/`.jpeg`, `.bmp`, `.webp`. A name with another extension gets `.png` appended. A `.svg` name writes only an SVG. |
| `--svg FILE` | none | Also write a vector SVG to this path. |
| `--preview` | off | Show a thumbnail in the terminal when finished. |

### Other

| Option | Description |
|---|---|
| `-i`, `--interactive` | Start the wizard, using the flag values as defaults. |
| `--lang {en,pl}` | Interface language; also skips the wizard's language question. See [Language selection](#language-selection). |
| `--list-patterns` | Print the pattern names with descriptions and exit. |
| `--list-palettes` | Print the palette names and exit. |
| `-h`, `--help` | Show the help text (in the selected language) and exit. |

Notes:

- Values outside the ranges above are rejected with an error message and exit code 2.
- `--patterns` takes names exactly as printed by `--list-patterns` (they are the same in both languages). `all` selects every pattern; in Polish mode `wszystkie` works too.
- Hex colors may be written with or without the leading `#`, in short (`#fc0`) or long (`#ffcc00`) form. Quote them in a shell: `"#ffcc00"`.

## Patterns

Each cell of the grid holds one pattern. With `N` patterns selected, they are assigned to cells in rotation and the result is shuffled using the seed, so every pattern appears about equally often.

| Name | What it draws |
|---|---|
| `grating-h` | Horizontal line/space grating, coarse pitch. |
| `grating-v` | Vertical line/space grating, coarse pitch. |
| `grating-h-fine` | Horizontal grating, fine pitch. |
| `grating-mixed` | Fine vertical grating next to a fine horizontal grating. |
| `contacts` | Array of large square contacts. |
| `contacts-fine` | Array of small square contacts. |
| `serpentine` | A single zig-zag line that winds back and forth. |
| `comb` | Two interdigitated combs with their spines. |
| `concentric` | Concentric square outlines. |
| `maze` | Random maze made of thick wires. |
| `maze-fine` | Random maze made of thin wires. |
| `crosses` | A 5 x 4 field of alignment crosses, each inside a square frame. |

Every cell also has the same furniture around its pattern: a frame, a square pad in each corner and a small ruler along the top edge.

Examples:

```bash
python litos.py --patterns maze,maze-fine
python litos.py --patterns contacts,contacts-fine,crosses --cols 6 --rows 4
python litos.py --patterns concentric          # one pattern in every cell
```

## Colors

LiTOS has two color layers: **chrome** (the patterns, frames and lanes) and **glass** (the background showing through).

### Palettes

A palette is a range of hues on the HSV color wheel, laid over the image as a smooth gradient with a little noise and a different small shift in every cell.

| Palette | Hue range | Look |
|---|---|---|
| `rainbow` | the full wheel | Every color. The default. |
| `ocean` | teal to blue to indigo | Cool blues. |
| `fire` | red to orange to yellow | Warm. |
| `gold` | amber to yellow | Nearly monochrome gold. |
| `neon` | cyan to blue to magenta to pink | Vivid, electric. |
| `forest` | yellow-green to green to teal | Greens. |

`--intensity` scales how far the hue moves from its middle value. `0` gives a single hue, `1` the palette as designed, up to `3` for a wider sweep.

Glass is normally a very dark navy with a faint tint taken from the complementary hue of the chrome, so it stays visually separate from the patterns.

### Custom colors and precedence

1. `--bw` wins over everything: chrome `#ffffff`, glass `#000000`.
2. `--chrome` and `--glass` each replace their layer with one solid color. If you give both, the palette and `--intensity` are not used at all.
3. If you give only one of them, the other layer still comes from the palette.
4. Otherwise the palette decides both layers.

```bash
python litos.py --chrome "#ffcc00" --glass "#05080f"      # solid gold on dark glass
python litos.py --glass "#101820" -p neon                 # neon chrome, custom glass
python litos.py --bw --patterns grating-h,grating-v       # classic black & white
```

## Output formats

### PNG (and other raster formats)

The image is rendered at 2x supersampling and averaged down, so edges are anti-aliased. PNG is lossless and the best choice. `.jpg`, `.bmp` and `.webp` are written by Pillow with its default settings (JPEG and WebP are lossy; expect softened edges on fine gratings).

### SVG

`--svg FILE` (or `-o something.svg`) writes a vector file. The structure is:

- the **pattern geometry** is a single `<path>` of axis-aligned rectangles inside an SVG `<mask>`, so it stays perfectly sharp at any zoom;
- the **colors** are applied under that mask: a solid fill for custom or black & white colors, or a small embedded PNG gradient (one quarter of the image size) that the browser scales smoothly.

So edges are vector-sharp, while rainbow coloring is a smooth raster gradient. File sizes are typically tens to a few hundred kilobytes (about 330 KB for the default 8 x 6 rainbow image). SVG files open in browsers, Inkscape and most vector editors that support masks and embedded images.

If `-o` ends in `.svg`, only the SVG is written and no PNG. Combine `-o mask.png --svg mask.svg` to get both from the same run.

## Reproducibility and the seed

Every random choice (pattern order, maze shape, per-cell hue shift and the color noise) derives from the seed. Therefore:

- the same seed, size, grid, patterns and color options give the same image every time;
- changing only the seed gives a different arrangement with the same character;
- when you omit `--seed`, the program picks one and prints it. Copy it from the output to recreate the image.

Changing the version of NumPy or Pillow could in principle change very fine details of the smooth color noise; the geometry of the patterns does not depend on them.

## Language selection

The interface (help, prompts, messages, pattern descriptions) is available in English (US) and Polish.

**Interactive runs** (the wizard: no arguments, or `-i`) ask for the language at start-up and then run entirely in that language. The question is skipped when you pass `--lang`.

**Non-interactive runs** (flags, `--help`, `--list-patterns`, `--list-palettes`) never ask; they use the first of these that applies:

1. `--lang en` or `--lang pl`;
2. the environment variable `LITOS_LANG` (`en` or `pl`);
3. the first non-empty one of `LC_ALL`, `LC_MESSAGES`, `LANG`: a value starting with `pl` selects Polish, anything else English;
4. on Windows, the user interface language of the system;
5. otherwise English.

The same detection (steps 2 to 5) provides the preselected answer of the wizard's language question.

```bash
python litos.py --lang pl --list-patterns
LITOS_LANG=pl python litos.py --help
```

```powershell
$env:LITOS_LANG = "pl"; python litos.py
```

Pattern and palette names, option names and file formats are the same in both languages. A few fixed words printed by Python's own `argparse` module (such as `usage:`, `options:` and the `error:` prefix of invalid-option messages) stay in English.

## Terminal preview

`--preview` (or the wizard question) prints a thumbnail of the finished image into the terminal. Each character cell shows two pixels, using the half-block character `▀` with 24-bit foreground and background colors. The preview is at most 110 columns wide and keeps the image's proportions.

It needs a terminal that supports 24-bit ANSI colors and UTF-8 (Windows Terminal, most modern Linux and macOS terminals). If the output is redirected to a file or a pipe, the preview is skipped with a short note.

## How it works

1. **Layout.** The image is divided into `cols x rows` cells separated by `--gap` and surrounded by `--margin`. Everything is drawn at twice the output resolution. All sizes (line widths, pitches, pads) are defined for a reference cell and scaled by the actual cell size, so any grid or image size keeps the same proportions.
2. **Geometry.** Each pattern is a function that emits axis-aligned rectangles. The rectangles are painted on two 8-bit mask layers (patterns, and furniture such as frames, pads, rulers and lanes) and are also kept in a list, which is what the SVG export uses.
3. **Lanes and border.** When `--gap` is at least 4 px, the lanes between cells are filled with a fine grating; when `--margin` is at least 2 px, a solid border band is drawn.
4. **Anti-aliasing.** The mask is averaged down 2x to the output size, giving a smooth 0..1 coverage value per pixel.
5. **Color field.** A hue value per pixel is built from a diagonal gradient, smooth noise at two scales, a random shift per cell and a small extra shift on the furniture layer. The palette maps this field to hues.
6. **Compositing.** `pixel = glass * (1 - coverage) + chrome * coverage`.

There is deliberately no lighting, depth or perspective step, so the result stays strictly 2D.

## Limits and performance

- Image sides are limited to 100 to 6000 px. The mask is drawn at 2x, so a 6000 x 4000 image works on a 12000 x 8000 canvas internally and needs a lot of memory (very roughly a few gigabytes; not measured precisely).
- Cells must stay large enough for their contents. If the grid is too fine for the image size, LiTOS stops with a message such as `cells are too small: reduce --cols/--rows/--gap/--margin or increase the image size` (exit code 2).
- Run time grows with the pixel count and the amount of fine detail. Measured on one Windows desktop PC: the default 2400 x 1600 image took about 2 to 6 seconds, a 3840 x 2160 image about 18 seconds, a 24 x 16 grid of fine patterns about 11 seconds and the maximum 6000 x 4000 image about 31 seconds.
- Fine gratings have pitches of only a few pixels. In small images they can look like gray bands or show moire when viewed scaled down; render larger or use fewer, bigger cells.

## Recipes

```bash
# Poster-sized print, fixed layout
python litos.py --width 6000 --height 4000 --seed 42 -o poster.png

# Wallpaper, few big cells
python litos.py --width 3840 --height 2160 --cols 4 --rows 3 --gap 20 --margin 20 -p ocean

# Dense "chip" look, tiny cells
python litos.py --cols 24 --rows 16 --patterns contacts-fine,grating-h-fine,maze-fine

# Calm single hue
python litos.py -p forest --intensity 0

# Black & white vector file (only the SVG is written)
python litos.py --bw -o mask.svg

# Batch of variations
for s in 1 2 3 4 5; do python litos.py --seed $s -o "variant_$s.png"; done
```

PowerShell batch:

```powershell
1..5 | ForEach-Object { python litos.py --seed $_ -o "variant_$_.png" }
```

## Reproducing the example images

The pictures in [`examples/`](examples) were produced with these commands:

```bash
python litos.py --lang en -s 7 --width 1200 --height 800 -o examples/rainbow.png
python litos.py --lang en --bw --patterns maze,comb --cols 5 --rows 4 -s 3 --width 1200 --height 800 -o examples/black-and-white.png
python litos.py --lang en --chrome "#ffcc00" --glass "#05080f" --cols 12 --rows 9 -s 2 --width 1200 --height 800 -o examples/gold.png
python litos.py --lang en -p fire --intensity 0.4 --patterns contacts,contacts-fine,crosses --cols 6 --rows 4 -s 4 --width 1200 --height 800 -o examples/fire.png
python litos.py --lang en -p ocean --patterns concentric,serpentine,comb --cols 4 --rows 3 -s 9 --width 1200 --height 800 --svg examples/ocean.svg -o examples/ocean.png
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success (also for `--help`, `--list-patterns`, `--list-palettes`). |
| `2` | Invalid option or value, or cells too small for the chosen size. |
| `130` | Interrupted with `Ctrl+C` (or end of input in the wizard). |

Error messages go to standard error; progress messages go to standard output.

## Troubleshooting

**`ModuleNotFoundError: No module named 'numpy'` (or `PIL`).** Install the dependencies: `pip install -r requirements.txt`.

**The interface is in the wrong language.** In the wizard, pick the other one at the first question. With flags, force it with `--lang en` or `--lang pl`, or set `LITOS_LANG`. See [Language selection](#language-selection).

**Polish letters or the preview look garbled.** LiTOS switches its output to UTF-8, but the terminal font must contain the characters. Use Windows Terminal or another modern terminal with a Unicode font. In an old `cmd.exe` window, try `chcp 65001`.

**`--preview` prints nothing but a note.** The output is not a terminal (it is redirected or piped). Run it directly in a terminal window.

**The preview shows odd or no colors.** The terminal does not support 24-bit color. Use a modern terminal, or skip `--preview` and open the PNG.

**`cells are too small ...`** Reduce `--cols`/`--rows`, reduce `--gap`/`--margin`, or increase `--width`/`--height`.

**The SVG looks different from the PNG in some program.** The editor may not support SVG masks or embedded images. Open it in a browser to check, or use `--bw` / `--chrome` + `--glass`, which produce solid fills instead of an embedded gradient.

**The output file is overwritten.** LiTOS does not ask before writing. Use `-o` with a different name to keep earlier results.

## Extending LiTOS

### Adding a pattern

1. Write a function that draws with the `Mask` helpers `m.rect(x0, y0, x1, y1)` (end coordinates exclusive) and `m.frame(...)`, like `grating` or `comb` in `litos.py`. Do all sizes through the scale helper `S(...)` so the pattern follows the cell size.
2. Add a branch for the new name in `draw_pattern`.
3. Add the name to the `PATTERNS` list.
4. Add a `pattern.<name>` description to **both** language dictionaries in `STR`.

### Adding a language

Copy the `"en"` dictionary in `STR`, translate its values (keep the keys and the `{placeholders}`), and add the language code to `LANGS`. If the language should be auto-detected, extend `detect_lang()`.

### Adding a palette

Add an entry to `PALETTES`: `name: (start hue, hue span, saturation)`, with hue on a 0 to 1 wheel.

## Project layout

```text
litos.py            the program (single file)
requirements.txt    Python dependencies (numpy, Pillow)
README.md           this file
examples/           images used in this README
```
