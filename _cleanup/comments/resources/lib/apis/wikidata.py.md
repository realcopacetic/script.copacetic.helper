# Comments removed or rewritten: `resources/lib/apis/wikidata.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L3:
  ```
  """
  Wikidata, keyless: a painter by name, its works and a painting's fields by SPARQL,
  an artist's page and rails, and English Wikipedia summaries; items by an external id
  and their entity data from the wiki's own API, which answered while the query service
  was throttled (25 Nov 2026). Each host's requests wait their turn in a queue of its
  own, a second apart; a 429's Retry-After holds that host's queue alone.
  """
  ```
  → module docstring rewritten
- L24:
  ```
  # Home properties, each the epoch of its host's next free slot: the query service's,
  # the wiki's API's and Wikipedia's (a query service 429 holds neither of the others)
  ```
  → rewritten: Each host has its own queue, so a query service 429 holds neither of the others.
- L30:
  ```
  # seconds: a longer request would hold Kodi's exit, which waits for it
  ```
  → rewritten: A longer request would hold Kodi's exit, which waits for it.
- L31:
  ```
  # the wiki's API answers in well under a second: Kodi's exit waits less
  ```
  → rewritten: The wiki's API answers in well under a second, so Kodi's exit waits less.
- L33:
  ```
  # occupation (P106) the artist search asks for
  ```
  → rewritten: The painter occupation (P106) the artist search asks for.
- L34:
  ```
  # instance of (P31) an artist's paintings count
  ```
  → rewritten: The painting class (P31) an artist's paintings are counted by.
- L35:
  ```
  # painting surface, a material's applies-to-part (P518)
  ```
  → rewritten: Painting surface, as a material's applies-to-part (P518).
- L36:
  ```
  # Labels and aliases scored against a file's title: the languages paintings are
  # named in, Norwegian under both its codes
  ```
  → rewritten: The languages paintings are named in, Norwegian under both its codes.
- L41:
  ```
  # between a work's labels in one answer row: never in a label
  ```
  → rewritten: Joins a work's labels in one answer row; never found in a label.
- L42:
  ```
  # kinds whose values are items
  ```
  → removed
- L43:
  ```
  # An artist's kinds whose values are items, kept as [qid, English label]: the page's,
  # then its Biography line's and band's (memberships, notable works, genres, work places)
  ```
  → rewritten: Kept as [qid, English label]: the page's kinds, then its Biography line's and band's.
- L57:
  ```
  # Kept as [ISO time, precision, calendar]: 9 a year, 10 a month, 11 a day; the
  # calendar's Q-id (an answer kept before calendars has none: Gregorian)
  ```
  → rewritten: Kept as [ISO time, precision (9 year, 10 month, 11 day), calendar]; no calendar is Gregorian.
- L60:
  ```
  # the calendar model of a date entered as Julian
  ```
  → rewritten: The calendar model of a date entered as Julian.
- L62:
  ```
  # The first painter a search finds (srlimit doesn't limit the answer: the ordinal does)
  ```
  → rewritten: The first painter a search finds; srlimit doesn't cap the answer, the ordinal does.
- L73:
  ```
  # A painter's works, one row each: sitelinks, every label and alias, each inception
  # year. The painter is bound: joined to the search in one query, the query service
  # read every work of every artist first (504 after 65 s for Van Gogh; bound, 0.9 s)
  ```
  → rewritten: The painter is bound first: joined to the search, the service read every artist's works (504).
- L86:
  ```
  # One painting's fields, a row per value: its kind, the value, its English label and,
  # for a material, the part it makes. Best-rank statements; a collection left is ended
  ```
  → rewritten: One painting's fields, a row per value, best-rank only; a collection it has left is ended.
- L107:
  ```
  # An artist's page, a row per value as a painting's: dates with their precision and
  # calendar, the nationality as its countries' English demonyms, each with its country
  # and the citizenship's start year (0 for none), and its paintings counted
  ```
  → rewritten: An artist's page, a row per value; nationality as demonyms with country and citizenship year.
- L142:
  ```
  # An artist's rails, each row an item with a picture (P18): its English label, the
  # picture's Commons URL and, for a work, its first inception year. An artist must have
  # an English label, as selecting one opens its page; a work may be art only
  ```
  → rewritten: Rail rows are items with a picture (P18); an artist needs an English label to open its page.
- L146:
  ```
  # Its works: the notable ones (the artist's P800) first, then by sitelinks
  ```
  → rewritten: Notable works (the artist's P800) first, then by sitelinks.
- L155:
  ```
  # Painters of its movements born within YEARS of it, the CANDIDATES best known,
  # with PAINTINGS or more on Wikidata: an occupation and a painting let in a writer
  # who also painted (E. T. A. Hoffmann, fifth on Turner's rail). In the order
  # written: counted for every member of Romanticism, the query ran out (504, 65 s)
  ```
  → rewritten: Movement painters born within YEARS; PAINTINGS keeps out writers who painted, CANDIDATES avoids a 504.
- L173:
  ```
  # Those it influenced: their own influenced by (P737) names it
  ```
  → rewritten: Those whose own influenced-by (P737) names it.
- L181:
  ```
  # items a statement search keeps, best first
  ```
  → removed
- L182:
  ```
  # the most ids wbgetentities answers in one request
  ```
  → rewritten: The most ids wbgetentities answers in one request.
- L183:
  ```
  # The statements an item is kept with: the details' (wikidata_details.py) and the
  # external ids that lead back to the library
  ```
  → rewritten: The details' statements (wikidata_details.py) and the external ids that lead back to the library.
- L189:
  ```
  # Kept items' cache kind, its version raised when CLAIMS gains a statement, so an
  # item kept without it is asked again (2: P915, N260)
  ```
  → rewritten: Raise the version when CLAIMS gains a statement, so items kept without it are asked again.
- L192:
  ```
  # the most a similar painter's birth year is from the artist's
  ```
  → removed
- L193:
  ```
  # the fewest paintings a similar painter has on Wikidata
  ```
  → removed
- L194:
  ```
  # similar painters' paintings counted, the most sitelinks first
  ```
  → removed

## works

- L242:
  ```
  # {}: none; None: not asked
  ```
  → rewritten: An empty dict is no painter; None is not asked.

## forget

- L310:
  ```
  # Patterns, but folded names, Q-ids and folded titles hold no % or _
  ```
  → rewritten: expire takes LIKE patterns, but folded names, Q-ids and titles hold no % or _.

## fetch

- L342:
  ```
  # unknown: privately owned
  ```
  → rewritten: An unknown collection means privately owned.
- L346:
  ```
  # a known item with no English label
  ```
  → rewritten: A known item with no English label is skipped.
- L350:
  ```
  # an unknown date or size: a node
  ```
  → rewritten: An unknown date or size comes as a node, not a literal.
- L454:
  ```
  # renamed or deleted since Wikidata linked it
  ```
  → rewritten: The article was renamed or deleted since Wikidata linked it.
- L457:
  ```
  # One space between words: the extract keeps a dropped aside's ("Kanagawa  is")
  ```
  → rewritten: Collapses the double space a dropped aside leaves ("Kanagawa  is").

## _entities

- L536:
  ```
  # unasked or failed: the next batch can't help
  ```
  → rewritten: Unasked or failed: the next batch can't help.

## _shape

- L598:
  ```
  # an unknown or no value has none
  ```
  → rewritten: An unknown or no value has no datavalue.
- L603:
  ```
  # A merged item's old id: its entity comes keyed by it, with the id it went into
  # (Wikibase's redirects), which the query service's statements are under
  ```
  → rewritten: A merged item comes keyed by its old id, with the id it went into, which the statements use.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 32) — removed

```python
# The painter occupation (P106) the artist search asks for.
```

### module level (line 34) — removed

```python
# The painting class (P31) an artist's paintings are counted by.
```

### module level (line 58) — rewritten

```python
# Kept as [ISO time, precision (9 year, 10 month,
# 11 day), calendar]; no calendar is Gregorian.
```

### module level (line 75) — rewritten

```python
# The painter is bound first: joined to the search,
# the service read every artist's works (504).
```

### module level (line 87) — rewritten

```python
# One painting's fields, a row per value, best-rank
# only; a collection it has left is ended.
```

### module level (line 108) — rewritten

```python
# An artist's page, a row per value; nationality
# as demonyms with country and citizenship year.
```

### module level (line 142) — rewritten

```python
# Rail rows are items with a picture (P18); an
# artist needs an English label to open its page.
```

### module level (line 181) — rewritten

```python
# The details' statements (wikidata_details.py) and
# the external ids that lead back to the library.
```

### module level (line 187) — rewritten

```python
# Raise the version when CLAIMS gains a statement,
# so items kept without it are asked again.
```

### _shape (line 608) — rewritten

```python
    # A merged item comes keyed by its old id, with
    # the id it went into, which the statements use.
```
