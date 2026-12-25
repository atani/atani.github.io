"""今季と過去 10 冬の同日比較、ZIP の引き当て、ページの文章を確かめる。

静的な表（Python）とページの計算（JavaScript）が同じ数字を出すことを、
決まった形の気温列で突き合わせる。NASA POWER には触れない。

    python3 -m unittest discover -s scripts -p 'test_*.py' -v
"""

import contextlib
import datetime as dt
import importlib.util
import io
import json
import pathlib
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
PAGE_SCRIPT = ROOT / "_deploy-now/chillcast-this-winter.js"
NODE = shutil.which("node")


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build = _load("build_chillcast_pages", "build-chillcast-pages.py")
zips = _load("build_chillcast_zip", "build-chillcast-zip.py")


def run_node(expression: str, payload) -> object:
    """page（chillcast-this-winter.js の export）と input を使う式を評価する。"""
    script = (
        "const page = require(process.argv[1]);"
        "const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        f"process.stdout.write(JSON.stringify({expression}));"
    )
    result = subprocess.run([NODE, "-e", script, str(PAGE_SCRIPT)], input=json.dumps(payload),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def winters(target: int, end: dt.date, hours_per_day, warm: float = 20.0) -> dict[str, float]:
    """1 日のうち先頭 n 時間だけ 5°C、残りは warm にした気温列。n は冬の開始年と日付で決める。"""
    values: dict[str, float] = {}
    day = dt.date(target - 10, 9, 1)
    while day <= end:
        winter = day.year if day.month >= 9 else day.year - 1
        cold = hours_per_day(winter, day)
        prefix = day.strftime("%Y%m%d")
        for hour in range(24):
            values[f"{prefix}{hour:02d}"] = 5.0 if hour < cold else warm
        day += dt.timedelta(days=1)
    return values


def varied(winter: int, day: dt.date) -> int:
    return (winter * 7 + day.toordinal()) % 9


class SameDateTests(unittest.TestCase):
    def test_latest_winter_switches_on_the_first_november_day(self):
        cases = {dt.date(2026, 10, 31): 2025, dt.date(2026, 11, 1): 2026, dt.date(2026, 12, 31): 2026,
                 dt.date(2027, 1, 1): 2026, dt.date(2027, 2, 28): 2026, dt.date(2027, 3, 1): 2026,
                 dt.date(2027, 7, 15): 2026}
        for day, expected in cases.items():
            with self.subTest(day=day):
                self.assertEqual(build.latest_winter(day), expected)

    def test_past_winters_stop_on_the_same_calendar_day(self):
        self.assertEqual(build.same_date_end("chill", 2020, 2026, dt.date(2026, 12, 22)), dt.date(2020, 12, 22))
        self.assertEqual(build.same_date_end("chill", 2020, 2026, dt.date(2027, 1, 5)), dt.date(2021, 1, 5))

    def test_end_of_february_means_the_last_day_in_every_winter(self):
        # 2026–27 は平年、2023–24 はうるう年。
        self.assertEqual(build.same_date_end("chill", 2023, 2026, dt.date(2027, 2, 28)), dt.date(2024, 2, 29))
        self.assertEqual(build.same_date_end("chill", 2026, 2027, dt.date(2028, 2, 29)), dt.date(2027, 2, 28))

    def test_28_february_of_a_leap_winter_is_not_the_end(self):
        self.assertEqual(build.same_date_end("chill", 2023, 2027, dt.date(2028, 2, 28)), dt.date(2024, 2, 28))

    def test_leap_day_inside_the_dynamic_window_falls_back_to_the_28th(self):
        self.assertEqual(build.same_date_end("dynamic", 2026, 2027, dt.date(2028, 2, 29)), dt.date(2027, 2, 28))
        self.assertEqual(build.same_date_end("dynamic", 2023, 2027, dt.date(2028, 2, 29)), dt.date(2024, 2, 29))


class SeasonToDateTests(unittest.TestCase):
    def test_counts_average_and_rank_by_hand(self):
        # 11/1〜11/10 の 10 日間。過去は 1 日 1〜10 時間、今季は 3 時間。
        end = dt.date(2026, 11, 10)
        season = build.season_to_date(
            winters(2026, end, lambda winter, day: 3 if winter == 2026 else winter - 2015), end)
        self.assertEqual(season["current"]["forty_five"], 30)
        self.assertEqual([w["forty_five"] for w in season["past"]], [10 * n for n in range(1, 11)])
        self.assertEqual((season["average"], season["difference"]), (55, -25))
        self.assertEqual(season["percent"], 45)
        self.assertEqual((season["winters_with_more"], season["winters_with_less"]), (7, 2))
        self.assertFalse(season["complete"])

    def test_percent_is_left_out_when_the_average_is_under_fifty(self):
        end = dt.date(2026, 11, 10)
        low = build.season_to_date(winters(2026, end, lambda winter, day: 4), end)
        self.assertEqual(low["average"], 40)
        self.assertIsNone(low["percent"])
        enough = build.season_to_date(winters(2026, end, lambda winter, day: 5), end)
        self.assertEqual(enough["average"], 50)
        self.assertEqual(enough["percent"], 0)

    def test_first_november_day_compares_one_day(self):
        end = dt.date(2026, 11, 1)
        season = build.season_to_date(winters(2026, end, lambda winter, day: 6), end)
        self.assertEqual(season["current"]["forty_five"], 6)
        self.assertEqual(season["average"], 6)

    def test_october_shows_the_previous_winter_in_full(self):
        end = dt.date(2026, 10, 31)
        season = build.season_to_date(winters(2025, end, lambda winter, day: 1), end)
        self.assertTrue(season["complete"])
        self.assertEqual(season["current"]["label"], "2025–26")
        self.assertEqual(season["current"]["forty_five"], 120)
        self.assertEqual(season["through"], dt.date(2026, 2, 28))
        self.assertEqual(season["dynamic_through"], dt.date(2026, 3, 31))

    def test_early_march_already_uses_the_winter_that_just_ended(self):
        end = dt.date(2027, 3, 5)
        season = build.season_to_date(winters(2026, end, lambda winter, day: 1), end)
        self.assertEqual(season["current"]["label"], "2026–27")
        self.assertEqual(season["dynamic_through"], end)

    def test_gap_of_a_day_is_refused_in_any_winter(self):
        end = dt.date(2026, 12, 22)
        for day in ("20261115", "20181115", "20180120"):
            values = winters(2026, end, varied)
            for hour in range(24):
                del values[f"{day}{hour:02d}"]
            with self.subTest(day=day), self.assertRaises(RuntimeError):
                build.season_to_date(values, end)


@unittest.skipUnless(NODE, "node が見つからないので JavaScript 側を実行できません")
class SeasonParityTests(unittest.TestCase):
    KEYS = {"forty_five": "fortyFive", "utah": "utah", "dynamic": "dynamic"}

    def _both(self, target, end, hours_per_day, warm=12.0):
        values = winters(target, end, hours_per_day, warm)
        ends = dt.datetime.combine(end, dt.time(), dt.timezone.utc).timestamp() * 1000
        return build.season_to_date(values, end), run_node(
            "page.seasonToDate(input.values, input.end)", {"values": values, "end": ends})

    def assert_same(self, mine, theirs):
        self.assertEqual(len(theirs["past"]), 10)
        for left, right in zip([*mine["past"], mine["current"]], [*theirs["past"], theirs["current"]]):
            self.assertEqual(left["label"], right["label"])
            self.assertEqual(left.get("full"), right["full"])
            for key, js_key in self.KEYS.items():
                self.assertAlmostEqual(left[key], right[js_key], places=9)
        for key, js_key in self.KEYS.items():
            self.assertAlmostEqual(mine["means"][key], theirs["means"][js_key], places=9)
        for key, js_key in (("average", "average"), ("difference", "difference"), ("percent", "percent"),
                            ("complete", "complete"), ("winters_with_more", "wintersWithMore"),
                            ("winters_with_less", "wintersWithLess")):
            self.assertEqual(mine[key], theirs[js_key], key)
        for key, js_key in (("through", "through"), ("dynamic_through", "dynamicThrough")):
            self.assertEqual(mine[key].isoformat(),
                             dt.datetime.fromtimestamp(theirs[js_key] / 1000, dt.timezone.utc).date().isoformat())

    def test_matches_on_every_kind_of_cutoff(self):
        cases = [
            (2026, dt.date(2026, 11, 1)), (2026, dt.date(2026, 12, 22)), (2026, dt.date(2027, 2, 28)),
            (2026, dt.date(2027, 3, 5)), (2026, dt.date(2027, 10, 31)),
            (2027, dt.date(2028, 2, 28)), (2027, dt.date(2028, 2, 29)), (2027, dt.date(2028, 3, 1)),
        ]
        for target, end in cases:
            with self.subTest(end=end):
                self.assert_same(*self._both(target, end, varied))

    def test_half_hour_average_rounds_the_same_way(self):
        # 1 日だけの比較で、過去の平均が 4.5 と 5.5 になる 2 通り。偶数丸めなら 4 と 6 になる。
        for low, expected in ((4, 5), (5, 6)):
            with self.subTest(low=low):
                mine, theirs = self._both(2026, dt.date(2026, 11, 1),
                                          lambda winter, day: low + (winter % 2 if winter < 2026 else 0))
                self.assertEqual(mine["means"]["forty_five"], low + 0.5)
                self.assertEqual(mine["average"], expected)
                self.assert_same(mine, theirs)

    def test_average_under_fifty_and_all_zero(self):
        for cold in (0, 4):
            with self.subTest(cold=cold):
                mine, theirs = self._both(2026, dt.date(2026, 11, 10), lambda winter, day: cold)
                self.assertIsNone(theirs["percent"])
                self.assertEqual((theirs["wintersWithMore"], theirs["wintersWithLess"]), (0, 0))
                self.assert_same(mine, theirs)

    def test_javascript_refuses_the_same_gap(self):
        end = dt.date(2026, 12, 22)
        values = winters(2026, end, varied)
        for hour in range(24):
            del values[f"20181115{hour:02d}"]
        ends = dt.datetime.combine(end, dt.time(), dt.timezone.utc).timestamp() * 1000
        message = run_node(
            "(() => { try { page.seasonToDate(input.values, input.end); return null; }"
            " catch (error) { return error.message; } })()", {"values": values, "end": ends})
        self.assertEqual(message, "NASA POWER has gaps in the 2018–19 winter here.")


@unittest.skipUnless(NODE, "node が見つからないので JavaScript 側を実行できません")
class WordingTests(unittest.TestCase):
    def _season(self, **changes):
        season = {"complete": False, "difference": -63, "percent": 28, "wintersWithMore": 8,
                  "wintersWithLess": 2, "current": {"label": "2026–27", "fortyFive": 166},
                  "past": [{"full": 100 * n} for n in range(1, 11)]}
        season.update(changes)
        return season

    def _text(self, name, season, *args):
        return run_node(f"page.{name}(input.season, ...input.args)", {"season": season, "args": list(args)})

    def test_answer(self):
        self.assertEqual(self._text("answerText", self._season()),
                         "166 chill hours so far, 63 fewer than the average of the last 10 winters by this date")
        self.assertEqual(self._text("answerText", self._season(difference=0)),
                         "166 chill hours so far, the same as the average of the last 10 winters by this date")
        self.assertEqual(self._text("answerText", self._season(
            complete=True, difference=5, current={"label": "2025–26", "fortyFive": 1})),
            "1 chill hour in winter 2025–26, 5 more than the average of the 10 winters before it")

    def test_rank(self):
        self.assertEqual(self._text("rankText", self._season()),
                         "Of the last 10 winters, 8 had more chill and 2 had less by this date."
                         " This winter is 28% below average so far.")
        self.assertEqual(self._text("rankText", self._season(wintersWithMore=0, wintersWithLess=9, percent=None)),
                         "Of the last 10 winters, 9 had less chill and 1 had the same by this date.")
        self.assertEqual(self._text("rankText", self._season(wintersWithMore=0, wintersWithLess=0, percent=None)),
                         "Of the last 10 winters, 10 had the same amount by this date.")
        self.assertEqual(self._text("rankText", self._season(complete=True, difference=5, percent=3)),
                         "Of the 10 winters before it, 8 had more chill and 2 had less. It finished 3% above average.")

    def test_need_reports_history_and_shortfall_without_a_forecast(self):
        self.assertEqual(self._text("needText", self._season(), 800),
                         "This winter needs 634 more. 3 of the last 10 winters reached 800 hours here"
                         " by the end of February.")
        self.assertIn("already reached it, with 166 so far", self._text("needText", self._season(), 166))
        self.assertIn("ended 634 hours short", self._text("needText", self._season(complete=True), 800))


@unittest.skipUnless(NODE, "node が見つからないので JavaScript 側を実行できません")
class ZipTests(unittest.TestCase):
    def test_accepts_five_digits_and_zip_plus_four(self):
        texts = ["31030", " 01001 ", "31030-1234", "310301234", "", "3103", "310300", "abcde", "３１０３０", "31030-"]
        self.assertEqual(run_node("input.map(page.normaliseZip)", texts),
                         ["31030", "01001", "31030", "31030", None, None, None, None, None, None])

    def _shard(self, digit):
        return json.loads((ROOT / f"_deploy-now/chillcast_zip/{digit}.json").read_text(encoding="utf-8"))

    def test_lookup_keeps_the_leading_zero(self):
        self.assertEqual(run_node("page.lookupZip(input, '01001')", self._shard(0)), [42.1, -72.6])
        self.assertEqual(run_node("page.lookupZip(input, '31030')", self._shard(3)), [32.6, -83.9])

    def test_unknown_zip_offers_close_numbers_from_the_same_prefix(self):
        shard = self._shard(3)
        self.assertNotIn("31099", shard)
        self.assertIsNone(run_node("page.lookupZip(input, '31099')", shard))
        self.assertIsNone(run_node("page.lookupZip(input, 'constructor')", shard))
        nearby = run_node("page.nearbyZips(input, '31099')", shard)
        self.assertEqual(len(nearby), 3)
        for code in nearby:
            self.assertTrue(code.startswith("310"))
            self.assertIn(code, shard)


class ZipDataTests(unittest.TestCase):
    def test_reader_strips_trailing_spaces_and_keeps_leading_zeros(self):
        lines = ["GEOID\tALAND\tINTPTLAT\tINTPTLONG   \n", "00601\t1\t18.180555\t-66.749961   \n", "\n"]
        self.assertEqual(zips.read_gazetteer(lines), {"00601": [18.2, -66.7]})

    def test_reader_refuses_a_malformed_code(self):
        with self.assertRaises(SystemExit):
            zips.read_gazetteer(["GEOID\tINTPTLAT\tINTPTLONG\n", "601\t18.1\t-66.7\n"])

    def test_committed_files_hold_only_their_own_first_digit(self):
        total = 0
        for digit in "0123456789":
            shard = json.loads((ROOT / f"_deploy-now/chillcast_zip/{digit}.json").read_text(encoding="utf-8"))
            total += len(shard)
            self.assertTrue(all(code[0] == digit and len(code) == 5 for code in shard))
        self.assertEqual(total, 33791)


class SnapshotWriteTests(unittest.TestCase):
    """取得を差し替えて、書き込みの条件と締め日の揃え方を確かめる。"""

    def _run(self, download):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "season.json"
            normals = build.DATA_PATH.read_bytes()
            with mock.patch.object(build, "SEASON_PATH", path), \
                    mock.patch.object(build, "probe_version", lambda: "test"), \
                    mock.patch.object(build, "download_hourly", download), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = build.build_season_snapshot()
            self.assertEqual(build.DATA_PATH.read_bytes(), normals, "平年値を書き換えています")
            return code, json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def test_every_place_is_cut_at_the_slowest_place(self):
        today = dt.date.today()
        target = build.latest_winter(today)
        late = winters(target, today - dt.timedelta(days=5), lambda winter, day: 2)
        full = winters(target, today - dt.timedelta(days=3), lambda winter, day: 2)
        code, written = self._run(lambda site, start, end: late if site["slug"] == "fresno" else full)
        self.assertEqual(code, 0)
        self.assertEqual(len(written["sites"]), 55)
        self.assertEqual({site["hours"] for site in written["sites"]}, {written["sites"][0]["average"]})

    def test_one_failed_place_keeps_the_committed_file(self):
        today = dt.date.today()
        values = winters(build.latest_winter(today), today, lambda winter, day: 2)

        def download(site, start, end):
            if site["slug"] == "fresno":
                raise RuntimeError("テスト用の取得失敗")
            return values

        self.assertEqual(self._run(download), (1, None))


if __name__ == "__main__":
    unittest.main()
