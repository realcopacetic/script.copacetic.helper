# Comments removed or rewritten: `resources/lib/script/library.py`

Copied verbatim by cleanup batch H3; line numbers are main at 0af9588. Deleted in F1.


## module

- L31:
  ```
  # kind: (list method, result key, id key, set method)
  ```
  → rewritten: Each kind maps to its list method, result key, id key and set method.
- L73:
  ```
  # only network shares: a local path may exist on one device and not another
  ```
  → rewritten: Only network shares, as a local path may exist on one device and not another.
- L79:
  ```
  # seconds refresh_cached waits for its sources to answer
  ```
  → rewritten: Seconds refresh_cached waits for its sources to answer.
- L81:
  ```
  # list params past the GUI's own filters: remove_broken_art checks song artists (the
  # refresh-all can list them) and singles; clean_image_cache keeps every role too
  ```
  → rewritten: Past the GUI's filters: broken-art checks song artists and singles; cache cleaning every role.
- L86:
  ```
  # a silenced host still gets one link in 50, so it can come back
  ```
  → rewritten: A silenced host still gets one link in 50 checked, so it can come back.
- L88:
  ```
  # failures and skips per host this run; from SILENT_AFTER its links are skipped,
  # bar a probe every PROBE_EVERY
  ```
  → rewritten: Failures and skips per host this run; past SILENT_AFTER its links are skipped bar probes.

## library_art

- L105:
  ```
  # songs: art is quicker with albumid (Omega AudioLibrary.cpp GetSongs)
  ```
  → rewritten: Songs ask for albumid, as Kodi reads song art quicker with it (AudioLibrary.cpp GetSongs).

## api_rows

- L160:
  ```
  # Wikidata's, exactly: a film's, show's (a season's or episode's), artist's or
  # album's details and the answers they were built from (wikidata_details.built_from)
  ```
  → removed
- L168:
  ```
  # [""] when untagged
  ```
  → rewritten: An untagged artist has [""], so mbid is then empty.
- L175:
  ```
  # "" when untagged
  ```
  → removed

## remove_textures

- L216:
  ```
  # Kodi makes both operators an unescaped LIKE (DatabaseQuery.cpp): match again
  ```
  → rewritten: Kodi makes both operators an unescaped LIKE (DatabaseQuery.cpp), so match again here.

## refresh_cached

- L255:
  ```
  # processed rows hold url_decode_path's form; older ones the URL as the skin
  # passed it, which the plugin unquotes once: wrapped, plain or (embedded art)
  # once-unquoted
  ```
  → rewritten: Processed rows hold url_decode_path's form, older ones the URL unquoted once: try all three.
- L263:
  ```
  # outputs of a source Kodi hadn't cached are named by its URL and rewritten in
  # place (art/cache.py with_process_variant): drop Kodi's copies of those
  ```
  → rewritten: Outputs of a source Kodi hadn't cached are named by its URL (art/cache.py): drop Kodi's copies.
- L269:
  ```
  # a source that can't be read now keeps its copy: it may be the only one left
  ```
  → rewritten: A source that can't be read now keeps its copy, as it may be the only one left.

## _readable

- L304:
  ```
  # music@, video@ or a transform: still wrapped
  ```
  → rewritten: Embedded art (music@, video@) and transforms are still wrapped.
- L316:
  ```
  # HTTPError and URLError too
  ```
  → rewritten: This also covers HTTPError and URLError.

## _share_status

- L400:
  ```
  # the share is asleep or refuses this device
  ```
  → rewritten: The share is asleep or refuses this device.
- L404:
  ```
  # hidden names are left out of listings
  ```
  → rewritten: Hidden names are left out of listings.

## _web_status

- L438:
  ```
  # a malformed host, e.g. an unclosed [
  ```
  → rewritten: A malformed host, such as an unclosed [, raises ValueError.
- L441:
  ```
  # claimed first, so workers rarely probe at once
  ```
  → rewritten: Counted before the request, so workers rarely probe one host at once.
- L444:
  ```
  # a space or non-ASCII character is still checked
  ```
  → rewritten: Quoted so a URL with a space or non-ASCII character is still checked.
- L451:
  ```
  # before URLError: it is one
  ```
  → rewritten: Caught before URLError, as HTTPError is one.
- L455:
  ```
  # connecting: no name, refused, timed out
  ```
  → rewritten: Connecting failed: no name, refused or timed out.
- L459:
  ```
  # a lookup that timed out or failed for now
  ```
  → rewritten: The name lookup timed out or failed for now.
- L466:
  ```
  # connected, then no reply: a hung server
  ```
  → rewritten: Connected, then no reply: a hung server.
- L469:
  ```
  # mid-reply reset; bad URL
  ```
  → rewritten: A reset mid-reply, or a bad URL.
- L471:
  ```
  # both answered 404 or 410: the server is up
  ```
  → rewritten: Both answered 404 or 410, so the server is up.

## check

- L488:
  ```
  # local paths, embedded (music@, video@), transforms, add-on schemes
  ```
  → rewritten: Local paths, embedded art, transforms and add-on schemes aren't checked.

## broken_urls

- L519:
  ```
  # don't wait on checks still running: a cancel closes the dialog at once
  ```
  → rewritten: Don't wait on running checks, so a cancel closes the dialog at once.

## R3 (re-cut)

Line numbers are main at 1ca431b.

### (module)

- L87:
  ```
  # Past the GUI's filters: broken-art checks song artists and singles; cache cleaning
  # every role.
  ```
  → rewritten: Past the GUI's filters: CHECKED adds song artists and singles, EVERYTHING every role.
- L95:
  ```
  # Failures and skips per host this run; past SILENT_AFTER its links are skipped bar
  # probes.
  ```
  → rewritten: Failures and skips per host this run; past SILENT_AFTER, links skip bar probes.

### library_art

- L112:
  ```
  # Songs ask for albumid, as Kodi reads song art quicker with it (AudioLibrary.cpp
  # GetSongs).
  ```
  → rewritten: Kodi reads song art quicker with albumid asked for (AudioLibrary.cpp GetSongs).

### remove_textures

- L223:
  ```
  # Kodi makes both operators an unescaped LIKE (DatabaseQuery.cpp), so match again
  # here.
  ```
  → rewritten: Kodi makes both operators an unescaped LIKE (DatabaseQuery.cpp), so match again.

### refresh_cached

- L263:
  ```
  # Processed rows hold url_decode_path's form, older ones the URL unquoted once: try
  # all three.
  ```
  → rewritten: Rows hold url_decode_path's form, older ones the URL unquoted once: try all three.
- L270:
  ```
  # Outputs of a source Kodi hadn't cached are named by its URL (art/cache.py): drop
  # Kodi's copies.
  ```
  → rewritten: Outputs of a source Kodi hadn't cached are named by its URL (art/cache.py).

### _readable

- L324:
  ```
  # This also covers HTTPError and URLError.
  ```
  → removed

### _share_status

- L409:
  ```
  # The share is asleep or refuses this device.
  ```
  → removed

### _web_status

- L449:
  ```
  # A malformed host, such as an unclosed [, raises ValueError.
  ```
  → moved into the block below, unchanged
- L465:
  ```
  # Caught before URLError, as HTTPError is one.
  ```
  → moved into the block below, unchanged
- L470:
  ```
  # Connecting failed: no name, refused or timed out.
  ```
  → removed
- L475:
  ```
  # The name lookup timed out or failed for now.
  ```
  → removed
- L483:
  ```
  # Connected, then no reply: a hung server.
  ```
  → moved into the block below, unchanged
- L487:
  ```
  # A reset mid-reply, or a bad URL.
  ```
  → removed

### check

- L508:
  ```
  # Local paths, embedded art, transforms and add-on schemes aren't checked.
  ```
  → removed
