# Comments removed or rewritten: `resources/lib/plugin/handlers.py`

Copied verbatim by cleanup batch H1; line numbers are main at 8b0d9de. Deleted in F1.


## (module)

- L147:
  ```
  # A band chip's property, wikidata_{column}_{n}: its column
  ```
  → removed
- L149:
  ```
  # The playing song's identity for target=player, by labels a plugin URL carries
  # intact (a path or title can hold "&key=" or a "|", which cut it): its id, and its
  # queue position and length for songs outside the library
  ```
  → rewritten: Read by labels, not the URL: a path or title holding "&key=" or "|" would cut it.
- L164:
  ```
  # VideoLibrary.Get{…}s per library type
  ```
  → removed
- L165:
  ```
  # name field
  ```
  → removed
- L166:
  ```
  # TMDb's show status as _show_news's show_status: no more episodes, or more to come
  ```
  → removed
- L168:
  ```
  # Air dates' %b with short_months=3, by GUI language (ISO 639-1), where Kodi's short
  # months (51-62) run past three letters (French's janv., juill.): a skin whose date
  # sits in a set room asks for it. Every other language reads Kodi's
  ```
  → rewritten: Kodi's French short months run past three letters (janv., juill.); short_months=3 uses these.
- L172:
  ```
  # the handler's name: its item's path, its calls' parent
  ```
  → removed
- L173:
  ```
  # their Wikidata details and story band: the show's
  ```
  → removed
- L174:
  ```
  # the types with a story band
  ```
  → removed
- L175:
  ```
  # TMDb's original_language codes that aren't ISO 639-1, which Kodi can't name
  ```
  → rewritten: TMDb's "cn" isn't ISO 639-1, so Kodi can't name it.
- L180:
  ```
  # and the music OSD, whose rails serve alike, and PVR guide and recording info
  ```
  → rewritten: Also the music OSD (10120), PVR guide info (10600) and recording info (10601).
- L182:
  ```
  # a modal dialog: a run guarded by SLIDESHOW_PICTURE follows it
  ```
  → rewritten: The slideshow is a modal dialog; a run guarded by SLIDESHOW_PICTURE carries on under it.
- L183:
  ```
  # the picture shown, free of "|" and "&"
  ```
  → rewritten: The slide index never holds "|" or "&", so a plugin URL carries it intact.

## _FocusGuard.__init__

- L252:
  ```
  # the identity read when the item moved on
  ```
  → removed

## _FocusGuard.alive

- L260:
  ```
  # A served run stops at a newer arrival: one identity test and a property read
  ```
  → removed
- L265:
  ```
  # Nothing in the visualisation takes focus: its window and the song decide.
  # A stop empties the identity, so it aborts too.
  ```
  → rewritten: The visualisation takes no focus, so its window and the song decide; a stop clears the song.
- L288:
  ```
  # A modal dialog over the window answers the reads below, and nothing under
  # it moves. An info dialog's rails share the window's ids, so under one only
  # a run that reads none of them carries on. The slideshow's picture moves.
  ```
  → rewritten: A modal dialog on top answers the reads below, and an info dialog shares the window's rail ids.

## (module)

- L338:
  ```
  # A library show's titles path: its id, then the listed season, if any
  ```
  → removed
- L341:
  ```
  # A JSON escape in a search query, as set_search_query writes it (ô, \")
  ```
  → removed
- L343:
  ```
  # pictures art_search lists with no limit=: search's longest rail
  ```
  → rewritten: Search's longest rail, the count art_search lists when no limit= is given.

## PluginHandlers.__init__

- L361:
  ```
  # a served list's: its guards test it first
  ```
  → removed
- L362:
  ```
  # a served list's re-serve, for an answer that lands later
  ```
  → removed
- L363:
  ```
  # the raw query params came from: a service has no argv
  ```
  → removed
- L364:
  ```
  # a served arrival's mark: its property's value
  ```
  → removed
- L365:
  ```
  # a served list's dialog, as its ring named it; 0: none
  ```
  → removed
- L379:
  ```
  # target=item reads the window's own item (an info dialog's): a bare
  # ListItem prefix, since a Container one lands on the focused container.
  ```
  → rewritten: A bare ListItem prefix reads the window's own item; a Container one reads the focused list.
- L382:
  ```
  # target=player reads the playing song (Player.Art); it has no position either
  ```
  → removed

## PluginHandlers._guard

- L433:
  ```
  # A "|" ends a plugin URL's options, so a guard ending in a label holding
  # one arrived cut there: the live identity is cut to match
  ```
  → rewritten: A "|" ends a plugin URL's options, so the live identity is cut there to match the URL's.
- L438:
  ```
  # The identity the URL carries (song=, focus_guard=); with none, the one now: a
  # "|" in an earlier param, such as a plot, cuts the guard off the URL
  ```
  → rewritten: With no guard in the URL (a "|" in an earlier param can cut it off), use the live identity.

## PluginHandlers._info_window

- L486:
  ```
  # Never another window: a serve its dialog's close outran would read controls
  # there (Non-Existent Control 4046); 9999 fails _info_on_top and the guard
  ```
  → rewritten: Never another window, whose same-id controls a late serve would read; 9999 fails the guards.

## PluginHandlers._info_on_top

- L499:
  ```
  # Kodi's own Information swaps the item behind the busy dialog; a
  # trailer's resolve shows it too (service/player.py), swapping nothing
  ```
  → rewritten: Kodi's Information shows the busy dialog and swaps the item; a trailer resolve swaps nothing.
- L512:
  ```
  # Behind the busy dialog the item may have swapped: a run whose guard a "|" cut
  # off would guard the new item (_guard reads it now), so it stops instead
  ```
  → rewritten: The item may have swapped behind the busy dialog, which a guard cut by "|" can't see: stop.

## PluginHandlers._visit_superseded

- L535:
  ```
  # served: the arrival is the visit
  ```
  → removed

## PluginHandlers._get_tmdb_item

- L586:
  ```
  # off: skip resolve_tmdb_context's uniqueid lookup
  ```
  → removed

## PluginHandlers._artwork_held

- L761:
  ```
  # Kodi takes a non-numeric id as 0, the focused container; another window on
  # top would answer with its own control of that id.
  ```
  → rewritten: Kodi reads a non-numeric id as 0, the focused container, which another window on top answers.
- L764:
  ```
  # <scope>/pos/dbid/visit, or held/<scope>/<key> from an earlier hold
  ```
  → rewritten: Holds scope/pos/dbid/visit, or held/scope/key after an earlier hold.
- L774:
  ```
  # The guard's own read, not a fresh one: the cursor may be back already.
  ```
  → rewritten: Use the guard's own read, not a fresh one: the cursor may already be back.

## PluginHandlers._name_unstamped_hold

- L796:
  ```
  # Identity labels guard something other than a position. The cursor's
  # container must be in this window: absent in another (Back to Home over a
  # trailer), where the guard read another window's item. A list with no
  # cursor names its hold itself (hold_key), in its own target.
  ```
  → rewritten: The cursor's container must be in this window, else the guard read another window's item.
- L811:
  ```
  # The name first: a URL read between the two then never pairs a new count
  # with the position the cursor is on.
  ```
  → rewritten: Name first, so a URL read in between never pairs a new count with the cursor's position.

## PluginHandlers._multiart_dict

- L830:
  ```
  # Cache only: no network wait before the seed; the metadata serve fills it.
  # Served, a stale or missing entry is fetched aside, and its news serves artwork
  # again
  ```
  → rewritten: Cache only, so the seed never waits on the network; the metadata serve fills the cache.
- L841:
  ```
  # multiart_first: read from the serve's own item, which the skin draws under
  # the register (a favourite's thumb), not from multiart_target's. A skin icon
  # or Kodi's thumb:// pseudo-path is no image the slot draws: none then.
  ```
  → rewritten: Read from the serve's own item; a skin icon or a thumb:// pseudo-path is no drawable image.

## PluginHandlers.artwork

- L868:
  ```
  # A serve with no focus_ids (the primary view) is unguarded on focus moves.
  ```
  → removed
- L882:
  ```
  # Read here, not passed in the URL: a "|" in the text would end Kodi's options
  ```
  → rewritten: Read here, not passed in the URL: a "|" in the text would end Kodi's options.
- L892:
  ```
  # The window's own item or the playing song has no position, and a modal
  # dialog over the window would answer for it: no cursor stamp, no neighbours.
  ```
  → rewritten: The window's own item or the playing song has no position, and a modal would answer for it.
- L899:
  ```
  # Songs outside the library share an empty DBID: their file doesn't (not the
  # guard's identity, whose queue position a shuffle moves mid-song)
  ```
  → rewritten: Songs outside the library share an empty DBID, so their file tells them apart.
- L907:
  ```
  # A served settle's cursor is the request's, its visit too; a move's, as a
  # plugin's, is read now with the live visit
  ```
  → removed
- L911:
  ```
  # the settle's mark is the cursor
  ```
  → removed
- L924:
  ```
  # Scope of this serve, needed before seeding: the seeder must know
  # whether the register's previous content is same-container.
  ```
  → rewritten: Scope comes before seeding: the seeder must know if the register's content is same-container.
- L931:
  ```
  # A cleared cursor (back from an info dialog) scopes to the focused view.
  ```
  → removed
- L939:
  ```
  # multiart_target: the family's own item when the focused one only stands
  # for it (a favourite's library item, 9040); identity stays the focused one.
  # Read before the image jobs: a seeded family's first slide is the backdrop,
  # so 9300's blur is 9400's blur of slide 0.
  ```
  → rewritten: Read before the image jobs: a seeded family's first slide is the backdrop the blur uses.
- L945:
  ```
  # The target reading as another item (it hadn't landed, or a modal dialog
  # opened, whose containers Python reads) holds: no seed or clear from it.
  ```
  → rewritten: A target reading as another item (not landed, or under a modal) holds: no seed or clear.
- L954:
  ```
  # seed_multiart seeds only then
  ```
  → removed
- L956:
  ```
  # Kodi ends a plugin URL's options at its first "|" (art headers), and the
  # parser a value at a raw URL's own "&KEY=": each art URL is read whole by the
  # label the skin names (read_art_urls), headers kept, and a band label cut off
  # after the icon's is the item's own. A dialog on top would answer the reads,
  # so then only a read the URL's value vouches for stands: a hold could outlast
  # the dialog (an info rail's URL rests through it).
  ```
  → rewritten: Kodi ends a plugin URL's options at the first "|", so each art URL is read whole by its label.
- L970:
  ```
  # Served, a dialog that opened during the reads answered them: stop as covered,
  # and the service reads the probe again once the window is back on top
  ```
  → rewritten: A dialog that opened during the reads answered them: stop, and the service re-reads later.
- L977:
  ```
  # A song with no art (a stream): none of the last one stays
  ```
  → rewritten: A song with no art (a stream) must not keep the last song's.
- L992:
  ```
  # Where the time before the image work goes: each window and focus read waits
  # for Kodi's render lock.
  ```
  → removed
- L1009:
  ```
  # Under an info dialog its rails answer for this window's (they share ids): no
  # family, register or window properties from them; its close serves again.
  # The playing song is read from Player infos, which no dialog answers for.
  ```
  → rewritten: An info dialog's rails share this window's ids, so nothing is written under one.
- L1018:
  ```
  # one image never turns: no family lands
  ```
  → removed
- L1024:
  ```
  # A serve whose visit ended (A→B→A: the same window) leaves the live visit's
  # register alone; one ending mid-seed holds (the reset may have run)
  ```
  → rewritten: A serve whose visit ended (A, B, then A again) leaves the live visit's register alone.
- L1041:
  ```
  # Sized before the list lands (no blank). A cancelled job still runs: size only
  # for the URL's item, in its window, still topmost (windows share control ids).
  ```
  → rewritten: A cancelled job still sizes, but only for its own item and window while topmost (ids are shared).
- L1063:
  ```
  # Not once the cursor has moved on (a new focus, a window left): the properties
  # are the next item's or the next window's by now. Nor under an info dialog,
  # whose backstage reads them.
  ```
  → rewritten: Skip once the cursor has moved on, or under an info dialog: the properties belong to another item.
- L1080:
  ```
  # Self-certify currency when no skin-side cursor writer fired for
  # this invocation, or the register predates this subject (preview
  # swaps fire no writer): a passed guard is the same proof
  # atr_artwork_cursor encodes. If a writer landed mid-run, it wins.
  ```
  → rewritten: With no skin-side cursor write this run, a passed guard proves currency; a writer mid-run wins.
- L1094:
  ```
  # The serve's identity, for the skin's currency and scope readers: served, its
  # own (the bind names the arrival in current), or with no position (read under
  # a modal) the settle's cursor; a plugin's, its current
  ```
  → removed
- L1121:
  ```
  # The playing song has no position: current tells songs apart,
  # so a slide serve (9400) is matched to its song's
  ```
  → rewritten: The playing song has no position, so current tells songs apart for the slide serve (9400).

## PluginHandlers.multiart_family

- L1202:
  ```
  # A path per slot: a reload keeps the list on the slot it was on
  ```
  → rewritten: One path per slot, so a reload keeps the list on the slot it was on.

## PluginHandlers.favourite

- L1226:
  ```
  # served, the blank item: the lists after it go on
  ```
  → removed
- L1246:
  ```
  # the show's studio and rating
  ```
  → removed
- L1248:
  ```
  # no thumb loader on the file
  ```
  → rewritten: A plugin path, so no thumb loader runs on the file.

## PluginHandlers.metadata

- L1271:
  ```
  # Read now: during the TMDb wait the probes can follow a rail to another item
  ```
  → rewritten: Read before the TMDb wait, during which the probes can follow a rail to another item.
- L1277:
  ```
  # name_counts=false: Labels, Instruments and a compilation's artists uncounted
  ```
  → removed
- L1303:
  ```
  # genre_row=N with chip_*: each genre chip's start, for a row that slides
  ```
  → removed
- L1307:
  ```
  # genre_paths: each one's listing in the item's library, for a chip to open
  ```
  → removed
- L1314:
  ```
  # original_language=true: the story band's (wikidata's), from TMDb's entry
  ```
  → removed
- L1323:
  ```
  # TMDb's entry read here, and if it was
  ```
  → removed
- L1325:
  ```
  # tmdb_art: the one request also caches the art-bearing entry (a superset)
  # that the artwork serve's get_extra_multiart reads. Served, a stale entry
  # is fetched aside, and its news serves this list again (decision 2A);
  # masked (tmdb_pending, below), any answer does, so the mask clears (M494)
  ```
  → rewritten: The one request also caches the art-bearing entry that get_extra_multiart reads.
- L1337:
  ```
  # One pick per item and Kodi session, seeded by its own list
  ```
  → rewritten: Seeded per item and Kodi session, so the pick holds until Kodi restarts.
- L1342:
  ```
  # Library plot, title and tagline keep their language. A library
  # trailer outranks TMDb's pick, unless prefer_tmdb_trailer and it is
  # online (the scraper's): a trailer file always plays first.
  ```
  → rewritten: Library plot, title and tagline keep their language, and a trailer file always plays first.
- L1346:
  ```
  # Kodi gives seasons their show's plot
  ```
  → rewritten: Kodi gives seasons their show's plot.
- L1360:
  ```
  # A show's TMDb details (tagline, creators, genres, network) asked aside,
  # missing or stale: the skin can mask their re-serve, as wikidata_pending;
  # a film's too when its original language joins the band
  ```
  → removed
- L1365:
  ```
  # A season's show entry, asked aside when missing or stale: its creators, and
  # with enrich_with_tmdb its season bars' airing renewed (11A, 12A's follow)
  ```
  → removed
- L1373:
  ```
  # its original language: the show's
  ```
  → removed
- L1374:
  ```
  # Kodi keeps no writers for a season: its show's, alone
  ```
  → rewritten: Kodi keeps no writers for a season, so it takes its show's.
- L1376:
  ```
  # its creators or language re-served: masked as a show's (tmdb_pending)
  ```
  → removed
- L1379:
  ```
  # Omega's library keeps no show tagline (Kodi 22 scrapes one): TMDb's, if any
  ```
  → rewritten: Omega's library keeps no show tagline (Kodi 22 scrapes one), so TMDb's is used.
- L1384:
  ```
  # a film's or episode's show's, asked aside: masked
  ```
  → removed
- L1398:
  ```
  # the About tab's band, opt-in
  ```
  → removed
- L1403:
  ```
  # The tagline, else the title, else the label: an artist has no title
  ```
  → rewritten: An artist has no title, hence the label last.
- L1406:
  ```
  # set_suffix=: a film's collection without that last word ("… Collection")
  ```
  → removed
- L1413:
  ```
  # years_present=: an artist's years active, from its dates where Kodi has none
  ```
  → removed
- L1422:
  ```
  # truncate_probe=<dbtype>: that type skips the skin's probe (a season's reads
  # its show's plot); =false: every video type does (a favourite's reads its
  # action text). Music keeps it: an album's or artist's caption is its
  # description. A plot only TMDb has skips it too: the probe is empty, or the
  # last serve's plot, another item's if neither has a dbid and their labels match
  ```
  → rewritten: A probe can read the wrong text (a season's reads its show's plot), so some types skip it.

## PluginHandlers._wikidata

- L1459:
  ```
  # story_width=: the story band's chips, fitted in the skin's chip font
  ```
  → removed
- L1462:
  ```
  # an episode, a season TMDb names creators for: nothing to ask but the band
  ```
  → removed
- L1471:
  ```
  # Wikidata's creators stand in only for a show TMDb names none for
  ```
  → rewritten: Wikidata's creators stand in only for a show TMDb names none for.
- L1480:
  ```
  # instruments: a person's or character's, where Kodi has none of its own
  ```
  → removed
- L1484:
  ```
  # place_chips=N: the characters an artist's date chip (a person's born,
  # else formed; another's formed, else born) and its place's chip share
  ```
  → removed
- L1493:
  ```
  # The Biography tab's: a group's members, a person's memberships
  ```
  → removed
- L1498:
  ```
  # the skin can mask the re-serve
  ```
  → removed

## PluginHandlers._story

- L1527:
  ```
  # a show has no collection
  ```
  → removed

## PluginHandlers._about

- L1586:
  ```
  # Compared as stored (ISO): Kodi localises only a full date, so a year
  # ("1984") is the same as a full release date of that year
  ```
  → rewritten: Compared as stored (ISO), since Kodi localises only a full date.
- L1601:
  ```
  # a song's: none
  ```
  → removed

## PluginHandlers._band_info

- L1622:
  ```
  # an influence's MusicBrainz id, as kept (wikidata_details._artist)
  ```
  → removed
- L1628:
  ```
  # a film's collection: its own set, so in the library while it has an id
  ```
  → removed

## PluginHandlers._wikidata_key

- L1723:
  ```
  # its show's: it has no Wikidata entry
  ```
  → rewritten: Seasons and episodes have no Wikidata entry of their own.

## PluginHandlers._show

- L1756:
  ```
  # a favourite's season (a helper item) has only Property(tvshowid)
  ```
  → rewritten: A favourite's season (a helper item) has only Property(tvshowid).
- L1761:
  ```
  # no library show to ask for
  ```
  → removed

## PluginHandlers.progressbar

- L1798:
  ```
  # With rewatches on, a show's or season's episodes are read before the bar
  # moves, as a set's movies and an album's songs are: a rewatch's pass is its
  # value (15A)
  ```
  → rewritten: With rewatches on, episodes are read before the bar moves: a rewatch pass is its value.
- L1805:
  ```
  # Seconds, so the item's EndTimeResume works; PercentPlayed (position / total)
  # is unchanged
  ```
  → rewritten: In seconds, so the item's EndTimeResume works.
- L1809:
  ```
  # A film's or episode's own play count (an album's is its songs' average)
  ```
  → removed
- L1828:
  ```
  # a picture's labels ride its bar, so a label never leads the fill
  ```
  → rewritten: A picture's labels ride its bar, so a label never leads the fill.
- L1833:
  ```
  # Kodi's "1920 x 1520", or none
  ```
  → removed
- L1835:
  ```
  # picture_edges: its edges apart, for a skin's own sign between them
  ```
  → removed
- L1840:
  ```
  # picture_aspect: its width over its height in thousandths as Kodi draws
  # it: EXIF 5-8, the quarter turns ("Left …" / "Right …"), swap its edges;
  # with its file, so a skin can tell the shape is this picture's
  ```
  → rewritten: EXIF orientations 5-8 are quarter turns, which swap the picture's edges.
- L1852:
  ```
  # picture_name_chars=N: its file's name cut with "…" to the characters of
  # N its edges and size leave (a monospace line's)
  ```
  → removed
- L1863:
  ```
  # The context menu's Stop rewatch (addon.xml) shows for this item alone: every
  # current bar serve writes or clears them, as album_resume's
  ```
  → rewritten: The context menu's Stop rewatch shows for this item alone, so every bar serve sets or clears it.
- L1876:
  ```
  # The bar is placed first, but it appears only when the item returns, so any
  # item adds at most one library call to that. A superseded serve makes none.
  ```
  → rewritten: The bar shows only when the item returns, so it adds at most one library call.
- L1886:
  ```
  # An album's resume point; album, for the service's re-serve on song
  # updates (service/monitor.py) and the context menu's Mark and Resume
  # items (addon.xml)
  ```
  → rewritten: Read by the service's re-serve on song updates and the context menu's Mark and Resume.
- L1897:
  ```
  # Last: it compares the row the item now carries
  ```
  → rewritten: Last: it compares the row the item now carries.

## PluginHandlers._row_flip

- L1915:
  ```
  # nothing to know it again by (a file, an add-on's)
  ```
  → removed

## PluginHandlers._show_item

- L1946:
  ```
  # No library id (a plugin's item): tvshowid 0 would ask for every show. A
  # favourite's season (a helper item) has a DBID but no TvShowDBID, only
  # Property(tvshowid); another add-on's may hold some other id.
  ```
  → rewritten: With no library id, tvshowid 0 would ask for every show.
- L1961:
  ```
  # A show's Season is its season count; "* All seasons" has none
  ```
  → rewritten: A show's Season label is its season count; "* All seasons" has none.

## PluginHandlers._read_ahead

- L1981:
  ```
  # off, a plugin's item, or the Specials season: none
  ```
  → removed
- L1985:
  ```
  # A show last played (a date) before rewatch_days holds no pass. A season has
  # none, and a date region_date can't read is "": both are read
  ```
  → removed

## PluginHandlers._rewatch

- L2045:
  ```
  # The run's last play, or its part-played last's: the run holds every later one
  ```
  → removed

## PluginHandlers._show_context

- L2071:
  ```
  # 6B, 13A
  ```
  → removed
- L2072:
  ```
  # the skin's mask: TMDb's answer is coming, and the bar with it
  ```
  → removed
- L2076:
  ```
  # 15A: its pass's next and runtime, over a special next (16A)
  ```
  → removed
- L2078:
  ```
  # Started or not: an unwatched show's or season's next is its first episode
  ```
  → removed

## PluginHandlers._next

- L2107:
  ```
  # JSON-RPC's runtime: seconds, 0 when the library has none. To the nearest
  # minute: a runtime, not time left
  ```
  → rewritten: JSON-RPC's runtime is in seconds (0 when unknown); rounded, as a runtime, not time left.

## PluginHandlers._new_kind

- L2125:
  ```
  # its date added is its earliest episode's
  ```
  → removed
- L2129:
  ```
  # By air date, started or not: a back catalogue, or a binge, isn't new; a
  # future date (a pre-release file) is
  ```
  → rewritten: By air date: a back catalogue or a binge isn't new, a pre-release file is.

## PluginHandlers._unwatched_new

- L2147:
  ```
  # No library id (a plugin's item): nothing to look up
  ```
  → removed
- L2154:
  ```
  # An episode by air date: a show added late, or a binge, isn't new. Empty (not
  # aired, or unknown) sorts first; a future date (a pre-release file) is new
  ```
  → rewritten: Episodes go by air date, so a late-added show or a binge isn't new.
- L2160:
  ```
  # None: error
  ```
  → removed

## PluginHandlers._show_tmdb

- L2190:
  ```
  # No art: the art entry while fresh, else a fresh art-less one, else stale art
  # first (renewed by the metadata serve with TMDb multiart on; off, an older art
  # entry can win until the art-less one is renewed on the next focus)
  ```
  → removed

## PluginHandlers._next_air

- L2211:
  ```
  # An entry cached before the numbers were kept (7-day TTL) has the date alone,
  # which no season can claim
  ```
  → rewritten: An entry cached before the numbers were kept (7-day TTL) has the date alone.
- L2220:
  ```
  # 5A: AIRS TODAY
  ```
  → removed

## PluginHandlers._show_news

- L2237:
  ```
  # Only aired within new_days, as new counts (an ended show's last is old
  # news), and past the library's newest: an episode missing mid-run, or
  # numbered another way (TVDB's order), is no news. Specials left out, as
  # next_episode does. An entry cached before these were kept (7-day TTL) has
  # none; a plugin's item has no episodes to compare
  ```
  → rewritten: Only aired within new_days and past the library's newest counts as news.
- L2248:
  ```
  # The library's newest: read ahead, or one call for it alone
  ```
  → removed
- L2253:
  ```
  # 2A, 5A: AIRED 25 Nov or AIRED TODAY
  ```
  → removed

## PluginHandlers._newest

- L2267:
  ```
  # "episode" sorts by season, then episode
  ```
  → rewritten: Sorting by "episode" orders by season, then episode.

## PluginHandlers._air_day

- L2293:
  ```
  # Joined outside strftime, which on Windows encodes its format by locale codec
  ```
  → rewritten: Joined outside strftime, which on Windows encodes its format with the locale codec.

## PluginHandlers.clean_name

- L2306:
  ```
  # Kodi passes the plugin URL's values raw: decoding once more would split a
  # web name at its own encoded '?' or '#', so the path is read undecoded
  ```
  → rewritten: Kodi passes the values raw; decoding again would split a name at its encoded "?" or "#".

## PluginHandlers.art_details

- L2333:
  ```
  # Raw, as clean_name's: a decode would split a name at its own encoded "?"
  ```
  → rewritten: Raw, as in clean_name: decoding again would split a name at its encoded "?".
- L2337:
  ```
  # a listing's serve: none leaves its state as it is
  ```
  → removed
- L2341:
  ```
  # a folder: its state, for the context menu
  ```
  → removed
- L2345:
  ```
  # the network never holds a serve
  ```
  → removed
- L2347:
  ```
  # its About tab's band (story_bio), as a Biography tab's
  ```
  → removed

## PluginHandlers.art_artist

- L2422:
  ```
  # a stale page: the skin can mask its re-serve
  ```
  → removed

## PluginHandlers.art_search

- L2437:
  ```
  # Decoded once, as Kodi passes the URL's options encoded; then set_search_query's
  # JSON escapes, so "Rhône" is found as typed. A character past U+FFFF comes as
  # two escapes, a surrogate pair, joined back through UTF-16
  ```
  → rewritten: Undo the URL encoding, then set_search_query's JSON escapes, so "Rhône" is found as typed.
- L2453:
  ```
  # no summary: a rail shows none
  ```
  → removed

## PluginHandlers.art_rail

- L2479:
  ```
  # A work's artist, which the context menu's save items test; a work with no
  # English label is Untitled, as it saves
  ```
  → removed
- L2489:
  ```
  # Kodi's Add to favourites would keep a helper path that opens nothing
  ```
  → rewritten: Kodi's Add to favourites would keep a helper path that opens nothing.

## PluginHandlers.epg_time_left

- L2510:
  ```
  # A guide item's path ends in its start in UTC (pvr://guide/0012/2026-11-16
  # 20:00:00.epg): with the runtime, its end, and no regional time to parse
  ```
  → rewritten: A guide item's path ends in its UTC start, so no regional time needs parsing.
- L2520:
  ```
  # On air follows a timeshifted channel's playback, which can run past the end
  ```
  → rewritten: A timeshifted channel's playback can run past the programme's end.

## PluginHandlers.text

- L2601:
  ```
  # nothing to draw: the blank item, which a served list binds
  ```
  → removed
- L2606:
  ```
  # keep: holds the control's native ref
  ```
  → rewritten: Keep the window object: it holds the control's native reference.
- L2609:
  ```
  # the window was replaced (a rail opened another item)
  ```
  → rewritten: The window was replaced, as when a rail opens another item.

## PluginHandlers.typewriter

- L2664:
  ```
  # served: the pipeline binds 9020 and goes on
  ```
  → removed
- L2665:
  ```
  # The lease is taken now, so the service's next look finds this line's own
  ```
  → rewritten: Take the lease now, so the service's next look finds this line's own.
- L2668:
  ```
  # a plugin call's directory ends with the line
  ```
  → removed

## PluginHandlers._type

- L2681:
  ```
  # its own thread: nothing above it would log
  ```
  → rewritten: In its own thread nothing above would log the error.

## PluginHandlers.next_up

- L2750:
  ```
  # 1: In-progress shows, ordered by lastplayed desc: the first `limit`, then
  # the rest in one uncapped round only if specials-only shows (no card)
  # left the first page short. Omitting "end" returns all (List.Amount -1),
  # and a start at the end returns every show again, so seen ones are dropped.
  ```
  → rewritten: Without "end" Kodi returns every show, and a start past the end returns them all again.

## PluginHandlers._next_up_cards

- L2798:
  ```
  # 2: Unwatched non-special episodes for the pending shows only,
  # episode-level properties (no art, no streamdetails). Single MySQL
  # round-trip; Python picks the first per pending show below.
  ```
  → removed
- L2814:
  ```
  # 3: First episode per pending show. Bulk result is sorted ascending
  # by episode, so the first hit per tvshowid wins.
  ```
  → rewritten: The bulk result is sorted by episode, so the first hit per show wins.
- L2822:
  ```
  # Assemble in the shows' order, to preserve lastplayed desc.
  # Attach show-level studio/mpaa to each episode.
  ```
  → removed
- L2828:
  ```
  # In-progress show with only unwatched specials; bulk query
  # excludes specials, so nothing to surface for this show.
  ```
  → rewritten: Only unwatched specials remain, which the bulk query leaves out.

## PluginHandlers.seasons

- L2846:
  ```
  # flattened: the show has no season folders
  ```
  → rewritten: -2: the show is flattened, with no season folders.
- L2859:
  ```
  # Specials sort after the rest; All is added below as Kodi does
  ```
  → rewritten: Specials sort last; All is added below as Kodi does.
- L2864:
  ```
  # Kodi's own All item: its setting, and more than one item (AddQueuingFolder);
  # its count also takes linked movies, which GetSeasons leaves out
  ```
  → rewritten: Kodi's own All item rule; its count also takes linked movies, which GetSeasons leaves out.
- L2872:
  ```
  # as Kodi's own season paths, so Back finds the season in its list
  ```
  → rewritten: Kodi's own season paths, so Back finds the season in its list.

## PluginHandlers.daily_mixes

- L2951:
  ```
  # the album artists, read once and only if a card is drawn
  ```
  → removed
- L2959:
  ```
  # A card whose genres a clean removed has none to open: the next one
  # takes its place, drawn only when needed
  ```
  → rewritten: A card whose genres a clean removed has nothing to open, so the next one takes its place.
- L2963:
  ```
  # none until there are plays
  ```
  → removed

## PluginHandlers.random_genre

- L2980:
  ```
  # One read sizes every genre, from the tables Kodi's genre rule reads: video
  # genre links, and the genres of a music item's songs (songgenres)
  ```
  → rewritten: One read sizes every genre, from the same tables Kodi's genre rule reads.
- L2995:
  ```
  # songgenres titles swap commas for hyphens: the rule needs the label
  ```
  → rewritten: The songgenres titles swap commas for hyphens, but the rule needs the label.
- L2996:
  ```
  # An artist's song with no genre comes back as id 0: Kodi left-joins genres
  ```
  → rewritten: Kodi left-joins genres, so an artist's song with no genre comes back as id 0.
- L3010:
  ```
  # fewer genres than slots: wrap round
  ```
  → removed

## PluginHandlers._random_music

- L3036:
  ```
  # "and" needs 1+ rules
  ```
  → rewritten: "and" needs at least one rule

## PluginHandlers.creator_credits

- L3211:
  ```
  # off: skip resolve_tmdb_context's uniqueid lookup
  ```
  → removed
- L3222:
  ```
  # the creators' names
  ```
  → removed
- L3224:
  ```
  # An entry cached before the ids were kept (7-day TTL) has none
  ```
  → rewritten: An entry cached before the ids were kept (7-day TTL) has none.
- L3242:
  ```
  # Kodi's shows keep no writers: their episodes do
  ```
  → rewritten: Kodi keeps no writers on shows, only on their episodes.
- L3255:
  ```
  # no uniqueid filter: by name, then by id
  ```
  → rewritten: JSON-RPC has no uniqueid filter, so match by name, then by id.
- L3270:
  ```
  # votes: strings
  ```
  → rewritten: Vote counts arrive as strings.
- L3271:
  ```
  # each newest (or sort=) first: one list in that order
  ```
  → removed

## PluginHandlers.genre_music

- L3310:
  ```
  # a list value matches any of them
  ```
  → removed
- L3311:
  ```
  # a scraped artist genre may tag no library song
  ```
  → rewritten: A scraped artist genre may tag no library song.

## PluginHandlers.similar_music

- L3352:
  ```
  # gone from the library, or a compilation (its first artist is Various
  # Artists): genres only
  ```
  → rewritten: A compilation's first artist is Various Artists, so only genres are used.
- L3363:
  ```
  # closest first
  ```
  → removed
- L3368:
  ```
  # "is" is a LIKE: a name's "_" or "%" may match another artist too
  ```
  → rewritten: Kodi's "is" is a LIKE, so "_" or "%" in a name can match another artist too.
- L3372:
  ```
  # not features
  ```
  → removed

## PluginHandlers._popularity

- L3442:
  ```
  # Deezer first when on (ListenBrainz may queue); else ListenBrainz before the
  # songs, so an artist it doesn't know costs no song read
  ```
  → rewritten: Deezer first when on (ListenBrainz may queue); else ListenBrainz, so an unknown artist costs no song read.
- L3453:
  ```
  # ListenBrainz first in the ranking, so an MBID match claims its title
  ```
  → rewritten: ListenBrainz ranks first, so an MBID match claims its title.

## PluginHandlers.discography

- L3497:
  ```
  # Top songs' own lists and order, so the two rails agree
  ```
  → rewritten: Top songs' own lists and order, so the two rails agree.

## PluginHandlers.popularity_label

- L3553:
  ```
  # served: from the cache, the network asked aside
  ```
  → removed
- L3563:
  ```
  # Whose word: a skin shows it only on that item, not the last one's
  ```
  → rewritten: Names whose word it is, so a skin shows it only on that item.

## PluginHandlers._word_aside

- L3581:
  ```
  # its own thread: nothing above it would log
  ```
  → rewritten: In its own thread nothing above would log the error.

## PluginHandlers._played_album

- L3613:
  ```
  # not a song it features on outside them
  ```
  → removed

## PluginHandlers._album_word

- L3671:
  ```
  # Over the artist's albums (uncredited 0), as Discography ranks them: it must
  # lead alone, and an artist with one album has no ranking
  ```
  → rewritten: Ranked over the artist's albums as Discography does: it must lead alone.

## PluginHandlers.soundtracks

- L3828:
  ```
  # same-titled films and shows, read for an album only: each album goes to the
  # nearest one, or the one Wikidata links it to or its artist scored
  ```
  → removed
- L3858:
  ```
  # Albums Wikidata links to it, whatever their tags or title say; a season's
  # only if they name it or no season
  ```
  → removed

## PluginHandlers._soundtrack_source

- L3898:
  ```
  # gone from the library
  ```
  → removed
- L3905:
  ```
  # search the lead only; owner compares keys, so separators may differ
  ```
  → rewritten: owner compares keys, so search the lead only; separators may differ.

## PluginHandlers._soundtrack_links

- L3974:
  ```
  # No release group filter: every album's, then the linked ones' details
  ```
  → removed

## PluginHandlers._soundtrack_film

- L3999:
  ```
  # no uniqueid filter: every id, then the one's details
  ```
  → rewritten: JSON-RPC has no uniqueid filter, so read every id, then the match's details.


## R1 (re-cut)

Line numbers are main at ed1207e.

### (module)

- L30:
  ```
  # One flat class body, not subclasses: the registry collects only the class's own
  # namespace, so every area's methods are copied into it.
  ```
  → rewritten: One flat class: the registry collects only the class's own namespace, not its bases.
