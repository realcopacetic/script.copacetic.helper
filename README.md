# Copacetic Helper [![License](https://img.shields.io/badge/License-GPLv3-blue)](https://github.com/realcopacetic/script.copacetic.helper/blob/main/LICENSE.txt)

> [!IMPORTANT]
> **Install the helper from the [realcopacetic Repository](https://github.com/realcopacetic/realcopacetic.github.io), not from a zip of this page.** A zip downloaded here won't update itself, and Kodi's own repository only has older versions. The [install steps](#install) take you through it.

All code contained in this project is licensed under GPL 3.0.

### Requirements
---
Kodi 21 (Omega) or later. On Windows, Kodi 22 (Piers) or later: Kodi 21 for Windows ships Python 3.8 and Pillow 6.2, older than the helper needs.

### Install
---
The skins that use the helper need it installed first. These steps are for Kodi 22.

1. In *Settings > System > Add-ons*, turn on *Unknown sources*.
2. In *Settings > File manager*, choose *Add source* and enter `https://realcopacetic.github.io`.
3. In *Settings > Add-ons*, choose *Install from zip file*, open the source you added and pick `realcopacetic.github.io-1.3.zip`.
4. Choose *Install from repository > realcopacetic Repository > Video add-ons > Copacetic Helper* and install it.
5. For a skin that uses it, go back to the same repository and choose *Look and feel > Skin*, then *Copacetic 2* or *Copacetic*.

Updates then arrive from the same repository.

### Documentation
---
Guides for skinners who want to use the helper in their own skin:

- [Builder system](resources/docs/builders/00-quickstart.md) — generate includes, variables and expressions from JSON templates, with in-skin settings editors.
- [Plugin paths](resources/docs/plugins/plugin_helpers.md) — `plugin://script.copacetic.helper/?info=…` for container `<content>`.
- [Script actions](resources/docs/script/actions.md) — `RunScript(script.copacetic.helper,action=…)` for action lists.
- [Background service](resources/docs/service/index.md) — what the helper does on its own, and the window properties it sets.

### Sending a log
---
A log shows what went wrong far better than a description. Turn on *Enable debug logging* in *Settings > System > Logging*, and *Enable extra debug logs* in the helper's settings (*Add-ons > My add-ons > Program add-ons > Copacetic Helper > Configure*, under *Troubleshooting*); the helper's setting alone writes its own debug lines without the rest of Kodi's. Restart Kodi, make the problem happen, then upload `kodi.log` with the *Kodi Logfile Uploader* add-on and put the link it gives you in your issue; the issue template asks for the rest. If the uploader doesn't work, the Kodi wiki's [Log file](https://kodi.wiki/view/Log_file/Easy) page says where `kodi.log` is on each device. Turn both settings off afterwards, as debug logs grow quickly.

### Modules
---
What each Python file is for, from its docstring. Everything but the entry points lives under `resources/lib/`.

**Entry points (root)**

- [`context.py`](context.py) — Context-menu entry: runs a script action on the clicked library item, passing its id, media type and path.
- [`plugin.py`](plugin.py) — Plugin entry (plugin://script.copacetic.helper/): notes the start time, then asks the running service to fill the row, or hands over to plugin/main.py.
- [`script.py`](script.py) — RunScript entry: hands the call to script/main.py, which runs the named action from script/actions.py.
- [`service.py`](service.py) — Service entry Kodi starts with the add-on: runs the background monitor in service/monitor.py.
- [`resources/nudge.py`](resources/nudge.py) — Run by load_profile beside the load. Kodi stops its event server on the way and waits up to 1 s for it to look up from its port; a packet, which it drops, makes it look.

**`plugin/`**

- [`ask.py`](resources/lib/plugin/ask.py) — A plugin call's ask for the running service to fill its row (service/rows.py), with next to no imports: Kodi starts a new Python for every call.
- [`handlers.py`](resources/lib/plugin/handlers.py) — The plugin's info handlers: PluginHandlers, one method per info= request, built from the area classes in plugin/areas/ and looked up by registry.py for plugin.py and for the service's served lists.
- [`listing.py`](resources/lib/plugin/listing.py) — The add-on's own directory, shown when the helper opens with no info=: group folders leading to its Home rails' listings.
- [`main.py`](resources/lib/plugin/main.py) — The plugin entry behind plugin.py: parses the URL, runs the handler its info= names or lists the add-on's own directory, and hands the items to Kodi.
- [`registry.py`](resources/lib/plugin/registry.py) — Plugin handlers by info= name: PluginHandlers' public methods, looked up for plugin/main.py, service/rows.py and service/serve.py, the area each info lives in (a plugin call imports only that area), and the ongoing mark.

**`plugin/areas/`**

- [`artwork.py`](resources/lib/plugin/areas/artwork.py) — Artwork serves: an item's art, cover sizes and held art, multiart tiles and families, and a favourite's library item.
- [`base.py`](resources/lib/plugin/areas/base.py) — The handlers' shared core: request params, the focus guard and the info dialog reads every area leans on.
- [`credits.py`](resources/lib/plugin/areas/credits.py) — Credits rails: an item's cast and the actor, artist, creator, director, genre, studio and writer credits lists.
- [`labels.py`](resources/lib/plugin/areas/labels.py) — On-screen label serves: clean names, a folder's trail, the TV guide's time left, repositioned controls, measured text and the typewriter.
- [`metadata.py`](resources/lib/plugin/areas/metadata.py) — Info text: an item's metadata, its Wikidata band and story, and the art gallery's details, artist and search rails.
- [`music.py`](resources/lib/plugin/areas/music.py) — Music rails: genre and similar music, top songs, discography, popularity words, lyrics, a film's soundtracks and a stretch of the music queue.
- [`progress.py`](resources/lib/plugin/areas/progress.py) — TV progress: info=progressbar's bar, next episode, rewatch and airing rows for a show, season or episode.
- [`widgets.py`](resources/lib/plugin/areas/widgets.py) — Widget lists: in progress, next up, seasons, random and rediscover rails, tonight's picks, film, TV and daily mixes, speed dial, search's best matches and PVR broadcasts.

**`library/`**

- [`favourites.py`](resources/lib/library/favourites.py) — Kodi favourites read as Kodi reads them (exec strings ported from Omega and Piers) and the library item each one opens.
- [`json_map.py`](resources/lib/library/json_map.py) — Kodi JSON-RPC video library rows as the helper's canonical item dicts, and the properties each media type asks for.
- [`library.py`](resources/lib/library/library.py) — Video library reads for the plugin: JSON-RPC fetches with filters and seeded random order built into directory items, genre picks, and role credits.
- [`music.py`](resources/lib/library/music.py) — Music library reads and rankings: library items, daily mix cards, Top songs and albums fused from Deezer and ListenBrainz, play places and similar artists.
- [`pvr.py`](resources/lib/library/pvr.py) — PVR guide rows for a channel from JSON-RPC broadcasts: local times, time left and the guide's state icon.
- [`setter.py`](resources/lib/library/setter.py) — Kodi ListItems from canonical item dicts: video and music info tags, art and properties.
- [`soundtracks.py`](resources/lib/library/soundtracks.py) — A soundtrack album matched to its film or show by its title's wording, seasons and release year.

**`apis/`**

- [`cache.py`](resources/lib/apis/cache.py) — The API cache's front door: cached() answers from api_cache or fetches, one queue per host with 429 holds; Asides runs served calls' fetches on threads of their own.
- [`commons.py`](resources/lib/apis/commons.py) — Wikimedia Commons pictures, each fetched once by the helper into its own folder, so Kodi reads a local file and never asks Commons itself.
- [`deezer.py`](resources/lib/apis/deezer.py) — Deezer, keyless: matches a library artist to its Deezer artist and reads its top tracks, related artists and the daily artist chart, cached through apis/cache.
- [`http.py`](resources/lib/apis/http.py) — The helper's HTTP client: JSON or bytes with a contact User-Agent and size limits, every failure raised as one HttpError.
- [`listenbrainz.py`](resources/lib/apis/listenbrainz.py) — ListenBrainz, with the user's token: an artist's most listened recordings and similar artists from LB Radio, cached and queued through apis/cache.
- [`lrclib.py`](resources/lib/apis/lrclib.py) — LRCLIB lyrics for a song by its tags and length, synced where it has them, cached through apis/cache.
- [`theintrodb.py`](resources/lib/apis/theintrodb.py) — TheIntroDB skip segments (recap, intro, credits, preview) for a film or episode by its TMDb, TVDb or IMDb id, cached and queued through apis/cache.
- [`wikidata.py`](resources/lib/apis/wikidata.py) — Wikidata and Wikipedia, keyless: painters, works and paintings by SPARQL, artist pages and rails, items by external id from the wiki's API, and article summaries.

**`apis/tmdb/`**

- [`client.py`](resources/lib/apis/tmdb/client.py) — The TMDb client: the user's token (v3 key or v4 read token) and language, and one request for every field a kind needs.
- [`context.py`](resources/lib/apis/tmdb/context.py) — The TMDb kind and ids for a list item, a library movie's or show's TMDb id read once per process.
- [`fields.py`](resources/lib/apis/tmdb/fields.py) — TMDB_FIELD_MAP, the TMDb answer field behind each item field, and the transforms that shape them (creators, trailers, image URLs and lists).
- [`transform.py`](resources/lib/apis/tmdb/transform.py) — A TMDb movie, show or season as a cached Kodi-shaped item (labels, properties, art); served calls fetch it aside on worker threads.

**`service/`**

- [`clashes.py`](resources/lib/service/clashes.py) — Add-ons that clash with a helper feature: once Home settles, the service asks once per add-on whether to switch it off, and applies the answers.
- [`games.py`](resources/lib/service/games.py) — Game playback for service/player.py: an emulator's display name and system from the skin's mapping, and a blurred picture of the latest autosave for the OSD.
- [`gui_scale.py`](resources/lib/service/gui_scale.py) — Whether the GUI fills the screen exactly, with no skin zoom or calibration, read from Kodi's saved settings.
- [`kept.py`](resources/lib/service/kept.py) — The slide kept from the last session, shown before the service's own imports so Home has its backdrop at once. Imports next to nothing: every start pays for it.
- [`lyrics.py`](resources/lib/service/lyrics.py) — Lyrics for the playing song: the file beside it, its tags or LRCLIB, published line by line to Home properties while the service keeps the skin's lyric lists in step.
- [`matte.py`](resources/lib/service/matte.py) — A YouTube trailer's painted-in bars, measured from YouTube's three still frames and kept per video, so the trailer zoom fills the space the skin gives it. Called by script/actions.py (play_trailer); service/trailer.py reads the trailer_matte_ar it sets.
- [`monitor.py`](resources/lib/service/monitor.py) — The helper's service: watches Kodi's notifications and settings, builds and reloads an opted-in skin, and runs the player monitor and the serve worker.
- [`player.py`](resources/lib/service/player.py) — The player monitor: publishes the playing item's properties, runs trailer flights, the endless music queue, skip segments, lyrics and Play next.
- [`playnext.py`](resources/lib/service/playnext.py) — Play next: queues the next episode after the playing one and withdraws it again.
- [`rows.py`](resources/lib/service/rows.py) — Rows filled by the running service: a plugin call passes its handle and query over a local socket (plugin/ask.py) and the handler runs here, where everything is imported.
- [`segments.py`](resources/lib/service/segments.py) — Skip segments (intro, recap, credits, preview) for the playing video, from TheIntroDB and the file's chapters, published as the playhead moves.
- [`serve.py`](resources/lib/service/serve.py) — Served focus calls: when an item settles the skin rings, naming lists and the probe labels holding their params, and the warm service fills each list in turn. Also runs the skin's action rings (focus, container_reset), turns slide families and typed lines.
- [`trailer.py`](resources/lib/service/trailer.py) — Trailer playback for service/player.py and script/actions.py: starts a trailer flight, goes full screen, and zooms the frame to fit the content's aspect ratio.

**`script/`**

- [`actions.py`](resources/lib/script/actions.py) — Every RunScript action the skin and context menu call, registered in REGISTRY by @action.
- [`import_timing.py`](resources/lib/script/import_timing.py) — The debug action import_timing: times each module a plugin call imports, as a fresh plugin interpreter loads it, and logs the twenty slowest, for one info=, to set devices side by side.
- [`library.py`](resources/lib/script/library.py) — Library art upkeep for script/actions.py: lists items' art, checks links for broken ones, removes Kodi's cached textures and refreshes an item's API answers.
- [`main.py`](resources/lib/script/main.py) — Parses a RunScript call and runs the action it names from the registry script.py passes in.
- [`wizard.py`](resources/lib/script/wizard.py) — A skin's wizard: a run of Kodi's yes/no and select dialogs read from a JSON file in the skin, each answer running onclick entries.

**`windows/`**

- [`browse.py`](resources/lib/windows/browse.py) — Content-path picker for menu items and widgets: Kodi's libraries, sources, TV and Radio, add-ons, playlists, favourites and commands, walked in select dialogs.
- [`control_factory.py`](resources/lib/windows/control_factory.py) — Builds the handler for each dynamic editor control after checking its skin control has the declared type.
- [`controls.py`](resources/lib/windows/controls.py) — Handlers behind the dynamic editor's skin controls (buttons, cycles, edits, radio buttons, sliders): they read and write runtime settings and redraw their controls.
- [`dynamiceditor.py`](resources/lib/windows/dynamiceditor.py) — The dynamic editor dialog: a list of runtime-setting entries, the skin's controls that edit them, and add, delete, move and reset.
- [`onclick_actions.py`](resources/lib/windows/onclick_actions.py) — The dialogs a control's onclick opens (select, browse, input, colour picker and so on), each returning the picked value or None.

**`art/`**

- [`analyzer.py`](resources/lib/art/analyzer.py) — Colour analysis of a picture: dominant and accent colours, colour families, the palette's extremes and whether it has alpha.
- [`cache.py`](resources/lib/art/cache.py) — Texture-cache paths and processed-art lookups for one artwork URL: Kodi's cached thumb (as its texture database names it, a web source fetched into it first), unique output names and the artwork database rows.
- [`color.py`](resources/lib/art/color.py) — Colour maths for the analyser and compose; no PIL, so a cached serve never imports it.
- [`compose.py`](resources/lib/art/compose.py) — Compose maths: the second pass over prepared art, run once per serve from each art's measurement and never cached.
- [`darken.py`](resources/lib/art/darken.py) — Darken measurement and the per-pixel band: luminance, the fade ramp, and the pull and lift tables an element's step 3 bakes into its blur.
- [`editor.py`](resources/lib/art/editor.py) — Runs an artwork serve: prepares each art (crop, blur, measure) through the cache, then composes its darken, element steps and palette.
- [`io.py`](resources/lib/art/io.py) — Saves a PIL image to a local path as JPEG or PNG with ColorConfig's settings.
- [`multiart.py`](resources/lib/art/multiart.py) — Multiart: builds each item's slide sequence from library art and TMDb extras, and fills the skin's FadeLabel controls that rotate it.
- [`names.py`](resources/lib/art/names.py) — The art types an artwork serve handles and their URL params, with no imports, so plugin.py reads them without opts.py.
- [`opts.py`](resources/lib/art/opts.py) — Artwork options from plugin params: which art URLs are read whole and what each art type runs (crop, blur, darken, palette).
- [`policy.py`](resources/lib/art/policy.py) — Artwork policy: which art types each process reads, and ColorConfig, the tuning numbers for colour analysis and contrast.
- [`processor.py`](resources/lib/art/processor.py) — PIL transforms for one art: crop, blur and the darken measurement compose reads.
- [`slideshow.py`](resources/lib/art/slideshow.py) — The global background slideshow: picks art from the skin's chosen source and publishes one set of window properties per slide on an interval.
- [`splash.py`](resources/lib/art/splash.py) — Splash and login-screen backgrounds: blurred fanart saved in the master profile's add-on data for every profile.
- [`text.py`](resources/lib/art/text.py) — Renders wrapped text to a cached white-on-transparent PNG mask that the skin colours.

**`builders/`**

- [`arithmetic.py`](resources/lib/builders/arithmetic.py) — Arithmetic in the builder's tokens ("{count*100}"), worked out from the values around them.
- [`build_elements.py`](resources/lib/builders/build_elements.py) — Runs the skin's template build: merges mappings, hands each template folder to its builder and writes the outputs.
- [`builder_config.py`](resources/lib/builders/builder_config.py) — Which builder handles each template folder and how its output is written, plus the resolvers' read-side folders.
- [`logic.py`](resources/lib/builders/logic.py) — RuleEngine: evaluates template conditions (constants, xml(), focused(), | and +, named evaluators) and builds inversion expressions.
- [`modules.py`](resources/lib/builders/modules.py) — The template builders (expressions, includes, variables): each expands mappings into Kodi XML values through BaseBuilder.
- [`resolver.py`](resources/lib/builders/resolver.py) — Configs and controls resolvers for the dynamic editor: pure resolution from pre-merged template data (templates.py loads it).
- [`runtime.py`](resources/lib/builders/runtime.py) — Runtime state for the dynamic editor: RuntimeStateManager reads, seeds and writes the skin's runtime state file and holds the configs and controls resolvers.
- [`substitution.py`](resources/lib/builders/substitution.py) — Mapping-to-substitution expansion, shared by the build-time BaseBuilder (with per-template items) and the runtime resolvers (without).
- [`templates.py`](resources/lib/builders/templates.py) — Template loading for the resolvers: the build writes a consolidated cache, which the dynamic editor reads on open, falling back to the source folders on a miss.

**`shared/`**

- [`art_details.py`](resources/lib/shared/art_details.py) — Art details: a picture named "Artist - 'Title' (Year)" in a marked folder, or given a Q-id, matched to its painting on Wikidata, the verdict kept by path and mtime, its details.json entry laid over it, a folder's starter details.json; its artist's page; a gallery work saved to Pictures.
- [`audience.py`](resources/lib/shared/audience.py) — Whether a movie or TV show suits children, by its genres and age rating together, as either can be missing: keeps children's titles and the rest apart in similar_titles.
- [`chips.py`](resources/lib/shared/chips.py) — The info screen's chips: the names two chips hold, a row's fit and each chip's start, and each genre's listing in the item's library (genre ids cached to a scan's end).
- [`details.py`](resources/lib/shared/details.py) — Local details files: a details.json beside the pictures, read once a folder visit and kept by its time, its entries laid over what the helper finds online.
- [`find.py`](resources/lib/shared/find.py) — Search's best matches, from a list of the library's film and show titles kept in memory: no query per key, and no accents or punctuation needed.
- [`genres.py`](resources/lib/shared/genres.py) — Music genre buckets: a skin's genre icons and the daily mixes' cards.
- [`guimeter.py`](resources/lib/shared/guimeter.py) — Counts calls that take Kodi's GUI locks, per thread, for the debug timing lines; a slow call is named.
- [`geometry.py`](resources/lib/shared/geometry.py) — Rect maths for placing a control: a rect from coords or an anchor control, inset, then aligned inside it or placed beside it.
- [`hash.py`](resources/lib/shared/hash.py) — File and text hashes: a file's SHA-256, kept by path, mtime and size, and short hashes for cache keys.
- [`json.py`](resources/lib/shared/json.py) — JSON files: read_json and write_json for one file, json_files for a folder's, and JSONMerger, which merges a folder's.
- [`keyboard.py`](resources/lib/shared/keyboard.py) — Kodi's keyboard layouts (special://xbmc/system/keyboardlayouts) and a layout's letters then digits, for the skin's own keyboard.
- [`logger.py`](resources/lib/shared/logger.py) — The helper's Kodi log: lines tagged with the add-on id, debug lines shown by setting or muted in a block, builtins run with a log line, and the duration decorator.
- [`lrc.py`](resources/lib/shared/lrc.py) — LRC lyrics as timed lines and as plain text, and the Home properties the lyrics service publishes them in.
- [`metadata.py`](resources/lib/shared/metadata.py) — An item's metadata for info=metadata (DataHandler): its labels, chips, a set's years, an album's format, most played song and compilation artists, a one-track single's song; TMDb's merged into the library's (merge_metadata).
- [`mix.py`](resources/lib/shared/mix.py) — Music mixes: songs drawn around seed songs, artists or genres and spread so no artist bunches; the daily mix cards from what you played lately, and a mix saved as a playlist.
- [`music_queue.py`](resources/lib/shared/music_queue.py) — The stretch of the music queue a list shows (info=queue), so Kodi loads the artwork of its songs and not of a whole long queue. Home's queue_start holds where it starts.
- [`notices.py`](resources/lib/shared/notices.py) — Words the script and the service share: what the script's actions send the service for art_artist's step, a folder walk, stop_rewatch's bar and a cleared cache's lists, and the scan and cache versions' Home properties.
- [`parser.py`](resources/lib/shared/parser.py) — Entry-point arguments: plugin URLs and RunScript arguments parsed into params.
- [`paths.py`](resources/lib/shared/paths.py) — Folder paths as Kodi shows them: a folder's path with its separator, a path without its user details, whether a listed folder shows a file and whether a folder's subfolders are named paths.
- [`placement.py`](resources/lib/shared/placement.py) — Controls set in place from Python: a control's geometry on a window, and the player windows' identity logo fitted to the playing item's.
- [`profiles.py`](resources/lib/shared/profiles.py) — The other profiles, for a skin's profile switcher: Home window properties other_profile.N.label and other_profile.N.thumb in Kodi's profile order, N from 1. Each profile keeps a copy of the builder outputs it last built, so a switch can put them back before Kodi loads the skin, and the new profile needs no rebuild.
- [`progress.py`](resources/lib/shared/progress.py) — The progress bar: an item's progress and its controls placed (ProgressBarManager), an album's part heard and where it resumes, a show's rewatch pass and this device's Stop rewatch marks, and durations as the bar's labels show them.
- [`recap.py`](resources/lib/shared/recap.py) — Where you left off: a reminder for someone back at a show after a while, from its watched episodes' plots and its resume point. Nothing unwatched is read.
- [`settle.py`](resources/lib/shared/settle.py) — Waiting for Home to settle before asking or opening anything over it, with a guard property so one wait runs at a time.
- [`shader.py`](resources/lib/shared/shader.py) — A skin's Shadertoy shader as Shadertoy plays it: a copy in the add-on's data folder with some of its #defines set (the song's colour, cover size and darken), the picture one that reads iChannel1 draws, and the presets file that names them. Used by waveform_background and the player's artwork call.
- [`speed_dial.py`](resources/lib/shared/speed_dial.py) — Speed dial: the music a user pins and recently played (albums, artists, songs, playlists), kept in add-on data and published for the skin's widgets.
- [`sqlite.py`](resources/lib/shared/sqlite.py) — The add-on's SQLite caches, all in the one LOOKUPS file: artwork, clamped text, API answers and story links, a handler each, one connection per thread. A damaged file is deleted and made again.
- [`streams.py`](resources/lib/shared/streams.py) — The playing video's audio and subtitle streams, and the subtitle to pick for a preferred language and kind (forced, full, impaired).
- [`tags.py`](resources/lib/shared/tags.py) — A song file's embedded lyrics, from the tags Kodi's own loader reads them from (music/tags/TagLoaderTagLib.cpp): ID3v2 USLT, Vorbis LYRICS and APEv2 Lyrics.
- [`story_links.py`](resources/lib/shared/story_links.py) — Which library films and shows share a place, subject, universe, award or artist, and which artists an award, by Wikidata's ids, kept for the whole library so a chip or an artist can list them.
- [`text.py`](resources/lib/shared/text.py) — Text measured as Kodi draws it (skin fonts in Pillow, wrapping, fitting, clamping, the GUI's scale) and label clean-up: Kodi tags, Markdown, quotes, sentence case.
- [`typewriter.py`](resources/lib/shared/typewriter.py) — Typewriter text: a label typed into a text control a character at a time, the box growing a line at a time, and the Home property lease that lets one run at a time type in a control.
- [`utilities.py`](resources/lib/shared/utilities.py) — Base utilities every part of the helper imports: add-on paths, Kodi window and JSON-RPC wrappers, playlists, cache clearing, file names as Kodi cleans them, and value parsing.
- [`watch.py`](resources/lib/shared/watch.py) — What to watch, from the library and what was watched in it: mixes ("Because you watched …", forgotten gems) and tonight's shortlist, each pick with its reason in a few words, kept until the day turns. Nothing is sent anywhere.
- [`wikidata_details.py`](resources/lib/shared/wikidata_details.py) — Wikidata details for library films, shows, artists and albums, found by their TMDb, IMDb or MusicBrainz ids and kept per item; and the story and Biography bands' fitting.
- [`xml.py`](resources/lib/shared/xml.py) — XML for the skin builder: dicts written as Kodi include, variable and expression files, files merged and read back.

### Changelog
---
**2.0.0** 
- Initial release of version 2.0.
- For version 1.0, see branch: [copacetic-1.0](https://github.com/realcopacetic/script.copacetic.helper/tree/copacetic-1.0)