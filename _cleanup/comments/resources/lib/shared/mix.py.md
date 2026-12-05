# Comments removed or rewritten: `resources/lib/shared/mix.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L16:
  ```
  # A mix's share by its seed's artists, as radios lean 12–36 % on theirs (coding-notes
  # audits/2026-11-12-music-popularity.md); Ash, 12 Nov
  ```
  → rewritten: Fraction of a mix by its seed's artists; radios lean 12–36 % on theirs.
- L19:
  ```
  # most songs of a mix by any one similar artist
  ```
  → rewritten: Song caps per similar artist, and per genre-fill artist while others have songs.
- L20:
  ```
  # and by any one artist of its genre fill, while others have songs
  ```
  → removed
- L21:
  ```
  # a genre's mix leans harder on the artists you played in it
  ```
  → rewritten: Fraction of a genre mix by the artists you played in it.
- L23:
  ```
  # artists a genre's played songs need to make a daily mix; its leads
  ```
  → rewritten: Artists a genre's played songs need for a daily mix, and how many lead it.
- L24:
  ```
  # days of plays the daily mixes read
  ```
  → rewritten: Days of plays the daily mixes read.
- L25:
  ```
  # days for a play's weight to halve (N88; Ash, 14 Nov)
  ```
  → rewritten: Days for a play's weight to halve.
- L26:
  ```
  # days a song just heard is drawn only once the rest run short (Ash, 14 Nov)
  ```
  → rewritten: Days a heard song is drawn only once the rest run short.
- L28:
  ```
  # every card's kept mix (_mix_key): a music clean's end
  ```
  → rewritten: Every card's kept mix (_mix_key), cleared at the end of a music clean.

## spread

- L169:
  ```
  # gap j is the keys in (j - 1, j): before others[j], or after the last
  ```
  → rewritten: Gap j holds the keys in (j - 1, j): before others[j], or after the last.

## take

- L224:
  ```
  # before songs is read: pick's draw is lazy
  ```
  → rewritten: Before songs is read, as pick's draw is lazy.

## drawn

- L238:
  ```
  # Songs not just heard (or never played) first; the rest only when short
  ```
  → removed

## by

- L250:
  ```
  # their own albums' songs, within keep
  ```
  → removed

## mix_songs

- L256:
  ```
  # no second share
  ```
  → removed
- L258:
  ```
  # the seeds' genres, else their artists'
  ```
  → removed
- L265:
  ```
  # a fair share each
  ```
  → removed
- L276:
  ```
  # what the caps left short: the artists' own, then the fill's
  ```
  → rewritten: Uncapped, for what the caps left short: the artists' own first, then the fill's.

## leading_cards

- L337:
  ```
  # the genre you're on now leads (N88), "YYYY-MM-DD HH:MM:SS" sorting as dates
  ```
  → rewritten: Kodi's "YYYY-MM-DD HH:MM:SS" sorts as dates, so the genre played last leads.

## kept_mix

- L409:
  ```
  # another call kept one meanwhile
  ```
  → rewritten: Another call may have kept one meanwhile.

## recheck_similar

- L440:
  ```
  # this key alone, and only while it still holds this mix
  ```
  → rewritten: Only while this key still holds this mix.
