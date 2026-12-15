"""
Offline checks for the shortcut actions resume_last and play_random
(script/actions.py): which video each plays, the rules they ask Kodi for, a
finished show giving way to another's next episode, and a toast when nothing
fits. JSON-RPC answers are hand-written in
VideoLibrary's shape (Omega). Run from the helper root:
python tests/resume_last_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.library import library  # noqa: E402
from resources.lib.script import actions  # noqa: E402

KIDS = {"field": "path", "operator": "contains", "value": ["/kids/"]}


class Library:
    """A fake json_call: answers per method (and tvshowid), records every call."""

    def __init__(self, answers: dict) -> None:
        self.answers, self.calls, self.toasts = answers, [], []

    def __call__(self, method: str, **kwargs) -> dict:
        self.calls.append((method, kwargs))
        show = (kwargs.get("params") or {}).get("tvshowid")
        key = f"{method}:{show}" if show else method
        if method == "Player.Open":
            return {"result": "OK"}
        answer = self.answers.get(key, {})
        rules = (kwargs.get("query_filter") or {}).get("and", [])
        if {"field": "inprogress", "operator": "true", "value": ""} in rules:
            answer = {
                kind: [item for item in items if item["resume"]["position"]]
                for kind, items in answer.items()
            }
        if limit := kwargs.get("limit"):
            answer = {kind: items[:limit] for kind, items in answer.items()}
        return {"result": answer}

    def opened(self) -> dict | None:
        found = [k["item"] for m, k in self.calls if m == "Player.Open"]
        return found[-1] if found else None

    def rules(self, method: str) -> list[list[dict]]:
        return [k["query_filter"]["and"] for m, k in self.calls if m == method]


def run(
    answers: dict,
    action: str,
    playing: bool = False,
    trailer: dict | None = None,
    **params: str,
) -> Library:
    trailer = trailer or {"Player.Filenameandpath": "/films/a.mkv"}
    calls = Library(answers)
    dialog = mock.Mock()
    with (
        mock.patch.object(library, "json_call", calls),
        mock.patch.object(actions, "json_call", calls),
        mock.patch.object(actions, "condition", lambda expression: playing),
        mock.patch.object(actions, "infolabel", lambda label: trailer.get(label, "")),
        mock.patch.object(actions.xbmcgui, "Dialog", lambda: dialog),
    ):
        getattr(actions, action)(**params)
    calls.toasts = [c.args[1] for c in dialog.notification.call_args_list]
    return calls


def said(id: int) -> list[str]:
    return [actions.ADDON.getLocalizedString(id)]


def movie(id: int, lastplayed: str, position: float = 600.0) -> dict:
    return {"movieid": id, "lastplayed": lastplayed, "resume": {"position": position}}


def episode(
    id: int, lastplayed: str, position: float = 0.0, show: int = 7, plays: int = 1
) -> dict:
    return {
        "episodeid": id,
        "tvshowid": show,
        "playcount": plays,
        "season": 2,
        "episode": 3,
        "lastplayed": lastplayed,
        "resume": {"position": position},
    }


class ResumeLast(unittest.TestCase):
    def test_a_part_watched_movie_played_last_resumes(self):
        calls = run(
            {
                "VideoLibrary.GetMovies": {"movies": [movie(1, "2026-12-15 20:00:00")]},
                "VideoLibrary.GetEpisodes": {
                    "episodes": [episode(9, "2026-12-14 20:00:00", 300.0)]
                },
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"movieid": 1})
        resume = [k["options"] for m, k in calls.calls if m == "Player.Open"]
        self.assertEqual(resume, [{"resume": True}])
        self.assertEqual(calls.toasts, [])

    def test_only_part_watched_movies_count(self):
        calls = run({}, "resume_last")
        inprogress = {"field": "inprogress", "operator": "true", "value": ""}
        self.assertEqual(calls.rules("VideoLibrary.GetMovies"), [[inprogress]])
        self.assertIsNone(calls.opened())

    def test_a_part_watched_episode_resumes_itself(self):
        calls = run(
            {
                "VideoLibrary.GetEpisodes": {
                    "episodes": [episode(9, "2026-12-15", 300.0)]
                }
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"episodeid": 9})

    def test_a_finished_episode_plays_the_shows_next(self):
        calls = run(
            {
                "VideoLibrary.GetMovies": {"movies": [movie(1, "2026-12-14 20:00:00")]},
                "VideoLibrary.GetEpisodes": {
                    "episodes": [episode(9, "2026-12-15 20:00:00")]
                },
                "VideoLibrary.GetEpisodes:7": {"episodes": [{"episodeid": 10}]},
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"episodeid": 10})
        _, ask = [c for c in calls.calls if (c[1].get("params") or {}).get("tvshowid")][
            0
        ]
        self.assertEqual(ask["sort"], {"order": "ascending", "method": "episode"})
        rules = ask["query_filter"]["and"]
        self.assertIn(actions._NO_SPECIALS, rules)
        self.assertIn(actions._UNWATCHED, rules)
        later = [r for r in rules if "or" in r][0]["or"]  # after S02E03
        self.assertEqual(later[0]["value"], "2")
        self.assertEqual(later[1]["and"][1]["value"], "3")

    def test_a_finished_show_gives_way_to_the_next_newest(self):
        calls = run(
            {
                "VideoLibrary.GetMovies": {"movies": [movie(1, "2026-12-14 20:00:00")]},
                "VideoLibrary.GetEpisodes": {
                    "episodes": [episode(9, "2026-12-15 20:00:00")]
                },
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"movieid": 1})

    def test_a_playing_video_comes_back_full_screen(self):
        calls = run({}, "resume_last", playing=True)
        self.assertEqual(calls.calls, [])

    def test_an_episode_stopped_early_plays_again(self):
        calls = run(
            {
                "VideoLibrary.GetEpisodes": {
                    "episodes": [episode(9, "2026-12-15", plays=0)]
                }
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"episodeid": 9})

    def test_a_playing_trailer_is_replaced_not_resumed(self):
        stamped = "plugin://trailer"
        trailer = {
            "Player.Filenameandpath": stamped,
            "Window(home).Property(trailer_file)": stamped,
        }
        calls = run(
            {"VideoLibrary.GetMovies": {"movies": [movie(1, "2026-12-15")]}},
            "resume_last",
            playing=True,
            trailer=trailer,
        )
        self.assertEqual(calls.opened(), {"movieid": 1})

    def test_a_finished_show_plays_nothing_and_says_so(self):
        calls = run(
            {"VideoLibrary.GetEpisodes": {"episodes": [episode(9, "2026-12-15")]}},
            "resume_last",
        )
        self.assertIsNone(calls.opened())
        self.assertEqual(calls.toasts, said(32253))

    def test_a_finished_show_gives_way_to_another_shows_next_episode(self):
        calls = run(
            {
                "VideoLibrary.GetEpisodes": {
                    "episodes": [
                        episode(9, "2026-12-15", show=7),  # the finale
                        episode(8, "2026-12-14", show=7),
                        episode(5, "2026-12-13", show=8),
                    ]
                },
                "VideoLibrary.GetEpisodes:8": {"episodes": [{"episodeid": 6}]},
            },
            "resume_last",
        )
        self.assertEqual(calls.opened(), {"episodeid": 6})
        limits = [k["limit"] for m, k in calls.calls if m.endswith("GetEpisodes")]
        self.assertIn(actions._PLAYED_EPISODES, limits)
        # Show 7 is asked about once, for its latest: after it, then from the start.
        asked = [k["params"]["tvshowid"] for _, k in calls.calls if k.get("params")]
        self.assertEqual(asked, [7, 7, 8])

    def test_an_episode_never_played_is_not_the_last(self):
        calls = run(
            {"VideoLibrary.GetEpisodes": {"episodes": [episode(9, "")]}}, "resume_last"
        )
        self.assertIsNone(calls.opened())
        self.assertEqual(calls.toasts, said(32253))

    def test_folders_reach_every_query(self):
        calls = run(
            {
                "VideoLibrary.GetEpisodes": {"episodes": [episode(9, "2026-12-15")]},
                "VideoLibrary.GetEpisodes:7": {"episodes": [{"episodeid": 10}]},
            },
            "resume_last",
            folders="/kids/",
        )
        for method in ("VideoLibrary.GetMovies", "VideoLibrary.GetEpisodes"):
            for rules in calls.rules(method):
                self.assertIn(KIDS, rules)


class PlayRandom(unittest.TestCase):
    def test_a_random_unwatched_movie_in_the_folders(self):
        calls = run(
            {"VideoLibrary.GetMovies": {"movies": [{"movieid": 4}]}},
            "play_random",
            folders="/kids/",
        )
        self.assertEqual(calls.opened(), {"movieid": 4})
        (method, ask), _ = calls.calls
        self.assertEqual((ask["sort"], ask["limit"]), ({"method": "random"}, 1))
        self.assertEqual(ask["query_filter"]["and"], [actions._UNWATCHED, KIDS])

    def test_hide_leaves_the_folders_out(self):
        calls = run({}, "play_random", folders="/kids/", folders_mode="hide")
        (rules,) = calls.rules("VideoLibrary.GetMovies")
        self.assertEqual(rules[1]["operator"], "doesnotcontain")

    def test_episodes_and_nothing_left(self):
        calls = run({}, "play_random", type="episode")
        self.assertEqual(calls.calls[0][0], "VideoLibrary.GetEpisodes")
        self.assertIsNone(calls.opened())
        self.assertEqual(calls.toasts, said(32254))

    def test_a_pick_plays_quietly(self):
        calls = run(
            {"VideoLibrary.GetMovies": {"movies": [{"movieid": 4}]}}, "play_random"
        )
        self.assertEqual(calls.toasts, [])


if __name__ == "__main__":
    unittest.main()
