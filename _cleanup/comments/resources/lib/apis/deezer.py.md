# Comments removed or rewritten: `resources/lib/apis/deezer.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L14:
  ```
  # same-named artists tried, most followed first
  ```
  → removed
- L15:
  ```
  # times the next one's fans the most followed needs, unconfirmed by songs
  ```
  → rewritten: Unconfirmed by songs, the most followed namesake needs LEAD times the next one's fans and over FANS.
- L16:
  ```
  # and more than these: a following, not the handful a namesake's upload has
  ```
  → removed
- L17:
  ```
  # related artists asked for
  ```
  → removed
- L18:
  ```
  # places in Deezer's artist chart (its default answer is 10)
  ```
  → rewritten: Deezer's chart answers 10 places unless asked for more.
- L19:
  ```
  # Deezer answers its errors with a 200 and a code: as the HTTP status meaning the same
  ```
  → rewritten: Deezer answers errors with a 200 and a code; each maps to the HTTP status meaning the same.
- L21:
  ```
  # quota
  ```
  → removed
- L22:
  ```
  # parameter missing
  ```
  → removed
- L23:
  ```
  # invalid query
  ```
  → removed
- L24:
  ```
  # service busy
  ```
  → removed
- L25:
  ```
  # no data
  ```
  → removed
- L27:
  ```
  # characters kept of a title: Deezer's answer is not ours to trust
  ```
  → rewritten: Deezer's titles are untrusted input, so each is cut to this many characters.

## _releases

- L92:
  ```
  # "Genesis - Live" too
  ```
  → rewritten: Self-titled releases are skipped, versions such as "Genesis - Live" too.

## _artist

- L108:
  ```
  # it would match every such name
  ```
  → rewritten: A name that folds to nothing would match every such name.
- L139:
  ```
  # "match", not the "artist" rows that held the id alone (pruned once expired)
  ```
  → removed

## find

- L121:
  ```
  # no data for this one: try the next
  ```
  → removed
- L123:
  ```
  # the search can't finish: asked again soon
  ```
  → rewritten: Any other failure ends the search, which is asked again soon.
- L130:
  ```
  # Too few library titles to rule them out: the most followed, if far
  # ahead; else its releases (read only if a title is shared) may hold a
  # library album its top 100 misses
  ```
  → rewritten: Too few titles to tell: take the far-ahead leader, or look for a library album in its releases.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 21) — rewritten

```python
# Unconfirmed by songs, the most followed namesake
# needs LEAD times the next one's fans and over FANS.
```

### module level (line 28) — rewritten

```python
# Deezer answers errors with a 200 and a code;
# each maps to the HTTP status meaning the same.
```

### _artist.find (line 144) — rewritten

```python
            # Too few titles to tell: take the far-ahead leader,
            # or look for a library album in its releases.
```
