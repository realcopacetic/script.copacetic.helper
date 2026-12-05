# Comments removed or rewritten: `resources/lib/shared/tags.py`

Copied verbatim by cleanup batch H8; line numbers are main at 81b3963. Deleted in F1.


## (module)

- L14:
  ```
  # bytes: an ID3v2 tag's header, and its footer
  ```
  → rewritten: Bytes: an ID3v2 header or footer, an ID3v1 tag (last in the file), an APEv2 footer.
- L15:
  ```
  # bytes: an ID3v1 tag, last in the file
  ```
  → removed
- L16:
  ```
  # bytes: an APEv2 tag's footer
  ```
  → removed
- L17:
  ```
  # Monkey's, WavPack, Musepack 8, 7
  ```
  → rewritten: Monkey's Audio, WavPack, Musepack 8 and 7.
- L18:
  ```
  # ID3v2's text encodings by their byte: Latin-1, UTF-16 with a byte order mark,
  # UTF-16 big-endian, UTF-8
  ```
  → rewritten: ID3v2 text encodings by their byte.
- L21:
  ```
  # bytes of an Ogg comment or APE tag read at most: lyrics are small
  ```
  → rewritten: Most bytes of an Ogg comment or APE tag read: lyrics are small.
- L22:
  ```
  # bytes: an Ogg page's header, ahead of its segment table
  ```
  → rewritten: Bytes of an Ogg page header, before its segment table.
- L23:
  ```
  # The comment packet's mark: Vorbis, Opus, Ogg FLAC (a VORBIS_COMMENT block's header)
  ```
  → rewritten: Comment packet marks (Vorbis, Opus, Ogg FLAC) and their lengths.
- L25:
  ```
  # a FLAC metadata block's type
  ```
  → removed
- L26:
  ```
  # (position, size) -> the bytes there
  ```
  → removed

## read

- L41:
  ```
  # 0 reads the rest
  ```
  → rewritten: Kodi's readBytes(0) would read the rest of the file.

## lyrics

- L44:
  ```
  # an MP3's tag, or one ahead of a FLAC stream
  ```
  → removed

## _id3

- L80:
  ```
  # the whole tag unsynchronised: undone in memory
  ```
  → rewritten: The whole tag is unsynchronised: undo it in memory.
- L84:
  ```
  # an extended header: v2.4's size counts itself, v2.3's doesn't
  ```
  → rewritten: An extended header: v2.4's size counts itself, v2.3's doesn't.
- L87:
  ```
  # v2.2's frames: a 3-letter name and 3-byte size; later ones 4 and 4, then 2 flags
  ```
  → rewritten: v2.2 frames: 3-letter name and 3-byte size; later ones 4 and 4, then 2 flags.
- L89:
  ```
  # v2.4's flags: grouping 0x40, compressed 0x08, encrypted 0x04, unsynchronised
  # 0x02, data length 0x01; v2.3's: compressed 0x80, encrypted 0x40, grouping 0x20
  ```
  → rewritten: v2.4's flags: grouping 0x40, compressed 0x08, encrypted 0x04, unsynchronised 0x02, data length 0x01; v2.3's: compressed 0x80, encrypted 0x40, grouping 0x20.
- L96:
  ```
  # the padding after the last frame, or the file's end
  ```
  → rewritten: The padding after the last frame, or the file's end.
- L101:
  ```
  # A grouping byte, then v2.4's data length, ahead of the text
  ```
  → rewritten: A grouping byte, then v2.4's data length, come before the text.

## _uslt

- L119:
  ```
  # UTF-16: a two-byte terminator, aligned
  ```
  → rewritten: UTF-16 has a two-byte terminator, aligned.

## _ogg

- L170:
  ```
  # the packet goes on
  ```
  → rewritten: A 255 lacing value means the packet goes on.
- L171:
  ```
  # the comment, cut at MAX_TAG
  ```
  → rewritten: The second packet is the comment, cut at MAX_TAG.

## _ape

- L198:
  ```
  # the tag's size counts its items and footer, not a header ahead of them
  ```
  → rewritten: The tag's size counts its items and footer, not a header before them.
- L205:
  ```
  # past the items read: a count too high, or the cut at MAX_TAG
  ```
  → rewritten: Past the items read: a count too high, or the cut at MAX_TAG.
- L207:
  ```
  # 0 text, 2 binary, 4 a link
  ```
  → rewritten: 0 text, 2 binary, 4 a link.
- L210:
  ```
  # cut at MAX_TAG: a part of lyrics would win over LRCLIB's
  ```
  → rewritten: Cut at MAX_TAG: partial lyrics would win over LRCLIB's.
- L212:
  ```
  # TagLib keeps the last of a key
  ```
  → rewritten: TagLib keeps the last of a key.

## _comment

- L227:
  ```
  # a field takes 4 at least
  ```
  → removed
- L231:
  ```
  # cut at MAX_TAG: a part of lyrics would win over LRCLIB's
  ```
  → removed
