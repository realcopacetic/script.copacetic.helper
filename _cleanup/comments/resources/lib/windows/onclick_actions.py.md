# Comments removed or rewritten: `resources/lib/windows/onclick_actions.py`

Copied verbatim by cleanup batch H5; line numbers are main at 4b712b9. Deleted in F1.


## browse

- L43:
  ```
  # Kodi returns the default, or [] for several, on cancel (Dialog.cpp browse)
  ```
  → rewritten: On cancel Kodi returns the default, or [] for several (Dialog.cpp browse).

## browse_image

- L104:
  ```
  # Seed the scratchpad; one-arg Skin.SetImage uses the current string
  # value as its starting hint.
  ```
  → rewritten: One-arg Skin.SetImage opens the browser at the string's current value, so seed it.
- L111:
  ```
  # Wait for the dialog to open (bounded against silent failure).
  ```
  → removed
- L122:
  ```
  # Wait for the dialog to close.
  ```
  → removed
- L127:
  ```
  # Poll for writeback — Kodi commits the new value shortly after the
  # dialog closes, not synchronously with it. Bounded to ~1s.
  # Loop exits early as soon as the value differs from the seed.
  ```
  → rewritten: Kodi writes the value just after the dialog closes, not with it: poll up to 1 s.
- L140:
  ```
  # clear
  ```
  → removed
