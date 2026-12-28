"""
Offline checks for the wizard (script/wizard.py and its actions), Kodi stubbed:
steps run in order, a false condition skips one; each answer runs its own entries,
Back runs on_back alone; an exit or the helper's reload closing a dialog (a No) ends
it, a real answer meanwhile still counts; a step waits out a reload that is under way
(an exit then asks nothing), so a real No after it counts; end stops; a step
with no buttons is an OK
dialog; labels and focus reach yesnocustom; a select step fills its pick into its
entries, preselects the current value and backs out like Back; an entry's condition gates it; wait
polls the plugin's dialogs; a settings window entry that changed something counts
earlier changes as built; a false when asks nothing; the progress counts a group
once and a step that turns true; a tag asks its intro and its own steps, counted alone,
and a full run no intro; one wizard at a time, one still loading waited for;
the action rebuilds, before the guard clears, after a change unless an editor is open; clash_answer hands the service its answer; input_setting
writes a trimmed entry and ignores an empty one.
Run from the helper root: python tests/wizard_offline.py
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
xbmcgui = sys.modules["xbmcgui"]
xbmcgui.DLG_YESNO_NO_BTN, xbmcgui.DLG_YESNO_YES_BTN = 10, 11
xbmcgui.DLG_YESNO_CUSTOM_BTN = 12
ABORT = []  # non-empty: Kodi is exiting
sys.modules["xbmc"].Monitor = type(
    "Monitor",
    (),
    {
        "waitForAbort": lambda self, secs: False,
        "abortRequested": lambda self: bool(ABORT),
    },
)
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions, wizard  # noqa: E402

ENTRY = {"type": "custom", "action": "Notification(a,b)"}


class Manager:
    """A runtime state the entries change through ``state``."""

    def __init__(self, state: dict):
        self.state = state
        self.runtime_state = dict(state)

    def reload_state(self) -> None:
        self.runtime_state = dict(self.state)


class Wizard(unittest.TestCase):
    def setUp(self):
        self.state = {"a": 1}
        self.true = set()
        self.reloading = ""
        ABORT.clear()
        self.dialog = Mock()
        self.ran = []
        self.effect = lambda entry: None
        for target, name, value in (
            (wizard, "condition", lambda text: text in self.true),
            (wizard, "infolabel", lambda label: self.reloading),
            (wizard, "expand_localize", lambda text: text.upper()),
            (wizard.xbmcgui, "Dialog", self.dialog),
            (wizard.RuntimeStateManager, "from_templates", self.manager),
            (wizard, "ENTRIES", {"custom": self.run_entry}),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_entry(self, entry: dict) -> None:
        self.ran.append(entry)
        self.effect(entry)

    def manager(self) -> Manager:
        return Manager(self.state)

    def answer(self, *results: int) -> None:
        self.dialog.return_value.yesnocustom.side_effect = results

    def write(self, steps: list, **keys) -> str:
        path = STAGE / "wizard.json"
        path.write_text(json.dumps({"steps": steps} | keys))
        return str(path)

    def step(self, **keys) -> dict:
        entries = {
            f"on_{answer}": [{**ENTRY, "action": answer}]
            for answer in ("no", "yes", "custom", "back")
        }
        return {"no": "n", "yes": "y"} | entries | keys

    def actions(self) -> list:
        return [entry["action"] for entry in self.ran]

    def test_each_answer_runs_its_own_entries_and_back_its_own(self):
        self.answer(0, 1, 2, -1)
        wizard.run(self.write([self.step()] * 4))
        self.assertEqual(self.actions(), ["no", "yes", "custom", "back"])

    def test_a_false_condition_skips_the_step(self):
        self.answer(1)
        wizard.run(self.write([self.step(condition="c"), self.step(heading="x")]))
        self.dialog.return_value.yesnocustom.assert_called_once()
        self.assertEqual(self.actions(), ["yes"])

    def test_end_stops_after_its_entries(self):
        self.answer(0)
        wizard.run(self.write([self.step(end=["no", "back"]), self.step()]))
        self.assertEqual(self.actions(), ["no"])

    def test_labels_and_focus_reach_the_dialog(self):
        self.answer(1)
        wizard.run(
            self.write([self.step(heading="h", message="m", custom="c", focus="yes")])
        )
        self.dialog.return_value.yesnocustom.assert_called_once_with(
            "H", "M", "C", "N", "Y", defaultbutton=11
        )

    def test_no_buttons_is_an_ok_dialog_answered_yes(self):
        wizard.run(self.write([{"heading": "h", "on_yes": [ENTRY]}]))
        self.dialog.return_value.ok.assert_called_once_with("H", "")
        self.assertEqual(self.ran, [ENTRY])

    def test_an_entrys_condition_gates_it(self):
        self.answer(1, 1)
        self.true.add("on")
        gated = [{**ENTRY, "condition": "off"}, {**ENTRY, "condition": "on"}]
        wizard.run(self.write([self.step(on_yes=gated)]))
        self.assertEqual(self.ran, gated[1:])

    def test_a_change_is_reported(self):
        self.answer(1)
        self.effect = lambda entry: self.state.update(a=2)
        self.assertTrue(wizard.run(self.write([self.step()])))

    def test_no_change_is_reported_as_none(self):
        self.answer(1)
        self.assertFalse(wizard.run(self.write([self.step()])))

    def test_a_settings_window_that_changes_something_builds_what_came_before(self):
        self.answer(1, 1)
        editor = {"type": "custom", "action": "dynamic_settings_window"}
        changes = iter((2, 3))
        self.effect = lambda entry: self.state.update(a=next(changes))
        steps = [self.step(on_yes=[ENTRY]), self.step(on_yes=[editor])]
        self.assertFalse(wizard.run(self.write(steps)))

    def test_a_settings_window_closed_unchanged_leaves_earlier_changes_to_build(self):
        self.answer(1, 1)
        editor = {"type": "custom", "action": "dynamic_settings_window"}
        self.effect = lambda entry: entry == ENTRY and self.state.update(a=2)
        steps = [self.step(on_yes=[ENTRY]), self.step(on_yes=[editor])]
        self.assertTrue(wizard.run(self.write(steps)))

    def reload_then(self, result: int):
        """A dialog answer that comes with the helper's reload starting."""

        def answer(*args, **kwargs):
            self.reloading = "reload"
            return result

        return answer

    def test_a_reload_closing_the_dialog_ends_it_without_its_entries(self):
        self.dialog.return_value.yesnocustom.side_effect = self.reload_then(0)
        wizard.run(self.write([self.step(), self.step()]))
        self.assertEqual(self.ran, [])
        self.dialog.return_value.yesnocustom.assert_called_once()

    def test_a_real_answer_during_a_reload_still_counts(self):
        self.dialog.return_value.yesnocustom.side_effect = self.reload_then(1)
        wizard.run(self.write([self.step()]))
        self.assertEqual(self.actions(), ["yes"])

    def test_a_step_waits_out_a_reload_so_a_real_no_counts(self):
        self.answer(0)
        self.reloading, waits = "reload", []

        def wait(monitor, secs):
            waits.append(secs)
            if len(waits) == 3:  # the skin's reload splash clears it
                self.reloading = ""
            return False

        with patch.object(sys.modules["xbmc"].Monitor, "waitForAbort", wait):
            wizard.run(self.write([self.step()]))
        self.assertEqual(waits[:3], [0.1] * 3)
        self.assertEqual(self.actions(), ["no"])

    def test_an_exit_while_waiting_out_a_reload_asks_nothing(self):
        self.reloading = "reload"
        with patch.object(
            sys.modules["xbmc"].Monitor, "waitForAbort", lambda self, secs: True
        ):
            self.assertFalse(wizard.run(self.write([self.step()])))
        self.dialog.return_value.yesnocustom.assert_not_called()

    def test_an_exit_ends_it_and_reports_no_change(self):
        self.answer(1)
        self.effect = lambda entry: self.state.update(a=2)
        self.dialog.return_value.yesnocustom.side_effect = (
            lambda *a, **k: ABORT.append(1) or 0
        )
        self.assertFalse(wizard.run(self.write([self.step()])))
        self.assertEqual(self.ran, [])

    def select(self, **keys) -> dict:
        set_value = {**ENTRY, "action": "set", "kwargs": {"value": "{value}"}}
        options = {"BBFC": "uk", "MPAA": "us", "FSK": "de"}
        return {"heading": "h", "options": options, "on_select": [set_value]} | keys

    def test_a_select_runs_its_entries_with_the_pick_on_the_current_value(self):
        self.dialog.return_value.select.return_value = 2
        labels = {"Skin.String(rating_system)": "MPAA"}
        with patch.object(wizard, "infolabel", lambda label: labels.get(label, "")):
            wizard.run(self.write([self.select(current="Skin.String(rating_system)")]))
        self.dialog.return_value.select.assert_called_once_with(
            "H", ["UK", "US", "DE"], preselect=1
        )
        self.assertEqual(
            self.ran, [{**ENTRY, "action": "set", "kwargs": {"value": "FSK"}}]
        )

    def test_a_select_backed_out_of_runs_on_back_alone(self):
        self.dialog.return_value.select.return_value = -1
        wizard.run(self.write([self.select(on_back=[ENTRY])]))
        self.assertEqual(self.ran, [ENTRY])

    def test_a_reload_closing_a_select_ends_it(self):
        self.dialog.return_value.select.side_effect = self.reload_then(-1)
        wizard.run(self.write([self.select(on_back=[ENTRY]), self.step()]))
        self.assertEqual(self.ran, [])
        self.dialog.return_value.yesnocustom.assert_not_called()

    def test_wait_polls_until_the_dialogs_over_the_window_beneath_close(self):
        # The settings window (10001) for three polls, the sign-in for two, then gone.
        tops = iter([10001] * 3 + [13000] * 2 + [10001] * 20)
        with patch.object(wizard.xbmcgui, "getCurrentWindowDialogId", tops.__next__):
            wizard._await_dialogs(10001)
        self.assertEqual(len(list(tops)), 20 - wizard.QUIET_POLLS)

    def test_wait_gives_up_when_nothing_opens(self):
        tops = Mock(return_value=9999)
        with patch.object(wizard.xbmcgui, "getCurrentWindowDialogId", tops):
            wizard._await_dialogs(9999)
        self.assertEqual(tops.call_count, wizard.APPEAR_POLLS)

    def test_a_waited_entry_measures_beneath_once_the_yes_no_has_gone(self):
        # The yes/no closing (read after the answer), then the entry's own read.
        tops = iter([10100] * 2 + [9999] * 2 + [13000] + [9999] * 20)
        wait = {**ENTRY, "wait": True}
        self.answer(1)
        with patch.object(wizard.xbmcgui, "getCurrentWindowDialogId", tops.__next__):
            wizard.run(self.write([self.step(on_yes=[wait])]))
        self.assertEqual(self.ran, [wait])
        self.assertEqual(len(list(tops)), 20 - wizard.QUIET_POLLS)

    def test_a_false_when_asks_nothing(self):
        from resources.lib.shared.settle import WIZARD

        wizard.home().clearProperty(WIZARD)
        self.assertFalse(wizard.run(self.write([self.step()]), when="w"))
        self.dialog.return_value.yesnocustom.assert_not_called()
        self.assertEqual(wizard.home().getProperty(WIZARD), "")
        self.true.add("w")
        self.answer(1)
        wizard.run(self.write([self.step()]), when="w")
        self.assertEqual(wizard.home().getProperty(WIZARD), "asking")

    def test_progress_counts_groups_once_and_steps_that_turn_true(self):
        seen = []

        def answer(*args, **kwargs):
            window = wizard.home()
            seen.append(
                "|".join(
                    window.getProperty(name)
                    for name in (wizard.PROGRESS, wizard.STEP, wizard.STEPS)
                )
            )
            return 1

        self.dialog.return_value.yesnocustom.side_effect = answer
        self.effect = lambda entry: self.true.add("installed")
        steps = [
            self.step(counted=False),
            self.step(group="yt"),
            self.step(group="yt", condition="installed"),
            self.step(),
            self.step(condition="never"),
            self.step(counted=False),
        ]
        with patch.object(wizard, "expand_localize", lambda text: text):
            wizard.run(self.write(steps, progress="{step}/{steps}"))
        self.assertEqual(seen, ["||", "1/2|1|2", "1/2|1|2", "2/2|2|2", "||"])

    def test_a_tag_asks_its_intro_and_steps_and_a_full_run_no_intro(self):
        steps = [
            self.step(heading="all"),
            self.step(heading="a", tag="music"),
            self.step(heading="b", tag="music", condition="never"),
            self.step(heading="c", tag="music"),
            self.step(heading="other", tag="video"),
        ]
        intros = {"music": [self.step(heading="intro", counted=False)]}
        path = self.write(steps, intros=intros, progress="{step}/{steps}")
        seen = []

        def answer(heading: str, *args, **kwargs) -> int:
            seen.append(f"{heading} {wizard.home().getProperty(wizard.PROGRESS)}")
            return 1

        self.dialog.return_value.yesnocustom.side_effect = answer
        for tag, asked in (
            ("music", ["intro ", "a 1/2", "c 2/2"]),
            ("video", ["other 1/1"]),
            ("", ["all 1/4", "a 2/4", "c 3/4", "other 4/4"]),
            ("missing", []),
        ):
            seen.clear()
            with self.subTest(tag=tag), patch.object(
                wizard, "expand_localize", lambda text: text
            ):
                wizard.run(path, tag=tag)
                self.assertEqual(seen, asked)

    def test_a_translation_with_a_broken_brace_still_runs(self):
        self.answer(1)
        with patch.object(wizard, "expand_localize", lambda text: text):
            wizard.run(self.write([self.step()], progress="Step {step"))
        self.dialog.return_value.yesnocustom.assert_called_once()

    def test_entries_run_with_the_step_cleared(self):
        during = []
        self.effect = lambda entry: during.append(
            [wizard.home().getProperty(n) for n in (wizard.PROGRESS, wizard.STEP)]
        )
        self.answer(1)
        with patch.object(wizard, "expand_localize", lambda text: text):
            wizard.run(self.write([self.step()], progress="{step}/{steps}"))
        self.assertEqual(during, [["", ""]])

    def test_no_progress_label_publishes_nothing(self):
        seen = []
        self.dialog.return_value.yesnocustom.side_effect = (
            lambda *a, **k: seen.append(wizard.home().getProperty(wizard.PROGRESS)) or 1
        )
        wizard.run(self.write([self.step(), self.step()]))
        self.assertEqual(seen, ["", ""])


class Actions(unittest.TestCase):
    def setUp(self):
        self.editor = ""
        for target, name, value in (
            (actions, "infolabel", lambda label: self.editor),
            (actions, "_rebuild", Mock(return_value=True)),
            (actions, "_reload_skin", Mock()),
            (actions, "window_property", Mock()),
        ):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_change_rebuilds_and_reloads(self):
        with patch.object(wizard, "run", return_value=True):
            actions.wizard(file="w.json")
        actions._reload_skin.assert_called_once()

    def test_the_tag_reaches_the_run(self):
        with patch.object(wizard, "run", return_value=False) as run:
            actions.wizard(file="w.json", when="c", tag="music")
        self.assertEqual(run.call_args.args[1:], ("c", "music"))

    def test_an_unwritten_build_clears_the_cover_instead(self):
        actions._rebuild.return_value = False
        with patch.object(wizard, "run", return_value=True):
            actions.wizard(file="w.json")
        actions._reload_skin.assert_not_called()
        actions.window_property.assert_called_once_with("helper_reloading")

    def test_one_wizard_at_a_time_and_the_guard_is_cleared(self):
        from resources.lib.shared.settle import WIZARD

        window = actions.home()
        window.setProperty(WIZARD, "true")
        with patch.object(wizard, "run") as run:
            actions.wizard(file="w.json")
        run.assert_not_called()
        window.clearProperty(WIZARD)
        with patch.object(
            wizard,
            "run",
            side_effect=lambda path, when, tag: window.getProperty(WIZARD) == "loading",
        ):
            actions.wizard(file="w.json")
        actions._reload_skin.assert_called_once()
        self.assertEqual(window.getProperty(WIZARD), "")

    def test_a_wizard_still_loading_is_waited_for(self):
        from resources.lib.shared.settle import WIZARD

        window = actions.home()
        window.setProperty(WIZARD, "loading")
        monitor = Mock()
        monitor.return_value.waitForAbort.side_effect = lambda secs: bool(
            window.clearProperty(WIZARD)
        )
        with patch.object(actions.xbmc, "Monitor", monitor), patch.object(
            wizard, "run", return_value=False
        ) as run:
            actions.wizard(file="w.json")
        run.assert_called_once()

    def test_the_rebuild_runs_before_the_guard_clears(self):
        from resources.lib.shared.settle import WIZARD

        window = actions.home()
        actions._rebuild.side_effect = lambda: window.getProperty(WIZARD) != ""
        with patch.object(wizard, "run", return_value=True):
            actions.wizard(file="w.json")
        actions._reload_skin.assert_called_once()
        self.assertEqual(window.getProperty(WIZARD), "")

    def test_an_open_editor_rebuilds_on_its_own_close(self):
        self.editor = "copaceticsettings"
        with patch.object(wizard, "run", return_value=True):
            actions.wizard(file="w.json")
        actions._rebuild.assert_not_called()

    def test_clash_answer_hands_the_service_its_answer(self):
        from resources.lib.service import clashes

        with patch.object(clashes, "notify") as notify:
            actions.clash_answer(id="service.upnext", off="true")
            actions.clash_answer(id="service.upnext", off="false")
        self.assertEqual(
            notify.call_args_list,
            [
                call(clashes.ANSWERS, {"service.upnext": True}),
                call(clashes.ANSWERS, {"service.upnext": False}),
            ],
        )

    def test_input_setting_writes_a_trimmed_entry_and_ignores_an_empty_one(self):
        addon = Mock()
        addon.getSetting.return_value = "old"
        dialog = Mock()
        dialog.return_value.input.side_effect = [" new ", "  "]
        with patch.object(actions.xbmcaddon, "Addon", return_value=addon), patch.object(
            actions.xbmcgui, "Dialog", dialog
        ):
            actions.input_setting(id="a", setting="token", heading="Token")
            actions.input_setting(id="a", setting="token", heading="Token")
        dialog.return_value.input.assert_called_with("Token", "old")
        addon.setSetting.assert_called_once_with("token", "new")


if __name__ == "__main__":
    unittest.main()
