# author: realcopacetic

"""
Text measured as Kodi draws it (skin fonts in Pillow, wrapping, fitting,
clamping, the GUI's scale) and label clean-up: Kodi tags, Markdown, quotes,
sentence case. Used by the plugin, service and art/.
"""

from __future__ import annotations

import io
import math
import re
import struct
import time
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Iterator

import xbmcvfs

from resources.lib.shared import logger as log
from resources.lib.shared.utilities import (
    SKINXML,
    infolabel,
    json_call,
    skin_path,
    to_float,
    to_int,
)

if TYPE_CHECKING:
    from PIL import ImageFont

# Kodi wraps at U+0020 only; tabs and newlines fold into a break.
_WORDS = re.compile(r"[^ \t\n\r\f\v]+")

# Kodi's label formatting (CGUITextLayout::ParseText): a [CR] is a newline, tabs a space
_KODI_TABS = re.compile(r"\[TABS\][^\[]*\[/TABS\]")
_KODI_STYLES = re.compile(
    r"\[/?(?:B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE)\]|\[COLOR[^\]]*\]|\[/COLOR\]"
)

# Markdown's headings ("## v7.4.4", closing #s dropped) and "-" list lines
_MD_HEADING = re.compile(r"^#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", re.MULTILINE)
_MD_BULLET = re.compile(r"^([ \t]*)-[ \t]+", re.MULTILINE)

# A straight double quote that opens: at the start, or after a space, bracket or dash
_OPENING_QUOTE = re.compile(r'(?<![^\s(\[{—–])"')
_SINGLE_QUOTES = str.maketrans({'"': "’", "“": "‘", "”": "’"})

# Font.xml's fontsets: (id, body); Kodi matches the id to Skin.Font.
_FONTSETS = re.compile(
    r"<fontset\b[^>]*?\bid=[\"']([^\"']*)[\"'][^>]*>(.*?)</fontset>", re.S
)

# font_file's found paths by filename: a font add-on found once stays put.
_FONT_FILES = {}

# Rendered pixels Kodi's last-glyph ink extent can add past its advance.
_INK_OVERHANG = 2

# Room for Kodi's HarfBuzz shaping, unseen by basic layout: Onest's "t" widens before
# some letters. A pinned line even 1 px too wide is wrapped again by Kodi.
_SHAPING_ROOM = 0.99

# Bump when fit_lines/wrap_text change so stale clamp results are superseded.
_CLAMP_VERSION = "7"

# Skin authoring resolution; Kodi rasterises fonts at size * ScreenHeight / height.
_SKIN_WIDTH = 1920
_SKIN_HEIGHT = 1080

DEFAULT_ELLIPSIS = "..."
DEFAULT_ABBREV = {
    "mr",
    "mrs",
    "ms",
    "dr",
    "prof",
    "sr",
    "jr",
    "lt",
    "sgt",
    "cpl",
    "pvt",
    "capt",
    "cmdr",
    "col",
    "maj",
    "gen",
    "adm",
    "det",
    "insp",
    "supt",
    "gov",
    "sen",
    "rev",
    "fr",
    "hon",
    "st",
    "mt",
    "ft",
    "rd",
    "ave",
    "blvd",
    "vs",
    "etc",
    "ie",
    "eg",
    "inc",
    "ltd",
    "bros",
    "co",
    "corp",
    "dept",
    "feat",
    "u",
    "us",
    "uk",
    "eu",
    "u.s",
    "u.k",
    "e.g",
    "i.e",
}


def skin_font(name: str) -> tuple[str, int] | None:
    """
    File and size of a font in the skin's Font.xml, in the fontset Kodi has loaded
    (Skin.Font), as Kodi loads it for a control that names it. None, with a warning,
    for an unknown name.

    :param name: Kodi font name, e.g. "description_l".
    :return: (path Kodi loads it from, size in skin px), or None.
    """
    if (entry := font_entry(name)) is None:
        return None
    return font_file(entry[0]), entry[1]


def font_entry(name: str) -> tuple[str, int] | None:
    """
    A font's <filename> and size in the loaded fontset; Font.xml is read once per
    version of the file and fontset.

    :param name: Kodi font name.
    :return: (filename as Font.xml names it, size in skin px), or None.
    """
    path = skin_path(f"{SKINXML}/Font.xml")
    mtime_ns = Path(path).stat().st_mtime_ns
    return _font_spec(path, mtime_ns, infolabel("Skin.Font"), name)


@lru_cache(maxsize=64)
def _font_spec(
    path: str, mtime_ns: int, fontset: str, name: str
) -> tuple[str, int] | None:
    """
    font_entry's answer from one version of a Font.xml: the fontset whose id is
    fontset, any case, else the first, as CGUIFontManager::LoadFonts.

    :param path: The skin's Font.xml.
    :param mtime_ns: Its modification time: the version, a cache key only.
    :param fontset: The fontset setting's value (Skin.Font).
    :param name: Kodi font name.
    :return: (filename as Font.xml names it, size in skin px), or None.
    """
    sets = _FONTSETS.findall(Path(path).read_text("utf-8"))
    xml = next((b for i, b in sets if i.lower() == fontset.lower()), sets[0][1])
    font = next((b for b in xml.split("</font>") if f"<name>{name}</name>" in b), "")
    if not font:
        log.warning(f"skin_font → not in Font.xml: {name}")
        return None
    filename, size = (
        re.search(rf"<{tag}>\s*(.+?)\s*</{tag}>", font)[1]
        for tag in ("filename", "size")
    )
    return filename, int(size)


def font_file(filename: str) -> str:
    """
    Where Kodi finds a Font.xml filename (CGUIFontManager::LoadTTF), falling back
    to arial.ttf as Kodi does. A found path is kept; a miss is looked for again.

    :param filename: The font's <filename>, e.g. "Onest-SemiBold.ttf".
    :return: The path that has it, else arial.ttf's; the skin's fonts/ when none.
    """
    if path := _FONT_FILES.get(filename):
        return path
    if path := next(filter(xbmcvfs.exists, _font_paths(filename)), None):
        _FONT_FILES[filename] = path
        return path
    log.warning(f"font_file → not found: {filename}")
    if filename != "arial.ttf":
        return font_file("arial.ttf")
    return f"special://skin/fonts/{filename}"


def _font_paths(filename: str) -> Iterator[str]:
    """
    Kodi's places for a font file, in its order: the skin's fonts/, home's
    media/Fonts, each enabled font add-on's resources/, xbmc's media/Fonts.

    :param filename: The font's <filename>.
    :return: Candidate paths.
    """
    yield f"special://skin/fonts/{filename}"
    yield f"special://home/media/Fonts/{filename}"
    addons = json_call(
        "Addons.GetAddons",
        properties=["path"],
        params={"type": "kodi.resource.font", "enabled": True},
        parent="font_file",
    )
    for addon in addons.get("result", {}).get("addons", []):
        yield str(Path(addon["path"], "resources", filename))
    yield f"special://xbmc/media/Fonts/{filename}"


def units_per_em(data: bytes) -> int:
    """unitsPerEm from an sfnt's head table: the denominator of FreeType's scale.

    :param data: TrueType/OpenType font bytes.
    :return: Font units per em.
    """
    (count,) = struct.unpack_from(">H", data, 4)
    offset = next(
        off
        for tag, _, off, _ in struct.iter_unpack(">4sIII", data[12 : 12 + 16 * count])
        if tag == b"head"
    )
    return struct.unpack_from(">H", data, offset + 18)[0]


@lru_cache(maxsize=8)
def load_font(font_path: str) -> ImageFont.FreeTypeFont | None:
    """Load a font at its units-per-em, so a glyph's length is its advance in font
    units. A VFS read covers every path scheme. BASIC layout: no GPOS kerning.

    :param font_path: special://, resource://, or absolute font path.
    :return: Loaded font, or None if unreadable.
    """

    t0 = time.perf_counter()
    from PIL import ImageFont

    log.debug(f"load_font → PIL import {(time.perf_counter() - t0) * 1000:.0f}ms")
    handle = xbmcvfs.File(font_path)
    try:
        data = handle.readBytes()
    finally:
        handle.close()
    if not data:
        log.warning(f"load_font → unreadable: {font_path}")
        return None
    try:
        # 0 is basic layout: LAYOUT_BASIC up to Pillow 9, Layout.BASIC from 9.1 on
        return ImageFont.truetype(io.BytesIO(data), units_per_em(data), layout_engine=0)
    except (OSError, StopIteration, struct.error):
        log.warning(f"load_font → not a valid font: {font_path}")
        return None


class KodiMetric:
    """
    Line width as CGUIFontTTF computes it: advances in FreeType's 16.16 scale and
    26.6 fixed point at the rendered size and xdpi aspect, summed without kerning.
    """

    def __init__(
        self,
        font: ImageFont.FreeTypeFont,
        font_size: int,
        scale_x: float,
        scale_y: float,
    ) -> None:
        """
        Model RescaleFontSizeAndAspect and FT_Set_Char_Size for the current GUI scale.
        Float scaling misses the 1/64 px quantisation that tips advances past .5.

        :param font: Font loaded by load_font, at its units-per-em.
        :param font_size: Font size in skin-coordinate pixels.
        :param scale_x: ScreenWidth / skin width.
        :param scale_y: ScreenHeight / skin height.
        """
        xdpi = math.floor(72 * scale_x / scale_y + 0.5)
        width = (int(font_size * scale_y * 64 + 0.5) * xdpi + 36) // 72
        self.font = font
        self.x_scale = ((width << 16) + font.size // 2) // font.size
        self.scale_x = scale_x
        self.advances = {}

    def getlength(self, text: str) -> float:
        """
        Width of text in skin-coordinate pixels, last-glyph ink headroom included.

        :param text: Single line to measure.
        :return: Sum of rounded rendered advances divided by scale_x.
        """
        total = _INK_OVERHANG
        for ch in text:
            if (advance := self.advances.get(ch)) is None:
                units = round(self.font.getlength(ch))
                advance = self.advances[ch] = (
                    ((units * self.x_scale + 0x8000) >> 16) + 32
                ) >> 6
            total += advance
        return total / self.scale_x


def skin_metric(name: str) -> KodiMetric | None:
    """
    Line widths in a Font.xml font as Kodi lays them out at the GUI's scale.

    :param name: Kodi font name, e.g. "lyrics_embedded".
    :return: Its KodiMetric; None for an unknown name or an unreadable file.
    """
    if (spec := skin_font(name)) is None or not (face := load_font(spec[0])):
        return None
    return KodiMetric(
        face,
        spec[1],
        to_int(infolabel("System.ScreenWidth")) / _SKIN_WIDTH,
        to_int(infolabel("System.ScreenHeight")) / _SKIN_HEIGHT,
    )


def row_width(texts: str, fixed: float = 0.0) -> float | None:
    """
    A row's width as Kodi lays it out: fixed, then for each row_texts entry with text,
    its label's text now in its font (in capitals with upper) and the entry's own px.

    :param texts: row_texts: "<label id>:<font>:<px>[:upper]" entries, comma-separated.
    :param fixed: The row's px that come with no text (row_fixed).
    :return: The width in skin px; None for a font Font.xml doesn't name.
    """
    width = fixed
    screen = (infolabel("System.ScreenWidth"), infolabel("System.ScreenHeight"))
    for entry in texts.split(","):
        label_id, font, extra, *upper = entry.split(":")
        if not (text := plain_text(infolabel(f"Control.GetLabel({label_id})"))):
            continue
        if not (metric := _row_metric(skin_font(font), *screen)):
            return None
        width += metric.getlength(text.upper() if upper else text) + to_float(extra)
    return width


@lru_cache(maxsize=16)
def _row_metric(
    spec: tuple[str, int] | None, screen_w: str, screen_h: str
) -> KodiMetric | None:
    """
    row_width's metric for a font, kept with its advances while the font's file and
    size (one Font.xml version) and the screen's size are the same.

    :param spec: skin_font's answer; None for an unknown font.
    :param screen_w: System.ScreenWidth.
    :param screen_h: System.ScreenHeight.
    :return: Its KodiMetric; None for an unknown font or an unreadable file.
    """
    if spec is None or not (face := load_font(spec[0])):
        return None
    return KodiMetric(
        face, spec[1], to_int(screen_w) / _SKIN_WIDTH, to_int(screen_h) / _SKIN_HEIGHT
    )


def plain_text(text: str) -> str:
    """Label text without Kodi's formatting tags: a [CR] becomes a newline, as Kodi
    draws it, and [TABS] a space.

    :param text: Text as an infolabel returns it.
    :return: The text the tags format.
    """
    text = _KODI_TABS.sub(" ", text).replace("[CR]", "\n")
    return _KODI_STYLES.sub("", text)


def markdown_label(text: str, heading_color: str | None = None) -> str:
    """Markdown as a Kodi label: headings bold, "-" list lines "•", lines joined by
    [CR]. Inline markdown stays as written.

    :param text: Text as an infolabel returns it, e.g. ListItem.AddonNews.
    :param heading_color: Kodi colour for headings, by name or hex.
    :return: The label, with no blank line at either end.
    """
    heading = r"[B]\1[/B]"
    if heading_color:
        heading = rf"[COLOR {heading_color}]{heading}[/COLOR]"
    text = "\n".join(text.replace("[CR]", "\n").splitlines())
    text = _MD_BULLET.sub(r"\1• ", _MD_HEADING.sub(heading, text))
    return text.strip().replace("\n", "[CR]")


def single_quotes(text: str) -> str:
    """Text's double quotes as curly single ones, to sit inside a skin's own double
    quotes; a pair that wraps the whole text is dropped, as the skin adds its own.

    :param text: A tagline, say.
    :return: The text with no double quotes.
    """
    if text[:1] in '"“' and text[-1:] in '"”' and sum(map(text.count, '"“”')) == 2:
        text = text[1:-1]
    return _OPENING_QUOTE.sub("‘", text).translate(_SINGLE_QUOTES)


def sentence_cap(text: str, abbrev: set[str] | None = None) -> str | None:
    """
    Return text truncated to its last complete sentence, or None if none found.
    Skips abbreviations and initials, and requires the next token to be capitalised;
    a CJK full stop (。！？) always ends one.

    :param text: Input string (no trailing ellipsis).
    :param abbrev: Lowercased abbreviations that don't end a sentence.
    :return: Sentence-capped prefix, or None if no safe boundary exists.
    """
    abbrev = abbrev or DEFAULT_ABBREV
    end = None
    for i, ch in enumerate(text):
        if ch in "。！？":
            end = i  # a closing quote or bracket after it stays with it
            while text[end + 1 : end + 2] in ("”", "’", "」", "』", "）"):
                end += 1
            continue
        if ch not in ".!?":
            continue
        j = i + 1
        while j < len(text) and text[j] in " \t\n\r\"'»”’)]}":
            j += 1
        prev = text[:i].rstrip().rsplit(" ", 1)[-1].strip(" \"')]}»”’").lower()
        prev = prev.rstrip(".")
        # A single letter is an initial, not a sentence's end.
        if len(prev) == 1 and prev.isalpha():
            continue
        if prev not in abbrev and (j >= len(text) or text[j].isupper()):
            end = i
    return None if end is None else text[: end + 1].rstrip()


def text_width(font, text: str, tracking: float = 0.0) -> float:
    """Rendered width of text including uniform letter tracking.

    :param font: FreeType font object exposing ``getlength``.
    :param text: String to measure.
    :param tracking: Extra pixels inserted between adjacent glyphs.
    :return: Advance width in pixels.
    """
    return font.getlength(text) + tracking * max(0, len(text) - 1)


def wrap_text(font, text: str, max_width: int, tracking: float = 0.0) -> list[str]:
    """Greedy word-wrap by advance width, as CGUITextLayout::WrapText: breaks at
    ASCII spaces only, so a no-break space holds, and a word wider than the line
    is cut after the last character that fits.

    :param font: FreeType font object exposing ``getlength``.
    :param text: String to wrap.
    :param max_width: Line width ceiling in pixels.
    :param tracking: Extra pixels inserted between adjacent glyphs.
    :return: List of wrapped lines.
    """
    lines = []
    cur = ""
    for word in _WORDS.findall(text):
        trial = f"{cur} {word}" if cur else word
        if text_width(font, trial, tracking) <= max_width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        while len(word) > 1 and text_width(font, word, tracking) > max_width:
            cut = next(
                i
                for i in range(1, len(word))
                if text_width(font, word[: i + 1], tracking) > max_width
            )
            lines.append(word[:cut])
            word = word[cut:]
        cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_lines(
    font,
    text: str,
    max_width: int,
    max_lines: int,
    tracking: float = 0.0,
    ellipsis: str = DEFAULT_ELLIPSIS,
    abbrev: set[str] | None = None,
    sentences: bool = True,
) -> list[str]:
    """Wrap to lines; on overflow cap at the last sentence, else ellipsise.

    :param font: FreeType font object exposing ``getlength``.
    :param text: String to wrap and clamp.
    :param max_width: Line width ceiling in pixels.
    :param max_lines: Maximum lines to keep.
    :param tracking: Extra pixels inserted between adjacent glyphs.
    :param ellipsis: Suffix appended when a hard cut is required.
    :param abbrev: Lowercased abbreviations that don't end a sentence.
    :param sentences: Cap at a sentence end; False always ellipsises (a title).
    :return: At most ``max_lines`` wrapped lines.
    """
    lines = wrap_text(font, text, max_width, tracking)
    if len(lines) <= max_lines:
        return lines

    # Slice the visible text from the source: a word cut at a character has no space.
    words = " ".join(_WORDS.findall(text))
    end = 0
    for line in lines[:max_lines]:
        end = words.index(line, end) + len(line)
    visible = words[:end]
    if sentences and (capped := sentence_cap(visible, abbrev)):
        return wrap_text(font, capped, max_width, tracking)[:max_lines]

    lines = lines[:max_lines]
    # A title fills its last line from the next word: an unspaced script's is long.
    last = lines[-1] if sentences else words[end - len(lines[-1]) :]
    while last and text_width(font, f"{last}{ellipsis}", tracking) > max_width:
        latin = " " in last and last[-1] < "\u2e80"
        last = last.rsplit(" ", 1)[0] if latin else last[:-1]
    last = last.rstrip(" .,;:!?…-–—，。、；：！？").rstrip("\"')]}»”’")
    lines[-1] = f"{last}{ellipsis}"
    return lines


def fit_paragraphs(
    font,
    text: str,
    max_width: int,
    max_lines: int,
    tracking: float = 0.0,
    heading_font=None,
) -> list[str]:
    """Wrap each line of text alone, as CGUITextLayout::LineBreakText breaks at a
    newline (an empty line stays blank). The paragraph that overflows ends at its last
    sentence; with none, the text ends before it, or ellipsises if it is the first.

    :param font: FreeType font object exposing ``getlength``.
    :param text: Text whose newlines are line breaks.
    :param max_width: Line width ceiling in pixels.
    :param max_lines: Maximum lines to keep.
    :param tracking: Extra pixels inserted between adjacent glyphs.
    :param heading_font: Font of the first line and of each after a blank one, which
        head what follows: kept to one line, and never the text's last.
    :return: At most ``max_lines`` lines, with no blank line at either end.
    """
    lines = []
    for paragraph in text.strip().split("\n"):
        room = max_lines - len(lines)
        if heading_font and not (lines and lines[-1]):
            wrapped = fit_lines(
                heading_font, paragraph, max_width, 1, tracking, sentences=False
            )
        else:
            wrapped = wrap_text(font, paragraph, max_width, tracking)
        wrapped = wrapped or [""]
        if len(wrapped) <= room:
            lines += wrapped
            continue
        part = fit_lines(font, paragraph, max_width, room, tracking) if room else []
        first = not lines or (heading_font and len(lines) == 1)
        if part and (first or not part[-1].endswith(DEFAULT_ELLIPSIS)):
            lines += part
        elif heading_font and lines[-2:-1] == [""]:
            lines.pop()
        break
    while lines and not lines[-1]:
        lines.pop()
    return lines


def gui_scale() -> int:
    """
    Image pixels per skin pixel for art the helper draws, rounded up so it is never
    stretched.

    :return: 2 on a 4K GUI, 1 at 1080p or below.
    """
    return -(-to_int(infolabel("System.ScreenHeight"), _SKIN_HEIGHT) // _SKIN_HEIGHT)


def clamp_text(
    *,
    text: str,
    font: str,
    max_width: int,
    max_lines: int,
    sentences: bool = True,
) -> str:
    """Clamp text to max_lines when wrapped at max_width in a Font.xml font.
    Lines are pinned with [CR] so Kodi renders the measured breaks verbatim.

    :param text: Full input string.
    :param font: Kodi font name, e.g. "description_l".
    :param max_width: Wrap width in skin-coordinate pixels.
    :param max_lines: Maximum rendered lines to keep.
    :param sentences: Cap at a sentence end; False always ellipsises (a title).
    :return: Clamped lines joined with [CR].
    """
    from resources.lib.shared.hash import short_hash
    from resources.lib.shared.sqlite import TruncateCacheHandler

    max_width *= _SHAPING_ROOM
    # Keyed by the font's file and size, so a skin's new font for the name re-clamps
    if (spec := font_entry(font)) is None:
        return text
    scale_x = to_int(infolabel("System.ScreenWidth")) / _SKIN_WIDTH
    scale_y = to_int(infolabel("System.ScreenHeight")) / _SKIN_HEIGHT
    cache = TruncateCacheHandler()
    key = short_hash(
        "|".join(
            (
                _CLAMP_VERSION,
                *map(str, spec),
                f"{scale_x:.4f}",
                f"{scale_y:.4f}",
                str(max_width),
                str(max_lines),
                str(sentences),
                text,
            )
        ),
        length=16,
    )
    if (cached := cache.get_entry(key)) is not None:
        return cached

    if (face := load_font(font_file(spec[0]))) is None:
        return text
    metric = KodiMetric(face, spec[1], scale_x, scale_y)
    lines = fit_lines(metric, text, max_width, max_lines, sentences=sentences)
    result = "[CR]".join(lines)
    cache.upsert_entry(key, result)
    return result
