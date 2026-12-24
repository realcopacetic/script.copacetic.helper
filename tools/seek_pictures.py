#!/usr/bin/env python3
# author: realcopacetic

"""
Makes the pictures shown while skipping through a film: one .bif file beside each
video, for service/seek_pictures.py. Runs on a computer with ffmpeg, never in Kodi.

    python3 seek_pictures.py /Volumes/Films
"""

import argparse
import struct
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

INTERVAL, WIDTH = 10, 480
SUFFIX = f"-{WIDTH}-{INTERVAL}.bif"
MAGIC = b"\x89BIF\r\n\x1a\n"
VIDEOS = {".avi", ".m2ts", ".m4v", ".mkv", ".mov", ".mp4", ".mpg", ".ts", ".webm"}
# PQ to nits, then to a 0-1 picture that is bright enough on an ordinary screen.
_PQ = "pow(min(val/maxval,1),1/78.84375)"
_NITS = (
    f"10000*pow(max({_PQ}-0.8359375,0)/(18.8515625-18.6875*{_PQ}),1/0.1593017578125)"
)
_HDR = f"maxval*pow({_NITS}/({_NITS}+120)*1.12,1/2.2)"
TONE = {
    "smpte2084": f"format=gbrp10,lutrgb=r='{_HDR}':g='{_HDR}':b='{_HDR}',"
    "colorchannelmixer=1.35:-0.31:-0.04:0:-0.06:1.07:-0.01:0:-0.01:-0.05:1.06,",
}


def probe(video: Path) -> tuple[float, str]:
    """
    Read a video's length and brightness curve.

    :param video: The video.
    :return: Seconds, and ffmpeg's name for the curve (smpte2084 is HDR10).
    """
    found = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "default=nk=1:nw=1",
         "-show_entries", "stream=color_transfer:format=duration", str(video)],
        check=True, capture_output=True, text=True,
    ).stdout.split()  # fmt: skip
    return float(found[-1]), found[0]


def picture(video: Path, second: int, tone: str, target: Path) -> bytes:
    """
    Take one picture, from the last whole frame stored before a time: only that
    moment of the film is read, so a film on a NAS isn't copied over.

    :param video: The video.
    :param second: Where in it.
    :param tone: Filters for its brightness curve, or none.
    :param target: File to write it to.
    :return: The JPEG; empty where the video has no frame.
    """
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-noaccurate_seek", "-ss", str(second), "-threads", "1",
         "-skip_frame", "nokey", "-i", str(video), "-map", "0:v:0", "-frames:v", "1",
         "-vf", f"scale={WIDTH}:-2:flags=area,{tone}format=yuvj420p", "-q:v", "5", str(target)],
        stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    return target.read_bytes() if target.exists() else b""


def pack(pictures: list[bytes]) -> bytes:
    """
    Join JPEGs into Roku's BIF layout: a 64-byte header, an index of (number, offset)
    pairs closed by 0xFFFFFFFF and the end, then the pictures. Numbers count half intervals.
    """
    offset = 64 + 8 * (len(pictures) + 1)
    index = b""
    for number, data in enumerate(pictures):
        index += struct.pack("<2I", 2 * number + 1, offset)
        offset += len(data)
    header = MAGIC + struct.pack("<3I", 0, len(pictures), INTERVAL * 500)
    end = struct.pack("<2I", 0xFFFFFFFF, offset)
    return header.ljust(64, b"\0") + index + end + b"".join(pictures)


def make(video: Path, workers: int) -> Path:
    """
    Make one video's file; a moment with no picture repeats the one before.

    :param video: The video.
    :param workers: Pictures made at once.
    :return: The file, written whole under its own name last.
    """
    length, curve = probe(video)
    tone = TONE.get(curve, "")
    with tempfile.TemporaryDirectory() as folder, ThreadPoolExecutor(workers) as pool:
        # From the middle of each 10 s, so a skip lands at most 5 s either side of it.
        taken = pool.map(
            lambda s: picture(video, s, tone, Path(folder, f"{s}.jpg")),
            range(INTERVAL // 2, int(length), INTERVAL),
        )
        pictures = []
        for data in taken:
            pictures.append(data or (pictures[-1] if pictures else b""))
    if not any(pictures):
        raise ValueError("ffmpeg made no pictures")
    target = video.with_name(video.stem + SUFFIX)
    part = target.with_suffix(".part")
    part.write_bytes(pack(pictures))
    return part.replace(target)


def main() -> None:
    """Make the file for each video under a folder that has none yet."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    videos = [args.folder] if args.folder.is_file() else sorted(args.folder.rglob("*"))
    for video in videos:
        if video.suffix.lower() not in VIDEOS or video.name.startswith("."):
            continue
        if video.with_name(video.stem + SUFFIX).exists():
            continue
        began = time.monotonic()
        try:
            size = make(video, args.workers).stat().st_size
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            print(f"{video.name}: skipped, {error}")
            continue
        print(f"{video.name}: {size / 1e6:.1f} MB in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    main()
