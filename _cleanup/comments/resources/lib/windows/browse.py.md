# Comments removed or rewritten: `resources/lib/windows/browse.py`

Copied verbatim by cleanup batch H5; line numbers are main at 4b712b9. Deleted in F1.


## (module)

- L17:
  ```
  # ---------------------------------------------------------------------------
  # Localisation
  # ---------------------------------------------------------------------------
  ```
  → removed
- L32:
  ```
  # The getters below are cached on first use so Kodi's language system is
  # fully initialised before any getLocalizedString() calls.
  ```
  → rewritten: Cached on first use, not at import, so Kodi's language system is ready first.
- L144:
  ```
  # ---------------------------------------------------------------------------
  # Configuration
  # ---------------------------------------------------------------------------
  ```
  → removed
- L148:
  ```
  # Playlist source paths per media type.
  # "my"   — user playlists (flat, single directory)
  # "skin" — skinner-provided playlists (walked recursively); a skin may have either
  #          folder, and one it lacks is skipped
  ```
  → rewritten: 'my' is flat, 'skin' is walked recursively; either folder may be missing.
- L163:
  ```
  # Smart playlist types each media lists (CSmartPlaylist::IsVideoType, IsMusicType)
  ```
  → rewritten: Smart playlist types each media lists (CSmartPlaylist::IsVideoType, IsMusicType).
- L169:
  ```
  # Old smart playlist types Kodi still loads, as their types (CSmartPlaylist::readName)
  ```
  → rewritten: Old smart playlist types Kodi still loads, as their types (CSmartPlaylist::readName).
- L172:
  ```
  # ---------------------------------------------------------------------------
  # Menu-mode static shortcut sources
  # ---------------------------------------------------------------------------
  ```
  → removed
- L390:
  ```
  # ---------------------------------------------------------------------------
  # Constants
  # ---------------------------------------------------------------------------
  ```
  → removed
- L394:
  ```
  # Returned by _browse_level when the user presses "..".
  # Distinct from None (hard cancel / dialog dismissed).
  ```
  → rewritten: _browse_level returns this for "..", and None for a cancel.
- L398:
  ```
  # videodb:// and musicdb:// are direct content endpoints — never fetched.
  ```
  → rewritten: Database paths are content endpoints and are never listed.
- L401:
  ```
  # Files Kodi lists as folders but plays as playlists or feeds: PlayListFactory's
  # IsPlaylist extensions, smart playlists and RSS. Archives stay browsable.
  ```
  → rewritten: Files Kodi lists as folders but plays (PlayListFactory IsPlaylist, .xsp, RSS).
- L419:
  ```
  # A real path (vs an action string): a URL scheme, a local path or a Windows drive.
  ```
  → rewritten: A real path rather than an action: a URL scheme, a local path or a Windows drive.
- L422:
  ```
  # A standalone game in addons://sources/game, a file: Kodi plays it, nothing lists it.
  ```
  → rewritten: A standalone game in addons://sources/game is a file Kodi plays; nothing lists it.
- L425:
  ```
  # A script add-on in an add-on source, a file too: Kodi runs it (CExecString::Parse).
  ```
  → rewritten: A script add-on in an add-on source is a file too: Kodi runs it (CExecString::Parse).
- L428:
  ```
  # Kodi's favourites files, read in this order (CFavouritesService::ReInit)
  ```
  → rewritten: Kodi's favourites files, read in this order (CFavouritesService::ReInit).
- L433:
  ```
  # Favourites.GetFavourites' type for a builtin and the parameter it gives as the
  # path or windowparameter (FavouritesOperations.cpp); any other builtin is unknown
  ```
  → rewritten: GetFavourites' type and path parameter per builtin (FavouritesOperations.cpp).
- L442:
  ```
  # An & that starts no XML entity, which CXBMCTinyXML2::ParseHelper escapes
  ```
  → rewritten: An & that starts no XML entity, which CXBMCTinyXML2::ParseHelper escapes.
- L444:
  ```
  # A comment, a CDATA section or (group 1) a start tag; a quoted attribute value in
  # a start tag; and the whitespace an XML parser makes a space there, which tinyxml2
  # keeps, a line break (CR LF, LF CR, CR or LF) as one LF (StrPair::GetStr)
  ```
  → rewritten: Comments, CDATA and start tags (group 1), quoted values in them, and the whitespace tinyxml2 keeps there, a line break as one LF (StrPair::GetStr).
- L455:
  ```
  # Paths where "Use this path" is suppressed in widget mode.
  ```
  → rewritten: Widget mode offers no "Use this path" in these.
- L461:
  ```
  # Items suppressed from library listings — handled by dedicated top-level entries.
  ```
  → rewritten: Hidden from library listings, as the top level has their own entries.
- L471:
  ```
  # Menu mode offers these nodes as targets, opened at the folder they point to.
  # Kodi's window adds its New playlist items there; JSON-RPC listings don't have them.
  ```
  → rewritten: Kodi's window adds New playlist items in these folders; JSON-RPC lists lack them.
- L478:
  ```
  # Those folders as targets take the icons their nodes name, not their media type's.
  ```
  → rewritten: Those folders take the icons their nodes name, not their media type's.
- L484:
  ```
  # library:// node paths (by suffix) whose contents are always flat media items.
  ```
  → removed
- L494:
  ```
  # Ordered prefix → content type mapping for _derive_type().
  ```
  → rewritten: First matching prefix wins, so _derive_type needs this order.
- L518:
  ```
  # Content type → the Kodi window that lists it; any other type is Videos'
  ```
  → removed
- L525:
  ```
  # Items _item_type reads, so a few untyped rows at the top don't hide the type.
  ```
  → rewritten: Items _item_type reads, so a few untyped rows at the top don't hide the type.
- L528:
  ```
  # Content type → Kodi default icon
  ```
  → removed
- L544:
  ```
  # Add-on source type → Kodi default icon, for a plugin picked under that source
  ```
  → removed
- L553:
  ```
  # item type → library path template for constructing db paths from individual items.
  ```
  → removed
- L563:
  ```
  # A filter node's <content> → the database folder its grouped list sits in
  # (CSmartPlaylistDirectory::GetDirectory) and the groups that folder lists (its
  # overview node's children)
  ```
  → rewritten: A filter node's <content> → the database folder of its groups and the groups listed there (CSmartPlaylistDirectory::GetDirectory).
- L582:
  ```
  # A node's visible condition that only hides a list that would be empty: the
  # Library.HasContent of its own content. Not MovieSets: false while every set holds
  # one movie (HasSets), which a list of sets still shows with single-movie sets on
  ```
  → rewritten: A visible condition that only hides an empty list; not MovieSets, as HasSets is false while every set holds one movie.
- L592:
  ```
  # ---------------------------------------------------------------------------
  # Helpers
  # ---------------------------------------------------------------------------
  ```
  → removed
- L874:
  ```
  # ---------------------------------------------------------------------------
  # Static list browsers (menu mode only)
  # ---------------------------------------------------------------------------
  ```
  → removed
- L1037:
  ```
  # ---------------------------------------------------------------------------
  # Browser
  # ---------------------------------------------------------------------------
  ```
  → removed
- L1329:
  ```
  # ---------------------------------------------------------------------------
  # Entry point
  # ---------------------------------------------------------------------------
  ```
  → removed

## _get_strings

- L44:
  ```
  # Video library
  ```
  → removed
- L45:
  ```
  # Music library
  ```
  → removed
- L46:
  ```
  # Pictures
  ```
  → removed
- L47:
  ```
  # Media sources
  ```
  → removed
- L48:
  ```
  # None
  ```
  → removed
- L49:
  ```
  # Video playlists
  ```
  → removed
- L50:
  ```
  # Music playlists
  ```
  → removed
- L51:
  ```
  # Add-ons
  ```
  → removed
- L52:
  ```
  # Custom path…
  ```
  → removed
- L53:
  ```
  # Video add-ons
  ```
  → removed
- L54:
  ```
  # Music add-ons
  ```
  → removed
- L55:
  ```
  # Program add-ons
  ```
  → removed
- L56:
  ```
  # Picture add-ons
  ```
  → removed
- L57:
  ```
  # Game add-ons
  ```
  → removed
- L59:
  ```
  # Use this path
  ```
  → removed
- L60:
  ```
  # My playlists
  ```
  → removed
- L61:
  ```
  # Skin playlists
  ```
  → removed
- L62:
  ```
  # Finding playlists…
  ```
  → removed
- L63:
  ```
  # No playlists found
  ```
  → removed
- L64:
  ```
  # No favourites found
  ```
  → removed
- L65:
  ```
  # No sources found
  ```
  → removed
- L66:
  ```
  # Can't open this folder
  ```
  → removed
- L67:
  ```
  # Getting directory listing…
  ```
  → removed
- L68:
  ```
  # Enter content path
  ```
  → removed
- L69:
  ```
  # Select content
  ```
  → removed
- L70:
  ```
  # Common
  ```
  → removed
- L71:
  ```
  # Settings
  ```
  → removed
- L72:
  ```
  # Favourites
  ```
  → removed
- L73:
  ```
  # Kodi commands
  ```
  → removed

## _get_source_media

- L121:
  ```
  # Videos
  ```
  → removed
- L122:
  ```
  # Music
  ```
  → removed
- L123:
  ```
  # Pictures
  ```
  → removed

## _get_common_shortcuts

- L189:
  ```
  # Videos
  ```
  → removed
- L194:
  ```
  # Movies
  ```
  → removed
- L199:
  ```
  # TV Shows
  ```
  → removed
- L204:
  ```
  # Music
  ```
  → removed
- L209:
  ```
  # Music Videos
  ```
  → removed
- L214:
  ```
  # Party Mode
  ```
  → removed
- L219:
  ```
  # Party Mode (Music Videos)
  ```
  → removed
- L224:
  ```
  # Pictures
  ```
  → removed
- L229:
  ```
  # Weather
  ```
  → removed
- L234:
  ```
  # Programs
  ```
  → removed
- L235:
  ```
  # Play disc
  ```
  → removed
- L240:
  ```
  # Eject Tray
  ```
  → removed
- L245:
  ```
  # Settings
  ```
  → removed
- L250:
  ```
  # File manager
  ```
  → removed
- L255:
  ```
  # Profiles
  ```
  → removed
- L260:
  ```
  # System information
  ```
  → removed
- L265:
  ```
  # Events
  ```
  → removed
- L270:
  ```
  # Favourites
  ```
  → removed

## _get_settings_shortcuts

- L286:
  ```
  # Player
  ```
  → removed
- L291:
  ```
  # Media
  ```
  → removed
- L296:
  ```
  # PVR & Live TV
  ```
  → removed
- L301:
  ```
  # Interface
  ```
  → removed
- L306:
  ```
  # Services
  ```
  → removed
- L311:
  ```
  # System
  ```
  → removed
- L316:
  ```
  # Skin Settings
  ```
  → removed

## _get_kodi_commands

- L328:
  ```
  # Reboot
  ```
  → removed
- L333:
  ```
  # Shut down
  ```
  → removed
- L338:
  ```
  # Power off
  ```
  → removed
- L339:
  ```
  # Quit
  ```
  → removed
- L344:
  ```
  # Hibernate
  ```
  → removed
- L345:
  ```
  # Suspend
  ```
  → removed
- L350:
  ```
  # Custom shutdown timer
  ```
  → removed
- L355:
  ```
  # Cancel shutdown timer
  ```
  → removed
- L360:
  ```
  # Screensaver
  ```
  → removed
- L361:
  ```
  # Minimise
  ```
  → removed
- L366:
  ```
  # Master mode
  ```
  → removed
- L371:
  ```
  # Update library (Videos)
  ```
  → removed
- L376:
  ```
  # Update library (Music)
  ```
  → removed
- L381:
  ```
  # Clean library... (Videos)
  ```
  → removed
- L386:
  ```
  # Clean library... (Music)
  ```
  → removed

## _db_path

- L687:
  ```
  # a missing node reads empty
  ```
  → rewritten: xbmcvfs reads a missing node as empty, which fails to parse.

## _read_xsp_type

- L773:
  ```
  # CSmartPlaylist::Reset's default
  ```
  → rewritten: CSmartPlaylist::Reset's default.

## _build_result

- L826:
  ```
  # Action strings (commands, builtins) bypass path-based derivation; a standalone
  # game (game://<add-on id>) plays and a script (script://<add-on id>) runs
  ```
  → removed
- L847:
  ```
  # A path with no type of its own (a plugin, a folder) takes its origin's: an add-on
  # source's (the window Kodi lists it in, its add-on icon) or a media source's
  ```
  → rewritten: A path with no type (a plugin, a folder) takes its add-on or media source's.

## _browse_static_list

- L894:
  ```
  # cancel or ".." — back to top level
  ```
  → removed

## _read_favourites

- L928:
  ```
  # Through Kodi's VFS, as CFile reads it (path substitution too); a missing
  # file reads empty
  ```
  → rewritten: Read through Kodi's VFS as CFile does; a missing file reads empty.
- L936:
  ```
  # tinyxml2 keeps a tab or line break in a name or thumb, which ElementTree
  # would read as a space: as a character reference it stays
  ```
  → rewritten: tinyxml2 keeps a tab or line break in a name or thumb, which ElementTree reads as a space unless it is a character reference.

## _favourite_key

- L964:
  ```
  # unknown: no path
  ```
  → removed

## _listed_favourites

- L988:
  ```
  # Never listed, so never counted against a parsed one alike
  ```
  → rewritten: Kodi never lists a favourite whose builtin has no parameters, so drop those first.
- L995:
  ```
  # nothing to check against: none, so none locked
  ```
  → removed
- L1007:
  ```
  # More in the file than Kodi lists under one key (two path-less favourites alike,
  # one locked): which one Kodi hid can't be told, so all of them stay hidden
  ```
  → rewritten: Kodi hid one of several alike, and which can't be told: all of them stay hidden.

## _browse_favourites

- L1031:
  ```
  # cancel or ".." — back to top level
  ```
  → removed

## _browse_level

- L1119:
  ```
  # For menu mode, prefer library paths over raw file paths
  ```
  → removed
- L1134:
  ```
  # (path, label) or None — propagate as-is
  ```
  → removed

## _browse_playlists

- L1185:
  ```
  # cancel or ".." — back to top-level picker
  ```
  → removed
- L1195:
  ```
  # Kodi logs an error for a folder it can't list; a skin lacks one or both
  ```
  → rewritten: Kodi logs an error for a folder it can't list, and a skin may lack either.
- L1211:
  ```
  # (path, label) or None
  ```
  → removed

## _browse_addons

- L1232:
  ```
  # cancel or ".." — back to top-level picker
  ```
  → removed

## _browse_sources

- L1266:
  ```
  # cancel or ".." — back to top-level picker
  ```
  → removed
- L1273:
  ```
  # (path, label) or None
  ```
  → removed

## browse_content

- L1362:
  ```
  # None sits at the top; the cursor starts below it
  ```
  → removed
- L1406:
  ```
  # Preserve the specific icon from the static list
  ```
  → removed
