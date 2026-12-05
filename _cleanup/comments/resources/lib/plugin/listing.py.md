# Comments removed or rewritten: `resources/lib/plugin/listing.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L11:
  ```
  # Kodi's content_type=, a group
  ```
  → removed
- L12:
  ```
  # The window a root with no content_type= opened in: Add-on info's Open runs the
  # helper in Videos (Kodi picks video before audio), so it lists the video group alone
  ```
  → rewritten: Add-on info's Open runs the helper in Videos (Kodi picks video first), so it lists that group alone.
- L15:
  ```
  # the rails' default length
  ```
  → removed
- L16:
  ```
  # Per group, Kodi's string and icon, then (add-on string, the rail's icon, its path's
  # params) per Home rail the helper lists with no input; no stamps, so paths stay live
  ```
  → rewritten: Per group, Kodi's string and icon, then each Home rail's; paths carry no stamps so they stay live.

## build

- L85:
  ```
  # an empty listing, as an unknown info= gives
  ```
  → rewritten: An empty listing, as an unknown info= gives.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 17) — rewritten

```python
# Add-on info's Open runs the helper in Videos (Kodi
# picks video first), so it lists that group alone.
```

### module level (line 21) — rewritten

```python
# Per group, Kodi's string and icon, then each Home
# rail's; paths carry no stamps so they stay live.
```

### PluginListing.build (line 90) — removed

```python
            # An empty listing, as an unknown info= gives.
```
