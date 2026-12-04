# Comments removed or rewritten: `resources/lib/service/player.py`

Copied verbatim by cleanup batch H4; line numbers are main at eff1e56. Deleted in F1.


## (module)

- L48:
  ```
  # No modal (9999) or a busy dialog (10138, 10160): a trailer resolve shows one.
  ```
  → rewritten: No modal (9999) or a busy dialog (10138, 10160), as a trailer resolve shows one.
- L50:
  ```
  # The endless queue: on, and Kodi isn't refilling or looping the queue itself
  ```
  → rewritten: The endless queue: on, and Kodi isn't refilling or looping the queue itself.
- L54:
  ```
  # it grows once fewer songs than this follow the playing one
  ```
  → rewritten: It grows once fewer songs than this follow the playing one.
- L55:
  ```
  # songs it adds then
  ```
  → rewritten: Songs added each time.

## PlayerMonitor.__init__

- L161:
  ```
  # the playing library song: (id, play count at its start)
  ```
  → rewritten: The playing library song: (id, play count at its start).
- L165:
  ```
  # (queue key, mark) taken at a start, until AV
  ```
  → rewritten: (queue key, mark) taken at a start, until its AV start.
- L166:
  ```
  # the flight's path, from its start until its AV start
  ```
  → rewritten: The flight's path, from its start until its AV start.
- L167:
  ```
  # the user's media dropped one: full screen it
  ```
  → rewritten: The user's media dropped a flight, so it goes full screen.
- L168:
  ```
  # a hung flight was cancelled: start the next
  ```
  → rewritten: A hung flight was cancelled, so the next one starts.
- L169:
  ```
  # the last seek's time; 0 clears one left by a restart
  ```
  → rewritten: The last seek's time; 0 clears one left by a restart.
- L170:
  ```
  # the file Play next queued after this episode
  ```
  → rewritten: The file Play next queued after this episode.
- L171:
  ```
  # the open game OSD's blur is published
  ```
  → rewritten: The open game OSD's blur is published.
- L172:
  ```
  # the playing video's skip segments
  ```
  → removed
- L173:
  ```
  # The playing song's lyrics; None not looked up, False until its AV start
  ```
  → rewritten: The playing song's lyrics: None if not looked up, False until its AV start.
- L175:
  ```
  # Made here, on the service thread: a Monitor hears Kodi's abort only if it
  # exists when Kodi signals it, so a lyrics request's thread asks this one
  ```
  → rewritten: A Monitor hears Kodi's abort only if it exists then, so lyrics threads ask this one.
- L178:
  ```
  # files started: a lookup lands only for its own file
  ```
  → rewritten: Files started; a lookup lands only for its own file.
- L179:
  ```
  # music queue key, its song ids
  ```
  → rewritten: The music queue's key and its song ids.
- L180:
  ```
  # the endless queue is fetching its next songs
  ```
  → rewritten: The endless queue is fetching its next songs.
- L181:
  ```
  # (queue key, album id), queue is the album
  ```
  → rewritten: The queue key and whether that queue is one album.
- L185:
  ```
  # entered mid-playback: no start label
  ```
  → rewritten: Entered mid-playback, so no start label.

## PlayerMonitor.release

- L193:
  ```
  # Rewind first, as the watchdog does, so the stop saves no watched state
  ```
  → rewritten: Rewind first, as the watchdog does, so the stop saves no watched state.
- L198:
  ```
  # still opening: no video to rewind yet
  ```
  → rewritten: Still opening, so there's no video to rewind yet.
- L199:
  ```
  # it will never land now
  ```
  → rewritten: It will never land now.
- L206:
  ```
  # a flight still out is stopped when it lands
  ```
  → rewritten: A flight still out is stopped when it lands.

## PlayerMonitor.onAVStarted

- L217:
  ```
  # The user's media, started inside the flight's wait (onPlayBackStarted)
  ```
  → rewritten: The user's media, started inside the flight's wait (onPlayBackStarted).
- L219:
  ```
  # A game opens full screen in its own window, and counts as video too
  ```
  → rewritten: A game opens full screen in its own window, and counts as video too.
- L225:
  ```
  # took the flight's windowed start
  ```
  → rewritten: It took the flight's windowed start.
- L226:
  ```
  # first: a game has video and audio too
  ```
  → rewritten: First, as a game has video and audio too.
- L231:
  ```
  # Not a trailer: any leftover trailer state was superseded by a
  # real video — clear it and take the normal video path.
  ```
  → removed

## PlayerMonitor.onPlayBackStarted

- L245:
  ```
  # Next or a new item sends no stop
  ```
  → rewritten: Next or a new item sends no stop.
- L247:
  ```
  # the last file's
  ```
  → removed
- L249:
  ```
  # the last song's stay up until this one's AV start
  ```
  → rewritten: The last song's lyrics stay up until this one's AV start.
- L262:
  ```
  # the user's media supersedes the request
  ```
  → rewritten: The user's media supersedes the request.
- L263:
  ```
  # Ends the busy dialog's wait; Kodi stalls until the script stops
  ```
  → rewritten: Ends the busy dialog's wait; Kodi stalls until the script stops.

## PlayerMonitor.watch_segments

- L327:
  ```
  # stopped since isPlayingVideo
  ```
  → rewritten: Stopped since isPlayingVideo.

## PlayerMonitor.watch_lyrics

- L349:
  ```
  # stopped since isPlayingAudio
  ```
  → rewritten: Stopped since isPlayingAudio.

## PlayerMonitor.onPlayBackError

- L379:
  ```
  # else _cleanup hands on to request
  ```
  → rewritten: Otherwise _cleanup hands on to request.

## PlayerMonitor._handle_game_start

- L386:
  ```
  # the last episode's: Play next has nothing to drop
  ```
  → rewritten: The last episode's; Play next has nothing to drop.
- L387:
  ```
  # An OSD up at the start (Kodi's own, at launch) opens for this game
  ```
  → rewritten: An OSD up at the start (Kodi's own, at launch) opens for this game.
- L391:
  ```
  # stopped since the AV start
  ```
  → rewritten: Stopped since the AV start.
- L394:
  ```
  # Published empty, so a stop clears what the OSD's opening writes later
  ```
  → rewritten: Published empty, so a stop clears what the OSD's opening writes later.
- L396:
  ```
  # a song's, kept up to this start
  ```
  → rewritten: A song's lyrics stay up until this start.

## PlayerMonitor.watch_game_osd

- L409:
  ```
  # no picture yet, or Kodi is still writing it
  ```
  → rewritten: No picture yet, or Kodi is still writing it.

## PlayerMonitor._handle_video_start

- L420:
  ```
  # read together: a stop since the AV start raises; its queued stop clears
  ```
  → rewritten: Read together: a stop since the AV start raises; its queued stop clears.
- L427:
  ```
  # Always published, so stop clears what actions write later; with no lang
  # here it is never missing until the skin's player_stream_refresh passes one
  ```
  → rewritten: Always published, so a stop clears later writes; player_stream_refresh passes lang.
- L432:
  ```
  # the skin's video_start timer clears it
  ```
  → rewritten: The skin's video_start timer clears it.
- L436:
  ```
  # what TheIntroDB is asked by: a film, or a show's id
  ```
  → rewritten: What TheIntroDB is asked by: a film, or a show's id.
- L471:
  ```
  # a song's, kept up to this start
  ```
  → rewritten: A song's lyrics stay up until this start.
- L473:
  ```
  # Next with either up
  ```
  → rewritten: Next with either window up.
- L476:
  ```
  # after the props: a lookup's wait never holds them back
  ```
  → rewritten: After the props, so a lookup's wait never holds them back.
- L477:
  ```
  # The lookup's queue wait runs callbacks queued meanwhile, a next file's
  # start among them: the answer lands only if no other file started
  ```
  → rewritten: The lookup's wait runs queued callbacks: land only if no other file started.

## PlayerMonitor._identity

- L500:
  ```
  # VideoPlayer.Title: tag, else label, else file name
  ```
  → rewritten: As VideoPlayer.Title reads: tag, else label, else file name.
- L502:
  ```
  # A .strm or playlist entry plays its target, titled by that file's name
  ```
  → rewritten: A .strm or playlist entry plays its target, titled by that file's name.
- L504:
  ```
  # stopped since the AV start
  ```
  → rewritten: Stopped since the AV start.

## PlayerMonitor._picks

- L548:
  ```
  # Kodi split them on its item separator: a "/" inside one stays whole
  ```
  → rewritten: Kodi split them on its item separator; a "/" inside one stays whole.

## PlayerMonitor._handle_audio_start

- L565:
  ```
  # a stop since isPlayingAudio raises; its queued stop clears
  ```
  → rewritten: A stop since isPlayingAudio raises, and its queued stop clears.
- L569:
  ```
  # As the skin reads it, the tag's or else the label: the skin matches the two
  ```
  → rewritten: As the skin reads it, the tag's or else the label's, so the two match.
- L601:
  ```
  # last: the sign that the two are this song's
  ```
  → rewritten: Last, as the sign that these are this song's.
- L609:
  ```
  # Before the queue grows, which may wait on ListenBrainz
  ```
  → rewritten: Before the queue grows, which may wait on ListenBrainz.
- L612:
  ```
  # the last song's, if the setting went off since its pass
  ```
  → rewritten: The last song's, if the setting went off since its pass.
- L619:
  ```
  # Player.GetItem answered
  ```
  → removed
- L625:
  ```
  # stopped since isPlayingAudio
  ```
  → rewritten: Stopped since isPlayingAudio.
- L628:
  ```
  # the next song published its own while the queue grew
  ```
  → rewritten: The next song published its own while the queue grew.
- L629:
  ```
  # The lookup asked for the next song then: ask again only for a new one
  ```
  → rewritten: The lookup asked for the next song then; ask again only for a new one.
- L632:
  ```
  # The album path compared the queue before it grew
  ```
  → rewritten: The album path compared the queue before it grew.

## PlayerMonitor._album_path

- L646:
  ```
  # The album is read once per album in a queue
  ```
  → rewritten: The album is read once per album in a queue.
- L652:
  ```
  # else a single's songs are left out
  ```
  → rewritten: Otherwise a single's songs are left out.
- L657:
  ```
  # Not musicdb://albums/<id>/: a two-disc album lists its discs, folders a
  # dialog's rail can't open
  ```
  → rewritten: Not musicdb://albums/<id>/: a two-disc album lists its discs, which a rail can't open.

## PlayerMonitor._extend_queue

- L687:
  ```
  # -1 unless playing from the music queue (a song played alone is a queue of 1)
  ```
  → rewritten: -1 unless playing from the music queue (a song played alone is a queue of 1).
- L703:
  ```
  # A genre or daily mix's songs carry its genres (JSON), and so do their growths
  ```
  → rewritten: A genre or daily mix's songs carry its genres (JSON), and so do their growths.
- L705:
  ```
  # a ListenBrainz wait runs queued callbacks: a skip's onAVStarted can land here
  ```
  → rewritten: A ListenBrainz wait runs queued callbacks: a skip's onAVStarted can land here.
- L711:
  ```
  # a song with no artist ids
  ```
  → rewritten: A song with no artist ids.
- L717:
  ```
  # Another queue started while it drew (a mix, an album): it isn't this one's
  ```
  → rewritten: Another queue started meanwhile (a mix, an album), so these aren't its songs.
- L723:
  ```
  # A Python add sends no GUI_MSG_PLAYLIST_CHANGED, as Kodi's own add does
  ```
  → rewritten: A Python add sends no GUI_MSG_PLAYLIST_CHANGED, unlike Kodi's own add.
- L725:
  ```
  # The same queue, grown: keep its reads, and speed dial must not count it new
  ```
  → rewritten: The same queue, grown: keep its reads, and speed dial mustn't count it as new.

## PlayerMonitor._record_speed_dial

- L740:
  ```
  # A held mark is for the queue its play started: not another queue, nor a file
  # played alone (PlayMedia leaves the queue in place, its position -1)
  ```
  → rewritten: A held mark is for its own queue only, not another nor a file played alone (-1).

## PlayerMonitor._land

- L797:
  ```
  # left, or given up on: nobody wants it
  ```
  → rewritten: Left, or given up on: nobody wants it.
- L802:
  ```
  # a later rest's request: this one makes way
  ```
  → rewritten: A later rest's request: this one makes way.

## PlayerMonitor._pause_session

- L845:
  ```
  # 1 = video player
  ```
  → rewritten: Player 1 is the video player.

## PlayerMonitor.watch_trailer_session

- L861:
  ```
  # Full screen would freeze on a paused frame: rewind, then stop
  ```
  → rewritten: Full screen would freeze on a paused frame: rewind, then stop.
- L865:
  ```
  # stopped during the pause
  ```
  → rewritten: Stopped during the pause.
- L874:
  ```
  # Swallowed skin pause (queued toggles cancelling out)
  ```
  → rewritten: A swallowed skin pause (queued toggles cancelling out).
- L879:
  ```
  # stopped since _is_trailer_playback
  ```
  → rewritten: Stopped since _is_trailer_playback.
- L882:
  ```
  # a reap or a replacing trailer closes it here
  ```
  → rewritten: A reap or a replacing trailer closes it here.

## PlayerMonitor._watch_flight

- L903:
  ```
  # held a poll, so nothing starts inside the hung wait
  ```
  → rewritten: Held a poll, so nothing starts inside the hung wait.
- L910:
  ```
  # ends the busy dialog's wait
  ```
  → rewritten: Ends the busy dialog's wait.

## PlayerMonitor._trailer_ending

- L965:
  ```
  # stopped since _is_trailer_playback
  ```
  → rewritten: Stopped since _is_trailer_playback.

## PlayerMonitor._cleanup

- L983:
  ```
  # the last file's jump
  ```
  → rewritten: Clears the last file's jump.
- L992:
  ```
  # the flight stopped before its AV start
  ```
  → rewritten: The flight stopped before its AV start.
- L995:
  ```
  # A pending state belongs to a newer request that superseded the
  # playback this stop event is for — leave its props intact.
  ```
  → rewritten: A pending state belongs to a newer request, so leave its props intact.
