# Comments removed or rewritten: `resources/lib/plugin/music.py`

Copied verbatim by cleanup batch H2; line numbers are main at 8d42c42. Deleted in F1.


## (module)

- L46:
  ```
  # Details Kodi's own musicdb items carry as {type}_{field} properties too
  ```
  → rewritten: Kodi's own musicdb items carry these details as {type}_{field} properties too.
- L65:
  ```
  # reciprocal rank fusion: how fast credit falls with place (1st 1/11)
  ```
  → rewritten: Reciprocal rank fusion's constant: first place earns 1/11.
- L66:
  ```
  # What's streamed now counts four times all-time listening: closest to YouTube Music's
  # top 10s over six artists (N126, Ash 17 Nov; coding-notes audits/2026-11-17-deezer.md)
  ```
  → rewritten: Streaming counts four times all-time listening, closest to YouTube Music's top 10s.
- L69:
  ```
  # song titles in common that identify an artist with no album in common
  ```
  → rewritten: Song titles in common that identify an artist with no album in common.
- L70:
  ```
  # Titles many albums share (title_key form): a ranking row matches them by MBID only
  ```
  → rewritten: Titles many albums share, matched by MBID only.
- L72:
  ```
  # a release with fewer different songs yields to a same-year album
  ```
  → rewritten: A release with fewer different songs yields to a same-year album.
- L73:
  ```
  # Music info's word for how popular an item is, never a raw number (N13, Ash 14 Nov)
  ```
  → rewritten: Music info shows a place, never a raw number, and only within the first ten.
- L74:
  ```
  # "#2 song", "Your #3 artist": only within the first ten
  ```
  → removed
- L75:
  ```
  # artist_places' cache key: a music scan's end
  ```
  → rewritten: artist_places' cache key, kept until a music scan ends.
- L76:
  ```
  # Deezer fans an artist needs to read "Popular"
  ```
  → rewritten: Deezer fans an artist needs to read "Popular".
- L77:
  ```
  # Move up, Move down
  ```
  → rewritten: Kodi's Move up and Move down strings.
- L80:
  ```
  # artists a daily mix card names (Ash, 13 Nov)
  ```
  → removed
- L81:
  ```
  # its multiart: every artist of the mix, up to 25 slides (Ash, 13 Nov)
  ```
  → removed
- L82:
  ```
  # MusicBrainz's artist types that are born and die; any other forms and disbands
  ```
  → rewritten: MusicBrainz artist types that are born and die; the rest form and disband.

## mix_cards

- L161:
  ```
  # most played still there
  ```
  → rewritten: The most played genre still in the library.
- L179:
  ```
  # a skin's icon, by name
  ```
  → rewritten: The skin picks its icon by this name.

## song_finder

- L276:
  ```
  # different songs per release, so a remix EP of one title stays a single
  ```
  → rewritten: Different songs per release, so a remix EP of one title stays a single.
- L279:
  ```
  # undated last; among full albums (editions, live) the scan order stands
  ```
  → rewritten: Undated releases last; among full albums the scan order stands.
- L287:
  ```
  # untagged songs
  ```
  → removed
- L288:
  ```
  # titles of symbols only; a new album's "Intro"
  ```
  → rewritten: Symbol-only titles key to "", and generic ones such as "Intro" name no one song.

## rank_songs

- L382:
  ```
  # most played; earliest release
  ```
  → removed

## library_artist_ids

- L520:
  ```
  # "is" ignores case: the name exactly, and no other artist's id
  ```
  → rewritten: "is" ignores case, so the name matches exactly and no other artist's id.

## song_play_place

- L582:
  ```
  # titles of symbols only: no one song
  ```
  → rewritten: Symbol-only titles name no one song.

## similar_artists

- L604:
  ```
  # its songs are read only to check a first Deezer match
  ```
  → rewritten: Its songs are read only to check a first Deezer match.

## dial_item

- L673:
  ```
  # focused(); addon.xml rows hide on it
  ```
  → rewritten: focused() reads it; addon.xml's context rows hide on it.

## R2 (re-cut)

Line numbers from main `9c2c995`.

### uncensored (line 224) — rewritten

```python
    if not any(pieces):  # "***" would fit any title that long
```

### song_finder (line 302) — rewritten

```python
        # Symbol-only titles key to "", and generic
        # ones such as "Intro" name no one song.
```
