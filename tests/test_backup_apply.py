"""Reversible apply with SHA-256 verified, byte-for-byte backup/restore."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from linux_game_tuner import apply as apply_mod
from linux_game_tuner import backup, demo, discovery, mangohud, steam, vdf
from linux_game_tuner.paths import Roots


class BackupApplyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="lgt-apply-")
        self.roots = Roots(config_root=Path(self.tmp.name))
        demo.seed(self.roots)
        self.game = discovery.get_game(self.roots, "steam:1091500")
        self.localconfig = Path(self.game.steam_userdata)  # type: ignore[arg-type]
        self.original_bytes = self.localconfig.read_bytes()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_apply_backups_and_restore_is_byte_for_byte(self) -> None:
        plan = apply_mod.build_plan(
            self.game,
            self.roots,
            mangohud_preset=mangohud.PRESET_COMPACT,
            scx_scheduler="scx_bpfland",
            gamemode=True,
            env_updates={"PROTON_ENABLE_NVAPI": "1"},
        )
        preview = apply_mod.preview(self.game, self.roots, plan)
        self.assertTrue(preview.has_changes)
        diff = preview.unified_diff()
        self.assertIn("LaunchOptions", diff)
        self.assertIn("wine-Cyberpunk2077.conf", diff)
        self.assertIn("scx_bpfland", diff)

        manifest = apply_mod.apply(preview, self.roots, note="test apply")
        backup.verify_snapshot(manifest)
        new_bytes = self.localconfig.read_bytes()
        self.assertNotEqual(new_bytes, self.original_bytes)
        # Launch options actually changed, siblings survived.
        opts = steam.read_launch_options(self.localconfig, "1091500")
        self.assertIn("gamemoderun", opts)
        self.assertIn("mangohud", opts)
        self.assertIn("PROTON_ENABLE_NVAPI=1", opts)
        self.assertIn("-skipStartScreen", opts)
        doc = vdf.load(self.localconfig)
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "Software", "Valve", "Steam", "apps", "1091500", "cloud"),
            "1",
        )
        self.assertEqual(
            doc.path_get_str("UserLocalConfigStore", "streaming_v2", "EnableStreaming"),
            "1",
        )
        hud_path = Path(plan.mangohud_path or "")
        self.assertTrue(hud_path.is_file())
        self.assertIn("horizontal", hud_path.read_text(encoding="utf-8"))

        restored = apply_mod.revert(self.roots, manifest.id)
        self.assertIn(self.localconfig, restored)
        self.assertEqual(self.localconfig.read_bytes(), self.original_bytes)
        self.assertFalse(hud_path.exists())  # conf did not exist before apply

    def test_heroic_apply_and_restore(self) -> None:
        game = discovery.get_game(self.roots, "heroic:Control")
        cfg_path = Path(game.heroic_config_path or "")
        original = cfg_path.read_bytes()
        plan = apply_mod.build_plan(
            game,
            self.roots,
            mangohud_preset=mangohud.PRESET_MINIMAL,
            scx_scheduler="scx_lavd",
            gamemode=True,
            env_updates={"DXVK_ASYNC": "1"},
        )
        preview = apply_mod.preview(game, self.roots, plan)
        manifest = apply_mod.apply(preview, self.roots, note="heroic apply")
        payload = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg = payload["Control"]
        keys = {item["key"]: item["value"] for item in cfg["enviromentOptions"]}
        self.assertEqual(keys.get("DXVK_ASYNC"), "1")
        self.assertEqual(keys.get("PROTON_ENABLE_NVAPI"), "1")  # pre-existing, preserved via launch merge
        wrappers = [item["value"] for item in cfg["wrapperOptions"]]
        self.assertIn("gamemoderun", wrappers)
        self.assertIn("mangohud", wrappers)
        apply_mod.revert(self.roots, manifest.id)
        self.assertEqual(cfg_path.read_bytes(), original)

    def test_sha256_mismatch_refuses_restore(self) -> None:
        path = self.roots.backup_root
        manifest = backup.snapshot([self.localconfig], path, note="tamper")
        snap = Path(manifest.root) / "files" / manifest.files[0].rel
        snap.write_bytes(snap.read_bytes() + b"\x00")
        with self.assertRaises(backup.BackupError):
            backup.verify_snapshot(manifest)
        with self.assertRaises(backup.BackupError):
            backup.restore(manifest)


if __name__ == "__main__":
    unittest.main()
