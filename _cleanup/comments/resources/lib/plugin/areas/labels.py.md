# Comments removed or rewritten: `resources/lib/plugin/areas/labels.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### LabelHandlers.clean_name

- L57:
  ```
  # Kodi passes the values raw; decoding again would split
  # a name at its encoded "?" or "#".
  ```
  → rewritten: Kodi passes params raw: decoding again splits a name at an encoded "?" or "#".

### LabelHandlers.text

- L180:
  ```
  # The window was replaced, as when a rail opens another item.
  ```
  → removed

### LabelHandlers._type

- L253:
  ```
  # In its own thread nothing above would log the error.
  ```
  → moved into the block below, unchanged
