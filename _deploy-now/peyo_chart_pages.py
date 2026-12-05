"""Free peyote charts made from Peyo's Pinterest bead-art images.

The grid data lives in peyo_chart_data/<slug>.json (made by
scripts/peyo-chart-from-image.py). Every chart has two colorways that share the
same symbols, so the bead count per symbol is identical in both SVGs, the CSV
files and the table on the page. No tracking scripts or dependencies.
"""
from collections import Counter
from html import escape
from pathlib import Path
import json
import re

from peyo_site import SITE, PRODUCT_SITE, app_store_link, json_ld

DATA_DIR = Path(__file__).resolve().parent / "peyo_chart_data"
CELL_W, CELL_H = 39, 30  # Peyo's 1.3 bead ratio, the same cell size as the heart chart.
LEFT, TOP, PAD = 44, 40, 16
CAMPAIGN_MONTH = "202612"
INK_LIGHT, INK_DARK = "#ffffff", "#101317"

# The heart chart lives in peyo_patterns; it is listed first in every chart index.
HEART_NAME = {"en": "Heart", "ja": "ハート"}

# lead and alt take {columns}, {rows}, {colors}, {first} and {last} from the chart data.
CHARTS = {
    "starry-night": {
        "en": {
            "name": "Starry Night",
            "title": "Free Starry Night peyote pattern & bead counts | Peyo",
            "heading": "Starry Night, ready to bead.",
            "lead": "A free peyote-layout chart of swirling sky, moon and cypress, made from our Starry Night bead-art pin. {columns} columns, {colors} colors, exact bead counts and two colorways.",
            "alt": "Peyote-layout Starry Night chart, {columns} columns with {rows} cells per column, labeled {first} to {last}",
            "source": "This chart was made from Peyo’s Starry Night bead-art image on Pinterest, which is inspired by Vincent van Gogh’s The Starry Night (1889, public domain). The image is an illustration, not a photo of finished beadwork.",
            "license": "You may download, recolor, print and use this chart for personal beadwork. No purchase or email address is required.",
        },
        "ja": {
            "name": "星月夜",
            "title": "星月夜の無料ペヨーテ図案と色別ビーズ数 | Peyo",
            "heading": "星月夜を、ビーズで。",
            "lead": "渦巻く夜空と月、糸杉を描いたペヨーテ配列の図案です。Pinterestで公開した星月夜のビーズアート画像から起こしました。横{columns}列・{colors}色で、色別の粒数と2つの配色を用意しています。",
            "alt": "{first}〜{last}の記号付き星月夜の図案。横{columns}列、各列{rows}マスのペヨーテ配列",
            "source": "Pinterestで公開したPeyoの星月夜のビーズアート画像をもとに起こした図案です。画像はゴッホ『星月夜』（1889年、パブリックドメイン）に着想を得たイラストで、実際に編んだ作品の写真ではありません。",
            "license": "個人のビーズ制作のためのダウンロード、配色変更、印刷を自由に行えます。購入やメールアドレス登録は不要です。",
        },
    },
    "water-lilies": {
        "en": {
            "name": "Water Lilies",
            "title": "Free Water Lilies peyote pattern & bead counts | Peyo",
            "heading": "Water lilies, in soft pond colors.",
            "lead": "A free peyote-layout chart of pink water lilies on a blue-green pond, made from our Water Lilies bead-art pin. {columns} columns, {colors} colors, exact bead counts and two colorways.",
            "alt": "Peyote-layout Water Lilies chart, {columns} columns with {rows} cells per column, labeled {first} to {last}",
            "source": "This chart was made from Peyo’s Water Lilies bead-art image on Pinterest, which is inspired by Claude Monet’s Water Lilies series (public domain). The image is an illustration, not a photo of finished beadwork.",
            "license": "You may download, recolor, print and use this chart for personal beadwork. No purchase or email address is required.",
        },
        "ja": {
            "name": "睡蓮",
            "title": "睡蓮の無料ペヨーテ図案と色別ビーズ数 | Peyo",
            "heading": "睡蓮を、やわらかな水の色で。",
            "lead": "青緑の水面に浮かぶピンクの睡蓮を描いたペヨーテ配列の図案です。Pinterestで公開した睡蓮のビーズアート画像から起こしました。横{columns}列・{colors}色で、色別の粒数と2つの配色を用意しています。",
            "alt": "{first}〜{last}の記号付き睡蓮の図案。横{columns}列、各列{rows}マスのペヨーテ配列",
            "source": "Pinterestで公開したPeyoの睡蓮のビーズアート画像をもとに起こした図案です。画像はモネ『睡蓮』の連作（パブリックドメイン）に着想を得たイラストで、実際に編んだ作品の写真ではありません。",
            "license": "個人のビーズ制作のためのダウンロード、配色変更、印刷を自由に行えます。購入やメールアドレス登録は不要です。",
        },
    },
    "cosmos": {
        "en": {
            "name": "Cosmos flowers",
            "title": "Free cosmos flower peyote pattern & bead counts | Peyo",
            "heading": "Cosmos flowers on a navy night.",
            "lead": "A free peyote-layout chart of pink cosmos flowers and stems on navy, made from our Cosmos bead-art pin. {columns} columns, {colors} colors, exact bead counts and two colorways.",
            "alt": "Peyote-layout cosmos flower chart, {columns} columns with {rows} cells per column, labeled {first} to {last}",
            "source": "This chart was made from Peyo’s Cosmos bead-art image on Pinterest. The image is an original illustration, not a photo of finished beadwork.",
            "license": "Original Peyo sample design. You may download, recolor, print and use this chart for personal beadwork. No purchase or email address is required.",
        },
        "ja": {
            "name": "コスモス",
            "title": "コスモスの無料ペヨーテ図案と色別ビーズ数 | Peyo",
            "heading": "紺色の夜に咲く、コスモス。",
            "lead": "紺地にピンクのコスモスと茎を描いたペヨーテ配列の図案です。Pinterestで公開したコスモスのビーズアート画像から起こしました。横{columns}列・{colors}色で、色別の粒数と2つの配色を用意しています。",
            "alt": "{first}〜{last}の記号付きコスモスの図案。横{columns}列、各列{rows}マスのペヨーテ配列",
            "source": "Pinterestで公開したPeyoのコスモスのビーズアート画像をもとに起こした図案です。画像はオリジナルのイラストで、実際に編んだ作品の写真ではありません。",
            "license": "Peyoのオリジナル作例です。個人のビーズ制作のためのダウンロード、配色変更、印刷を自由に行えます。購入やメールアドレス登録は不要です。",
        },
    },
}

UI = {
    "en": {
        "lang": "en", "home": "/peyo/en/", "prefix": "/peyo/en/patterns/", "other_prefix": "/peyo/patterns/",
        "language": "日本語", "back": "About Peyo", "support": "Support & privacy", "skip": "Skip to the chart",
        "intro_cta": "Redraw this chart in Peyo",
        "chart": "Your free chart", "dimensions": "{columns} columns · {rows} cells per column · {total:,} beads",
        "zoom": "Tap the chart to open it at full size and zoom in on the letters.",
        "inspiration": "The Pinterest image this chart comes from",
        "inspiration_alt": "Peyo’s {name} bead-art illustration from Pinterest",
        "download": "Download chart (SVG)", "download_peyo": "Download Peyo palette chart (SVG)",
        "download_counts": "Download bead counts (CSV)", "download_grid": "Download chart grid (CSV)",
        "count": "Beads by color", "headers": ("Symbol", "Pinterest colors", "Peyo palette", "Beads"), "total": "Total",
        "variant": "See the Peyo palette colorway",
        "note": "Counts include every cell in the rectangular chart, including the background. Letters identify the colors, so you can read the chart without relying on color alone. Screen colors are illustrative, not bead brand or product numbers. The chart grid CSV has one line per row of the chart, with the symbol of each cell from column 1 on the left.",
        "how": "Redraw it in Peyo", "steps": (
            "Start a design and use the + handles on the right and bottom edges to grow the canvas to {columns} columns and {rows} rows. Adding an odd number of columns on the left would flip which columns sit half a bead lower.",
            "Draw each symbol with the Peyo palette color in the table. Every symbol has its own color, so Peyo’s counts match the table symbol by symbol.",
            "Check the total and color counts against the table, then export your design as an image or a project card.",
        ),
        "cta": "Get Peyo for iPhone and iPad", "cta_note": "For iPhone and iPad · Free drawing tools · Optional in-app purchases",
        "faq_title": "Questions about Peyo", "faq": (
            ("Which iPhone app can I use to design peyote stitch patterns?",
             "Peyo is an iPhone and iPad app made for peyote stitch. Its canvas shifts every other column by half a bead, like flat peyote, and you draw with your finger using a palette of 16 bead colors. The canvas grows or shrinks from any edge. Peyo is free to download, and drawing, bead counts and image export are free with no account. The first two saves are free; after that, Peyo may ask you to watch a short video ad before each save, and Peyo Pro saves without ads. Peyo does not lay out brick stitch or loom patterns, and you cannot add your own colors to the palette."),
            ("Can Peyo turn a photo into a bead pattern?",
             "Not automatically. Peyo does not convert photos into patterns. You can place a photo or illustration under the grid as a reference image, make it fainter, and color the beads over it by hand. Choosing and previewing an image is free. Drawing over a reference image is free on your first design; using reference images on more designs needs Peyo Pro."),
            ("Can Peyo count beads by color?",
             "Yes. While you draw, Peyo shows the total number of beads and the count for each color, and updates them with every change. Counting is free. Replacing one color with another across a whole design is a Peyo Pro feature."),
        ),
        "scope_title": "About this chart",
        "scope": "This is a design chart, not step-by-step bead-stitching instructions. Adjacent columns are shifted by half a bead, matching Peyo’s peyote canvas. Use your preferred flat-peyote stitching instructions for thread paths and finishing.",
        "more": "More free peyote charts",
    },
    "ja": {
        "lang": "ja", "home": "/peyo/", "prefix": "/peyo/patterns/", "other_prefix": "/peyo/en/patterns/",
        "language": "English", "back": "Peyoの紹介", "support": "サポート・プライバシー", "skip": "図案へ移動",
        "intro_cta": "Peyoでこの図案を描き写す",
        "chart": "無料の図案", "dimensions": "横{columns}列・各列{rows}マス・合計{total:,}粒",
        "zoom": "図案をタップすると原寸で開き、記号を拡大して読めます。",
        "inspiration": "図案のもとにしたPinterestの画像",
        "inspiration_alt": "PinterestのPeyoの{name}のビーズアート画像",
        "download": "図案を保存（SVG）", "download_peyo": "Peyoの16色の図案を保存（SVG）",
        "download_counts": "色別の粒数を保存（CSV）", "download_grid": "図案の記号を保存（CSV）",
        "count": "色ごとのビーズ数", "headers": ("記号", "Pinterestの配色", "Peyoの16色", "粒数"), "total": "合計",
        "variant": "Peyoの16色の配色を見る",
        "note": "背景を含む、長方形全体の粒数です。各マスに記号があるため、色だけに頼らず読めます。画面上の色は参考色で、ビーズの商品番号を表すものではありません。図案の記号のCSVは、図案の1行を1行にして、左端の1列目から各マスの記号を並べたものです。",
        "how": "Peyoで描き写す", "steps": (
            "図案を新しく始め、右辺と下辺の＋ボタンでキャンバスを横{columns}列・縦{rows}行まで広げます。左辺で奇数列を足すと、半粒下がる列が入れ替わります。",
            "記号ごとに、表の「Peyoの16色」の色で描きます。記号ごとに別の色を割り当てているため、Peyoの集計は記号ごとに表と一致します。",
            "色別の粒数と合計を表と照合し、図案を画像や作品カードとして書き出します。",
        ),
        "cta": "Peyoで自分の図案を描く", "cta_note": "iPhone・iPad対応・作図無料・任意のアプリ内課金あり",
        "faq_title": "Peyoについての質問", "faq": (
            ("ペヨーテステッチの図案を作れるiPhoneアプリは？",
             "Peyoは、ペヨーテステッチ用のiPhone・iPadアプリです。平面ペヨーテと同じく1列おきに半粒ずれたキャンバスに、16色のビーズパレットから選んで指で描きます。キャンバスはどの辺からでも広げたり狭めたりできます。ダウンロードは無料で、手描き、ビーズ数の集計、画像の書き出しは登録なしで無料です。保存は最初の2回が無料で、その後は保存のたびに短い動画広告の視聴を求められることがあります。Peyo Proなら広告なしで保存できます。ブリックステッチや織り機（ルーム）の配列には対応しておらず、パレットに自分で色を追加することもできません。"),
            ("写真からビーズの図案を作れますか？",
             "自動では作れません。Peyoには写真を図案に変換する機能はありません。写真やイラストを下絵としてグリッドの下に敷き、薄く表示したまま、その上からビーズを手で塗ります。画像の選択とプレビューは無料です。下絵の上に描けるのは、最初の1作品は無料で、2作品目以降はPeyo Proが必要です。"),
            ("色ごとのビーズ数を数えられますか？",
             "数えられます。描いている間、合計の粒数と色ごとの粒数が表示され、描くたびに更新されます。集計は無料です。図案の中の1色を別の色へまとめて置き換える機能は、Peyo Proの機能です。"),
        ),
        "scope_title": "この図案について",
        "scope": "図案の配色見本です。糸の通し方や仕上げ方を説明する編み方手順書ではありません。隣り合う列を半粒ずらしたPeyoのペヨーテ配列で表示しています。制作には普段お使いの平面ペヨーテの編み方を参照してください。",
        "more": "ほかの無料ペヨーテ図案",
    },
}


def load(slug):
    data = json.loads((DATA_DIR / f"{slug}.json").read_text(encoding="utf-8"))
    widths = {len(line) for line in data["art"]}
    if widths != {data["columns"]} or len(data["art"]) != data["rows"]:
        raise ValueError(f"{slug}: grid size does not match columns/rows")
    # Symbols and colors go into SVG class names, <style> and style attributes unescaped.
    symbols = [c["symbol"] for c in data["colors"]]
    for c in data["colors"]:
        if not re.fullmatch(r"[A-Z]", c["symbol"]) or not all(
                re.fullmatch(r"#[0-9a-f]{6}", c[k]) for k in ("pin_hex", "peyo_hex")):
            raise ValueError(f"{slug}: bad symbol or color {c}")
    if set("".join(data["art"])) - set(symbols) or len(set(symbols)) != len(symbols):
        raise ValueError(f"{slug}: art uses symbols outside the color list")
    data["counts"] = Counter("".join(data["art"]))
    return data


def asset_root(slug):
    return f"/peyo/patterns/{slug}/"


def svg_size(data):
    width = LEFT + data["columns"] * CELL_W + PAD
    height = TOP + data["rows"] * CELL_H + CELL_H // 2 + PAD
    return width, height


def relative_luminance(hex_color):
    """WCAG 2 relative luminance of a #rrggbb color."""
    def linear(value):
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(hex_color[i:i + 2], 16) / 255) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a, b):
    high, low = sorted((relative_luminance(a), relative_luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def ink_for(hex_color):
    """The letter color (white or near-black) with the higher contrast on the bead."""
    return max((INK_LIGHT, INK_DARK), key=lambda ink: contrast_ratio(hex_color, ink))


def chart_svg(slug, data, colorway):
    """colorway is "pin" or "peyo". Odd zero-based columns are shifted down half a bead."""
    key = "pin_hex" if colorway == "pin" else "peyo_hex"
    colors = {c["symbol"]: c[key] for c in data["colors"]}
    width, height = svg_size(data)
    style = ["text{font-family:system-ui,sans-serif;text-anchor:middle}",
             f".b{{stroke:{INK_DARK};stroke-width:1px}}",
             f".n{{font-size:13px;fill:{INK_DARK}}}", ".s{font-size:15px}"]
    for c in data["colors"]:
        s = c["symbol"].lower()
        style.append(f".f{s}{{fill:{colors[c['symbol']]}}}.t{s}{{fill:{ink_for(colors[c['symbol']])}}}")
    parts = []
    for column in range(data["columns"]):
        if column == 0 or (column + 1) % 5 == 0:
            parts.append(f'<text class="n" x="{LEFT + column * CELL_W + CELL_W / 2}" y="{TOP - 14}">{column + 1}</text>')
    for row in range(data["rows"]):
        if row == 0 or (row + 1) % 5 == 0:
            parts.append(f'<text class="n" x="{LEFT / 2}" y="{TOP + row * CELL_H + 20}">{row + 1}</text>')
    for row, line in enumerate(data["art"]):
        for column, symbol in enumerate(line):
            x = LEFT + column * CELL_W
            y = TOP + row * CELL_H + (column % 2) * CELL_H // 2
            s = symbol.lower()
            parts.append(f'<rect class="b f{s}" x="{x + 1}" y="{y + 1}" width="37" height="28" rx="5"/><text class="s t{s}" x="{x + CELL_W / 2}" y="{y + 20}">{symbol}</text>')
    counts = ", ".join(f'{c["symbol"]}: {data["counts"][c["symbol"]]}' for c in data["colors"])
    total = sum(data["counts"].values())
    label = "Pinterest colors" if colorway == "pin" else "Peyo palette"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-labelledby="title desc"><title id="title">Peyo {CHARTS[slug]["en"]["name"]} design chart — {label}</title>'
            f'<desc id="desc">{data["columns"]} columns, {data["rows"]} cells in each column. Odd-numbered zero-based columns are shifted down half a bead. '
            f'Column numbers run along the top and row numbers down the left. {counts}. Total: {total} beads.</desc>'
            f'<style>{"".join(style)}</style><rect width="{width}" height="{height}" fill="#ffffff"/>'
            + "".join(parts) + "</svg>")


def counts_csv(data):
    rows = "".join(f'{c["symbol"]},{c["pin_hex"]},{c["peyo_en"]},{c["peyo_hex"]},{data["counts"][c["symbol"]]}\n'
                   for c in data["colors"])
    return "symbol,pinterest_hex,peyo_color,peyo_hex,bead_count\n" + rows


def grid_csv(data):
    header = "row," + ",".join(f"c{n + 1}" for n in range(data["columns"])) + "\n"
    return header + "".join(f"{n + 1}," + ",".join(line) + "\n" for n, line in enumerate(data["art"]))


def build_chart_assets():
    assets = []
    for slug in CHARTS:
        data = load(slug)
        root = asset_root(slug).lstrip("/")
        assets += [(f"{root}{slug}-pinterest.svg", chart_svg(slug, data, "pin")),
                   (f"{root}{slug}-peyo.svg", chart_svg(slug, data, "peyo")),
                   (f"{root}bead-counts.csv", counts_csv(data)),
                   (f"{root}chart-grid.csv", grid_csv(data))]
    return assets


def page_path(locale, slug):
    return f'{UI[locale]["prefix"]}{slug}/'


def more_charts(locale, current):
    ui = UI[locale]
    index = [("heart", HEART_NAME[locale])] + [(slug, CHARTS[slug][locale]["name"]) for slug in CHARTS]
    links = "".join(f'<li><a href="{page_path(locale, slug)}">{escape(name)}</a></li>'
                    for slug, name in index if slug != current)
    return (f'<section class="pattern-more-section" aria-labelledby="more-title"><h2 id="more-title">{ui["more"]}</h2>'
            f'<ul class="pattern-more">{links}</ul></section>')


def store_link(locale, slug):
    return app_store_link(locale, f"free-{slug}-{locale}-{CAMPAIGN_MONTH}")


def swatch(hex_color, label):
    return f'<span class="pattern-swatch" style="background:{hex_color}" aria-hidden="true"></span>{escape(label)}'


def render_chart(locale, slug):
    ui, data = UI[locale], load(slug)
    root, total = asset_root(slug), sum(data["counts"].values())
    symbols = [c["symbol"] for c in data["colors"]]
    facts = {"columns": data["columns"], "rows": data["rows"], "colors": len(symbols),
             "first": symbols[0], "last": symbols[-1]}
    copy = dict(CHARTS[slug][locale], lead=CHARTS[slug][locale]["lead"].format(**facts),
                alt=CHARTS[slug][locale]["alt"].format(**facts))
    width, height = svg_size(data)
    path, other = page_path(locale, slug), f'{ui["other_prefix"]}{slug}/'
    store = store_link(locale, slug)
    image = f"/assets/peyo-pattern-{slug}.jpg"
    peyo_name = "peyo_en" if locale == "en" else "peyo_ja"
    fmt = {"columns": data["columns"], "rows": data["rows"], "total": total}
    rows = "".join(
        f'<tr><th scope="row">{c["symbol"]}</th><td>{swatch(c["pin_hex"], c["pin_hex"])}</td>'
        f'<td>{swatch(c["peyo_hex"], c[peyo_name])}</td><td>{data["counts"][c["symbol"]]:,}</td></tr>'
        for c in data["colors"])
    headers = "".join(f'<th scope="col">{x}</th>' for x in ui["headers"])
    steps = "".join(f"<li>{escape(x.format(**fmt))}</li>" for x in ui["steps"])
    faq = "".join(f"<h3>{escape(q)}</h3><p>{escape(a)}</p>" for q, a in ui["faq"])
    article = {"@context": "https://schema.org", "@type": "Article", "headline": copy["title"], "description": copy["lead"],
               "inLanguage": ui["lang"], "url": SITE + path, "author": {"@type": "Organization", "name": "Peyo"},
               "image": SITE + image}
    faq_data = {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": ui["lang"], "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in ui["faq"]]}
    alt = escape(copy["alt"], quote=True)
    return f'''<!doctype html>
<html lang="{ui['lang']}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(copy['title'])}</title><meta name="description" content="{escape(copy['lead'], quote=True)}">
<meta property="og:type" content="article"><meta property="og:title" content="{escape(copy['title'], quote=True)}">
<meta property="og:description" content="{escape(copy['lead'], quote=True)}"><meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}{image}">
<link rel="canonical" href="{SITE}{path}"><link rel="alternate" hreflang="en" href="{SITE}{page_path('en', slug)}"><link rel="alternate" hreflang="ja" href="{SITE}{page_path('ja', slug)}">
<link rel="icon" href="/assets/peyo-icon.png"><link rel="stylesheet" href="/css/peyo.css"><link rel="stylesheet" href="/css/peyo-patterns.css">
<script type="application/ld+json">{json_ld(article)}</script>
<script type="application/ld+json">{json_ld(faq_data)}</script></head>
<body class="peyo-page pattern-page"><a class="pattern-skip" href="#chart">{ui['skip']}</a>
<header class="pattern-header"><a href="{PRODUCT_SITE}{ui['home']}" class="pattern-brand"><img src="/assets/peyo-icon.png" alt="" width="44" height="44"><strong>Peyo</strong></a><nav aria-label="Languages"><a href="{other}">{ui['language']}</a><a href="{PRODUCT_SITE}{ui['home']}">{ui['back']}</a></nav></header>
<main class="pattern-main"><p class="peyo-kicker">FREE PEYOTE DESIGN CHART</p><h1>{escape(copy['heading'])}</h1><p class="pattern-lead">{escape(copy['lead'])}</p>
<div class="pattern-actions"><a class="pattern-link" href="{escape(store, quote=True)}">{ui['intro_cta']}</a></div>
<section id="chart" class="pattern-chart-section--large" aria-labelledby="chart-title"><h2 id="chart-title">{ui['chart']}</h2><p>{ui['dimensions'].format(**fmt)}</p>
<figure><a href="{root}{slug}-pinterest.svg"><img class="pattern-chart" src="{root}{slug}-pinterest.svg" width="{width}" height="{height}" alt="{alt}"></a><figcaption class="pattern-note">{ui['zoom']}</figcaption></figure>
<div class="pattern-actions"><a class="peyo-button peyo-button--dark" href="{root}{slug}-pinterest.svg" download="peyo-{slug}.svg">{ui['download']}</a><a class="pattern-link" href="{root}bead-counts.csv" download="peyo-{slug}-bead-counts.csv">{ui['download_counts']}</a><a class="pattern-link" href="{root}chart-grid.csv" download="peyo-{slug}-chart-grid.csv">{ui['download_grid']}</a></div>
<h3>{ui['count']}</h3><div class="pattern-table"><table><thead><tr>{headers}</tr></thead><tbody>{rows}<tr><th scope="row" colspan="3">{ui['total']}</th><td>{total:,}</td></tr></tbody></table></div><p class="pattern-note">{ui['note']}</p>
<details><summary>{ui['variant']}</summary><img class="pattern-chart" src="{root}{slug}-peyo.svg" width="{width}" height="{height}" alt="{alt}" loading="lazy"><a class="pattern-link" href="{root}{slug}-peyo.svg" download="peyo-{slug}-peyo-palette.svg">{ui['download_peyo']}</a></details>
<figure class="pattern-source"><img src="{image}" width="600" height="900" alt="{escape(ui['inspiration_alt'].format(name=copy['name']), quote=True)}" loading="lazy"><figcaption>{ui['inspiration']}</figcaption></figure></section>
<section aria-labelledby="make-title"><h2 id="make-title">{ui['how']}</h2><ol>{steps}</ol><a class="peyo-button peyo-button--dark" href="{escape(store, quote=True)}">{ui['cta']}</a><p class="pattern-note">{ui['cta_note']}</p></section>
<section aria-labelledby="faq-title"><h2 id="faq-title">{ui['faq_title']}</h2>{faq}</section>
<section aria-labelledby="about-title"><h2 id="about-title">{ui['scope_title']}</h2><p>{ui['scope']}</p><p>{escape(copy['source'])}</p><p>{escape(copy['license'])}</p></section>
{more_charts(locale, slug)}</main>
<footer class="pattern-footer"><a href="{PRODUCT_SITE}{ui['home']}">{ui['back']}</a><a href="https://atani.github.io/peyo-legal/">{ui['support']}</a></footer></body></html>'''


def build_chart_pages():
    return [(page_path(locale, slug), page_path(locale, slug).lstrip("/") + "index.html", render_chart(locale, slug))
            for slug in CHARTS for locale in ("en", "ja")]
