"""
Offline checks for shared/profiles.py with Kodi stubbed: the other profiles are
published in Kodi's order without the current one, and a profile gone since the
last publish has its properties cleared; a profile's folder comes from profiles.xml,
and its kept copy of the outputs is put back whole or not at all; load_profile waits
out the code prompt, and undoes its holds only if the profile didn't load.
Run from the helper root: python tests/profiles_offline.py
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)

sys.path.insert(0, str(HELPER))
from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import profiles  # noqa: E402


class Window:
    """A Home window's properties, as a dict."""

    def __init__(self) -> None:
        self.props = {}

    def getProperty(self, key: str) -> str:
        return self.props.get(key, "")


def publish(names: list[str], current: str, window: Window) -> None:
    """Publish with Profiles.GetProfiles answering names, current logged in."""
    answer = {
        "result": {"profiles": [{"label": n, "thumbnail": f"{n}.png"} for n in names]}
    }

    def prop(key, value=False):
        if value:
            window.props[key] = value
        else:
            window.props.pop(key, None)

    with (
        patch.object(profiles, "json_call", return_value=answer),
        patch.object(profiles, "infolabel", return_value=current),
        patch.object(profiles, "home", return_value=window),
        patch.object(profiles, "window_property", side_effect=prop),
    ):
        profiles.publish_profiles()


class Publish(unittest.TestCase):
    def test_others_in_order_without_the_current_one(self):
        window = Window()
        publish(["Master user", "Ash", "Kids"], "Ash", window)
        self.assertEqual(
            window.props,
            {
                "other_profile.1.label": "Master user",
                "other_profile.1.thumb": "Master user.png",
                "other_profile.2.label": "Kids",
                "other_profile.2.thumb": "Kids.png",
            },
        )

    def test_a_profile_gone_is_cleared(self):
        window = Window()
        publish(["Master user", "Ash", "Kids", "Guest"], "Ash", window)
        publish(["Master user", "Ash"], "Ash", window)
        self.assertEqual(
            window.props,
            {
                "other_profile.1.label": "Master user",
                "other_profile.1.thumb": "Master user.png",
            },
        )


PROFILES_XML = """<profiles>
<profile><name>Master user</name><directory pathversion="1">special://masterprofile/</directory></profile>
<profile><name>Kids</name><directory pathversion="1">profiles/kids/</directory></profile>
</profiles>"""


class Outputs(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.master = self.root / "master"
        self.skin = self.root / "skin"
        self.master.mkdir()
        self.skin.mkdir()
        (self.master / "profiles.xml").write_text(PROFILES_XML)
        self.outputs = [self.skin / f"out{n}.xml" for n in range(3)]
        roots = {"special://masterprofile/": self.master, "special://skin/": self.skin}

        def translate(path):
            prefix = next(p for p in roots if path.startswith(p))
            return str(roots[prefix] / path.removeprefix(prefix))

        for target, value in (
            ("_outputs", lambda: self.outputs),
            ("skin_id", lambda folder: "skin.test"),
        ):
            patcher = patch.object(profiles, target, side_effect=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.object(profiles.xbmcvfs, "translatePath", side_effect=translate)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch(
            "resources.lib.builders.templates.cache_stamp", return_value="stamp"
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def kids_copies(self, stamp: str = "stamp") -> Path:
        """Kids's copies folder, its resolver cache stamped as given."""
        addon_data = self.master / "profiles/kids/addon_data" / profiles.ADDON_ID
        addon_data.mkdir(parents=True, exist_ok=True)
        cache = addon_data / Path(profiles.resolver_cache_path()).name
        cache.write_text(json.dumps({"stamp": stamp}))
        return profiles.copies_folder(addon_data)

    def test_folders(self):
        self.assertEqual(profiles.profile_folder("Master user"), self.master)
        self.assertEqual(profiles.profile_folder("Kids"), self.master / "profiles/kids")
        self.assertIsNone(profiles.profile_folder("Guest"))

    def test_a_failed_builds_outputs_are_put_back(self):
        for output in self.outputs:
            output.write_text("mine")
        with patch.object(profiles, "ADDONDATA", self.master):
            profiles.save_outputs()
            self.outputs[0].write_text("half a build")
            self.outputs[1].unlink()
            untouched = self.outputs[2].stat()
            profiles.put_back_outputs()
        self.assertEqual([o.read_text() for o in self.outputs], ["mine"] * 3)
        self.assertEqual(self.outputs[2].stat(), untouched)

    def test_save_then_restore(self):
        for n, output in enumerate(self.outputs):
            output.write_text(f"kids {n}")
        with patch.object(profiles, "ADDONDATA", self.kids_copies().parent):
            profiles.save_outputs()
        for output in self.outputs:
            output.write_text("master")
        with patch.object(profiles, "window_property") as prop:
            self.assertTrue(profiles.restore_outputs("Kids"))
        # Cleared first, then named only once every file is in.
        marks = [call(profiles.RESTORED), call(profiles.RESTORED, "Kids")]
        self.assertEqual(prop.mock_calls, marks)
        self.assertEqual(
            [o.read_text() for o in self.outputs], ["kids 0", "kids 1", "kids 2"]
        )
        self.assertEqual(
            sorted(p.name for p in self.skin.iterdir()), [o.name for o in self.outputs]
        )

    def test_no_longer_wanted_leaves_the_skin(self):
        for output in self.outputs:
            output.write_text("kids")
        with patch.object(profiles, "ADDONDATA", self.kids_copies().parent):
            profiles.save_outputs()
        for output in self.outputs:
            output.write_text("master")
        self.assertFalse(profiles.restore_outputs("Kids", lambda: False))
        self.assertEqual({o.read_text() for o in self.outputs}, {"master"})
        self.assertEqual(len(list(self.skin.iterdir())), 3)

    def test_only_stale_profiles_that_used_the_skin_are_built_ahead(self):
        copies = self.kids_copies("old")
        folder = copies.parent
        with (
            patch.object(profiles, "ADDONDATA", str(self.master / "addon_data")),
            patch("resources.lib.builders.build_elements.BuildElements") as build,
        ):
            profiles.prepare_profiles(lambda: False)
            build.assert_not_called()  # never used the skin
            copies.mkdir()
            Path(profiles.runtime_state_path(folder)).write_text("{}")
            profiles.prepare_profiles(lambda: True)
            build.assert_not_called()  # told to stop
            profiles.prepare_profiles(lambda: False)
            self.assertEqual(build.call_args.kwargs["folder"], folder)
            build.reset_mock()
            self.kids_copies()
            for output in self.outputs:
                (copies / output.name).write_text("kids")
            profiles.prepare_profiles(lambda: False)
            build.assert_not_called()  # current

    def test_a_partial_copy_is_not_restored(self):
        copies = self.kids_copies()
        copies.mkdir(parents=True)
        (copies / self.outputs[0].name).write_text("kids")
        for output in self.outputs:
            output.write_text("master")
        self.assertFalse(profiles.restore_outputs("Kids"))
        self.assertFalse(profiles.restore_outputs("Guest"))

    def test_a_copy_from_another_build_is_not_restored(self):
        for output in self.outputs:
            output.write_text("kids")
        with patch.object(profiles, "ADDONDATA", self.kids_copies("old").parent):
            profiles.save_outputs()
        for output in self.outputs:
            output.write_text("master")
        self.assertFalse(profiles.restore_outputs("Kids"))
        self.assertEqual({o.read_text() for o in self.outputs}, {"master"})
        self.assertEqual({o.read_text() for o in self.outputs}, {"master"})


class LoadProfile(unittest.TestCase):
    """
    Kodi's side: each poll is a frame; the prompt stays up for some of them. A load
    then stops services for some more, running builtins but drawing no frame, and a
    condition keeps its answer, one per window, until a frame ends.
    """

    def switch(
        self, loads: bool, restored: bool = True, stopping: int = 5
    ) -> tuple[dict, Mock]:
        """
        Switch from Ash to Kids behind a two-frame prompt; the properties left.

        :param stopping: Polls the load takes to stop the services.
        """
        window = Window()
        window.props["splash_held"] = "Kids"
        prompt = iter([True, True])
        window_open = {"id": "home"}
        profile = {"name": "Ash"}
        frames, self.drawn, self.nudged = {"ended": 0}, None, None
        polls = iter(range(stopping if loads else 0))
        answers = {}

        def builtin(command):
            if command.startswith("SetProperty(helper_load_token,"):
                window.props["helper_load_token"] = command.split(",")[1]
            elif command.startswith("LoadProfile("):
                window_open["id"] = "prompt"
                self.drawn = frames["ended"]
            elif command.startswith("RunScript("):
                self.nudged = command

        def ask(text):
            if text == "System.HasVisibleModalDialog":
                return window_open["id"] == "prompt"
            token = window.props.get("helper_load_token")
            key = window_open["id"], text
            return answers.setdefault(key, bool(token) and f",{token})" in text)

        def poll(_):
            if self.drawn is None:
                frames["ended"] += 1
                answers.clear()
            elif next(prompt, False):
                answers.clear()
            elif window_open["id"] == "prompt":
                # The load, if any, starts as the prompt closes, with no frame between.
                window_open["id"] = "home"
            elif next(polls, None) is None:
                answers.clear()
                if loads:
                    profile["name"] = "Kids"
            return False

        def prop(key, value=False):
            if value:
                window.props[key] = value
            else:
                window.props.pop(key, None)

        monitor = Mock(**{"waitForAbort.side_effect": poll})
        monitor.abortRequested.return_value = False
        with (
            patch.object(actions, "home", return_value=window),
            patch.object(actions, "window_property", side_effect=prop),
            patch.object(actions, "condition", side_effect=ask),
            patch.object(actions, "infolabel", side_effect=lambda _: profile["name"]),
            patch.object(actions, "skin_uses_builder", return_value=True),
            patch.object(
                actions, "json_call", return_value={"result": {"value": 9778}}
            ),
            patch.object(actions.xbmc, "executebuiltin", side_effect=builtin),
            patch.object(actions.xbmc, "Monitor", return_value=monitor, create=True),
            patch("resources.lib.art.slideshow.clear_slides"),
            patch.object(profiles, "restore_outputs", return_value=restored) as restore,
        ):
            actions.load_profile(held="splash_held")
        return window.props, restore

    def test_a_load_keeps_the_holds_for_the_new_profile(self):
        props, restore = self.switch(loads=True)
        self.assertEqual(props, {"splash_held": "Kids", profiles.SWITCHING: "true"})
        restore.assert_called_once_with("Kids")

    def test_the_cover_is_drawn_and_the_event_server_nudged_before_the_load(self):
        self.switch(loads=True)
        self.assertGreaterEqual(self.drawn, 2)
        self.assertEqual(self.nudged, f"RunScript({actions.NUDGE},9778)")

    def test_a_cancelled_code_puts_everything_back(self):
        props, restore = self.switch(loads=False)
        self.assertEqual(props, {})
        self.assertEqual(restore.mock_calls, [call("Kids"), call("Ash")])

    def test_a_cancelled_code_with_no_copies_restores_nothing(self):
        props, restore = self.switch(loads=False, restored=False)
        self.assertEqual(props, {})
        restore.assert_called_once_with("Kids")


if __name__ == "__main__":
    unittest.main()
