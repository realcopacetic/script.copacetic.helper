# author: realcopacetic, sualfred

"""
Kodi JSON-RPC video library rows as the helper's canonical item dicts, and the
properties each media type asks for. Used by library/library.py and the handlers.
"""

from resources.lib.library.setter import TAG_TYPES

_JSON_TO_CANONICAL = {
    spec["json"]: canonical for canonical, spec in TAG_TYPES.items() if spec.get("json")
}

JSON_PROPERTIES = {
    "episode": [
        "title",
        "genre",
        "plot",
        "votes",
        "rating",
        "writer",
        "firstaired",
        "playcount",
        "runtime",
        "director",
        "productioncode",
        "season",
        "episode",
        "originaltitle",
        "showtitle",
        "streamdetails",
        "lastplayed",
        "file",
        "resume",
        "tvshowid",
        "dateadded",
        "art",
        "specialsortseason",
        "specialsortepisode",
        "userrating",
        "seasonid",
    ],
    "movie": [
        "title",
        "genre",
        "year",
        "rating",
        "director",
        "trailer",
        "tagline",
        "plot",
        "plotoutline",
        "originaltitle",
        "lastplayed",
        "playcount",
        "writer",
        "studio",
        "mpaa",
        "country",
        "runtime",
        "set",
        "streamdetails",
        "top250",
        "votes",
        "file",
        "sorttitle",
        "resume",
        "setid",
        "dateadded",
        "art",
        "userrating",
        "premiered",
    ],
    "movieset": [
        "title",
        "playcount",
        "art",
        "plot",
    ],
    "musicvideo": [
        "title",
        "playcount",
        "runtime",
        "director",
        "studio",
        "year",
        "plot",
        "album",
        "artist",
        "genre",
        "track",
        "streamdetails",
        "lastplayed",
        "file",
        "resume",
        "dateadded",
        "art",
        "rating",
        "userrating",
        "premiered",
    ],
    "season": [
        "season",
        "showtitle",
        "playcount",
        "episode",
        "tvshowid",
        "watchedepisodes",
        "art",
        "userrating",
        "title",
    ],
    "tvshow": [
        "title",
        "genre",
        "year",
        "rating",
        "plot",
        "studio",
        "mpaa",
        "playcount",
        "episode",
        "premiered",
        "votes",
        "lastplayed",
        "file",
        "originaltitle",
        "sorttitle",
        "season",
        "watchedepisodes",
        "dateadded",
        "art",
        "userrating",
        "runtime",
    ],
}

# Fields that JOIN heavily and no widget tile reads.
HEAVY_FIELDS = {"streamdetails", "director", "writer"}


def trim_properties(media_type: str, exclude: set[str]) -> list[str]:
    """Return JSON_PROPERTIES[media_type] minus excluded fields, order preserved.

    :param media_type: Key into JSON_PROPERTIES.
    :param exclude: Field names to omit.
    :return: Filtered property list.
    """
    return [p for p in JSON_PROPERTIES[media_type] if p not in exclude]


def json_to_canonical(
    raw: dict,
    content_type: str,
    allowed: set[str] | None = None,
) -> dict:
    """
    Convert a raw Kodi JSON-RPC VideoLibrary item into a canonical metadata dict.

    :param raw: Raw dictionary returned by VideoLibrary.*.
    :param content_type: Logical type (``"movie"``, ``"tvshow"``, ``"episode"``, ...).
    :param allowed: Optional whitelist of canonical tag names.
    :return: Canonical metadata dictionary ready for ``set_items()``.
    """
    item = {
        "file": raw.get("file", ""),
        "art": raw.get("art", {}) or {},
        "properties": {},
    }

    item["label"] = raw.get("label", "")
    item["label2"] = raw.get("label2", "")
    id_field = f"{content_type}id"
    if id_field in raw and (allowed is None or "DbId" in allowed):
        item["DbId"] = raw[id_field]

    if isinstance(raw.get("resume"), dict):
        item["resume"] = raw["resume"]

    if isinstance(raw.get("streamdetails"), dict):
        item["streamdetails"] = raw["streamdetails"]

    for json_key, value in raw.items():
        if json_key == "tvshowid":
            item["properties"]["tvshowid"] = str(value)
            continue

        canonical = _JSON_TO_CANONICAL.get(json_key)
        if canonical is None:
            continue

        if allowed and canonical not in allowed:
            continue

        item[canonical] = value

    if content_type in ("tvshow", "season") and "watchedepisodes" in raw:
        # Kodi's own library items carry these episode counts (CVideoDatabase).
        total, watched = raw["episode"], raw["watchedepisodes"]
        item["properties"].update(
            totalepisodes=str(total),
            watchedepisodes=str(watched),
            unwatchedepisodes=str(total - watched),
            watchedepisodepercent=str(watched * 100 // total if total else 0),
        )
        if content_type == "tvshow":
            item["properties"]["totalseasons"] = str(raw["season"])

    return item
