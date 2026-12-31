"""
Offline checks for what to watch (shared/watch.py) with Kodi's library faked: mixes
from films and shows watched lately, each pick with its strongest tie, a title on one
"because" card only, the gems; children's films kept apart from the rest;
under an age, nothing above it or unrated seeds or is picked;
tonight's shortlist repeats within a day, puts the last days' picks last (a show on the
go stays), puts a show last watched of an evening first on a night before work; its pick
ends in time and, once shown, holds until it's watched or the day turns; a small,
unwatched or fully watched library, an empty row kept until a scan; the rows built from
the day's picks (plugin/areas/widgets.py) without what was watched or removed since, a
card's path opening its own list through the real parser.
Run from the helper root: python tests/watch_offline.py
"""

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.plugin.areas import widgets  # noqa: E402
from resources.lib.shared import watch  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402

NOW = datetime(2026, 12, 23, 19, 30)  # a Wednesday
TEXT = {
    "because": "Because you watched %s",
    "gems": "Forgotten gems",
    "also_by": "Also by %s",
    "with": "With %s",
    "same_series": "Same series as %s",
    "like": "%s, like %s",
    "since": "Yours since %s, never watched",
    "new": "New this week",
    "carry_on": "Carry on with %s",
}


def ago(days: float) -> str:
    """One of Kodi's dates, days before NOW."""
    return f"{NOW - timedelta(days=days):%Y-%m-%d %H:%M:%S}"


def film(n, title, genres, director, leads, **more) -> dict:
    return {
        "movieid": n,
        "label": title,
        "genre": genres.split(),
        "director": [director],
        "cast": [{"name": name, "order": i} for i, name in enumerate(leads.split(","))],
        "runtime": 100 * 60,
        "rating": 6.5,
        "mpaa": "UK:15",
        "set": "",
        "dateadded": ago(100),
        "lastplayed": "",
        "playcount": 0,
        "resume": {"position": 0},
    } | more


# fmt: off
FILMS = [
    film(1, "Heat", "Crime Thriller", "Mann", "Pacino,De Niro", lastplayed=ago(2), playcount=1),
    film(2, "Collateral", "Crime Thriller", "Mann", "Cruise,Foxx"),
    film(3, "The Insider", "Drama", "Mann", "Pacino,Crowe"),
    film(4, "Ali", "Drama", "Mann", "Smith,Foxx"),
    film(5, "Serpico", "Crime Drama", "Lumet", "Pacino,Randolph"),
    film(6, "Ronin", "Crime Thriller Action", "Frankenheimer", "De Niro,Reno"),
    film(7, "Thief", "Crime Thriller", "Mann", "Caan,Weld", rating=7.4, dateadded=ago(900)),
    film(8, "Paddington", "Family Comedy", "King", "Whishaw,Bonneville", mpaa="UK:PG"),
    film(9, "Paddington 2", "Family Comedy", "King", "Whishaw,Grant", mpaa="PG", set="Paddington"),
    film(10, "Wonka", "Family Fantasy", "King", "Chalamet,Grant", mpaa="Rated PG", dateadded=ago(3)),
    film(11, "Alien", "Horror", "Scott", "Weaver,Skerritt", lastplayed=ago(20), playcount=1),
    film(12, "The Thing", "Horror", "Carpenter", "Russell,Brimley", rating=8.2, dateadded=ago(800)),
    film(13, "Paddington in Peru", "Family Comedy", "Wilson", "Whishaw,Bonneville", mpaa="", set="Paddington"),
    film(14, "Half Seen", "Crime Thriller", "Mann", "Pacino,Foxx", resume={"position": 600}),
    film(15, "Moana", "Family Animation", "Clements", "Cravalho,Johnson", mpaa="U", lastplayed=ago(5), playcount=1, set="Paddington"),
    film(16, "Manhunter", "Crime Thriller", "Mann", "Petersen,Cox", runtime=170 * 60, rating=9.9),
    *(film(n, f"Scott {n}", "Epic", "Scott", "Crowe,Phoenix") for n in (17, 18, 19, 20)),
]
# fmt: on
SHOWS = [
    {"tvshowid": n, "label": title, "genre": genres.split(), "rating": 8.0,
     "mpaa": mpaa, "dateadded": ago(50), "lastplayed": played, "episode": 10, "watchedepisodes": seen}
    for n, (title, genres, mpaa, played, seen) in enumerate(
        [
            ("Severance", "Drama Mystery", "TV-MA", ago(0.9), 4),
            ("Slow Horses", "Drama Thriller", "TV-MA", "", 0),
            ("Silo", "Drama", "TV-14", "", 0),
            ("Dark", "Mystery Drama", "TV-MA", "", 0),
            ("Lost", "Mystery Drama", "TV-14", "", 0),
            ("Bluey", "Family", "TV-Y", ago(0.5), 3),  # watched at 07:30
        ],
        1,
    )
]  # fmt: skip


def library(
    method, kind, filters, sort, parent, properties=None, **kwargs
) -> list[dict]:
    """fetch_raw over FILMS and SHOWS for the three rules watch sends."""
    rows = FILMS if kind == "movie" else SHOWS
    for rule in filters:
        field, wanted = rule["field"], set(rule["value"])
        names = {
            "title": lambda row: [row["label"]],
            "director": lambda row: row["director"],
            "actor": lambda row: [actor["name"] for actor in row["cast"]],
        }[field]
        rows = [row for row in rows if wanted.intersection(names(row))]
    keep = {"label", f"{kind}id", *properties}
    return [{key: value for key, value in row.items() if key in keep} for row in rows]


class Clock(datetime):
    """datetime with now() fixed at Clock.at."""

    at = NOW

    @classmethod
    def now(cls, tz=None):
        return cls.at


class Watch(unittest.TestCase):
    def setUp(self):
        Clock.at, self.kept = NOW, {}
        store = mock.Mock(
            get=lambda key: self.kept.get(key),
            put=lambda key, payload, ttl: self.kept.__setitem__(key, (payload, True)),
        )
        for target, value in (
            ("fetch_raw", library),
            ("datetime", Clock),
            ("ApiCacheHandler", lambda: store),
            ("words", lambda name, *values: TEXT[name] % values),
        ):
            patch = mock.patch.object(watch, target, value)
            patch.start()
            self.addCleanup(patch.stop)

    def mixes(self, max_age=None) -> dict[str, dict]:
        return {mix["label"]: mix for mix in watch.draw([], max_age, "", [])["mixes"]}

    def test_because_names_each_picks_strongest_tie(self):
        heat = self.mixes()["Because you watched Heat"]
        reasons = {title: reason for _, title, reason in heat["picks"]}
        self.assertEqual(heat["picks"][0][1], "Manhunter")  # director, genres, rating
        self.assertEqual(reasons["Collateral"], "Also by Mann")
        self.assertEqual(reasons["Serpico"], "With Pacino")
        self.assertEqual(reasons["Ronin"], "With De Niro")
        self.assertNotIn("Heat", reasons)  # watched
        self.assertNotIn("Half Seen", reasons)  # begun: Continue watching's
        self.assertNotIn("Paddington", reasons)  # nothing shared

    def test_a_show_seeds_its_own_card(self):
        mixes = self.mixes()
        self.assertNotIn("Because you watched Bluey", mixes)  # nothing like it unseen
        severance = mixes["Because you watched Severance"]
        self.assertEqual(severance["kind"], "tvshow")
        reasons = {title: reason for _, title, reason in severance["picks"]}
        self.assertEqual(reasons["Slow Horses"], "Drama, like Severance")
        self.assertEqual(reasons["Dark"], "Drama · Mystery, like Severance")
        self.assertNotIn("Bluey", reasons)  # begun

    def test_the_gems_card(self):
        self.assertNotIn("Forgotten gems", self.mixes())  # two gems: under MIX_LEAST
        with mock.patch.object(watch, "MIX_LEAST", 2):
            gems = self.mixes()["Forgotten gems"]["picks"]
        year = f"{NOW - timedelta(days=800):%Y}"
        self.assertEqual(
            gems[0][1:], ["The Thing", f"Yours since {year}, never watched"]
        )

    def test_under_an_age_nothing_above_it_seeds_or_is_picked(self):
        with mock.patch.object(watch, "MIX_LEAST", 1):
            mixes = self.mixes(max_age=8)
        self.assertEqual([*mixes], ["Because you watched Moana"])  # not Heat, not Alien
        titles = [title for _, title, _ in mixes["Because you watched Moana"]["picks"]]
        # Paddington in Peru has no certificate, so it stays out.
        self.assertEqual(sorted(titles), ["Paddington", "Paddington 2", "Wonka"])
        tonight = watch.draw([], 8, "", [])["tonight"]
        self.assertTrue(tonight)
        self.assertLessEqual(
            {pick[2] for pick in tonight}, {"Paddington", "Paddington 2", "Wonka"}
        )

    def test_tonight_holds_for_the_day_and_moves_on_the_next(self):
        first = watch.kept([], None, "")["tonight"]
        Clock.at = NOW + timedelta(hours=7)  # 02:30, still the same evening
        self.assertEqual(watch.kept([], None, "")["tonight"], first)
        self.assertEqual(watch.draw([], None, "", [])["tonight"], first)  # even redrawn
        pick = next(entry for entry in first if entry[0] == "movie")
        watch.note_shown([], None, "", pick)
        Clock.at = NOW + timedelta(days=1)
        self.kept = {key: value for key, value in self.kept.items() if "shown" in key}
        second = watch.kept([], None, "")["tonight"]
        films = [entry[:2] for entry in second if entry[0] == "movie"]
        self.assertNotEqual(films[0], pick[:2])
        Clock.at = NOW + timedelta(days=9)  # a week on, it may lead again
        self.assertEqual(
            watch.lately(watch.ApiCacheHandler(), watch.scope([], None, "")), []
        )

    def test_the_last_pick_shown_today_holds(self):
        picks = [["movie", 16, "Manhunter", "", 170], ["movie", 2, "Collateral", "", 100]]  # fmt: skip
        self.assertIsNone(watch.showing([], None, "", picks))
        for pick in (*picks, picks[0]):
            watch.note_shown([], None, "", pick)
            self.assertEqual(watch.showing([], None, "", picks), pick)
        Clock.at = NOW + timedelta(hours=8)  # 03:30, the same evening
        self.assertEqual(watch.showing([], None, "", picks), picks[0])
        self.assertIsNone(watch.showing([], 8, "", picks))  # another age's row
        self.assertIsNone(watch.showing([], None, "", picks[1:]))  # no longer listed
        Clock.at = NOW + timedelta(hours=9)
        self.assertIsNone(watch.showing([], None, "", picks))

    def test_the_day_turns_at_four_even_in_its_first_second(self):
        watch.kept([], None, "")
        key = watch.scope([], None, "")
        for at, day in (
            (datetime(2026, 12, 24, 3, 59, 59), "2026-12-23"),
            (datetime(2026, 12, 24, 4), "2026-12-24"),
        ):
            Clock.at = at
            watch.kept([], None, "")
            self.assertEqual(self.kept[key][0]["day"], day)

    def test_childrens_films_stay_with_childrens_films(self):
        kids = {"Paddington", "Paddington 2", "Wonka", "Paddington in Peru"}
        for label, mix in self.mixes().items():
            titles = {title for _, title, _ in mix["picks"]}
            if mix["kind"] == "movie":
                self.assertTrue(titles <= kids or not titles & kids, label)
        grown = [film for film in FILMS if film["label"] != "Moana"]
        with mock.patch(f"{__name__}.FILMS", grown):
            tonight = watch.draw([], None, "", [])["tonight"]
        # Wonka is new this week, but no family film was watched.
        self.assertFalse(kids & {pick[2] for pick in tonight})

    def test_nothing_watched_yet(self):
        fresh = [film | {"playcount": 0, "lastplayed": ""} for film in FILMS]
        with (
            mock.patch(f"{__name__}.FILMS", fresh),
            mock.patch(f"{__name__}.SHOWS", []),
        ):
            picks = watch.draw([], None, "", [])
        self.assertEqual(picks["mixes"], [])
        reasons = [pick[3] for pick in picks["tonight"]]
        self.assertEqual(len(reasons), watch.SHORTLIST)
        self.assertTrue(reasons[0])
        self.assertEqual(reasons[-1], "")  # good films with no reason come after

    def test_a_tiny_library_keeps_its_pick(self):
        tiny = [FILMS[2]]
        with mock.patch(f"{__name__}.FILMS", tiny), mock.patch(f"{__name__}.SHOWS", []):
            picks = watch.draw([], None, "", [["movie", 3]])  # shown yesterday
        self.assertEqual([pick[2] for pick in picks["tonight"]], ["The Insider"])
        self.assertEqual(picks["mixes"], [])

    def test_nothing_to_show_is_kept_until_a_scan(self):
        scans, unrated = ["1"], [film | {"mpaa": ""} for film in FILMS]
        with (
            mock.patch(f"{__name__}.SHOWS", []),
            mock.patch.object(watch, "infolabel", lambda label: scans[-1]),
            mock.patch.object(watch, "draw", wraps=watch.draw) as draw,
        ):
            with mock.patch(f"{__name__}.FILMS", []):
                self.assertEqual(watch.kept([], 8, "")["tonight"], [])
            self.assertEqual(self.kept, {})  # an empty library's isn't
            with mock.patch(f"{__name__}.FILMS", unrated):
                for _ in range(3):
                    self.assertEqual(watch.kept([], 8, "")["tonight"], [])
            self.assertEqual(draw.call_count, 2)
            self.assertEqual(watch.kept([], 8, "")["tonight"], [])
            scans.append("2")
            self.assertTrue(watch.kept([], 8, "")["tonight"])

    def test_a_scan_fills_an_empty_row_and_leaves_the_other(self):
        scans, full = ["1"], watch.draw([], None, "", [])
        new = {"mixes": ["new"], "tonight": ["new"], "titles": 1}
        with mock.patch.object(watch, "infolabel", lambda label: scans[-1]):
            for empty, other in (("tonight", "mixes"), ("mixes", "tonight")):
                self.kept.clear()
                with mock.patch.object(watch, "draw", lambda *_: full | {empty: []}):
                    watch.kept([], None, "")
                with mock.patch.object(watch, "draw", return_value=new) as draw:
                    self.assertEqual(watch.kept([], None, "")[empty], [])  # no scan yet
                    for scan in ("2", "3"):  # both full after the first
                        scans.append(scan)
                        picks = watch.kept([], None, "")
                        self.assertEqual(picks[empty], ["new"])
                        self.assertEqual(picks[other], full[other])
                    draw.assert_called_once()

    def test_a_show_on_the_go_leads_before_work_and_trails_at_the_weekend(self):
        wednesday = watch.draw([], None, "", [])["tonight"]
        self.assertEqual(
            wednesday[0][:4], ["tvshow", 1, "Severance", "Carry on with Severance"]
        )
        Clock.at = NOW + timedelta(days=2)  # Friday
        friday = watch.draw([], None, "", [])["tonight"]
        self.assertEqual(friday[-1][:3], ["tvshow", 1, "Severance"])
        self.assertEqual(friday[0][0], "movie")

    def test_tonights_pick_ends_in_time(self):
        long, short, episode = ["movie", 16, "Manhunter", "", 170], ["movie", 2, "Collateral", "", 100], ["tvshow", 1, "Severance", "", 0]  # fmt: skip
        picks = [long, short, episode]
        at = lambda day, hour, minute=0: datetime(2026, 12, day, hour, minute)
        self.assertEqual(watch.fitting(picks, at(23, 10)), long)  # morning: from 20:00
        self.assertEqual(watch.fitting(picks, at(23, 21, 30)), short)  # Wednesday night
        self.assertEqual(
            watch.fitting(picks, at(25, 21, 30)), long
        )  # Friday: an hour more
        self.assertEqual(watch.fitting(picks, at(24, 0, 15)), episode)  # past midnight
        self.assertEqual(
            watch.fitting([long, short], at(24, 0, 15)), short
        )  # the shortest
        self.assertIsNone(watch.fitting([], NOW))

    def test_a_rating_of_two_countries_goes_by_the_system_asked_for(self):
        films = [row | {"mpaa": "UK:15 / US:R"} for row in FILMS]
        with mock.patch.dict(globals(), FILMS=films):
            for system, picked in (("BBFC", True), ("MPAA", False), ("", False)):
                with self.subTest(system=system):
                    tonight = watch.draw([], 16, system, [])["tonight"]
                    self.assertEqual(any(p[0] == "movie" for p in tonight), picked)


class Rows(unittest.TestCase):
    """The rows over a day's picks: what the library lost or saw since is left out."""

    PICKS = {
        "day": "2026-12-23",
        "tonight": [
            ["movie", 1, "Watched", "a", 100],
            ["movie", 2, "Removed", "b", 100],
            ["movie", 3, "Left", "c", 100],
        ],
        "mixes": [
            {"key": "k", "label": "Mix", "kind": "movie", "picks": [[1, "Watched", "a"], [2, "Removed", "b"], [3, "Left", "c"], [4, "Too", "d"]]},
            {"key": "gone", "label": "Gone", "kind": "movie", "picks": [[1, "Watched", "a"]]},
        ],
    }  # fmt: skip
    LIBRARY = [
        {"movieid": 4, "label": "Too", "playcount": 0, "art": {"poster": "p4"}},
        {"movieid": 3, "label": "Left", "playcount": 0, "art": {"poster": "p3", "fanart": "f3"}},
        {"movieid": 1, "label": "Watched", "playcount": 1, "art": {}},
        {"movieid": 9, "label": "Left", "playcount": 0, "art": {}},  # a namesake
    ]  # fmt: skip

    def setUp(self):
        self.noted, self.cards, self.shown = [], [], None
        for target, name, value in (
            (watch, "kept", lambda *scope: json.loads(json.dumps(self.PICKS))),
            (watch, "showing", lambda *args: self.shown),
            (watch, "note_shown", lambda *args: self.noted.append(args[-1][:2])),
            (widgets, "fetch_raw", lambda *args, **kwargs: self.LIBRARY),
            (widgets, "set_plugincontent", mock.Mock()),
            (widgets, "build_items", lambda rows, *_, **__: [(row["label"], mock.Mock(), False) for row in rows]),
            (widgets, "ListItem", self.card),
            (widgets, "ADDON", mock.Mock(getLocalizedString=lambda n: {32840: "%s and %s."}.get(n, "%s"))),
            (widgets, "getLocalizedString", {342: "Movies"}.get),
        ):  # fmt: skip
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.handler = widgets.WidgetHandlers()
        self.handler.params = {"max_age": "off", "key": "k"}
        self.handler.filter_folders, self.handler.limit = [], None

    def card(self, label, **kwargs):
        self.cards.append(mock.Mock(label=label))
        return self.cards[-1]

    def test_tonight_moves_past_watched_and_removed(self):
        self.assertEqual([path for path, *_ in self.handler.tonight()], ["Left"])
        self.assertEqual(self.noted, [["movie", 3]])

    def test_tonight_keeps_the_pick_shown_until_it_is_watched(self):
        late = ["movie", 4, "Too", "d", 240]  # past bedtime, shown since the afternoon
        picks = self.PICKS | {"tonight": [*self.PICKS["tonight"], late]}
        with mock.patch.object(watch, "kept", lambda *scope: json.loads(json.dumps(picks))):  # fmt: skip
            self.assertEqual([path for path, *_ in self.handler.tonight()], ["Left"])
            self.shown = late
            self.assertEqual([path for path, *_ in self.handler.tonight()], ["Too"])
            self.shown = ["movie", 1, "Watched", "a", 100]
            self.assertEqual([path for path, *_ in self.handler.tonight()], ["Left"])

    def test_a_mix_lists_what_is_left_in_its_order(self):
        self.assertEqual(
            [path for path, *_ in self.handler.watch_mix()], ["Left", "Too"]
        )
        self.handler.params["key"] = "yesterday's"
        self.assertIsNone(self.handler.watch_mix())

    def test_a_card_opens_its_own_list(self):
        name, folders = "director_Joel Coen & Zoë 50%+", "/Kids films/;/A+B/"
        picks = self.PICKS | {"mixes": [self.PICKS["mixes"][0] | {"key": name}]}
        self.handler.params = {"folders": folders, "folders_mode": "hide"}
        with mock.patch.object(watch, "kept", lambda *scope: picks):
            path = self.handler.watch_mixes()[0][0]
            query = path.partition("?")[2]
            self.handler.params = parse_plugin_argv([path, "1", f"?{query}"])
            self.assertEqual(len(self.handler.watch_mix()), 2)
        self.assertEqual(
            self.handler.params,
            {
                "info": "watch_mix",
                "key": name,
                "day": "2026-12-23",
                "folders": folders,
                "folders_mode": "hide",
            },
        )

    def test_a_card_counts_and_draws_what_is_left(self):
        rows = self.handler.watch_mixes()
        self.assertEqual(len(rows), 1)  # the other card has nothing left
        self.assertIn("info=watch_mix&key=k", rows[0][0])
        card = self.cards[0]
        card.setProperty.assert_called_once_with("reason", "2 Movies")
        art = card.setArt.call_args[0][0]
        self.assertEqual(
            (art["poster"], art["square"], art["square1"]), ("p3", "f3", "p4")
        )
        plot = card.getVideoInfoTag.return_value.setPlot
        plot.assert_called_once_with("Left and Too.")


if __name__ == "__main__":
    unittest.main()
