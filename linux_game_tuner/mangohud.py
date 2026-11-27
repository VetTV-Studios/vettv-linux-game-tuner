"""MangoHud per-game presets and clean .conf / MANGOHUD_CONFIG generation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .models import Game
from .paths import Roots

PRESET_OFF = "off"
PRESET_MINIMAL = "minimal-fps"
PRESET_COMPACT = "compact-broadcast"
PRESET_FULL = "full-telemetry"

PRESET_LABELS = {
    PRESET_OFF: "Off",
    PRESET_MINIMAL: "Minimal FPS",
    PRESET_COMPACT: "Compact Broadcast",
    PRESET_FULL: "Full Telemetry",
}

# Inline MANGOHUD_CONFIG= values (comma-separated, no spaces needed).
INLINE_CONFIG = {
    PRESET_MINIMAL: "fps_only,legacy_layout=0,background_alpha=0,font_size=24,position=top-right",
    PRESET_COMPACT: (
        "legacy_layout=0,horizontal,fps,frametime,cpu_temp,gpu_temp,"
        "ram,vram,background_alpha=0.4,font_size=20,position=top-left"
    ),
    PRESET_FULL: (
        "legacy_layout=0,fps,frametime,frame_count,cpu_stats,gpu_stats,"
        "cpu_temp,gpu_temp,ram,vram,io_read,io_write,wine,gamemode,"
        "vkbasalt,throttling_status,core_load,background_alpha=0.5,"
        "font_size=18,position=top-left"
    ),
}

CONF_BODIES = {
    PRESET_MINIMAL: """# VetTV Linux Game Tuner — Minimal FPS
# Generated file. Safe to delete; Restore will put the previous file back.
legacy_layout=0
fps_only
background_alpha=0
font_size=24
position=top-right
""",
    PRESET_COMPACT: """# VetTV Linux Game Tuner — Compact Broadcast
# Generated file. Safe to delete; Restore will put the previous file back.
legacy_layout=0
horizontal
fps
frametime
cpu_temp
gpu_temp
ram
vram
background_alpha=0.4
font_size=20
position=top-left
""",
    PRESET_FULL: """# VetTV Linux Game Tuner — Full Telemetry
# Generated file. Safe to delete; Restore will put the previous file back.
legacy_layout=0
fps
frametime
frame_count
cpu_stats
gpu_stats
cpu_temp
gpu_temp
ram
vram
io_read
io_write
wine
gamemode
vkbasalt
throttling_status
core_load
background_alpha=0.5
font_size=18
position=top-left
""",
}


@dataclass(frozen=True)
class MangoHudPlan:
    preset: str
    conf_text: str | None
    conf_path: Path | None
    inline_config: str | None
    env: dict[str, str | None]
    enable_wrapper: bool

    def as_dict(self) -> dict:
        return {
            "preset": self.preset,
            "conf_path": str(self.conf_path) if self.conf_path else None,
            "inline_config": self.inline_config,
            "env": self.env,
            "enable_wrapper": self.enable_wrapper,
        }


def normalize_preset(value: str) -> str:
    key = (value or PRESET_OFF).strip().lower().replace(" ", "-").replace("_", "-")
    aliases = {
        "off": PRESET_OFF,
        "none": PRESET_OFF,
        "minimal": PRESET_MINIMAL,
        "minimal-fps": PRESET_MINIMAL,
        "fps": PRESET_MINIMAL,
        "compact": PRESET_COMPACT,
        "compact-broadcast": PRESET_COMPACT,
        "broadcast": PRESET_COMPACT,
        "full": PRESET_FULL,
        "full-telemetry": PRESET_FULL,
        "telemetry": PRESET_FULL,
    }
    if key not in aliases:
        raise ValueError(f"unknown MangoHud preset: {value!r}")
    return aliases[key]


def conf_filename(game: Game) -> str:
    return f"wine-{game.wine_conf_stem}.conf"


def plan_for(game: Game, roots: Roots, preset: str) -> MangoHudPlan:
    preset = normalize_preset(preset)
    path = roots.mangohud_dir(create=False) / conf_filename(game)
    if preset == PRESET_OFF:
        return MangoHudPlan(
            preset=preset,
            conf_text=None,
            conf_path=path,
            inline_config=None,
            env={"MANGOHUD_CONFIG": None, "MANGOHUD_CONFIGFILE": None, "MANGOHUD": None},
            enable_wrapper=False,
        )
    inline = INLINE_CONFIG[preset]
    return MangoHudPlan(
        preset=preset,
        conf_text=CONF_BODIES[preset],
        conf_path=path,
        inline_config=inline,
        env={
            "MANGOHUD_CONFIGFILE": str(path),
            "MANGOHUD_CONFIG": None,
        },
        enable_wrapper=True,
    )
