"""
Offline checks for set_kodi_setting (script/actions.py), JSON-RPC stubbed: the value,
text as every param is, is sent as the type the setting holds now.
Run from the helper root: python tests/kodi_setting_offline.py
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from build_offline import HELPER, install_stubs

STAGE = Path(tempfile.mkdtemp())
install_stubs(HELPER, STAGE, STAGE, verbose=False)
sys.path.insert(0, str(HELPER))

from resources.lib.script import actions  # noqa: E402

ID = "filelists.showparentdiritems"


class KodiSetting(unittest.TestCase):
    def test_the_value_takes_the_settings_type(self):
        for current, value, sent in (
            (True, "false", False),
            (False, "true", True),
            (5, "30", 30),
            (1.0, "2", 2.0),
            ("a", "30", "30"),
        ):
            with self.subTest(current=current, value=value):
                reply = {"result": {"value": current}}
                with patch.object(actions, "json_call", return_value=reply) as rpc:
                    actions.REGISTRY["set_kodi_setting"](id=ID, value=value)
                self.assertEqual(rpc.call_args.args, ("Settings.SetSettingValue",))
                params = rpc.call_args.kwargs["params"]
                self.assertEqual(params, {"setting": ID, "value": sent})
                self.assertIs(type(params["value"]), type(sent))


if __name__ == "__main__":
    unittest.main()
