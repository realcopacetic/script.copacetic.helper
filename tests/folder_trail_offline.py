"""
Offline checks for a folder's trail (plugin/areas/labels.py folder_trail, trail_of):
the innermost source holding a folder, then the folders between; nothing at a source's
top; a multipath source's folders, merged or not; user details and Windows paths; a
folder outside every source by its parent's name, a plugin's by none; the served item
echoing the raw path, its label joined by separator. Run from the helper root:
python tests/folder_trail_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
vars(sys.modules["xbmc"]).update(  # imported names; nothing here calls them
    Monitor=None,
    getCacheThumbName=None,
    getLocalizedString=None,
    getSupportedMedia=None,
    AudioStreamDetail=None,
    SubtitleStreamDetail=None,
    VideoStreamDetail=None,
)
sys.modules["xbmcplugin"].SORT_METHOD_LASTPLAYED = 0
sys.path.insert(0, str(HELPER))

from resources.lib.plugin import handlers  # noqa: E402
from resources.lib.plugin.areas.labels import trail_of  # noqa: E402
from resources.lib.shared.parser import parse_plugin_argv  # noqa: E402

from areas import patch_areas  # noqa: E402


def multipath(*paths):
    """A multipath as Kodi builds it (CURL::Encode: lower-case escapes, all but -_.!())."""
    return "multipath://" + "".join(
        quote(p, safe="-_.!()").replace("%2F", "%2f") + "/" for p in paths
    )


PAINTINGS = {"label": "Paintings", "file": "/mnt/art/paintings/"}
MERGED = {"label": "Prints", "file": multipath("/mnt/a/prints/", "smb://nas/prints/")}


class TrailTest(unittest.TestCase):
    def test_source_top(self):
        self.assertEqual(trail_of("/mnt/art/paintings/", [PAINTINGS]), [])

    def test_in_source(self):
        self.assertEqual(
            trail_of("/mnt/art/paintings/Munch/", [PAINTINGS]), ["Paintings"]
        )
        self.assertEqual(
            trail_of("/mnt/art/paintings/Painters/Munch/Late/", [PAINTINGS]),
            ["Paintings", "Painters", "Munch"],
        )

    def test_innermost_source(self):
        munch = {"label": "Munch", "file": "/mnt/art/paintings/Munch/"}
        path = "/mnt/art/paintings/Munch/Late/"
        self.assertEqual(trail_of(path, [PAINTINGS, munch]), ["Munch"])
        self.assertEqual(trail_of(path, [munch, PAINTINGS]), ["Munch"])

    def test_whole_folder_prefix(self):
        # /mnt/art/paintings/ isn't a folder of /mnt/art/painting/.
        other = {"label": "Other", "file": "/mnt/art/painting"}
        self.assertEqual(
            trail_of("/mnt/art/paintings/Munch/", [other, PAINTINGS]), ["Paintings"]
        )

    def test_multipath(self):
        self.assertEqual(trail_of(MERGED["file"], [MERGED]), [])
        # A subfolder in one of its folders only is that folder's own path.
        self.assertEqual(trail_of("smb://nas/prints/Hokusai/", [MERGED]), ["Prints"])
        merged = multipath("/mnt/a/prints/Hokusai/", "smb://nas/prints/Hokusai/")
        self.assertEqual(trail_of(merged, [MERGED]), ["Prints"])
        deeper = multipath(
            "/mnt/a/prints/Hokusai/Waves/", "smb://nas/prints/Hokusai/Waves/"
        )
        self.assertEqual(trail_of(deeper, [MERGED]), ["Prints", "Hokusai"])

    def test_multipath_escapes(self):
        spaced = {"label": "Old Masters", "file": multipath("/mnt/old masters/")}
        path = multipath("/mnt/old masters/Dürer+Co/Prints/")
        # The member decodes to the real folder; its name decodes again, as Kodi's
        # label for a local "Dürer+Co" does (GetTitleFromPath).
        self.assertEqual(trail_of(path, [spaced]), ["Old Masters", "Dürer Co"])

    def test_user_details(self):
        # JSON-RPC strips a source's user only for smb://; Container.FolderPath always.
        ftp = {"label": "FTP", "file": "ftp://ash:secret@nas/pictures/"}
        path = "ftp://nas/pictures/Painters/Munch/"
        self.assertEqual(trail_of(path, [ftp]), ["FTP", "Painters"])

    def test_windows(self):
        drive = {"label": "Pictures", "file": "D:\\Pictures\\"}
        path = "D:\\Pictures\\Painters\\Munch\\"
        self.assertEqual(trail_of(path, [drive]), ["Pictures", "Painters"])

    def test_outside_sources(self):
        self.assertEqual(
            trail_of("/home/ash/Painters/Munch/", [PAINTINGS]), ["Painters"]
        )
        self.assertEqual(trail_of("smb://nas/share/", []), ["nas"])
        self.assertEqual(trail_of("D:\\Munch\\", []), ["D:"])
        self.assertEqual(trail_of("/", []), [])

    def test_not_walkable(self):
        self.assertEqual(trail_of("plugin://plugin.image.x/?folder=a/b/", []), [])
        self.assertEqual(trail_of("upnp://1234/0/17/", []), [])
        self.assertEqual(trail_of("zip://%2fmnt%2fa.zip/inner/", [PAINTINGS]), [])

    def test_not_walkable_source(self):
        # A UPnP item's path is its server's uuid and an object id, not names.
        upnp = {"label": "UPnP devices", "file": "upnp://"}
        self.assertEqual(trail_of("upnp://0f1e-uuid/64%241/", [upnp]), [])
        addon = {"label": "Addon", "file": "plugin://plugin.image.x/"}
        self.assertEqual(trail_of("plugin://plugin.image.x/?folder=a/b/", [addon]), [])

    def test_decoded(self):
        # Kodi's GetTitleFromPath decodes a folder's label (CURL::Decode, + a space).
        dav = {"label": "NAS", "file": "davs://nas/My%20Pics/"}
        path = "davs://nas/My%20Pics/Old%20Masters/Rembrandt/"
        self.assertEqual(trail_of(path, [dav]), ["NAS", "Old Masters"])
        self.assertEqual(trail_of("/mnt/Old+Masters/Rembrandt/", []), ["Old Masters"])


class ServeTest(unittest.TestCase):
    def serve(self, query):
        """
        Run folder_trail() as plugin/main.py would, Files.GetSources stubbed.

        :param query: The raw query, as Kodi hands it over.
        :return: What it returned, and the JSON-RPC calls made.
        """
        calls = []

        def json_call(method, params, parent):
            calls.append((method, params))
            return {"result": {"sources": [PAINTINGS, MERGED]}}

        params = parse_plugin_argv(["", "", query])
        with patch_areas(
            json_call=json_call,
            set_items=lambda items: items,
            plugin_path=lambda name: name,
        ):
            items = handlers.PluginHandlers(params, query=query).folder_trail()
        return items, calls

    def test_echo_and_separator(self):
        path = "/mnt/art/paintings/Painters/Munch/"
        query = f"?info=folder_trail&media=pictures&path={path}&separator=%20%20›%20%20"
        (item,), calls = self.serve(query)
        self.assertEqual(calls, [("Files.GetSources", {"media": "pictures"})])
        self.assertEqual(item["label"], "Paintings  ›  Painters")
        self.assertEqual(item["properties"], {"path": path})

    def test_raw_multipath(self):
        path = multipath("/mnt/a/prints/Hokusai/", "smb://nas/prints/Hokusai/")
        (item,), _ = self.serve(f"?info=folder_trail&media=pictures&path={path}")
        self.assertEqual(item["properties"]["path"], path)
        self.assertEqual(item["label"], "Prints")

    def test_source_top(self):
        query = "?info=folder_trail&media=pictures&path=/mnt/art/paintings/"
        (item,), _ = self.serve(query)
        self.assertEqual(item["label"], "")

    def test_required(self):
        items, calls = self.serve("?info=folder_trail&media=pictures")
        self.assertIsNone(items)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
