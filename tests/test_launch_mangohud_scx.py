"""Launch-option composition, MangoHud presets, and sched-ext preview generation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linux_game_tuner import launch_options, mangohud, sched_ext
from linux_game_tuner.models import Game
from linux_game_tuner.paths import Roots


class LaunchOptionsTests(unittest.TestCase):
    def test_preserves_user_args_when_adding_managed_flags(self) -> None:
        existing = "PROTON_USE_WINED3D=1 %command% -novid -freq 144"
        result = launch_options.compose(
            existing,
            gamemode=True,
            mangohud=True,
            env_updates={"PROTON_ENABLE_NVAPI": "1", "PROTON_USE_WINED3D": None},
        )
        self.assertIn("gamemoderun", result)
        self.assertIn("mangohud", result)
        self.assertIn("PROTON_ENABLE_NVAPI=1", result)
        self.assertNotIn("PROTON_USE_WINED3D", result)
        self.assertIn("%command%", result)
        self.assertIn("-novid", result)
        self.assertIn("-freq", result)
        self.assertIn("144", result)
        # Wrapper order: gamemoderun then mangohud, both before %command%.
        self.assertLess(result.index("gamemoderun"), result.index("mangohud"))
        self.assertLess(result.index("mangohud"), result.index("%command%"))

    def test_does_not_drop_unmanaged_env_or_wrapper(self) -> None:
        existing = "mywrapper WINEDLLOVERRIDES=\"dxgi=n,b\" %command% --user"
        result = launch_options.compose(existing, gamemode=True, env_updates={"DXVK_ASYNC": "1"})
        self.assertIn("mywrapper", result)
        self.assertIn("WINEDLLOVERRIDES=", result)
        self.assertIn("dxgi=n,b", result)
        self.assertIn("DXVK_ASYNC=1", result)
        self.assertIn("--user", result)

    def test_removing_managed_flags_keeps_user_args(self) -> None:
        existing = "gamemoderun mangohud PROTON_ENABLE_NVAPI=1 %command% -skipStartScreen"
        result = launch_options.compose(
            existing,
            gamemode=False,
            mangohud=False,
            env_updates={"PROTON_ENABLE_NVAPI": None},
        )
        self.assertNotIn("gamemoderun", result)
        self.assertNotIn("mangohud", result)
        self.assertNotIn("PROTON_ENABLE_NVAPI", result)
        self.assertEqual(result, "-skipStartScreen")

    def test_bare_args_without_command(self) -> None:
        existing = "-novid"
        result = launch_options.compose(existing, gamemode=True)
        self.assertEqual(result, "gamemoderun %command% -novid")

    def test_quoted_env_round_trip(self) -> None:
        text = 'WINEDLLOVERRIDES="dxgi=n,b" %command%'
        parsed = launch_options.parse(text)
        self.assertEqual(parsed.env["WINEDLLOVERRIDES"], "dxgi=n,b")
        self.assertIn("dxgi=n,b", parsed.compose())

    def test_gamescope_prefix_is_preserved(self) -> None:
        existing = "gamescope -W 1920 -H 1080 -- %command% -novid"
        result = launch_options.compose(existing, gamemode=True)
        self.assertIn("gamescope", result)
        self.assertIn("-W", result)
        self.assertIn("1920", result)
        self.assertIn("gamemoderun", result)
        self.assertIn("-novid", result)


class MangoHudTests(unittest.TestCase):
    def test_presets_generate_conf_and_inline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="lgt-mh-") as tmp:
            roots = Roots(config_root=Path(tmp))
            game = Game(id="steam:1091500", name="Cyberpunk 2077", store="steam", executable="Cyberpunk2077.exe")
            for preset in (
                mangohud.PRESET_MINIMAL,
                mangohud.PRESET_COMPACT,
                mangohud.PRESET_FULL,
            ):
                plan = mangohud.plan_for(game, roots, preset)
                self.assertTrue(plan.enable_wrapper)
                self.assertIsNotNone(plan.conf_text)
                self.assertIn("legacy_layout=0", plan.conf_text or "")
                self.assertTrue(str(plan.conf_path).endswith("wine-Cyberpunk2077.conf"))
                self.assertIn("MANGOHUD_CONFIGFILE", plan.env)
                self.assertTrue(plan.inline_config)
            off = mangohud.plan_for(game, roots, "off")
            self.assertFalse(off.enable_wrapper)
            self.assertIsNone(off.conf_text)
            self.assertIsNone(off.env["MANGOHUD_CONFIGFILE"])

    def test_alias_names(self) -> None:
        self.assertEqual(mangohud.normalize_preset("Compact Broadcast"), mangohud.PRESET_COMPACT)
        self.assertEqual(mangohud.normalize_preset("FPS"), mangohud.PRESET_MINIMAL)


class SchedExtTests(unittest.TestCase):
    def test_detects_installed_and_active_from_probe(self) -> None:
        with tempfile.TemporaryDirectory(prefix="lgt-scx-") as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            for name in ("scx_bpfland", "scx_lavd"):
                path = root / "bin" / name
                path.write_text("#!/bin/sh\n")
                path.chmod(0o755)
            sysfs = root / "sched_ext"
            (sysfs / "root").mkdir(parents=True)
            (sysfs / "state").write_text("enabled\n")
            (sysfs / "root" / "ops").write_text("scx_lavd\n")
            status = sched_ext.detect(probe_root=root, path="")
            self.assertIn("scx_bpfland", status.available)
            self.assertIn("scx_lavd", status.available)
            self.assertNotIn("scx_rusty", status.available)
            self.assertEqual(status.active, "scx_lavd")
            self.assertTrue(status.kernel_support)

    def test_recommendations_and_preview_do_not_need_root(self) -> None:
        self.assertEqual(sched_ext.recommend_for("Cyberpunk 2077"), "scx_bpfland")
        self.assertEqual(sched_ext.recommend_for("Counter-Strike 2"), "scx_lavd")
        plan = sched_ext.generate_plan("scx_lavd", recommended="scx_lavd", game_name="CS2")
        preview = plan.preview_text()
        self.assertIn("SCX_SCHEDULER=scx_lavd", preview)
        self.assertIn("systemd", preview.lower())
        self.assertIn("does not require root", preview.lower() + "nothing here is applied (no root required)".lower())
        self.assertTrue(plan.requires_root_to_apply)
        self.assertIn("scx_lavd", plan.wrapper_script)
        self.assertIn("does not escalate", plan.wrapper_script)

    def test_none_scheduler_preview(self) -> None:
        plan = sched_ext.generate_plan("none")
        self.assertIn("systemctl stop scx.service", plan.shell_command)


if __name__ == "__main__":
    unittest.main()
