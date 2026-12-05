# Comments removed or rewritten: `resources/lib/plugin/pvr.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L11:
  ```
  # PVR.GetBroadcasts fields a guide row reads (each row also has its label, the title
  # as Kodi shows it). The timer and recording fields are looked up per tag by Kodi's
  # JSON-RPC (FileItemHandler.cpp GetField); the activity ones run on the channel's
  # playing time, a timeshift included.
  ```
  → rewritten: Timer and recording fields are looked up per tag by JSON-RPC (FileItemHandler.cpp GetField).

## broadcast_items

- L107:
  ```
  # not a favourite: its path is no item (ContextMenus.cpp:79-82)
  ```
  → rewritten: Its path is no item, so the favourite toggle hides (ContextMenus.cpp:79-82).

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 16) — rewritten

```python
# Timer and recording fields are looked up per
# tag by JSON-RPC (FileItemHandler.cpp GetField).
```
