#!/usr/bin/env python3
"""Check that every free Peyo chart gives the same bead counts everywhere.

For each chart made from a Pinterest image, the grid JSON, both SVG colorways,
bead-counts.csv, chart-grid.csv and the table on the English and Japanese pages
must agree symbol by symbol, and the totals must equal columns x rows. Run after
scripts/build-peyo-pattern-pages.py; exits non-zero on any mismatch.
"""
from collections import Counter
from pathlib import Path
import csv
import io
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "_deploy-now"))
from peyo_chart_pages import CHARTS, DATA_DIR, page_path, store_link  # noqa: E402

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)


def svg_counts(text):
    rects = Counter(m.upper() for m in re.findall(r'<rect class="b f([a-z])"', text))
    letters = Counter(re.findall(r'<text class="s t[a-z]"[^>]*>([A-Z])</text>', text))
    pairs = re.findall(r'<rect class="b f([a-z])"[^>]*/><text class="s t([a-z])"[^>]*>([A-Z])</text>', text)
    mismatched = [p for p in pairs if not (p[0] == p[1] == p[2].lower())]
    return rects, letters, len(pairs), mismatched


def table_counts(html):
    body = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    rows = re.findall(r'<tr><th scope="row">([A-Z])</th>.*?<td>([\d,]+)</td></tr>', body)
    total = re.search(r'colspan="3">[^<]+</th><td>([\d,]+)</td>', body)
    return Counter({s: int(n.replace(",", "")) for s, n in rows}), int(total.group(1).replace(",", ""))


for slug in CHARTS:
    data = json.loads((DATA_DIR / f"{slug}.json").read_text(encoding="utf-8"))
    expected = Counter("".join(data["art"]))
    cells = data["columns"] * data["rows"]
    symbols = [c["symbol"] for c in data["colors"]]
    check(sum(expected.values()) == cells, f"{slug}: grid has {sum(expected.values())} cells, expected {cells}")
    check(set(expected) == set(symbols), f"{slug}: symbols in grid {sorted(expected)} != colors {symbols}")
    check(len({c["peyo_id"] for c in data["colors"]}) == len(symbols), f"{slug}: Peyo colors are not one per symbol")
    root = ROOT / "peyo" / "patterns" / slug

    for colorway in ("pinterest", "peyo"):
        text = (root / f"{slug}-{colorway}.svg").read_text(encoding="utf-8")
        rects, letters, pairs, mismatched = svg_counts(text)
        check(rects == expected, f"{slug} {colorway}.svg: rect counts {dict(rects)} != {dict(expected)}")
        check(letters == expected, f"{slug} {colorway}.svg: letter counts {dict(letters)} != {dict(expected)}")
        check(pairs == cells and not mismatched, f"{slug} {colorway}.svg: {pairs} cell pairs, {len(mismatched)} mismatched")
        check(f"Total: {cells} beads." in text, f"{slug} {colorway}.svg: description total")

    counts = list(csv.DictReader(io.StringIO((root / "bead-counts.csv").read_text(encoding="utf-8"))))
    check(Counter({r["symbol"]: int(r["bead_count"]) for r in counts}) == expected, f"{slug}: bead-counts.csv")
    grid = [row for row in csv.reader(io.StringIO((root / "chart-grid.csv").read_text(encoding="utf-8"))) if row][1:]
    check(Counter(cell for row in grid for cell in row[1:]) == expected, f"{slug}: chart-grid.csv counts")
    check(["".join(row[1:]) for row in grid] == data["art"], f"{slug}: chart-grid.csv differs from the grid")

    for locale in ("en", "ja"):
        html = (ROOT / page_path(locale, slug).lstrip("/") / "index.html").read_text(encoding="utf-8")
        table, total = table_counts(html)
        check(table == expected, f"{slug} {locale}: table {dict(table)} != {dict(expected)}")
        check(total == cells, f"{slug} {locale}: table total {total} != {cells}")
        check(store_link(locale, slug).replace("&", "&amp;") in html, f"{slug} {locale}: campaign link")
        check(f'<link rel="canonical" href="https://atani.github.io{page_path(locale, slug)}">' in html, f"{slug} {locale}: canonical")
    print(f"{slug}: {data['columns']}x{data['rows']} = {cells} beads; " +
          ", ".join(f"{s} {expected[s]}" for s in symbols))

sitemap = (ROOT / "peyo-sitemap.xml").read_text(encoding="utf-8")
for slug in CHARTS:
    for locale in ("en", "ja"):
        check(f"https://atani.github.io{page_path(locale, slug)}</loc>" in sitemap, f"sitemap: {slug} {locale}")

if failures:
    print("\n".join(["FAILED"] + failures))
    sys.exit(1)
print("OK: JSON, both SVGs, both CSVs, en/ja tables, campaign links, canonical and sitemap agree")
