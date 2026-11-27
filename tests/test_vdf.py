"""Valve VDF parse/serialize and LaunchOptions-preserving edits."""

from __future__ import annotations

import unittest
from pathlib import Path
import tempfile

from linux_game_tuner import vdf
from linux_game_tuner.steam import set_launch_options, write_launch_options


SAMPLE = '''
// comment should be ignored
"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"1091500"
					{
						"LastPlayed"		"1730000000"
						"LaunchOptions"		"-skipStartScreen"
						"cloud"		"1"
					}
					"730"
					{
						"cloud"		"1"
					}
				}
				"StartMenuConfig"
				{
					"games"		"1"
				}
			}
		}
	}
	"streaming_v2"
	{
		"EnableStreaming"		"1"
	}
}
'''.lstrip()


class VDFTests(unittest.TestCase):
    def test_round_trip_structure(self) -> None:
        doc = vdf.loads(SAMPLE)
        store = doc.child("UserLocalConfigStore")
        self.assertIsNotNone(store)
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "1091500", "LaunchOptions"),
            "-skipStartScreen",
        )
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "streaming_v2", "EnableStreaming"),
            "1",
        )
        again = vdf.loads(vdf.dumps(doc))
        self.assertEqual(
            again.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "1091500", "cloud"),
            "1",
        )

    def test_escapes_and_comments(self) -> None:
        text = r'''
"Root"
{
	"path"		"C:\\Games\"quoted\""
	"note"		"line\nbreak"
}
'''.lstrip()
        doc = vdf.loads("// leading\n" + text)
        root = doc.child("Root")
        self.assertIsNotNone(root)
        self.assertIn("Games", root.get_str("path"))
        self.assertIn("\n", root.get_str("note"))

    def test_set_launch_options_preserves_siblings(self) -> None:
        doc = vdf.loads(SAMPLE)
        set_launch_options(doc, "1091500", "gamemoderun %command% -skipStartScreen")
        apps = doc.path_get("UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        assert isinstance(apps, vdf.VDFObject)
        game = apps.child("1091500")
        assert game is not None
        self.assertEqual(game.get_str("LastPlayed"), "1730000000")
        self.assertEqual(game.get_str("cloud"), "1")
        self.assertEqual(game.get_str("LaunchOptions"), "gamemoderun %command% -skipStartScreen")
        # Unrelated branches survive.
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "StartMenuConfig", "games"),
            "1",
        )
        self.assertEqual(doc.path_get_str("UserLocalConfigStore", "streaming_v2", "EnableStreaming"), "1")

    def test_adds_launch_options_when_missing_without_dropping_keys(self) -> None:
        doc = vdf.loads(SAMPLE)
        set_launch_options(doc, "730", "mangohud %command%")
        game = doc.path_get("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "730")
        assert isinstance(game, vdf.VDFObject)
        self.assertEqual(game.get_str("cloud"), "1")
        self.assertEqual(game.get_str("LaunchOptions"), "mangohud %command%")

    def test_case_insensitive_path(self) -> None:
        text = '"userlocalconfigstore" { "software" { "valve" { "steam" { "apps" { "1" { "launchoptions" "x" } } } } } }'
        doc = vdf.loads(text)
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "1", "LaunchOptions"),
            "x",
        )

    def test_write_does_not_require_existing_app_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "localconfig.vdf"
            path.write_text(SAMPLE, encoding="utf-8")
            updated = write_launch_options(path, "620", "-console")
            doc = vdf.loads(updated)
            self.assertEqual(
                doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "620", "LaunchOptions"),
                "-console",
            )
            # Original game still present with siblings intact.
            self.assertEqual(
                doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "1091500", "cloud"),
                "1",
            )


if __name__ == "__main__":
    unittest.main()
