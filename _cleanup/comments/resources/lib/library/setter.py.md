# Comments removed or rewritten: `resources/lib/plugin/setter.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L24:
  ```
  # Maps canonical ListItem/VideoInfoTag names to their value type and the
  # corresponding JSON-RPC source field. Used both by apply_videoinfotag (for
  # setter dispatch and type coercion) and by json_to_canonical (via the
  # _JSON_TO_CANONICAL reverse lookup) to translate raw JSON-RPC responses
  # into canonical metadata. ``json: None`` indicates the value is set by
  # other means (e.g. DbId from the response's *id field).
  ```
  → rewritten: Canonical ListItem names to their value type and JSON-RPC field; json None is set otherwise (DbId).

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 29) — rewritten

```python
# Canonical ListItem names to their value type and
# JSON-RPC field; json None is set otherwise (DbId).
```

### build_listitem (line 127) — rewritten

```python
    # A library item's missing thumb stays Kodi's to find (local, embedded,
    # extracted) and the skin's to fall back from, as on Kodi's own items.
```

### module level (line 237) — rewritten

```python
    # An album's artist credit as Kodi's own album items carry it ("A & B", "A feat.
    # B"), which its songs' AlbumArtist matches; artist would join the names.
```
