#!/usr/bin/env python3
"""ZIP から座標を引く小さな JSON を作る（/chillcast/chill-hours/this-winter/ 用）。

元データは米国国勢調査局の 2024 Gazetteer（ZCTA）。緯度経度を 0.1° に丸め、
先頭 1 桁ごとに 10 個へ分けて `_deploy-now/chillcast_zip/<桁>.json` に書き出す。
ページは入力された ZIP の先頭 1 桁に当たる 1 個だけを取得する。

    curl -O https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_Gaz_zcta_national.zip
    python3 scripts/build-chillcast-zip.py 2024_Gaz_zcta_national.zip
"""

import argparse
import io
import json
import pathlib
import re
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "_deploy-now/chillcast_zip"
ZIP_RE = re.compile(r"[0-9]{5}")


def read_gazetteer(lines) -> dict[str, list[float]]:
    """タブ区切りの行から {ZIP: [緯度, 経度]} を作る。見出しと値の末尾の空白は落とす。"""
    rows = iter(lines)
    header = [name.strip() for name in next(rows).split("\t")]
    code, lat, lon = (header.index(name) for name in ("GEOID", "INTPTLAT", "INTPTLONG"))
    points: dict[str, list[float]] = {}
    for line in rows:
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split("\t")]
        if not ZIP_RE.fullmatch(cells[code]):
            raise SystemExit(f"5 桁ではない ZCTA があります: {cells[code]!r}")
        points[cells[code]] = [round(float(cells[lat]), 1), round(float(cells[lon]), 1)]
    return points


def split_by_first_digit(points: dict[str, list[float]]) -> dict[str, dict[str, list[float]]]:
    shards: dict[str, dict[str, list[float]]] = {str(digit): {} for digit in range(10)}
    for code in sorted(points):
        shards[code[0]][code] = points[code]
    # 途中で切れた元データで、公開中の表を空にしない。書き込む前に止める。
    empty = [digit for digit, shard in shards.items() if not shard]
    if empty:
        raise SystemExit(f"{', '.join(empty)} で始まる ZIP が 1 件もありません。元データを確かめてください")
    return shards


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gazetteer", type=pathlib.Path, help="2024_Gaz_zcta_national.zip")
    args = parser.parse_args()

    with zipfile.ZipFile(args.gazetteer) as archive:
        names = [name for name in archive.namelist() if name.endswith(".txt")]
        if len(names) != 1:
            raise SystemExit(f"zip の中のテキストが 1 個ではありません: {names}")
        with archive.open(names[0]) as handle:
            points = read_gazetteer(io.TextIOWrapper(handle, encoding="utf-8-sig"))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for digit, shard in split_by_first_digit(points).items():
        path = OUT_DIR / f"{digit}.json"
        path.write_text(json.dumps(shard, separators=(",", ":")) + "\n", encoding="utf-8")
        print(f"{path.relative_to(ROOT)}  {len(shard)} 件  {path.stat().st_size} バイト")
    print(f"合計 {len(points)} 件")


if __name__ == "__main__":
    main()
