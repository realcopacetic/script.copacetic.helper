"""
Offline checks for mixes (shared/mix.py) and the endless queue (service/player.py)
with Kodi's library faked: a random draw leaves the song id order Kodi lists it in;
a mix grown from seed songs leaves out what it's told, leans on the artists they
count for (their own albums), plays its familiar seeds first and keeps to keep;
daily mixes: genre buckets by songs played, kept until midnight and replayed as kept,
redrawn once a lead's similar artists answer otherwise; the cards name the list's
artists in play order; a card's click plays its bucket, a genre node's its genre;
a card's Save keeps the same list as a playlist, never over another;
a song's mix plays from cached similar artists, then looks them up online;
a recent mix seeds from dated plays only and says so when there are none;
the queue grows below ten songs left, only from the queue, kept to a mix's genres.
Run from the helper root: python tests/mix_offline.py
"""

import random
import sys
from collections import Counter, deque
from datetime import date, datetime, timedelta
from operator import itemgetter
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(
    Player=object,
    InfoTagVideo=None,
    Monitor=None,
    getLocalizedString=None,
    VideoStreamDetail=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    getCacheThumbName=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0  # handlers imports it
sys.path.insert(0, str(HELPER))

from resources.lib.library import music  # noqa: E402
from resources.lib.script import actions  # noqa: E402
from resources.lib.service import player  # noqa: E402
from resources.lib.shared import mix  # noqa: E402

DAILY_MIX = "plugin://script.copacetic.helper/?info=daily_mix&id="
SONGS = [
    {
        "songid": n,
        "file": f"/m/{n}.flac",
        "artist": [a],
        "albumartist": [a],
        "genre": [g],
    }
    for n, (a, g) in enumerate(
        [("Kyuss", "Stoner")] * 8
        + [("Sleep", "Stoner")] * 30
        + [("Low", "Slowcore")] * 5
    )
]
# Song 43: Kyuss guesting on Low's album
SONGS += [
    {
        "songid": 43,
        "file": "/m/43.flac",
        "artist": ["Low", "Kyuss"],
        "albumartist": ["Low"],
        "genre": ["Slowcore"],
    }
]
# Songs 44-63: Stoner's other artists, four songs each
OTHERS = ["Om", "Yob", "Fu Manchu", "Weedeater", "Monster Magnet"]
SONGS += [
    {
        "songid": 44 + n,
        "file": f"/m/{44 + n}.flac",
        "artist": [OTHERS[n // 4]],
        "albumartist": [OTHERS[n // 4]],
        "genre": ["Stoner"],
    }
    for n in range(20)
]


def ago(days: float) -> str:
    """A lastplayed as Kodi gives it, days ago."""
    return f"{datetime.now() - timedelta(days=days):%Y-%m-%d %H:%M:%S}"


# Kyuss's songs 0-3 heard yesterday, Sleep's 8 a week ago; the rest never played
for song in SONGS:
    song["lastplayed"] = ""
for n, days in {0: 1, 1: 1, 2: 1, 3: 1, 8: 7}.items():
    SONGS[n]["lastplayed"] = ago(days)


def library(method: str, query_filter: dict, limit: int | None = None, **kwargs):
    """
    AudioLibrary.GetSongs over SONGS for the rules a mix sends, as Omega answers a
    random sort: a random draw of limit, listed in song id order.
    """

    def keep(song: dict, rule: dict) -> bool:
        if "and" in rule:
            return all(keep(song, r) for r in rule["and"])
        if rule["field"] == "lastplayed":  # as Omega: after the date, or NULL for not
            since = f"{date.today() - timedelta(days=int(rule['value']))}"
            within = song["lastplayed"] > since
            return within if rule["operator"] == "inthelast" else not within
        values = rule["value"] if isinstance(rule["value"], list) else [rule["value"]]
        hit = bool(set(song[rule["field"]]) & set(values))
        return hit if rule["operator"] == "is" else not hit

    songs = [s for s in SONGS if keep(s, query_filter)]
    drawn = random.sample(songs, min(limit or len(songs), len(songs)))
    return {"result": {"songs": sorted(drawn, key=itemgetter("songid"))}}


def artists(songs: list[dict]) -> Counter:
    return Counter(s["artist"][0] for s in songs)


class Mix(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(mix, "json_call", library)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_random_draw_leaves_id_order(self):
        # the fake answers in song id order, as Kodi does once artist is asked for
        mix.random.seed(1)
        drawn = [s["songid"] for s in mix.random_songs({"and": []})]
        self.assertEqual(sorted(drawn), [s["songid"] for s in SONGS])
        self.assertNotEqual(drawn, sorted(drawn))

    def assertFill(self, by: Counter, count: int) -> None:
        """count songs of Stoner's fill, FILL_CAP at most by any one artist."""
        self.assertEqual(sum(by[a] for a in ["Sleep", *OTHERS]), count)
        self.assertLessEqual(max(by[a] for a in ["Sleep", *OTHERS]), mix.FILL_CAP)

    def test_leaves_out_and_leans(self):
        songs = mix.mix_songs([SONGS[2]], 10, exclude={0, 1, 8})
        self.assertEqual(len(songs), 10)
        self.assertFalse({0, 1, 8} & {s["songid"] for s in songs})
        by = artists(songs)
        self.assertEqual(by["Kyuss"], 2)  # 25 %, then Stoner
        self.assertFill(by, 8)

    def test_similar_then_genres(self):
        by = artists(mix.mix_songs([SONGS[2]], 10, similar=["Low"]))
        self.assertEqual((by["Kyuss"], by["Low"]), (2, 6))
        self.assertFill(by, 2)

    def test_a_seed_artist_similar_too_gets_one_share(self):
        seeds = [SONGS[2], SONGS[9]]  # Kyuss and Sleep
        by = artists(mix.mix_songs(seeds, 20, share=0.2, similar=["Sleep"]))
        # two each of the four by the seeds' artists, then the fill; Sleep isn't
        # drawn again as a similar artist (that was 2 + 6)
        self.assertLessEqual(by["Sleep"], 3)
        self.assertEqual(sum(by.values()), 20)

    def test_similar_capped(self):
        by = artists(mix.mix_songs([SONGS[2]], 20, similar=["Sleep"]))
        self.assertEqual((by["Kyuss"], by["Sleep"]), (5, mix.SIMILAR_CAP))
        self.assertEqual(sum(by[a] for a in OTHERS), 9)

    def test_caps_short_topped_up_by_the_artists_then_the_fill(self):
        by = artists(mix.mix_songs([SONGS[2]], 40, similar=["Sleep"]))
        # Kyuss's 8 (of 10 wanted), Sleep 6, the others 3 each; then the fill's
        # uncapped: the others' fourth songs. All the library has for it, short of 40
        self.assertEqual(by, {"Kyuss": 8, "Sleep": 6} | dict.fromkeys(OTHERS, 4))

    def test_the_artist_with_most_spaced_exactly(self):
        songs = [{"songid": n, "artist": [a]} for n, a in enumerate("AAAAAABBBCCC")]
        for _ in range(50):
            order = [s["artist"][0] for s in mix.shuffled(songs)]
            self.assertNotIn(("A", "A"), set(zip(order, order[1:])))
            self.assertEqual(Counter(order), {"A": 6, "B": 3, "C": 3})

    def test_by_an_artist_means_their_own_albums(self):
        songs = mix.mix_songs([SONGS[2]], 20, similar=["Sleep"])
        self.assertNotIn(43, {s["songid"] for s in songs})  # Kyuss guests on Low's
        guest = SONGS[43]
        self.assertEqual(mix.credits(guest), ["Low"])

    def test_songs_just_heard_drawn_last(self):
        calls = mock.Mock(side_effect=library)
        with mock.patch.object(mix, "json_call", calls):
            songs = mix.mix_songs([SONGS[7]], 3, {7}, share=1)
        # Kyuss's 4-6, not 0-3 heard yesterday; the heard query never ran
        self.assertEqual({s["songid"] for s in songs}, {4, 5, 6})
        self.assertEqual(calls.call_count, 1)
        with mock.patch.object(mix, "json_call", calls):
            songs = mix.mix_songs([SONGS[7]], 7, {7}, share=1)
        # short: then the heard ones
        self.assertEqual({s["songid"] for s in songs}, set(range(7)))
        self.assertEqual(calls.call_count, 3)

    def test_heard_a_week_ago_draws_as_unheard(self):
        songs = mix.mix_songs(
            [], 30, keep={"field": "artist", "operator": "is", "value": "Sleep"}
        )
        self.assertIn(8, {s["songid"] for s in songs})

    def test_keep_holds_every_song_to_it(self):
        keep = mix.genre_rule(["Stoner"])
        songs = mix.mix_songs(
            [SONGS[2]], 10, share=0.2, similar=["Low", "Sleep"], keep=keep
        )
        by = artists(songs)  # Low's songs are all Slowcore: none
        self.assertEqual((by["Kyuss"], by["Sleep"], by["Low"]), (2, 6, 0))
        self.assertEqual({g for s in songs for g in s["genre"]}, {"Stoner"})

    def test_familiar_seeds_taken_first(self):
        seeds = [SONGS[7], SONGS[0], SONGS[4], SONGS[5]]
        songs = mix.mix_songs(seeds, 10, share=0.3, familiar=3)
        self.assertEqual({7, 0, 4} & {s["songid"] for s in songs}, {7, 0, 4})
        self.assertEqual(artists(songs)["Kyuss"], 3)

    def test_a_fair_share_each(self):
        seeds = [SONGS[8], SONGS[9], SONGS[10], SONGS[7]]  # Sleep thrice, Kyuss once
        songs = mix.mix_songs(seeds, 6, share=1, familiar=3)
        # three each: Sleep's three seeds, then Kyuss's, though Sleep has 27 more
        self.assertLessEqual({8, 9, 10}, {s["songid"] for s in songs})
        self.assertEqual(artists(songs), {"Kyuss": 3, "Sleep": 3})

    def test_artists_alone_without_others_in_genre(self):
        songs = mix.mix_songs([SONGS[38]], 10)
        self.assertEqual(artists(songs), {"Low": 6})

    def test_keep_alone(self):  # a year's mix, or a genre with nothing played
        songs = mix.mix_songs([], 10, keep=mix.genre_rule(["Slowcore"]))
        self.assertEqual({s["songid"] for s in songs}, {38, 39, 40, 41, 42, 43})

    def test_a_seed_with_no_genre_takes_its_artists(self):
        seed = SONGS[2] | {"genre": []}
        by = artists(mix.mix_songs([seed], 10))
        self.assertEqual(by["Kyuss"], 2)
        self.assertFill(by, 8)  # Stoner, from Kyuss's albums


def played(*rows: tuple) -> list[dict]:
    """Played songs: (songid, artist, genres "A/B"[, days ago, 2 by default])."""
    return [
        {
            "songid": n,
            "file": f"/p/{n}.flac",
            "artist": [a],
            "albumartist": [a],
            "genre": g.split("/"),
            "lastplayed": ago(days[0] if days else 2),
        }
        for n, a, g, *days in rows
    ]


PLAYED = played(
    (1, "Kyuss", "Stoner/Desert"),
    (2, "Kyuss", "Stoner/Desert"),
    (3, "Sleep", "Stoner/Desert"),
    (4, "Fu Manchu", "Stoner/Desert"),
    (5, "Fu Manchu", "Stoner"),
    (6, "Low", "Slowcore"),
    (7, "Codeine", "Slowcore"),
    (8, "Duster", "Slowcore", 0),  # the last played: its card leads
    (9, "Mogwai", "Post-rock"),  # two artists only: no mix
    (10, "Slint", "Post-rock"),
    (11, "Mogwai", "Post-rock"),
    (12, "Slint", "Post-rock"),
    (13, "Mogwai", "Post-rock"),
    (14, "Earth", "Drone"),  # one song seeds Stoner too: most of it is its own
    (15, "Earth", "Drone"),
    (16, "Sleep", "Drone/Stoner"),
    (17, "Low", "Drone"),
)
GENRES = ["Stoner", "Desert", "Slowcore", "Post-rock", "Drone"]  # the library's


class Daily(unittest.TestCase):
    def setUp(self):
        self.cache = {}
        store = mock.Mock()
        store.get.side_effect = lambda key: self.cache.get(key)
        store.put.side_effect = lambda key, payload, ttl: self.cache.update(
            {key: (payload, ttl > 0)}
        )

        def expire_held(key, payload):  # as the table: only while it holds payload
            held = self.cache.get(key, (None,))[0] == payload
            if held:
                self.cache[key] = (payload, False)
            return held

        store.expire_held.side_effect = expire_held
        self.store = store
        self.like = ["Om", "Yob"]
        self.similar = mock.Mock(
            side_effect=lambda names, parent, owned=None: self.like
        )
        self.draws = mock.Mock(
            side_effect=lambda *a, **k: [{"songid": len(self.cache)}]
        )
        patches = (
            mock.patch.object(mix, "ApiCacheHandler", lambda: store),
            mock.patch.object(mix, "mix_songs", self.draws),
            mock.patch.object(mix, "played_songs", lambda genres: PLAYED),
            mock.patch.object(mix, "genre_ids", lambda: dict.fromkeys(GENRES, 1)),
            mock.patch.object(music, "similar_to", self.similar),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def test_cards_by_weight_the_last_played_first(self):
        cards = [key for key, _ in mix.leading_cards(PLAYED)]
        # Slowcore and Post-rock share a bucket: one card of five artists; Desert's
        # songs all seed Stoner (no bucket: a card of its own), so it is passed over
        self.assertEqual(cards, ["PostRock", "Stoner", "Ambient"])

    def test_the_newest_listening_leads(self):  # N88: a month of hip hop, then this
        rap = [(n, f"MC{n % 4}", "Hip Hop", 25) for n in range(20)]
        rap += [
            (20, "MC0", "Hip Hop/Classical", 25),
            (21, "MC1", "Hip Hop/Classical", 25),
        ]
        bach = [(30 + n, f"Composer{n % 3}", "Classical", 0) for n in range(6)]
        cards = [key for key, _ in mix.leading_cards(played(*rap, *bach))]
        self.assertEqual(cards, ["Classical", "HipHop"])  # its rappers don't block it

    def test_by_weight_the_newest_likeliest_first(self):
        mix.random.seed(2)
        songs = played((1, "Low", "Slowcore", 4), (2, "Low", "Slowcore", 32))
        firsts = Counter(mix.by_weight(songs)[0]["songid"] for _ in range(2000))
        self.assertAlmostEqual(firsts[1] / 2000, 1 / (1 + 0.5**4), delta=0.02)

    def test_by_weight_the_just_heard_last(self):
        songs = played(
            (1, "Low", "Slowcore", 0),
            (2, "Low", "Slowcore", 2.9),
            (3, "Low", "Slowcore", 4),  # past the window: before the heard
            (4, "Low", "Slowcore", 20),
        )
        for _ in range(50):
            order = [s["songid"] for s in mix.by_weight(songs)]
            self.assertEqual({*order[:2]}, {3, 4})

    def test_a_genre_mix_keeps_to_it_and_leans_on_its_leads(self):
        seeds = dict(mix.leading_cards(PLAYED))["Stoner"]
        drawn = mix.genre_mix(["Stoner"], seeds)
        self.similar.assert_called_with(["Kyuss", "Sleep", "Fu Manchu"], "mix", None)
        kwargs = self.draws.call_args.kwargs
        self.assertEqual(kwargs["keep"], mix.genre_rule(["Stoner"]))
        self.assertEqual(kwargs["similar"], ["Om", "Yob"])
        self.assertEqual(drawn["leads"], ["Kyuss", "Sleep", "Fu Manchu"])

    def test_a_cards_mix_keeps_to_its_buckets_genres_most_played_first(self):
        drawn = mix.kept_mix("PostRock", dict(mix.leading_cards(PLAYED))["PostRock"])
        rule = mix.genre_rule(["Slowcore", "Post-rock"])  # the library's, in its order
        self.assertEqual(self.draws.call_args.kwargs["keep"], rule)
        self.assertEqual(drawn["genres"], ["Post-rock", "Slowcore"])  # the card's name
        self.assertEqual(mix.card_genres("Desert"), ["Desert"])  # in no bucket: itself

    def test_kept_until_midnight_and_replayed(self):
        first = mix.kept_mix("Stoner", PLAYED[:5])
        key, _, ttl = self.store.put.call_args.args
        self.assertEqual(key, "library:mix:v2:Stoner")  # no pre-bucket row is read
        midnight = datetime.combine(
            date.today() + timedelta(days=1), datetime.min.time()
        )
        self.assertAlmostEqual(
            ttl, midnight.timestamp() - datetime.now().timestamp(), delta=2
        )
        self.assertEqual(mix.kept_mix("Stoner"), first)  # the click: as the card's
        self.assertEqual(self.draws.call_count, 1)

    def test_redrawn_once_similar_answers_otherwise(self):
        kept = mix.kept_mix("Stoner", PLAYED[:5])
        mix.recheck_similar("Stoner", kept)  # as drawn: still fresh
        self.assertEqual(mix.kept_mix("Stoner"), kept)
        self.like = ["Om", "Yob", "Weedeater"]  # a lead looked up at the click
        mix.recheck_similar("Stoner", kept)
        self.store.expire.assert_not_called()  # no LIKE pattern: this key alone
        self.store.put.assert_called_once()  # marked in place, not written back
        # a second click before the rail reloads still plays what the card names
        self.assertEqual(mix.kept_mix("Stoner", stale=True), kept)
        self.assertEqual(self.draws.call_count, 1)
        self.assertNotEqual(mix.kept_mix("Stoner"), kept)  # the rail's load redraws
        self.assertEqual(self.draws.call_count, 2)

    def test_a_row_redrawn_since_the_click_stays_fresh(self):
        clicked = mix.kept_mix("Stoner", PLAYED[:5])
        newer = {"songs": [{"songid": 99}], "genres": ["Stoner"]}
        self.cache["library:mix:v2:Stoner"] = (newer, True)  # a rail load redrew it
        self.like = ["Weedeater"]
        mix.recheck_similar("Stoner", clicked)
        self.assertEqual(mix.kept_mix("Stoner"), newer)

    def test_a_click_with_no_row_draws_and_keeps_it(self):
        drawn = mix.kept_mix("Stoner", stale=True)
        self.assertEqual(self.cache["library:mix:v2:Stoner"], (drawn, True))

    def test_a_row_kept_meanwhile_wins(self):
        theirs = {"songs": [{"songid": 99}]}

        def draw(*args, **kwargs):  # another call keeps its draw while this one draws
            self.cache["library:mix:v2:Stoner"] = (theirs, True)
            return [{"songid": 1}]

        self.draws.side_effect = draw
        self.assertEqual(mix.kept_mix("Stoner", PLAYED[:5]), theirs)
        self.store.put.assert_not_called()

    def test_a_draw_takes_the_library_genres_it_is_handed(self):  # N936
        seeds = dict(mix.leading_cards(PLAYED))["PostRock"]
        library = dict.fromkeys(["Post-rock", "Stoner", "Slowcore"], 1)
        with mock.patch.object(mix, "genre_ids", side_effect=AssertionError):
            mix.kept_mix("PostRock", seeds, library=library)
        rule = mix.genre_rule(["Post-rock", "Slowcore"])  # in the order handed
        self.assertEqual(self.draws.call_args.kwargs["keep"], rule)


class Card(unittest.TestCase):
    STRINGS = {
        32838: "%s mix",
        32839: "Daily mix · %s songs",
        32840: "%s and %s.",
        32841: "%s and more.",
    }

    def cards(self, names: list[str], genres: list[str]) -> tuple[list, mock.Mock]:
        songs = [{"artist": [n], "albumartist": [n]} for n in names]
        kept = {"songs": songs + songs[:2], "leads": names[:3], "similar": []}
        kept["genres"] = genres  # named by the first still in the library
        rows = [  # the library's order, not the mix's; Om has no thumb
            {"artist": n, "art": {"thumb": f"{n}.jpg"} if n != "Om" else {}}
            for n in sorted(names)
        ]
        library = {"Desert": 9, "Stoner": 10, "Phonk": 11}
        with (
            mock.patch.object(music, "ListItem") as list_item,
            mock.patch.object(
                music, "json_call", return_value={"result": {"artists": rows}}
            ),
            mock.patch.object(music, "ADDON") as addon,
        ):
            addon.getLocalizedString = self.STRINGS.get
            return music.mix_cards([("Rock", kept)], library), list_item.return_value

    def card(self, names: list[str]) -> mock.Mock:
        [(path, _, folder)], li = self.cards(names, ["Stoner", "Desert"])
        self.assertEqual((path, folder), (f"{DAILY_MIX}10", True))
        # What Kodi's own Play asks of a plugin folder.
        li.getMusicInfoTag.return_value.setTitle.assert_called_with("Stoner mix")
        self.assertEqual(li.setProperties.call_args.args[0]["IsPlayable"], "true")
        return li

    def test_named_by_a_genre_still_in_the_library_with_its_bucket(self):
        [(path, _, _)], li = self.cards(["Kyuss"], ["Cleaned", "Phonk"])
        self.assertEqual(path, f"{DAILY_MIX}11")
        props = li.setProperties.call_args.args[0]
        self.assertEqual((props["mix_genreid"], props["mix_bucket"]), ("11", "HipHop"))

    def test_artists_in_play_order(self):
        li = self.card(
            ["Kyuss", "Om", "Sleep", "Yob", "Earth", "Boris", "Sunn", "Low", "Melvins"]
        )
        props = li.setProperties.call_args.args[0]
        self.assertEqual(
            props["Artist_Description"],
            "Kyuss, Om, Sleep, Yob, Earth, Boris, Sunn, Low and more.",
        )
        self.assertEqual(props["eyebrow"], "Daily mix · 11 songs")  # the list's count
        self.assertEqual(props["mix_genreid"], "10")
        self.assertEqual(props["mix_bucket"], "")  # Stoner: in no bucket
        art = li.setArt.call_args.args[0]
        self.assertEqual(
            [art["square"], art["square1"], art["square2"]],
            ["Kyuss.jpg", "Sleep.jpg", "Yob.jpg"],
        )
        li.getMusicInfoTag.return_value.setGenres.assert_called_with(["Stoner"])

    def test_eight_or_fewer_and_no_more(self):
        for names, described in (
            (["Kyuss", "Sleep", "Om"], "Kyuss, Sleep and Om."),
            ([*"ABCDEFGH"], "A, B, C, D, E, F, G and H."),
        ):
            props = self.card(names).setProperties.call_args.args[0]
            self.assertEqual(props["Artist_Description"], described)

    def test_slides_capped(self):
        li = self.card([f"A{n:02}" for n in range(30)])
        self.assertEqual(len(li.setArt.call_args.args[0]), music.MIX_SLIDES + 1)


class Similar(unittest.TestCase):
    def test_a_mix_matches_album_artists_whatever_the_setting(self):
        rows = {"result": {"artists": [{"artist": "Om"}]}}
        calls = mock.Mock(return_value=rows)
        with mock.patch.object(music, "json_call", calls):
            self.assertEqual(
                music.artist_names("mix", album_artists=True), {"om": "Om"}
            )
            self.assertEqual(
                calls.call_args.kwargs["params"], {"albumartistsonly": True}
            )
            music.artist_names("similar_music")  # the similar rails: Kodi's setting
            self.assertIsNone(calls.call_args.kwargs["params"])

    def test_similar_to_reads_identities_at_once_in_the_rows_order(self):  # N936
        untagged = [{"artistid": 6, "artist": "LOW"}, {"artistid": 5, "artist": "Low"}]
        # Asked for a field, SQLite leaves its covering index: id order.
        tagged = [
            {"artistid": 5, "artist": "Low", "musicbrainzartistid": [""]},
            {"artistid": 6, "artist": "LOW", "musicbrainzartistid": ["m-6"]},
        ]
        calls = mock.Mock(
            side_effect=lambda method, properties=None, **kwargs: {
                "result": {"artists": tagged if properties else untagged}
            }
        )
        like = {5: ["Om", "Yob"], 6: ["Yob", "Om"]}
        similar = mock.Mock(side_effect=lambda artistid, *args: like[artistid])
        with (
            mock.patch.object(music, "json_call", calls),
            mock.patch.object(music, "similar_artists", similar),
        ):
            found = music.similar_to(["Low"], "mix", lambda: {})
        self.assertEqual(calls.call_count, 2)
        self.assertEqual(
            similar.call_args_list,
            [
                mock.call(6, "mix", {}, ("LOW", "m-6")),
                mock.call(5, "mix", {}, ("Low", "")),
            ],
        )
        self.assertEqual(found, ["Yob", "Om"])  # a tie: the untagged rows' order

    def test_an_artist_named_with_the_separator_keeps_its_name(self):  # M956
        details = {
            "artist": ["Sunn O)))", "Boris"],
            "label": "Sunn O))) / Boris",
            "musicbrainzartistid": [""],
        }
        with mock.patch.object(music, "library_details", lambda *a: details):
            self.assertEqual(music.artist_identity(7, "mix"), ("Sunn O))) / Boris", ""))


class Seed(unittest.TestCase):
    def test_an_artist_opens_with_one_of_ten_not_just_heard(self):
        from resources.lib.script import actions

        top = [{"songid": n, "lastplayed": ago(5 if n == 9 else 1)} for n in range(10)]
        calls = mock.Mock(return_value={"result": {"songs": top}})
        with (
            mock.patch.object(actions, "json_call", calls),
            mock.patch.object(music, "artist_identity", lambda *a: ("Kyuss", "")),
        ):
            seeds = {actions._mix_seed("artist", 1)["songid"] for _ in range(20)}
            top[9]["lastplayed"] = ago(1)  # all heard: any of the ten
            later = {actions._mix_seed("artist", 1)["songid"] for _ in range(200)}
        self.assertEqual(seeds, {9})
        self.assertEqual(later, set(range(10)))
        kwargs = calls.call_args.kwargs
        self.assertEqual(kwargs["limit"], 10)
        rule = {"field": "albumartist", "operator": "is", "value": "Kyuss"}
        self.assertEqual(kwargs["query_filter"], rule)  # their own albums

    def test_an_artist_with_no_album_of_their_own_opens_with_a_credit(self):
        from resources.lib.script import actions

        guest = {"songid": 7, "lastplayed": "", "artist": ["Jay-Z", "Frank"]}
        guest["albumartist"] = ["Jay-Z"]  # Frank guesting on Jay-Z's album
        answers = [{"result": {}}, {"result": {"songs": [guest]}}]
        calls = mock.Mock(side_effect=answers)
        with (
            mock.patch.object(actions, "json_call", calls),
            mock.patch.object(music, "artist_identity", lambda *a: ("Frank", "")),
        ):
            seed = actions._mix_seed("artist", 4)
        self.assertEqual(calls.call_args.kwargs["query_filter"], {"artistid": 4})
        self.assertEqual(seed["songid"], 7)
        self.assertEqual(
            mix.credits(seed), ["Frank"]
        )  # his mix leans on him, not Jay-Z


class Click(unittest.TestCase):
    def start(self, type: str, id: str = "3") -> dict[str, mock.Mock]:
        from resources.lib.apis import cache
        from resources.lib.script import actions

        drawn = {"songs": [{"file": "/m/1.flac"}], "genres": ["Post-rock", "Slowcore"]}
        offline = []  # whether each draw ran under cache_only

        def draw(*args, **kwargs) -> dict:
            offline.append(cache._offline.get())
            return drawn

        mocks = {
            "kept_mix": mock.Mock(side_effect=draw),
            "genre_mix": mock.Mock(side_effect=draw),
            "recheck_similar": mock.Mock(),
            "look_up_similar": mock.Mock(),
            "mix_songs": mock.Mock(return_value=[{"file": "/m/2.flac"}]),
        }
        dialog = mock.Mock()
        with (
            mock.patch.object(mix, "genre_ids", lambda: {"Slowcore": 3}),
            mock.patch.object(mix, "played_songs", lambda genres: []),
            mock.patch.object(actions, "mark_source"),
            mock.patch.object(actions.xbmcgui, "Dialog", lambda: dialog),
            mock.patch.object(actions, "play_files") as played,
            mock.patch.multiple(mix, **mocks),
        ):
            actions.start_mix(id=id, type=type)
        toasts = [c.args[1] for c in dialog.notification.call_args_list]
        return mocks | {"play_files": played, "offline": offline, "toasts": toasts}

    def test_a_card_plays_its_buckets_kept_mix_stale_or_not(self):
        calls = self.start("daily")
        calls["kept_mix"].assert_called_with("PostRock", stale=True)  # Slowcore's card
        genres = calls["play_files"].call_args.kwargs["mix_genres"]
        self.assertEqual(genres, '["Post-rock", "Slowcore"]')
        self.assertEqual(calls["offline"], [True])  # played before any lookup
        calls["recheck_similar"].assert_called_once()

    def test_a_genre_node_stays_exact_and_looks_up_after(self):
        calls = self.start("genre")
        self.assertEqual(calls["genre_mix"].call_args.args[0], ["Slowcore"])
        self.assertEqual(calls["offline"], [True])
        calls["look_up_similar"].assert_called_once()
        calls["recheck_similar"].assert_not_called()

    def test_a_genre_gone_plays_nothing(self):
        for type in ("genre", "daily"):
            calls = self.start(type, id="8")
            calls["play_files"].assert_not_called()

    def test_a_year_is_its_rule_alone(self):
        calls = self.start("year", id="1994")
        seeds, size = calls["mix_songs"].call_args.args
        self.assertEqual((seeds, size), ([], mix.MIX_SIZE))
        rule = {"field": "year", "operator": "is", "value": "1994"}
        self.assertEqual(calls["mix_songs"].call_args.kwargs["keep"], rule)
        calls["play_files"].assert_called_with([{"file": "/m/2.flac"}])

    def test_recent_seeds_from_the_songs_heard_last_without_replaying_them(self):
        heard = [
            {
                "songid": n,
                "artist": ["Low"],
                "artistid": [9],
                "albumartist": ["Low"],
                "lastplayed": f"2026-12-1{n} 20:00:00",
            }
            for n in (5, 4, 3)
        ]
        answer = {"result": {"songs": heard}}
        with (
            mock.patch("resources.lib.script.actions.json_call") as calls,
            mock.patch.object(music, "artist_names", lambda *a, **k: []),
            mock.patch.object(music, "similar_artists", lambda *a: ["Codeine"]),
        ):
            calls.return_value = answer
            played = self.start("recent", id="")
        self.assertEqual(calls.call_args.kwargs["limit"], mix.SEEDS)
        self.assertEqual(calls.call_args.kwargs["sort"]["method"], "lastplayed")
        seeds, size, exclude, share, similar = played["mix_songs"].call_args.args
        self.assertEqual((seeds, size, exclude), (heard, mix.MIX_SIZE, {3, 4, 5}))
        self.assertEqual((share, similar), (mix.SEED_SHARE["recent"], ["Codeine"]))
        played["play_files"].assert_called_with([{"file": "/m/2.flac"}])
        self.assertEqual(played["toasts"], [])

    def test_a_song_plays_before_the_network_look_up(self):
        from resources.lib.apis import cache
        from resources.lib.script import actions

        seed = {"songid": 3, "file": "/m/3.flac", "artist": ["Low"], "artistid": [9]}
        seed["albumartist"] = ["Low"]
        order = []  # each look-up: offline or not, and whether playback had started

        def similar(*args) -> list[str]:
            order.append((cache._offline.get(), actions.play_files.called))
            return ["Codeine"]

        with (
            mock.patch.object(actions, "_mix_seed", lambda *a: seed),
            mock.patch.object(actions, "dial_entry", lambda *a: None),
            mock.patch.object(music, "artist_names", lambda *a, **k: {}),
            mock.patch.object(music, "similar_artists", similar),
        ):
            played = self.start("song")
        self.assertEqual(order, [(True, False), (False, True)])
        self.assertEqual(played["mix_songs"].call_args.args[4], ["Codeine"])

    def test_recent_with_nothing_heard_plays_nothing_and_says_so(self):
        from resources.lib.script import actions

        with mock.patch("resources.lib.script.actions.json_call") as calls:
            calls.return_value = {"result": {}}
            played = self.start("recent", id="")
        played["play_files"].assert_not_called()
        self.assertEqual(played["toasts"], [actions.ADDON.getLocalizedString(32255)])

    def test_recent_leaves_out_songs_with_plays_but_no_date(self):
        # Imported play counts: Kodi lists them after every dated play.
        heard = [
            {"songid": n, "artist": ["Low"], "artistid": [9], "albumartist": ["Low"]}
            for n in (5, 4)
        ]
        heard[0]["lastplayed"], heard[1]["lastplayed"] = "2026-12-15 20:00:00", ""
        with (
            mock.patch("resources.lib.script.actions.json_call") as calls,
            mock.patch.object(music, "artist_names", lambda *a, **k: []),
            mock.patch.object(music, "similar_artists", lambda *a: []),
        ):
            calls.return_value = {"result": {"songs": heard}}
            played = self.start("recent", id="")
        self.assertEqual(played["mix_songs"].call_args.args[0], heard[:1])

    def test_an_item_with_no_songs_plays_nothing_quietly(self):
        with mock.patch(
            "resources.lib.script.actions._mix_seed", lambda type, dbid: None
        ):
            played = self.start("album")
        played["play_files"].assert_not_called()
        self.assertEqual(played["toasts"], [])


class Save(unittest.TestCase):
    """A card's Save: actions.save_mix over a music playlists folder in memory."""

    NAME = f"RB-Soul mix {date.today()}"
    FOLDER = "special://profile/playlists/"

    def setUp(self):
        self.files, self.writes = {}, True
        self.songs = [
            {"file": "/m/Björk.flac", "artist": ["Björk", "Tricky"], "label": "Jóga"},
            {"file": "/m/2.flac", "artist": ["Low"], "label": "Words"},
        ]
        test = self

        class File:
            def __init__(self, path: str, mode: str = "r"):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def readBytes(self) -> bytearray:
                return bytearray(test.files[self.path])

            def write(self, data: bytes) -> bool:
                if test.writes:
                    test.files[self.path] = data
                return test.writes

        vfs = mock.Mock(File=File, exists=self.files.__contains__)
        for target, name, value in (
            (mix, "xbmcvfs", vfs),
            (mix, "json_call", lambda *a, **k: {"result": {"value": self.FOLDER}}),
            (mix, "genre_ids", lambda: {"R*B/Soul": 3}),
            (mix, "kept_mix", self.kept),
            (actions, "ADDON", mock.Mock()),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        actions.ADDON.getLocalizedString = {32838: "%s mix"}.get

    def kept(self, key: str, stale: bool) -> dict:
        self.assertEqual((key, stale), (mix.card("R*B/Soul"), True))
        return {"songs": self.songs}

    def save(self, id: str = "3") -> str:
        """The playlist the toast names."""
        with mock.patch.object(actions.xbmcgui, "Dialog", create=True) as dialog:
            actions.save_mix(id=id)
        return dialog.return_value.notification.call_args.args[1]

    def path(self, name: str) -> str:
        return f"{self.FOLDER}music/{name}.m3u8"

    def test_the_card_s_songs_in_order_as_kodi_saves_a_queue(self):
        self.assertEqual(self.save(), self.NAME)  # a name every file system takes
        self.assertEqual(
            self.files[self.path(self.NAME)].decode(),
            "#EXTM3U\n#EXTINF:0,Björk - Jóga\n/m/Björk.flac\n"
            "#EXTINF:0,Low - Words\n/m/2.flac\n",
        )

    def test_saved_again_only_with_other_songs_and_never_over_another(self):
        self.save()
        first = dict(self.files)
        self.assertEqual(self.save(), self.NAME)
        self.assertEqual(self.files, first)
        self.songs = self.songs[::-1]
        for _ in range(2):
            self.assertEqual(self.save(), f"{self.NAME} (2)")
        self.assertEqual(self.files | first, self.files)
        self.assertEqual(len(self.files), 2)

    def test_a_folder_that_takes_no_file_or_a_genre_gone_writes_nothing(self):
        self.writes = False
        self.assertEqual(self.save(), self.NAME)
        self.assertEqual(self.save("8"), "")
        self.assertEqual(self.files, {})


class Rail(unittest.TestCase):
    def rail(
        self, gone: tuple[str, ...] = ()
    ) -> tuple[list | None, mock.Mock, mock.Mock]:
        """daily_mixes, limit 2, over four cards; ``gone`` lost their genre."""
        from resources.lib.plugin import handlers

        from areas import patch_areas

        reads = mock.Mock(return_value={})

        def kept(key, seeds, owned, **read):
            owned(), owned()  # each card's similar_to
            self.assertIs(read["library"], library)  # the rail's genres, not a card's
            return {"songs": [], "genres": [key]}

        cards = [(key, []) for key in ("Stoner", "PostRock", "HipHop", "Jazz")]
        library = {key: n for n, (key, _) in enumerate(cards) if key not in gone}
        kept_mix = mock.MagicMock(side_effect=kept)
        with (
            patch_areas(artist_names=reads),
            patch_areas(played_songs=lambda: []),
            patch_areas(leading_cards=lambda played: cards),
            patch_areas(kept_mix=kept_mix),
            patch_areas(genre_ids=lambda: library),
            patch_areas(mix_cards=lambda mixes, ids: mixes),
            patch_areas(set_plugincontent=mock.MagicMock()),
            patch_areas(ADDON=mock.MagicMock()),
        ):
            mixes = handlers.PluginHandlers.daily_mixes(SimpleNamespace(limit=2))
        return mixes, reads, kept_mix

    def test_the_album_artists_read_once_for_every_draw(self):
        mixes, reads, kept_mix = self.rail()
        self.assertEqual([key for key, _ in mixes], ["Stoner", "PostRock"])  # limit
        reads.assert_called_once_with("daily_mixes", album_artists=True)
        self.assertEqual(kept_mix.call_count, 2)

    def test_a_card_whose_genres_are_gone_gives_its_place_to_the_next(self):
        mixes, _, kept_mix = self.rail(("PostRock",))
        self.assertEqual([key for key, _ in mixes], ["Stoner", "HipHop"])
        self.assertEqual(kept_mix.call_count, 3)  # Jazz isn't drawn
        mixes, _, _ = self.rail(("Stoner", "PostRock", "HipHop", "Jazz"))
        self.assertIsNone(mixes)  # all gone: none


class CardSongs(unittest.TestCase):
    def songs(self, id: str) -> list | None:
        """daily_mix over a library whose one genre is Stoner, id 10."""
        from resources.lib.plugin import handlers

        from areas import patch_areas

        songs = [{"file": f"/{n}.flac", "songid": n} for n in (3, 1, 2)]
        self.kept = mock.Mock(return_value={"songs": songs, "genres": ["Stoner"]})
        call = SimpleNamespace(dbid=id, _require=lambda name: bool(id))
        with (
            patch_areas(genre_ids=lambda: {"Stoner": 10}),
            patch_areas(kept_mix=self.kept),
            patch_areas(song_item=lambda song, **props: (song["songid"], props)),
            patch_areas(set_plugincontent=mock.MagicMock()),
            patch_areas(ADDON=mock.MagicMock()),
        ):
            return handlers.PluginHandlers.daily_mix(call)

    def test_the_cards_kept_list_in_play_order(self):
        genres = {"mix_genres": '["Stoner"]'}
        self.assertEqual(
            self.songs("10"),
            [(f"/{n}.flac", (n, genres), False) for n in (3, 1, 2)],
        )
        self.kept.assert_called_once_with(mix.card("Stoner"), stale=True)

    def test_a_genre_gone_or_no_id_lists_nothing(self):
        for id in ("11", ""):
            self.assertIsNone(self.songs(id))
            self.kept.assert_not_called()


class Playlist:
    """The music playlist: items by path; add appends."""

    def __init__(self, size: int):
        self.paths = [f"/q/{n}.flac" for n in range(size)]

    def size(self) -> int:
        return len(self.paths)

    def __getitem__(self, i: int):
        return mock.Mock(getPath=lambda: self.paths[i])

    def add(self, path: str, properties: dict) -> None:
        self.paths.append(path)
        self.properties = properties


PLAYING = {"songid": 5, "artist": ["Kyuss"], "artistid": [1]}
PLAYING |= {"albumartist": ["Kyuss"], "genre": ["Stoner"]}


class EndlessQueue(unittest.TestCase):
    def grow(
        self,
        size: int,
        position: int,
        genres: str = "",
        draw=None,
        song: dict = PLAYING,
        heard: tuple = (),
        meanwhile=None,
        enabled: bool = True,
    ) -> tuple[Playlist, object, mock.Mock]:
        playlist = self.playlist = Playlist(size)
        grown = [{"songid": 100 + n, "file": f"/m/{n}"} for n in range(10)]
        monitor = object.__new__(player.PlayerMonitor)
        monitor._queue_songs = (player._queue_key(playlist), set(range(size)))
        monitor._dial_queue = player._queue_key(playlist)
        monitor._growth, monitor._lyrics = None, None
        monitor._album_path = lambda albumid: ""
        monitor._monitor = mock.Mock(**{"abortRequested.return_value": False})
        answered = threading.Event()

        def similar(*args):  # out until the queue's low check is over
            self.assertIsNot(threading.current_thread(), threading.main_thread())
            answered.wait(5)
            return ["Sleep"]

        monitor._heard = deque(heard, maxlen=player.SEEDS)
        answer = {"result": {"position": position}}
        with (
            mock.patch.object(player, "PlayList", lambda kind: playlist),
            mock.patch.object(player, "json_call", lambda *a, **k: answer),
            mock.patch.object(
                player,
                "add_songs",
                lambda pl, songs, **props: [pl.add(s["file"], props) for s in songs],
            ),
            mock.patch.object(player, "condition", lambda key: enabled),
            mock.patch.object(music, "similar_artists", similar),
            mock.patch.object(music, "artist_names", lambda *a, **k: {}),
            # MusicPlayer.Property(mix_genres): the playing song's
            mock.patch.object(player, "infolabel", lambda label: genres),
            mock.patch.object(
                player, "mix_songs", mock.Mock(return_value=grown, side_effect=draw)
            ) as mixed,
        ):
            monitor._extend_queue(song)
            if growth := monitor._growth:
                if song["artistid"]:
                    monitor.watch_queue()  # still asking: nothing yet
                    mixed.assert_not_called()
                    monitor._extend_queue(song)  # nor asked twice
                    self.assertIs(monitor._growth[0], growth[0])
                if meanwhile:
                    meanwhile(monitor)
                answered.set()
                growth[0].join(5)
            monitor.watch_queue()
            monitor.watch_queue()  # an answer is used once
        return playlist, monitor, mixed

    def test_grows_below_ten_left(self):
        playlist, monitor, mixed = self.grow(20, 10)  # 9 left
        self.assertEqual(playlist.size(), 30)
        self.assertEqual(mixed.call_args.args[:3], ([PLAYING], 10, set(range(20))))
        self.assertEqual(mixed.call_args.kwargs, {"similar": ["Sleep"], "keep": None})
        self.assertEqual(monitor._dial_queue, player._queue_key(playlist))
        self.assertEqual(monitor._queue_songs[0], monitor._dial_queue)
        self.assertIn(109, monitor._queue_songs[1])
        self.assertEqual(playlist.properties, {"added_from": "Kyuss", "mix_genres": ""})

    def test_a_genre_mix_grows_in_its_genres(self):
        kept = '["Post-rock", "Slowcore"]'  # a card's: its bucket's
        playlist, _, mixed = self.grow(50, 41, genres=kept)
        rule = mix.genre_rule(["Post-rock", "Slowcore"])
        self.assertEqual(mixed.call_args.kwargs["keep"], rule)
        # carried on, so the next growth keeps to them too
        self.assertEqual(playlist.properties["mix_genres"], kept)

    def test_another_queue_started_meanwhile_is_left_alone(self):
        def replaced(*args, **kwargs):  # a mix replaced the queue while this one drew
            self.playlist.paths[:] = ["/new/0.flac"] * 50
            return [{"songid": 100, "file": "/m/0"}]

        playlist, _, _ = self.grow(20, 10, draw=replaced)
        self.assertEqual(playlist.size(), 50)  # none of the old mix's songs added

    def test_a_late_answer_is_dropped_once_the_queue_changed(self):
        def replace(monitor):
            self.playlist.paths[:] = ["/new/0.flac"] * 20

        def started(monitor):  # an album, a film or the queue's next song
            monitor._replay, monitor._listening, monitor._song = "", None, None
            with mock.patch.object(player, "take_source", return_value=False):
                monitor.onPlayBackStarted()

        def stopped(monitor):
            monitor._song = monitor._listening = monitor._landed = None
            monitor.isPlaying = lambda: False
            monitor._publish = monitor._clear_trailer_props = mock.Mock()
            monitor.onPlayBackStopped()

        for meanwhile in (
            replace,
            lambda monitor: self.playlist.paths.clear(),
            started,
            stopped,
        ):
            with self.subTest(meanwhile):
                playlist, _, _ = self.grow(20, 10, meanwhile=meanwhile)
                self.assertNotIn("/m/0", playlist.paths)

    def test_the_setting_turned_off_meanwhile_adds_nothing(self):
        playlist, _, _ = self.grow(20, 10, enabled=False)
        self.assertEqual(playlist.size(), 20)

    def test_a_song_with_no_artist_ids_grows_without_similar(self):
        playlist, _, mixed = self.grow(20, 10, song=PLAYING | {"artistid": []})
        self.assertEqual(mixed.call_args.kwargs["similar"], [])
        self.assertEqual(playlist.size(), 30)

    def test_seeds_are_the_songs_heard_latest_first(self):
        older = PLAYING | {"songid": 2, "artist": ["Sleep"], "artistid": [7]}
        newer = PLAYING | {"songid": 3, "artist": ["Kyuss", "Om"], "artistid": [8]}
        with mock.patch.object(player, "lead_id", wraps=player.lead_id) as lead:
            playlist, _, mixed = self.grow(20, 10, heard=(older, newer))
        self.assertEqual(mixed.call_args.args[0], [newer, older])
        lead.assert_called_with(newer)
        self.assertEqual(playlist.properties["added_from"], "Kyuss / Om / Sleep")

    def test_songs_heard_outside_this_queue_are_left_out(self):
        gone = PLAYING | {"songid": 99}  # an earlier queue's, or shuffled away
        _, _, mixed = self.grow(20, 10, heard=(gone,))
        self.assertEqual(mixed.call_args.args[0], [PLAYING])

    def test_ten_left_holds(self):
        playlist, _, mixed = self.grow(20, 9)
        self.assertEqual(playlist.size(), 20)
        mixed.assert_not_called()

    def test_not_from_the_queue(self):
        playlist, _, mixed = self.grow(1, -1)
        self.assertEqual(playlist.size(), 1)
        mixed.assert_not_called()


class Heard(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        patcher = mock.patch.object(player.time, "monotonic", lambda: self.now)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.monitor = object.__new__(player.PlayerMonitor)
        self.monitor._heard = deque(maxlen=player.SEEDS)
        self.monitor._listening = None

    def play(self, songid: int, seconds: float, pause: float = 0) -> None:
        self.monitor._listening = [{"songid": songid}, 0.0, self.now]
        self.now += seconds / 2
        self.monitor.onPlayBackPaused()
        self.now += pause
        self.monitor.onPlayBackResumed()
        self.now += seconds / 2
        self.monitor._end_listen()

    def heard(self) -> list:
        return [song["songid"] for song in self.monitor._heard]

    def test_a_song_played_thirty_seconds_is_heard_a_skip_is_not(self):
        self.play(1, 30)
        self.play(2, 10)
        self.assertEqual(self.heard(), [1])

    def test_a_pause_does_not_count(self):
        self.play(1, 20, pause=60)
        self.assertEqual(self.heard(), [])

    def test_the_last_three_are_kept(self):
        for songid in range(1, 6):
            self.play(songid, 40)
        self.assertEqual(self.heard(), [3, 4, 5])

    def test_a_queue_s_last_song_counts_when_it_ends(self):
        self.monitor._listening = [{"songid": 1}, 0.0, self.now]
        self.now += 40
        self.monitor._close_song = self.monitor._cleanup = lambda: None
        self.monitor.onPlayBackEnded()
        self.assertEqual(self.heard(), [1])

    def test_a_replay_moves_to_the_end_once(self):
        for songid in (1, 2, 1, 1):
            self.play(songid, 40)
        self.assertEqual(self.heard(), [2, 1])


if __name__ == "__main__":
    unittest.main()
