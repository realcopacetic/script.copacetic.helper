# Comments removed or rewritten: `resources/lib/shared/utilities.py`

Copied verbatim by cleanup batch H7; line numbers are main at 81b3963. Deleted in F1.


## reset_dev_state

- L135:
  ```
  # the service's settings hook may be first
  ```
  → rewritten: The service's settings hook may have removed it first.

## play_files

- L249:
  ```
  # The service holds playlist_revision meanwhile: a queue list fetched mid-fill
  # walks the playlist as it grows
  ```
  → rewritten: The service holds playlist_revision while this is set, so a queue list isn't fetched from a playlist still filling.
- L255:
  ```
  # keeps a previous shuffle's flag: set it explicitly below
  ```
  → rewritten: clear() keeps a previous shuffle's flag, so it is set explicitly below.

## add_songs

- L276:
  ```
  # a bare add's label
  ```
  → removed

## (module)

- L322:
  ```
  # Kodi's info dialogs: video, song, music (album, artist) and add-on information. Song
  # comes before music: Kodi opens song info over an album's.
  ```
  → rewritten: Kodi's info dialogs: video, song, music (album, artist) and add-on; song comes before music, as Kodi opens song info over an album's.

## clear_cache

- L445:
  ```
  # every table lives in the one LOOKUPS file
  ```
  → rewritten: Every table lives in the one LOOKUPS file, so one vacuum covers them.

## replace_file

- L501:
  ```
  # a mount owned by another uid refuses chmod
  ```
  → rewritten: mkstemp creates 0600; a mount owned by another uid refuses chmod.
- L502:
  ```
  # mkstemp creates 0600
  ```
  → removed

## (module)

- L850:
  ```
  # not \b, as "_" is a word character
  ```
  → rewritten: S01E02, S01E02E03 or 1x07, not inside a word or a %xx escape but after one; lookbehinds, not \b, as "_" is a word character.
- L851:
  ```
  # not in a word or an escape; after one
  ```
  → removed
- L852:
  ```
  # S01E02, S01E02E03
  ```
  → removed
- L853:
  ```
  # 1x07
  ```
  → removed

## clean_name

- L886:
  ```
  # A bare name as the "path": the extension keeps the last word from reading as one.
  # The title keeps the code in front while cleaned: Kodi cuts no tag at position 0
  ```
  → rewritten: A bare name as the "path" needs an extension, or its last word reads as one; the title keeps the code in front, as Kodi cuts no tag at position 0.

## file_clean_name

- L962:
  ```
  # its GetMovieName names the stack, as its label
  ```
  → rewritten: Kodi's GetMovieName names the stack as a whole, as its label does.
- L966:
  ```
  # split the stack's name, not a part's
  ```
  → removed

## evaluate_expression

- L1161:
  ```
  # Only the names it reads: the builder passes its whole token table
  ```
  → rewritten: _eval_node reads only the names used: the builder passes all its tokens.
