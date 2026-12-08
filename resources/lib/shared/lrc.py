# author: realcopacetic

"""
LRC lyrics as timed lines and as plain text, and the Home properties the lyrics
service publishes them in. Called by service/lyrics.py, apis/lrclib.py and
plugin/areas/music.py.
"""

import re
from operator import itemgetter

# Home properties: synced lines and those too long for the box as JSON; the plain text.
LINES = "lyrics_lines"
LONG = "lyrics_long"
PLAIN = "lyrics_plain"
# Neighbour offsets for the skin's distance fade, published as lyrics_<key>.
NEIGHBOURS = {"m2": -2, "m1": -1} | {f"p{n}": n for n in range(1, 6)}
# An info=lyrics row's neighbours from four above, so that for every NEIGHBOURS step one
# can be compared with a list's CurrentItem, which counts from 1.
ROW_NEIGHBOURS = {"m4": -4, "m3": -3} | NEIGHBOURS

# Leading time stamps: [mm:ss], [mm:ss.xx] or [mm:ss.xxx], some writers using a colon.
STAMPS = re.compile(r"(?:\[\d+:\d{1,2}(?:[.:]\d{1,3})?\])+")
STAMP = re.compile(r"\[(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]")
OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\s*\]", re.IGNORECASE)
# Enhanced LRC's word stamps.
WORD = re.compile(r"<\d+:\d{1,2}(?:[.:]\d{1,3})?>")
# LRC tags ([ar:...]) and stamps; a lyric's own [Chorus] or [Verse 1: Name] is neither.
TAG = re.compile(r"\[(?:[a-z#]+:[^\]]*|\d+[:.,][\d:.,]*)\]")


def parse(text: str) -> list[list[int | str]]:
    """
    LRC text as timed lines, by time: a line under several stamps once for each,
    [offset:] applied (positive is sooner), metadata tags dropped, empty lines kept.

    :param text: LRC text, or lyrics without stamps.
    :return: [[ms, text], ...]; empty when the text has no stamps.
    """
    offset, lines = 0, []
    for line in text.splitlines():
        line = line.strip()
        if found := OFFSET.fullmatch(line):
            offset = int(found[1])
        elif stamps := STAMPS.match(line):
            words = WORD.sub("", line[stamps.end() :]).strip()
            for minutes, seconds, fraction in STAMP.findall(stamps[0]):
                ms = (int(minutes) * 60 + int(seconds)) * 1000
                lines.append([ms + int(fraction.ljust(3, "0")), words])
    return sorted(
        ([max(ms - offset, 0), words] for ms, words in lines), key=itemgetter(0)
    )


def plain(text: str) -> str:
    """
    Lyrics parse() can't time, as plain text: LRC tags and stamps taken out, a line
    of nothing else dropped, blank lines between verses kept.

    :param text: Lyrics, from a .lrc or tags.
    :return: The text; "" when nothing else is left.
    """
    return "\n".join(
        bare
        for line in text.splitlines()
        if (bare := TAG.sub("", line).strip()) or not TAG.search(line)
    ).strip()
