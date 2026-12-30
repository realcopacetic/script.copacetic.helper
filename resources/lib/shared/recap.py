# author: realcopacetic

"""
Where you left off: a reminder for someone back at a show after a while, from
its watched episodes' plots and its resume point. Nothing unwatched is read.
"""

from datetime import date
from typing import Callable, NamedTuple

from resources.lib.library.library import fetch_raw

WATCHED = {"field": "playcount", "operator": "greaterthan", "value": "0"}
PART_WAY = {"field": "inprogress", "operator": "true", "value": ""}
PROPERTIES = ["episode", "lastplayed", "playcount", "plot", "resume", "season", "title"]
# The largest unit that counts two or more: its name and days.
UNITS = (("years", 365), ("months", 30), ("weeks", 7), ("days", 1))
EPISODES = 3
# More than are told: episodes marked watched together share a date, in no order.
SPARE = 100


class Recap(NamedTuple):
    """How long ago a show was left, the episode left part-way, the last one watched,
    the ones to tell."""

    days: int
    stopped: dict | None
    last: dict | None
    told: list[dict]


def played(show_id: int, count: int) -> list[dict]:
    """
    A show's episodes last played, newest first: watched ones and any left part-way,
    in one library call that reads no unwatched episode.

    :param show_id: Library id of the show.
    :param count: How many watched episodes are wanted.
    :return: The episodes, those played at one time by number.
    """
    episodes = fetch_raw(
        "VideoLibrary.GetEpisodes",
        "episode",
        [{"or": [WATCHED, PART_WAY]}],
        sort={"method": "lastplayed", "order": "descending"},
        parent="recap",
        params={"tvshowid": show_id},
        limit=count + SPARE,
        properties=PROPERTIES,
    )
    return sorted(
        episodes,
        key=lambda ep: (ep["lastplayed"], ep["season"], ep["episode"]),
        reverse=True,
    )


def recap(episodes: list[dict], today: date, count: int = EPISODES) -> Recap | None:
    """
    Where a show was left: only watched episodes with a plot are told.

    :param episodes: Its episodes last played, newest first (played).
    :param today: The day to count from.
    :param count: The most episodes to tell.
    :return: The recap, told empty with no watched plot; None for a show never
        played, or with no play date kept.
    """
    if not episodes or not (latest := episodes[0]["lastplayed"]):
        return None
    days = (today - date.fromisoformat(latest[:10])).days
    stopped = episodes[0] if episodes[0]["resume"]["position"] > 0 else None
    watched = [ep for ep in episodes if ep["playcount"]]
    told = [ep for ep in watched if ep["plot"]][:count]
    return Recap(days, stopped, watched[0] if watched else None, told)


def ago(days: int, templates: dict[str, str]) -> str:
    """
    A count of days in its largest unit that reaches two: 50 days is 7 weeks.

    :param days: Days gone.
    :param templates: A text per unit (years, months, weeks, days), {} its number.
    :return: The text; "" for a unit with no template.
    """
    unit, size = next((u, s) for u, s in UNITS if days >= 2 * s or s == 1)
    return templates.get(unit, "").format(days // size)


def follows(found: Recap, episode_id: int, season: int, number: int) -> bool:
    """
    Whether an episode is where its show goes on: the one left part-way, else the
    one after the last watched (or the next season's first).

    :param found: The show's recap, with an episode to tell.
    :param episode_id: Library id of the episode.
    :param season: Its season number.
    :param number: Its episode number.
    :return: True for the episode someone back at the show plays next.
    """
    if found.stopped:
        return found.stopped["episodeid"] == episode_id
    last = found.last
    after = (last["season"], last["episode"] + 1), (last["season"] + 1, 1)
    return (season, number) in after


def _wording(found: Recap, params: dict[str, str]) -> tuple[str, Callable]:
    """How long ago in the skin's words, and its naming of an episode."""
    templates = {unit: params.get(f"recap_{unit}", "") for unit, _ in UNITS}
    name = params.get("recap_episode", "{season}x{episode:02} {title}").format_map
    return ago(found.days, templates), name


def previously(found: Recap, params: dict[str, str], title: str) -> tuple[str, str]:
    """
    The last watched episode in a line, to stand in for an unwatched one's plot.

    :param found: The show's recap, with an episode to tell.
    :param params: recap_previously, with {title}, {ago}, {episode} and {plot}, and
        the wording properties takes.
    :param title: The unwatched episode's own title, for {title}.
    :return: The line, and how long ago in the skin's words.
    """
    gone, name = _wording(found, params)
    last = found.told[0]
    line = params["recap_previously"].format(
        title=title, ago=gone, episode=name(last), plot=last["plot"]
    )
    return line, gone


def properties(found: Recap, params: dict[str, str]) -> dict[str, str]:
    """
    A recap as list item properties: recap (the text, newest episode first),
    recap_ago, recap_last, and recap_stopped for an episode left part-way.

    :param found: The recap.
    :param params: recap_days, recap_weeks, recap_months, recap_years, recap_episode
        and recap_resume, the skin's wording.
    :return: The properties.
    """
    gone, name = _wording(found, params)
    stopped = found.stopped and params.get("recap_resume", "").format(
        minutes=int(found.stopped["resume"]["position"] // 60),
        episode=name(found.stopped),
    )
    return {
        "recap": "[CR][CR]".join(f"{name(ep)}[CR]{ep['plot']}" for ep in found.told),
        "recap_ago": gone,
        "recap_last": name(found.last),
        "recap_stopped": stopped or "",
    }
