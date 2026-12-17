"""
Offline checks for a picture's bar on info=progressbar (shared/progress.py
ProgressBarManager.calculate with resolution_span): the long edge against the span,
capped at 100; no resolution, no bar; without the param, the usual rules; the served
item carries the picture's resolution and size, and with picture_name_chars its edges
apart and its file's name cut to the line's characters, with picture_aspect its
width over its height in thousandths as drawn and its file, with picture_thumb its
own Art(thumb) once the file is confirmed; update sets only the geometry that
differs. Run from the helper root:
python tests/picture_bar_offline.py
"""

import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest import mock

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; a test that calls one patches it
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import handlers  # noqa: E402

from areas import area_patches  # noqa: E402
from resources.lib.shared import progress  # noqa: E402


class PictureBarTest(unittest.TestCase):
    """Kodi's reads stubbed: the focused item's labels are self.labels."""

    def setUp(self):
        self.labels, self.reads, self.props = {}, [], {}  # props: the bar's window's
        window = mock.Mock(
            getProperty=lambda key: self.props.get(key, ""),
            setProperty=self.props.__setitem__,
        )

        def read(target, keys):
            self.reads.extend(f"{target}.{key}" for key in keys)
            return {key: self.labels.get(key, "") for key in keys}

        for target, name, value in (
            (progress, "Window", mock.Mock(return_value=window)),
            (progress, "get_infolabels", read),
            (progress, "condition", lambda expression: False),
            (progress.ProgressBarManager, "update", lambda self, percent, **kw: None),
            *area_patches("set_items", lambda items, **kwargs: items),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def fill(self, resolution, span=3840):
        self.labels["PictureResolution"] = resolution
        pb = progress.ProgressBarManager("Container(58).ListItem", 4010, 10002, 14)
        return pb.calculate(span)

    def test_long_edge_against_the_span(self):
        self.assertEqual(self.fill("1920 x 1520"), (50, ""))
        self.assertEqual(self.fill("1520 x 1920"), (50, ""))  # portrait: its height
        self.assertEqual(self.fill("960 x 540"), (25, ""))
        self.assertIn("Container(58).ListItem.PictureResolution", self.reads)

    def test_capped_at_the_span(self):
        self.assertEqual(self.fill("6000 x 4000"), (100, ""))

    def test_no_resolution_no_bar(self):
        self.assertEqual(self.fill(""), (0, ""))  # tags off, or a file Kodi can't read
        self.assertEqual(self.fill("0 x 0"), (0, ""))

    def test_without_the_param_the_usual_rules(self):
        self.assertEqual(self.fill("1920 x 1520", span=0), (0, ""))
        self.assertNotIn("Container(58).ListItem.PictureResolution", self.reads)

    def serve(self, **params):
        handler = object.__new__(handlers.PluginHandlers)
        handler.params = {"target_id": "4010", **params}
        handler.target_item = "Container(58).ListItem"
        handler.dialog, handler.window_id = False, 10002
        handler._guard = lambda: mock.Mock(alive=lambda: True)
        (item,) = handler.progressbar()
        return item

    def test_on_the_progress_item(self):
        self.labels |= {"PictureResolution": "1920 x 1520", "Size": "1.4 MB"}
        item = self.serve(resolution_span="3840")
        self.assertEqual(item["resume"], {"position": 50, "total": 100})
        self.assertEqual(
            item["properties"],
            {
                "unwatchedepisodes": "",
                "plays": "",
                "picture_resolution": "1920 x 1520",
                "picture_size": "1.4 MB",
                "time_left": "",
                "row_flip": "",
            },
        )

    def test_no_dbid_never_flips(self):
        # Pictures and files have no DBID: a move between two is never a re-serve
        for resolution in ("1920 x 1520", "960 x 540", "1920 x 1520"):
            self.labels["PictureResolution"] = resolution
            item = self.serve(resolution_span="3840")
            self.assertEqual(item["properties"]["row_flip"], "")
        self.assertEqual(self.props.get("progress_row"), "")

    def test_size_alone_without_a_resolution(self):
        self.labels["Size"] = "357 KB"
        props = self.serve(resolution_span="3840")["properties"]
        self.assertEqual(
            (props["picture_resolution"], props["picture_size"]), ("", "357 KB")
        )

    def test_no_picture_labels_without_the_param(self):
        self.labels["Size"] = "357 KB"
        self.assertNotIn("picture_size", self.serve()["properties"])

    def test_the_file_line(self):
        # picture_edges: the edges apart; picture_name_chars: the name cut to what
        # the edges and size leave
        self.labels |= {
            "PictureResolution": "1920 x 1520",
            "Size": "1.4 MB",
            "FileName": "Van Gogh - The Starry Night.jpg",  # 31
        }
        line = lambda chars, edges="true": {
            k: v
            for k, v in self.serve(
                resolution_span="3840", picture_edges=edges, picture_name_chars=chars
            )["properties"].items()
            if k in ("picture_width", "picture_height", "picture_name")
        }
        # each alone (Index asks the edges only)
        self.assertEqual(line("", "true").keys(), {"picture_width", "picture_height"})
        self.assertEqual(line("45", "").keys(), {"picture_name"})
        # 4 + 4 + 6 leave 31 of 45: the name whole; one less, cut with "…"
        self.assertEqual(
            line("45"),
            {
                "picture_width": "1920",
                "picture_height": "1520",
                "picture_name": "Van Gogh - The Starry Night.jpg",
            },
        )
        self.assertEqual(line("44")["picture_name"], "Van Gogh - The Starry Night.j…")
        self.assertEqual(line("15")["picture_name"], "")  # room for no character
        # a file Kodi can't read: no edges, the name in what the size leaves
        self.labels["PictureResolution"] = ""
        self.assertEqual(
            line("20"),
            {
                "picture_width": "",
                "picture_height": "",
                "picture_name": "Van Gogh - Th…",  # 14: 20 less the size's 6
            },
        )
        # without the params: none of them (resolution_span alone, as before)
        self.assertEqual(line("", ""), {})

    def aspect(self, resolution, orientation="", flag="true"):
        self.labels |= {
            "PictureResolution": resolution,
            "PictureOrientation": orientation,
        }
        props = self.serve(resolution_span="3840", picture_aspect=flag)["properties"]
        return props.get("picture_aspect")

    def test_picture_aspect(self):
        # width over height in thousandths, rounded
        self.assertEqual(self.aspect("2000 x 1333"), "1500")
        self.assertEqual(self.aspect("493 x 599"), "823")
        self.assertEqual(self.aspect("1080 x 1080", "Top Left"), "1000")
        self.assertIn("Container(58).ListItem.PictureOrientation", self.reads)

    def test_picture_aspect_quarter_turn(self):
        # EXIF 5-8 are drawn turned: the edges swap; 1-4 (flips, half turn) don't
        for turned in ("Left Top", "Right Top", "Right Bottom", "Left Bottom"):
            self.assertEqual(self.aspect("4032 x 3024", turned), "750")
        for upright in ("Top Left", "Top Right", "Bottom Right", "Bottom Left"):
            self.assertEqual(self.aspect("4032 x 3024", upright), "1333")

    def test_picture_aspect_none(self):
        # a file Kodi can't read, an edge of 0, or the param off: no property
        self.assertIsNone(self.aspect(""))
        self.assertIsNone(self.aspect("0 x 0"))
        self.assertIsNone(self.aspect("2000 x 1333", flag=""))

    def test_picture_path(self):
        # with picture_aspect, the file it measured, even one Kodi can't read
        path = "/pictures/Munch/Munch - 'Madonna' (1894).jpg"
        self.labels["FileNameAndPath"], self.labels["Path"] = path, "/pictures/Munch/"
        for resolution in ("2000 x 1333", ""):
            self.labels["PictureResolution"] = resolution
            props = self.serve(resolution_span="3840", picture_aspect="true")
            self.assertEqual(props["properties"]["picture_path"], path)
            self.assertEqual(props["properties"]["picture_folder"], "/pictures/Munch/")
        props = self.serve(resolution_span="3840")["properties"]
        self.assertNotIn("picture_path", props)

    def test_picture_path_after_a_move(self):
        # focus moved between the reads: the labels may be two pictures', so none
        self.labels["FileNameAndPath"] = "/pictures/Munch/Madonna.jpg"
        read = progress.get_infolabels

        def moved(target, keys):  # the move lands just after the picture's labels
            values = read(target, keys)
            if "PictureOrientation" in keys:
                self.labels["FileNameAndPath"] = "/pictures/Munch/The Scream.jpg"
            return values

        with mock.patch.object(progress, "get_infolabels", moved):
            props = self.serve(resolution_span="3840", picture_aspect="true")
        self.assertEqual(props["properties"]["picture_path"], "")
        self.assertEqual(props["properties"]["picture_folder"], "")

    def test_picture_thumb(self):
        # with picture_thumb, the picture's own thumb, read with its other labels
        self.labels |= {
            "FileNameAndPath": "/pictures/Munch/Madonna.jpg",
            "Art(thumb)": "image://%2fpictures%2fMunch%2fMadonna.jpg/",
        }
        item = self.serve(resolution_span="3840", picture_thumb="true")
        self.assertEqual(item["art"], {"thumb": self.labels["Art(thumb)"]})
        self.assertNotIn("picture_path", item["properties"])  # that is picture_aspect's
        self.assertNotIn("art", self.serve(resolution_span="3840"))

    def test_picture_thumb_after_a_move(self):
        # focus moved between the reads: no thumb, as it may be the next picture's
        self.labels["FileNameAndPath"] = "/pictures/Munch/Madonna.jpg"
        read = progress.get_infolabels

        def moved(target, keys):
            values = read(target, keys)
            if "Art(thumb)" in keys:
                self.labels["FileNameAndPath"] = "/pictures/Munch/The Scream.jpg"
            return values

        with mock.patch.object(progress, "get_infolabels", moved):
            item = self.serve(resolution_span="3840", picture_thumb="true")
        self.assertNotIn("art", item)


class CentreTest(unittest.TestCase):
    """centre_id: the control's centre on the bar's, across; its y kept."""

    def test_centred_on_the_bar(self):
        controls = {
            4010: mock.Mock(getWidth=lambda: 0, getHeight=lambda: 0),
            4011: mock.Mock(),
            4016: mock.Mock(getWidth=lambda: 400, getY=lambda: 7),
        }

        def control(cid):
            if cid not in controls:
                raise RuntimeError(cid)
            return controls[cid]

        window = mock.Mock(getControl=control)
        rect = lambda **kwargs: (20, 30, 300, 4)
        with (
            mock.patch.object(progress, "Window", lambda wid: window),
            mock.patch.object(progress, "get_infolabels", lambda t, keys: {}),
            mock.patch.object(progress, "compute_rect", rect),
        ):
            pb = progress.ProgressBarManager("ListItem", 4010, 12003, 14)
            update = partial(
                pb.update, 50, opts=None, progress_id=4011, btn_id=4012, img_id=4013
            )
            update(img_h=None, centre_id=4016)
            controls[4016].setPosition.assert_called_once_with(-50, 7)  # 400 on 300
            update(img_h=None, centre_id=4099)  # none such: nothing else moves
            update(img_h=None, centre_id=None)
        controls[4016].setPosition.assert_called_once()


class FakeControl:
    """A control that keeps what it is set to and counts its setters."""

    def __init__(self, x: int, y: int, w: int, h: int) -> None:
        self.x, self.y, self.w, self.h, self.sets = x, y, w, h, 0

    def getX(self):
        return self.x

    def getY(self):
        return self.y

    def getWidth(self):
        return self.w

    def getHeight(self):
        return self.h

    def setPosition(self, x, y):
        self.x, self.y, self.sets = x, y, self.sets + 1

    def setWidth(self, w):
        self.w, self.sets = w, self.sets + 1

    def setHeight(self, h):
        self.h, self.sets = h, self.sets + 1


class UnchangedTest(unittest.TestCase):
    """update sets only what differs: a second serve of the same rect sets nothing."""

    def test_same_rect_sets_nothing(self):
        controls = {
            4010: FakeControl(0, 0, 0, 0),
            4011: FakeControl(0, 0, 100, 10),
            4012: FakeControl(0, 0, 20, 20),
            4013: FakeControl(5, 0, 100, 10),
            4014: FakeControl(0, 0, 100, 10),
            4016: FakeControl(0, 7, 400, 30),
        }
        window = mock.Mock(getControl=controls.__getitem__)
        with (
            mock.patch.object(progress, "Window", lambda wid: window),
            mock.patch.object(progress, "get_infolabels", lambda t, keys: {}),
            mock.patch.object(progress, "compute_rect", lambda **kw: (20, 30, 300, 4)),
        ):
            pb = progress.ProgressBarManager("ListItem", 4010, 12003, 14)
            update = partial(
                pb.update,
                opts=None,
                progress_id=4011,
                btn_id=4012,
                img_id=4013,
                img_h=2,
                centre_id=4016,
            )
            update(50)
            placed = {cid: vars(c).copy() for cid, c in controls.items()}
            # Base 1 + 2, bar 2, trailer 2, image 3, centre 1, thumb 1.
            self.assertEqual(sum(c.sets for c in controls.values()), 12)
            self.assertEqual(
                placed[4010], vars(FakeControl(20, 30, 300, 4)) | {"sets": 3}
            )
            self.assertEqual((placed[4013]["x"], placed[4013]["y"]), (5, 1))
            self.assertEqual((placed[4012]["x"], placed[4012]["y"]), (215, -8))
            update(50)
            self.assertEqual({cid: vars(c) for cid, c in controls.items()}, placed)
            update(100)
            self.assertEqual((controls[4012].x, controls[4012].sets), (280, 2))
            self.assertEqual(sum(c.sets for c in controls.values()), 13)


if __name__ == "__main__":
    unittest.main(verbosity=2)
