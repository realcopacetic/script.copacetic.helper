# Comments removed or rewritten: `resources/lib/art/splash.py`

Copied verbatim by cleanup batch H6; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L19:
  ```
  # In the master profile's add-on data, for every profile: the login screen runs as the
  # master profile, and a skin's splash opens before the service. A skin reads them by
  # these paths: the login screen and splash by profile name, the splash's fallback.
  ```
  → rewritten: In the master profile's add-on data, as the login screen runs as master and the splash opens before the service; the skin reads these paths by profile name.

## blur

- L26:
  ```
  # a name that can't be a file name everywhere
  ```
  → rewritten: Characters some file systems refuse in a file name.

## bake_profiles

- L97:
  ```
  # a failed blur keeps the last one
  ```
  → rewritten: A failed blur keeps the last one.
- L102:
  ```
  # two bakes can race: window close, service
  ```
  → rewritten: Two bakes can race (window close and service).
