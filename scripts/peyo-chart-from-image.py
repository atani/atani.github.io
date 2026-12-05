#!/usr/bin/env python3
"""Turn a Peyo Pinterest bead-art image into a peyote design chart (JSON).

The Pinterest images are generated illustrations, so their beads do not sit on an
exact grid. This script lays Peyo's grid over the artwork instead: column width is
1.3 times the cell height and odd (zero-based) columns are shifted down half a
cell, as in Peyo's canvas. Each cell takes the average color of its centre (only
the part inside the crop, so the shifted bottom cells never read outside it), the
cells are grouped into a fixed number of colors (k-means in CIELAB), and single
beads that match none of their neighbours take the most common neighbouring
color. For the second colorway every symbol gets its own color from Peyo's
16-color palette (the assignment with the smallest total color difference), or
the Peyo color IDs given in the optional last argument, in symbol order.

    python3 scripts/peyo-chart-from-image.py <colors.json> <image.png> <slug> \
        <left,top,right,bottom> <columns> <colors> [peyo_id,peyo_id,...]

<colors.json> is the palette file bundled with the Peyo app. The images are the
English Pinterest images. The charts on the site were made with:

    starry-night  pinterest-starry-night.png  24,186,1000,1362 40 8
    water-lilies  pinterest-water-lilies.png  24,186,1000,1352 40 8 9,8,7,6,14,11,12,0
    cosmos        pinterest-flower.png        26,190,1000,1352 40 8

The output goes to _deploy-now/peyo_chart_data/<slug>.json and is committed, so
the page build does not depend on the image.
"""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "_deploy-now" / "peyo_chart_data"
BEAD_RATIO = 1.3
SYMBOLS = "ABCDEFGHJK"  # I is skipped so it is not mistaken for 1 in print.
PEYO_EN = {
    "クリーム": "Cream", "ブラック": "Black", "ホワイト": "White", "レッド": "Red",
    "オレンジ": "Orange", "イエロー": "Yellow", "グリーン": "Green", "ターコイズ": "Turquoise",
    "ブルー": "Blue", "ネイビー": "Navy", "パープル": "Purple", "ピンク": "Pink",
    "ブラウン": "Brown", "シルバー": "Silver", "ゴールド": "Gold", "グレー": "Gray",
}


def to_lab(rgb):
    def linear(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(v) for v in rgb)
    x = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047
    y = r * 0.2126 + g * 0.7152 + b * 0.0722
    z = (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    fx, fy, fz = f(x), f(y), f(z)
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def lab_distance(a, b):
    """Squared CIELAB distance; only used to compare colors with each other."""
    return sum((p - q) ** 2 for p, q in zip(a, b))


def hex_to_rgb(value):
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def sample_cells(image, columns):
    width, height = image.size
    cell_width = width / columns
    cell_height = cell_width / BEAD_RATIO
    rows = int(round((height - cell_height / 2) / cell_height))
    cells = []
    for row in range(rows):
        line = []
        for column in range(columns):
            x0 = column * cell_width
            y0 = row * cell_height + (column % 2) * cell_height / 2
            # The last row of shifted columns reaches past the crop; PIL would pad that
            # part with black, so the sampled box is clipped to the image.
            box = (int(x0 + cell_width * .2), int(y0 + cell_height * .2),
                   min(width, int(x0 + cell_width * .8)), min(height, int(y0 + cell_height * .8)))
            if box[2] <= box[0] or box[3] <= box[1]:
                raise SystemExit(f"cell {row + 1},{column + 1} lies outside the crop")
            centre = image.crop(box)
            line.append(centre.resize((1, 1), Image.BOX).getpixel((0, 0)))
        cells.append(line)
    return cells


def kmeans(points, k, rounds=40):
    """Deterministic k-means: start from the mean, then add the farthest point each time."""
    mean = tuple(sum(p[i] for p in points) / len(points) for i in range(3))
    centres = [min(points, key=lambda p: lab_distance(p, mean))]
    while len(centres) < k:
        centres.append(max(points, key=lambda p: min(lab_distance(p, c) for c in centres)))
    for _ in range(rounds):
        groups = [[] for _ in centres]
        for point in points:
            groups[min(range(k), key=lambda i: lab_distance(point, centres[i]))].append(point)
        updated = [tuple(sum(p[i] for p in g) / len(g) for i in range(3)) if g else centres[n]
                   for n, g in enumerate(groups)]
        if updated == centres:
            break
        centres = updated
    return centres


def neighbours(grid, row, column):
    rows, columns = len(grid), len(grid[0])
    found = [grid[row + d][column] for d in (-1, 1) if 0 <= row + d < rows]
    for d in (-1, 1):
        side = column + d
        if not 0 <= side < columns:
            continue
        # Odd columns sit half a cell lower, so a side neighbour spans two rows.
        candidates = (row - 1, row) if column % 2 == 0 else (row, row + 1)
        found += [grid[r][side] for r in candidates if 0 <= r < rows]
    return found


def remove_single_beads(grid):
    cleaned = [line[:] for line in grid]
    for row in range(len(grid)):
        for column in range(len(grid[0])):
            around = neighbours(grid, row, column)
            if grid[row][column] not in around:
                cleaned[row][column] = Counter(around).most_common(1)[0][0]
    return cleaned


def assign_peyo_colors(rgbs, palette):
    """Give every symbol its own Peyo color, minimising the total CIELAB distance.

    A redraw in Peyo then keeps the same count for every symbol. Exact search over
    palette subsets (16 colors) is small enough to run directly.
    """
    cost = [[lab_distance(to_lab(rgb), to_lab(hex_to_rgb(p["hex"]))) for p in palette] for rgb in rgbs]
    best = {0: (0.0, ())}
    for row in cost:
        step = {}
        for used, (total, picks) in best.items():
            for j, value in enumerate(row):
                if used & (1 << j):
                    continue
                key = used | (1 << j)
                candidate = (total + value, picks + (j,))
                if key not in step or candidate < step[key]:
                    step[key] = candidate
        best = step
    _, picks = min(best.values())
    return [palette[j] for j in picks]


def build(colors_path, image_path, slug, box, columns, color_count, peyo_ids=None):
    # The slug becomes a file name under OUT_DIR and a URL path segment.
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise SystemExit(f"slug must be lowercase letters, digits and hyphens: {slug!r}")
    palette = json.loads(Path(colors_path).read_text(encoding="utf-8"))
    image = Image.open(image_path).convert("RGB").crop(box)
    cells = sample_cells(image, columns)
    labs = [[to_lab(rgb) for rgb in line] for line in cells]
    centres = kmeans([lab for line in labs for lab in line], color_count)
    grid = [[min(range(color_count), key=lambda i: lab_distance(lab, centres[i])) for lab in line] for line in labs]
    grid = remove_single_beads(grid)

    # Colors are listed by bead count so A is always the most used color.
    counts = Counter(i for line in grid for i in line)
    order = [i for i, _ in counts.most_common()]
    symbol_of = {cluster: SYMBOLS[n] for n, cluster in enumerate(order)}
    pin_rgb = {}
    for cluster in order:
        members = [cells[r][c] for r, line in enumerate(grid) for c, v in enumerate(line) if v == cluster]
        pin_rgb[cluster] = tuple(round(sum(m[i] for m in members) / len(members)) for i in range(3))
    if peyo_ids:
        if len(peyo_ids) != len(order) or len(set(peyo_ids)) != len(peyo_ids):
            raise SystemExit("give one distinct Peyo color ID per symbol")
        chosen = [next(p for p in palette if p["id"] == i) for i in peyo_ids]
    else:
        chosen = assign_peyo_colors([pin_rgb[c] for c in order], palette)
    peyo_of = dict(zip(order, chosen))
    colors = []
    for cluster in order:
        rgb, peyo = pin_rgb[cluster], peyo_of[cluster]
        colors.append({
            "symbol": symbol_of[cluster], "pin_hex": "#%02x%02x%02x" % rgb,
            "peyo_id": peyo["id"], "peyo_hex": peyo["hex"].lower(),
            "peyo_ja": peyo["name"], "peyo_en": PEYO_EN[peyo["name"]],
        })
    data = {
        "slug": slug,
        "source": Path(image_path).name,
        "source_sha256": hashlib.sha256(Path(image_path).read_bytes()).hexdigest(),
        "crop": list(box), "columns": columns, "rows": len(grid),
        "art": ["".join(symbol_of[v] for v in line) for line in grid],
        "colors": colors,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{slug}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return data


if __name__ == "__main__":
    colors_json, png, name, crop, cols, k = sys.argv[1:7]
    manual = [int(v) for v in sys.argv[7].split(",")] if len(sys.argv) > 7 else None
    result = build(colors_json, png, name, tuple(int(v) for v in crop.split(",")), int(cols), int(k), manual)
    tally = Counter("".join(result["art"]))
    print(name, f'{result["columns"]}x{result["rows"]}', sum(tally.values()),
          " ".join(f'{c["symbol"]}={tally[c["symbol"]]}({c["pin_hex"]}->{c["peyo_en"]})' for c in result["colors"]))
