# Verification harness

Dev-only (excluded from `git archive` via `.gitattributes`). Python 3.11.4+, stdlib only. Run from the helper root.

```sh
# Build outside Kodi: 16x9/*.xml, runtime_state.json, resolver_cache.json → OUT (never into the skin)
python tests/build_offline.py ../skin.copacetic2 /tmp/c2-build [--state runtime_state.json] [--pieces FILE] [-v]

# Before a patch: skin HEAD vs working tree (exit 1 = outputs differ, 2 = harness/build failed)
python tests/snapshot_diff.py ../skin.copacetic2 [--base REF] [--head REF] [--helper-base REF] [--state FILE]

# The builder with no rows: each runtime_state mapping emptied in turn, then all
# (from a fresh build's state, or --state); exit 2 at the first build that fails
python tests/emptied_offline.py ../skin.copacetic2 [--state runtime_state.json]

# Lint what a C2 skin's windows load, plus a fresh build (exit 1 on errors)
python tests/skin_lint.py ../skin.copacetic2 [--window MyPics.xml ...] [--all] [--generated /tmp/c2-build] [--exclude 'GLOB' ...] [--count] [--reach reach.json]

# The comment bar: every helper module has a docstring and no comment passes 88 columns
# (exit 1); a comment block over two lines is a warning. skin_lint's long-comment does
# the same for 16x9: a comment over two lines or 150 characters (window names exempt),
# and for a builder template's note over 300 characters
python tests/comment_lint.py

# Every-setting reachability: a build per config option value, every window expanded in
# each; the skin's includes, variables and expressions no build reaches (about an hour)
python tests/skin_reach.py ../skin.copacetic2 [--json reach.json] [--list]

# Artwork prepare + compose on synthetic posters: label rects, element step, colour, band alpha and ratio, palette PNG transparency, measure version, RGB PNG tRNS resize, a blur per darken frame and edge trim, a web source fetched through Kodi's texture cache (aside when served, a failure news too), timings (needs Pillow; reads the skin's fonts)
python tests/artwork_check.py ../skin.copacetic2

# Web API layer (http, api_cache, ListenBrainz, Deezer, TheIntroDB, LRCLIB, the top_songs/discography blend, music info's popularity words, TMDB (a show's entry stale past its airing, once a day, a fetch that dies not counted as the day's ask), creator_credits and similar_titles (its age ratings too), metadata's tagline_quotes) against recorded answers, no network; and info=progressbar's context values with JSON-RPC stubbed: a show's or season's next episode, a special next, new_kind, the airing and aired rows, a rewatch's pass and its end after rewatch_days
python tests/api_offline.py

# The artwork serve (plugin/areas/artwork.py artwork()) with Kodi's reads stubbed: the logo
# read from clearlogo_source (headers kept; the URL's under a menu, none if cut), with
# and without a favourite's multiart_target; the icon from icon_source, a cut band
# label the item's own; a background read whole by a variable's name (a Plex URL's
# &X-Plex-Token= kept), standing only where it extends the URL's raw value, under a
# menu only with a value, a family outranking it, a served row's by its probe label
# (no URL copy); multiart_first read from the serve's
# own item, not multiart_target's; url_decode_path leaves a bare URL as
# Kodi keys it; a held serve names its position (the
# jumpbar's re-serve) only for a move that stamped no visit, by the guard's own read;
# served, a settle's cursor and visit the request's, a move's visit the live one, no
# cursor stamp and no held item, every serve naming its identity, no art a blank, a
# menu opening during its art reads a stop; art_details' picture the background read;
# the TV guide's time left (epg_time_left) from the programme's start and runtime,
# across midnight too, only while the URL's channel is on air and before its end;
# art_jobs measuring a logo only where a darken names it or a palette reads it; a
# served call handing its re-serve to the image work, a plain one none
python tests/artwork_serve_offline.py

# The palette and its darken (art/compose.py, ImageEditor._compose) on synthetic
# measurements: the logo's own secondary; with palette_ratio palette_darken as the
# accent's floor (the logo's when it has colour, else the art's), the darken unchanged
python tests/palette_offline.py

# waveform_background with a skin's shader (script/actions.py): Shadertoy's settings and
# the user's visualiser kept on, given back off
python tests/waveform_offline.py

# Soundtrack title matching (library/soundtracks.py) against real album titles
python tests/soundtracks_offline.py

# Mixes and the endless queue (shared/mix.py, service/player.py) with the library
# faked: a random draw out of Kodi's song id order; a mix from seed songs leaving out
# what it's told, leaning a fair share on its artists' own albums, familiar seeds
# first, kept to a genre or year; daily mixes a genre bucket a card, by songs played,
# kept until midnight, redrawn when similar artists answer otherwise; the cards in
# play order; a card's click plays its bucket, a genre node's mix its genre alone;
# a card's Save keeps its songs as a playlist, never over another;
# a song's mix plays from cached similar artists and looks them up online after;
# a recent mix seeded by dated plays only, with a toast when there are none;
# the queue growing below ten songs left, kept to a mix's genres, the same queue
python tests/mix_offline.py

# What to watch (shared/watch.py) with the library faked: mixes and tonight's shortlist
# with their reasons, children's films kept apart, an age limit, the day turning at
# 04:00, small or fully watched libraries, a card's path through the real parser, and rows
# without what went since the draw
python tests/watch_offline.py

# Speed dial's one-track singles (shared/speed_dial.py) with the library faked: an
# album of one song kept as its song on pin, play, move and unpin (one call, two songs
# at most); an A/B single stays an album; an older file merged and saved on read; an
# album pinned before it dropped to one song still unpinned and moved, a recent one
# giving way to its song; the music database down (no file marked merged, even by a
# change); the album's pinned key published beside its lone song
python tests/speed_dial_offline.py

# Genre buckets (shared/genres.py): any case, a whole ListItem.Genre of several genres
# (the first row found), exceptions before the keywords they'd fall to, MusicBrainz
# subgenres by their parent's bucket, unknown genres; every MusicBrainz genre as the
# last snapshot left it (fixtures/genre_buckets.json); the music_genres mapping
python tests/genre_offline.py

# By hand, when MusicBrainz adds genres or EXCEPTIONS/KEYWORDS change (network, an hour
# or more at MusicBrainz's request a second): rewrites SUBGENRES and the fixture; with
# --cache the pages are kept, so a rules change reruns in a second without the network
python tests/genre_snapshot.py [--cache /tmp/mb-genres]

# Gallery tiles' share-out (art/multiart.py): an image shows in one tile only,
# unless a tile has no other image free; a joined family; the first frame
# (multiart_first) leading a family and dropped from later in it; seed_multiart's
# blind seed under a dialog and its seed keys; a slide's open test (slide_opens), its
# temp copy dropped; multiart_family's items, opened on the register's image and
# wrapping round
python tests/multiart_offline.py

# Service build boundary (service/monitor.py): a build that raises is logged, the
# player monitor, slideshow and helper_active still start, a pass of the loop that
# raises is logged once and the next runs, helper_speed_dial follows
# the skin naming info=speed_dial, a failure after a seed (builders/runtime.py)
# is retried next start, each skin keeps its own runtime state (a dev reset clears
# one skin), an
# output another profile wrote is rebuilt, as is a template edited without a version
# bump, or once a choice saved but never built, and a deleted output is built alone; a
# start shows a slide before its build, unless asleep, and a slide that raises is logged and the start goes on; a start
# whose check builds (dev mode too) raises helper_reloading=rebuild before that slide,
# moves it on to reload with the ReloadSkin (no frame wait) and clears it if no reload
# follows, and leaves it alone with nothing to build, on a skin update, over a film or
# over another's dots; a script
# rebuild (script/actions.py) sets helper_reloading and clears it on failure
# (action=rebuild reusing no template group, one at a time, dialogs closed first, a reset
# asked about and undone), and the editor close and delete_orphans
# reload only when the build wrote a file (or for a host open once the session has
# closed), else clear it; an editor that fails to open leaves no editor named; the
# service's reload waits while a settings editor's session runs, ten minutes at most,
# and raises the dots (again, with a frame, before a covered reload) unless an
# editor's rebuild holds them; a skin switch, update or reload drops the loaded
# fonts; a library video update (not a scan's, nor a file's) serves the bar and
# details again, metadata first, as does a scan's or clean's end,
# and drops the item's kept TMDb id; a closed song's play count bumps played_version;
# a trailer's path reaches PlayMedia escaped, as a skin string's does, and
# play_trailer and trailer_fullscreen read trailer_info and item_info whole, the label
# first, falling back to trailer and item when they read empty (then a drop unstamps,
# and with item_info an empty item is dropped); from System.OnSleep to OnWake
# (helper_asleep set, and taken up by a service that starts with it set) and with the
# display off only the slideshow rests; the daily prune (API rows, Commons pictures)
# runs once a day, again in an hour when the API cache is locked; a start publishes
# the kept count
# of Clears (cache_version), unset at 0
python tests/service_offline.py

# ensure_addon's notification (script/actions.py): none once on; couldn't be switched
# on, wasn't installed (Kodi asked), or no repository offers it (Kodi asked nothing)
python tests/ensure_addon_offline.py

# The background slideshow's rests (art/slideshow.py): a due slide waits under each
# full-screen window and the skin's hold; new darken params redarken the shown slide
# under the visualisation only; a new source with nothing in it clears the slide
python tests/slideshow_offline.py

# The other profiles (shared/profiles.py) with Kodi stubbed: published in Kodi's order
# without the current one; a profile gone since the last publish is cleared
# too; kept outputs are put back whole or not at all, and built ahead only where stale
python tests/profiles_offline.py

# Served focus calls (service/serve.py): a ring's kind, region, known lists and mark;
# a probe's params handled and bound with the request's current, none one blank item,
# an empty probe nothing, wait read again; under a dialog the request waits, and a
# newer ring, a window change or a moved cursor drops it (a probe read a new dialog
# answered is read again); a list covered mid-run, or whose handler stopped, owed
# again once; a list bound for the arrival from the same probe text not served again;
# the net's bare serve (the window on top's last request, let be while one waits or runs,
# and for a list its handler stopped on with that text, the line after one whose art
# Kodi still fetches aside not typed, one owed a late answer served); a move with no
# lists the window's last request;
# again() one list of it, the whole arrival mid-serve, only for the arrival that
# asked (TMDb's late answer), rung once even if its handler stops; a move's item
# read before its handler; clean_name's
# query, not argv; a favourite with no library item a blank; the guard's superseded
# test first; a bind's paths and new Window; Font.xml read once per version, clamps
# keyed by the font's file and size; SQLite's connection per thread, schema once;
# cache_only per thread; a settle hands on its cursor, a move none; served artwork's
# TMDb extras fetched aside with no miss marker; a thumb's digest kept by its file's
# mtime and size; a serve's opened images closed however it ends; the start's load
# rings (a dialog's still open, its window's kept for the net); a net serve whose
# probe moved meanwhile quiets nothing; a slide bound by slide_check=open
python tests/serve_offline.py

# The GUI-lock meter (shared/guimeter.py): metered calls, per-thread counts, take() resets,
# slow calls named
python tests/guimeter_offline.py

# Settings editor edges (builders/runtime.py, windows/dynamiceditor.py, controls.py) with
# Kodi stubbed: a new or re-preset parent gets a seed_with_parent mapping's default
# children once (a group widget's tabs); a removed parent's children's children go too;
# a new rail page is flagged for the rail's Right only once its rows are up; a mouse
# click acts as Select, and a click on a sliderex's slider keeps its value; an editor's
# restores wait for its own dialog to leave the top, and a hosted exit for no modal
# dialog to be left; an editor whose host has closed isn't opened (script/actions.py)
python tests/editor_offline.py

# set_runtime_field (script/actions.py, builders/runtime.py) with Kodi stubbed: an empty
# value turns a true/false field over, a given one is stored as it is, only the item's
# first row changes; the skin mirror is posted and waited for, up to a second; a saved
# state is written over in place
python tests/runtime_field_offline.py

# set_kodi_setting (script/actions.py) with JSON-RPC stubbed: the value sent as the type
# the setting holds now, then a skin builtin that has Kodi save it
python tests/kodi_setting_offline.py

# JSON files (shared/json.py write_json): a missing folder (the helper's add-on data on a
# new profile) made, only the file left in it, and one already there replaced
python tests/json_offline.py

# Own rows (builders/runtime.py, windows/dynamiceditor.py, script/actions.py) with Kodi
# stubbed: a place's row starts from its item's settings and follows the item's rows, its
# skin string comes and goes with it, Reset keeps it, Remove takes one or all, and one
# left as it opened is dropped without a rebuild
python tests/overrides_offline.py

# Preset configs (builders/runtime.py, windows/controls.py) with Kodi stubbed: unset
# fields follow the level, an unlike value is an override and a like one removes it,
# writing the level removes every override, the level's control shows custom_label
# meanwhile; an editor's controls and item kwargs, and its Reset under them
# (windows/dynamiceditor.py)
python tests/presets_offline.py

# Add-ons that clash (service/clashes.py) with Kodi's reads stubbed: asked once Home
# settles; Switch off, Keep both, and Not now, Back or a close asking again; Up Next's
# Use instead turning Play next off and recording nothing; answers
# applied at each entry without asking, one switched back on elsewhere kept but one an
# update switched back on switched off again; a feature turned off, a skin left or a
# reset gives the add-on back, at once while a check waits; questions stop when the
# skin is left; two checks at once ask once and only the service writes; a switch Kodi
# refuses isn't recorded; the service queues the check on entering a skin and gives
# add-ons back in any other
python tests/clashes_offline.py

# The wizard (script/wizard.py, its actions) with Kodi stubbed: steps in order, a false
# condition skipping one, each answer's entries and Back's, end, an OK step, labels and
# focus, an entry's condition, wait's polls, a reload waited out before a step (a real
# No after it counts), a settings window's rebuild counted; a tag's intro and steps
# alone; the rebuild after a change unless an editor is open; clash_answer; input_setting
python tests/wizard_offline.py

# when_settled (script/actions.py, shared/settle.py, the clash check's wait) with Kodi
# stubbed: builtins run in order after four quiet polls; a build, reload, clash check,
# inactive helper or dialog restarts the count; a later call takes over; leaving the
# skin or Kodi exiting runs nothing; the guard is cleared
python tests/settle_offline.py

# Skip segments (service/segments.py): chapter starts from Player.Chapters, TheIntroDB's
# times snapped to chapter marks (another cut only on marks), the tick pattern, named
# chapters taking over on entry, and what is published as the playhead moves;
# TheIntroDB asked on a thread, its answer landing on a later tick
python tests/segments_offline.py

# The live channel list's guide (library/pvr.py, info=broadcasts) with JSON-RPC
# stubbed: programmes from the one on air, start and end as local clock times
# (Europe/London, GMT and BST), time left to the end by the clock (empty once ended),
# Kodi's label and no image when parental locked, no favourite in the menu, the state
# icon's order, and the handler's calls (none without a channel, no logo call without
# rows); the smart select on a later programme (script/actions.py pvr_smart_select):
# Kodi's strings per case, record or reminder by the client, Switch's builtins or
# Player.Open once the list moved on, on air switching unasked, Back, delete (only
# this or the rule) for an existing timer, the failed-delete dialog, the stamp after
# Kodi's timers catch up, busy cleared on every way out; the channel manager's Back
# (script/actions.py pvr_manager_back): Kodi's own question, Yes OK 4, No Cancel 6,
# Back refocusing what it left, nothing once the manager isn't topmost, busy cleared on
# every way out
python tests/pvr_offline.py

# Lyrics (shared/lrc.py, service/lyrics.py): the LRC parser; the sources in order (a
# .lrc beside the song in any encoding, its tags, LRCLIB off the service thread) and
# the next song's prefetch, one request per song; what is published, lines before
# their state; the follow and browse lists each window names put on the line by their
# own selected item, a queued move never added to; the poller hook; a library song's
# (shared/tags.py's ID3v2 and FLAC reads, art unread; LRCLIB asked in a plugin call,
# aside and pending in a served one); the info=lyrics plugin path (an item per line)
# and the lyrics_seek action
python tests/lyrics_offline.py

# The add-on's own directory (plugin/listing.py): the root's Videos and Music folders
# (one group when opened in Videos or Music),
# each group's plain folders on the Home rails' paths (live params read only when a
# group lists, none at the root), and every handler offered or excluded on purpose; a
# handler that raises (plugin/main.py) is logged and closes an empty, uncached list
python tests/listing_offline.py

# The stretch of a long music queue (shared/music_queue.py, info=queue, queue_select,
# playlist_goto): where it starts, stays and moves, the queue's ends and a queue cut
# short; the playing song selected once listed; only the stretch's items read, a song
# queued twice placed by its own turn
python tests/music_queue_offline.py

# Clean names (shared/utilities.py clean_name) against a port of Kodi's CleanString:
# a film's title and year; an episode's show, 1x07 and title in the scene, Sonarr,
# underscore and title-less forms
python tests/clean_name_offline.py

# A folder's trail (plugin/areas/labels.py folder_trail): the innermost source, then the
# folders between; none at a source's top; multipath, user details, Windows paths; a
# folder outside every source by its parent's name; none for UPnP or plugin paths, in a
# source or not; names decoded as Kodi's labels; the raw path echoed
python tests/folder_trail_offline.py

# A song title's version (shared/utilities.py song_version): a last (…), […] or " - …"
# naming one splits off; a leading bracket or one naming none stays
python tests/song_version_offline.py

# The info screen's chips on info=metadata (shared/metadata.py DataHandler): genre_chips
# two genres while they fit, else one, with the rest's count (an episode's its show's;
# mood_chips an artist's moods alike); chip_shifts and fit_chips, a chip row's starts
# and the chips it holds;
# album_format an album's most common codec, lossless by sample rate, lossy by bitrate;
# most_played an album's or artist's most played song (two plays or more and no tie;
# a compilation's names its artist); one_track_album a song alone on its album;
# artist_links an album's or song's artists and album by library id, never Various Artists
python tests/infoscreen_chips_offline.py

# A picture's bar on info=progressbar (shared/progress.py ProgressBarManager.calculate,
# resolution_span): its long edge against the span, capped at 100, a portrait's height;
# no resolution no bar; without the param, the usual rules and no read; the served
# item's picture_resolution and picture_size, the size alone without a resolution;
# update's setters only where the geometry differs (a repeat serve sets nothing)
python tests/picture_bar_offline.py

# Art details (shared/art_details.py, apis/wikidata.py, info=art_details, the
# art_details_folder and _refresh actions): the file name's parse; the 25 Nov filename
# test's 16 files matched or left empty (similarity, a label's words in the title, the
# year, ties to sitelinks, the threshold, Untitled alone matching no work), and the
# review's short labels in long titles left empty; a given Q-id the match by id when a
# creator is the file's artist (a namesake, a sculptor, two creators, an anonymous one,
# a label in another language, a merged id, a refresh), else as one of the searched
# painter's works or ignored; a match's fields (unknown and unlabelled values, a bare
# canvas, no title Untitled, as one kept titled by its own Q-id, merged since or not;
# its type kept as Q-ids, its kind the first in wikidata.TYPES' order, none untyped);
# the verdict kept by path and mtime, a miss kept, none kept unanswered, a 429 holding
# the queue, a refresh's exact delete; nothing sent with the setting off or the folder
# unmarked; plugin calls cache-only; pictures only; marked folders, archives refused,
# their Home properties; chips fitted to a row; the summary cut at a sentence. The
# artist page (info=art_artist, info=art_rail, the art_artist action): its fields,
# kept answers served and stale ones asked aside, the setting tested before each
# request, a page, gallery or painting kept under the unversioned key asked again,
# the first country's demonym, a death year alone, a refresh marking the page stale,
# the rails (a work with no label Untitled), the Back history, quick presses'
# steps all taken, in turn, by the service. The search (info=art_search): kept verdicts
# in marked folders only, ranked title, artist, details (an artist's movement from its
# kept page), file name, never a request
# (Wikidata's and Wikipedia's answers stubbed from tests/fixtures)
python tests/art_details_offline.py

# The local details file (shared/details.py, its use in art details and the
# art_details serve): details.json parsed (version, folder, defaults, files; notes,
# unknown keys and newer versions ignored; null or "" hiding a field; extra's chips),
# a file's entry over the defaults, its name matched with case and Unicode form
# aside; a file that doesn't parse read as none until it changes; read once a visit,
# again only when its time changes, "no file" kept too; the entry over Wikidata, a
# photograph's fields; the kind (the entry's; a photograph's field, a file's own over
# a defaults kind; the match's Wikidata type; a painting for a match, or an id, the
# entry's qid or the name's [Q…], with none; else none); served with the setting off, a
# folder's own entry, the listing's hold; Q-ids: the entry's over the name's, looked
# up in any folder, the mark kept for the name's search, qid null asking nothing, a
# changed id asked again; only Q and digits an id (never sent otherwise), none in
# defaults; a wrong value dropping only its field; a missing file never stat'ed;
# Refresh reading an unchanged time; an entry served pending while its look-up runs,
# its end always served, an unanswered one not asked again that visit; the artwork
# serve's art_details, the same properties for its background picture, never pending
# from a plain plugin call; Make details file (art_details_file): a starter listing
# the folder's own pictures (hidden and non-UTF-8 names left out), the kept matches'
# artist in defaults when they name one and no unmatched picture's name gives
# another (one with an id giving the artist whole), else in each match's entry,
# nothing asked, never written over a file; the
# serve's art_details_no_file and the context item that tests it with the wikidata
# setting
python tests/details_offline.py

# Saving an artwork (the art_save action, shared/art_details.py's saving,
# http.get_bytes): the file name made safe and read back by parse, its Q-id included,
# a work with no title Untitled (two told apart by their Q-ids), a long artist cut so
# the name fits with Untitled whole; Save to Pictures into the artist's folder (the
# folder asked once, made only when it isn't there), Save to… into a folder and name
# picked;
# a file already there not fetched, nor the work under another title by its Q-id; a
# PNG converted to JPEG; a failure toasted and logged, no file left; the file's
# verdict kept at once by path and mtime, read under a marked folder; the context
# items on works only (Wikidata as art_details_offline stubs it, Commons and Kodi's
# dialogs stubbed)
python tests/art_save_offline.py

# Wikidata details (apis/wikidata.py having/items/labels, shared/wikidata_details.py,
# metadata's wikidata=true and compilation_artists=true, the soundtracks listing): items
# by TMDb, IMDb and MusicBrainz ids with no query; labels English, then multilingual,
# then any; Based on from written works only, worded by the item's title; Set in,
# Filmed in, TMDb's original language (a film's entry read aside), Music by, an
# artist's labels (+N) and place, an album's producers, awards by family (a film's,
# an artist's, an album's), an album's or song's About band from the library
# (story_bio); nothing kept
# unanswered; a busy queue and a 429 waited out, then asked again; served details
# kept, missing ones asked aside; Refresh cached data on a film and an artist (their
# details and answers stale, another item's fresh, no library write); a compilation's
# track artists from the library; soundtracks by id link both ways, the composer tie-break,
# a season's own, a composer's other albums after them, and the title alone with the
# setting off or Wikidata down
# (wbgetentities items from tests/fixtures/wikidata_details.json)
python tests/wikidata_details_offline.py

# The story band's links (shared/story_links.py, metadata's story_paths, story_titles):
# titles asked in batches by TMDb id, then IMDb; places by those that hold them, awards
# by family; a path only for a value another title shares; a library change asking only
# what's new, an unanswered batch asked again; the listing matched by library id;
# artists' awards by MusicBrainz id, shared among artists alone; an artist's films and
# shows by that id, after its music videos (artist_credits with screen=true)
python tests/story_links_offline.py

# Text images (art/text.py, shared/text.py gui_scale): the scale from the GUI
# height; a 1x image drawn 2x and shrunk, a 2x one drawn 1:1, both giving the same
# height in skin pixels, cached apart (needs Pillow and the skin's fonts)
python tests/text_offline.py [../skin.copacetic2]

# The helper's image files. Clear add-on cache (shared/utilities.py clear_cache) under
# Kodi's folder rules (exists and rmdir see a folder only with a trailing separator):
# the image, Commons and temp folders emptied and kept, with the Commons refusals, the
# old addon_data image folders deleted, the service told to serve its lists again; a
# damaged lookup database (shared/sqlite.py) deleted and made again, by a Clear too; a
# file that goes or can't go meanwhile skipped and the rest still deleted; each Clear
# raises the kept count of Clears (cache_version) once the images are gone, before the
# rows go, and publishes it; a blur, crop or text mask made after one gets a new path
# and key, none before any; a row named at a lower count is dropped (its file left to
# its serve), never evicting a newer one; an empty or garbled count reads 0; a count or
# lookup database an older helper kept in addon_data (move_lookups) cleared, counted one
# higher and deleted at the first start, a profile sharing moved images deleting only
# its own. Kodi's cache box
# (art/policy.py cache_box): 1280x720, 1920x1080 for 16:9; a logo crop kept within it
python tests/image_files_offline.py

# The on-screen keys' delete (script/actions.py search_backspace) and the edit's
# set_search_query with Kodi's SetProperty run on a fake Home, split as Omega's
# SplitParams splits it: the query from the key log, a key pressed meanwhile, quotes
# and backslashes kept; the edit's text encoded, empty below min_length, read again
# after each write so an older run that writes last ends on the edit; hold's
# property written back to back with the query, only while it equals it and
# hold_while's condition holds; search_speak's text in the query and the log without
# the characters a path can't take, Back leaving both, and a first typed key not
# accepted as speech
python tests/search_keys_offline.py

# Search's best matches (shared/find.py) on stubbed titles: the title itself, then
# starts, later words, anywhere, most voted first, new films ahead with new_days;
# accents, punctuation and an article not needed; the list read once until forget
python tests/search_find_offline.py

# The info dialog's rail reset (script/actions.py rails_reset) on fake rails: a rail
# back on its first item once its items land; the match rail on its dbid item, far
# along or after a re-list, else on its first, also when focused while it fetched or
# before the first poll saw it; a rail focused after that (a re-list included) left
# from then on; no condition naming the dbid
python tests/rails_reset_offline.py

# The end of an info hop (script/actions.py _show_info) with Home's properties faked:
# a declined hop clears info_hop, a declined reopen of the same item too (by the
# info_stamp the onload sets anew); an open a newer hop closed keeps that hop's
# info_hop, two opens in one call (refresh, then full screen) too; with no stamp, judged
# by info_current. info_back hands an item's page (@plot|movie:8) back as info_page
python tests/info_hop_offline.py

# library_open (script/actions.py): its path, read back as Kodi reads it, matches a
# name with &, + or % and the year when known (an album's artists instead);
# onfound, then Dialog.Close, then a waited Container.Update in a showing window,
# else ActivateWindow; focus last; nothing for a gone id or while another run is
# under way
python tests/library_open_offline.py

# A trailer's landing (service/player.py PlayerMonitor._land) with Home's properties
# faked: stopped when nobody waits, parked when stale, paused while a newer request
# starts; full screen only for a true trailer_fullscreen, else zoomed, then played; a
# sleep cancels a pending request, a wake stops the trailer it replays
python tests/trailer_land_offline.py

# A YouTube trailer's background lookup (service/trailer.py look_up) with Home's
# properties and the add-on's files faked: two at most, its manifest plays under the
# trailer's own path and again for an hour; PlayMedia when none is written; nothing for
# an item left behind or over a film that opened meanwhile
python tests/trailer_look_up_offline.py

# A YouTube trailer's measured bars (service/matte.py) on real still frames
# (fixtures/trailer_stills): both play URLs' video ids; a dark shot, a title card and
# an all-black frame outvoted; two of three agreeing, else none; a measure kept per
# video and not fetched again; the zoom's order (the trailer's own shape, the
# measure for this request, the film's file), a no-bars measure only the overscan,
# the ratio chosen once per play (needs Pillow)
python tests/trailer_matte_offline.py

# The skin's trailer zoom ladder (service/trailer.py ladder_steps, zoom=ladder): the
# smallest coarse x fine product at or above the zoom, within 1%, none at 1.0 or less;
# the steps published with a normal view mode and left set by full screen
python tests/trailer_ladder_offline.py

# Builder passes (builders/modules.py): an item's `also` metadata gives a pass more per
# row, so one settings entry feeds a second window's expressions (append, assign, the
# inverted fallback) and variables, in static and dynamic mappings. Skin mirrors
# (builders/runtime.py): a new mirrored field's config default reaches its skin
# setting when the state is checked, fresh or saved without it; a saved value wins.
# Build pieces (builders/build_elements.py): a build after a state change rebuilds
# only that mapping's groups (and any whose filter asked Kodi), writing what a cold
# build writes, and after a build another one's writes overtook, the resolver cache
# reads stale and the next build writes its outputs again. An entry value holding
# braces (a plugin path with JSON) builds as written, through filters
python tests/builder_offline.py

# Games (service/games.py, service/player.py): the emulator from a game add-on's name
# as Kodi reads it; the system from the skin's emulators mapping (one system, several
# by extension, a shared extension, no row, no mapping); a game's start publishing
# both, its stop clearing them; a library video's start (rails' paths and a set's
# name, no parent ids; Play next given the show id it looked up); the autosave blur
# (needs Pillow): the newest save picture, a file per picture, the last one dropped,
# none while Kodi writes it, once per opening of the game OSD and cleared when it
# closes; the content browser's Game
# add-ons source, its Games window target (a plugin picked under it too, and under each
# other add-on source its own window), a standalone game played from a menu item and
# not offered to a widget. With a skin that has the mapping, its shape and one
# emulator of each kind
python tests/games_offline.py [../skin.copacetic2]

# The GUI's scale (service/gui_scale.py): skin zoom, calibration of the screen's own
# mode and not of others, a limited GUI size, Apple, no file yet and one half written
python tests/gui_scale_offline.py

# The content browser's folders (windows/browse.py): menu mode's Media sources (Videos,
# Music, Pictures; a source's folder opening in that media's window; ".." back to the
# media), a widget's Pictures opt-in, Video and Music playlists (a skin folder the skin
# lacks never listed, so Kodi logs no error; skin playlists by their media's types,
# unreadable ones left out; hide_playlists' paths left out), and
# Custom path (an action or a typed library path kept; a menu's typeless folder, local,
# Windows or URL, asking for its window),
# and Favourites (read from favourites.xml as Kodi loads it, a bare & and a non-UTF-8
# byte too, each saved with its whole action: add-ons, pictures, plugins, a window by
# id, a script's arguments; only those GetFavourites lists, so a locked one stays hidden,
# alike ones Kodi lists fewer of all hidden, one Kodi can't parse hiding none alike, a
# tab or line break in a name or thumb kept, comments and CDATA left as they are, none
# offered when JSON-RPC fails),
# library/favourites.py's port of Kodi's
# SplitParams and DeParamify (the reviewers' cases, as Omega's compiled code splits them),
# and db_paths (a node that only groups saved as its videodb:// or musicdb:// list; one
# with a rule, order, limit or other gate kept, a missing node too; a profile's own node
# folder read whole before Kodi's, the master's for a profile sharing its library),
# and shortcuts (the skin's own Common rows listed first, labels resolved, a pick saved
# as a command with the skin's icon), and the icon picker's loose and packed pictures
python tests/browse_offline.py
```

- `build_offline` stubs only the `xbmc*` calls the builders make; any other Kodi name imports (every helper module loads under the stubs) but fails loudly once called (`NotImplementedError: xbmc.Monitor is not stubbed`) — add it to `install_stubs`. A test needs no placeholder for a name it only imports. It patches for its own length with `self.enterContext(mock.patch.object(…))`. Any ERROR log line fails the build.
- `snapshot_diff` has no committed goldens: the base ref's build is the golden. Use `--helper-base main` to check a helper change against the same skin. It leaves the resolver cache's `stamp` out of the comparison: the stamp digests each build's temporary template paths and times, so it differs between any two builds.
- `skin_lint` checks, by default, every window file of a C2 skin and everything they reach. A skin is C2 when one of its windows calls a C2 shell include (`tpl_window`, `blk_modal_*`, `img_modal_*`, `blk_hud_*` …, `tpl_editor*` and `blk_settings_panels` for the editors and the settings windows, `blk_osd_*` for `VideoOSD` and `DialogSeekBar`, `blk_musicosd*` for `MusicOSD`, and `blk_game*` for `DialogGameControllers` and `GameOSD`). `--window` adds one, `--all` lints every file, and so does a skin with no such window (C1). A builder window without a `scope` in `mappings_windows.json` (all of C1's) only names its own family. It expands includes the way Omega's `CGUIIncludes` does. Names built from `$PARAM` are checked after expansion only. An include whose `condition` is false whatever its infos after `$PARAM` substitution (e.g. `!$PARAM[item]` in the info dialogs, `$PARAM[progressbar] + !$PARAM[item]` in `tpl_window`), or a bare `$EXP` whose generated body is `false` (e.g. `layout_showcase_include_search`), is skipped, as Kodi evaluates it at load and skips it. With `--all`, a `$VAR`/`$EXP` in a call's param value is reported only if expanding that call keeps it: one that reaches only includes Kodi always skips is never read (the info dialogs' Cast and Screenshots rails are Kodi's own list 50 and pass a `content` that `atr_widget_content`, `provider` false, drops). `unknown-param` pools every include a call site reaches, so a call named by `$PARAM` may pass what any of its targets needs, counting the default its definition gives that param even where no linted window loads it (e.g. `ani_visible` in the panorama, billboard, reel and showcase views), so a param only that default reads is accepted: a possible missed warning, never a false one. A generated call also passes, unflagged, every param that any `extras/templates/includes` call to a matching name fills from its mapping row (a `{…}` in the value; `{…}` and `$PARAM[…]` in the template's `content` match anything, and a `content` that is only `$PARAM[…]` or `{…}`, such as `$PARAM[base]`, matches nothing): a rail passes its row's whole field set to whichever container it picks (`ctn_strip` gets `size`, `grid_top` …) and Kodi ignores params a definition never names. The pairs are pooled across templates by include name and param name, not traced to the template that wrote the call, so a generated call that passes such a param with a literal value (`grid_top="5"` on a `ctn_strip`) goes unflagged too. A generated param no template fills from a row anywhere for that include name, and any hand-written call, is still checked. `duplicate-id` is a warning: Kodi's control lookup prefers the visible one of several same-id controls, and ids from include branches with different `condition`s are skipped. `unreferenced-definition` (warning, window mode only) lists generated variables and expressions that no linted window reaches through its values or include conditions (a skipped include's too: `ResolveIncludes` registers the condition before it skips the call); the `_addonbrowser`/`_pictures` families are skipped until those windows migrate. A member of a per-window or per-scope family (`*_<window>` or `*_<scope>` for each `mappings_windows.json` window and the `scope` it names) is skipped when another member of the same family is reached: the builder writes one for every window or scope whether it mounts the reader or not (`layout_*_include_home`, read only inside `blk_media_views`, which Home never mounts), and a part the builder split off a variable (`label_studio_search__0`) counts as that variable, and Omega builds a variable only on first use (`CGUIIncludes::CreateSkinVariable`). A family no linted window reads at all is still listed. Hand-written definitions are never checked. `media-window-info` (warning; window mode only, apart from `Timers.xml`) flags the label-form container infos with no id, `Container()` or `Container(0)` (`NumItems`, `CurrentItem`, `NumPages`, `CurrentPage`, `NumAllItems`, `NumNonFolderItems`, and `Position`, `Row`, `Column` without `(n)`) wherever a non-media window (Home, search, the dialogs) reaches them, and in the timer elements Kodi reads in `Timers.xml` (not `<description>`, nor a later timer that reuses a name, which Kodi drops; `--all` checks that file this way only): Omega reads them through `GetMediaWindow`, which takes the context window, the topmost modal dialog or the active window only if it is a media window, so they are empty on Home and search and in dialogs over them, and `Integer.*` sees 0 (coding-notes law *Bare `Container.NumItems`/`CurrentItem` read the media window only*). Give the container id, or use a bool form (`Container.HasNext`, `ListItemNoWrap(1).Label`). `empty-container-id` (warning, window mode only) flags `Container()` with empty brackets in what a non-media window reaches, almost always an include call that left out its `id` param (`tpl_art_unfocused` has no default): Omega's `GetActiveContainer` then takes the focused control, not the list. The walk stops flagging below a value that is false whatever its infos (`[false] + a`, `[false] | [false]`; `yes`/`no` are `true`/`false`; `!` binds tightest, then `+`, then `|`), and below a generated media-window family definition (`*_<window>` for each `mappings_windows.json` window with `mode` `media`: today `*_videos`, `*_music`, `*_addonbrowser`, `*_favourites`, `*_pictures`, `*_programs`, `*_playlist`) referenced from generated output, which the `_active` dispatchers gate by window; hand-written definitions with those names stay live. `timer-unresolved` (error) flags what stays literal in `Timers.xml` (Omega loads it straight into `CXBMCTinyXML2` in `CSkinTimerManager::LoadTimers`, never through `CGUIIncludes`): `<include>` and `<constant>` elements, `$EXP[…]` and `$PARAM[…]` anywhere, and `$VAR[…]`/`$ESCVAR[…]` in `<start>`, `<reset>`, `<stop>` and an action's `condition`, which `Register` reads with only `$LOCALIZE` replaced. `$INFO`/`$VAR` in `<onstart>`/`<onstop>` text are fine (resolved when the action runs; an undefined `$VAR` there is `undefined-variable`, in both modes); `<description>` is never read. Route a condition that needs them through a probe control (`Control.IsVisible(id)`). `escaped-expression` (error) flags `$ESCEXP[…]`: Omega replaces only `$EXP[` (`CGUIIncludes::ResolveExpressions`) and knows `$ESCINFO[`/`$ESCVAR[` but no `$ESCEXP[`, so it shows literally. `unexpanded-expression` (error, window mode only) flags a `$EXP[…]` left, once includes are expanded, in an attribute other than `condition` or in the text of an element other than `<visible>`, `<enable>`, `<usealttexture>` and `<selected>` (an `<expression>`'s body is flattened), in a window or a variable or expression it reaches: Omega's `CGUIIncludes::ResolveExpressions` replaces only those, so the literal reaches the parser (an `allowhiddenfocus="$PARAM[visible]"` handed an `$EXP` logs "Misplaced [" and reads false). `undefined-constant` (warning, window mode only) flags an `<animation>` or `<effect>` `time`/`delay` that is no number once `CGUIIncludes::ResolveConstant` has swapped in the `<constant>`s: `QueryFloatAttribute` fails and Kodi keeps the default (`transition_0x` before it was defined). `texture-clear` (error) names every `media` PNG or APNG (any frame) that stores a colour other than white under its fully transparent pixels: Kodi samples textures with `GL_LINEAR`, so that colour bleeds into the visible edge as a dark rim. Fix with `magick f.png -background white -alpha background PNG32:f.png`, then `oxipng -o 4 --strip safe f.png`. `duplicate-string` (error) flags a `msgctxt "#id"` defined twice in a `language/*/strings.po`: Kodi keeps the first and ignores the later one, so its readers show the other text (a rebase once left the music OSD's buttons showing the rating flags' names). `string-range` (error) flags a skin string id outside 31000–31999: Piers' `$LOCALIZE` looks up skin strings only in that range and reads Kodi's own string for any other id. `buried-nested` (warning, both modes) flags a `<nested />` in an include definition below its top elements' direct children, or a top element's second direct one: Omega's `CGUIIncludes::InsertNested` looks only at each top element and its first `nested` child, so the caller's content is dropped there (#330's music pill lost its lines this way, M380). Pass an include name as a param instead (`blk_hud_content`'s `lines`). `--count` prints a line per linted window sizing what `CGUIWindow::Prepare` builds: elements (the skipped includes left in the tree, as `ResolveIncludes` leaves them, counting as skipped every condition that is false once `$EXP` is flattened, whatever its infos (`true + !true`, `false + a`), and each control's `<default type>` tags added, as `SetDefaults` does) and controls, and how many distinct include conditions it records that are not constant once `$EXP` is flattened (any of them changing value reloads the window). The lint takes runtime include conditions as true, so a window with type branches (the info dialogs) counts the union of its branches, conditions included, where Kodi records only those on the branches it loads.
- `skin_lint`'s leftover rules (warnings, window mode only): `unread-param`, a param an include declares that its definition never reads as `$PARAM`; `constant-param`, a param with one literal value at every call that can reach its include (the skin's `16x9` calls and the include templates', a `$PARAM` or `{…}` in a name matching any include, and a value holding one counting as varying): either no call passes it (inline the default) or every call passes the same value; `unreached-default`, a param `default` no way of mounting the include falls back to (Ash, 20 Nov: keep a default only where it is used as one): every call that can reach it passes the param, following the call graph through the skin's and the generated files' calls and the include templates' (a `{…}` or `$PARAM` in a name matching any include, a name that is nothing else matching none; an include name a template passes whole from a row field (`base="{base}"`, which a `$PARAM[base]` call then mounts) reaches every value the field can take in any mapping: its rows' and placeholders' own, and the items of each config its `config_fields` names), a `$PARAM`-named call reaching each value its owner's param can take, and a forwarded `$PARAM[x]` counting as not passed where the caller can lack `x` (no default and a mount without it), as Kodi then drops the param (`ResolveParametersForNode`); make it bare, or delete the line where the include forwards it whole to an inner include, since a bare param passes "" over the inner default; `empty-control`, a `<control>` with no children and no attribute but `type`, apart from the includes in `EMPTY_CONTROLS`, each with its reason (dispatch stubs, `videowindow`s that fill their parent); `window-property`, a window property the skin (its XML, the generated XML, windows expanded, the builder templates) or the helper (its Python and `addon.xml`) writes and nothing reads, or reads and nothing writes. Kodi keys window properties in any case (`CGUIWindow::m_mapProperties`, `icompare`), and the rule matches names only, ignoring which window holds them (a `home` write satisfies a read of the same name on another window); a built part of a name (`$PARAM`, `$INFO`, `{…}`, an f-string's field) matches anything, Python names spelled by a variable count when its function or module assigns the variable a string, and any other Python string can stand for a name passed in a variable; `PROPERTIES` lists names written or read where none of this sees (Kodi's or another add-on's own, a name the skin hands a script action), each with where. `unreached-definition` (warning, with `--reach FILE` from `skin_reach.py --json` on the same skin commit): a skin include, variable or expression no window reaches under any setting; the same file also stops `unreferenced-definition` reporting a generated name another setting's build reads. A finding `ACCEPTED` lists (by rule, file and the start of its message, each with why it stands: exclusive twin ids, a `$PARAM` dispatch's pooled params, a media-window info read only where it can't be empty, a generated family another setting reads) is counted at the end, not shown; `media-window-info` names the expression a hit sits in and every window that reaches it, and its entries hold the whole message, so a new window reaching it shows again. The generated families are those `skin_reach` found read only under another setting, each entry naming the setting, so a plain run lists only what `--reach` would; a member of an accepted family that no setting reads hides too in a plain run; with `--reach` these entries don't apply (the union decides which generated names another setting reads), so such a member shows. A variable counts as read where the skin names it to the helper in a plugin URL (`background_var=NAME`, any `…_var=`: the helper reads `$VAR[NAME]`, `art/opts.py`), and where a `Timers.xml` `<onstart>`/`<onstop>` names it, in `unreferenced-definition`, `unreached-definition` and `skin_reach` alike.
- `skin_reach` starts from a fresh build's runtime state, adds a row for each item of a dynamic mapping that has none (a widget preset, a menu item, a group's tabs, so every item's own config fields vary), then makes one state per config option value that some row keeps after the config's `rules` and that changes a row, setting it on every row that keeps it. Only the fields the settings editor writes vary (a control's `field`, else `mapping_item`, and its browse's `sibling_fields`): a row stores no other, so a derived field (`base`, `vue_art`, `texture_item`, `grid_*`, `marquee_*`, `tab_left`, `playnext_idle` …) always takes the default its `dependent_fields` give, and a value holding a `{…}` is never stored, as only a default is rendered (`content`'s items: a custom row's is a browsed path). Setting those directly built states no user can reach (on skin `b4c1d96`: `vue_art=_poster` on a grid row mounting an undefined `vue_grid_poster`, a raw `$VAR[content_random_genre_{runtime_id}]`). After every single option, a field with `dependent_fields` varies once per value of each field it depends on, if that gives a state no single option did (on skin `5a4b23a` no pair reached a skin name the singles hadn't, but the generated `nowplaying_live_false_widgets_3206` is read only under a widget's `layout=reel` with `transition=zoom`). Options that resolve every row alike, and builds that come out byte-identical, run once. Each build is expanded as `skin_lint` expands a window, for every window, and so are the settings editor's control templates (the helper resolves their `$VAR`s with `infolabel`); a name only an unmigrated window reaches is marked as such, and a name a pair reaches first is one no single option reaches. `--json` saves the union (`c2`, `all`, and the generated names any build `emitted`), which `skin_lint --reach` reads; `--list` prints the variants without building.

## In-Kodi dialog checks

Two scripts that run inside Kodi, not from the shell. Bind one to a key with its path, e.g. `<f8>RunScript(special://home/addons/script.copacetic.helper/tests/dialogs_test.py)</f8>`. Each title names what to check.

- `dialogs_test.py`: a Select menu of every dialog, window and notification Python can open: Select detailed and multi-select, context menu, FileBrowser (folder, image thumbs, several files), keyboard, numeric, text viewer, colour picker, video info for a non-library item, this add-on's settings, the shutdown menu, notifications, background progress, the busy spinner and the volume bar. Back closes it. *Setup page · first run* (Copacetic 2) forgets the skin string `setup_revision` and reloads the skin, so Home's own onload runs the first-run trigger; it ends the menu, as the page waits until nothing is over Home, so run it from Home.
- `confirm_test.py`: every DialogConfirm variant in turn: stock yes/no, the Settings custom button, known and unknown labels, long text, progress, and a yes/no over a progress dialog. Also a `dialogs_test.py` entry.

Not reachable from Python: MediaSource, DialogSettings dialogs, the disc Play/Eject prompt and the gamepad lock dialog. Open those from Kodi itself.

