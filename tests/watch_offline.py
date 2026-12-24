"""
Offline checks for what to watch (shared/watch.py) with Kodi's library faked: a
certificate's age across rating systems; mixes from films and shows watched lately,
each pick with its strongest tie, a title on one "because" card only, the director
most watched lately, the gems; under an age, nothing above it or uncertified seeds
or is picked; tonight's shortlist repeats within a day, leaves out the last days'
picks (a show on the go stays), puts a show last watched of an evening first on a
night before work, and its pick ends in time.
Run from the helper root: python tests/watch_offline.py
"""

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

from resources.lib.shared import watch  # noqa: E402

NOW = datetime(2026, 12, 23, 19, 30)  # a Wednesday
TEXT = {
    "because": "Because you watched %s",
    "more_from": "More from %s",
    "gems": "Forgotten gems",
    "also_by": "Also by %s",
    "with": "With %s",
    "same_series": "Same series as %s",
    "like": "%s, like %s",
    "also_on": "Also on %s",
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
        "year": 2000 + n,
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
    {"tvshowid": n, "label": title, "genre": genres.split(), "studio": [network], "rating": 8.0,
     "mpaa": mpaa, "dateadded": ago(50), "lastplayed": played, "episode": 10, "watchedepisodes": seen}
    for n, (title, genres, network, mpaa, played, seen) in enumerate(
        [
            ("Severance", "Drama Mystery", "Apple TV+", "TV-MA", ago(0.9), 4),
            ("Slow Horses", "Drama Thriller", "Apple TV+", "TV-MA", "", 0),
            ("Silo", "Drama", "Apple TV+", "TV-14", "", 0),
            ("Dark", "Mystery Drama", "Netflix", "TV-MA", "", 0),
            ("Lost", "Mystery Drama", "ABC", "TV-14", "", 0),
            ("Bluey", "Family", "ABC", "TV-Y", ago(0.5), 3),  # watched at 07:30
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
        return {mix["label"]: mix for mix in watch.draw([], max_age, [])["mixes"]}

    def test_a_certificate_gives_its_youngest_age(self):
        for mpaa, age in {
            "UK:12A": 12, "Rated PG-13": 13, "Rated R for violence": 17, "FSK 16": 16,
            "TV-MA": 18, "US:R / UK:15": 17, "U": 0, "MA15+": 15, "": None, "Not Rated": None,
        }.items():  # fmt: skip
            self.assertEqual(watch.age(mpaa), age, mpaa)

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
        self.assertEqual(reasons["Slow Horses"], "Also on Apple TV+")
        self.assertEqual(reasons["Dark"], "Drama · Mystery, like Severance")
        self.assertNotIn("Bluey", reasons)  # begun

    def test_director_and_gems_cards(self):
        mixes = self.mixes()
        # Heat's and Alien's cards hold Mann's and Scott's films already.
        self.assertFalse([label for label in mixes if label.startswith("More from")])
        with mock.patch.object(watch, "CARDS", 1):
            scott = self.mixes()["More from Scott"]["picks"]
        self.assertEqual([title for _, title, _ in scott][0], "Scott 20")  # the newest
        self.assertNotIn("Forgotten gems", mixes)  # two gems: under MIX_LEAST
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
        tonight = watch.draw([], 8, [])["tonight"]
        self.assertTrue(tonight)
        self.assertLessEqual(
            {pick[2] for pick in tonight}, {"Paddington", "Paddington 2", "Wonka"}
        )

    def test_tonight_holds_for_the_day_and_moves_on_the_next(self):
        first = watch.kept([], None)["tonight"]
        Clock.at = NOW + timedelta(hours=7)  # 02:30, still the same evening
        self.assertEqual(watch.kept([], None)["tonight"], first)
        self.assertEqual(watch.draw([], None, [])["tonight"], first)  # even redrawn
        pick = next(entry for entry in first if entry[0] == "movie")
        watch.note_shown([], None, pick)
        Clock.at = NOW + timedelta(days=1)
        self.kept = {key: value for key, value in self.kept.items() if "shown" in key}
        second = watch.kept([], None)["tonight"]
        self.assertNotIn(pick[:2], [entry[:2] for entry in second])

    def test_a_show_on_the_go_leads_before_work_and_trails_at_the_weekend(self):
        wednesday = watch.draw([], None, [])["tonight"]
        self.assertEqual(
            wednesday[0][:4], ["tvshow", 1, "Severance", "Carry on with Severance"]
        )
        Clock.at = NOW + timedelta(days=2)  # Friday
        friday = watch.draw([], None, [])["tonight"]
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


if __name__ == "__main__":
    unittest.main()
