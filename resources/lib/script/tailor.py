# author: realcopacetic

"""
Home laid out from the library: reads a skin's recipe (a JSON file of menu orders and
rows, each with the condition it suits), surveys the library and writes the menu and
rows that fit into a new profile's runtime state (service/monitor.py), then says what
it did on one card (script/actions.py, tailor).
"""

import copy
import json
import re

import xbmc
import xbmcgui

from resources.lib.builders.logic import RuleEngine
from resources.lib.builders.runtime import RuntimeStateManager
from resources.lib.library.survey import survey
from resources.lib.script import wizard
from resources.lib.shared import logger as log
from resources.lib.shared.json import read_json
from resources.lib.shared.settle import WIZARD
from resources.lib.shared.utilities import (
    condition,
    expand_localize,
    home,
    json_call,
    window_property,
)

# The skin's recipe, relative to its folder: shipping the file opts the skin in.
RECIPE = "extras/wizards/home.json"
# Home window property: the card's message and the titles with gaps, as JSON, from
# the layout's writing until the card is answered. A skin's wizard reads it as a flag.
TAILORED = "helper_tailored"
IDENTITY = {"runtime_id", "mapping_item", "parent"}
TOKEN = re.compile(r"\{(\w+)\}")
REFRESH = {
    "movies": ("VideoLibrary.RefreshMovie", "movieid"),
    "tvshows": ("VideoLibrary.RefreshTVShow", "tvshowid"),
}
# Kodi looks titles up one at a time: seconds between checks, checks with no change.
POLL, QUIET_POLLS = 3, 4


def fill(text: str, facts: dict[str, int]) -> str:
    """
    Replace each ``{fact}`` with its number; other braces stay, e.g. a path's JSON.

    :param text: A condition or a sentence.
    :param facts: The survey's facts.
    :return: The text with every known fact filled in.
    """
    return TOKEN.sub(lambda m: str(facts.get(m[1], m[0])), text)


def untouched(manager: RuntimeStateManager, mapping: str) -> bool:
    """
    True while a mapping's rows are the skin's defaults, in order, with nothing set.

    :param manager: The skin's runtime state.
    :param mapping: Mapping name, e.g. widgets.
    """
    defaults = manager.mappings[mapping].get("default_order", [])
    rows = manager.runtime_state.get(mapping, [])
    return [row["mapping_item"] for row in rows] == defaults and all(
        row.keys() <= IDENTITY for row in rows
    )


def plan(
    recipe: dict, facts: dict[str, int], manager: RuntimeStateManager
) -> tuple[dict[str, list[dict]], dict[str, list[str]]]:
    """
    The menu and rows of the recipe that suit the facts.

    :param recipe: The skin's recipe.
    :param facts: The survey's facts.
    :param manager: The skin's runtime state, for stable ids.
    :return: (entries by mapping, what each menu item's rows are called).
    """
    rules = RuleEngine()
    suits = lambda when: not when or rules.evaluate(fill(when, facts), runtime=True)
    menu, rows = recipe["menu_mapping"], recipe["rows_mapping"]
    order = next(m["order"] for m in recipe["menus"] if suits(m.get("when")))
    kept = [item for item in order if suits(recipe.get("items", {}).get(item))]
    chosen, said = [], {item: [] for item in kept}
    for row in recipe["rows"]:
        if row["parent"] not in said or not suits(row.get("when")):
            continue
        fields = dict(row.get("fields", {}))
        for variant in row.get("variants", []):
            if suits(variant.get("when")):
                fields.update(variant["fields"])
                break
        chosen.append({"mapping_item": row["item"], **fields, "parent": row["parent"]})
        if says := row.get("says"):
            said[row["parent"]].append(fill(expand_localize(says), facts))
    entries = {
        menu: manager.seeded_entries(menu, [{"mapping_item": i} for i in kept]),
        rows: manager.seeded_entries(rows, chosen),
    }
    return entries, said


def summary(
    recipe: dict, facts: dict[str, int], said: dict[str, list[str]], labels: dict
) -> str:
    """
    The card's message: what was found, each menu item's rows, what is missing.

    :param recipe: The skin's recipe; its card holds the sentences.
    :param facts: The survey's facts.
    :param said: Row names by menu item, from plan().
    :param labels: The menu mapping's metadata, for each item's label.
    """
    card, rules = recipe["card"], RuleEngine()
    counted = [
        fill(expand_localize(part["says"]), facts)
        for part in card.get("counted", [])
        if rules.evaluate(fill(part.get("when", "true"), facts), runtime=True)
    ]
    lines = [f"{expand_localize(card['intro'])} {card['join'].join(counted)}"]
    lines += [
        f"[B]{expand_localize(labels[item]['label'])}[/B]  {card['join'].join(names)}"
        for item, names in said.items()
        if names
    ]
    if facts["gaps"] and "gaps" in card:
        lines += ["", fill(expand_localize(card["gaps"]), facts)]
    return "[CR]".join(lines)


def look_up(gaps: dict[str, list[int]], heading: str, found: str) -> None:
    """
    Ask Kodi to look up each title again, in the background, under a progress bar
    that follows how many are still short of a picture or a description.

    :param gaps: Ids by library key, from the survey.
    :param heading: The progress bar's heading.
    :param found: The closing notice, with {found} for how many were filled.
    """
    whole = sum(len(ids) for ids in gaps.values())
    for key, ids in gaps.items():
        method, name = REFRESH[key]
        for dbid in ids:
            json_call(method, params={name: dbid}, parent="tailor")
    monitor, progress = xbmc.Monitor(), xbmcgui.DialogProgressBG()
    progress.create(heading)
    left, quiet = whole, 0
    try:
        while left and quiet < QUIET_POLLS and not monitor.waitForAbort(POLL):
            now = survey()[0]["gaps"]
            quiet = quiet + 1 if now == left else 0
            left = now
            progress.update(100 * (whole - left) // whole)
    finally:
        progress.close()
    xbmcgui.Dialog().notification(
        heading, found.replace("{found}", str(whole - left)), time=6000
    )


def lay_out(path: str, manager: RuntimeStateManager) -> bool:
    """
    Survey the library and write the recipe's layout for it over a Home still at the
    skin's defaults, leaving the card's message for ask().

    :param path: The recipe's JSON file.
    :param manager: The skin's runtime state.
    :return: True when a layout was written.
    """
    recipe = read_json(path, {})
    if not recipe or not all(
        untouched(manager, recipe[key]) for key in ("menu_mapping", "rows_mapping")
    ):
        return False
    facts, gaps = survey(recipe.get("counts"))
    log.info(f"tailor → {facts}")
    if not RuleEngine().evaluate(fill(recipe.get("when", "true"), facts), runtime=True):
        return False
    entries, said = plan(recipe, facts, manager)
    manager.replace_entries(entries)
    labels = manager.mappings[recipe["menu_mapping"]]["metadata"]
    card = {"message": summary(recipe, facts, said, labels), "gaps": gaps}
    window_property(TAILORED, value=json.dumps(card))
    return True


def ask(path: str) -> str | None:
    """
    The card: what Home was made from, with up to three answers. Its look-up answer
    is offered only while titles have gaps, and runs here once the cover is down.

    :param path: The recipe's JSON file; its card holds the labels and entries.
    :return: yes, no, custom or back; None when no layout left a card.
    """
    if not (left := home().getProperty(TAILORED)):
        return None
    card, laid = copy.copy(read_json(path, {})["card"]), json.loads(left)
    if not any(laid["gaps"].values()):
        card.pop("custom", None)
    answer = wizard._ask({**card, "message": laid["message"]})
    wizard._below()
    for entry in card.get(f"on_{answer}", []):
        if not entry.get("condition") or condition(entry["condition"]):
            wizard._run(entry)
    if answer == "custom":
        cover(False)
        whole = str(sum(len(ids) for ids in laid["gaps"].values()))
        look_up(
            laid["gaps"],
            expand_localize(card["looking"]).replace("{gaps}", whole),
            expand_localize(card["found"]),
        )
    return answer


def cover(on: bool) -> None:
    """
    Raise or drop the skin's wizard cover; dropping it clears the card too.

    :param on: True to cover Home.
    """
    if on:
        home().setProperty(WIZARD, "asking")
    else:
        for name in (WIZARD, TAILORED):
            window_property(name)
