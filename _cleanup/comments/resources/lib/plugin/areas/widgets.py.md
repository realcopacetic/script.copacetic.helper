# Comments removed or rewritten: `resources/lib/plugin/areas/widgets.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### WidgetHandlers.next_up

- L138:
  ```
  # Without "end" Kodi returns every show, and a start
  # past the end returns them all again.
  ```
  → rewritten: Without "end", Kodi returns every show, as it does for a start past the end.

### WidgetHandlers.seasons

- L239:
  ```
  # Specials sort last; All is added below as Kodi does.
  ```
  → removed
- L244:
  ```
  # Kodi's own All item rule; its count also takes linked
  # movies, which GetSeasons leaves out.
  ```
  → rewritten: Kodi's All item rule; its count takes linked movies, which GetSeasons omits.

### WidgetHandlers.daily_mixes

- L338:
  ```
  # A card whose genres a clean removed has nothing to
  # open, so the next one takes its place.
  ```
  → rewritten: A card left with no genres by a clean opens nothing; the next replaces it.

### WidgetHandlers.random_genre

- L370:
  ```
  # The songgenres titles swap commas for hyphens,
  # but the rule needs the label.
  ```
  → rewritten: The songgenres titles swap commas for hyphens; the rule needs the label.
- L376:
  ```
  # Kodi left-joins genres, so an artist's song with
  # no genre comes back as id 0.
  ```
  → rewritten: Kodi left-joins genres: an artist's song with no genre comes back as id 0.

### WidgetHandlers._random_music

- L417:
  ```
  # "and" needs at least one rule
  ```
  → rewritten: An "and" needs at least one rule.
