# Comments removed or rewritten: `resources/lib/shared/art_details.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L40:
  ```
  # the marked folders' paths
  ```
  → removed
- L41:
  ```
  # A verdict stands until refreshed or the file changes; a year, so a moved or deleted
  # file's row is pruned in time
  ```
  → rewritten: A year, so the row of a moved or deleted file is pruned in time.
- L44:
  ```
  # the least score a match needs; below it the file shows nothing
  ```
  → removed
- L45:
  ```
  # A label whose words are some of the title's scores the share it covers: from
  # CONTAIN up when it has CONTAIN_WORDS or more and covers half the title (Hokusai's
  # Great Wave); otherwise at most SHARE_MAX, which no year bonus lifts to THRESHOLD
  # ("Green Forest" in "Yellow and Green Forest")
  ```
  → rewritten: SHARE_MAX plus any year bonus stays under THRESHOLD (see title_score).
- L54:
  ```
  # Supports a painting is made on, as Wikidata names them: the surface when no
  # applies-to-part qualifier says so
  ```
  → rewritten: Supports taken as the painting surface when no applies-to-part qualifier says so.
- L61:
  ```
  # in the file's years, one off, more
  ```
  → removed
- L62:
  ```
  # values kept
  ```
  → removed
- L63:
  ```
  # teachers and influences named on the artist page, the rest counted
  ```
  → removed
- L64:
  ```
  # The Biography tab's line and band's columns (wikidata_details.BIOS), the page's kinds
  ```
  → removed
- L66:
  ```
  # A demonym's adjective endings: Wikidata lists a country's noun too, in no set order
  # (Briton before British, Spaniard after Spanish); the shortest of them wins
  ```
  → rewritten: Demonym adjective endings, as Wikidata also lists a country's noun (Briton).
- L69:
  ```
  # by last digit, else th (and 11th to 13th)
  ```
  → removed
- L70:
  ```
  # Widths Commons scales a picture to, two of its standard thumbnail steps: the 600
  # squares (portrait, rails) at a 4K GUI's 1200 near enough, and full screen
  ```
  → rewritten: Commons thumbnail widths in pixels: 600 squares at a 4K GUI's 1200, and full screen.
- L73:
  ```
  # Words a title is matched without: articles and the small words around them
  ```
  → removed
- L83:
  ```
  # One to twenty, written or in figures, as Roman numerals: "Composition Seven" is VII
  ```
  → removed
- L90:
  ```
  # a Wikidata id ending the name
  ```
  → removed
- L92:
  ```
  # 'Title' from Cycle '…'
  ```
  → removed
- L93:
  ```
  # not an apostrophe
  ```
  → removed
- L94:
  ```
  # smb://user:pass@
  ```
  → removed

## parse

- L123:
  ```
  # a short range's end: (1894-95)
  ```
  → rewritten: A short range's end takes the first year's century: (1894-95).

## title_score

- L175:
  ```
  # b's index is built once
  ```
  → rewritten: Set as b, which SequenceMatcher indexes once, as the labels change seq1.
- L179:
  ```
  # "Green Forest" in "Yellow and Green Forest"
  ```
  → removed
- L188:
  ```
  # the quick ratios are upper bounds: cheap rejects
  ```
  → rewritten: The quick ratios are upper bounds of ratio, so they reject cheaply.

## match

- L204:
  ```
  # Untitled alone names no work: an artist may have dozens labelled so, and a
  # saved one renamed without its [Q-id] would match the first
  ```
  → rewritten: An artist may have dozens of Untitled works: a bare Untitled would match one.
- L208:
  ```
  # no title under this reaches the threshold
  ```
  → removed

## _medium

- L234:
  ```
  # dicts: each label once, in Wikidata's order
  ```
  → removed

## _kept

- L296:
  ```
  # The file's own Q-id: a merged match keeps the id it went into as qid. A match's
  # name parsed when kept, but a later parse may not read an old one
  ```
  → rewritten: The file's own Q-id, not qid: a merged match's qid is the id it went into.

## look_up

- L334:
  ```
  # tested again after each queue wait
  ```
  → removed
- L336:
  ```
  # stopped: a stale answer keeps no verdict
  ```
  → rewritten: A look-up stopped meanwhile keeps no verdict, as its answer may be stale.

## _found

- L352:
  ```
  # An artist of quote marks or punctuation alone folds empty: a search for ""
  # finds any painter
  ```
  → rewritten: An artist that folds empty would search for "", which finds any painter.
- L358:
  ```
  # A Q-id in the name whose work's creator is the name's artist is the match,
  # by id: no search, so no namesake ranked first nor painter test between
  ```
  → rewritten: A given Q-id by the named artist matches by id, so no namesake ranks first.
- L364:
  ```
  # no such painter
  ```
  → removed
- L366:
  ```
  # still the match when one of the painter's
  ```
  → removed

## _given

- L401:
  ```
  # Its label, not the file's spelling: the same name, Wikidata's case and accents
  ```
  → removed

## search

- L416:
  ```
  # text with no word, such as emoji alone: nothing holds it
  ```
  → removed
- L446:
  ```
  # no words: the matches alone
  ```
  → removed
- L451:
  ```
  # matches before misses
  ```
  → removed
- L457:
  ```
  # A picture moved or deleted keeps its verdict: dropped, as it won't open. The
  # page alone is checked, with no refill: a sleeping NAS stalls each check
  ```
  → rewritten: Only the page returned is checked for gone files: each check can stall on a NAS.

## forget

- L473:
  ```
  # a miss's given id too
  ```
  → removed
- L477:
  ```
  # a merged id: its own item is the row _given read
  ```
  → rewritten: A merged id's own item is the row _given read.
- L479:
  ```
  # exactly: a path's % or _ would match other files
  ```
  → rewritten: Exactly this key: a path's % or _ would match other files.

## (module)

- L560:
  ```
  # Files looked up for served calls, one at a time as the query service asks; before
  # each request the file is still wanted and an asker still current. A verdict, a
  # match or a miss, is news
  ```
  → rewritten: Look-ups for served calls, one at a time; each request rechecks the file is wanted.

## _ask

- L608:
  ```
  # tested again after each queue wait
  ```
  → removed

## (module)

- L616:
  ```
  # Artist pages' parts for served calls, one request at a time as for files
  ```
  → removed

## _date

- L638:
  ```
  # The query service gives a Julian date as Gregorian from a day's precision on
  ```
  → rewritten: The query service gives a Julian date as Gregorian from a day's precision on.
- L641:
  ```
  # From a year's precision on, years are astronomical (0 is 1 BC); coarser, not
  ```
  → rewritten: Years are astronomical (0 is 1 BC) from a year's precision on, not coarser.
- L646:
  ```
  # 1601 to 1700: the 17th
  ```
  → removed
- L656:
  ```
  # 21-32: January to December
  ```
  → rewritten: Kodi's strings 21 to 32 are January to December.

## artist_fields

- L686:
  ```
  # qid → label, in order
  ```
  → removed
- L690:
  ```
  # Years, or a coarser precision's decade or century
  ```
  → rewritten: Limit 9 is Wikidata's year precision: a coarser one gives its decade or century.
- L694:
  ```
  # Each country's demonyms, the earliest citizenship first (one with no start first)
  ```
  → rewritten: Earliest citizenship first; one with no start sorts first.
- L702:
  ```
  # –1851: the death year alone
  ```
  → removed

## (module)

- L737:
  ```
  # the width a work is saved at, a 4K screen's; a narrower one comes whole
  ```
  → rewritten: Saved width in pixels, a 4K screen's; Commons serves a narrower original whole.
- L738:
  ```
  # the longest file name most file systems and shares take, in UTF-8
  ```
  → rewritten: Longest file name, in UTF-8 bytes, that most file systems and shares take.
- L739:
  ```
  # An artist's name at most, in a saved name and its folder: with " - ''", a year, a
  # Q-id and ".jpg" (about 30), the title keeps about 75, Untitled whole
  ```
  → rewritten: Artist name limit in bytes, leaving the title about 75 and Untitled whole.
- L742:
  ```
  # A work's title where it has none, in its saved name and so its details, which read
  # the name back: English, as the labels every saved name holds
  ```
  → rewritten: English, like the labels in every saved name, as details read the title back from it.
- L745:
  ```
  # Characters a file name can't hold on Windows or an SMB share: left out, a tab or
  # line break a space, a slash or bar a hyphen
  ```
  → rewritten: Characters a Windows or SMB file name can't hold.
- L753:
  ```
  # A dash after a space, between words or at the end: in an artist's saved name, parse
  # would end the name there (" - " follows it)
  ```
  → rewritten: A spaced dash in a saved artist name would end the name when parse reads it back.

## _cut

- L770:
  ```
  # no half character
  ```
  → removed

## save_artist

- L781:
  ```
  # Its dashes closed up before the cut measures it, as the name keeps them
  ```
  → rewritten: Close up dashes before the cut measures the name, as the name keeps them closed.
- L783:
  ```
  # Cleaned again after the cut, as save_name's title: it can end on a quote mark
  ```
  → rewritten: Cleaned again after the cut, which can end on a quote mark (as save_name's title).
- L785:
  ```
  # And closed up again, as a quote mark or a dot gone can leave one at the end
  ```
  → rewritten: Closed up again, as a dropped quote mark or dot can leave a dash at the end.

## save_name

- L804:
  ```
  # Cleaned again: a cut, or a quote mark gone, can leave an edge safe drops; the
  # artist's cut leaves room for UNTITLED whole
  ```
  → rewritten: Cleaned again, as a cut or a dropped quote mark can leave an edge safe drops.

## save_path

- L843:
  ```
  # a trailing separator: a folder's test
  ```
  → rewritten: With its trailing separator, exists tests a folder.

## save

- L866:
  ```
  # not a JPEG: a PNG or TIFF original
  ```
  → rewritten: No JPEG magic bytes: a PNG or TIFF original.
- L872:
  ```
  # its separator kept
  ```
  → removed
- L884:
  ```
  # its own part only: a torn file never takes the path
  ```
  → rewritten: Only this save's own part file, so a torn file never takes the path.
