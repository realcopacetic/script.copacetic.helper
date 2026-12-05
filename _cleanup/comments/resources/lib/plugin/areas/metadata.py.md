# Comments removed or rewritten: `resources/lib/plugin/areas/metadata.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### MetadataHandlers.metadata

- L180:
  ```
  # Read before the TMDb wait, during which the probes
  # can follow a rail to another item.
  ```
  → rewritten: Read before the TMDb wait, during which a probe can follow a rail elsewhere.
- L194:
  ```
  # Omega's library keeps no show tagline (Kodi 22
  # scrapes one), so TMDb's is used.
  ```
  → rewritten: Omega's library keeps no show tagline (Kodi 22 scrapes one): TMDb's is used.
- L203:
  ```
  # A probe can read the wrong text (a season's reads its
  # show's plot), so some types skip it.
  ```
  → rewritten: Some types skip the probe, as a season's reads its show's plot.

### MetadataHandlers._tmdb_story

- L274:
  ```
  # The one request also caches the art-bearing entry
  # that get_extra_multiart reads.
  ```
  → rewritten: The one request also caches the art entry get_extra_multiart reads.

### MetadataHandlers._merge_tmdb

- L318:
  ```
  # Seeded per item and Kodi session, so the pick
  # holds until Kodi restarts.
  ```
  → rewritten: Seeded per item and Kodi session, so the pick holds until Kodi restarts.
- L324:
  ```
  # Library plot, title and tagline keep their language, and
  # a trailer file always plays first.
  ```
  → rewritten: Library plot, title and tagline keep their language; trailer files play first.

### MetadataHandlers._story_props

- L357:
  ```
  # An artist has no title, hence the label last.
  ```
  → removed

### MetadataHandlers._wikidata_key

- L644:
  ```
  # Seasons and episodes have no Wikidata entry of their own.
  ```
  → moved into the block below, unchanged

### MetadataHandlers._art_properties

- L743:
  ```
  # Wikidata's "unknown value"
  ```
  → removed

### MetadataHandlers.art_search

- L811:
  ```
  # Undo the URL encoding, then set_search_query's JSON
  # escapes, so "Rhône" is found as typed.
  ```
  → rewritten: Undo the URL and set_search_query's JSON escapes: "Rhône" is found as typed.
