#!/usr/bin/env python3
"""Check the free Peyo chart pages on both hosts.

- Every chart made from a Pinterest image gives the same bead counts in its grid
  JSON, both SVG colorways (count and cell position), bead-counts.csv,
  chart-grid.csv and the tables on the English and Japanese pages.
- Every page (heart included) links to the App Store with the campaign token in
  the fixed table below, pairs with its other-language page (html lang,
  hreflang, language link), links to the other charts and is in the sitemap.
- The committed files equal what the generator builds now. GitHub Pages serves
  the committed files and Deploy Now rebuilds from the generator, so this keeps
  the two hosts identical; build-deploy-now.py must also route every page and
  copy the chart stylesheet and source images.

Run after scripts/build-peyo-pattern-pages.py; exits non-zero on any mismatch.
"""
from collections import Counter
from pathlib import Path
import csv
import fnmatch
import importlib.util
import io
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://atani.github.io"
sys.path.insert(0, str(ROOT / "_deploy-now"))
from peyo_chart_pages import CELL_H, CELL_W, CHARTS, DATA_DIR, LEFT, TOP  # noqa: E402
from peyo_patterns import build_assets, build_pages  # noqa: E402

# Written out by hand on purpose: the campaign tokens are what App Store Connect
# reports on, so they must not follow a change in the generator.
PAGES = {
    "heart": {"en": "/peyo/en/patterns/heart/", "ja": "/peyo/patterns/heart/"},
    "starry-night": {"en": "/peyo/en/patterns/starry-night/", "ja": "/peyo/patterns/starry-night/"},
    "water-lilies": {"en": "/peyo/en/patterns/water-lilies/", "ja": "/peyo/patterns/water-lilies/"},
    "cosmos": {"en": "/peyo/en/patterns/cosmos/", "ja": "/peyo/patterns/cosmos/"},
}
CAMPAIGNS = {
    ("heart", "en"): ("us", "free-heart-en-202611", 2), ("heart", "ja"): ("jp", "free-heart-ja-202611", 1),
    ("starry-night", "en"): ("us", "free-starry-night-en-202612", 2),
    ("starry-night", "ja"): ("jp", "free-starry-night-ja-202612", 2),
    ("water-lilies", "en"): ("us", "free-water-lilies-en-202612", 2),
    ("water-lilies", "ja"): ("jp", "free-water-lilies-ja-202612", 2),
    ("cosmos", "en"): ("us", "free-cosmos-en-202612", 2), ("cosmos", "ja"): ("jp", "free-cosmos-ja-202612", 2),
}
OTHER = {"en": "ja", "ja": "en"}

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
    return condition


def read(rel):
    path = ROOT / rel
    if not check(path.is_file(), f"missing file: {rel}"):
        return None
    return path.read_text(encoding="utf-8")


def page_file(slug, locale):
    return PAGES[slug][locale].lstrip("/") + "index.html"


def svg_cells(text):
    """Symbol of every cell, keyed by (row, column) from the cell position."""
    cells, bad = {}, 0
    for cls, x, y, ink, letter in re.findall(
            r'<rect class="b f([a-z])" x="(\d+)" y="(\d+)"[^>]*/><text class="s t([a-z])"[^>]*>([A-Z])</text>', text):
        column, extra = divmod(int(x) - 1 - LEFT, CELL_W)
        row, extra_y = divmod(int(y) - 1 - TOP - (column % 2) * (CELL_H // 2), CELL_H)
        if extra or extra_y or not cls == ink == letter.lower():
            bad += 1
        cells[(row, column)] = letter
    return cells, bad


def table_counts(html):
    if "<tbody>" not in html:
        return Counter(), None
    body = html.split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    rows = re.findall(r'<tr><th scope="row">([A-Z])</th>.*?<td>([\d,]+)</td></tr>', body)
    total = re.search(r'colspan="3">[^<]+</th><td>([\d,]+)</td>', body)
    return (Counter({s: int(n.replace(",", "")) for s, n in rows}),
            int(total.group(1).replace(",", "")) if total else None)


# 1. Bead counts agree everywhere.
check(set(CHARTS) | {"heart"} == set(PAGES), f"charts {sorted(CHARTS)} differ from the fixed page table")
for slug in CHARTS:
    data = json.loads((DATA_DIR / f"{slug}.json").read_text(encoding="utf-8"))
    expected = Counter("".join(data["art"]))
    cells = data["columns"] * data["rows"]
    symbols = [c["symbol"] for c in data["colors"]]
    check(sum(expected.values()) == cells, f"{slug}: grid has {sum(expected.values())} cells, expected {cells}")
    check({len(line) for line in data["art"]} == {data["columns"]}, f"{slug}: rows of the grid differ in length")
    check(set(expected) == set(symbols), f"{slug}: symbols in grid {sorted(expected)} != colors {symbols}")
    check(len({c["peyo_id"] for c in data["colors"]}) == len(symbols), f"{slug}: Peyo colors are not one per symbol")
    check("/" not in data.get("source", ""), f"{slug}: source should be a file name, not a path")
    root = f"peyo/patterns/{slug}/"
    art = {(r, c): s for r, line in enumerate(data["art"]) for c, s in enumerate(line)}

    for colorway in ("pinterest", "peyo"):
        text = read(f"{root}{slug}-{colorway}.svg")
        if text is None:
            continue
        found, bad = svg_cells(text)
        check(Counter(found.values()) == expected, f"{slug} {colorway}.svg: counts {dict(Counter(found.values()))} != {dict(expected)}")
        check(found == art and not bad, f"{slug} {colorway}.svg: cells differ from the grid ({bad} misplaced or mislabeled)")
        check(f"Total: {cells} beads." in text, f"{slug} {colorway}.svg: description total")

    text = read(f"{root}bead-counts.csv")
    if text is not None:
        counts = list(csv.DictReader(io.StringIO(text)))
        check(Counter({r["symbol"]: int(r["bead_count"]) for r in counts}) == expected, f"{slug}: bead-counts.csv")
    text = read(f"{root}chart-grid.csv")
    if text is not None:
        grid = [row for row in csv.reader(io.StringIO(text)) if row][1:]
        check(["".join(row[1:]) for row in grid] == data["art"], f"{slug}: chart-grid.csv differs from the grid")

    for locale in ("en", "ja"):
        html = read(page_file(slug, locale))
        if html is None:
            continue
        table, total = table_counts(html)
        check(table == expected, f"{slug} {locale}: table {dict(table)} != {dict(expected)}")
        check(total == cells, f"{slug} {locale}: table total {total} != {cells}")
    print(f"{slug}: {data['columns']}x{data['rows']} = {cells} beads; " +
          ", ".join(f"{s} {expected[s]}" for s in symbols))

# 2. Links, language pairs and sitemap on every page, heart included.
sitemap = read("peyo-sitemap.xml") or ""
for slug, paths in PAGES.items():
    for locale, path in paths.items():
        html = read(page_file(slug, locale))
        check(f"{SITE}{path}</loc>" in sitemap, f"sitemap: {slug} {locale}")
        if html is None:
            continue
        name = f"{slug} {locale}"
        store, campaign, links = CAMPAIGNS[(slug, locale)]
        hrefs = [h.replace("&amp;", "&") for h in re.findall(r'href="(https://apps\.apple\.com/[^"]*)"', html)]
        want = f"https://apps.apple.com/{store}/app/id6791587493?pt=129044417&ct={campaign}&mt=8"
        check(len(hrefs) == links and all(h == want for h in hrefs),
              f"{name}: App Store links {hrefs} != {links} x {want}")
        check(f'<html lang="{locale}"' in html, f"{name}: html lang")
        check(f'<link rel="canonical" href="{SITE}{path}">' in html, f"{name}: canonical")
        for lang in ("en", "ja"):
            check(f'<link rel="alternate" hreflang="{lang}" href="{SITE}{paths[lang]}">' in html, f"{name}: hreflang {lang}")
        switch = re.search(r'<nav aria-label="Languages"><a href="([^"]*)"', html)
        check(bool(switch) and switch.group(1) == paths[OTHER[locale]], f"{name}: language link")
        more = re.search(r'<ul class="pattern-more">(.*?)</ul>', html)
        listed = re.findall(r'href="([^"]*)"', more.group(1)) if more else []
        others = [PAGES[s][locale] for s in PAGES if s != slug]
        check(listed == others, f"{name}: chart list {listed} != {others}")

# 3. Committed files equal the generator output (GitHub Pages == Deploy Now).
built = [(name, content) for _, name, content in build_pages()] + build_assets()
for name, content in built:
    committed = read(name)
    check(committed is None or committed == content + "\n", f"stale: {name} differs from the generator; run build-peyo-pattern-pages.py")
check(sorted(n for n, _ in built if n.endswith("index.html")) == sorted(page_file(s, l) for s in PAGES for l in PAGES[s]),
      "generator pages differ from the fixed page table")
spec = importlib.util.spec_from_file_location("build_deploy_now", ROOT / "scripts" / "build-deploy-now.py")
deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(deploy)
for slug, paths in PAGES.items():
    for locale, path in paths.items():
        rule = f"{{ source: '{path}', destination: '{path}index.html' }}"
        check(rule in deploy.NEXT_CONFIG, f"Deploy Now: no rewrite for {path}")
for rel in ["css/peyo-patterns.css"] + [f"assets/peyo-pattern-{slug}.jpg" for slug in CHARTS]:
    check((ROOT / rel).is_file(), f"missing file: {rel}")
    check(any(fnmatch.fnmatch(rel, pattern) for pattern in deploy.ASSETS), f"Deploy Now: {rel} is not in ASSETS")

if failures:
    print("\n".join(["FAILED"] + failures))
    sys.exit(1)
print("OK: counts, cell positions, campaign links, language pairs, chart lists, sitemap, "
      "generator output and Deploy Now routes agree")
