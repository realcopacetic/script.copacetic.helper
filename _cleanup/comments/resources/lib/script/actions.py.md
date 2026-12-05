# Comments removed or rewritten: `resources/lib/script/actions.py`

Copied verbatim by cleanup batch H3; line numbers are main at 0af9588. Deleted in F1.


## module

- L78:
  ```
  # A modal dialog is up, busy spinners aside: the skin's modal_open, spelt out
  ```
  → rewritten: A modal dialog is up, busy spinners aside: the skin's modal_open spelt out.
- L92:
  ```
  # 250 points a line (the fewest: calmer than 0, no resampling), lines in the skin's
  # ghosted (Waveform draws without blending; the skin's veil of blur dims them), no
  # fill (an all-zero background)
  ```
  → rewritten: 250 points a line is the calmest without resampling; Waveform doesn't blend, so lines are ghosted and there is no fill.
- L1134:
  ```
  # PVR.GetBroadcastDetails fields the smart select reads (each also has its label,
  # the title as Kodi shows it: masked when parental locked)
  ```
  → rewritten: The broadcast fields the smart select reads, besides label and title (masked when parental locked).
- L1826:
  ```
  # former name, kept for skins that call it
  ```
  → rewritten: Former name, kept for skins that call it.

## art_details_folder

- L159:
  ```
  # a context item's path is Kodi's own, unredacted
  ```
  → rewritten: A context item's path is Kodi's own, unredacted.

## art_details_refresh

- L184:
  ```
  # off, unmarked, not a picture
  ```
  → removed
- L186:
  ```
  # A busy queue: nothing changes, as each press runs a script of its own that
  # would only give up; the look-up gives up too if one turns busy meanwhile
  ```
  → rewritten: With a queue busy do nothing, as each press runs its own script that would only give up.

## art_artist

- L212:
  ```
  # this action only
  ```
  → removed

## art_save

- L248:
  ```
  # Kodi's browser returns the folder it started in on a cancel, so from the
  # setting's folder a cancel goes on to the keyboard, whose cancel ends it
  ```
  → rewritten: Kodi's browser returns its start folder on a cancel, so a cancel goes on to the keyboard.
- L263:
  ```
  # First: making the folder can wait on a sleeping share; the result queues
  ```
  → rewritten: Notify first, as making the folder can wait on a sleeping share.
- L265:
  ```
  # Into the artist's folder, the work saved under any title is there already;
  # Save to… names its own file, so only that name is tested
  ```
  → rewritten: In the artist's folder any title of the work counts; Save to… tests only its own name.
- L279:
  ```
  # Kept by the path as the slideshow names it (no user details), as its serve reads
  ```
  → rewritten: Looked up by the path as the slideshow names it (no user details), as its serve reads it.

## rails_reset

- L505:
  ```
  # 5 min at most, covered or not
  ```
  → rewritten: Five minutes at most, covered or not.

## delete_orphans

- L548:
  ```
  # Editor session live: its close-time snapshot diff sees these
  # deletions and rebuilds once — a reload here lands under the modal.
  ```
  → rewritten: A live editor's close-time diff sees these deletions and rebuilds once; a reload here lands under it.

## dynamic_settings_window

- L635:
  ```
  # Host exit router: recorded exit target ⇒ forward to it; none +
  # host still active ⇒ back-exit, before the rebuild reload can
  # re-fire the host's forwarding onload.
  ```
  → rewritten: Forward to a recorded exit target, else back out of a live host, before the rebuild reload re-fires its onload.
- L640:
  ```
  # doModal returns ~200ms before GUI deinit; while any dialog
  # lives, builtins/infolabels address the corpse — wait it out.
  ```
  → rewritten: doModal returns about 200 ms before the dialog is gone, and until then builtins address it.
- L651:
  ```
  # Arriving window must not see a live editor_label; a Back exit
  # keeps it until the finally so the shell strip stays hidden.
  ```
  → rewritten: The arriving window must not see editor_label; a Back exit keeps it so the shell strip stays hidden.
- L658:
  ```
  # Rebuild if state changed during the session. Outermost editor only;
  # nested editors defer the rebuild to the enclosing editor's close.
  ```
  → rewritten: Only the outermost editor rebuilds; nested ones leave it to the enclosing editor's close.
- L669:
  ```
  # Always restore properties — a stuck active_editor_name makes every
  # later top-level session look nested and silently skip rebuilds.
  # active_editor_name goes last: it reopens the host's onload gate, so
  # no new session can start (and be clobbered here) before this point.
  ```
  → rewritten: A stuck active_editor_name makes later sessions look nested; it goes last, as it reopens the host's onload gate.
- L678:
  ```
  # Decided after the restores: an active host may have skipped its onload while
  # the gate was closed, and the reload's re-init of it starts the next session.
  ```
  → rewritten: Decided after the restores, as a host may have skipped its onload while the gate was closed.

## play_album_from_track

- L725:
  ```
  # raises before the mark
  ```
  → rewritten: index() raises for a missing song before the speed dial is marked.

## play_album_resume

- L743:
  ```
  # this action only
  ```
  → removed
- L758:
  ```
  # Kodi's video resume menu (ChoosePlayOrResume): the point, Play from beginning
  ```
  → rewritten: Kodi's video resume menu (ChoosePlayOrResume): the resume point, then Play from beginning.

## play_trailer

- L893:
  ```
  # Read here, RunScript's SplitParams and the parser's %-decoding never see them.
  # As a pair, so both name one item; the trailer read empty (a busy dialog opened
  # since the skin asked, or focus moved to an item with none) keeps both passed
  ```
  → rewritten: Read here, out of RunScript's and the parser's decoding, and as a pair; an empty read keeps both as passed.
- L902:
  ```
  # A plugin trailer whose add-on isn't enabled: Kodi would offer to install it
  # over the view (CPluginDirectory::StartScript). Only a press may ask that
  ```
  → rewritten: Kodi offers to install a disabled plugin's add-on over the view, so only a press may ask that.
- L915:
  ```
  # landed after a quick away-and-back: the return's rest asks again
  ```
  → rewritten: Landed after a quick away-and-back: the return's rest asks again.
- L917:
  ```
  # A dialog opened just after the skin's gate passed: unstamp the item so its
  # next focus or listing refresh can ask again; another item's stamp stays.
  ```
  → rewritten: A dialog opened after the skin's gate passed: unstamp the item so its next focus asks again.

## focus

- L1013:
  ```
  # A row above can show or hide between the read and the select: select again,
  # without focus, so the focus actions don't re-run and a key on the right row stands
  ```
  → rewritten: A row above can show or hide meanwhile: select again without focus, so a key's row stands.
- L1020:
  ```
  # the same place: a key moved the selection
  ```
  → rewritten: Moved elsewhere: a key moved the selection.

## _info_item

- L1049:
  ```
  # Kodi reads movies, shows and episodes back by dbid and music videos by
  # file; a set shows this tag as built, art from the library by dbid.
  ```
  → rewritten: Kodi reads videos back by dbid and music videos by file; a set shows this tag as built.

## _show_info

- L1078:
  ```
  # no onload recorded the key: Kodi declined the item, so uncover the window
  ```
  → rewritten: No onload recorded the key, so Kodi declined the item: uncover the window.

## pvr_manager_back

- L1318:
  ```
  # WINDOW_DIALOG_PVR_CHANNEL_MANAGER
  ```
  → rewritten: 10604 is WINDOW_DIALOG_PVR_CHANNEL_MANAGER.

## mark_album

- L1351:
  ```
  # either way, not part-heard
  ```
  → rewritten: Either way the album is no longer part-heard.

## stop_rewatch

- L1363:
  ```
  # this action only
  ```
  → removed
- L1365:
  ```
  # only the item the last bar served
  ```
  → rewritten: Only the item the last bar served.
- L1368:
  ```
  # the menu item hides at once
  ```
  → rewritten: Cleared so the menu item hides at once.

## remove_broken_art

- L1433:
  ```
  # shows before seasons: a show's save rewrites its seasons' art as it was
  ```
  → rewritten: Shows before seasons, as a show's save rewrites its seasons' art as it was.
- L1449:
  ```
  # cancelled, or offline after the check
  ```
  → rewritten: Cancelled, or offline after the check.
- L1471:
  ```
  # a name this device alone can't resolve isn't gone: ask
  ```
  → rewritten: A name this device alone can't resolve isn't gone, so ask.
- L1479:
  ```
  # 32229 after the servers were declined
  ```
  → rewritten: Message 32229 shows after the servers were declined.

## search_backspace

- L1603:
  ```
  # back to back, unwaited then waited: almost always the same frame
  ```
  → rewritten: Back to back, unwaited then waited, they almost always land in the same frame.

## _ring_search

- L1657:
  ```
  # these actions' only
  ```
  → removed

## _mix_seed

- L1685:
  ```
  # not a guest spot on another's album, while they have one
  ```
  → rewritten: An artist's own songs, not guest spots on others' albums, while they have any.
- L1692:
  ```
  # else any song they're credited on, counted for them, not its album's lead
  ```
  → rewritten: Else any song they're credited on, counted for them, not its album's lead.
- L1697:
  ```
  # Ten, as Kodi breaks a play count tie by track number: for an artist hardly
  # played, five would be the same closing tracks every time
  ```
  → rewritten: Ten, as Kodi breaks a play-count tie by track number: five would repeat the same closing tracks.

## shuffle

- L1748:
  ```
  # none: Kodi starts nothing
  ```
  → rewritten: With no songs Kodi starts nothing.
- L1762:
  ```
  # nothing to play, so no start takes the mark
  ```
  → rewritten: Nothing to play, so no start takes the mark.

## start_mix

- L1787:
  ```
  # None: the genre left the library since its item or card loaded
  ```
  → rewritten: None when the genre left the library since its item or card loaded.
- L1790:
  ```
  # play first; the similar artists are looked up after
  ```
  → rewritten: Play first; the similar artists are looked up after.
- L1791:
  ```
  # the genre alone, drawn afresh each time
  ```
  → rewritten: The genre alone, drawn afresh each time.
- L1793:
  ```
  # the card's list, kept or stale, so it plays what the card names
  ```
  → rewritten: The card's list, kept or stale, so it plays what the card names.
- L1795:
  ```
  # none: Kodi starts nothing
  ```
  → rewritten: With no songs Kodi starts nothing.
- L1797:
  ```
  # the Endless queue reads them from the playing song to keep to them
  ```
  → rewritten: The Endless queue reads these genres from the playing song to keep to them.
- L1815:
  ```
  # an artist's own, as its top song may be on a collaboration; album artists
  # alone, as a mix plays an artist's own albums
  ```
  → rewritten: Album artists alone, as a mix plays an artist's own albums and a top song may be a collaboration.
- L1820:
  ```
  # a song with no artist ids
  ```
  → rewritten: A song with no artist ids.

## chapter_focus

- L1879:
  ```
  # The upper bound is for a stop while the script starts: no chapters, n stays
  ```
  → rewritten: The upper bound covers a stop while the script starts, when there are no chapters.

## player_stream

- L1902:
  ```
  # Kodi reopens and seeks even for the same stream
  ```
  → rewritten: Skip a lone stream, as Kodi reopens and seeks even for the same one.
- L1906:
  ```
  # A selected forced subtitle, shown or hidden, follows the new audio language
  # unseen (and may show); Kodi caches the subtitle index for 1 s
  ```
  → rewritten: A selected forced subtitle follows the new audio language; Kodi caches the subtitle index for 1 s.
- L1925:
  ```
  # Kodi's hidden stream: selecting it again reopens it and drops the lines read
  # ahead (its players queue up to 8 s), so it would stay blank that long
  ```
  → rewritten: Reselecting Kodi's hidden stream drops the lines read ahead (up to 8 s), so just show it.
- L1929:
  ```
  # also shows subtitles
  ```
  → rewritten: Setting a stream also shows subtitles.

## size_identity

- L1992:
  ```
  # this action only
  ```
  → removed

## waveform_background

- L2157:
  ```
  # One removed or disabled since can't run: none, as Kodi would have it
  ```
  → rewritten: One removed or disabled since can't run, so restore none, as Kodi would.
- L2177:
  ```
  # Kodi asks first
  ```
  → rewritten: Kodi asks the user first.
- L2178:
  ```
  # Polled, as wait=True holds the GIL through the question: done once it is
  # enabled, or Kodi's questions (a master lock's code first) and download have
  # been gone for 2 s
  ```
  → rewritten: Polled, as wait=True holds the GIL through Kodi's question: done once enabled or its dialogs are gone for 2 s.

## X3 (window-id names)

### `pvr_manager_back`

  ```
  # 10604 is WINDOW_DIALOG_PVR_CHANNEL_MANAGER.
  ```
  → removed: the id is now `PVR_CHANNEL_MANAGER` (shared/utilities.py).

## R3 (re-cut)

Line numbers are main at 1ca431b.

### (module)

- L101:
  ```
  # 250 points a line is the calmest without resampling; Waveform doesn't blend, so lines
  # are ghosted and there is no fill.
  ```
  → rewritten: 250 points a line is calmest unresampled; Waveform can't blend: lines ghost, no fill.
- L1145:
  ```
  # The broadcast fields the smart select reads, besides label and title (masked when
  # parental locked).
  ```
  → rewritten: Broadcast fields the smart select reads besides label and title (masked if locked).

### art_details_refresh

- L195:
  ```
  # With a queue busy do nothing, as each press runs its own script that would only
  # give up.
  ```
  → rewritten: With a queue busy do nothing: each press runs its own script, which would give up.

### art_save

- L257:
  ```
  # Kodi's browser returns its start folder on a cancel, so a cancel goes on
  # to the keyboard.
  ```
  → rewritten: A cancelled browse returns Kodi's start folder: go on to the keyboard.
- L274:
  ```
  # In the artist's folder any title of the work counts; Save to… tests only its
  # own name.
  ```
  → rewritten: In the artist's folder any title of the work counts; Save to… tests its name.
- L288:
  ```
  # Looked up by the path as the slideshow names it (no user details), as its serve
  # reads it.
  ```
  → rewritten: Keyed by the slideshow's path (no user details), as its serve reads it.

### clear_art

- L408:
  ```
  # the items Kodi's Artists or Albums node lists, which its refresh-all fills again
  ```
  → rewritten: The items Kodi's Artists or Albums node lists, which its refresh-all fills again.

### rails_reset

- L519:
  ```
  # A close, or a hop's reopen on another item, ends the run
  ```
  → rewritten: A close, or a hop's reopen on another item, ends the run.
- L522:
  ```
  # Conditions read the topmost modal dialog: under a menu or busy, wait
  ```
  → rewritten: Conditions read the topmost modal dialog: under a menu or busy, wait.

### delete_orphans

- L559:
  ```
  # A live editor's close-time diff sees these deletions and rebuilds once; a
  # reload here lands under it.
  ```
  → rewritten: The live editor's close-time diff sees these; a reload now lands under it.

### dialog_textviewer

- L577:
  ```
  # empty once the dialog has closed: the viewer would keep its last text
  ```
  → rewritten: Empty once the dialog has closed, when the viewer would keep its last text.

### dynamic_settings_window

- L646:
  ```
  # Forward to a recorded exit target, else back out of a live host, before the
  # rebuild reload re-fires its onload.
  ```
  → rewritten: Leave the host before the rebuild's reload re-fires its onload.
- L650:
  ```
  # doModal returns about 200 ms before the dialog is gone, and until then
  # builtins address it.
  ```
  → rewritten: doModal returns 200 ms early; builtins address the dialog till it's gone.
- L668:
  ```
  # Only the outermost editor rebuilds; nested ones leave it to the enclosing
  # editor's close.
  ```
  → rewritten: Only the outermost editor rebuilds; nested ones leave it to their parent.
- L679:
  ```
  # A stuck active_editor_name makes later sessions look nested; it goes last, as
  # it reopens the host's onload gate.
  ```
  → rewritten: active_editor_name goes last, as it reopens the host's onload gate.
- L686:
  ```
  # Decided after the restores, as a host may have skipped its onload while the gate
  # was closed.
  ```
  → rewritten: After the restores, as a host may have skipped its onload while the gate was shut.

### play_album_resume

- L767:
  ```
  # Kodi's video resume menu (ChoosePlayOrResume): the resume point, then Play
  # from beginning.
  ```
  → rewritten: Kodi's resume menu (ChoosePlayOrResume): resume, then Play from beginning.

### play_trailer

- L903:
  ```
  # Read here, out of RunScript's and the parser's decoding, and as a pair; an empty
  # read keeps both as passed.
  ```
  → rewritten: Read as a pair, clear of RunScript and parser decoding; an empty read keeps both.
- L911:
  ```
  # Kodi offers to install a disabled plugin's add-on over the view, so only a press
  # may ask that.
  ```
  → rewritten: A disabled plugin needs a press: Kodi offers to install its add-on over the view.
- L927:
  ```
  # A dialog opened after the skin's gate passed: unstamp the item so its next
  # focus asks again.
  ```
  → rewritten: A dialog opened after the gate: unstamp the item so its next focus asks again.

### focus

- L1006:
  ```
  # The interpreter start can outlast a key press: a late call moves nothing
  ```
  → rewritten: The interpreter start can outlast a key press: a late call moves nothing.
- L1012:
  ```
  # Waited for, so the check below sees a select that focused the target
  ```
  → rewritten: Waited for, so the check below sees a select that focused the target.
- L1023:
  ```
  # A row above can show or hide meanwhile: select again without focus, so a key's row
  # stands.
  ```
  → rewritten: Rows above may show or hide meanwhile: reselect unfocused so a key's row stands.

### _info_item

- L1060:
  ```
  # Kodi reads videos back by dbid and music videos by file; a set shows this tag as
  # built.
  ```
  → rewritten: Kodi reads videos by dbid and music videos by file; a set shows this tag as built.

### stop_rewatch

- L1377:
  ```
  # Only the item the last bar served.
  ```
  → removed

### remove_broken_art

- L1495:
  ```
  # Message 32229 shows after the servers were declined.
  ```
  → removed

### search_backspace

- L1612:
  ```
  # escaped as windows/browse.py _paramify: SplitParams reads \" and \\
  ```
  → rewritten: Escaped as windows/browse.py _paramify does: SplitParams reads \" and \\.
- L1622:
  ```
  # Back to back, unwaited then waited, they almost always land in the same
  # frame.
  ```
  → rewritten: Unwaited then waited, back to back, they almost always land in one frame.

### _mix_seed

- L1718:
  ```
  # Ten, as Kodi breaks a play-count tie by track number: five would repeat the
  # same closing tracks.
  ```
  → rewritten: Ten, as Kodi breaks play-count ties by track: five repeat closing tracks.

### start_mix

- L1815:
  ```
  # The genre alone, drawn afresh each time.
  ```
  → removed
- L1818:
  ```
  # The card's list, kept or stale, so it plays what the card names.
  ```
  → moved into the block below, unchanged
- L1824:
  ```
  # The Endless queue reads these genres from the playing song to keep to
  # them.
  ```
  → rewritten: The Endless queue keeps to these genres, read from the playing song.
- L1843:
  ```
  # Album artists alone, as a mix plays an artist's own albums and a top song may be a
  # collaboration.
  ```
  → rewritten: Album artists only: a mix plays their albums; a top song may be a collaboration.
- L1848:
  ```
  # A song with no artist ids.
  ```
  → removed

### chapter_focus

- L1905:
  ```
  # Kodi drops the pair of a chapter at 0, so the pairs belong to the last chapters
  ```
  → rewritten: Kodi drops the pair of a chapter at 0, so the pairs belong to the last chapters.

### player_stream

- L1937:
  ```
  # A selected forced subtitle follows the new audio language; Kodi caches the
  # subtitle index for 1 s.
  ```
  → rewritten: A forced subtitle follows the audio language; Kodi caches its index for 1 s.
- L1943:
  ```
  # The next language's stream after the one showing; the first if none is
  ```
  → rewritten: The next language's stream after the one showing, or the first if none is.
- L1956:
  ```
  # Reselecting Kodi's hidden stream drops the lines read ahead (up to 8 s), so
  # just show it.
  ```
  → rewritten: Reselecting a hidden stream drops its read-ahead (up to 8 s), so just show it.

### waveform_background

- L2230:
  ```
  # Declined or not offered: the skin keeps its usual layers
  ```
  → rewritten: Declined or not offered: the skin keeps its usual layers.
