# author: realcopacetic

"""
Wikidata and Wikipedia, keyless: painters, works and paintings by SPARQL, artist pages
and rails, items by external id from the wiki's API, and article summaries. Each host
queues its requests a second apart (a query as long as the last took, one item's
details back to back); a 429 holds it.
"""

import re
import time
from typing import Any, Callable
from urllib.parse import quote

from resources.lib.apis import http
from resources.lib.apis.cache import DAY, cached, pace
from resources.lib.apis.http import HttpError
from resources.lib.shared.sqlite import ApiCacheHandler
from resources.lib.shared.utilities import fold

SPARQL = "https://query.wikidata.org/sparql"
API = "https://www.wikidata.org/w/api.php"
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
# Each host has its own queue, so a query service 429 holds neither of the others.
NEXT_CALL = "copacetic.wikidata_next"
API_NEXT = "copacetic.wikidata_api_next"
WIKIPEDIA_NEXT = "copacetic.wikipedia_next"
TTL_HIT, TTL_EMPTY = 30 * DAY, 7 * DAY
# A longer request would hold Kodi's exit, which waits for it.
TIMEOUT = 15
# The wiki's API answers in well under a second, so Kodi's exit waits less.
API_TIMEOUT = 6
ENTITY = "http://www.wikidata.org/entity/"
PAINTER = "Q1028181"
PAINTING = "Q3305213"
# The kinds a work's type (P31, or a subclass of one) tells; the first that fits wins.
TYPES = {
    PAINTING: "painting",
    "Q125191": "photograph",
    "Q11060274": "print",
    "Q93184": "drawing",
}
# Painting surface, as a material's applies-to-part (P518).
SURFACE = f"{ENTITY}Q861259"
# The languages paintings are named in, Norwegian under both its codes.
LANGUAGES = ", ".join(
    f'"{code}"' for code in ("en", "de", "fr", "es", "it", "ru", "ja", "nl", "no", "nb")
)
# Joins a work's labels in one answer row; never found in a label.
SEPARATOR = "\t"
_ITEMS = ("material", "genre", "collection", "depicts")
# Kept as [qid, English label]: the page's kinds, then its Biography line's and band's.
_PEOPLE = (
    "birthplace",
    "deathplace",
    "occupation",
    "teacher",
    "movement",
    "influence",
    "member_of",
    "known_for",
    "genre",
    "worked_in",
)
# Kept as [ISO time, precision (9 year, 10 month, 11 day), calendar]; none is Gregorian.
_DATES = ("born", "died")
# The calendar model of a date entered as Julian.
JULIAN = "Q1985786"

# Ids a story query takes: a URL of about 4 KB, answered in 1 to 6 seconds.
STORY_IDS = 300
# Each film's or show's story values, a row per value; places with those that hold them.
_STORY = """SELECT DISTINCT ?id ?kind ?value WHERE {
  VALUES ?id { %(ids)s }
  ?item wdt:%(prop)s ?id .
  { ?item wdt:P840/wdt:P131* ?value BIND("set" AS ?kind) }
  UNION { ?item wdt:P840/wdt:P17 ?value BIND("set" AS ?kind) }
  UNION { ?item wdt:P915/wdt:P131* ?value BIND("filmed" AS ?kind) }
  UNION { ?item wdt:P915/wdt:P17 ?value BIND("filmed" AS ?kind) }
  UNION { ?item wdt:P921|wdt:P2408 ?value BIND("about" AS ?kind) }
  UNION { ?item wdt:P1434|wdt:P8345 ?value BIND("universe" AS ?kind) }
  UNION { ?item wdt:P166/rdfs:label ?value FILTER(LANG(?value) IN ("en", "mul"))
    BIND("award" AS ?kind) }
  UNION { ?item (wdt:P86|wdt:P921|wdt:P161)/wdt:P434 ?value BIND("artist" AS ?kind) }
}"""
# MusicBrainz ids are long, so fewer fit that URL; an artist has only its awards.
ARTIST_IDS = 100
_AWARDS = """SELECT DISTINCT ?id ?kind ?value WHERE {
  VALUES ?id { %(ids)s }
  ?item wdt:%(prop)s ?id .
  ?item wdt:P166/rdfs:label ?value FILTER(LANG(?value) IN ("en", "mul"))
  BIND("award" AS ?kind)
}"""

# The first painter a search finds; srlimit doesn't cap the answer, the ordinal does.
_SEARCH = """SELECT ?artist ?artistLabel WHERE {
  SERVICE wikibase:mwapi {
    bd:serviceParam wikibase:api "Search"; wikibase:endpoint "www.wikidata.org";
      mwapi:srsearch "%s haswbstatement:P106=%s"; mwapi:srlimit "1" .
    ?artist wikibase:apiOutputItem mwapi:title .
    ?ordinal wikibase:apiOrdinal true .
  }
  OPTIONAL { ?artist rdfs:label ?artistLabel FILTER(LANG(?artistLabel) = "en") }
} ORDER BY ?ordinal LIMIT 1"""

# The painter is bound first: joined to the search, the service read every work (504).
_WORKS = """SELECT ?work ?links
  (GROUP_CONCAT(DISTINCT ?label; separator="\\t") AS ?labels)
  (GROUP_CONCAT(DISTINCT ?year; separator=" ") AS ?years) WHERE {
  VALUES ?artist { wd:%s }
  ?work wdt:P170 ?artist; wikibase:sitelinks ?links .
  OPTIONAL { { ?work rdfs:label ?label } UNION { ?work skos:altLabel ?label }
    FILTER(LANG(?label) IN (%s)) }  # a work labelled in none still lists, for its id
  OPTIONAL { ?work wdt:P571 ?date BIND(YEAR(?date) AS ?year) }
} GROUP BY ?work ?links"""

# One painting's fields, a row per value, best-rank only; a collection it left is ended.
_PAINTING = """SELECT ?kind ?value ?valueLabel ?part WHERE {
  VALUES ?work { wd:%(qid)s }
  { ?work rdfs:label ?value FILTER(LANG(?value) = "en") BIND("title" AS ?kind) }
  UNION { ?work wdt:P571 ?value BIND("inception" AS ?kind) }
  UNION { ?work wdt:P31/wdt:P279* ?value VALUES ?value { %(types)s }
    BIND("type" AS ?kind) }
  UNION { ?work p:P186 ?s . ?s a wikibase:BestRank; ps:P186 ?value .
    OPTIONAL { ?s pq:P518 ?part } BIND("material" AS ?kind) }
  UNION { ?work wdt:P136 ?value BIND("genre" AS ?kind) }
  UNION { ?work p:P195 ?s . ?s a wikibase:BestRank; ps:P195 ?value .
    FILTER NOT EXISTS { ?s pq:P582 ?end } BIND("collection" AS ?kind) }
  UNION { ?work p:P2048 ?s . ?s a wikibase:BestRank;
    psn:P2048/wikibase:quantityAmount ?value BIND("height" AS ?kind) }
  UNION { ?work p:P2049 ?s . ?s a wikibase:BestRank;
    psn:P2049/wikibase:quantityAmount ?value BIND("width" AS ?kind) }
  UNION { ?work wdt:P180 ?value BIND("depicts" AS ?kind) }
  UNION { ?article schema:about ?work; schema:isPartOf <https://en.wikipedia.org/>;
    schema:name ?value BIND("enwiki" AS ?kind) }
  OPTIONAL { ?value rdfs:label ?valueLabel FILTER(LANG(?valueLabel) = "en") }
}"""

# An artist's page, a row per value; nationality as demonym, country and since-year, a
# notable work it made, designed or illustrated (not an event), each FAMOUS work.
_ARTIST = """SELECT ?kind ?value ?valueLabel ?precision ?calendar ?country ?since ?links
WHERE {
  VALUES ?artist { wd:%(qid)s }
  { ?artist rdfs:label ?value FILTER(LANG(?value) = "en") BIND("name" AS ?kind) }
  UNION { ?artist p:P569 ?s . ?s a wikibase:BestRank; psv:P569 ?v .
    ?v wikibase:timeValue ?value; wikibase:timePrecision ?precision;
      wikibase:timeCalendarModel ?calendar BIND("born" AS ?kind) }
  UNION { ?artist p:P570 ?s . ?s a wikibase:BestRank; psv:P570 ?v .
    ?v wikibase:timeValue ?value; wikibase:timePrecision ?precision;
      wikibase:timeCalendarModel ?calendar BIND("died" AS ?kind) }
  UNION { ?artist wdt:P19 ?value BIND("birthplace" AS ?kind) }
  UNION { ?artist wdt:P20 ?value BIND("deathplace" AS ?kind) }
  UNION { ?artist wdt:P106 ?value BIND("occupation" AS ?kind) }
  UNION { ?artist wdt:P1066 ?value BIND("teacher" AS ?kind) }
  UNION { ?artist wdt:P135 ?value BIND("movement" AS ?kind) }
  UNION { ?artist p:P27 ?s . ?s a wikibase:BestRank; ps:P27 ?country .
    OPTIONAL { ?s pq:P580 ?start }
    ?country wdt:P1549 ?value FILTER(LANG(?value) = "en")
    BIND(COALESCE(YEAR(?start), 0) AS ?since) BIND("nationality" AS ?kind) }
  UNION { ?artist wdt:P737 ?value BIND("influence" AS ?kind) }
  UNION { ?artist wdt:P463 ?value BIND("member_of" AS ?kind) }
  UNION { ?artist wdt:P800 ?value . ?value wikibase:sitelinks ?links
    FILTER EXISTS { ?value wdt:P170|wdt:P84|wdt:P110 ?artist }
    BIND("known_for" AS ?kind) }
  UNION { SELECT ?value ?links ("known_for" AS ?kind) WHERE {
    ?value wdt:P170 wd:%(qid)s; wikibase:sitelinks ?links FILTER(?links > 0) }
    ORDER BY DESC(?links) ?value LIMIT %(famous)s }
  UNION { ?artist wdt:P136 ?value BIND("genre" AS ?kind) }
  UNION { ?artist wdt:P937 ?value BIND("worked_in" AS ?kind) }
  UNION { ?artist wdt:P18 ?value BIND("portrait" AS ?kind) }
  UNION { SELECT ("paintings" AS ?kind) (COUNT(DISTINCT ?work) AS ?value) WHERE {
    ?work wdt:P170 wd:%(qid)s; wdt:P31 wd:%(painting)s } }
  UNION { ?article schema:about ?artist; schema:isPartOf <https://en.wikipedia.org/>;
    schema:name ?value BIND("enwiki" AS ?kind) }
  OPTIONAL { ?value rdfs:label ?valueLabel FILTER(LANG(?valueLabel) = "en") }
}"""

# Rail rows are items with a picture (P18); an artist needs an English label to open.
RAILS = {
    # Known for's works first (notable, P800, or among the FAMOUS), then by sitelinks.
    "gallery": """SELECT ?item ?links ?notable (SAMPLE(?name) AS ?label)
  (SAMPLE(?picture) AS ?image) (MIN(?made) AS ?year) WHERE {
  VALUES ?artist { wd:%(qid)s }
  ?item wdt:P170 ?artist; wdt:P18 ?picture; wikibase:sitelinks ?links .
  OPTIONAL { SELECT ?item ?famous WHERE { ?item wdt:P170 wd:%(qid)s;
    wikibase:sitelinks ?rank FILTER(?rank > 0) BIND(true AS ?famous) }
    ORDER BY DESC(?rank) ?item LIMIT %(famous)s }
  BIND(BOUND(?famous) || EXISTS { ?artist wdt:P800 ?item } AS ?notable)
  OPTIONAL { ?item rdfs:label ?name FILTER(LANG(?name) = "en") }
  OPTIONAL { ?item wdt:P571 ?date BIND(YEAR(?date) AS ?made) }
} GROUP BY ?item ?links ?notable ORDER BY DESC(?notable) DESC(?links) LIMIT 30""",
    # Movement painters born within YEARS; PAINTINGS keeps
    # out writers who painted, CANDIDATES avoids a 504.
    "similar": """SELECT ?item ?links (SAMPLE(?name) AS ?label)
  (SAMPLE(?picture) AS ?image) WHERE {
  hint:Query hint:optimizer "None" .
  { SELECT DISTINCT ?item ?links WHERE {
    VALUES ?artist { wd:%(qid)s }
    ?artist wdt:P135 ?movement; wdt:P569 ?birth .
    ?item wdt:P135 ?movement; wdt:P106 wd:%(painter)s; wdt:P569 ?born;
      wikibase:sitelinks ?links .
    FILTER(?item != ?artist && ABS(YEAR(?born) - YEAR(?birth)) <= %(years)s)
  } ORDER BY DESC(?links) LIMIT %(candidates)s }
  ?item wdt:P18 ?picture; rdfs:label ?name FILTER(LANG(?name) = "en")
  ?work wdt:P170 ?item; wdt:P31 wd:%(painting)s .
} GROUP BY ?item ?links HAVING(COUNT(DISTINCT ?work) >= %(paintings)s)
ORDER BY DESC(?links) LIMIT 30""",
    # Those whose own influenced-by (P737) names it.
    "influenced": """SELECT ?item ?links (SAMPLE(?name) AS ?label)
  (SAMPLE(?picture) AS ?image) WHERE {
  VALUES ?artist { wd:%(qid)s }
  ?item wdt:P737 ?artist; wdt:P18 ?picture; wikibase:sitelinks ?links .
  ?item rdfs:label ?name FILTER(LANG(?name) = "en")
} GROUP BY ?item ?links ORDER BY DESC(?links) LIMIT 30""",
}
HITS = 10
# The most ids wbgetentities answers in one request.
BATCH = 50
# wikidata_details.py's statements and the external ids leading back to the library.
CLAIMS = frozenset(
    "P19 P31 P50 P86 P136 P144 P162 P166 P170 P264 P345 P406 P434 P436 P463 P527 "
    "P737 P740 P840 P915 P921 P1303 P1434 P2408 P4947 P4983 P7937 P8345 P9899".split()
)
# Raise the version when CLAIMS gains a statement, so older items are asked again.
ITEMS = "items:2"
# Raise the version when _ARTIST's answer changes, so older pages are asked again.
PAGE = "painter:2"
# Raise the version when _PAINTING's answer changes, so older paintings are asked again.
WORK = "painting:2"
# Each rail's cache kind: version a rail, or raise its version, when its query in
# RAILS changes, so older rails are asked again.
RAIL_KINDS = {kind: kind for kind in RAILS} | {"gallery": "gallery:2"}
YEARS = 35
PAINTINGS = 5
CANDIDATES = 60
# An artist's most-sitelinked works (one at least; ties by Q-id) that join its notable
# ones: P800 can name a minor version (Munch's: a Scream with 2 sitelinks, not 80).
FAMOUS = 3


def sparql(query: str) -> list[dict[str, dict[str, str]]]:
    """
    Run a query on the Wikidata query service; its queue's next request waits as
    long as this one took, failed or not.

    :param query: SPARQL text.
    :return: The answer's bindings, one dict per row.
    :raises HttpError: On an HTTP error status, no connection or bad JSON.
    """
    start = time.monotonic()
    try:
        answer = http.get_json(
            SPARQL,
            {"query": query, "format": "json"},
            headers={"Accept": "application/sparql-results+json"},
            timeout=TIMEOUT,
        )
    finally:
        # The service allows a client 60 s of query time a minute: this keeps to half.
        pace(NEXT_CALL, time.monotonic() - start)
    return answer["results"]["bindings"]


def _literal(text: str) -> str:
    """Text safe inside a SPARQL string literal: no quote or backslash ends it."""
    return re.sub(r'["\\]', " ", text)


def _qid(uri: str) -> str:
    """An entity URI's Q-id; "" for anything else (an unknown value's blank node)."""
    return uri.removeprefix(ENTITY) if uri.startswith(f"{ENTITY}Q") else ""


def works(artist: str, live: Callable[[], bool]) -> dict[str, Any] | None:
    """
    A painter's works, by the name a file gives: the search's best painter, else
    one found fuzzily, word by word ("Kandinksy~"); each a request of its own. Each
    work is [qid, sitelinks, inception years, labels and aliases].

    :param artist: Artist name.
    :param live: Tested before each request; False stops, with no answer.
    :return: The painter's qid and label, and works; {} for none; None if not asked.
    """
    if not live():
        return None
    painter = _painter(f"wikidata:artist:{fold(artist)}", artist)
    if painter == {}:
        if not live():
            return None
        fuzzy = " ".join(f"{word}~" for word in artist.split())
        painter = _painter(f"wikidata:fuzzy:{fold(artist)}", fuzzy)
    if not painter:
        # An empty dict is no painter; None is not asked.
        return painter
    if not live() or (found := _works(painter["qid"])) is None:
        return None
    return painter | {"works": found} if found else {}


def _painter(key: str, search: str) -> dict[str, str] | None:
    """
    The first painter a search finds; cached and queued.

    :param key: api_cache key.
    :param search: CirrusSearch text.
    :return: Its qid and English label; {} for none; None if not asked.
    """

    def fetch() -> dict[str, str]:
        if not (rows := sparql(_SEARCH % (_literal(search), PAINTER))):
            return {}
        return {
            "qid": _qid(rows[0]["artist"]["value"]),
            "label": rows[0].get("artistLabel", {}).get("value", ""),
        }

    return cached(key, fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def _works(qid: str) -> list[list] | None:
    """
    A painter's works; cached and queued.

    :param qid: The painter's Q-id.
    :return: As works gives them, possibly empty; None if not asked.
    """

    def fetch() -> list[list]:
        return [
            [
                _qid(row["work"]["value"]),
                int(row["links"]["value"]),
                # A work with no inception has no years binding
                [int(y) for y in row.get("years", {}).get("value", "").split()],
                row["labels"]["value"].split(SEPARATOR),
            ]
            for row in sparql(_WORKS % (qid, LANGUAGES))
        ]

    return cached(f"wikidata:works:{qid}", fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def forget(
    artist: str = "", qid: str = "", article: str = "", painter: str = ""
) -> None:
    """
    Mark a look-up's answers stale, so the next one asks again: an artist's
    searches and its painter's works, a painting and its item (a given Q-id's), an
    article's summary, and the matched painter's label, page, biography and rails.

    :param artist: The artist's name, as a file gives it.
    :param qid: The painting's Q-id.
    :param article: Its English Wikipedia article's title.
    :param painter: The matched painter's Q-id.
    """
    cache, name = ApiCacheHandler(), fold(artist)
    searches = [f"wikidata:artist:{name}", f"wikidata:fuzzy:{name}"] if name else []
    found = [row[0]["qid"] for key in searches if (row := cache.get(key)) and row[0]]
    page = (kept("painter", painter)[0] or {}) if painter else {}
    articles = [article] * bool(article) + page.get("enwiki", [])
    # expire takes LIKE patterns, but folded names, Q-ids and titles hold no % or _.
    cache.expire(
        *searches,
        *(f"wikidata:works:{searched}" for searched in found),
        *([f"wikidata:{WORK}:{qid}", f"wikidata:{ITEMS}:{qid}"] if qid else []),
        *(f"wikidata:summary:{fold(title)}" for title in articles),
        *(
            f"wikidata:{kind}:{painter}"
            for kind in (PAGE, "labels", *RAIL_KINDS.values())
            if painter
        ),
    )


def painting(qid: str) -> dict[str, Any] | None:
    """
    One painting's standard fields: title, inception years, the TYPES it is (Q-ids),
    materials, genres, current collections (None for an unknown one), height and
    width, depicts, article. An unlabelled item and an unknown value are left out.

    :param qid: The painting's Q-id.
    :return: Lists of values by kind (sizes in metres); None if not asked.
    """

    def fetch() -> dict[str, Any]:
        fields = {}
        types = " ".join(f"wd:{type_}" for type_ in TYPES)
        for row in sparql(_PAINTING % {"qid": qid, "types": types}):
            kind, value = row["kind"]["value"], row["value"]
            label = row.get("valueLabel", {}).get("value", "")
            if kind in _ITEMS:
                if _qid(value["value"]):
                    value = label
                elif kind == "collection":
                    # An unknown collection means privately owned.
                    value = None
                else:
                    continue
                if value == "":
                    # A known item with no English label is skipped.
                    continue
                if kind == "material":
                    value = [value, row.get("part", {}).get("value") == SURFACE]
            elif kind == "type":
                value = _qid(value["value"])
            elif value["type"] != "literal":
                # An unknown date or size comes as a node, not a literal.
                continue
            elif kind == "inception":
                value = int(re.match(r"-?\d+", value["value"])[0])
            elif kind in ("height", "width"):
                value = float(value["value"])
            else:
                value = value["value"]
            fields.setdefault(kind, []).append(value)
        return fields

    return cached(f"wikidata:{WORK}:{qid}", fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def artist(qid: str) -> dict[str, list] | None:
    """
    An artist's page: name, birth and death, occupations, teachers, movements,
    nationality, influences, memberships, notable and FAMOUS works (by sitelinks),
    genres, work places, portrait, paintings, article; unlabelled or unknown ones out.

    :param qid: The artist's Q-id.
    :return: Lists of values by kind; None if not asked.
    """

    def fetch() -> dict[str, list]:
        fields, links = {}, {}
        query = _ARTIST % {"qid": qid, "painting": PAINTING, "famous": FAMOUS}
        for row in sparql(query):
            kind, value = row["kind"]["value"], row["value"]["value"]
            if kind in _PEOPLE:
                if not (label := row.get("valueLabel", {}).get("value")):
                    continue
                value = [_qid(value), label]
                if kind == "known_for":
                    links[value[0]] = int(row["links"]["value"])
            elif kind in _DATES:
                calendar = _qid(row["calendar"]["value"])
                value = [value, int(row["precision"]["value"]), calendar]
            elif kind == "nationality":
                country = _qid(row["country"]["value"])
                value = [country, int(row["since"]["value"]), value]
            elif kind == "paintings":
                value = int(value)
            fields.setdefault(kind, []).append(value)
        # By fame, as the gallery rail ranks works; the sort is stable on a tie.
        if known := fields.get("known_for"):
            known.sort(key=lambda work: links[work[0]], reverse=True)
        return fields

    return cached(f"wikidata:{PAGE}:{qid}", fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def rail(kind: str, qid: str) -> list[list] | None:
    """
    An artist's rail, ranked: its works (gallery), painters like it (similar), or
    those it influenced (influenced); each [qid, English label, picture, year].

    :param kind: gallery, similar or influenced.
    :param qid: The artist's Q-id.
    :return: Its items, possibly none; None if not asked.
    """

    def fetch() -> list[list]:
        query = RAILS[kind] % {
            "candidates": CANDIDATES,
            "famous": FAMOUS,
            "qid": qid,
            "painter": PAINTER,
            "painting": PAINTING,
            "paintings": PAINTINGS,
            "years": YEARS,
        }
        return [
            [
                _qid(row["item"]["value"]),
                row.get("label", {}).get("value", ""),
                row["image"]["value"],
                row.get("year", {}).get("value", ""),
            ]
            for row in sparql(query)
        ]

    key = f"wikidata:{RAIL_KINDS[kind]}:{qid}"
    return cached(key, fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def story(prop: str, ids: list[str]) -> dict[str, list[list[str]]] | None:
    """
    What films or shows are set in, about, filmed in and part of, their awards, and
    the artists that scored, are the subject of or act in them, in one query: a place
    with every place that holds it. Artists' (P434) awards alone.

    :param prop: The ids' property, e.g. P4947 (a film's TMDb id).
    :param ids: Up to STORY_IDS of them, or ARTIST_IDS artists.
    :return: Each id's [kind, value] pairs (set, filmed, about, universe: a Q-id;
        award: its label; artist: a MusicBrainz id), an id with none left out;
        None when unknown.
    """

    def fetch() -> dict[str, list[list[str]]]:
        found = {}
        quoted = " ".join(f'"{_literal(value)}"' for value in ids)
        query = _AWARDS if prop == "P434" else _STORY
        for row in sparql(query % {"prop": prop, "ids": quoted}):
            kind, value = row["kind"]["value"], row["value"]["value"]
            if kind in ("award", "artist") or (value := _qid(value)):
                found.setdefault(row["id"]["value"], []).append([kind, value])
        return found

    return cached(story_key(prop, ids), fetch, (TTL_HIT, TTL_EMPTY), NEXT_CALL)


def story_key(prop: str, ids: list[str]) -> str:
    """The api_cache key story keeps its answer under, for a caller done with it."""
    return f"wikidata:story:{prop}:{','.join(ids)}"


def kept(kind: str, key: str) -> tuple[Any, bool]:
    """
    An answer as kept, whatever its age, and whether it is fresh: for a served call,
    which never waits on a request.

    :param kind: painter (as PAGE), painting (as WORK), summary, a rail's (RAIL_KINDS).
    :param key: The Q-id, or a summary's article title.
    :return: (answer, fresh); (None, False) for none; a failed request's is fresh.
    """
    key = fold(key) if kind == "summary" else key
    kind = ({"painter": PAGE, "painting": WORK} | RAIL_KINDS).get(kind, kind)
    return ApiCacheHandler().get(f"wikidata:{kind}:{key}") or (None, False)


def summary(title: str) -> str | None:
    """
    An English Wikipedia article's summary: its first paragraph, as plain text.

    :param title: The article's title, as Wikidata's sitelink names it.
    :return: The summary; "" for no article; None if not asked.
    """

    def fetch() -> str:
        try:
            page = http.get_json(f"{SUMMARY}{quote(title.replace(' ', '_'), '')}")
        except HttpError as exc:
            if exc.status == 404:
                # The article was renamed or deleted since Wikidata linked it.
                return ""
            raise
        # Collapses the double space a dropped aside leaves ("Kanagawa  is").
        return " ".join(page.get("extract", "").split())

    return cached(
        f"wikidata:summary:{fold(title)}", fetch, (TTL_HIT, TTL_EMPTY), WIKIPEDIA_NEXT
    )


def having(prop: str, value: str) -> list[str] | None:
    """
    The items with a statement of a value, by the wiki's search (haswbstatement):
    a film by its TMDb id, an artist by its MusicBrainz id. Cached and queued.

    :param prop: The property, e.g. P4947.
    :param value: Its value: an external id or a Q-id, with no space.
    :return: Their Q-ids, best first, possibly none; None if not asked.
    """

    def fetch() -> list[str]:
        answer = http.get_json(
            API,
            {
                "action": "query",
                "list": "search",
                "srsearch": f"haswbstatement:{prop}={value}",
                "srlimit": HITS,
                "srprop": "",
                "format": "json",
            },
            timeout=API_TIMEOUT,
        )
        return [hit["title"] for hit in answer["query"]["search"]]

    key = f"wikidata:having:{prop}={value}"
    return cached(key, fetch, (TTL_HIT, TTL_EMPTY), API_NEXT)


def items(qids: list[str]) -> dict[str, dict] | None:
    """
    Items' English or multilingual labels and the CLAIMS statements' best-rank values
    (a Q-id or a string), by wbgetentities. Kept per item, cached and queued.

    :param qids: Q-ids; none asks nothing.
    :return: Each one's label, claims (and merged); empty if missing; None if not asked.
    """
    return _entities(ITEMS, qids, {"props": "labels|claims", "languages": "en|mul"})


def labels(qids: list[str]) -> dict[str, str] | None:
    """
    Items' labels alone (a city's statements run to megabytes), as items reads them,
    else in any language: Paris may have only its French one.

    :param qids: Q-ids; none asks nothing.
    :return: Each one's label, "" for none; None if not asked.
    """
    found = _entities("labels", qids, {"props": "labels"})
    return found and {qid: item["label"] for qid, item in found.items()}


def _entities(
    kind: str, qids: list[str], params: dict[str, str]
) -> dict[str, dict] | None:
    """
    wbgetentities' answers, shaped as items gives them: each item kept on its own (a
    composer once across films), the stale ones asked BATCH a request.

    :param kind: ITEMS or labels, the cache keys' kind.
    :param qids: Q-ids, each asked once.
    :param params: Its props parameter, and languages to limit the labels to.
    :return: Each one's {"label", "claims"}; None if one is not asked.
    """
    cache = ApiCacheHandler()
    keys = {qid: f"wikidata:{kind}:{qid}" for qid in qids}
    rows = {qid: cache.get(key) or (None, False) for qid, key in keys.items()}
    found = {qid: payload for qid, (payload, _) in rows.items()}
    stale = [qid for qid, (_, fresh) in rows.items() if not fresh]
    for start in range(0, len(stale), BATCH):
        batch = _batch(stale[start : start + BATCH], keys, params)
        if None in batch.values():
            # Unasked or failed: the next batch can't help.
            return None
        found |= batch
    return None if None in found.values() else found


def _batch(
    qids: list[str], keys: dict[str, str], params: dict[str, str]
) -> dict[str, Any]:
    """
    One request for up to BATCH items, each kept: the first through cached, which
    holds the queue and keeps a failure, the others as the answer comes.

    :param qids: Q-ids, BATCH at most.
    :param keys: Each one's cache key.
    :param params: As _entities takes them.
    :return: Each one's payload as now kept (a stale one on a failure); None for none.
    """
    cache, (first, *others) = ApiCacheHandler(), qids

    def fetch() -> dict[str, Any]:
        answer = http.get_json(
            API,
            {
                "action": "wbgetentities",
                "ids": "|".join(qids),
                **params,
                "format": "json",
            },
            timeout=API_TIMEOUT,
        )
        shaped = {qid: _shape(answer["entities"].get(qid, {})) for qid in qids}
        for qid in others:
            cache.put(keys[qid], shaped[qid], TTL_HIT)
        return shaped[first]

    found = {first: cached(keys[first], fetch, (TTL_HIT, TTL_EMPTY), API_NEXT)}
    return found | {qid: (cache.get(keys[qid]) or (None,))[0] for qid in others}


def _shape(item: dict) -> dict[str, Any]:
    """
    An entity as kept: its label (English, else multilingual, else any: Pharrell
    Williams' item had no English one), its CLAIMS' best-rank values and, for a
    merged item's old id, the id it went into (merged).
    """
    names = item.get("labels", {})
    label = names.get("en") or names.get("mul") or next(iter(names.values()), {})
    claims = {}
    for prop, statements in item.get("claims", {}).items():
        if prop not in CLAIMS:
            continue
        ranked = [s for s in statements if s["rank"] == "preferred"] or [
            s for s in statements if s["rank"] == "normal"
        ]
        values = [
            (
                value["id"]
                if isinstance(value := snak["datavalue"]["value"], dict)
                else value
            )
            for snak in (s["mainsnak"] for s in ranked)
            # An unknown or no value has no datavalue.
            if "datavalue" in snak
        ]
        if values:
            claims[prop] = values
    shaped = {"label": label.get("value", ""), "claims": claims}
    # A merged item comes under its old id; the statements use the id it went into.
    return shaped | ({"merged": item["redirects"]["to"]} if "redirects" in item else {})


def queue(call: Callable) -> str:
    """
    The queue a request waits in, its host's: the wiki's API's, Wikipedia's, else the
    query service's. Each name is read when asked, as cached's callers read theirs.
    """
    return {
        having: API_NEXT,
        items: API_NEXT,
        labels: API_NEXT,
        summary: WIKIPEDIA_NEXT,
    }.get(call, NEXT_CALL)


def keys(call: Callable, *args: Any) -> list[str]:
    """
    The api_cache keys a request keeps its answer under, given its arguments: a
    statement search's (having), else each item's (items, labels).
    """
    if call is having:
        return [f"wikidata:having:{args[0]}={args[1]}"]
    kind = ITEMS if call is items else "labels"
    return [f"wikidata:{kind}:{qid}" for qid in args[0]]


def queues() -> tuple[str, ...]:
    """Every host's queue, as queue names them: a look-up may wait on any of them."""
    return NEXT_CALL, API_NEXT, WIKIPEDIA_NEXT
