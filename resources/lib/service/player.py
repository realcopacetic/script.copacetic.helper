# author: realcopacetic

"""
The player monitor: publishes the playing item's properties, runs trailer
flights, the endless music queue, skip segments, lyrics and Play next.
Made by service/monitor.py.
"""

import json
import random
import time
from contextlib import suppress
from functools import cached_property
from typing import Any, Callable
from urllib.parse import quote

from xbmc import PLAYLIST_MUSIC, InfoTagVideo, Monitor, Player, PlayList
from xbmcgui import getCurrentWindowDialogId

from resources.lib.art.editor import ImageEditor
from resources.lib.shared.helpers import IDENTITY_LOGO_BOX, INFO_LOGO_BOX, size_identity
from resources.lib.plugin.opts import ArtOpts
from resources.lib.service import games, lyrics, playnext, segments
from resources.lib.service.trailer import (
    TrailerZoomController,
    enter_fullscreen,
    start_flight,
    trailer_source,
)
from resources.lib.shared import logger as log
from resources.lib.shared.mix import genre_rule, lead_id, mix_songs
from resources.lib.shared.speed_dial import (
    SpeedDial,
    clear_properties,
    queue_source,
    take_source,
)
from resources.lib.shared.streams import player_streams, subtitle_status
from resources.lib.shared.utilities import (
    add_songs,
    condition,
    file_clean_name,
    infolabel,
    json_call,
    parse_bool,
    session_salt,
    song_version,
    split_random,
    to_float,
    to_int,
    window_property,
)

# No modal (9999) or a busy dialog (10138, 10160), as a trailer resolve shows one.
_NO_MODAL_OR_BUSY = frozenset({9999, 10138, 10160})
# The endless queue: on, and Kodi isn't refilling or looping the queue itself.
ENDLESS_QUEUE = (
    "Skin.HasSetting(endless_queue) + !MusicPartyMode.Enabled + !Playlist.IsRepeat"
)
# It grows once fewer songs than this follow the playing one.
QUEUE_LOW = 10
# Songs added each time.
QUEUE_GROWTH = 10


def _videodb_path(path: str, rules: list[dict], **xsp: Any) -> str:
    """
    A videodb URL filtered by a smart playlist, its JSON quoted so a name's "&" or
    "#" can't cut the URL.

    :param path: The videodb node, with or without options.
    :param rules: Filter rules, ANDed.
    :param xsp: The playlist's other fields: type, and order or limit if wanted.
    :return: The URL.
    """
    query = json.dumps(xsp | {"rules": {"and": rules}}, ensure_ascii=False)
    return f"{path}{'&' if '?' in path else '?'}xsp={quote(query, safe='')}"


def _not_file(file: str) -> dict:
    """
    The smart playlist rule that leaves out a library file, by the filename field's
    value: the whole path for a stack, archive or plugin, else the name.

    :param file: The item's library file.
    :return: The rule.
    """
    whole = file.lower().startswith(("stack://", "rar://", "zip://", "plugin://"))
    name = file if whole else file.replace("\\", "/").rsplit("/", 1)[-1]
    return {"field": "filename", "operator": "isnot", "value": name}


def _episode_paths(tvshowid: int, season: int, episode: int, other: dict) -> dict:
    """
    A library episode's rails: its next 20 in season and episode order, into the
    next season, and its season's unwatched; none for a special.

    :param tvshowid: Library TV show id.
    :param season: The episode's season.
    :param episode: The episode's number.
    :param other: The rule that leaves out the playing file (its other parts too).
    :return: player_next_path and player_season_path, or nothing.
    """
    if season < 1:
        return {}
    show, order = f"videodb://tvshows/titles/{tvshowid}", {"method": "episode"}
    later = {
        "or": [
            {"field": "season", "operator": "greaterthan", "value": str(season)},
            {
                "and": [
                    {"field": "season", "operator": "is", "value": str(season)},
                    {
                        "field": "episode",
                        "operator": "greaterthan",
                        "value": str(episode),
                    },
                ]
            },
        ]
    }
    unwatched = {"field": "playcount", "operator": "is", "value": "0"}
    return {
        "player_next_path": _videodb_path(
            f"{show}/-1/", [other, later], type="episodes", order=order, limit=20
        ),
        "player_season_path": _videodb_path(
            f"{show}/{season}/", [other, unwatched], type="episodes", order=order
        ),
    }


def _queue_key(playlist: PlayList) -> tuple[int, str] | None:
    """
    Tells one music queue from another: its size and first path.

    :param playlist: The music playlist.
    :return: (size, first path), or None while it is empty.
    """
    return (playlist.size(), playlist[0].getPath()) if playlist.size() else None


def _publish_seek(offset: str = "", chapter: str = "") -> None:
    """
    Publish the last seek: its jump, or the chapter a chapter jump went to.
    Empty clears.

    :param offset: The jump, signed as Player.SeekOffset is (+10:00).
    :param chapter: The chapter number a chapter jump went to.
    """
    window_property("player_seek_offset", value=offset)
    window_property("player_seek_chapter", value=chapter)


class PlayerMonitor(Player):
    """
    Player monitor for operations to be performed on playback start/stop.
    """

    def __init__(self, song_closed: Callable[[int, int | None], None]) -> None:
        """
        Initialise player monitor and helpers; publish the speed dial pins and,
        when the skin is entered mid-playback, the playing file's properties.

        :param song_closed: Takes a closed library song's id and start play count.
        """
        super().__init__()
        self._song_closed = song_closed
        # The playing library song: (id, play count at its start).
        self._song = None
        self.zoom = TrailerZoomController()
        self._published = set()
        self._dial_queue = None
        # (queue key, mark) taken at a start, until its AV start.
        self._dial_source = False
        # The flight's path, from its start until its AV start.
        self._landed = None
        # The user's media dropped a flight, so it goes full screen.
        self._dropped_flight = False
        # A hung flight was cancelled, so the next one starts.
        self._resume_waiting = False
        # The last seek's time; 0 clears one left by a restart.
        self._seek_at = 0.0
        # The file Play next queued after this episode.
        self._successor = ""
        # The open game OSD's blur is published.
        self._game_osd = False
        self._segments = None
        # The playing song's lyrics: None if not looked up, False until its AV start.
        self._lyrics = None
        # A Monitor hears Kodi's abort only if it
        # exists then, so lyrics threads ask this one.
        self._monitor = Monitor()
        # Files started; a lookup lands only for its own file.
        self._starts = 0
        # The music queue's key and its song ids.
        self._queue_songs = (None, set())
        # The endless queue is fetching its next songs.
        self._growing = False
        # The queue key and whether that queue is one album.
        self._album_queue = (None, False)
        SpeedDial().publish()
        if self.isPlaying():
            self.onAVStarted()
            # Entered mid-playback, so no start label.
            window_property("player_start")

    def release(self) -> None:
        """
        Undo what the monitor published, before the service drops it: stop a
        trailer it still holds, clear player, trailer and speed dial properties.
        """
        if self._is_trailer_playback():
            # Rewind first, as the watchdog does, so the stop saves no watched state.
            self._pause_session()
            self.seekTime(0)
            log.execute("PlayerControl(Stop)")
        elif self._landed and infolabel("Player.Filenameandpath") == self._landed:
            # Still opening, so there's no video to rewind yet.
            log.execute("PlayerControl(Stop)")
        # It will never land now.
        if self._landed:
            window_property("trailer_flight")
        self._publish({})
        _publish_seek()
        self._segments = self._lyrics = None
        segments.clear()
        lyrics.clear()
        # A flight still out is stopped when it lands.
        self._clear_trailer_props()
        clear_properties()

    def onAVStarted(self) -> None:
        """Handle playback start events for video and audio."""
        path = infolabel("Player.Filenameandpath")
        if path == self._landed:
            self._landed = None
            self._land(path)
            return
        if self._dropped_flight:
            # The user's media, started inside the flight's wait (onPlayBackStarted).
            self._dropped_flight = False
            # A game opens full screen in its own window, and counts as video too.
            if (
                self.isPlayingVideo()
                and not self.isPlayingGame()
                and not condition("Window.IsActive(fullscreenvideo)")
            ):
                # It took the flight's windowed start.
                log.execute("Action(FullScreen)")
        # First, as a game has video and audio too.
        if self.isPlayingGame():
            self._clear_trailer_props()
            self._handle_game_start()
            return
        if self.isPlayingVideo():
            self._clear_trailer_props()
            self._handle_video_start()
            return
        if self.isPlayingAudio():
            self._handle_audio_start()

    def onPlayBackStarted(self) -> None:
        """
        Hold a new speed dial mark with its queue, for that queue's AV start.
        The trailer flight's own start is ours from its first frame; other media
        started inside its wait drops it, or Kodi plays the trailer in its place.
        """
        # Next or a new item sends no stop.
        _publish_seek()
        self._close_song()
        self._segments, self._starts = None, self._starts + 1
        segments.clear()
        # The last song's lyrics stay up until this one's AV start.
        self._lyrics = False
        if (source := take_source()) is not False:
            self._dial_source = (_queue_key(PlayList(PLAYLIST_MUSIC)), source)
        if not (flight := infolabel("Window(home).Property(trailer_flight)")):
            return
        if (path := infolabel("Player.Filenameandpath")) == flight:
            self._landed = path
            window_property("trailer_file", value=path)
            return
        window_property("trailer_flight")
        self._landed = None
        self._resume_waiting = False
        self._dropped_flight = True
        # The user's media supersedes the request.
        self._clear_trailer_props()
        # Ends the busy dialog's wait; Kodi stalls until the script stops.
        log.execute("Action(Back,busydialog)")

    def onPlayBackSeek(self, target: int, offset: int) -> None:
        """
        Publish the jump as player_seek_offset, signed as Player.SeekOffset is
        (+10:00): handling the seek message usually resets that to 0 first.
        A chapter jump's player_seek_chapter goes.

        :param target: The time sought to, in ms.
        :param offset: The jump, in ms.
        """
        minutes, seconds = divmod(abs(offset) // 1000, 60)
        hours, minutes = divmod(minutes, 60)
        clock = ":".join(f"{p:02}" for p in (hours, minutes, seconds)[not hours :])
        sign = "-" if offset < 0 else "+"
        _publish_seek(offset=sign + clock if offset else "")
        self._seek_at = time.monotonic()

    def onPlayBackSeekChapter(self, chapter: int) -> None:
        """
        A chapter jump's offset isn't reliable: publish its chapter as
        player_seek_chapter in place of the last seek's jump.

        :param chapter: The chapter sought to.
        """
        _publish_seek(chapter=str(chapter))
        self._seek_at = time.monotonic()

    def onPlayBackSpeedChanged(self, speed: int) -> None:
        """
        A speed change counts as a seek with no jump: drop the last seek's.

        :param speed: The new playback speed.
        """
        _publish_seek()

    def expire_seek_offset(self) -> None:
        """
        Poller hook: drop the last jump or chapter 4 s after the seek, once Kodi's
        seek display is over, so a later seek with neither doesn't show it.
        """
        if (
            self._seek_at is not None
            and time.monotonic() - self._seek_at > 4
            and condition("!Player.HasPerformedSeek(4)")
        ):
            self._seek_at = None
            _publish_seek()

    def watch_playnext(self) -> None:
        """
        Poller hook: Play next switched off during an episode drops the successor
        it queued, so playback ends with the episode.
        """
        if self._successor and not condition(playnext.ENABLED):
            playnext.withdraw(self._successor)
            self._successor = ""

    def watch_segments(self) -> None:
        """Poller hook: publish the playing video's skip segment in play or next."""
        if self._segments and self.isPlayingVideo():
            try:
                now = self.getTime()
            except RuntimeError:
                # Stopped since isPlayingVideo.
                return
            self._segments.tick(now)

    def watch_lyrics(self) -> float:
        """
        Poller hook: follow the playing song's lyrics; the skin's lyrics setting
        turned on mid-song looks them up, turned off clears them.

        :return: Seconds to the poller's next pass: to the next line, at most 1.
        """
        if self._lyrics is False or not self.isPlayingAudio():
            return 1
        if not condition(lyrics.ENABLED):
            if self._lyrics:
                self._lyrics = None
                lyrics.clear()
            return 1
        if self._lyrics is None:
            self._lyrics = lyrics.lookup(self._monitor.abortRequested)
        try:
            now = self.getTime()
        except RuntimeError:
            # Stopped since isPlayingAudio.
            return 1
        return self._lyrics.tick(now)

    def onPlayBackStopped(self) -> None:
        """Clean up managed properties when playback is stopped by the user."""
        self._close_song()
        self._cleanup()

    def onPlayBackEnded(self) -> None:
        """Cleanup managed window properties when playback ends naturally."""
        self._close_song()
        self._cleanup()

    def _close_song(self) -> None:
        """
        A library song closed: Kodi saves its play count soon after (OnPlayerCloseFile)
        but announces it only for a musicdb:// play, so tell the service either way.
        """
        if song := self._song:
            self._song = None
            self._song_closed(*song)

    def onPlayBackError(self) -> None:
        """
        Clean up when requested playback fails and clear the refire stamp so the
        item can retry on its next focus; a failed flight that a newer request
        waited behind leaves that request's stamp.
        """
        request = infolabel("Window(home).Property(trailer_request)")
        # Otherwise _cleanup hands on to request.
        own = self._landed in (None, request)
        self._cleanup()
        if own:
            window_property("trailer_played_item")

    def _handle_game_start(self) -> None:
        """Publish a game's emulator and system on start, for the game pill."""
        # The last episode's; Play next has nothing to drop.
        self._successor = ""
        # An OSD up at the start (Kodi's own, at launch) opens for this game.
        self._game_osd = False
        try:
            client = self.getPlayingItem().getGameInfoTag().getGameClient()
        except RuntimeError:
            # Stopped since the AV start.
            return
        props = games.identity(client, infolabel("Player.Filenameandpath"))
        # Published empty, so a stop clears what the OSD's opening writes later.
        self._publish(props | {"player_game_blur": ""})
        # A song's lyrics stay up until this start.
        lyrics.clear()

    def watch_game_osd(self) -> None:
        """
        Poller hook: while the game OSD is open, publish the game's newest autosave
        picture, blurred, as player_game_blur, trying each poll until one is made;
        when it closes, clear it, so the next opening never shows the last scene.
        """
        is_open = condition("Window.IsActive(gameosd)")
        if is_open == self._game_osd:
            return
        path = infolabel("Player.Filenameandpath")
        blur = is_open and games.autosave_blur(self._image_editor, path)
        # No picture yet, or Kodi is still writing it.
        if is_open and not blur:
            return
        self._game_osd = is_open
        window_property("player_game_blur", value=blur)

    def _handle_video_start(self) -> None:
        """
        Publish video properties on start: the rails' paths (an episode's next and its
        season's; a set's name and other films), subtitle type, stream count, picks,
        identity; Play next's successor; then skip segments.
        """
        try:
            # Read together: a stop since the AV start raises; its queued stop clears.
            tag, total = self.getVideoInfoTag(), self.getTotalTime()
        except RuntimeError:
            return
        dbid = tag.getDbId()
        media_type = tag.getMediaType()
        path = infolabel("Player.Filenameandpath")
        # Always published, so a stop clears later
        # writes; player_stream_refresh passes lang.
        props = {
            "player_subtitle_kind": subtitle_status(*player_streams("subtitle")[:2]),
            "player_video_count": str(len(self.getAvailableVideoStreams())),
            # The skin's video_start timer clears it.
            "player_start": path,
        }
        props |= self._picks(tag) | self._identity(tag, path)
        self._successor = ""
        # What TheIntroDB is asked by: a film, or a show's id.
        library = ("movie", 0)

        if media_type == "episode" and dbid > 0:
            query = json_call(
                "VideoLibrary.GetEpisodeDetails",
                params={"properties": ["tvshowid", "file"], "episodeid": dbid},
                parent="now_playing_episode",
            )
            details = query.get("result", {}).get("episodedetails", {})
            if tvshowid := details.get("tvshowid"):
                library = ("tvshow", tvshowid, tag.getSeason(), tag.getEpisode())
                props |= _episode_paths(
                    tvshowid,
                    tag.getSeason(),
                    tag.getEpisode(),
                    _not_file(details["file"]),
                )
                self._successor = playnext.ensure_successor(dbid, tvshowid)

        elif media_type == "movie" and dbid > 0:
            query = json_call(
                "VideoLibrary.GetMovieDetails",
                params={"properties": ["setid", "set", "file"], "movieid": dbid},
                parent="now_playing_movie",
            )
            if details := query.get("result", {}).get("moviedetails", {}):
                library = ("movie", dbid)
            if setid := details.get("setid"):
                props["player_set"] = details["set"]
                props["player_set_path"] = _videodb_path(
                    f"videodb://movies/titles/?setid={setid}",
                    [_not_file(details["file"])],
                    type="movies",
                )
        self._publish(props)
        # A song's lyrics stay up until this start.
        lyrics.clear()
        size_identity("seekbar")
        # Next with either window up.
        for window in ("videoosd", "fullscreeninfo"):
            if condition(f"Window.IsVisible({window})"):
                size_identity(window)
        # After the props, so a lookup's wait never holds them back.
        segments.clear()
        # The lookup's wait runs queued callbacks: land only if no other file started.
        started = self._starts
        found = segments.lookup(total, *library)
        if started == self._starts:
            self._segments = found

    @cached_property
    def _image_editor(self) -> ImageEditor:
        """The artwork cache and processor, built on the first logo."""
        return ImageEditor()

    def _identity(self, tag: InfoTagVideo, path: str) -> dict[str, str]:
        """
        The identity lockup's logo, cropped, with its width in the lockup's box and its
        height in full-screen info's; for a file outside the library whose title is its
        file name, a clean name.

        :param tag: The playing video's info tag.
        :param path: The playing file.
        :return: player_clearlogo(_width, _height) and player_clean_* properties.
        """
        props = {}
        # As VideoPlayer.Title reads: tag, else label, else file name.
        if tag.getDbId() <= 0:
            title = infolabel("VideoPlayer.Title")
            # A .strm or playlist entry plays its target, titled by that file's name.
            names = file_clean_name(path, title)
            # Stopped since the AV start.
            with suppress(RuntimeError):
                names = names or file_clean_name(self.getPlayingFile(), title)
            props |= {f"player_clean_{k}": v for k, v in names.items()}
        logo = infolabel("VideoPlayer.Art(clearlogo)") or infolabel(
            "VideoPlayer.Art(tvshow.clearlogo)"
        )
        if not logo:
            return props
        art = self._image_editor.image_processor(
            jobs={"clearlogo": ("crop",)},
            art_opts={
                "clearlogo": ArtOpts.from_params(
                    {"clearlogo_url": logo, "clearlogo_crop": "true"}, "clearlogo"
                )
            },
        )
        box_w, box_h = IDENTITY_LOGO_BOX
        info_w, info_h = INFO_LOGO_BOX
        w, h = (to_int(art.get(f"clearlogo_{k}")) for k in ("width", "height"))
        return props | {
            "player_clearlogo": art.get("clearlogo") or logo,
            "player_clearlogo_width": str(
                min(box_w, round(box_h * w / h)) if h else box_w
            ),
            "player_clearlogo_height": str(
                min(info_h, round(info_w * h / w)) if w else info_h
            ),
        }

    @staticmethod
    def _picks(tag: InfoTagVideo) -> dict[str, str]:
        """
        player_genre_query (as the library names it), player_genre (cleaned) and
        player_director: one of each, picked once per video and Kodi session.

        :param tag: The playing video's info tag.
        :return: The picks, by property name; none for a missing field.
        """
        media_type = tag.getMediaType()
        rng = random.Random(
            f"{session_salt()}:{media_type}:{tag.getDbId()}:{tag.getTitle()}"
        )
        props = {}
        if genres := tag.getGenres():
            # Kodi split them on its item separator; a "/" inside one stays whole.
            props["player_genre_query"], props["player_genre"] = split_random(
                " / ".join(genres),
                rng=rng,
                separator=" / ",
                parts=media_type != "musicvideo",
            )
        if directors := tag.getDirectors():
            props["player_director"] = rng.choice(directors)
        return props

    def _handle_audio_start(self) -> None:
        """
        Publish music-related window properties on audio start, and lyrics: artists
        and their ids split into player_artist_1..3 and player_artistid_1..3; the
        title's name and version; the album's rail path; song id, genres.
        """
        try:
            # A stop since isPlayingAudio raises, and its queued stop clears.
            tag = self.getMusicInfoTag()
        except RuntimeError:
            return
        # As the skin reads it, the tag's or else the label's, so the two match.
        title = infolabel("MusicPlayer.Title")
        name, version = song_version(title)
        songid = tag.getDbId()
        query = json_call(
            "Player.GetItem",
            params={
                "playerid": 0,
                "properties": [
                    "albumartist",
                    "albumid",
                    "artist",
                    "artistid",
                    "genre",
                    "playcount",
                ],
            },
            parent="now_playing_song",
        )
        item = query.get("result", {}).get("item", {})
        self._song = (songid, item.get("playcount")) if songid > 0 else None
        artists = item.get("artist", [])
        artistids = item.get("artistid", [])
        self._publish(
            {
                "player_artist": tag.getArtist(),
                "player_albumartist": tag.getAlbumArtist(),
                "player_album": tag.getAlbum(),
                "player_albumid": str(item.get("albumid", "")),
                "player_songid": str(songid),
                "player_title_name": name,
                "player_title_version": version,
                # Last, as the sign that these are this song's.
                "player_title": title,
                "player_album_path": self._album_path(item.get("albumid", 0)),
                "player_disc": str(tag.getDisc()),
                "player_genres": " / ".join(tag.getGenres()),
            }
            | {f"player_artist_{i}": a for i, a in enumerate(artists[:3], 1)}
            | {f"player_artistid_{i}": str(a) for i, a in enumerate(artistids[:3], 1)}
        )
        # Before the queue grows, which may wait on ListenBrainz.
        if condition(lyrics.ENABLED):
            self._lyrics = lyrics.lookup(self._monitor.abortRequested)
        else:
            # The last song's, if the setting went off since its pass.
            self._lyrics = None
            lyrics.clear()
        queued = lyrics.song("MusicPlayer.offset(1).") if self._lyrics else None
        self._record_speed_dial(songid)
        if (
            songid > 0
            and item
            and condition(ENDLESS_QUEUE)
            and self._extend_queue(item | {"songid": songid})
        ):
            try:
                playing = self.isPlayingAudio() and self.getMusicInfoTag().getDbId()
            except RuntimeError:
                # Stopped since isPlayingAudio.
                return
            if playing != songid:
                # The next song published its own while the queue grew.
                return
            # The lookup asked for the next song then; ask again only for a new one.
            if queued and lyrics.song("MusicPlayer.offset(1).") != queued:
                lyrics.prefetch(self._monitor.abortRequested)
            # The album path compared the queue before it grew.
            album_path = self._album_path(item.get("albumid", 0))
            window_property("player_album_path", value=album_path)

    def _album_path(self, albumid: int) -> str:
        """
        The playing album's songs, every disc in one list, for its rail; empty
        outside the library or when the queue is exactly that album's songs.

        :param albumid: Library album id; 0 or less if none.
        :return: musicdb://songs/?albumid=<albumid>, or empty.
        """
        if albumid <= 0:
            return ""
        # The album is read once per album in a queue.
        queue = _queue_key(PlayList(PLAYLIST_MUSIC))
        if (key := (queue, albumid)) != self._album_queue[0]:
            album = json_call(
                "AudioLibrary.GetSongs",
                query_filter={"albumid": albumid},
                # Otherwise a single's songs are left out.
                params={"includesingles": True},
                parent="now_playing_album",
            )
            songs = {s["songid"] for s in album.get("result", {}).get("songs", [])}
            self._album_queue = (key, self._queue_ids() == songs)
        # Not musicdb://albums/<id>/: a two-disc album
        # lists its discs, which a rail can't open.
        return "" if self._album_queue[1] else f"musicdb://songs/?albumid={albumid}"

    def _queue_ids(self) -> set[int | None]:
        """
        The music queue's song ids, read once per queue (a long one costs a moment).

        :return: Its items' library ids; None for an item outside the library.
        """
        queue = _queue_key(PlayList(PLAYLIST_MUSIC))
        if queue != self._queue_songs[0]:
            items = json_call(
                "Playlist.GetItems",
                params={"playlistid": PLAYLIST_MUSIC},
                parent="now_playing_queue",
            )
            ids = {item.get("id") for item in items.get("result", {}).get("items", [])}
            self._queue_songs = (queue, ids)
        return self._queue_songs[1]

    def _extend_queue(self, song: dict) -> bool:
        """
        Endless queue: once fewer than QUEUE_LOW songs follow the playing one, append
        QUEUE_GROWTH from a mix seeded by it, none queued, kept to a genre mix's genre,
        each with ListItem.Property(added_from) naming its artists ("why this song").

        :param song: The playing song: songid, artist, artistid, albumartist, genre.
        :return: True when the queue grew.
        """
        # -1 unless playing from the music queue (a song played alone is a queue of 1).
        position = (
            json_call(
                "Player.GetProperties",
                params={"playerid": 0, "properties": ["position"]},
                parent="endless_queue",
            )
            .get("result", {})
            .get("position", -1)
        )
        playlist = PlayList(PLAYLIST_MUSIC)
        if self._growing or position < 0 or playlist.size() - position - 1 >= QUEUE_LOW:
            return False
        from resources.lib.plugin.music import artist_names, similar_artists

        queued, queue = self._queue_ids(), _queue_key(playlist)
        # A genre or daily mix's songs carry its genres (JSON), and so do their growths.
        genres = infolabel("MusicPlayer.Property(mix_genres)")
        # A ListenBrainz wait runs queued callbacks: a skip's onAVStarted can land here.
        self._growing = True
        try:
            if artistid := lead_id(song):
                owned = artist_names("endless_queue", album_artists=True)
                similar = similar_artists(artistid, "endless_queue", owned)
            else:
                # A song with no artist ids.
                similar = []
            keep = genre_rule(json.loads(genres)) if genres else None
            songs = mix_songs([song], QUEUE_GROWTH, queued, similar=similar, keep=keep)
        finally:
            self._growing = False
        # Another queue started meanwhile (a mix, an album), so these aren't its songs.
        if not songs or _queue_key(playlist) != queue:
            return False
        added_from = " / ".join(song["artist"])
        add_songs(playlist, songs, added_from=added_from, mix_genres=genres)
        if condition("Window.IsActive(musicplaylist)"):
            # A Python add sends no GUI_MSG_PLAYLIST_CHANGED, unlike Kodi's own add.
            log.execute("Container.Refresh")
        # The same queue, grown: keep its reads, and speed dial mustn't count it as new.
        self._dial_queue = _queue_key(playlist)
        self._queue_songs = (self._dial_queue, queued | {s["songid"] for s in songs})
        return True

    def _record_speed_dial(self, songid: int) -> None:
        """
        Records what playback started from: the source a helper action marked,
        else one inferred from the queue when a queue starts (not per track).

        :param songid: Library ID of the playing song; 0 or less if none.
        """
        held, self._dial_source = self._dial_source, False
        playlist = PlayList(PLAYLIST_MUSIC)
        position, queue = playlist.getposition(), _queue_key(playlist) or songid
        # A held mark is for its own queue only,
        # not another nor a file played alone (-1).
        source = held[1] if held and held[0] == queue and position >= 0 else False
        if source is False:
            advanced = queue == self._dial_queue and position > 0
            if advanced or songid <= 0:
                return
            source = queue_source(songid)
        self._dial_queue = queue
        if source:
            SpeedDial().played(source)

    def _publish(self, props: dict[str, str]) -> None:
        """
        Write the playing file's properties, then clear any the previous file set
        that this one doesn't, so a skip or playlist advance never blanks them.

        :param props: Property names and values for the playing file.
        """
        stale = self._published.difference(props)
        for key, value in props.items():
            window_property(key, value=value)
        for key in stale:
            window_property(key)
        self._published = set(props)

    def _trailer_is_stale(self) -> bool:
        """
        True when focus has left the controls or the item the trailer was
        requested for, or a modal other than the busy dialog covers it (focus is
        read in the topmost modal, so a dialog holding the focus ids keeps it).
        """
        ids = infolabel("Window(home).Property(trailer_focus_ids)")
        if ids and not condition(
            " | ".join(f"Control.HasFocus({i})" for i in ids.split(","))
        ):
            return True
        dialog = getCurrentWindowDialogId()
        if dialog not in _NO_MODAL_OR_BUSY and not ids:
            return True
        source = trailer_source()
        expected = infolabel("Window(home).Property(trailer_item)")
        if not (source and expected) or dialog != 9999:
            return False
        current = infolabel(f"{source}.Label")
        return bool(current) and current != expected

    def _land(self, path: str) -> None:
        """
        The flight has started: show it, park it or stop it, and start the
        request that waited behind it.

        :param path: The flight's file.
        """
        window_property("trailer_flight")
        self._resume_waiting = False
        if infolabel("Window(home).Property(trailer_state)") != "pending":
            # Left, or given up on: nobody wants it.
            log.execute("PlayerControl(Stop)")
            return
        waiting = infolabel("Window(home).Property(trailer_request)")
        if self._trailer_is_stale():
            self._orphan_trailer()
        elif waiting != path:
            # A later rest's request: this one makes way.
            self._pause_session()
            start_flight(waiting)
        elif parse_bool(infolabel("Window(home).Property(trailer_fullscreen)")):
            enter_fullscreen()
        else:
            window_property("trailer_state", value="playing")
            self.zoom.apply_zoom_if_needed()

    def _orphan_trailer(self) -> None:
        """
        Demote a stale or ending trailer to a paused, hidden orphan instead of
        stopping it; the watchdog rewinds it, then reaps it once the user settles.
        """
        self._pause_session()
        window_property("trailer_state", value="orphaned")

    def _clear_trailer_props(self) -> None:
        """
        Reset the trailer session to idle. A flight still resolving is kept: it
        is stopped when it lands, as nobody wants it.
        """
        for key in (
            "trailer_state",
            "trailer_request",
            "trailer_item",
            "trailer_source",
            "trailer_focus_ids",
            "trailer_window",
            "trailer_fullscreen",
            "trailer_viewport",
            "trailer_file",
        ):
            window_property(key)

    def _pause_session(self) -> None:
        """
        Pause the trailer: silent and frozen, with no teardown and no global
        side-effect. Absolute (play=False), so idempotent — a session never
        resumes, only plays through or is reaped.
        """
        json_call(
            method="Player.PlayPause",
            # Player 1 is the video player.
            params={"playerid": 1, "play": False},
            parent="trailer_pause",
        )

    def watch_trailer_session(self) -> None:
        """
        Poller hook: watch the flight; demote a playing session whose item lost
        focus or whose end is near; rewind a demoted session at once, so no close
        counts it as watched, and reap it once the user settles.
        """
        state = infolabel("Window(home).Property(trailer_state)")
        self._watch_flight(state)
        if state in ("pending", "cancelled"):
            return
        if state == "fullscreen":
            if self._trailer_ending():
                # Full screen would freeze on a paused frame: rewind, then stop.
                self._pause_session()
                try:
                    self.seekTime(0)
                except RuntimeError:
                    # Stopped during the pause.
                    return
                log.execute("PlayerControl(Stop)")
            return
        if state == "playing" and (self._trailer_is_stale() or self._trailer_ending()):
            self._orphan_trailer()
            return
        if state in ("interrupted", "orphaned") and self._is_trailer_playback():
            if condition("!Player.Paused"):
                # A swallowed skin pause (queued toggles cancelling out).
                self._pause_session()
                return
            try:
                now = self.getTime()
            except RuntimeError:
                # Stopped since _is_trailer_playback.
                return
            if now > 1 and condition("Player.SeekEnabled"):
                # A reap or a replacing trailer closes it here.
                self.seekTime(0)
                return
            if condition("System.IdleTime(10)"):
                log.execute("PlayerControl(Stop)")

    def _watch_flight(
        self, state: str, retire: float = 5.0, cancel: float = 15.0
    ) -> None:
        """
        Retire the flight's request once its trailer is ``retire`` s late, but let
        the resolve run: a cancel stalls Kodi until the script stops, so only one
        ``cancel`` s old (hung) is cancelled, and the poll after it moves on.

        :param state: The session's trailer_state.
        :param retire: Seconds before the flight's request is given up on.
        :param cancel: Seconds before the resolve itself is cancelled.
        """
        flight = infolabel("Window(home).Property(trailer_flight)")
        resume, self._resume_waiting = self._resume_waiting, False
        if not flight or self._landed:
            return
        # Held a poll, so nothing starts inside the hung wait.
        if resume:
            self._next_request(flight)
            return
        since = to_float(infolabel("Window(home).Property(trailer_pending_since)"))
        age = time.time() - since
        if age >= cancel:
            log.debug("PlayerMonitor: Cancelling a hung trailer resolve")
            # Ends the busy dialog's wait.
            log.execute("Action(Back,busydialog)")
            self._resume_waiting = True
            return
        if (
            age < retire
            or state not in ("pending", "cancelled")
            or infolabel("Window(home).Property(trailer_request)") != flight
            or not self._is_trailer_playback()
            and condition("Player.HasMedia")
        ):
            return
        log.debug("PlayerMonitor: Retiring stale pending trailer request")
        self._retire()

    def _next_request(self, gone: str) -> None:
        """
        The flight ``gone`` will never play: hand the request that waited behind
        it to Kodi while it is still wanted, else retire the request.

        :param gone: The path of the flight that ended without playing.
        """
        window_property("trailer_flight")
        state = infolabel("Window(home).Property(trailer_state)")
        request = infolabel("Window(home).Property(trailer_request)")
        if state == "pending" and request != gone and not self._trailer_is_stale():
            start_flight(request)
        elif state in ("pending", "cancelled"):
            self._retire()

    def _retire(self) -> None:
        """
        Give up on the request: the paused trailer it was to replace goes back to
        the reaper, else the session clears. Its item may ask again; a newer item's
        stamp, set before that item's request arrives, stays.
        """
        item = infolabel("Window(home).Property(trailer_item)")
        if infolabel("Window(home).Property(trailer_played_item)") == item:
            window_property("trailer_played_item")
        if self._is_trailer_playback():
            window_property("trailer_state", value="orphaned")
        else:
            self._clear_trailer_props()

    def _trailer_ending(self, margin: float = 2.0) -> bool:
        """
        True when our trailer is within ``margin`` seconds of its end, so it can
        be demoted and rewound before a natural end marks it watched.

        :param margin: Seconds before the end; covers one poll and the pause.
        :return: True when the trailer should end now.
        """
        if not self._is_trailer_playback():
            return False
        try:
            return 0 < self.getTotalTime() - self.getTime() <= margin
        except RuntimeError:
            # Stopped since _is_trailer_playback.
            return False

    def _is_trailer_playback(self) -> bool:
        """
        True when the playing video is the trailer this session stamped.
        Fails closed on a missing stamp — never acts on someone's film.
        """
        stamped = infolabel("Window(home).Property(trailer_file)")
        if not stamped or not condition("Player.HasVideo"):
            return False
        return infolabel("Player.Filenameandpath") == stamped

    def _cleanup(self) -> None:
        """
        Clear the last jump, the player properties unless the next file already
        plays (its onAVStarted replaces them), then the trailer session.
        """
        # Clears the last file's jump.
        _publish_seek()
        if not self.isPlaying():
            self._publish({})
            self._dropped_flight = False
            self._successor = ""
            self._segments, self._starts = None, self._starts + 1
            self._lyrics = None
            segments.clear()
            lyrics.clear()
            # The flight stopped before its AV start.
            if landed := self._landed:
                self._landed = None
                self._next_request(landed)
        # A pending state belongs to a newer request, so leave its props intact.
        if condition("String.IsEqual(Window(home).Property(trailer_state),pending)"):
            return
        self._clear_trailer_props()
