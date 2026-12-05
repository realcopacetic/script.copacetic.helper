# Comments removed or rewritten: `resources/lib/plugin/areas/progress.py`

Copied verbatim by cleanup batches; deleted in F1.


## R1 (re-cut)

Line numbers are main at ed1207e.

### ProgressHandlers.progressbar

- L76:
  ```
  # With rewatches on, episodes are read before the bar
  # moves: a rewatch pass is its value.
  ```
  → rewritten: With rewatches on, episodes are read first: a rewatch pass is the bar's value.
- L133:
  ```
  # The context menu's Stop rewatch shows for this item alone,
  # so every bar serve sets or clears it.
  ```
  → rewritten: Stop rewatch shows for this item alone, so each bar serve sets or clears it.
- L155:
  ```
  # Read by the service's re-serve on song updates and
  # the context menu's Mark and Resume.
  ```
  → rewritten: Read by the service's song re-serve and the context menu's Mark, Resume.

### ProgressHandlers._next

- L369:
  ```
  # JSON-RPC's runtime is in seconds (0 when unknown);
  # rounded, as a runtime, not time left.
  ```
  → rewritten: Seconds from JSON-RPC (0 if unknown), rounded as a runtime, not time left.

### ProgressHandlers._show_news

- L492:
  ```
  # Only aired within new_days and past the library's newest counts as news.
  ```
  → removed

### ProgressHandlers._air_day

- L545:
  ```
  # Joined outside strftime, which on Windows encodes
  # its format with the locale codec.
  ```
  → rewritten: Joined outside strftime: on Windows it encodes the format in the locale codec.
