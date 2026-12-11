"""
Offline checks for the info dialog's rail reset (script/actions.py rails_reset) on
fake rails: an unfocused rail resting past its first item goes back to it once its
items land; the match rail goes to its item with dbid wherever it lands, to its first
item when none has it, also when focused while it fetched or before the first poll
saw it (once); a rail focused after that, a re-list included, is left from then on;
no condition names the dbid. Run from the helper root:
python tests/rails_reset_offline.py
"""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; a test that calls one patches it
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402
from resources.lib.shared import utilities  # noqa: E402

DIALOG = 12003


class Rail:
    """A container's items (their DBIDs), selected index, focus and fetch."""

    def __init__(self, items=(), current=0, focused=False, updating=False):
        self.items, self.current = list(items), current
        self.focused, self.updating = focused, updating


class RailsResetTest(unittest.TestCase):
    """Rails by id in self.rails; each selectItem in self.selects; self.ticks[n]
    runs before poll n, as Kodi's GUI thread would change the rails meanwhile."""

    def setUp(self):
        self.rails, self.selects, self.ticks, self.poll = {}, [], {}, 0
        window = mock.Mock(getControl=self.control)
        monitor = mock.Mock(waitForAbort=self.wait)
        for target, name, value in (
            (actions, "condition", self.condition),
            (actions, "infolabel", self.infolabel),
            (utilities, "infolabel", self.infolabel),
            (actions, "topmost_window_id", lambda: DIALOG),
            (actions.xbmcgui, "Window", lambda window_id: window),
            (actions.xbmc, "Monitor", lambda: monitor),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def wait(self, seconds):
        self.poll += 1
        self.ticks.get(self.poll, lambda: None)()
        return False

    def control(self, control_id):
        rail = self.rails[str(control_id)]

        def select(item):
            self.selects.append((str(control_id), item))
            if 0 <= item < len(rail.items):  # Kodi: only in range
                rail.current = item

        return mock.Mock(selectItem=select)

    def atom(self, text):
        if text.startswith("!"):
            return not self.atom(text[1:])
        if re.fullmatch(r"Window\.Is(Active|Visible)\(\d+\)", text):
            return text.endswith(f"({DIALOG})")
        if found := re.fullmatch(r"Control\.HasFocus\((\d+)\)", text):
            return self.rails[found[1]].focused
        if found := re.fullmatch(r"Container\((\d+)\)\.IsUpdating", text):
            return self.rails[found[1]].updating
        if found := re.fullmatch(
            r"Integer\.IsGreater\(Container\((\d+)\)\.(CurrentItem|NumItems),(\d+)\)",
            text,
        ):
            rail = self.rails[found[1]]
            value = len(rail.items)
            if found[2] == "CurrentItem":
                value = rail.current + 1 if rail.items else 0
            return value > int(found[3])
        raise AssertionError(f"unknown condition {text}")

    def condition(self, text):
        self.assertNotIn("115", text)  # Kodi keeps every condition until a reload
        return all(self.atom(part) for part in text.split(" + "))

    def infolabel(self, label):
        if label == f"Window({DIALOG}).Property(info_key)":
            return "episode:115"
        if found := re.fullmatch(r"Container\((\d+)\)\.ListItem\.DBID", label):
            rail = self.rails[found[1]]
            return rail.items[rail.current] if rail.items else ""
        if found := re.fullmatch(r"Container\((\d+)\)\.NumItems", label):
            return str(len(self.rails[found[1]].items))
        if found := re.fullmatch(
            r"Container\((\d+)\)\.ListItemAbsolute\((\d+)\)\.DBID", label
        ):
            return self.rails[found[1]].items[int(found[2])]
        raise AssertionError(f"unknown infolabel {label}")

    def season(self, current=0, **kwargs):
        """A season of 24 episodes, DBIDs 101 to 124."""
        return Rail([str(dbid) for dbid in range(101, 125)], current, **kwargs)

    def test_rail_back_to_first(self):
        self.rails.update(
            {"3201": Rail(["7", "8", "9"], 2), "3202": Rail(["1", "2"], 0)}
        )
        actions.rails_reset(ids="3201|3202")
        self.assertEqual(self.selects, [("3201", 0)])

    def test_match_opens_on_its_item(self):
        # far along a long season: off the rail's first page
        self.rails.update({"3200": self.season(), "3201": Rail(["7", "8"], 1)})
        actions.rails_reset(ids="3200|3201", match="3200", dbid="115")
        self.assertEqual(sorted(self.selects), [("3200", 14), ("3201", 0)])
        self.assertEqual(self.rails["3200"].current, 14)

    def test_match_already_there(self):
        self.rails["3200"] = Rail(["115", "116"], 0)
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [])

    def test_match_waits_for_its_items(self):
        # the last item's list, then a fetch: Kodi keeps the old index into the new list
        self.rails["3200"] = Rail(["201", "202", "203"], 2)

        def fetch():
            self.rails["3200"].updating = True

        def land():
            self.rails["3200"] = self.season(current=2)

        self.ticks.update({2: fetch, 4: land})
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        # the old list has no 115: its first item, then 115 once the season lands
        self.assertEqual(self.selects, [("3200", 0), ("3200", 14)])

    def test_match_follows_a_new_list(self):
        # a later swap of its list after the select (a library update re-lists it)
        self.rails["3200"] = self.season()

        def relist():  # a special listed first: the kept index is one item early
            self.rails["3200"] = self.season(current=14)
            self.rails["3200"].items.insert(0, "100")

        self.ticks[10] = relist
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 14), ("3200", 15)])

    def test_match_not_listed_goes_to_first(self):
        self.rails["3200"] = Rail(["101", "102", "103"], 2)
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 0)])

    def test_match_not_listed_left_on_first(self):
        self.rails["3200"] = Rail(["101", "102"], 0)
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [])

    def test_empty_match_rail_left(self):
        self.rails["3200"] = Rail()
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [])

    def test_focused_rail_left_from_then_on(self):
        self.rails["3201"] = Rail(["7", "8", "9"], 2, focused=True)

        def leave():  # the user moves along, then away
            self.rails["3201"].current, self.rails["3201"].focused = 1, False

        self.ticks[5] = leave
        actions.rails_reset(ids="3201")
        self.assertEqual(self.selects, [])

    def test_match_landed_and_focused_before_the_first_poll(self):
        # a local season lands before the script's first poll, focused meanwhile
        # (the dialog opens on the tabs, so the user moved there): moved once, left
        self.rails["3200"] = self.season(6, focused=True)
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 14)])
        self.assertEqual(self.poll, 1)

    def test_match_relist_keeps_the_users_moves(self):
        # landed unfocused; a library update re-lists it, the user focuses and moves
        # meanwhile, and Kodi follows item 18 by path: never snapped back
        self.rails["3200"] = self.season()

        def relist():
            self.rails["3200"].updating = True

        def focus_move():
            self.rails["3200"].focused, self.rails["3200"].current = True, 18

        def land():
            self.rails["3200"].updating = False

        self.ticks.update({5: relist, 6: focus_move, 8: land})
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 14)])
        self.assertEqual(self.rails["3200"].current, 18)

    def test_match_focused_while_fetching(self):
        # Down from the tabs lands on the fetching rail; the season lands at index 0
        for current in (0, 6):  # a fresh dialog, a kept one's last index
            with self.subTest(current=current):
                self.selects.clear()
                self.poll, self.rails["3200"] = 0, Rail(focused=True, updating=True)

                def land(current=current):
                    self.rails["3200"] = self.season(current, focused=True)

                self.ticks[3] = land
                actions.rails_reset(ids="3200", match="3200", dbid="115")
                self.assertEqual(self.selects, [("3200", 14)])
                self.assertEqual(self.poll, 3)  # then left: the run ends

    def test_match_focused_while_fetching_then_left(self):
        # focused while fetching, left before it lands: as an unfocused rail
        self.rails["3200"] = Rail(focused=True, updating=True)

        def leave():
            self.rails["3200"].focused = False

        def land():
            self.rails["3200"] = self.season()

        self.ticks.update({2: leave, 4: land})
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 14)])

    def test_match_focused_on_its_item_left(self):
        self.rails["3200"] = Rail(updating=True)

        def land():  # the season lands unfocused and goes to 115
            self.rails["3200"] = self.season()

        def focus():  # then focused and moved: never snapped back
            self.rails["3200"].focused, self.rails["3200"].current = True, 16

        self.ticks.update({2: land, 4: focus})
        actions.rails_reset(ids="3200", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3200", 14)])
        self.assertEqual(self.rails["3200"].current, 16)

    def test_match_not_shown_ignored(self):
        self.rails["3201"] = Rail(["114", "115"], 1)
        actions.rails_reset(ids="3201", match="3200", dbid="115")
        self.assertEqual(self.selects, [("3201", 0)])


if __name__ == "__main__":
    unittest.main()
