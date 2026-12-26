"""
Lint a skin's ``16x9/*.xml`` together with freshly generated helper outputs.

Mirrors Omega's ``CGUIIncludes`` load and resolve rules. By default only what a
C2 skin's windows load is checked; ``--all``, or a skin with no C2 shell (C1),
checks everything. Also checks that ``media`` textures store white under fully
transparent pixels, that no string id is defined twice and that comments stay
short. Errors exit 1.
"""

import argparse
import ast
import json
import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from dataclasses import dataclass
from fnmatch import fnmatch, fnmatchcase
from itertools import chain
from pathlib import Path
from typing import Iterator, NamedTuple, Sequence
from xml.parsers import expat

from build_offline import HELPER, build_isolated
from PIL import Image, ImageChops, ImageSequence

REF = re.compile(r"\$(?:ESC(?=VAR))?(VAR|EXP)\[((?:[^\[\]]|\[[^\[\]]*\])+)\]")
ESCEXP = re.compile(r"\$ESCEXP\[(?:[^\[\]]|\[[^\[\]]*\])+\]")  # not a Kodi token
PARAM = re.compile(r"\$PARAM\[([^\[\]]*)\]")
FIELD = re.compile(r"\{[^{}]*\}")  # a builder placeholder: {layout}, {index+1}
WHOLE_EXP = re.compile(r"\[?\$EXP\[([^\[\]]+)\]\]?")
INCLUDE_REF = re.compile(r"\$(?:EXP|PARAM)\[[^\[\]]*\]")  # resolved by includes only
# a plugin URL naming a $VAR the helper reads; a built name ($PARAM, {…}) is no name
VAR_PARAM = re.compile(r"\b\w+_var=(\w+)(?![\w$\[{])")
CONDITION_REF = re.compile(r"\$(?:EXP|PARAM|(?:ESC)?VAR)\[[^\[\]]*\]")
TIMER_CONDITIONS = {"start", "reset", "stop"}
TIMER_ACTIONS = {"onstart", "onstop"}
TIMER_IGNORED = {"include", "constant"}  # CGUIIncludes elements
# CGUIIncludes::ResolveExpressions: the text of these, and condition attributes
EXPANDED = {"visible", "enable", "usealttexture", "selected", "expression"}
KINDS = {"VAR": "variable", "EXP": "expression"}
DEFINITIONS = ("include", "expression", "variable")
LAYOUTS = {"itemlayout", "focusedlayout"}
NUMBER = re.compile(r"\s*[-+]?\.?\d")  # the prefix sscanf's %f needs
BUDGET = 1_000_000  # include expansions per window; C1 master's Home.xml took ~580,000
GENERATED = "script-copacetic-helper_"
RUNTIME_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
COMMENT = re.compile(r"(<window[^>]*>)?<!--(.*?)-->", re.S)
COMMENT_LENGTH = 150  # characters; the bar is one sentence, near 100
NOTE = re.compile(r'"note":\s*"((?:[^"\\]|\\.)*)"')
NOTE_LENGTH = 300  # characters; a template's note may need two or three sentences
SKIN_STRINGS = range(31000, 32000)  # the only skin string ids Piers' $LOCALIZE reads
UNMIGRATED = ("_addonbrowser", "_pictures")  # pre-built for windows not yet migrated
# C2's shell includes: a skin whose windows call one is C2, and every window is linted
C2_SHELLS = (
    *("tpl_window", "blk_modal_", "tpl_modal_", "img_modal_", "blk_hud_"),
    *("tpl_editor", "blk_settings_panels"),  # the editors and the settings windows
    "blk_osd_",  # VideoOSD and the seek bar and info dialogs over fullscreen video
    "blk_musicosd",  # MusicOSD
    "blk_game",  # DialogGameControllers (its three dialogs) and GameOSD's pill
)
MEDIA_WINDOWS = {  # CGUIMediaWindow subclasses: the only windows GetMediaWindow returns
    *("AddonBrowser.xml", "EventLog.xml", "MyFavourites.xml", "MyGames.xml"),
    *("MyMusicNav.xml", "MyMusicPlaylistEditor.xml", "MyPics.xml", "MyPlaylist.xml"),
    *("MyPrograms.xml", "MyPVRChannels.xml", "MyPVRGuide.xml", "MyPVRRecordings.xml"),
    *("MyPVRSearch.xml", "MyPVRTimers.xml", "MyVideoNav.xml"),
}
OPAQUE = re.compile(r"\$\w+\[[^\[\]]*\]")  # $INFO[…], $VAR[…]: one unknown operand
# operators, and the operands between them trimmed as CGUIInfoManager::Register does
TOKEN = re.compile(r"[!+|\[\]]|[^!+|\[\]\s](?:[^!+|\[\]]*[^!+|\[\]\s])?")
BINARY = (("|", max), ("+", min))  # loosest first; Kleene logic over 0, 0.5, 1
MEDIA_INFO = re.compile(  # label forms with no id; Row/Column/Position(n) are bools
    r"(?<![\w.])Container(?:\(\s*0?\s*\))?\."
    r"(?:NumItems|CurrentItem|NumPages|CurrentPage|NumAllItems|NumNonFolderItems"
    r"|Position|Row|Column)\b(?!\()",
    re.IGNORECASE,
)
EMPTY_ID = re.compile(r"(?<![\w.])Container\(\s*\)", re.I)  # a $PARAM id left empty
EMPTY_CONTROLS = {  # includes whose bare <control type> is deliberate: why
    "atr_none": "a bare widget host's navigator: mounts nothing, and an include with"
    " no child isn't registered",
    "blk_background_*": "tpl_window mounts blk_background_<window>; these windows"
    " have no background of their own",
    "prb_breadcrumb_label": "breadcrumb dispatch: a label breadcrumb probes nothing",
    "vue_marquee": "tpl_vues mounts vue_<layout> for a view's art; marquee draws its"
    " art in its container",
    "blk_videowindow": "a videowindow with no size fills its parent group"
    " (CGUIControlFactory::Create)",
    "tpl_videowindow_inset": "a videowindow with no size fills its parent group",
}
SET_PROPERTY = re.compile(r"\b(?:Set|Clear)Property\(\s*([^,()]+?)\s*[,)]", re.I)
WINDOW_PROPERTY = re.compile(
    r"\bWindow(?:\([^()]*\))?\.Property\(\s*([^()]+?)\s*\)", re.I
)
PROPERTY_NAME = re.compile(r"[\w.:*-]+")
SPELLED = re.compile(r"[a-z0-9]{3}")  # enough of a name to match on
NAME_TOKEN = re.compile(r"\$\w+\[(?:[^\[\]]|\[[^\[\]]*\])*\]|\{[^{}]*\}")  # any value
PYTHON_ACCESS = {"setProperty", "clearProperty", "getProperty"}
WINDOWS = {"Window", "home", "window", "self"}  # receivers that are windows, not items
PROPERTIES = {  # names written or read where the lint cannot see: where
    "achievements.beaten": "Kodi's achievements dialog (DialogGameAchievements.cpp:477;"
    " gamedialogs.xml:218)",
    "achievements.hassets": "Kodi's achievements dialog (DialogGameAchievements.cpp:478;"
    " gamedialogs.xml:302)",
    "achievements.setenabled": "Kodi's achievements dialog"
    " (DialogGameAchievements.cpp:480; gamedialogs.xml:10)",
    "achievements.settitle": "Kodi's achievements dialog"
    " (DialogGameAchievements.cpp:479; gamedialogs.xml:300)",
    "achievements.settoggleable": "Kodi's achievements dialog"
    " (DialogGameAchievements.cpp:481; gamedialogs.xml:312)",
    "gamediscmanager.showdisclist": "Kodi's disc manager (DialogGameDiscManager.cpp:292,"
    " :304, named in DiscManagerIDs.h:35; gamedialogs.xml:63)",
    "gamediscmanager.showmenu": "Kodi's disc manager (DialogGameDiscManager.cpp:291,"
    " :303, named in DiscManagerIDs.h:34; gamedialogs.xml:26)",
    "header": "Kodi's achievements dialog (DialogGameAchievements.cpp:474;"
    " gamedialogs.xml:218)",
    "info_settled": "Again.settle writes the settled= name infoscreen.xml's 9000 gives",
    "isradio": "Kodi's PVR windows (CGUIWindowPVRBase::OnInitWindow) and its channel"
    " and group managers (GUIDialogPVRChannelManager.cpp, GUIDialogPVRGroupManager.cpp;"
    " pvrmanagers.xml:9, :13)",
    "leaderboards.description": "Kodi's leaderboard entries dialog"
    " (DialogGameLeaderboardEntries.cpp:236; gamedialogs.xml:621)",
    "leaderboards.gametitle": "Kodi's leaderboards dialog"
    " (DialogGameLeaderboards.cpp:624; gamedialogs.xml:469)",
    "leaderboards.playerbest": "Kodi's leaderboard entries dialog"
    " (DialogGameLeaderboardEntries.cpp:460; gamedialogs.xml:621)",
    "leaderboards.status": "both leaderboard dialogs (DialogGameLeaderboards.cpp:682,"
    " DialogGameLeaderboardEntries.cpp:381; gamedialogs.xml:474)",
    "leaderboards.title": "Kodi's leaderboard entries dialog"
    " (DialogGameLeaderboardEntries.cpp:235; gamedialogs.xml:591)",
    "plugin.video.youtube-busy": "YouTube's own; trailer.py clears one it stranded",
    "pvrosd_guide_timers": "pvr_smart_select writes the stamp= name pvrosd.xml gives",
    "random_seed": "roll_seed writes the prop= name loads.xml gives",
    "search_next.*": "search_next writes the prefix= name keyboard.xml gives",
}
MEDIA_MESSAGE = (
    "{info} reads only the active media window: empty on Home and search, and in"
    " dialogs over them [{where}]"
)
JUMPBARLESS = ", ".join(  # the non-media windows reaching the accepted hit below
    ("DialogAddonInfo.xml", "DialogMusicInfo.xml", "DialogVideoInfo.xml", "Home.xml")
    + ("MusicOSD.xml", "custom_artist.xml", "custom_search.xml")
)
DISPATCH = (  # unknown-param, at a call whose include name is a $PARAM
    "a dispatch passes what any of its targets reads; Kodi ignores a param the"
    " target it picks never names"
)
ACCEPTED = {  # (rule, file, message start): why it stands
    ("duplicate-id", "art.xml", "id 6300:"): "grp_art_anchor, one per rail: only"
    " the focused rail's shows, and Kodi's lookup takes the visible one",
    **{
        ("duplicate-id", "jumpbar.xml", f"id {cid}:"): "the horizontal and vertical"
        " jumpbars, one shown per orientation"
        for cid in range(60, 64)
    },
    ("duplicate-id", "background.xml", "id 6948:"): "the live blur path, one per blur"
    " mount: every twin reads the same texture_blur, so any lookup gets the same text",
    ("duplicate-id", "visualisation.xml", "id 2:"): "the full-screen visualiser and"
    " the Waveform floor, one shown by visualisation_waveform; CONTROL_VIS lookups"
    " take the visible one (CGUIControlLookup::GetControl)",
    **dict.fromkeys(
        (
            # ctn_grid's row call: the drilldown and group bases read these on grid
            *(
                (
                    "unknown-param",
                    "grid.xml",
                    f"ctn_grid_primary/{names}: no param '{p}'",
                )
                for names, params in (
                    (
                        "ctn_grid_widget",
                        ("dual", "runtime_id", "updating_latch", "widget"),
                    ),
                    ("ctn_grid_widget/ctn_widget_drilldown", ("runtime_id",)),
                )
                for p in params
            ),
            # ctn_marquee's row call: a plain row's base reads click, a group's the rest
            *(
                (
                    "unknown-param",
                    "marquee.xml",
                    f"ctn_marquee_primary/{names}: no param '{p}'",
                )
                for names, params in (
                    ("ctn_widget_drilldown", ("click", "runtime_id")),
                    ("ctn_widget_drilldown/ctn_widget_group", ("click",)),
                    ("ctn_widget_group", ("click",)),
                    ("ctn_widget_hosted", ("dual", "updating_latch")),
                )
                for p in params
            ),
            # a hosted navigator's tab content: path for a drilldown, items for a group
            *(
                (
                    "unknown-param",
                    "widgets.xml",
                    f"atr_dual_tab_content_{t}: no param '{p}'",
                )
                for t, params in (("items", ("id",)), ("path", ("limit", "runtime_id")))
                for p in params
            ),
            # ctn_widget_hosted's navigator: a plain row's atr_none mounts nothing
            *(
                ("unknown-param", "widgets.xml", f"atr_none: no param '{p}'")
                for p in (
                    *("id", "limit", "onback", "onleft", "prev"),
                    *("runtime_id", "tab_content"),
                )
            ),
            # ctn_widget_hosted's widget: only grid's sizes its cells by art and size
            *(
                ("unknown-param", "widgets.xml", f"ctn_marquee_widget: no param '{p}'")
                for p in ("art", "size")
            ),
            ("unknown-param", "widgets.xml", "ctn_grid_widget: no param 'parallax'"),
            *(
                ("unknown-param", "widgets.xml", f"ctn_widget_dual: no param '{p}'")
                for p in (
                    *("art", "entry", "navigator", "reveal_hold", "runtime_id"),
                    *("tab_content", "tab_path", "up_target", "wrap_from"),
                )
            ),
        ),
        DISPATCH,
    ),
    **dict.fromkeys(
        (
            ("unknown-param", "widgets.xml", f"tabs_items_{{id}}: no param '{p}'")
            for p in ("limit", "runtime_id")
        ),
        "a group's tabs call passes what any tab reads (limit, a Random tab's"
        " runtime_id); Kodi ignores one that group's tabs never name",
    ),
    **{
        (
            "constant-param",
            f"{GENERATED}includes.xml",
            f"blk_grid_layout_{art}_large: no call passes 'underlay'",
        ): "the template forwards a storyboard's underlay (the bookmarks rail's) to"
        " every layout; a storyboard mounts only the small ones"
        for art in ("fanart", "poster", "square")
    },
    ("texture-clear", "media/logos/deezer.png", "not white under"): "Deezer's"
    " official logo, kept byte for byte (skin N172); drawn on the modal's dark fill,"
    " where its black clear pixels darken only the edges",
    ("window-property", "resources/lib/service/monitor.py", "progress_version:"): "the"
    " helper's public bump for another skin's plugin bar URL"
    " (docs/plugins/progressbar.md); C2's bars are served",
    # generated families only another setting reads (skin_reach, skin 5a4b23a), each
    # with the setting that reads it
    **{
        (
            "unreferenced-definition",
            f"{GENERATED}expressions.xml",
            f"expression {name}",
        ): f"read once {setting}"
        for name, setting in (
            ("art_poster_include_reel_", "a content type's layout is reel"),
            ("art_square_include_reel_", "a content type's layout is reel"),
            ("art_square_include_showcase_", "a content type's layout is showcase"),
            ("trailer_visible_", "a content type's trailer is on (videos)"),
            (
                "nowplaying_shown_false_primary_poster_base_",
                "a list view shows posters",
            ),
            ("nowplaying_shown_false_primary_square_", "a strip view shows squares"),
            (
                "nowplaying_shown_false_secondary_poster_base_",
                "a content type with the secondary row shows posters",
            ),
            (
                "nowplaying_shown_false_secondary_square_base_",
                "a showcase shows squares",
            ),
            ("nowplaying_shown_true_primary_fanart_", "a strip, panorama or billboard"),
            (
                "nowplaying_shown_true_primary_poster_",
                "a row the defaults lack is added",
            ),
            ("nowplaying_shown_true_secondary_fanart_base_", "a billboard or panorama"),
            ("nowplaying_shown_false_widgets_", "a widget's layout is strip or reel"),
            ("nowplaying_live_false_widgets_", "a widget is reel with zoom transition"),
            (
                "vue_billboard_fanart_visible_",
                "a widget's layout is billboard (modes.xml:72)",
            ),
        )
    },
    # a widget rail keys its reel transition on its own id (skin M408), so no Home
    # member reaches these media-window families: a reel view reads them
    **{
        (
            "unreferenced-definition",
            f"{GENERATED}expressions.xml",
            f"expression transition_{item}_include_{window}",
        ): "read once a content type's layout is reel (vue_reel_poster and _square)"
        for item in ("reel", "zoom")
        for window in ("favourites", "games", "music", "playlist", "programs", "videos")
    },
    # every view settings row defines these, whatever its settings
    **{
        (
            "unreferenced-definition",
            f"{GENERATED}expressions.xml",
            f"expression {name}",
        ): "a view settings row's place; a row whose settings are all its window's"
        " fallbacks is never read"
        for name in (
            "content_here_",
            "content_landing_",
            "override_here_",
            "override_landing_",
        )
    },
    # every group defines both Random tabs' path and sort, under the group's id
    **{
        (
            "unreferenced-definition",
            f"{GENERATED}variables.xml",
            f"variable {name}",
        ): "a group defines its Random movies and Random TV tabs' path and sort by"
        " its own id, as a tab's pass can't see its group's autoplay; a group"
        " without that tab never reads it"
        for name in (
            "content_tab_random_movies_",
            "content_tab_random_tvshows_",
            "sortby_tab_random_",
        )
    },
    # whole messages, every window that reads it named: a new one shows the finding
    (
        "media-window-info",
        "Timers.xml",
        MEDIA_MESSAGE.format(
            info="Container.NumAllItems with no id", where="Timers.xml"
        ),
    ): "level_switch_focus tests Window.IsMedia first: never Home, search or a modal",
    (
        "media-window-info",
        f"{GENERATED}expressions.xml",
        MEDIA_MESSAGE.format(
            info="Container.CurrentItem with no id in expression"
            " artwork_current_primary",
            where=JUMPBARLESS,
        ),
    ): "read only while the jumpbar has focus, and only media windows mount it",
    **{
        (
            "media-window-info",
            f"{GENERATED}expressions.xml",
            MEDIA_MESSAGE.format(
                info="Container.NumItems with no id in expression"
                f" base_lag_primary_{way}",
                where="Home.xml",
            ),
        ): "the primary view's own scroll: Home has its widgets' term"
        for way in ("next", "prev")
    },
}
ERRORS = {
    "parse",
    "empty-definition",
    "escaped-expression",
    "unexpanded-expression",
    "include-recursion",
    "undefined-expression",
    "undefined-include",
    "undefined-variable",
    "texture-clear",
    "timer-unresolved",
    "duplicate-string",
    "string-range",
}


class Node(ET.Element):
    """
    Element that remembers where it was parsed, which conditions load it and,
    once inserted, the include calls expanded above it.
    """

    src = "?:0"
    branch = ()
    stack = None


class Finding(NamedTuple):
    rule: str
    src: str
    message: str


@dataclass(eq=False)  # one per call site, hashed by identity
class Call:
    owner: str | None  # the include whose definition holds the call
    name: str  # as written, or a template's glob
    params: dict[str, str]


def parse(path: Path) -> Node:
    """
    Parse ``path`` keeping line numbers and comments (Kodi counts them as children).

    :param path: XML file.
    :return: Root node.
    """
    builder = ET.TreeBuilder(element_factory=Node, insert_comments=True)
    parser = expat.ParserCreate()
    parser.buffer_text = True

    def start(tag: str, attrs: dict) -> None:
        builder.start(tag, attrs).src = f"{path.name}:{parser.CurrentLineNumber}"

    parser.StartElementHandler = start
    parser.EndElementHandler = builder.end
    parser.CharacterDataHandler = builder.data
    parser.CommentHandler = builder.comment
    with path.open("rb") as file:
        parser.ParseFile(file)
    return builder.close()


def elements(node: Node) -> list[Node]:
    """Child elements of ``node``, comments skipped."""
    return [child for child in node if isinstance(child.tag, str)]


def values(node: Node) -> Iterator[tuple[Node, str]]:
    """Yield ``(element, text or attribute value)`` for ``node``'s whole subtree."""
    for element in node.iter():
        if isinstance(element.tag, str):
            for value in (element.text or "", *element.attrib.values()):
                yield element, value


def params_of(node: Node, attribute: str) -> dict[str, str]:
    """
    Collect ``<param>`` children as ``CGUIIncludes::GetParameters`` does.

    :param node: Include definition or call.
    :param attribute: ``default`` for definitions, ``value`` for calls.
    :return: {name: value}, first occurrence wins.
    """
    params = {}
    for param in node.findall("param"):
        if name := param.get("name"):
            params.setdefault(name, param.get(attribute, param.text or ""))
    return params


def include_name(call: Node) -> str:
    """Name an include call refers to: ``content`` or old-style text."""
    return call.get("content", (call.text or "").strip())


def clone(node: Node) -> Node:
    """Deep copy keeping ``src`` and ``stack`` (``deepcopy`` drops the subclass)."""
    if not isinstance(node.tag, str):
        return ET.Comment(node.text)
    new = Node(node.tag, dict(node.attrib))
    new.text, new.tail, new.src, new.stack = node.text, node.tail, node.src, node.stack
    new.extend(map(clone, node))
    return new


def controls(node: Node, branch: tuple = ()) -> Iterator[tuple[Node, tuple]]:
    """
    Yield controls with a numeric id and the include conditions above them,
    skipping list item layouts.

    :param node: Expanded window subtree.
    :param branch: Conditions inherited from ancestors.
    """
    for child in elements(node):
        if child.tag in LAYOUTS:
            continue
        path = branch + child.branch
        cid = child.get("id", "")
        if child.tag == "control" and cid.isdigit() and int(cid):
            yield child, path
        yield from controls(child, path)


def exclusive(a: tuple, b: tuple) -> bool:
    """True when two include-condition paths diverge, so they never load together."""
    return a[: len(b)] != b[: len(a)]


def fold(condition: str) -> bool | None:
    """
    Constant value of a bool ``condition``, or ``None`` when an info decides it:
    ``!`` binds tightest, then ``+``, then ``|``, and ``[]`` group, as Kodi parses.

    :param condition: Bool expression; ``$INFO[…]``-style references are unknown.
    :return: ``True`` or ``False`` when constant, else ``None``.
    """
    text = condition.lower()
    while (opaque := OPAQUE.sub("?", text)) != text:
        text = opaque
    tokens = TOKEN.findall(text)[::-1]

    def parse(level: int = 0) -> float:
        if level == len(BINARY):
            token = tokens.pop() if tokens else ""
            if token == "!":
                return 1 - parse(level)
            if token != "[":
                return {"true": 1, "yes": 1, "false": 0, "no": 0}.get(token, 0.5)
            value = parse()
            if tokens[-1:] == ["]"]:
                tokens.pop()
            return value
        op, join = BINARY[level]
        value = parse(level + 1)
        while tokens[-1:] == [op]:
            tokens.pop()
            value = join(value, parse(level + 1))
        return value

    value = parse()
    return None if tokens or value == 0.5 else bool(value)


def dead(condition: str) -> bool:
    """True when ``condition`` is false whatever its infos, e.g. ``[false] + a``."""
    return fold(condition) is False


def timer_reads(root: Node) -> Iterator[tuple[Node, str, str]]:
    """
    Yield ``(element, condition, action text)`` for what ``LoadTimerInternal`` reads:
    the first ``<start>``, ``<reset>``, ``<stop>`` and every ``<onstart>``/``<onstop>``
    of each ``<timer>`` with a ``<name>`` no earlier timer took.
    """
    seen = set()
    for timer in root.iterfind("timer"):
        name = timer.findtext("name")
        if not name or name in seen:
            continue
        seen.add(name)
        for tag in TIMER_CONDITIONS:
            if (node := timer.find(tag)) is not None:
                yield node, node.text or "", ""
        for tag in TIMER_ACTIONS:
            for node in timer.iterfind(tag):
                yield node, node.get("condition", ""), node.text or ""


def first_three(names: list[str]) -> str:
    """Join up to three names, with an ellipsis when there are more."""
    return ", ".join(names[:3]) + (", …" if len(names) > 3 else "")


class Skin:
    """Parsed skin files plus the definitions Kodi would register from them."""

    def __init__(
        self,
        paths: list[Path],
        media_families: tuple[str, ...],
        window_families: tuple[str, ...] = (),
        filled: frozenset[tuple[str, str]] = frozenset(),
    ):
        """
        Parse every file, then register definitions from the include files
        ``Includes.xml`` loads, in load order.

        :param paths: XML files to lint.
        :param media_families: Name suffixes of the builder's media window definitions.
        :param window_families: Name suffixes of every builder window and scope.
        :param filled: ``(include glob, param)`` pairs templates fill per mapping row.
        """
        self.findings = set()
        self.media_families = media_families
        self.window_families = window_families
        self.filled = filled
        self.roots = {}
        for path in paths:
            try:
                self.roots[path.name] = parse(path)
            except expat.ExpatError as e:
                self.report("parse", f"{path.name}:{e.lineno}", str(e))
        self.defs = {kind: {} for kind in DEFINITIONS}
        self.defaults = {}
        self.types = {}
        self.constants = {}
        self.params = {}
        self.reads = {}
        self.calls = defaultdict(lambda: (set(), set()))
        self.duplicates = defaultdict(list)
        self.skipped = set()
        self.reached = set()
        self.included = set()
        self.expanded = []
        self.media_info = defaultdict(set)
        self.loaded = []
        self._load("Includes.xml")
        for name, root in self.roots.items():
            if root.tag == "includes" and name not in self.loaded:
                self.report("unloaded-file", f"{name}:1", "not loaded by Includes.xml")

    def report(self, rule: str, src: str, message: str) -> None:
        """Record one finding; repeats collapse."""
        self.findings.add(Finding(rule, src, message))

    def _load(self, name: str, src: str = "") -> None:
        """Register ``name``'s definitions and load the files it includes."""
        if name in self.loaded:
            return
        if name not in self.roots:
            self.report("undefined-include", src or f"{name}:0", f"file {name}")
            return
        self.loaded.append(name)
        for node in self.roots[name].iterfind("constant"):  # before any included file
            if node.get("name") and node.text:
                self.constants.setdefault(node.get("name"), node.text)
        for node in elements(self.roots[name]):
            if node.tag == "include" and "file" in node.attrib:
                self._load(node.get("file"), node.src)
            elif node.tag in DEFINITIONS and node.get("name"):
                self._register(node)
            elif node.tag == "default" and node.get("type") and len(node):
                self.types.setdefault(node.get("type"), node)  # first one wins

    def _register(self, node: Node) -> None:
        """Register a definition unless Kodi's loader drops it (first one wins)."""
        name = node.get("name")
        if not (len(node) or (node.text or "").strip()):
            self.report("empty-definition", node.src, f"<{node.tag} name={name!r}>")
        elif node.find("param") is not None and node.find("definition") is None:
            self.report("empty-definition", node.src, f"{name!r} has no <definition>")
        elif name not in self.defs[node.tag]:
            self.defs[node.tag][name] = node
            if node.tag == "include":
                self.defaults[name] = params_of(node, "default")
                used = {p for _, value in values(node) for p in PARAM.findall(value)}
                self.params[name] = self.defaults[name].keys() | used
                self.reads[name] = used
                for call in node.iter("include"):  # $PARAM-named: reaches its default
                    whole = PARAM.fullmatch(include_name(call))
                    if whole and (default := self.defaults[name].get(whole[1])):
                        self.calls[call.src][0].add(default)

    def body(self, name: str) -> Node:
        """Included part of an include definition."""
        node = self.defs["include"][name]
        definition = node.find("definition")
        return node if definition is None else definition

    def check_reference(
        self, token: str, name: str, src: str, call: Node | None = None
    ) -> None:
        """
        Report a ``$VAR``/``$EXP`` with no definition; ``$PARAM`` names skip,
        as does a param value the expansion of include ``call`` drops.
        """
        kind = KINDS[token]
        if kind == "variable":
            name = name.split(",")[0]
        if (
            "$" in name
            or name in self.defs[kind]
            or self.dropped(call, f"${token}[{name}")
        ):
            return
        self.report(f"undefined-{kind}", src, f"${token}[{name}]")

    def check_references(self, root: Node) -> None:
        """Check every literal ``$VAR``/``$EXP``/``$ESCEXP`` token in ``root``."""
        calls = {
            param: call
            for call in root.iter("include")
            if "content" in call.attrib
            for param in call.iterfind("param")
        }
        for node, value in values(root):
            self.check_escexp(node.src, value)
            for token, name in REF.findall(value):
                self.check_reference(token, name, node.src, calls.get(node))

    def dropped(self, call: Node | None, ref: str) -> bool:
        """
        True when expanding include ``call`` alone leaves ``ref`` nowhere: the param
        reaches only the payload of includes Kodi skips, so Kodi never reads it.
        """
        if call is None:
            return False
        holder = Node("holder")
        holder.append(clone(call))
        kept = self.findings, self.calls, self.skipped  # a trial records nothing
        self.findings, self.calls = set(), defaultdict(lambda: (set(), set()))
        self.skipped = set()
        self.expand(holder, budget=[BUDGET])
        branches = (b for node in holder.iter() for b in getattr(node, "branch", ()))
        texts = chain((value for _, value in values(holder)), branches, self.skipped)
        self.findings, self.calls, self.skipped = kept
        return not any(ref in text for text in texts)

    def check_calls(self, root: Node) -> None:
        """Report unknown includes and params their definition never mentions."""
        tops = elements(root) if root.tag == "includes" else [root]
        for call in (c for top in tops for c in top.iter("include") if c is not top):
            name = include_name(call)
            if "file" in call.attrib or "$" in name:
                continue
            if name not in self.defs["include"]:
                self.report("undefined-include", call.src, name or "(no name)")
                continue
            self.record_call(call, name)

    def record_call(self, call: Node, name: str) -> None:
        """Record the include ``call`` reached and the params it passed."""
        targets, passed = self.calls[call.src]
        targets.add(name)
        passed.update(params_of(call, "value"))

    def check_params(self) -> None:
        """
        Report params a call site passes that no include it reached mentions:
        a call named by ``$PARAM`` passes what any of its targets or its default needs,
        and a generated call passes its mapping row's fields to whichever it picks.
        """
        for src, (targets, passed) in self.calls.items():
            known = set().union(*(self.params.get(name, ()) for name in targets))
            if src.startswith(GENERATED):
                known.update(
                    param
                    for glob, param in self.filled
                    if any(fnmatch(name, glob) for name in targets)
                )
            for param in passed - known:
                names = "/".join(sorted(targets))
                self.report("unknown-param", src, f"{names}: no param {param!r}")

    def check_ids(self, window: str, root: Node) -> None:
        """
        Expand includes into a copy of ``window`` and collect control ids used
        twice where both can load (divergent include conditions are skipped).

        :param window: Window file name.
        :param root: Parsed window.
        """
        root = clone(root)
        self.expand(root, budget=[BUDGET])
        seen = defaultdict(list)
        for control, branch in controls(root):
            seen[control.get("id")].append((control.src, branch))
        for cid, hits in seen.items():
            clashing = sorted(
                src
                for i, (src, branch) in enumerate(hits)
                if any(
                    not exclusive(branch, other)
                    for j, (_, other) in enumerate(hits)
                    if i != j
                )
            )
            if clashing:
                self.duplicates[cid, tuple(clashing)].append(window)

    def expand(
        self,
        node: Node,
        budget: list[int],
        keep: bool = False,
        path: tuple = (),
        depth: int = 0,
    ) -> None:
        """
        Resolve includes under ``node`` in place like ``ResolveIncludes``:
        ``<nested/>`` filled, params substituted, constant-false calls dropped (their
        conditions kept in ``skipped``), other conditions recorded, not evaluated.

        :param node: Element whose include children are replaced.
        :param budget: Remaining expansions, shared to stop include blow-up.
        :param keep: Keep skipped calls, as Kodi does, skipping all constant-false ones.
        :param path: Include calls (name, params) above ``node``; a repeat recurses.
        :param depth: Elements above ``node``, capped below Python's recursion limit.
        """
        skipped = self.never if keep else self.constant_false
        index = 0
        while index < len(node):
            call = node[index]
            name = include_name(call) if call.tag == "include" else None
            if name is not None and skipped(condition := call.get("condition", "")):
                if keep:
                    index += 1  # Kodi steps past it; its payload is still resolved
                else:  # Kodi reads the condition, then skips it before the name
                    self.skipped.add(f"{call.src} {condition}")
                    del node[index]
                continue
            if name not in self.defs["include"] or "file" in call.attrib:
                if name is not None and "file" not in call.attrib:
                    self.report("undefined-include", call.src, name or "(no name)")
                index += 1
                continue
            self.record_call(call, name)
            self.included.add(name)
            params = self.defaults[name] | params_of(call, "value")
            key = name, frozenset(params.items())  # same call again: never ends
            outer = path if call.stack is None else call.stack
            # or a param that grows each call: too many calls, or too deep to expand
            if key in outer or len(outer) > 200 or depth > 400:
                self.report("include-recursion", call.src, name)
                del node[index]
                continue
            budget[0] -= 1
            if budget[0] < 0:
                self.report("include-recursion", call.src, name)
                return
            payload = [c for c in elements(call) if c.tag != "param"]
            for element in payload:
                element.stack = outer  # the caller's, not the include's
            condition = call.get("condition")
            branch = call.branch + ((f"{call.src} {condition}",) if condition else ())
            inserted, resolve, inner = [], [], (*outer, key)
            for child in elements(self.body(name)):
                new = clone(child)
                new.stack = inner
                if new.tag == "nested":
                    inserted += map(clone, payload)
                elif (nested := new.find("nested")) is not None:
                    at = list(new).index(nested)
                    new[at : at + 1] = [clone(c) for c in payload]
                inserted.append(new)
                resolve.append(new)
            for new in inserted:
                new.branch = branch
            node[index : index + 1] = inserted
            for new in resolve:
                self.resolve_params(new, params, node)
        for child in elements(node):
            stack = path if child.stack is None else child.stack
            self.expand(child, budget, keep, stack, depth + 1)

    def constant_false(self, condition: str) -> bool:
        """
        True when ``condition``, or the body a bare ``$EXP`` chain ends at, is false
        whatever its infos: Kodi evaluates an include condition at load and skips it.

        :param condition: Include condition after param substitution.
        :return: Whether Kodi never loads the include.
        """
        seen = set()
        while match := WHOLE_EXP.fullmatch(condition.strip()):
            name = match[1]
            if name in seen or name not in self.defs["expression"]:
                return False
            seen.add(name)
            condition = (self.defs["expression"][name].text or "").strip()
        return fold(condition) is False

    def never(self, condition: str) -> bool:
        """
        True when ``condition`` is false once flattened, whatever its infos, so
        ``ResolveIncludes`` always skips the call.

        :param condition: Include condition after param substitution.
        :return: Whether Kodi never loads the include.
        """
        return fold(self.flatten(condition)) is False

    def set_defaults(self, control: Node) -> list[Node]:
        """
        Tags ``SetDefaults`` appends to ``control``: its type's ``<default>`` children.

        :param control: Expanded ``<control>`` element.
        :return: Default tags appended, in order.
        """
        default = self.types.get(control.get("type", ""))
        return [] if default is None else elements(default)

    def flatten(self, condition: str, seen: tuple[str, ...] = ()) -> str:
        """
        Replace each ``$EXP[name]`` with its ``[body]``, flattened, as Omega's
        ``ResolveExpressions`` does; unknown or circular names become empty.

        :param condition: Include condition after param substitution.
        :param seen: Expression names being flattened, for the circular check.
        :return: The text Kodi registers.
        """

        def body(match: re.Match) -> str:
            name = match[2]
            if match[1] == "VAR":
                return match[0]
            if name in seen or name not in self.defs["expression"]:
                return ""
            text = self.defs["expression"][name].text or ""
            return f"[{self.flatten(text, (*seen, name))}]"

        return REF.sub(body, condition)

    def resolve_params(self, node: Node, params: dict[str, str], parent: Node) -> None:
        """
        Substitute ``$PARAM[...]`` like ``ResolveParametersForNode``, checking
        references built from params and dropping forwarded undefined params.

        :param node: Element to resolve in place.
        :param params: Call-site values over definition defaults.
        :param parent: Parent of ``node``, for the drop.
        """

        def lookup(match: re.Match) -> str:
            return params.get(match[1], "")

        # A param of a call Kodi skips is never read (no $EXP in a param's value)
        unread = (
            node.tag == "param"
            and parent.tag == "include"
            and self.constant_false(parent.get("condition", ""))
        )

        def substitute(value: str) -> str | None:
            whole = PARAM.fullmatch(value)
            if whole and whole[1] not in params and node.tag == "param":
                return None
            for token, name in REF.findall(value):
                if "$PARAM[" in name and not unread:
                    self.check_reference(token, PARAM.sub(lookup, name), node.src)
            return PARAM.sub(lookup, value)

        forwarded = parent.tag == "include"
        for key, value in node.attrib.items():
            new = substitute(value)
            if new is None and key == "value" and forwarded:
                parent.remove(node)
                return
            node.set(key, new or "")
        if (node.text or "").strip():
            new = substitute(node.text)
            if new is None and forwarded:
                parent.remove(node)
            else:
                node.text = new or ""
            return
        for child in elements(node):
            self.resolve_params(child, params, node)

    def count(self, name: str) -> str:
        """
        Size what ``CGUIWindow::Prepare`` builds for window ``name``: the expanded
        tree with skipped includes left in place and control defaults added, and the
        non-constant include conditions Kodi records (one changing reloads it).

        :param name: Window file name.
        :return: One summary line.
        """
        root = clone(self.roots[name])
        self.expand(root, budget=[BUDGET], keep=True)
        nodes = [e for e in root.iter() if isinstance(e.tag, str)]
        dead = [
            e
            for e in nodes
            if e.tag == "include" and self.never(e.get("condition", ""))
        ]
        carried = {c for e in dead for c in e.iter() if isinstance(c.tag, str)}
        ctrls = [e for e in nodes if e.tag == "control"]
        added = [c for e in ctrls for tag in self.set_defaults(e) for c in tag.iter()]
        size = len(nodes) + sum(isinstance(c.tag, str) for c in added)
        branches = {b.partition(" ")[2] for e in nodes for b in e.branch}
        conditions = {self.flatten(c).strip().lower() for c in branches}
        live = sum(fold(c) is None for c in conditions if c)
        return (
            f"{name}: {size} elements, {len(ctrls)} controls, "
            f"{len(dead)} skipped includes carrying {len(carried - {*dead})} elements, "
            f"{live} live include conditions"
        )

    def migrated(self) -> list[str]:
        """Every window file, once one calls a C2 shell include (``C2_SHELLS``)."""
        windows = [name for name, root in self.roots.items() if root.tag == "window"]
        c2 = any(
            include_name(c).startswith(C2_SHELLS)
            for name in windows
            for c in self.roots[name].iter("include")
        )
        return windows if c2 else []  # C1: none

    def check_window(self, name: str) -> None:
        """Check window ``name`` as ``resolve_window`` does, then its times and ids."""
        root = self.resolve_window(name)
        self.check_times(root)
        self.check_ids(name, self.roots[name])

    def resolve_window(self, name: str) -> Node:
        """
        Check what Kodi resolves when window ``name`` loads: its includes expanded,
        then every ``$VAR``/``$EXP`` reachable from it or its include conditions.

        :param name: Window file name.
        :return: The expanded window.
        """
        root = clone(self.roots[name])
        self.check_calls(root)
        self.skipped = set()
        self.expand(root, budget=[BUDGET])
        self.expanded.append(root)
        live = name not in MEDIA_WINDOWS
        queue = [(root, live)]
        branches = {b for node in root.iter() for b in getattr(node, "branch", ())}
        for branch in branches | self.skipped:
            src, _, condition = branch.partition(" ")
            include = Node("include", {"condition": condition})
            include.src = src
            queue.append((include, live))
        self.follow(queue, name)
        return root

    def follow(self, queue: list[tuple[Node, bool]], context: str) -> None:
        """
        Check and follow every ``$VAR``/``$EXP`` in the queued elements' values, and
        each variable a plugin URL's ``…_var=`` names (the helper reads it, art/opts.py).

        :param queue: (element, live) pairs; live where media infos are checked.
        :param context: Window or ``Timers.xml`` the elements load in.
        """
        reached = {}
        while queue:
            top, live = queue.pop()
            self.check_unexpanded(top)
            for node, value in values(top):
                live_here = live and not dead(value)
                if live_here:
                    self.check_media_info(node, value, context)
                    if EMPTY_ID.search(value):
                        message = "Container() reads the focused control here"
                        self.report("empty-container-id", node.src, message)
                self.check_escexp(node.src, value)
                named = [("VAR", ref) for ref in VAR_PARAM.findall(value)]
                for token, ref in REF.findall(value) + named:
                    self.check_reference(token, ref, node.src)
                    kind, ref = KINDS[token], ref.split(",")[0]
                    if ref not in self.defs[kind]:
                        continue
                    definition = self.defs[kind][ref]
                    live_ref = live_here and not (
                        node.src.startswith(GENERATED)
                        and definition.src.startswith(GENERATED)
                        and ref.endswith(self.media_families)
                    )
                    if (kind, ref) not in reached or live_ref > reached[kind, ref]:
                        reached[kind, ref] = live_ref
                        queue.append((definition, live_ref))
        self.reached |= reached.keys()

    def check_times(self, root: Node) -> None:
        """
        Report animation ``time``/``delay`` values that are no number once
        ``ResolveConstant`` has swapped in constants: Kodi drops them silently.
        """
        timed = (  # CAnimation::Create: an animation's own only when it has no <effect>
            e
            for e in root.iter()
            if e.tag == "effect" or e.tag == "animation" and e.find("effect") is None
        )
        for node in timed:
            for key in ("time", "delay"):
                value = node.get(key, "")
                if value and not NUMBER.match(self.constants.get(value, value)):
                    self.report("undefined-constant", node.src, f'{key}="{value}"')

    def check_unexpanded(self, top: Node) -> None:
        """
        Report ``$EXP[…]`` where Kodi leaves it literal: an attribute but ``condition``,
        or text outside ``EXPANDED`` (an ``<expression>``'s body is flattened).
        """
        for node in top.iter():
            if not isinstance(node.tag, str):
                continue
            places = [
                f'{key}="{value}"'
                for key, value in node.attrib.items()
                if key != "condition" and "$EXP[" in value
            ]
            if node.tag not in EXPANDED and "$EXP[" in (node.text or ""):
                places.append(f"<{node.tag}>{node.text.strip()}")
            for place in places:
                self.report("unexpanded-expression", node.src, f"{place} stays literal")

    def check_escexp(self, src: str, value: str) -> None:
        """Report ``$ESCEXP[…]`` in ``value``, which Kodi leaves literal."""
        for token in ESCEXP.findall(value):
            self.report("escaped-expression", src, f"{token} stays literal")

    def check_media_info(self, node: Node, value: str, context: str) -> None:
        """
        Record label-form container infos with no id in ``value``: they read only a
        media window's view, so in ``context`` (not a media window) they are empty.

        :param node: Element holding ``value``; an expression is named in the finding.
        :param value: Text or attribute value.
        :param context: Non-media window or ``Timers.xml`` that reaches it.
        """
        owner = f" in expression {node.get('name')}" if node.tag == "expression" else ""
        for info in MEDIA_INFO.findall(value):
            self.media_info[node.src, f"{info} with no id{owner}"].add(context)

    def check_timers(self, root: Node) -> None:
        """
        Check what Kodi reads in ``Timers.xml`` for media infos and for references it
        leaves literal: it skips includes, so ``<include>``, ``<constant>``, ``$EXP``
        and ``$PARAM`` anywhere; ``$VAR`` everywhere but action text (checked defined).

        :param root: Parsed ``Timers.xml``.
        """
        for node in root.iter():
            if node.tag in TIMER_IGNORED:
                name = node.get("name") or include_name(node)
                self.report(
                    "timer-unresolved", node.src, f"<{node.tag}> {name} is ignored"
                )
        for node, condition, action in timer_reads(root):
            for value in (condition, action):
                self.check_media_info(node, value, "Timers.xml")
                self.check_escexp(node.src, value)
            for ref in CONDITION_REF.findall(condition) + INCLUDE_REF.findall(action):
                self.report("timer-unresolved", node.src, f"{ref} stays literal")
            if action:  # its $VARs resolve when the action runs: checked and followed
                text = Node(node.tag)
                text.text, text.src = INCLUDE_REF.sub("", action), node.src
                self.follow([(text, False)], "Timers.xml")

    def family(self, kind: str, name: str) -> tuple[str, str] | None:
        """``(kind, name less its suffix)`` for a per-window or per-scope definition."""
        name = re.sub(r"__\d+$", "", name)  # a part the builder split off (`split`)
        suffix = next((s for s in self.window_families if name.endswith(s)), None)
        return suffix and (kind, name.removesuffix(suffix))

    def check_unreferenced(self, reach: set[tuple[str, str]]) -> None:
        """
        Report generated variables and expressions that no linted window reaches,
        through its values or include conditions, unless another window's (or scope's)
        copy is reached, or it is a constant the builder folded into its readers.

        :param reach: (kind, name) pairs another setting's build reaches: not reported.
        """
        reached = self.reached | reach
        mounted = {self.family(*key) for key in reached} - {None}
        for kind in KINDS.values():
            for name, node in self.defs[kind].items():
                if (
                    node.src.startswith(GENERATED)
                    and not name.endswith(UNMIGRATED)
                    and (kind, name) not in reached
                    and self.family(kind, name) not in mounted
                    and (node.text or "").strip() not in ("true", "false")
                ):
                    self.report("unreferenced-definition", node.src, f"{kind} {name}")

    def check_unreached(self, reach: set[tuple[str, str]]) -> None:
        """
        Report skin (not generated) includes, variables and expressions no window
        reaches under any setting.

        :param reach: (kind, name) pairs ``skin_reach.py`` found reached in some build.
        """
        for kind, defs in self.defs.items():
            for name, node in defs.items():
                if not node.src.startswith(GENERATED) and (kind, name) not in reach:
                    self.report("unreached-definition", node.src, f"{kind} {name}")

    def check_declared_params(self) -> None:
        """Report params an include declares but its definition never reads."""
        for name, node in self.defs["include"].items():
            for param in node.iterfind("param"):
                if param.get("name") not in self.reads[name]:
                    message = f"{name}: {param.get('name')!r} is never read"
                    self.report("unread-param", param.src, message)

    def check_constant_params(
        self, outside: Sequence[tuple[str, dict[str, str]]]
    ) -> None:
        """
        Report an include param with one literal value at every call that can reach
        it: the default no call overrides, or one value every call passes.

        :param outside: ``(include glob, params)`` of the template calls.
        """
        calls = [
            *outside,
            *(
                (PARAM.sub("*", include_name(call)), params_of(call, "value"))
                for file, root in self.roots.items()
                if not file.startswith(GENERATED)
                for call in root.iter("include")
                if include_name(call) and "file" not in call.attrib
            ),
        ]
        for name, node in self.defs["include"].items():
            callers = [params for glob, params in calls if fnmatchcase(name, glob)]
            if not callers:
                continue
            for param in sorted(self.params[name]):
                default = self.defaults[name].get(param, "")
                seen = {params.get(param, default) for params in callers}
                value = seen.pop()
                if seen or PARAM.search(value) or FIELD.search(value):
                    continue
                passed = sum(param in params for params in callers)
                declared = node.find(f"param[@name='{param}']")
                message = (
                    f"{name}: {param!r} is {value!r} at every call"
                    if passed
                    else f"{name}: no call passes {param!r}, always {value!r}"
                )
                src = node.src if declared is None else declared.src
                self.report("constant-param", src, message)

    def call_graph(self, outside: Sequence[tuple[str, dict[str, str]]]) -> list[Call]:
        """
        Every include call in a window or a registered definition, generated files
        too, and the template calls whose name holds more than a placeholder.

        :param outside: ``(include glob, params)`` of the template calls.
        :return: One ``Call`` per call site.
        """
        calls = [  # a template's row field takes any value; a whole one, its field's
            Call(
                None,
                glob,
                {
                    k: v if FIELD.fullmatch(v) else FIELD.sub("*", v)
                    for k, v in params.items()
                },
            )
            for glob, params in outside
            if glob.strip("*")
        ]
        for root in self.roots.values():
            tops = elements(root) if root.tag == "includes" else [root]
            for top in tops:
                name = top.get("name") if top.tag == "include" else None
                if name and self.defs["include"].get(name) is not top:
                    continue  # a later definition of the name: never loaded
                calls += (
                    Call(name, include_name(call), params_of(call, "value"))
                    for call in top.iter("include")
                    if call is not top and "file" not in call.attrib
                )
        return calls

    def check_unreached_defaults(
        self,
        outside: Sequence[tuple[str, dict[str, str]]],
        fields: dict[str, set[str]],
    ) -> None:
        """
        Report a param default no mount falls back to: every call that can reach the
        include passes the param, none by forwarding a ``$PARAM`` its caller can lack
        (Kodi drops that one, ``ResolveParametersForNode``). Bare params are the aim.

        :param outside: ``(include glob, params)`` of the template calls.
        :param fields: Every value each mapping row field takes, from ``field_values``.
        """
        calls = self.call_graph(outside)
        literal, globs, dispatch = defaultdict(set), set(), {}

        def aim(call: Call, glob: str) -> None:
            if "*" not in glob:
                literal[glob].add(call)
            elif glob.strip("*"):  # a value that is all placeholder names no include
                globs.add((glob, call))

        for call in calls:
            whole = PARAM.fullmatch(call.name)
            if whole and call.owner:  # targets: the values its owner's param takes
                dispatch[call] = whole[1], set()
            else:
                aim(call, PARAM.sub("*", call.name))

        def callers(name: str) -> set[Call]:
            return literal[name] | {c for glob, c in globs if fnmatchcase(name, glob)}

        def taken(name: str, param: str, seen: frozenset) -> set[str]:
            defaults = self.defaults[name]
            found = {defaults[param]} if param in defaults else set()
            if (name, param) in seen:
                return found
            for call in callers(name):
                value = call.params.get(param)
                whole = PARAM.fullmatch(value or "")
                if whole and call.owner:
                    found |= taken(call.owner, whole[1], seen | {(name, param)})
                elif FIELD.fullmatch(value or ""):  # a row field: every value it takes
                    found |= fields.get(value[1:-1], {"*"})
                elif value is not None:
                    found.add(PARAM.sub("*", value))
            return found

        while grown := [
            (call, glob)
            for call, (param, known) in dispatch.items()
            for glob in taken(call.owner, param, frozenset()) - known
        ]:
            for call, glob in grown:
                dispatch[call][1].add(glob)
                aim(call, glob)

        def unset(name: str, param: str, seen: frozenset = frozenset()) -> bool:
            if param in self.defaults[name] or (name, param) in seen:
                return False
            return any(lacks(c, param, seen | {(name, param)}) for c in callers(name))

        def lacks(call: Call, param: str, seen: frozenset = frozenset()) -> bool:
            if param not in call.params:
                return True
            whole = PARAM.fullmatch(call.params[param])
            return bool(whole and call.owner and unset(call.owner, whole[1], seen))

        for name, node in self.defs["include"].items():
            if not (mounts := callers(name)):
                continue
            for param in node.iterfind("param"):
                key = param.get("name")
                default = self.defaults[name].get(key)
                if default and not any(lacks(call, key) for call in mounts):
                    message = f"{name}: every call passes {key!r}, default {default!r}"
                    self.report("unreached-default", param.src, message)

    def check_empty_controls(self) -> None:
        """Report controls with no children and no attribute but ``type``."""
        for file, root in self.roots.items():
            owners = elements(root) if root.tag == "includes" else [root]
            for owner in owners:
                name = owner.get("name", file)
                for control in owner.iter("control"):
                    if control.attrib.keys() - {"type"} or elements(control):
                        continue
                    if not any(fnmatchcase(name, glob) for glob in EMPTY_CONTROLS):
                        message = f'<control type="{control.get("type")}" /> in {name}'
                        self.report("empty-control", control.src, message)

    def check_buried_nested(self) -> None:
        """
        Report a ``<nested />`` Omega's ``InsertNested`` never fills: any but a top
        element's first direct one, so the caller's content is dropped there.
        """
        for name in self.defs["include"]:
            for top in elements(self.body(name)):
                filled = top.find("nested")  # FirstChildElement("nested")
                for nested in top.iter("nested"):
                    if nested is not top and nested is not filled:
                        message = (
                            f"{name}: Kodi fills only a top element's first <nested />"
                        )
                        self.report("buried-nested", nested.src, message)

    def lint(
        self,
        windows: list[str] | None = None,
        reach: set[tuple[str, str]] | None = None,
        outside: Sequence[tuple[str, dict[str, str]]] = (),
        fields: dict[str, set[str]] = {},
    ) -> set[Finding]:
        """
        Run every rule over the given windows, or over every loaded file.

        :param windows: Window file names; ``None`` lints the whole skin.
        :param reach: Every-setting union from ``skin_reach.py``, if one was saved.
        :param outside: ``(include glob, params)`` of the template calls.
        :param fields: Every value each mapping row field takes (read only).
        :return: All findings.
        """
        for name, root in self.roots.items():
            if windows is not None:
                if name in windows:
                    self.check_window(name)
                continue
            if name == "Timers.xml":  # check_timers reads only what Kodi reads
                continue
            if root.tag == "includes" and name not in self.loaded:
                continue
            self.check_references(root)
            self.check_calls(root)
            if root.tag == "window":
                self.check_ids(name, root)
        if "Timers.xml" in self.roots:  # before check_unreferenced: its $VARs are read
            self.check_timers(self.roots["Timers.xml"])
        if windows is not None:
            self.check_unreferenced(reach or set())
            if reach is not None:
                self.check_unreached(reach)
            self.check_declared_params()
            self.check_constant_params(outside)
            self.check_unreached_defaults(outside, fields)
            self.check_empty_controls()
        for (src, info), contexts in self.media_info.items():
            message = MEDIA_MESSAGE.format(info=info, where=", ".join(sorted(contexts)))
            self.report("media-window-info", src, message)
        self.check_params()
        self.check_buried_nested()
        for (cid, srcs), windows in self.duplicates.items():
            where = ", ".join(
                f"{src} ×{n}" if n > 1 else src for src, n in Counter(srcs).items()
            )
            shown = first_three(windows)
            self.report("duplicate-id", srcs[0], f"id {cid}: {where} [{shown}]")
        return self.findings


def check_textures(skin: Path) -> Iterator[Finding]:
    """
    Report textures with a colour other than white under fully transparent pixels;
    Kodi samples them with ``GL_LINEAR``, which blends it into the visible edge.

    :param skin: Skin root directory.
    :return: One finding per texture, naming its first offending frame.
    """
    for path in sorted((skin / "media").rglob("*.*png")):
        for n, frame in enumerate(ImageSequence.Iterator(Image.open(path))):
            r, g, b, a = frame.convert("RGBA").split()
            darkest = ImageChops.darker(ImageChops.darker(r, g), b)
            visible = a.point(lambda v: v and 255)
            if ImageChops.lighter(darkest, visible).getextrema()[0] < 255:
                frame_no = f" (frame {n})" if n else ""
                message = f"not white under transparent pixels{frame_no}"
                yield Finding("texture-clear", f"{path.relative_to(skin)}:0", message)
                break


def check_strings(skin: Path) -> Iterator[Finding]:
    """
    Report a string id defined twice in a ``strings.po`` (Kodi keeps the first) or
    outside ``SKIN_STRINGS``, where Piers' ``$LOCALIZE`` reads Kodi's own string.

    :param skin: Skin root directory.
    :return: One finding per repeat or stray id, at its line.
    """
    for path in sorted((skin / "language").glob("*/strings.po")):
        seen = {}
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines, 1):
            if match := re.fullmatch(r'msgctxt "#(\d+)"', line.strip()):
                src = f"{path.relative_to(skin)}:{number}"
                if (first := seen.setdefault(match[1], number)) != number:
                    message = f"#{match[1]} again (first at line {first})"
                    yield Finding("duplicate-string", src, message)
                if int(match[1]) not in SKIN_STRINGS:
                    yield Finding(
                        "string-range", src, f"#{match[1]} not in 31000-31999"
                    )


def check_comments(skin: Path) -> Iterator[Finding]:
    """
    Report a comment in ``16x9`` over two lines or ``COMMENT_LENGTH`` characters, bar
    window-name headers, and a builder template's ``note`` over ``NOTE_LENGTH``.

    :param skin: Skin root directory.
    :return: One finding per long comment or note, at its first line.
    """
    for path in sorted((skin / "16x9").glob("*.xml")):
        text = path.read_text(encoding="utf-8")
        for match in COMMENT.finditer(text):
            lines = match[2].strip().splitlines()
            longest = max((len(line.strip()) for line in lines), default=0)
            if not match[1] and (len(lines) > 2 or longest > COMMENT_LENGTH):
                number = text.count("\n", 0, match.start()) + 1
                message = f"{len(lines)} lines, {longest} characters at most"
                yield Finding(
                    "long-comment", f"{path.relative_to(skin)}:{number}", message
                )
    for path in sorted((skin / "extras/templates").rglob("*.json")):
        text = path.read_text(encoding="utf-8")
        for match in NOTE.finditer(text):
            if len(match[1]) > NOTE_LENGTH:
                number = text.count("\n", 0, match.start()) + 1
                yield Finding(
                    "long-comment",
                    f"{path.relative_to(skin)}:{number}",
                    f"note of {len(match[1])} characters",
                )


def window_metadata(skin: Path) -> dict[str, dict[str, str]]:
    """
    Builder windows and their metadata, from ``mappings_windows.json``.

    :param skin: Skin root directory.
    :return: {window: metadata}; empty if the skin has no mappings.
    """
    path = skin / "extras/templates/mappings/mappings_windows.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text())["windows"]["metadata"]


def media_families(skin: Path) -> tuple[str, ...]:
    """
    Name suffixes of the generated per-window definitions of the builder's media
    windows: the ``mappings_windows.json`` windows with ``mode`` ``media``.

    :param skin: Skin root directory.
    :return: Suffixes such as ``_videos``; none if the skin has no mappings.
    """
    return tuple(
        f"_{w}" for w, meta in window_metadata(skin).items() if meta["mode"] == "media"
    )


def window_families(skin: Path) -> tuple[str, ...]:
    """
    Name suffixes of the generated per-window and per-scope definitions: one for each
    ``mappings_windows.json`` window and each ``scope`` they name (C1 names none).

    :param skin: Skin root directory.
    :return: Suffixes such as ``_home``, ``_widgets``; none without mappings.
    """
    metadata = window_metadata(skin)
    names = set(metadata) | {
        meta["scope"] for meta in metadata.values() if "scope" in meta
    }
    return tuple(f"_{name}" for name in sorted(names))


def filled_params(skin: Path) -> frozenset[tuple[str, str]]:
    """
    Params the include templates fill per mapping row (a ``{field}`` in the value),
    with the call's name as a glob: a placeholder or ``$PARAM`` in it matches anything,
    and a name that is nothing else (``$PARAM[base]``) is dropped: it names no include.

    :param skin: Skin root directory.
    :return: ``(include glob, param)`` pairs; none if the skin has no templates (C1).
    """
    return frozenset(
        (glob, param)
        for glob, params in template_calls(skin)
        if glob.strip("*")
        for param, value in params.items()
        if FIELD.search(value)
    )


def template_calls(skin: Path) -> list[tuple[str, dict[str, str]]]:
    """
    Include calls in the include templates, a placeholder or ``$PARAM`` in a name
    matching anything.

    :param skin: Skin root directory.
    :return: ``(include glob, params)`` per call; none without templates (C1).
    """
    return [
        (FIELD.sub("*", PARAM.sub("*", call.get("content"))), params_of(call, "value"))
        for path in sorted((skin / "extras/templates/includes").glob("*.xml"))
        for call in ET.parse(path).iter("include")
        if "content" in call.attrib
    ]


def field_values(skin: Path) -> dict[str, set[str]]:
    """
    Every value a mapping row's field can take: the rows' and placeholders' own, and
    the items of each config its ``config_fields`` names (a ``{…}`` matching any).

    :param skin: Skin root directory.
    :return: {field: values, a placeholder as ``*``}; empty without templates (C1).
    """
    templates = skin / "extras/templates"
    configs = {}
    for path in sorted(templates.glob("configs/*.json")):
        configs |= json.loads(path.read_text("utf-8"))["configs"]
    found = defaultdict(set)
    for path in sorted(templates.glob("mappings/*.json")):
        for mapping in json.loads(path.read_text("utf-8")).values():
            rows = [
                mapping.get("placeholders", {}),
                *mapping.get("metadata", {}).values(),
            ]
            for field, value in chain.from_iterable(row.items() for row in rows):
                if isinstance(value, str):
                    found[field].add(FIELD.sub("*", value))
            for fields in mapping.get("config_fields", {}).values():
                for field, key in fields.items():
                    for name, config in configs.items():
                        if fnmatchcase(name, FIELD.sub("*", key)):
                            found[field].update(
                                FIELD.sub("*", item) for item in config["items"]
                            )
    return found


def property_glob(name: str) -> str:
    """
    A window property name as Kodi keys it (any case), a built part as ``*``;
    empty when it can't be a name or spells out too little to tell (``*_*``).

    :param name: Property name as written, tokens and placeholders included.
    :return: Lower-case glob, or "".
    """
    glob = NAME_TOKEN.sub("*", name).lower()
    return glob if PROPERTY_NAME.fullmatch(glob) and SPELLED.search(glob) else ""


def meets(name: str, others: set[str]) -> bool:
    """
    True when glob ``name`` and one of ``others`` can name the same property.

    :param name: Property glob.
    :param others: Property globs.
    :return: Whether either matches the other.
    """
    return any(fnmatchcase(name, o) or fnmatchcase(o, name) for o in others)


def python_properties(helper: Path) -> tuple[list, list, list]:
    """
    Window properties the helper's Python and context menu (``addon.xml``) write and
    read by a name they spell out (a string, or a name its function or module
    assigns one), and every string in the Python.

    :param helper: Helper add-on root.
    :return: (writes, reads, strings) as ``(glob, src)`` lists.
    """
    trees = {
        path.relative_to(helper): ast.parse(path.read_text("utf-8"))
        for path in sorted([*helper.glob("*.py"), *helper.glob("resources/**/*.py")])
    }

    def spelled(node: ast.AST, names: dict[str, str]) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.JoinedStr):
            return "".join(
                (
                    spelled(v.value, names) or "*"
                    if isinstance(v, ast.FormattedValue)
                    else v.value
                )
                for v in node.values
            )
        return names.get(getattr(node, "id", getattr(node, "attr", None)))

    def assigned(nodes: Iterator[ast.AST], names: dict[str, str]) -> dict[str, str]:
        found = dict(names)
        for node in nodes:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                if (text := spelled(node.value, names)) is not None:
                    found.setdefault(node.targets[0].id, text)
        return found

    def called(node: ast.AST) -> str:
        node = node.func if isinstance(node, ast.Call) else node
        return getattr(node, "id", getattr(node, "attr", ""))

    constants = assigned(chain.from_iterable(t.body for t in trees.values()), {})
    lines = (helper / "addon.xml").read_text("utf-8").splitlines()
    texts = [(f"addon.xml:{n}", line) for n, line in enumerate(lines, 1)]
    writes, reads, strings = [], [], []
    for path, tree in trees.items():
        for node in ast.walk(tree):
            src = f"{path}:{getattr(node, 'lineno', 0)}"
            if isinstance(node, (ast.Constant, ast.JoinedStr)):
                if text := spelled(node, constants):
                    texts.append((src, text))
                    strings.append((property_glob(text), src))
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            names = assigned(ast.walk(node), constants)
            for call in ast.walk(node):
                if not (isinstance(call, ast.Call) and call.args):
                    continue
                name, how = spelled(call.args[0], names), called(call)
                glob = property_glob(name or "")
                if glob and (
                    how == "window_property"
                    or how in PYTHON_ACCESS
                    and called(call.func.value) in WINDOWS
                ):
                    entry = glob, f"{path}:{call.lineno}"
                    (reads if how == "getProperty" else writes).append(entry)
    text_writes, text_reads = text_properties(texts)
    return writes + text_writes, reads + text_reads, strings


def text_properties(texts: list[tuple[str, str]]) -> tuple[list, list]:
    """
    Window properties ``SetProperty``/``ClearProperty`` builtins write and
    ``Window(…).Property(…)`` infos read in each text.

    :param texts: ``(src, text)`` pairs.
    :return: (writes, reads) as ``(glob, src)`` lists.
    """
    writes, reads = [], []
    for src, text in texts:
        for names, found in (
            (WINDOW_PROPERTY.findall(text), reads),
            (SET_PROPERTY.findall(NAME_TOKEN.sub("*", text)), writes),
        ):
            found += ((glob, src) for n in names if (glob := property_glob(n)))
    return writes, reads


def skin_properties(skin: Path, trees: list[Node]) -> tuple[list, list]:
    """
    Window properties the skin's XML, generated XML and builder templates write
    (``SetProperty``, ``ClearProperty``) and read (``Window(…).Property(…)``).

    :param skin: Skin root directory.
    :param trees: Parsed files and expanded windows (their params filled in).
    :return: (writes, reads) as ``(glob, src)`` lists.
    """
    texts = [(node.src, value) for tree in trees for node, value in values(tree)]
    for path in sorted((skin / "extras/templates").rglob("*.*")):
        lines = path.read_text("utf-8").splitlines()
        texts += ((f"{path.name}:{n}", line) for n, line in enumerate(lines, 1))
    return text_properties(texts)


def check_properties(skin: Path, trees: list[Node], helper: Path) -> Iterator[Finding]:
    """
    Report window properties written but never read, or read but never written,
    across the skin and the helper's Python (Kodi keys them in any case).

    :param skin: Skin root directory.
    :param trees: Parsed files and expanded windows (their params filled in).
    :param helper: Helper add-on root.
    :return: One finding per property, at its first place.
    """
    skin_writes, skin_reads = skin_properties(skin, trees)
    py_writes, py_reads, strings = python_properties(helper)
    written = {n for n, _ in skin_writes + py_writes} | PROPERTIES.keys()
    read = {n for n, _ in skin_reads + py_reads} | PROPERTIES.keys()
    checks = (
        (skin_writes + py_writes, read, "written, never read"),
        (skin_reads + py_reads, written, "read, never written"),
    )
    for found, needs, problem in checks:
        places = defaultdict(list)
        for name, src in found:
            places[name].append(src)
        for name, srcs in places.items():
            # a Python string elsewhere may be the name, passed in a variable
            maybe = {glob for glob, src in strings if glob and src not in srcs}
            if not meets(name, needs | maybe):
                yield Finding("window-property", srcs[0], f"{name}: {problem}")


def is_accepted(finding: Finding) -> bool:
    """
    True when ``ACCEPTED`` lists ``finding`` (its rule, file and message start), a
    runtime id in the message read as ``{id}``.
    """
    file = location(finding)[0]
    message = RUNTIME_ID.sub("{id}", finding.message)
    return any(
        finding.rule == rule and file == where and message.startswith(start)
        for rule, where, start in ACCEPTED
    )


def location(finding: Finding) -> tuple[str, int]:
    """Sort key: file name, then numeric line."""
    file, _, line = finding.src.rpartition(":")
    return file, int(line)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("skin", type=Path, help="skin root directory")
    parser.add_argument("--generated", type=Path, help="existing build_offline output")
    parser.add_argument(
        "--exclude", action="append", default=[], help="hide findings in files (glob)"
    )
    parser.add_argument(
        "--all", action="store_true", help="lint every file, not just C2 windows"
    )
    parser.add_argument(
        "--window", action="append", default=[], help="also lint this window file"
    )
    parser.add_argument(
        "--count", action="store_true", help="size each window's prepared tree"
    )
    parser.add_argument("--reach", type=Path, help="skin_reach.py --json output")
    args = parser.parse_args()
    reach = args.reach and {
        tuple(name.split(" ", 1)) for name in json.loads(args.reach.read_text())["all"]
    }

    with tempfile.TemporaryDirectory() as name:
        generated = args.generated
        if not generated:
            generated = Path(name)
            print(f"build: {build_isolated(args.skin, generated)}")
        files = {p.name: p for p in sorted((args.skin / "16x9").glob("*.xml"))}
        files |= {p.name: p for p in sorted((generated / "16x9").glob("*.xml"))}
        skin = Skin(
            list(files.values()),
            media_families(args.skin),
            window_families(args.skin),
            filled_params(args.skin),
        )
        windows = None if args.all else sorted({*skin.migrated(), *args.window}) or None
        if windows:
            print(f"windows: {', '.join(windows)}")
        findings = (
            skin.lint(
                windows, reach, template_calls(args.skin), field_values(args.skin)
            )
            | set(check_textures(args.skin))
            | set(check_strings(args.skin))
            | set(check_comments(args.skin))
        )
        if windows:
            trees = [*skin.roots.values(), *skin.expanded]
            findings |= set(check_properties(args.skin, trees, HELPER))
        if args.count:  # after lint: expanding again records calls and findings
            for window in windows or sorted(skin.roots):
                if skin.roots[window].tag == "window":
                    print(skin.count(window))

    # with --reach the union decides what another setting reads: no family stands in
    reach_decides = {"unreferenced-definition"} if reach else set()
    accepted = {f for f in findings if f.rule not in reach_decides and is_accepted(f)}
    shown = [
        f
        for f in findings - accepted
        if not any(fnmatch(location(f)[0], glob) for glob in args.exclude)
    ]
    by_rule = defaultdict(list)
    for finding in sorted(shown, key=lambda f: (location(f), f.message)):
        by_rule[finding.rule].append(finding)
    for rule, group in sorted(by_rule.items()):
        print(f"\n== {rule} ({'error' if rule in ERRORS else 'warning'}, {len(group)})")
        for finding in group:
            print(f"  {finding.src}  {finding.message}")
    errors = sum(f.rule in ERRORS for f in shown)
    excluded = len(findings) - len(accepted) - len(shown)
    hidden = f", {excluded} excluded" if args.exclude else ""
    print(
        f"\n{errors} errors, {len(shown) - errors} warnings{hidden}"
        f" ({len(accepted)} accepted, ACCEPTED)"
    )
    sys.exit(bool(errors))


if __name__ == "__main__":
    main()
