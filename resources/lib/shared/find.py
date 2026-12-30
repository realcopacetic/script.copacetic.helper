# author: realcopacetic

"""
Search's best matches and likely next letters, from a list of the library's film and
show titles kept in memory: no query per key, and no accents or punctuation needed.
"""

import re
import time
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from typing import NamedTuple

from resources.lib.shared.utilities import json_call

# Seconds the title list is kept; a scan or clean drops it sooner (forget).
KEPT_SECS = 600
# A title's weight is its votes, then its year: one vote outweighs any year.
VOTE = 10000
_ARTICLE = re.compile(r"^(?:the|a|an) ")
_SPLIT = re.compile(r"[\W_]+")
_kept: tuple[float, list] = (0.0, [])


class Title(NamedTuple):
    """One library film or show, as the search sees it."""

    words: str
    start: str
    media_type: str
    dbid: int
    title: str
    weight: int
    added: str


def fold(text: str) -> str:
    """
    Text as the on-screen keys can type it: lower case, accents dropped, punctuation
    a space ("WALL·E" is "wall e", "Amélie" is "amelie").

    :param text: A title or a query.
    :return: Folded text.
    """
    return _plain(text).strip()


def _plain(text: str) -> str:
    """Fold text, keeping a space at either end (a query's trailing space counts)."""
    plain = unicodedata.normalize("NFKD", text.lower())
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return _SPLIT.sub(" ", unicodedata.normalize("NFC", plain))


def titles() -> list[Title]:
    """
    Every library film and show, read once and kept KEPT_SECS: two light queries.

    :return: The titles, most voted first.
    """
    global _kept
    read, kept = _kept
    if kept and time.monotonic() - read < KEPT_SECS:
        return kept
    kept = []
    for media_type, method in (("movie", "GetMovies"), ("tvshow", "GetTVShows")):
        rows = json_call(
            f"VideoLibrary.{method}",
            properties=["dateadded", "title", "votes", "year"],
            parent="find",
        )
        for row in rows.get("result", {}).get(f"{media_type}s", []):
            words = fold(row["title"])
            weight = int(row.get("votes") or 0) * VOTE + int(row.get("year") or 0)
            kept.append(
                Title(
                    words,
                    _ARTICLE.sub("", words),
                    media_type,
                    row[f"{media_type}id"],
                    row["title"],
                    weight,
                    row["dateadded"],
                )
            )
    kept.sort(key=lambda t: -t.weight)
    _kept = (time.monotonic(), kept)
    return kept


def forget() -> None:
    """Drop the kept titles, after a scan or clean."""
    global _kept
    _kept = (0.0, [])


def _tier(title: Title, query: str) -> int:
    """
    How well a title answers a query: 0 the title itself, 1 starts with it, 2 a later
    word starts with it, 3 holds it, 9 no match.
    """
    if query in (title.words, title.start):
        return 0
    if title.words.startswith(query) or title.start.startswith(query):
        return 1
    # "spiderman" for Spider-Man, "et" for E.T.
    if title.start.replace(" ", "").startswith(query.replace(" ", "")):
        return 1
    if f" {query}" in title.words:
        return 2
    return 3 if query in title.words else 9


def best(query: str, limit: int, new_days: int = 0) -> list[Title]:
    """
    The titles that answer a query best, most voted (then newest) first in each tier.

    :param query: Query text, as typed.
    :param limit: Most titles to return.
    :param new_days: Films added in this many days lead their tier; 0 for none.
    :return: The matches, best first.
    """
    if not (query := fold(query)):
        return []
    # As JSON-RPC writes a date added, so string order is time order.
    since = f"{datetime.now() - timedelta(days=new_days):%Y-%m-%d %H:%M:%S}"
    found = [
        (tier, not (new_days and t.media_type == "movie" and t.added >= since), t)
        for t in titles()
        if (tier := _tier(t, query)) < 9
    ]
    # A stable sort, so titles() keeps its order within each.
    return [t for *_, t in sorted(found, key=lambda row: row[:2])[:limit]]


def next_keys(query: str, count: int) -> list[str]:
    """
    What is likeliest to be typed next, by the votes of the titles with a word starting
    as the query ends: a character, or a space and one where a word has ended. A
    repeat of the last character comes first.

    :param query: Query text, as typed.
    :param count: Most to return.
    :return: Likeliest first; none when no title continues the query.
    """
    typed = _plain(query).lstrip()
    if not typed:
        return []
    tally = Counter()
    for title in titles():
        if after := _after(title.start, typed) or _after(title.words, typed):
            tally[after] += title.weight // VOTE + 500
    # The key just typed leads when it can follow: a quick second press lands here.
    keys = sorted(tally, key=lambda key: (key != typed[-1], -tally[key]))
    return keys[:count]


def _after(words: str, typed: str) -> str:
    """
    What follows typed where it starts a word of words; a space with its next character.

    :param words: A folded title.
    :param typed: The query, folded but for a trailing space.
    :return: One character, or a space and one; empty if nothing follows.
    """
    at = -1
    while (at := words.find(typed, at + 1)) >= 0:
        end = at + len(typed)
        if (at == 0 or words[at - 1] == " ") and end < len(words):
            return words[end : end + 2] if words[end] == " " else words[end]
    return ""
