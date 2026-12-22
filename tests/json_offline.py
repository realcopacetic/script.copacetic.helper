"""
Offline checks for JSON files (shared/json.py write_json): one written into a folder
that isn't there yet, as the helper's add-on data isn't on a new profile, makes the
folder and leaves only the file; one already there is replaced.
Run from the helper root: python tests/json_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.shared.json import read_json, write_json  # noqa: E402


class WriteJson(unittest.TestCase):
    def test_a_missing_folder_is_made(self):
        path = STAGE / "addon_data" / "script.test" / "state.json"
        for content in ({"rows": [1]}, {"rows": [2]}):
            write_json(path, content)
            self.assertEqual(read_json(path), content)
            self.assertEqual([*path.parent.iterdir()], [path])


if __name__ == "__main__":
    unittest.main()
