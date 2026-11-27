"""Steam libraryfolders/appmanifest and Heroic installed.json / GamesConfig parsing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linux_game_tuner import demo, discovery, heroic, steam
from linux_game_tuner.paths import Roots, UnsafePathError, is_forbidden_system_path


class IsolationTests(unittest.TestCase):
    def test_real_steam_home_is_forbidden(self) -> None:
        self.assertTrue(is_forbidden_system_path(Path("/home/box/.steam")))
        self.assertTrue(is_forbidden_system_path(Path("/home/box/.local/share/Steam/steamapps")))
        self.assertTrue(is_forbidden_system_path(Path("/home/box/.config/heroic")))
        self.assertTrue(is_forbidden_system_path(Path("/home/box/.config/MangoHud")))

    def test_fixture_layout_is_allowed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="lgt-") as tmp:
            root = Path(tmp)
            (root / ".steam" / "steam").mkdir(parents=True)
            self.assertFalse(is_forbidden_system_path(root / ".steam" / "steam"))
            Roots(config_root=root)  # must not raise

    def test_roots_reject_real_home_steam(self) -> None:
        with self.assertRaises(UnsafePathError):
            Roots(config_root=Path("/home/box/.steam"))


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lgt-")
        self.roots = Roots(config_root=Path(self.tmp.name))
        demo.seed(self.roots)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_steam_parses_libraryfolders_and_acf(self) -> None:
        games = steam.discover_games(self.roots)
        names = {g.name: g for g in games}
        self.assertIn("Cyberpunk 2077", names)
        self.assertIn("Counter-Strike 2", names)
        self.assertIn("Baldur's Gate 3", names)
        cp = names["Cyberpunk 2077"]
        self.assertEqual(cp.appid, "1091500")
        self.assertEqual(cp.store, "steam")
        self.assertEqual(cp.launch_options, "-skipStartScreen")
        self.assertFalse(cp.native_linux)
        cs = names["Counter-Strike 2"]
        self.assertTrue(cs.native_linux)
        # Second library folder (Baldur's Gate 3) is picked up.
        self.assertEqual(names["Baldur's Gate 3"].appid, "1086940")

    def test_heroic_parses_epic_and_gog(self) -> None:
        games = heroic.discover_games(self.roots)
        by_name = {g.name: g for g in games}
        self.assertIn("Control", by_name)
        self.assertIn("Hades", by_name)
        self.assertIn("Celeste", by_name)
        self.assertEqual(by_name["Control"].storefront, "epic")
        self.assertEqual(by_name["Celeste"].storefront, "gog")
        self.assertIn("PROTON_ENABLE_NVAPI=1", by_name["Control"].launch_options)
        self.assertIn("gamemoderun", by_name["Hades"].launch_options)
        self.assertIn("--force-opengl", by_name["Outer Wilds"].launch_options)

    def test_unified_discovery(self) -> None:
        games = discovery.discover_games(self.roots)
        stores = {g.store for g in games}
        self.assertEqual(stores, {"steam", "heroic"})
        self.assertGreaterEqual(len(games), 10)


if __name__ == "__main__":
    unittest.main()
