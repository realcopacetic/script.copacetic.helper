# author: realcopacetic

"""
What to watch, from the library and what was watched in it: mixes ("Because you
watched …", a director's others, forgotten gems) and tonight's shortlist, each pick
with its reason in a few words, kept until the day turns. Nothing is sent anywhere.
Used by plugin/areas/widgets.py.
"""

import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime, time, timedelta
from hashlib import blake2b
from threading import Lock
from typing import Any

from resources.lib.library.library import fetch_raw, title_filter
from resources.lib.shared.audience import rated_age, same_audience
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import ADDON, infolabel

MIXES = 6
MIX_SIZE = 12
MIX_LEAST = 4
# Films watched lately that seed mixes, and how many of them get a card.
SEEDS, CARDS = 6, 3
# A seed's first billed actors that tie it to their other films.
LEADS = 2
WINDOW = 60
HALF_LIFE = 14
# What each tie between a seed and a title is worth; LIKE is the least that counts.
SERIES, DIRECTOR, ACTOR, NETWORK, GENRES, LIKE = 5, 4, 2, 2, 3, 1
GEM_DAYS, GEM_RATING = 365, 7
# Tonight: what a new arrival and a gem are worth beside a seed's likeness (the
# newest seed's counts whole), and how far the day's luck can reorder them.
NEW_DAYS, NEW, GEM, LUCK = 7, 2.5, 2, 2
# Below any pick with a reason, for a film with none.
PLAIN = -10
SHORTLIST = 8
# Days a film shown as tonight's comes last, and an episode watched keeps its show
# first on a night before work.
SHOWN, ON_THE_GO = 7, 3
# The day turns at 04:00, so a pick holds through a late evening.
DAY_TURNS = 4
# Tonight's pick ends by 23:30, an hour later on Friday and Saturday; before 18:00
# the evening is taken to start at 20:00.
ENDS_BY, LATE_NIGHTS, EARLY, EVENING = time(23, 30), (4, 5), time(18), time(20)
METHODS = {"movie": "VideoLibrary.GetMovies", "tvshow": "VideoLibrary.GetTVShows"}
# The field that says a title was watched.
PLAYED = {"movie": "playcount", "tvshow": "watchedepisodes"}
# One light read a library: no field here makes Kodi look a title's people up.
FIELDS = {
    "movie": [
        "genre",
        "year",
        "runtime",
        "rating",
        "mpaa",
        "set",
        "dateadded",
        "lastplayed",
        "playcount",
        "resume",
    ],
    "tvshow": [
        "genre",
        "studio",
        "rating",
        "mpaa",
        "dateadded",
        "lastplayed",
        "episode",
        "watchedepisodes",
    ],
}
STRINGS = {
    "because": 32870,
    "more_from": 32871,
    "gems": 32872,
    "also_by": 32875,
    "with": 32876,
    "same_series": 32877,
    "like": 32878,
    "also_on": 32879,
    "since": 32880,
    "new": 32881,
    "carry_on": 32882,
}
_drawing = Lock()


def words(name: str, *values: Any) -> str:
    """
    A reason or a mix's name in the user's language.

    :param name: A STRINGS key.
    :param values: What its %s take.
    :return: The text.
    """
    return ADDON.getLocalizedString(STRINGS[name]) % values


def read(kind: str, filters: list[dict], properties: list[str]) -> list[dict]:
    """
    A library's titles, each with its id and kind.

    :param kind: movie or tvshow.
    :param filters: Rules the titles match, ANDed.
    :param properties: Fields to read.
    :return: Row dicts.
    """
    rows = fetch_raw(METHODS[kind], kind, filters, None, "watch", properties=properties)
    return [row | {"id": row[f"{kind}id"], "kind": kind} for row in rows]


def allowed(rows: list[dict], max_age: int | None) -> list[dict]:
    """
    The titles whose age rating allows an age, so one with no rating is left out.

    :param rows: A library's rows (read), with mpaa.
    :param max_age: The oldest age rating kept; None keeps every title.
    :return: The rows kept.
    """
    if max_age is None:
        return rows
    ages = ((row, rated_age(row["mpaa"])) for row in rows)
    return [row for row, age in ages if age is not None and age <= max_age]


def days_since(stamp: str, now: datetime) -> float:
    """
    Days from one of Kodi's "YYYY-MM-DD HH:MM:SS" dates to now.

    :param stamp: The date; empty counts as never.
    :param now: The time to count to.
    :return: Days, infinite for never.
    """
    if not stamp:
        return float("inf")
    return (now - datetime.fromisoformat(stamp)) / timedelta(days=1)


def unseen(row: dict) -> bool:
    """
    Whether nothing of a title was watched: a film neither played nor begun, a show
    with episodes and none of them played.
    """
    if row["kind"] == "tvshow":
        return row["episode"] > 0 and not row["watchedepisodes"]
    return not row["playcount"] and not row["resume"]["position"]


def seen_lately(rows: Iterable[dict], now: datetime) -> list[dict]:
    """
    The titles watched in WINDOW days, the last watched first: a film played
    through, a show with an episode played.

    :param rows: A library's rows (read).
    :param now: The time to count from.
    :return: The seeds.
    """
    seen = (
        row
        for row in rows
        if row.get("playcount") or row.get("watchedepisodes")
        if days_since(row["lastplayed"], now) <= WINDOW
    )
    return sorted(seen, key=lambda row: row["lastplayed"], reverse=True)


def credit(seeds: Sequence[dict]) -> dict[str, set[int]]:
    """
    Gives film seeds their directors and LEADS first billed actors, and finds those
    people's films: three reads, of the seeds and of each role's films.

    :param seeds: Film rows, changed in place (director, leads).
    :return: Film ids by person's name.
    """
    films_of = defaultdict(set)
    if not seeds:
        return films_of
    titles = title_filter(seed["label"] for seed in seeds)
    people = {row["id"]: row for row in read("movie", [titles], ["director", "cast"])}
    for seed in seeds:
        row = people.get(seed["id"], {})
        cast = sorted(row.get("cast", ()), key=lambda actor: actor["order"])
        seed["director"] = row.get("director", [])
        seed["leads"] = [actor["name"] for actor in cast[:LEADS]]
    for role, field, part in (
        ("director", "director", "director"),
        ("actor", "cast", "leads"),
    ):
        if not (wanted := {name for seed in seeds for name in seed[part]}):
            continue
        rule = {"field": role, "operator": "is", "value": sorted(wanted)}
        for row in read("movie", [rule], [field]):
            names = (p["name"] if role == "actor" else p for p in row[field])
            for name in wanted.intersection(names):
                films_of[name].add(row["id"])
    return films_of


def likeness(seed: dict, row: dict, films_of: dict[str, set[int]]) -> tuple[float, str]:
    """
    How alike a seed and another title are, with their strongest tie in words: the
    same series, a director, a lead actor, a show's network, shared genres.

    :param seed: A watched title, credited (credit) if a film.
    :param row: Another title of its kind.
    :param films_of: Film ids by person's name (credit).
    :return: (score, reason); 0 and no reason for nothing shared.
    """
    ties = []
    if seed.get("set") and seed["set"] == row.get("set"):
        ties.append((SERIES, words("same_series", seed["label"])))
    for worth, names, reason in (
        (DIRECTOR, seed.get("director", ()), "also_by"),
        (ACTOR, seed.get("leads", ()), "with"),
    ):
        ties += (
            (worth, words(reason, name))
            for name in names
            if row["id"] in films_of[name]
        )
    for network in seed.get("studio", ()):
        if network in row.get("studio", ()):
            ties.append((NETWORK, words("also_on", network)))
    if shared := [genre for genre in seed["genre"] if genre in row["genre"]]:
        share = len(shared) / len({*seed["genre"], *row["genre"]})
        ties.append(
            (GENRES * share, words("like", " · ".join(shared[:2]), seed["label"]))
        )
    return sum(worth for worth, _ in ties), max(ties, default=(0, ""))[1]


def chance(day: str, row: dict) -> float:
    """
    A title's luck for a day, from 0 to 1: the same all day, so a draw repeats.

    :param day: The day's date.
    :param row: A title's row.
    :return: The number.
    """
    seed = f"{day}:{row['kind']}:{row['id']}".encode()
    return int.from_bytes(blake2b(seed, digest_size=8).digest(), "big") / 2**64


def mix(key: str, label: str, picks: Iterable[tuple[dict, str]]) -> dict | None:
    """
    A mix as kept: its key and name, its titles' kind and MIX_SIZE picks.

    :param key: The mix's name in a path.
    :param label: Its name on a card.
    :param picks: (row, reason) pairs, the best first.
    :return: The mix; None under MIX_LEAST picks.
    """
    picks = [*picks][:MIX_SIZE]
    if len(picks) < MIX_LEAST:
        return None
    return {
        "key": key,
        "label": label,
        "kind": picks[0][0]["kind"],
        "picks": [[row["id"], row["label"], reason] for row, reason in picks],
    }


def because(
    seed: dict, rows: list[dict], films_of: dict[str, set[int]], day: str
) -> list[tuple[dict, str]]:
    """
    The unseen titles most like a seed and for its audience, each with its tie, the
    better rated then the day's luckier first among equals.

    :param seed: A watched title.
    :param rows: Unseen titles of its kind.
    :param films_of: Film ids by person's name (credit).
    :param day: The day's date.
    :return: (row, reason) pairs, the likeliest first.
    """
    scored = ((likeness(seed, row, films_of), row) for row in same_audience(seed, rows))
    liked = [(score, row, reason) for (score, reason), row in scored if score >= LIKE]
    liked.sort(
        key=lambda pick: (pick[0] + pick[1]["rating"] / 10, chance(day, pick[1])),
        reverse=True,
    )
    return [(row, reason) for _, row, reason in liked]


def gem(row: dict, now: datetime) -> bool:
    """Whether a title rated GEM_RATING or more has sat unwatched over GEM_DAYS."""
    return row["rating"] >= GEM_RATING and days_since(row["dateadded"], now) > GEM_DAYS


def since(row: dict) -> str:
    """A gem's reason: the year it was added."""
    return words("since", row["dateadded"][:4])


def suited(seeds: Sequence[dict], films: list[dict]) -> list[dict]:
    """
    The films for the audience of any seed, so children's films stay out of a home
    that watches none; every film with no seed.

    :param seeds: Film rows watched lately.
    :param films: Film rows.
    :return: The films kept, in their order.
    """
    if not seeds:
        return films
    ids = {film["id"] for seed in seeds for film in same_audience(seed, films)}
    return [film for film in films if film["id"] in ids]


def recency(seed: dict, now: datetime) -> float:
    """A seed's weight: 1 watched now, halving every HALF_LIFE days since."""
    return 0.5 ** (days_since(seed["lastplayed"], now) / HALF_LIFE)


def mixes(
    films: list[dict],
    shows: list[dict],
    seeds: Sequence[dict],
    films_of: dict[str, set[int]],
    now: datetime,
) -> list[dict]:
    """
    The MIXES cards, one of each sort first: a film and a show watched lately with
    what's like it, a director watched lately whose films the "because" cards don't
    hold, the gems, more films. A title sits on one "because" card only.

    :param films: Unseen film rows.
    :param shows: Every show row.
    :param seeds: Credited film seeds, the last watched first.
    :param films_of: Film ids by person's name (credit).
    :param now: The time of the draw.
    :return: Mix dicts (mix), in card order.
    """
    day, taken = f"{now:%Y-%m-%d}", set()

    def like(seed: dict, rows: list[dict]) -> dict | None:
        picks = [
            (row, reason)
            for row, reason in because(seed, rows, films_of, day)
            if (row["kind"], row["id"]) not in taken
        ]
        card = mix(
            f"because_{seed['kind']}_{seed['id']}",
            words("because", seed["label"]),
            picks,
        )
        if card:
            taken.update((row["kind"], row["id"]) for row, _ in picks[:MIX_SIZE])
        return card

    by_film = [like(seed, films) for seed in seeds[:CARDS]]
    new_shows = [show for show in shows if unseen(show)]
    by_show = (like(seed, new_shows) for seed in seen_lately(shows, now))
    weight = defaultdict(float)
    for seed in seeds:
        for name in seed["director"]:
            weight[name] += recency(seed, now)

    def more_from(name: str) -> dict | None:
        theirs = [film for film in films if film["id"] in films_of[name]]
        # A director most of whose films a "because" card already holds has none.
        if sum(("movie", film["id"]) in taken for film in theirs) * 2 > len(theirs):
            return None
        theirs.sort(key=lambda film: film["year"], reverse=True)
        picks = ((film, words("also_by", name)) for film in theirs)
        return mix(f"director_{name}", words("more_from", name), picks)

    by_director = map(more_from, sorted(weight, key=weight.get, reverse=True))
    gems = sorted(
        (film for film in suited(seeds, films) if gem(film, now)),
        key=lambda film: film["rating"],
        reverse=True,
    )
    cards = [
        *by_film[:1],
        next(filter(None, by_show), None),
        next(filter(None, by_director), None),
        mix("gems", words("gems"), ((film, since(film)) for film in gems)),
        *by_film[1:],
    ]
    return [card for card in cards if card][:MIXES]


def shortlist(
    films: list[dict],
    shows: list[dict],
    seeds: Sequence[dict],
    films_of: dict[str, set[int]],
    shown: Iterable[Sequence],
    now: datetime,
) -> list[list]:
    """
    Tonight's SHORTLIST, the best first: unseen films by their likeness to what was
    watched lately, new arrivals and gems, reordered a little by the day's luck; a show
    on the go leads on a night before work and comes last otherwise.

    :param films: Unseen film rows.
    :param shows: Every show row.
    :param seeds: Credited film seeds.
    :param films_of: Film ids by person's name (credit).
    :param shown: [kind, id] of the picks of the last SHOWN days, put last.
    :param now: The time of the draw; its day turns at DAY_TURNS.
    :return: [kind, id, title, reason, minutes] lists; no reason for a film with none.
    """
    day = now - timedelta(hours=DAY_TURNS)
    stamp, away = f"{day:%Y-%m-%d}", {tuple(pick) for pick in shown}
    films = suited(seeds, films)
    kin = [{film["id"] for film in same_audience(seed, films)} for seed in seeds]

    def offer(film: dict) -> tuple[bool, float, str]:
        offers = [
            (recency(seed, now) * score, words("because", seed["label"]))
            for seed, ids in zip(seeds, kin)
            if film["id"] in ids
            and (score := likeness(seed, film, films_of)[0]) >= LIKE
        ]
        if days_since(film["dateadded"], now) <= NEW_DAYS:
            offers.append((NEW, words("new")))
        if gem(film, now):
            offers.append((GEM, since(film)))
        score, reason = max(offers, default=(PLAIN, ""))
        score += film["rating"] / 5 + LUCK * chance(stamp, film)
        return ("movie", film["id"]) not in away, score, reason

    offered = [(offer(film), film) for film in films]
    offered.sort(key=lambda pick: pick[0][:2], reverse=True)
    picks = [
        ["movie", film["id"], film["label"], reason, film["runtime"] // 60]
        for (_, _, reason), film in offered[:SHORTLIST]
    ]
    going = [
        show
        for show in seen_lately(shows, now)
        if show["watchedepisodes"] < show["episode"] and evening(show["lastplayed"])
    ]
    for show in going[:1]:
        # An episode's length isn't read here: 0 fits any evening.
        pick = [
            "tvshow",
            show["id"],
            show["label"],
            words("carry_on", show["label"]),
            0,
        ]
        soon = days_since(show["lastplayed"], now) <= ON_THE_GO
        first = soon and day.weekday() not in LATE_NIGHTS
        picks.insert(0 if first else len(picks), pick)
    return picks


def evening(stamp: str) -> bool:
    """Whether one of Kodi's dates is of an evening: from EARLY until the day turns."""
    at = datetime.fromisoformat(stamp).time()
    return at >= EARLY or at.hour < DAY_TURNS


def fitting(picks: Sequence[list], now: datetime) -> list | None:
    """
    The first of a shortlist that ends in time, starting now, or at EVENING while it
    is earlier than EARLY: by ENDS_BY, an hour later on LATE_NIGHTS; else the shortest.

    :param picks: Shortlist entries (shortlist), the best first.
    :param now: The time.
    :return: The entry; None for an empty shortlist.
    """
    day = (now - timedelta(hours=DAY_TURNS)).date()
    early = now < datetime.combine(day, EARLY)
    start = datetime.combine(day, EVENING) if early else now
    end = datetime.combine(day, ENDS_BY) + timedelta(hours=day.weekday() in LATE_NIGHTS)
    left = (end - start) / timedelta(minutes=1)
    return next(
        (pick for pick in picks if pick[4] <= left),
        min(picks, key=lambda pick: pick[4], default=None),
    )


def draw(filters: list[dict], max_age: int | None, shown: Iterable[Sequence]) -> dict:
    """
    The day's mixes and tonight's shortlist from one read of the films and one of
    the shows, plus the seeds' people (credit).

    :param filters: Rules every title read matches (a row's folders), ANDed.
    :param max_age: The oldest age rating read; None for any.
    :param shown: [kind, id] of tonight's picks of the last days.
    :return: {"mixes": mix dicts, "tonight": shortlist entries, "titles": how many the
        library holds, of any age}.
    """
    now = datetime.now()
    library = [read(kind, filters, FIELDS[kind]) for kind in ("movie", "tvshow")]
    films, shows = (allowed(rows, max_age) for rows in library)
    seeds = seen_lately(films, now)[:SEEDS]
    films_of = credit(seeds)
    fresh = [film for film in films if unseen(film)]
    return {
        "mixes": mixes(fresh, shows, seeds, films_of, now),
        "tonight": shortlist(fresh, shows, seeds, films_of, shown, now),
        "titles": sum(map(len, library)),
    }


def scope(filters: list[dict], max_age: int | None) -> str:
    """
    The cache key of a row's kept picks: one per folders rule and age.

    :param filters: Rules every title read matches, ANDed.
    :param max_age: The oldest age rating read; None for any.
    :return: Key.
    """
    rules = json.dumps([filters, max_age], sort_keys=True).encode()
    return f"library:watch:v1:{blake2b(rules, digest_size=6).hexdigest()}"


def day_of(now: datetime) -> str:
    """The date of the day a time is in, as it turns at DAY_TURNS."""
    return f"{now - timedelta(hours=DAY_TURNS):%Y-%m-%d}"


def lately(store: ApiCacheHandler, key: str) -> list[list]:
    """
    The picks tonight's row showed in the last SHOWN days, today's included.

    :param store: The cache.
    :param key: The row's key (scope).
    :return: [day, kind, id] lists, the oldest first.
    """
    first = day_of(datetime.now() - timedelta(days=SHOWN))
    hit = store.get(f"{key}:shown")
    return [entry for entry in hit[0] if entry[0] >= first] if hit else []


def kept(filters: list[dict], max_age: int | None) -> dict:
    """
    The day's picks (draw) for a row's folders and age, drawn once and kept until
    the day turns: a row that reloads, and the list a card opens, show the same. A
    draw with nothing to show is drawn again after a library scan.

    :param filters: Rules every title read matches, ANDed.
    :param max_age: The oldest age rating read; None for any.
    :return: {"day": its date, "mixes": mix dicts, "tonight": shortlist entries}.
    """
    store, key = ApiCacheHandler(), scope(filters, max_age)
    scan = infolabel("Window(home).Property(scan_version_video)")
    # Two rows of one Home ask at once: the second waits and reads the first's.
    with _drawing:
        day = day_of(datetime.now())
        if (hit := store.get(key)) and hit[0]["day"] == day:
            held = hit[0]
            if held["mixes"] or held["tonight"] or held["scan"] == scan:
                return held
        shown = [pick for on, *pick in lately(store, key) if on != day]
        picks = draw(filters, max_age, shown) | {"day": day, "scan": scan}
        # An empty library's isn't kept: it may be about to fill.
        if picks["titles"]:
            store.put(key, picks, 86400)
    return picks


def showing(
    filters: list[dict], max_age: int | None, picks: Iterable[Sequence]
) -> Sequence | None:
    """
    The pick tonight's row showed last today, so it doesn't change as the evening
    leaves less time.

    :param filters: The row's rules (kept).
    :param max_age: The row's age (kept).
    :param picks: The day's shortlist.
    :return: Its shortlist entry; None before the day's first.
    """
    today = day_of(datetime.now())
    shown = lately(ApiCacheHandler(), scope(filters, max_age))[-1:]
    return next((pick for pick in picks if [today, *pick[:2]] in shown), None)


def note_shown(filters: list[dict], max_age: int | None, pick: Sequence) -> None:
    """
    Remember the pick tonight's row showed, as the last: today's loads keep it
    (showing) and the next SHOWN days draw another.

    :param filters: The row's rules (kept).
    :param max_age: The row's age (kept).
    :param pick: A shortlist entry.
    """
    store, key = ApiCacheHandler(), scope(filters, max_age)
    shown, entry = lately(store, key), [day_of(datetime.now()), *pick[:2]]
    if entry not in shown[-1:]:
        others = [other for other in shown if other != entry]
        store.put(f"{key}:shown", [*others, entry], SHOWN * 86400)
