"""生成した ChillCast のページの構造を確かめる。

build_pages() を 1 回だけ呼び、URL の重複・内部リンク切れ・出典表記・
title と description の重複を検査する。数値そのものではなく、同じ構造の
ページを大量に出す設計で壊れやすいところを固定する。

    python3 -m unittest discover -s _deploy-now -p 'test_*.py' -v
"""

import datetime as dt
import html
import importlib.util
import json
import pathlib
import re
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import chillcast_pages  # noqa: E402
from promo_apps import PROMO_APPS, render_promo_page  # noqa: E402

# ChillCast のページ群の外で生成される、リンクしてよいパス。
EXTERNAL_PATHS = {"/chillcast/en/"}
# 静的アセットはページではないので内部リンク検査の対象外にする。
ASSET_PREFIXES = ("/css/", "/assets/", "/js/")


class GeneratedPagesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = chillcast_pages.build_pages()
        cls.paths = [path for path, _, _ in cls.pages]
        cls.outputs = [out for _, out, _ in cls.pages]
        cls.html = {path: html for path, _, html in cls.pages}

    def test_builds_every_expected_page(self):
        data = chillcast_pages.load_data()
        varieties = chillcast_pages.load_varieties()
        countries = {site["country_slug"] for site in data["sites"]}
        # 地点の一覧・品種の一覧・今季のページ
        expected = 3 + len(countries) + len(chillcast_pages.PUBLISHED_SITES) + len(varieties)
        self.assertEqual(len(self.pages), expected)

    def test_no_duplicate_url_paths(self):
        duplicates = [p for p in set(self.paths) if self.paths.count(p) > 1]
        self.assertEqual(duplicates, [])

    def test_no_duplicate_output_files(self):
        duplicates = [o for o in set(self.outputs) if self.outputs.count(o) > 1]
        self.assertEqual(duplicates, [])

    def test_every_internal_link_resolves_to_a_generated_page(self):
        known = set(self.paths) | EXTERNAL_PATHS
        broken = []
        for path, html in self.html.items():
            for href in re.findall(r'href="([^"]+)"', html):
                if href.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                if href.startswith(ASSET_PREFIXES):
                    continue
                target = href.split("#", 1)[0]
                if target and target not in known:
                    broken.append((path, href))
        self.assertEqual(broken, [])

    def test_every_page_carries_nasa_attribution(self):
        for path, html in self.html.items():
            with self.subTest(path=path):
                self.assertIn("National Aeronautics and Space Administration", html)
                self.assertIn("Prediction Of Worldwide Energy Resources", html)
                self.assertIn("NASA does not endorse ChillCast.", html)
                self.assertIn("power.larc.nasa.gov", html)

    def test_every_page_carries_the_regional_estimate_notice(self):
        for path, html in self.html.items():
            with self.subTest(path=path):
                self.assertIn("regional estimates", html)

    def test_titles_are_unique(self):
        titles = [re.search(r"<title>(.*?)</title>", html, re.S).group(1)
                  for html in self.html.values()]
        duplicates = [t for t in set(titles) if titles.count(t) > 1]
        self.assertEqual(duplicates, [])

    def test_descriptions_are_unique(self):
        pattern = re.compile(r'<meta name="description" content="(.*?)">', re.S)
        found = [pattern.search(html).group(1) for html in self.html.values()]
        duplicates = [d for d in set(found) if found.count(d) > 1]
        self.assertEqual(duplicates, [])

    def test_pages_do_not_embed_canonical(self):
        # canonical の差し込みは scripts/build-deploy-now.py の rewrite() の責務。
        for path, html in self.html.items():
            with self.subTest(path=path):
                self.assertNotIn('rel="canonical"', html)

    def test_published_site_pages_link_to_a_local_extension_service(self):
        data = chillcast_pages.load_data()
        published = [s for s in data["sites"] if chillcast_pages.is_published(s)]
        self.assertEqual(len(published), len(chillcast_pages.PUBLISHED_SITES))
        for site in published:
            with self.subTest(slug=site["slug"]):
                html = self.html[chillcast_pages.site_path(site)]
                self.assertIn("Station data for", html)

    def test_site_pages_show_at_most_three_fitting_varieties(self):
        data = chillcast_pages.load_data()
        for site in (s for s in data["sites"] if chillcast_pages.is_published(s)):
            html = self.html[chillcast_pages.site_path(site)]
            section = html.split("Which fruit varieties suit", 1)[1].split("</section>", 1)[0]
            rows = section.count("<tr>") - section.count("<thead>")
            with self.subTest(slug=site["slug"]):
                self.assertLessEqual(rows, chillcast_pages.TOP_FITS)

    def test_variety_pages_show_a_source_link(self):
        varieties = chillcast_pages.load_varieties()
        for variety in varieties:
            with self.subTest(variety=variety["name"]):
                self.assertTrue(variety.get("source"), "出典 URL がありません")
                html = self.html[variety["path"]]
                self.assertIn(variety["source"].replace("&", "&amp;"), html)

    def test_country_index_carries_a_country_specific_paragraph(self):
        data = chillcast_pages.load_data()
        for country_slug, country in {(s["country_slug"], s["country"]) for s in data["sites"]}:
            path = f"{chillcast_pages.CHILL_ROOT}{country_slug}/"
            with self.subTest(country=country):
                self.assertIn(chillcast_pages.COUNTRY_NOTES[country][:60],
                              self.html[path].replace("&#x27;", "'").replace("&amp;", "&"))

    def test_nearby_locations_stay_within_the_distance_limit(self):
        data = chillcast_pages.load_data()
        published = [s for s in data["sites"] if chillcast_pages.is_published(s)]
        by_path = {chillcast_pages.site_path(s): s for s in published}
        for path, site in by_path.items():
            html = self.html[path]
            for km in re.findall(r"— (\d+) km</li>", html):
                with self.subTest(slug=site["slug"]):
                    self.assertLessEqual(float(km), chillcast_pages.NEARBY_MAX_KM)

    def test_variety_json_payload_closes_exactly_once(self):
        """埋め込んだ JSON の後に閉じタグが 1 つだけあること。

        最初の `</script>` で切り出すと、注入された閉じタグが切り取り位置に
        なってしまい、エスケープを外しても検出できない。出現回数で見る。
        """
        index = self.html[chillcast_pages.CHILL_ROOT]
        tail = index.split('id="chill-varieties">', 1)[1]
        self.assertEqual(tail.count("</script>"), 1)


class SeasonPageTests(unittest.TestCase):
    """今季の同日比較のページと、そこへの導線。"""

    @classmethod
    def setUpClass(cls):
        cls.html = {path: html for path, _, html in chillcast_pages.build_pages()}
        cls.page = cls.html[chillcast_pages.SEASON_PATH]
        cls.season = chillcast_pages.load_season()

    def test_only_this_page_uses_the_campaign_link(self):
        campaign = ('href="https://apps.apple.com/app/apple-store/id6785241430'
                    '?pt=129044417&amp;ct=season-check-2612&amp;mt=8"')
        self.assertEqual(chillcast_pages.STORE, "https://apps.apple.com/us/app/id6785241430")
        for path, html in self.html.items():
            with self.subTest(path=path):
                if path == chillcast_pages.SEASON_PATH:
                    self.assertEqual(html.count(campaign), 2)
                    self.assertNotIn(chillcast_pages.STORE, html)
                else:
                    self.assertNotIn("season-check-2612", html)
                    self.assertIn(f'href="{chillcast_pages.STORE}"', html)

    def test_first_app_link_follows_the_tree_answer(self):
        order = [self.page.index(mark) for mark in
                 ('id="season-need"', "season-check-2612", "Two other chill models")]
        self.assertEqual(order, sorted(order))

    def test_airport_check_is_dated_and_agrees_with_its_own_numbers(self):
        check = chillcast_pages.AIRPORT_CHECK
        section = " ".join(self.page.split("How close is the estimate?", 1)[1].split("</section>", 1)[0].split())
        self.assertEqual(len(check["rows"]), 6)
        for (name, now, mean, estimate, estimate_mean), (gap, estimate_gap) in zip(
                check["rows"], check["differences"]):
            with self.subTest(name=name):
                self.assertIn(name, section)
                # 平均は整数に丸めた記録なので、差とのずれは 1 まで
                self.assertLessEqual(abs(now - mean - gap), 1)
                self.assertLessEqual(abs(estimate - estimate_mean - estimate_gap), 1)
        self.assertIn("November 1 through December 22, 2026", section)
        self.assertIn("off by 7 to 61 hours", section)
        self.assertIn("as much as 163 hours, at Fresno", section)
        self.assertIn("241 against an average of 243", section)
        # 表を更新しても食い違わないよう、日付と冬の名前で書き、表や「今季」を指さない
        self.assertIn("In the same check, through December 22, 2026,", section)
        self.assertIn("whether winter 2026–27 was above or below", section)
        self.assertNotIn("table above", section)
        self.assertNotIn("this winter", section)
        self.assertIn(chillcast_pages.AIRPORT_ARCHIVE, section)

    def test_calculator_script_keeps_the_plain_store_link(self):
        script = (HERE / "chillcast-calculator.js").read_text(encoding="utf-8")
        self.assertIn(f'var STORE = "{chillcast_pages.STORE}";', script)
        self.assertNotIn("season-check-2612", script)

    def test_table_shows_every_us_place_with_the_snapshot_date(self):
        sites = [site for site in json.loads((HERE / "chillcast_sites.json").read_text(encoding="utf-8"))
                 if site["country"] == "United States"]
        self.assertEqual({site["slug"] for site in self.season["sites"]}, {site["slug"] for site in sites})
        table = self.page.split('id="places"', 1)[1].split("</section>", 1)[0]
        self.assertEqual(table.count("<tr>"), len(sites) + 1)
        date = dt.date.fromisoformat(self.season["through"])
        self.assertIn(f"Snapshot through {date:%B} {date.day}, {date.year}", table)
        for site in self.season["sites"]:
            with self.subTest(slug=site["slug"]):
                self.assertIn(f"<td>{site['hours']}</td><td>{site['average']}</td>", table)
                published = chillcast_pages.is_published(site)
                self.assertEqual(f'href="{chillcast_pages.site_path(site)}"' in table, published)

    def test_table_words_match_the_numbers(self):
        sites = [
            {"slug": "a", "country_slug": "united-states", "name": "Fewtown", "region": "Ohio", "hours": 100,
             "average": 130, "difference": -30, "winters_with_more": 8, "winters_with_less": 1},
            {"slug": "b", "country_slug": "united-states", "name": "Lesston", "region": "Ohio", "hours": 90,
             "average": 91, "difference": -1, "winters_with_more": 5, "winters_with_less": 4},
            {"slug": "c", "country_slug": "united-states", "name": "Moreville", "region": "Utah", "hours": 70,
             "average": 50, "difference": 20, "winters_with_more": 2, "winters_with_less": 7},
            {"slug": "d", "country_slug": "united-states", "name": "Sameburg", "region": "Utah", "hours": 60,
             "average": 60, "difference": 0, "winters_with_more": 3, "winters_with_less": 6},
        ]
        table = chillcast_pages._season_table({**self.season, "sites": sites})
        self.assertIn("2 places had fewer chill hours than their average and 1 had more.", " ".join(table.split()))
        rows = [re.sub(r"<[^>]+>", "|", row) for row in re.findall(r"<tr>(.*?)</tr>", table)[1:]]
        self.assertEqual([re.sub(r"\|+", "|", row).strip("|") for row in rows], [
            "Fewtown, Ohio|100|130|30 fewer|8 had more, 1 had less",
            "Lesston, Ohio|90|91|1 fewer|5 had more, 4 had less",
            "Moreville, Utah|70|50|20 more|2 had more, 7 had less",
            "Sameburg, Utah|60|60|same|3 had more, 6 had less",
        ])

    def test_variety_choices_carry_their_own_requirement(self):
        found = re.findall(r'<option data-hours="(\d+)">([^<]+) \((\d+) hours\)</option>', self.page)
        expected = sorted((v["name"], v["chillHoursRequirement"]) for v in chillcast_pages.load_varieties())
        self.assertEqual(sorted((html.unescape(name), int(hours)) for hours, name, _ in found), expected)
        self.assertTrue(all(hours == shown for hours, _, shown in found))

    def test_every_id_the_script_uses_is_on_the_page(self):
        script = (HERE / "chillcast-this-winter.js").read_text(encoding="utf-8")
        ids = set(re.findall(r'byId\("([^"]+)"\)', script))
        self.assertGreater(len(ids), 15)
        self.assertEqual([name for name in sorted(ids) if self.page.count(f' id="{name}"') != 1], [])

    def test_scripts_and_zip_files_are_deployed(self):
        spec = importlib.util.spec_from_file_location("build_deploy_now", HERE.parent / "scripts/build-deploy-now.py")
        deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(deploy)
        served = {f"/{target}": HERE.parent / source for source, target in deploy.FILES_TO_COPY.items()}
        scripts = re.findall(r'<script src="([^"]+)" defer>', self.page)
        self.assertEqual(scripts, ["/assets/chillcast-calculator.js", "/assets/chillcast-this-winter.js"])
        for path in [*scripts, *(f"/assets/chillcast-zip/{digit}.json" for digit in range(10)),
                     "/google7e8c3a77807ce395.html"]:
            with self.subTest(path=path):
                self.assertIn(path, served)
                self.assertEqual(served[path].name, path.rsplit("/", 1)[1])
                self.assertTrue(served[path].is_file())

    def test_snapshot_numbers_agree_with_each_other(self):
        for site in self.season["sites"]:
            past = site["past_hours"]
            with self.subTest(slug=site["slug"]):
                self.assertEqual(len(past), 10)
                self.assertEqual(site["average"], (2 * sum(past) + 10) // 20)
                self.assertEqual(site["difference"], site["hours"] - site["average"])
                self.assertEqual(site["winters_with_more"], sum(hours > site["hours"] for hours in past))
                self.assertEqual(site["winters_with_less"], sum(hours < site["hours"] for hours in past))

    def test_linked_from_the_index_and_us_place_pages_only(self):
        link = f'href="{chillcast_pages.SEASON_PATH}"'
        self.assertIn(link, self.html[chillcast_pages.CHILL_ROOT].split('id="calculator"', 1)[0])
        for country, slug in chillcast_pages.PUBLISHED_SITES:
            with self.subTest(slug=slug):
                html = self.html[f"{chillcast_pages.CHILL_ROOT}{country}/{slug}/"]
                self.assertEqual(html.count(link), 1 if country == "united-states" else 0)

    def test_does_not_start_the_ten_season_calculator(self):
        self.assertNotIn('id="chill-calculator"', self.page)
        self.assertNotIn("application/ld+json", self.page)

    def test_search_console_file_is_one_exact_line(self):
        name = "google7e8c3a77807ce395.html"
        self.assertEqual((HERE / name).read_text(encoding="utf-8"), f"google-site-verification: {name}\n")


class CalculatorPayloadTests(unittest.TestCase):
    """品種名に閉じタグを仕込み、エスケープが実際に効くことを確かめる。"""

    HOSTILE = 'ZZZ</script><img src=x onerror=alert(1)>'

    def _payload(self, name: str) -> str:
        sites = chillcast_pages.load_data()["sites"][:2]
        varieties = [{"name": name, "species": "Apple", "chillHoursRequirement": 500}]
        html = chillcast_pages._calculator(sites, varieties)
        tail = html.split('id="chill-varieties">', 1)[1]
        # 閉じタグが 1 つだけなら、その手前までが payload。
        self.assertEqual(tail.count("</script>"), 1, "閉じタグが増えています")
        return tail.split("</script>", 1)[0]

    def test_closing_tag_in_a_variety_name_is_neutralised(self):
        payload = self._payload(self.HOSTILE)
        self.assertNotIn("</", payload)
        self.assertIn("<\\/script>", payload)

    def test_escaped_payload_still_parses_as_json(self):
        payload = self._payload(self.HOSTILE)
        parsed = json.loads(payload)
        self.assertEqual(parsed[0]["name"], self.HOSTILE)

    def test_json_for_script_neutralises_closing_tags(self):
        escaped = chillcast_pages.json_for_script([{"name": self.HOSTILE}])
        self.assertNotIn("</", escaped)
        self.assertEqual(json.loads(escaped)[0]["name"], self.HOSTILE)

    def test_plain_json_dumps_would_emit_a_closing_tag(self):
        """エスケープが効いていることの対。素の json.dumps では閉じタグが出る。

        この対がないと、上のテストが空振りしていても気づけない。
        """
        raw = json.dumps([{"name": self.HOSTILE}], ensure_ascii=False)
        self.assertIn("</script>", raw)


class SlugifyTests(unittest.TestCase):
    def test_normalises_turkish_letters(self):
        self.assertEqual(chillcast_pages.slugify("Eğirdir"), "egirdir")
        self.assertEqual(chillcast_pages.slugify("İsparta"), "isparta")

    def test_strips_combining_marks(self):
        self.assertEqual(chillcast_pages.slugify("Logroño"), "logrono")
        self.assertEqual(chillcast_pages.slugify("León"), "leon")

    def test_checked_slug_rejects_unsafe_values(self):
        for bad in ("../etc", "a/b", "Fresno", "", 'a"b'):
            with self.subTest(bad=bad):
                with self.assertRaises(SystemExit):
                    chillcast_pages.checked_slug(bad)


class SeasonStoryTests(unittest.TestCase):
    def _site(self, values):
        seasons = [{"label": f"20{10 + i}–{11 + i}", "forty_five": v,
                    "utah": v / 2, "dynamic": v / 10}
                   for i, v in enumerate(values)]
        mean = sum(values) / len(values)
        return {
            "seasons": seasons,
            "stats": {"forty_five": {"mean": mean}, "dynamic": {"mean": mean / 10}},
        }

    def test_ordinal_holds_for_every_rank_in_a_ten_season_site(self):
        base = [1000, 1010, 1020, 1030, 1040, 1050, 1060, 1070, 1080, 1090]
        for rank in range(10):
            values = base[:9]
            values.append(base[rank] + 0.5)
            with self.subTest(rank=rank):
                text = chillcast_pages._season_story(self._site(values))
                self.assertIn("of the ten seasons recorded here", text)

    def test_zero_mean_does_not_divide_by_zero(self):
        text = chillcast_pages._season_story(self._site([0.0] * 10))
        self.assertIn("within a couple of percent", text)


class PromoLinkTests(unittest.TestCase):
    def test_promo_extra_link_points_at_a_generated_page(self):
        paths = {path for path, _, _ in chillcast_pages.build_pages()}
        html = render_promo_page("chillcast", "en")
        for href in re.findall(r'class="promo-text-link" href="([^"]+)"', html):
            if href.startswith("#"):
                continue
            with self.subTest(href=href):
                self.assertIn(href, paths)

    def test_extra_link_is_omitted_for_locales_without_one(self):
        for locale in PROMO_APPS["chillcast"]["locales"]:
            html = render_promo_page("chillcast", locale)
            expected = 2 if locale == "en" else 1
            with self.subTest(locale=locale):
                self.assertEqual(html.count('class="promo-text-link"'), expected)


if __name__ == "__main__":
    unittest.main()
