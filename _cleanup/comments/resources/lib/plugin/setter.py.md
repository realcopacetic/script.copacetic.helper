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
