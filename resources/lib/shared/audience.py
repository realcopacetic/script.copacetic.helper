# author: realcopacetic

"""
Whether a movie or TV show suits children, by its genres and age rating together, as
either can be missing: keeps children's titles and the rest apart in similar_titles.
"""

import re
from typing import Any

# TMDb's genres in the languages C2 has, IMDb's the English ones; Kids is TMDb's for TV.
FAMILY = frozenset(
    "family kids familie familial familia famiglia família familj familijny rodinný "
    "családi perhe семейный сімейний 家庭 ファミリー 가족".split()
)
ANIMATION = frozenset(
    "animation animatie animasjon animación animazione animacja animação animerat "
    "animaatio animovaný animációs мультфильм мультфільм 动画 アニメーション "
    "애니메이션".split()
)
HORROR = frozenset(
    "horror horreur terror orrore skräck gyser grøsser skrekk kauhu ужасы жахи 恐怖 "
    "ホラー 공포".split()
)
# Age ratings that hold no number, by the youngest age they allow.
AGES = {"U": 0, "G": 0, "TV-Y": 0, "TV-G": 0, "AL": 0, "L": 0, "PG": 8, "TV-PG": 8}
AGES |= {"M": 14, "R": 17, "TV-MA": 17, "X": 18}
PARENTAL, TWEEN, TEEN = 8, 12, 15
# The country codes each rating system's ratings carry ("UK:15").
COUNTRIES = {
    "ACB": {"AU"},
    "BBFC": {"UK", "GB"},
    "CHVRS": {"CA"},
    "DJCTQ": {"BR"},
    "EIRIN": {"JP"},
    "FSK": {"DE"},
    "KIJKWIJZER": {"NL"},
    "MPAA": {"US", "USA"},
}


def own_rating(mpaa: str, system: str) -> str:
    """
    What a rating system says in a rating of several countries: "US:R" of
    "UK:15 / US:R" for MPAA. All of it where the system names no age, or for no system.

    :param mpaa: The rating as the library holds it.
    :param system: A COUNTRIES key, or empty.
    :return: The rating's part.
    """
    countries = COUNTRIES.get(system, ())
    parts = mpaa.split(" / ")
    own = [
        part
        for part in parts
        if part.partition(":")[0].upper() in countries and rated_age(part) is not None
    ]
    return " / ".join(own) or mpaa


def rated_age(mpaa: str) -> int | None:
    """
    The youngest age a rating allows, the oldest where it names several: "UK:12A" 12,
    "Rated PG-13" 13, "UK:15 / US:R" 17; India's "U/A 13+" 13, its plain "U/A" none.

    :param mpaa: The rating as the library holds it.
    :return: The age; None for no rating, or one not known.
    """
    ages = (
        int(number[0]) if (number := re.search(r"\d+", part)) else AGES.get(part)
        for part in re.split(r"[\s:]+", mpaa.upper())
    )
    return max((age for age in ages if age is not None), default=None)


def childrens(row: dict[str, Any], kinds: frozenset[str], limit: int) -> bool:
    """
    Whether a title is a children's one: of these genres, no horror, not rated for the
    limit or over; one with no rating goes by its genres.

    :param row: A title with genre and mpaa.
    :param kinds: The genres that make it one.
    :param limit: The youngest age that is too old.
    :return: True for a children's title.
    """
    genres, age = {name.lower() for name in row["genre"]}, rated_age(row["mpaa"])
    young = age is None or age < limit
    return young and bool(genres & kinds) and not genres & HORROR


def same_audience(title: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict]:
    """
    The rows that go with a title: for a children's one, or a cartoon rated as one,
    those that suit children; for any other, all but the children's own.

    :param title: A title with genre and mpaa.
    :param rows: Titles with the same.
    :return: The rows kept.
    """
    age = rated_age(title["mpaa"])
    if not (
        childrens(title, FAMILY, TWEEN)
        or (age is not None and childrens(title, ANIMATION, TWEEN))
    ):
        return [row for row in rows if not childrens(row, FAMILY, TWEEN)]
    # A PG title's list has family titles rated 12, a younger one's hasn't.
    limit = TWEEN if (age or 0) < PARENTAL else TEEN
    return [
        row
        for row in rows
        if childrens(row, FAMILY, limit)
        or (
            (own := rated_age(row["mpaa"])) is not None
            and own < TWEEN
            and not {name.lower() for name in row["genre"]} & HORROR
        )
    ]
