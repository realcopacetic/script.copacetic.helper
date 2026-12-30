"""
Offline checks for the builders' loop passes (resources/lib/builders/modules.py): an
item's ``also`` metadata gives a pass more per row, its fields over the item's, so
one settings entry feeds a second window's names: static and dynamic mappings,
expressions (append, assign, the inverted fallback) and variables; an item without
it keeps its one pass. And for a skin mirror (builders/runtime.py): a new mirrored
field's config default reaches its skin setting when the runtime state is checked,
on a fresh state and on a saved row that never held the field; a saved value wins.
A rendered condition loses every identity true, a run of them closing it too. A
build reuses the last build's template groups (builders/build_elements.py) whose
mapping's rows are unchanged, writing what a cold build writes; a group whose filter
asked Kodi is built every time; after a build another one's writes overtook, the
resolver cache reads stale and the next build writes its outputs again. A group
reaching a dynamic mapping's row (``{@rows:a.size}``) is rebuilt when that row changes;
a field no template names (a setting only the skin reads) rebuilds nothing. The
code stamp that lets a build reuse them covers every module it imports, by content.
A profile with no last build, or one other code made, starts from the one the skin
ships, if this code made it.
An unknown token stops the build, naming the template; ``{name?}`` empties instead.
A value holding braces (a plugin path with JSON) builds as written, through filters.
A row whose item a skin update removed is skipped, and the rows after it close up;
an added custom row stays.
``parent_instance`` counts a row's earlier siblings under the same parent.
Run from the helper root: python tests/builder_offline.py
"""

import ast
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE / "addon_data", verbose=False)
(STAGE / "addon.xml").write_text('<addon id="skin.test" />')
sys.path.insert(0, str(HELPER))

from resources.lib.builders import build_elements, runtime  # noqa: E402
from resources.lib.builders.build_elements import (  # noqa: E402
    BuildElements,
    BuildStopped,
    adopt_factory_pieces,
    code_stamp,
    output_digests,
)
from resources.lib.builders.logic import RuleEngine  # noqa: E402
from resources.lib.builders.modules import (  # noqa: E402
    ExpressionsBuilder,
    VariablesBuilder,
    elide_true,
    fold_constants,
)
from resources.lib.builders.substitution import TokenError  # noqa: E402
from resources.lib.builders.templates import cache_is_current  # noqa: E402
from resources.lib.shared.utilities import (  # noqa: E402
    ADDONDATA,
    FACTORY_PIECES,
    build_pieces_path,
    resolver_cache_path,
    runtime_state_path,
)

AKL = "String.StartsWith(Container.FolderPath,plugin://plugin.program.akl)"
TYPES = {
    "mode": "dynamic",
    "items": ["program_addons", "games"],
    "placeholders": {"key": "content_type"},
    "metadata": {
        "program_addons": {"window": "programs", "match": "Container.Content(addons)"},
        "games": {
            "window": "games",
            "match": "String.StartsWith(Container.FolderPath,plugin://)",
            "also": [{"window": "programs", "match": AKL}],
        },
    },
}
ROWS = [
    {"mapping_item": "program_addons", "layout": "list"},
    {"mapping_item": "games", "layout": "grid"},
]
VISIBLE = {
    "items": ["list", "grid"],
    "rules": [
        {"condition": "equals({layout}, {item})", "type": "append", "value": "{match}"}
    ],
    "fallback_key": "window",
    "fallbacks": {"*": {"target_item": "list", "value": "invert()"}},
}
INCLUDE = {
    "items": ["list", "grid"],
    "rules": [
        {"condition": "equals({layout}, {item})", "type": "assign", "value": "true"}
    ],
}


class State:
    """The runtime manager's two reads, over ROWS."""

    def live_rows(self, mapping):
        return list(enumerate(ROWS))

    def resolved_entry(self, mapping, index):
        return ROWS[index]


class OneRow:
    """The runtime manager's two reads, over one row."""

    def __init__(self, row):
        self.row = row

    def live_rows(self, mapping):
        return [(0, self.row)]

    def resolved_entry(self, mapping, index):
        return self.row


def built(builder, mapping, name, template):
    """One template's output, by name."""
    made = builder("content_types", mapping, State(), registry={})
    return {k: v for d in made.process_elements(name, template) for k, v in d.items()}


class Also(unittest.TestCase):
    def test_entry_feeds_both_windows(self):
        visible = built(
            ExpressionsBuilder, TYPES, "layout_{item}_visible_{window}", VISIBLE
        )
        self.assertEqual(
            visible,
            {
                "layout_list_visible_programs": f"![{AKL}]",
                "layout_grid_visible_programs": AKL,
                "layout_list_visible_games": f"![{TYPES['metadata']['games']['match']}]",
                "layout_grid_visible_games": TYPES["metadata"]["games"]["match"],
            },
        )

    def test_assign_fires_for_the_second_window(self):
        include = built(
            ExpressionsBuilder, TYPES, "layout_{item}_include_{window}", INCLUDE
        )
        self.assertEqual(include["layout_grid_include_programs"], "true")
        self.assertEqual(include["layout_grid_include_games"], "true")
        self.assertEqual(include["layout_list_include_games"], "false")

    def test_variable_gains_a_row_with_the_entrys_index(self):
        template = {
            "index": {"start": 1},
            "values": [
                {
                    "condition": "Window.Is({window}) + {match}",
                    "value": "{content_type} {index}",
                }
            ],
        }
        rows = built(VariablesBuilder, TYPES, "focus_item", template)["focus_item"]
        self.assertEqual(
            [(row["condition"].split(" + ")[0], row["value"]) for row in rows],
            [
                ("Window.Is(programs)", "program_addons 1"),
                ("Window.Is(games)", "games 2"),
                ("Window.Is(programs)", "games 2"),
            ],
        )

    def test_static_mapping(self):
        mapping = TYPES | {"mode": "static"}
        template = {"rules": [{"type": "append", "value": "{match}"}]}
        seen = built(ExpressionsBuilder, mapping, "seen_{window}", template)
        self.assertEqual(
            seen,
            {
                "seen_programs": f"Container.Content(addons) | {AKL}",
                "seen_games": TYPES["metadata"]["games"]["match"],
            },
        )

    def test_item_without_it_has_one_pass(self):
        metadata = {
            item: {k: v for k, v in fields.items() if k != "also"}
            for item, fields in TYPES["metadata"].items()
        }
        visible = built(
            ExpressionsBuilder,
            TYPES | {"metadata": metadata},
            "layout_{item}_visible_{window}",
            VISIBLE,
        )
        self.assertEqual(visible["layout_grid_visible_programs"], "false")
        self.assertEqual(visible["layout_list_visible_programs"], "true")


class OptionalTokens(unittest.TestCase):
    """No row carries ``size``: unmarked it stops the build, marked it empties."""

    def test_a_marked_token_empties_only_where_missing(self):
        template = {"rules": [{"type": "append", "value": "{layout?}{size?}"}]}
        seen = built(ExpressionsBuilder, TYPES, "seen_{window}", template)
        self.assertEqual(seen, {"seen_programs": "list | grid", "seen_games": "grid"})

    def test_an_unknown_token_names_its_template(self):
        template = {"rules": [{"type": "append", "value": "{layout}{size}"}]}
        with self.assertRaisesRegex(
            TokenError, r"'\{size\}' in 'seen_\{window\}' \(mapping 'content_types'\)"
        ):
            built(ExpressionsBuilder, TYPES, "seen_{window}", template)


class BracedValue(unittest.TestCase):
    """A browsed path holding JSON: a value is pasted in, never read for tokens."""

    PATH = 'plugin://plugin.video.example/?q={"a":1}'
    WIDGETS = {
        "mode": "dynamic",
        "items": ["custom"],
        "placeholders": {"key": "preset"},
    }
    TEMPLATE = {
        "filter": "startswith({content}, plugin://)",
        "values": [
            {"filter": "not contains({content}, videodb://)", "value": "{content}"}
        ],
    }

    def build(self, template):
        row = {"mapping_item": "custom", "content": self.PATH}
        state = OneRow(row)
        made = VariablesBuilder("widgets", self.WIDGETS, state, registry={})
        return {
            k: v for d in made.process_elements("path", template) for k, v in d.items()
        }

    def test_it_builds_as_written(self):
        self.assertEqual(self.build(self.TEMPLATE), {"path": [{"value": self.PATH}]})

    def test_commas_in_it_still_pass_the_filter(self):
        self.PATH = 'plugin://plugin.video.example/?q={"a":1,"b":[2,3]}&ids=1,2'
        self.assertEqual(self.build(self.TEMPLATE), {"path": [{"value": self.PATH}]})

    def test_an_unmatched_brace_in_the_template_still_stops(self):
        template = self.TEMPLATE | {"filter": "startswith({content, plugin://)"}
        with self.assertRaisesRegex(TokenError, "opens no token"):
            self.build(template)

    def test_an_unmatched_brace_in_a_mapping_token_stops(self):
        tokens = {"is_plugin": "startswith({content, plugin://)"}
        self.WIDGETS = self.WIDGETS | {"tokens": tokens}
        with self.assertRaisesRegex(TokenError, "token 'is_plugin'.*opens no token"):
            self.build(self.TEMPLATE | {"filter": "{is_plugin}"})


class Split(unittest.TestCase):
    """``split`` gives each guard's rows a variable of their own."""

    BLOCK = [
        {"condition": "{window} + {match}", "value": "{content_type}"},
        {"condition": "{window}", "value": "{window}"},
    ]
    TEMPLATE = {
        "split": "{window}",
        "values": [{"condition": "First", "value": "1"}, BLOCK, {"value": "last"}],
    }
    LAST = {"value": "last"}

    def test_the_variable_keeps_one_row_a_guard(self):
        made = built(VariablesBuilder, TYPES, "label", self.TEMPLATE)
        self.assertEqual(
            made["label"],
            [
                {"condition": "First", "value": "1"},
                {"condition": "programs", "value": "$VAR[label__0]"},
                {"condition": "games", "value": "$VAR[label__1]"},
                self.LAST,
            ],
        )
        games = TYPES["metadata"]["games"]["match"]
        self.assertEqual(
            made["label__1"],
            [{"condition": games, "value": "games"}, {"value": "games"}],
        )

    def test_rows_after_the_guards_close_a_split_variable(self):
        idle = {"condition": "idle_{window}", "value": "{window}"}
        template = self.TEMPLATE | {"values": [self.BLOCK[0], idle, self.LAST]}
        made = built(VariablesBuilder, TYPES, "label", template)
        for name in ("label", "label__0", "label__1"):
            conditions = [row.get("condition") for row in made[name][-3:]]
            self.assertEqual(conditions, ["idle_programs", "idle_games", None])

    def test_one_guard_is_not_split(self):
        template = self.TEMPLATE | {"filter": "equals({window}, games)"}
        made = built(VariablesBuilder, TYPES, "label", template)
        self.assertEqual(list(made), ["label"])

    def test_split_filter_leaves_a_variable_whole(self):
        template = self.TEMPLATE | {"split_filter": "not equals({content_type}, games)"}
        made = built(VariablesBuilder, TYPES | {"items": ["games"]}, "label", template)
        self.assertEqual(list(made), ["label"])

    def test_a_cluster_splits_each_output(self):
        rows = [{"condition": "{window} + {match}", "a": "{window}", "b": "2"}]
        template = {"split": "{window}", "outputs": {"a": "a", "b": "b"}, "rows": rows}
        made = built(VariablesBuilder, TYPES, "_cluster", template)
        self.assertEqual(sorted(made), ["a", "a__0", "a__1", "b", "b__0", "b__1"])
        self.assertEqual(made["a__1"][0]["value"], "games")


class RemovedItem(unittest.TestCase):
    """An editable list's row for an item the mapping no longer has."""

    def test_its_row_is_skipped(self):
        state = Path(tempfile.mkdtemp(dir=STAGE), "runtime_state.json")
        rows = [{"mapping_item": item} for item in ("home", "gone", "music")]
        state.write_text(json.dumps({"menu": rows}))
        menu = {
            "mode": "dynamic",
            "items": ["home", "music"],
            "placeholders": {"key": "entry"},
        }
        manager = runtime.RuntimeStateManager({"menu": menu}, {}, {}, str(state))
        self.assertEqual(manager.live_rows("menu"), [(0, rows[0]), (2, rows[2])])
        template = {
            "index": {"start": 1},
            "rules": [{"type": "append", "value": "{index}"}],
        }
        made = ExpressionsBuilder("menu", menu, manager, registry={})
        built = {
            k: v
            for d in made.process_elements("at_{entry}", template)
            for k, v in d.items()
        }
        self.assertEqual(built, {"at_home": "1", "at_music": "2"})

    def test_an_added_custom_row_is_kept(self):
        state = Path(tempfile.mkdtemp(dir=STAGE), "runtime_state.json")
        rows = [{"mapping_item": item} for item in ("home", "custom")]
        state.write_text(json.dumps({"menu": rows}))
        menu = {"mode": "dynamic", "items": ["home"]}
        manager = runtime.RuntimeStateManager({"menu": menu}, {}, {}, str(state))
        self.assertEqual(manager.live_rows("menu"), [(0, rows[0]), (1, rows[1])])

    def test_a_filtered_item_follows_its_setting(self):
        state = Path(tempfile.mkdtemp(dir=STAGE), "runtime_state.json")
        rows = [{"mapping_item": item} for item in ("home", "music")]
        options = {"mapping_item": "main", "keys": "on"}
        state.write_text(json.dumps({"menu": rows, "options": [options]}))
        only = {"home": {"filter": "equals({@options:main.keys}, off)"}}
        mappings = {
            "menu": {"mode": "dynamic", "items": ["home", "music"], "metadata": only},
            "options": {"mode": "dynamic", "items": ["main"]},
        }
        manager = runtime.RuntimeStateManager(mappings, {}, {}, str(state))
        self.assertEqual(manager.live_items("menu"), ["music"])
        self.assertEqual(manager.live_rows("menu"), [(1, rows[1])])
        manager.set_field("options", "main", "keys", "off")
        self.assertEqual(manager.live_items("menu"), ["home", "music"])
        self.assertEqual(manager.live_rows("menu"), [(0, rows[0]), (1, rows[1])])


class ParentInstance(unittest.TestCase):
    """Rows of two parents, interleaved: each counts only its own parent's rows."""

    def test_it_counts_per_parent(self):
        rows = [
            {"mapping_item": item, "parent": parent}
            for item, parent in (("a", "p1"), ("b", "p2"), ("c", "p1"), ("d", "p1"))
        ]

        class Rows:
            def live_rows(self, mapping):
                return list(enumerate(rows))

            def resolved_entry(self, mapping, index):
                return rows[index]

        rails = {"mode": "dynamic", "items": list("abcd"), "placeholders": {"key": "w"}}
        template = {"rules": [{"type": "assign", "value": "{parent_instance}"}]}
        made = ExpressionsBuilder("rails", rails, Rows(), registry={})
        built = {
            k: v
            for d in made.process_elements("at_{w}", template)
            for k, v in d.items()
        }
        self.assertEqual(built, {"at_a": "0", "at_b": "0", "at_c": "1", "at_d": "2"})


class MirrorDefault(unittest.TestCase):
    """A radiobutton added to a settings category, on by default, mirrored."""

    FIELD = "controller_diagrams"
    MAPPINGS = {
        "copacetic": {
            "mode": "dynamic",
            "items": ["views"],
            "placeholders": {"key": "settings_category"},
            "skin_mirrors": {FIELD: FIELD},
            "config_fields": {"views": {FIELD: FIELD}},
        }
    }
    CONFIGS = {
        "copacetic": {
            FIELD: {"items": {"true": "On", "false": "Off"}, "defaults": {"*": "true"}}
        }
    }

    def check(self, saved=None, skin_has=False):
        """Check the runtime state over a saved one; the builtins it ran."""
        state = Path(tempfile.mkdtemp(dir=STAGE), "runtime_state.json")
        if saved is not None:
            state.write_text(json.dumps({"copacetic": saved}))
        manager = runtime.RuntimeStateManager(
            self.MAPPINGS, self.CONFIGS, {}, str(state)
        )
        ran, on = [], f"Skin.SetBool({self.FIELD})"

        def builtin(action):  # the skin setting follows, as Kodi's does
            nonlocal skin_has
            ran.append(action)
            skin_has = action == on

        with (
            patch.object(runtime, "condition", lambda text: skin_has),
            patch.object(runtime, "executebuiltin", builtin),
        ):
            manager.initialize_runtime_state()
        return ran

    def test_fresh_state(self):
        self.assertEqual(self.check(), [f"Skin.SetBool({self.FIELD})"])

    def test_saved_row_without_the_field(self):
        row = {"runtime_id": "1", "mapping_item": "views", "channel_logos": "true"}
        self.assertEqual(self.check([row]), [f"Skin.SetBool({self.FIELD})"])
        self.assertEqual(self.check([row], skin_has=True), [])  # already on

    def test_saved_off_wins(self):
        row = {"runtime_id": "1", "mapping_item": "views", self.FIELD: "false"}
        self.assertEqual(self.check([row]), [])
        self.assertEqual(
            self.check([row], skin_has=True), [f"Skin.Reset({self.FIELD})"]
        )


class ElideTrue(unittest.TestCase):
    def test_every_identity_true_goes(self):
        self.assertEqual(elide_true("a + true + true"), "a")
        self.assertEqual(elide_true("true + true + a + true"), "a")
        self.assertEqual(elide_true("[true + b] | a + true + c"), "[b] | a + c")
        self.assertEqual(elide_true("true + true"), "")
        self.assertEqual(elide_true("!true + a"), "!true + a")  # not an identity


class FoldConstants(unittest.TestCase):
    def test_constants_fold_into_readers(self):
        folded = fold_constants(
            {
                "off": "false",
                "on": "$EXP[off] | true",
                "reader": "$EXP[off] + a | !$EXP[on] + b | c",
                "chained": "$EXP[reader] + [d | $EXP[on]]",
                "kept": "Window.Is(home) + $EXP[elsewhere]",
            }
        )
        self.assertEqual(folded["on"], "true")
        self.assertEqual(folded["reader"], "c")
        self.assertEqual(folded["chained"], "$EXP[reader]")
        self.assertEqual(folded["kept"], "Window.Is(home) + $EXP[elsewhere]")

    def test_brackets_and_labels(self):
        folded = fold_constants(
            {
                "on": "true",
                "not": "![$EXP[on] + a | b] + c",
                "label": "String.IsEqual(ListItem.Label,$LOCALIZE[1]) + $EXP[on]",
                "info": "String.IsEqual(x,$INFO[y]) + $EXP[on]",
                "broken": "[$EXP[on] + a",
            }
        )
        self.assertEqual(folded["not"], "![a | b] + c")
        self.assertEqual(folded["label"], "String.IsEqual(ListItem.Label,$LOCALIZE[1])")
        self.assertEqual(folded["info"], "String.IsEqual(x,$INFO[y]) + $EXP[on]")
        self.assertEqual(folded["broken"], "[$EXP[on] + a")


class DelimitedTokens(unittest.TestCase):
    """A token _delimit bracketed is one operand of a filter (M820)."""

    def setUp(self):
        self.rules = RuleEngine()

    def test_a_bracketed_pair_reads_as_one_operand(self):
        pair = "[equals(a, a) + equals(b, b)]"
        self.assertTrue(self.rules.evaluate(f"{pair} + equals(c, c)"))
        self.assertFalse(self.rules.evaluate(f"not {pair} + equals(c, c)"))
        self.assertTrue(self.rules.evaluate("[equals(a, b) | equals(c, c)]"))

    def test_list_brackets_still_split_outside(self):
        self.assertTrue(self.rules.evaluate("In(b, [a, b]) | equals(a, b)"))
        self.assertFalse(self.rules.evaluate("In(c, [a, b]) + equals(a, a)"))


class SubstitutedSubject(unittest.TestCase):
    """A leaf's subject is a substituted value: commas and stray brackets are text."""

    def setUp(self):
        self.rules = RuleEngine()

    def test_commas_stay_in_the_subject(self):
        self.assertTrue(
            self.rules.evaluate("startswith(plugin://x/?ids=1,2, plugin://)")
        )
        self.assertTrue(self.rules.evaluate('contains({"a":1,"b":2}, "b")'))
        self.assertTrue(self.rules.evaluate("equals([-1, 0, 1], [-1, 0, 1])"))
        self.assertTrue(self.rules.evaluate("In(-3, [-3, -2])"))

    def test_a_stray_bracket_is_text(self):
        self.assertTrue(self.rules.evaluate("startswith(x/?q={, x) | equals(a, a)"))
        self.assertFalse(self.rules.evaluate("startswith(x/?q={, x) + equals(a, b)"))
        self.assertTrue(self.rules.evaluate("endswith(x/?q=(, =()"))
        self.assertTrue(self.rules.evaluate("startswith($VAR[tab_x], $VAR[tab_)"))
        self.assertTrue(
            self.rules.evaluate("[startswith(x/?q={, x) | equals(a, b)] + equals(a, a)")
        )
        self.assertTrue(
            self.rules.evaluate("not [startswith(x/?q={, x) + equals(a, b)]")
        )

    def test_an_empty_side_reads_false(self):
        self.assertFalse(self.rules.evaluate("equals(, true)"))
        self.assertFalse(self.rules.evaluate("not equals(, true)"))


class Pieces(unittest.TestCase):
    """
    Three static groups (one with an xml() filter, one reaching the dynamic
    mapping's row) and one dynamic group.
    """

    TEMPLATES = {
        "mappings/mappings_test.json": {
            "colours": {"items": ["red", "blue"], "placeholders": {"key": "colour"}},
            "rows": {
                "mode": "dynamic",
                "items": ["a"],
                "placeholders": {"key": "row"},
                "config_fields": {"a": {"size": "size", "style": "style"}},
            },
        },
        "configs/configs_rows.json": {
            "mapping": "rows",
            "configs": {
                "size": {"items": ["small", "large"]},
                "style": {"items": ["line", "glow"]},
            },
        },
        "expressions/expressions_colours.json": {
            "mapping": "colours",
            "expressions": {
                "reach_{colour}": {
                    "rules": [{"type": "assign", "value": "{@rows:a.size}"}]
                }
            },
        },
        "variables/variables_colours.json": {
            "mapping": "colours",
            "variables": {"label_{colour}": {"values": [{"value": "{colour}"}]}},
        },
        "variables/variables_kodi.json": {
            "mapping": "colours",
            "variables": {
                "kodi_{colour}": {
                    "filter": "xml(Skin.HasSetting(test))",
                    "values": [{"value": "{colour}"}],
                }
            },
        },
        "expressions/expressions_rows.json": {
            "mapping": "rows",
            "expressions": {
                "size_{row}": {"rules": [{"type": "assign", "value": "{size}"}]}
            },
        },
    }

    @classmethod
    def setUpClass(cls):
        for name, content in cls.TEMPLATES.items():
            path = STAGE / "extras" / "templates" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(content))
        (STAGE / "16x9").mkdir(exist_ok=True)

    def build(self) -> tuple[BuildElements, dict[str, bytes]]:
        """One build, as each RunScript makes it, and the outputs' bytes after it."""
        build = BuildElements()
        build.run()
        return build, {p.name: p.read_bytes() for p in (STAGE / "16x9").iterdir()}

    def test_a_changed_row_rebuilds_its_group_alone(self):
        self.build()
        state = Path(runtime_state_path())
        rows = json.loads(state.read_text())
        rows["rows"][0]["size"] = "large"
        state.write_text(json.dumps(rows))
        build, outputs = self.build()
        self.assertEqual(
            build.fresh,
            {
                "expressions/colours/colours/1",  # reaches the row
                "expressions/rows/rows/1",
                "variables/colours/colours/2",
            },
        )
        Path(build_pieces_path()).unlink()
        cold, cold_outputs = self.build()
        self.assertEqual(len(cold.fresh), 4)
        self.assertEqual(outputs, cold_outputs)
        expressions = outputs["script-copacetic-helper_expressions.xml"]
        self.assertIn(b'"size_a">large<', expressions)
        self.assertIn(b'"reach_red">large<', expressions)

    def test_a_field_no_template_names_rebuilds_nothing(self):
        self.build()
        state = Path(runtime_state_path())
        rows = json.loads(state.read_text())
        rows["rows"][0]["style"] = "glow"
        state.write_text(json.dumps(rows))
        build, _ = self.build()
        self.assertEqual(build.fresh, {"variables/colours/colours/2"})  # xml() filter

    def test_an_update_rebuilds_only_the_groups_it_edited(self):
        self.build()
        path = STAGE / "extras" / "templates" / "variables" / "variables_colours.json"
        # A zip rewrites every template: same content, new times.
        for template in (STAGE / "extras" / "templates").rglob("*.json"):
            template.write_bytes(template.read_bytes())
        build, _ = self.build()
        asks_kodi = "variables/colours/colours/2"  # an xml() filter: built every time
        self.assertEqual(build.fresh, {asks_kodi})
        edited = json.loads(path.read_text())
        edited["variables"]["label_{colour}"]["values"][0]["value"] = "x{colour}"
        path.write_text(json.dumps(edited))
        build, outputs = self.build()
        self.assertEqual(build.fresh, {"variables/colours/colours/1", asks_kodi})
        self.assertIn(b">xred<", outputs["script-copacetic-helper_variables.xml"])
        path.write_text(json.dumps(self.TEMPLATES["variables/variables_colours.json"]))

    def test_a_mapping_edit_rebuilds_only_the_groups_reading_it(self):
        self.build()
        path = STAGE / "extras" / "templates" / "mappings" / "mappings_test.json"
        mappings = json.loads(path.read_text())
        mappings["rows"]["items"] = ["a", "b"]
        path.write_text(json.dumps(mappings))
        build, _ = self.build()
        self.assertEqual(
            build.fresh,
            {
                "expressions/colours/colours/1",
                "expressions/rows/rows/1",
                "variables/colours/colours/2",
            },
        )
        path.write_text(json.dumps(self.TEMPLATES["mappings/mappings_test.json"]))

    def test_a_builder_with_no_templates_writes_an_empty_output(self):
        _, before = self.build()
        includes, variables = (
            f"script-copacetic-helper_{name}.xml" for name in ("includes", "variables")
        )
        self.assertNotIn(b"<include ", before[includes])
        self.assertEqual(len(output_digests()), 3)
        self.assertFalse(BuildElements().run())  # nothing to write, so no reload
        # Its templates gone, the last output goes too.
        self.assertIn(b"label_red", before[variables])
        for path in (STAGE / "extras" / "templates" / "variables").iterdir():
            self.addCleanup(path.write_text, path.read_text())
            path.unlink()
        _, after = self.build()
        self.assertEqual(after[variables], before[includes])
        expressions = "script-copacetic-helper_expressions.xml"
        self.assertEqual(after[expressions], before[expressions])

    def test_another_profiles_build_is_the_one_it_would_make(self):
        kodi = STAGE / "extras" / "templates" / "variables" / "variables_kodi.json"
        folder = Path(tempfile.mkdtemp())
        copies = build_elements.copies_folder(folder)
        copies.mkdir()
        _, before = self.build()
        rows = json.loads(Path(runtime_state_path()).read_text())
        rows["rows"][0]["size"] = "large"
        state = Path(runtime_state_path(folder))
        state.write_text(json.dumps(rows))
        with self.assertRaises(BuildStopped):  # a group asks Kodi
            BuildElements(folder=folder, stopped=lambda: False).run()
        kodi.unlink()
        self.addCleanup(
            kodi.write_text, json.dumps(self.TEMPLATES["variables/variables_kodi.json"])
        )
        with self.assertRaises(BuildStopped):
            BuildElements(folder=folder, stopped=lambda: True).run()
        self.assertFalse(Path(resolver_cache_path(folder)).exists())
        self.assertEqual(
            before, {p.name: p.read_bytes() for p in (STAGE / "16x9").iterdir()}
        )
        BuildElements(folder=folder, stopped=lambda: False).run()
        ahead = {p.name: p.read_bytes() for p in copies.iterdir()}
        cache = json.loads(Path(resolver_cache_path(folder)).read_text())
        Path(runtime_state_path()).write_text(state.read_text())
        own, outputs = self.build()
        self.assertEqual(ahead, outputs)
        self.assertEqual(cache["stamp"], own.stamp)
        self.assertEqual(cache["outputs"], output_digests())

    def adopt(
        self, factory: str, own: str | None = None
    ) -> tuple[BuildElements, dict[str, bytes]]:
        """
        A new profile's first build, its add-on data folder not made yet, in a skin
        shipping ``factory`` as its pieces; or, with ``own``, one that has that last build.
        """
        path = STAGE / FACTORY_PIECES
        path.parent.mkdir(exist_ok=True)
        path.write_text(factory)
        self.addCleanup(path.unlink, missing_ok=True)
        shutil.rmtree(ADDONDATA)
        if own is not None:
            Path(ADDONDATA).mkdir()
            Path(build_pieces_path()).write_text(own)
        adopt_factory_pieces()
        return self.build()

    def test_a_new_profile_starts_from_the_skins_factory_build(self):
        # As the release step builds it: a fresh state, no last build.
        _, outputs = self.adopt("")
        factory = Path(build_pieces_path()).read_text()
        kodi, reach = "variables/colours/colours/2", "expressions/colours/colours/1"
        build, adopted = self.adopt(factory)
        self.assertEqual(build.fresh, {kodi})  # an xml() filter: always asked here
        self.assertEqual(adopted, outputs)
        with patch.object(build_elements, "code_stamp", lambda: "another helper"):
            build, _ = self.adopt(factory)
        self.assertEqual(len(build.fresh), 4)
        build, adopted = self.adopt(factory[: len(factory) // 2])  # cut short
        self.assertEqual(len(build.fresh), 4)
        self.assertEqual(adopted, outputs)
        # A template edited, then gone, since the factory build.
        path = STAGE / "extras/templates/expressions/expressions_colours.json"
        content = path.read_text()
        self.addCleanup(path.write_text, content)
        path.write_text(content.replace("reach_", "far_"))
        build, adopted = self.adopt(factory)
        self.assertEqual(build.fresh, {kodi, reach})
        path.unlink()
        for name, output in outputs.items():
            (STAGE / "16x9" / name).write_bytes(output)
        _, adopted = self.adopt(factory)
        self.assertNotIn(b"reach_", adopted["script-copacetic-helper_expressions.xml"])

    def test_a_profiles_own_last_build_is_kept_while_this_code_made_it(self):
        _, outputs = self.adopt("")
        factory = Path(build_pieces_path()).read_text()
        key = json.dumps(build_elements.pieces_key())
        stale = factory.replace(key, '"skin.test/older"')
        kodi, label = "variables/colours/colours/2", "variables/colours/colours/1"
        # Its own lacks a group, so a build shows which one it started from.
        less = json.loads(factory)
        del less["pieces"][label]
        for case, own, shipped, fresh in (
            ("its own is kept", json.dumps(less), factory, {kodi, label}),
            ("a stale one is replaced", stale, factory, {kodi}),
            ("by nothing", stale, "", None),
            ("not by another stale one", stale, stale, None),
            ("a wrong shape is dropped", f'{{"key": {key}, "pieces": []}}', "", None),
        ):
            with self.subTest(case):
                build, adopted = self.adopt(shipped, own)
                self.assertEqual(build.fresh, fresh or {*build.pieces})
                self.assertEqual(adopted, outputs)

    def test_an_overtaken_build_leaves_its_outputs_to_the_next(self):
        self.build()
        state = Path(runtime_state_path())
        rows = json.loads(state.read_text())
        small, large = (
            json.dumps({**rows, "rows": [{**rows["rows"][0], "size": size}]})
            for size in ("small", "large")
        )
        state.write_text(large)
        self.build()
        state.write_text(small)
        real = build_elements.write_xml

        def overtaken(*args):
            # Right after this build's write, another build, of the row back as it
            # was, writes its outputs before this one records its own.
            made = real(*args)
            state.write_text(large)
            with patch.object(build_elements, "write_xml", real):
                self.build()
            return made

        with patch.object(build_elements, "write_xml", overtaken):
            build = BuildElements()
            build.run()
        self.assertFalse(cache_is_current(build.stamp, output_digests()))
        state.write_text(small)
        _, outputs = self.build()
        self.assertIn(b">small<", outputs["script-copacetic-helper_expressions.xml"])


class CodeStamp(unittest.TestCase):
    """The stamp covers the code a build runs, by content, and nothing else."""

    LIB = HELPER / "resources" / "lib"

    def test_the_list_holds_every_module_a_build_imports(self):
        listed = {p for name in build_elements.BUILD_CODE for p in self.LIB.glob(name)}
        for path in listed:
            for node in ast.walk(ast.parse(path.read_text("utf-8"))):
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    # A module itself, or what one holds.
                    names = [f"{module}.{alias.name}" for alias in node.names]
                    if not (HELPER / module.replace(".", "/")).is_dir():
                        names = [module]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                else:
                    continue
                needed = {
                    HELPER / f"{name.replace('.', '/')}.py"
                    for name in names
                    if name.startswith("resources.")
                }
                self.assertLessEqual(needed, listed, f"imported by {path.name}")

    def test_only_an_edit_to_the_build_code_changes_it(self):
        before = code_stamp()
        lib = Path(tempfile.mkdtemp()) / "lib"
        shutil.copytree(self.LIB, lib)
        module = str(lib / "builders" / "build_elements.py")
        with patch.object(build_elements, "__file__", module):
            # Another folder, and below the same text with a new time.
            self.assertEqual(code_stamp(), before)
            for name, same in (
                ("apis/deezer.py", True),
                ("builders/logic.py", False),
                ("shared/genres.py", False),
            ):
                path = lib / name
                text = path.read_text("utf-8")
                path.write_text(f"{text}\n# edited\n", "utf-8")
                self.assertEqual(code_stamp() == before, same, name)
                path.write_text(text, "utf-8")
                self.assertEqual(code_stamp(), before, name)


if __name__ == "__main__":
    unittest.main()
