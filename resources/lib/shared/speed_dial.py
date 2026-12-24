# author: realcopacetic

"""
Speed dial: the music a user pins and recently played (albums, artists, songs,
playlists), kept in add-on data and published for the skin's widgets. Called by
plugin/areas, service/ (monitor, player) and script/actions.py.
"""

import time
from collections import defaultdict
from pathlib import Path

from resources.lib.shared.json import read_json, write_json
from resources.lib.shared.utilities import (
    ADDONDATA,
    SKINXML,
    TEMPLATES,
    album_songs,
    condition,
    infolabel,
    json_call,
    library_details,
    lone_song,
    skin_path,
    window_property,
)

# speed_dial.json's format: 1 (or none) may list a single as album and song.
FORMAT = 2
RECENT_MAX = 30
SOURCE_PROPERTY = "speed_dial_source"
# Widgets put it in their URL so they refetch.
VERSION_PROPERTY = "speed_dial_version"
# A version waiting for focus to leave speed dial.
HELD_PROPERTY = "speed_dial_held"
MUSIC_TYPES = ("album", "artist", "song")
PLAYLIST_SUFFIXES = (".xsp", ".m3u", ".m3u8")
PLAYLISTS = "special://profile/playlists/music/"
# The same folder, as library nodes name it.
PLAYLISTS_ALIAS = "special://musicplaylists/"
# addon.xml's Pin/Unpin rows test one property per type and ID length (IDs to 7 digits)
PIN_KEYS = (*(f"{t}{n}" for t in MUSIC_TYPES for n in range(1, 8)), "playlist")


def entry(type: str, id: str = "", path: str = "") -> dict:
    """
    A speed dial entry: a library item by type and ID, or a playlist by path,
    spelled one way whichever folder alias it was reached through.

    :param type: album, artist or song; anything else is a playlist.
    :param id: Library ID.
    :param path: Playlist path.
    :return: Dict with type and ref.
    """
    if type in MUSIC_TYPES:
        return {"type": type, "ref": str(id)}
    return {"type": "playlist", "ref": path.replace(PLAYLISTS_ALIAS, PLAYLISTS, 1)}


def looked_up(source: dict) -> dict | None:
    """
    An entry as speed dial keeps it: an album of one song as that song, so a
    one-track single is one entry however it was pinned or played.

    :param source: Speed dial entry.
    :return: The kept entry; None for an album with the music database unreachable.
    """
    if source["type"] != "album":
        return source
    if (songs := album_songs(int(source["ref"]), "speed_dial")) is None:
        return None
    return entry("song", songs[0]) if len(songs) == 1 else source


def kept(source: dict) -> dict:
    """
    An entry as speed dial keeps it (looked_up); as it is with no answer.

    :param source: Speed dial entry.
    :return: The kept entry.
    """
    return looked_up(source) or source


def merged(entries: list[dict]) -> list[dict] | None:
    """
    Entries as kept, each once, where it first appears.

    :param entries: Speed dial entries.
    :return: The kept entries without repeats; None with the database unreachable.
    """
    found = []
    for e in entries:
        if (e := looked_up(e)) is None:
            return None
        if e not in found:
            found.append(e)
    return found


def single_album(songid: str) -> str:
    """
    The album a song is the only song of, so its album reads as pinned with it.

    :param songid: Library ID of the song.
    :return: The album's ID; "" for a song with others on its album.
    """
    song = library_details("song", int(songid), ["albumid"], "speed_dial")
    if not (song and lone_song(song["albumid"], "speed_dial")):
        return ""
    return str(song["albumid"])


def mark_source(source: dict | None) -> None:
    """
    Tells the service what the next playback was started from, before it starts;
    None records nothing (a genre or year mix).

    :param source: Speed dial entry, or None.
    """
    window_property(
        SOURCE_PROPERTY, value=f"{source['type']}|{source['ref']}" if source else "-"
    )


def take_source() -> dict | None | bool:
    """
    Reads and clears the source a helper action marked.

    :return: The entry, None when marked as nothing, False when unmarked.
    """
    if not (marked := infolabel(f"Window(home).Property({SOURCE_PROPERTY})")):
        return False
    window_property(SOURCE_PROPERTY)
    type, _, ref = marked.partition("|")
    return {"type": type, "ref": ref} if ref else None


def focused() -> bool:
    """
    True while focus is on a speed dial list: its items carry Property(speed_dial).

    :return: Whether the focused item is a speed dial item.
    """
    return bool(infolabel("ListItem.Property(speed_dial)"))


def refresh(hold: bool = False) -> None:
    """
    Bumps the version token speed dial widgets refetch on. With hold, the token
    waits for release_refresh instead, so a focused list doesn't reload.

    :param hold: Hold the token back while a speed dial list has focus.
    """
    token = str(time.time_ns())
    window_property(HELD_PROPERTY if hold else VERSION_PROPERTY, value=token)
    if not hold:
        window_property(HELD_PROPERTY)


def release_refresh() -> None:
    """Publishes a held version token once no speed dial list has focus."""
    if (held := infolabel(f"Window(home).Property({HELD_PROPERTY})")) and not focused():
        window_property(VERSION_PROPERTY, value=held)
        window_property(HELD_PROPERTY)


def clear_properties() -> None:
    """Clears every speed dial window property: pinned keys, source and tokens."""
    for key in (
        *(f"speed_dial_{pin}" for pin in PIN_KEYS),
        SOURCE_PROPERTY,
        VERSION_PROPERTY,
        HELD_PROPERTY,
    ):
        window_property(key)


def skin_uses_speed_dial() -> bool:
    """
    True when the active skin's builder templates or XML name the speed dial
    plugin path (info=speed_dial). Templates first: a builder skin names it there.

    :return: Whether any of its JSON or XML files does.
    """
    return any(
        b"info=speed_dial" in file.read_bytes()
        for folder in (TEMPLATES, SKINXML)
        for file in Path(skin_path(folder)).rglob("*")
        if file.suffix in (".json", ".xml")
    )


def queue_source(songid: int) -> dict:
    """
    Infers what a playback was started from: a playlist open in the music
    window, else the album or artist every queued song shares, else the song.

    :param songid: Library ID of the playing song.
    :return: Speed dial entry.
    """
    if condition("Window.IsActive(music)") and (
        path := next(
            (
                p
                for p in (
                    infolabel("Container.FolderPath"),
                    infolabel("ListItem.FolderPath"),
                )
                if p.lower().endswith(PLAYLIST_SUFFIXES)
            ),
            "",
        )
    ):
        return entry("playlist", path=path)
    songs = json_call(
        "Playlist.GetItems",
        params={"playlistid": 0, "properties": ["albumid", "artistid"]},
        parent="speed_dial",
    )["result"].get("items", [])
    if len(songs) > 1:
        # albumid is -1 in a tag Kodi hasn't loaded, missing with no tag: no album.
        album, *others = {s.get("albumid", -1) for s in songs}
        if not others and album > 0:
            return entry("album", album)
        if shared := set.intersection(*(set(s.get("artistid", [])) for s in songs)):
            return entry("artist", min(shared))
    return entry("song", songid)


class SpeedDial:
    """
    Pinned entries first, in pin order, then the sources played most recently.
    Stored in speed_dial.json, a one-song album as its song (kept); writes that
    change the list call refresh.
    """

    def __init__(self) -> None:
        self._path = Path(ADDONDATA) / "speed_dial.json"
        data = read_json(self._path, {})
        self.pinned = data.get("pinned", [])
        self.recent = data.get("recent", [])
        # A missing file is new; an old one is 1. Writes keep the format they read.
        self._format = data.get("format", 1) if data else FORMAT
        if self._format != FORMAT:
            self._merge()

    def items(self) -> list[tuple[dict, tuple[int, ...] | None]]:
        """
        Everything speed dial shows, pinned first; a pinned entry isn't repeated.
        Each comes with the moves it can make: -1 (up) unless first, 1 unless last.

        :return: (entry, offsets) pairs in display order; recent entries get None.
        """
        last = len(self.pinned) - 1
        return [
            *(
                (e, (-1,) * (i > 0) + (1,) * (i < last))
                for i, e in enumerate(self.pinned)
            ),
            *((e, None) for e in self.recent if e not in self.pinned),
        ]

    def played(self, source: dict) -> None:
        """
        Moves a source to the front of the recent list. Widgets refresh only if
        what they show changed, and not while a speed dial list has focus.

        :param source: Speed dial entry.
        """
        stored, shown = self._stored(source), self.items()
        gone = (source, stored)
        self.recent = [stored, *(e for e in self.recent if e not in gone)][:RECENT_MAX]
        self._write()
        if self.items() != shown:
            refresh(hold=focused())

    def pin(self, source: dict) -> None:
        """
        Pins an entry at the front; pinning a pinned entry moves it to the front.

        :param source: Speed dial entry.
        """
        stored = self._stored(source)
        gone = (source, stored)
        self.pinned = [stored, *(e for e in self.pinned if e not in gone)]
        self._save()

    def unpin(self, source: dict) -> None:
        """
        Unpins an entry, as given or as kept; it stays in the recent list if it was
        played.

        :param source: Speed dial entry.
        """
        gone = (source, kept(source))
        self.pinned = [e for e in self.pinned if e not in gone]
        self._save()

    def move(self, source: dict, offset: int) -> None:
        """
        Moves a pinned entry up (negative offset) or down, clamped to the list.

        :param source: Speed dial entry.
        :param offset: Positions to move.
        """
        index = self.pinned.index(self._stored(source))
        self.pinned.insert(
            max(0, min(index + offset, len(self.pinned) - 1)), self.pinned.pop(index)
        )
        self._save()

    def publish(self) -> None:
        """
        Publishes the pinned keys addon.xml tests with String.Contains, "|"-joined:
        IDs by type and length, so only a whole ID matches (a lone song's album
        beside it: single_album), and playlist paths in both spellings.
        """
        keys = defaultdict(list)
        for e in self.pinned:
            if e["type"] == "playlist":
                alias = e["ref"].replace(PLAYLISTS, PLAYLISTS_ALIAS, 1)
                keys["playlist"] += e["ref"], alias
            else:
                keys[f"{e['type']}{len(e['ref'])}"].append(e["ref"])
            if e["type"] == "song" and (album := single_album(e["ref"])):
                keys[f"album{len(album)}"].append(album)
        for key in PIN_KEYS:
            window_property(f"speed_dial_{key}", value="|".join(keys[key]))

    def _stored(self, source: dict) -> dict:
        """
        An entry as the pins hold it: itself if pinned (an album stored before it
        dropped to one song), else as kept.

        :param source: Speed dial entry.
        :return: The entry to store or find.
        """
        return source if source in self.pinned else kept(source)

    def _merge(self) -> None:
        """
        Merges an old file's lists (merged) and saves them in the current format;
        with the music database unreachable they stay as read, format and all.
        """
        if (pinned := merged(self.pinned)) is None or (
            recent := merged(self.recent)
        ) is None:
            return
        self.pinned, self.recent, self._format = pinned, recent, FORMAT
        self._write()

    def _save(self) -> None:
        """Writes the file and the pinned keys, then refreshes widgets at once."""
        self._write()
        self.publish()
        refresh()

    def _write(self) -> None:
        """Writes speed_dial.json."""
        write_json(
            self._path,
            {"format": self._format, "pinned": self.pinned, "recent": self.recent},
        )
