# Comments removed or rewritten: `resources/lib/service/clashes.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L21:
  ```
  # Add-ons that do a job the helper's features do: the features (skin settings) they
  # overlap, and the question asked about each
  ```
  → removed
- L29:
  ```
  # the service sets it
  ```
  → removed
- L30:
  ```
  # Home property: the running check's token
  ```
  → removed
- L34:
  ```
  # Writes a script hands the service (JSONRPC.NotifyAll), so they never overlap
  ```
  → rewritten: A script hands its writes to the service (JSONRPC.NotifyAll), so writes never overlap.

## apply

- L125:
  ```
  # None: not asked
  ```
  → removed
- L126:
  ```
  # "" while off
  ```
  → removed
- L128:
  ```
  # uninstalled while off: nothing to give back
  ```
  → removed
- L136:
  ```
  # Not off yet, or an install or update switched it back on (LoadAddon)
  ```
  → rewritten: Not off yet, or an install or update switched it back on (LoadAddon).

## _ask

- L210:
  ```
  # custom (2): Keep both
  ```
  → rewritten: Custom button: returns 2.
- L211:
  ```
  # no (0): Not now
  ```
  → rewritten: No button: returns 0.
- L212:
  ```
  # yes (1): Switch off
  ```
  → rewritten: Yes button: returns 1.
- L214:
  ```
  # No button pressed (a quit, a skin reload, Dialog.Close) reads as no (0)
  ```
  → rewritten: Closing with no button (quit, skin reload, Dialog.Close) counts as no.

## check

- L226:
  ```
  # The running one asks about those unasked once Home settles; one that needs
  # asking about after its questions open waits for the next check
  ```
  → removed
- L229:
  ```
  # A token, so a check outlived by a helper restart stops and leaves the new guard
  ```
  → rewritten: A token, so a check outlived by a helper restart stops and leaves the new guard.
- L235:
  ```
  # Read again after the wait: a reset may land meanwhile
  ```
  → rewritten: Read again after the wait, as a reset may land meanwhile.
