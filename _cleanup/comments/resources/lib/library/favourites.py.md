# Comments removed or rewritten: `resources/lib/plugin/favourites.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L11:
  ```
  # Library folders a favourite can open, by their ids: a show or season under
  # titles, in progress or one filter node (genres/3, years/2010 …); an artist
  # under artists or a genre, role or source; an album under an artist, a year or
  # an album node. An all-seasons or all-albums node is the show or artist itself
  ```
  → rewritten: Library folders a favourite can open; an all-seasons or all-albums node is the show or artist.
- L34:
  ```
  # Stacks and archive members the video library stores whole as the file name
  ```
  → rewritten: The video library stores stacks and archive members whole as the file name.
- L36:
  ```
  # Libraries a favourite's file can be in, by their JSON-RPC list method
  ```
  → removed
- L44:
  ```
  # CFavouritesURL::Parse
  ```
  → rewritten: Which parameter holds the target, as CFavouritesURL::Parse reads it.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### module level (line 16) — rewritten

```python
# Library folders a favourite can open; an all-seasons
# or all-albums node is the show or artist.
```
