"""Curated community tweak presets (env vars + wrappers), never invented scores."""

from __future__ import annotations

from dataclasses import dataclass

from .launch_options import GAMEMODE_WRAPPER


@dataclass(frozen=True)
class TweakPreset:
    id: str
    label: str
    description: str
    env: dict[str, str]
    wrappers: tuple[str, ...] = ()
    recommend_for: tuple[str, ...] = ()  # optional appids or tags


PRESETS: list[TweakPreset] = [
    TweakPreset(
        id="gamemode",
        label="GameMode",
        description="Wrap the game with gamemoderun so Feral GameMode can request performance CPU governor and I/O hints.",
        env={},
        wrappers=(GAMEMODE_WRAPPER,),
    ),
    TweakPreset(
        id="nvapi",
        label="Proton NVAPI",
        description="PROTON_ENABLE_NVAPI=1 exposes NVIDIA extensions used by DLSS, Reflex, and some overlays under Proton.",
        env={"PROTON_ENABLE_NVAPI": "1"},
        recommend_for=("1091500", "nvidia"),
    ),
    TweakPreset(
        id="dxvk-async",
        label="DXVK Async",
        description="DXVK_ASYNC=1 (older community builds) compiles pipelines asynchronously to reduce hitching. Has no effect on current upstream DXVK.",
        env={"DXVK_ASYNC": "1"},
    ),
    TweakPreset(
        id="wayland",
        label="Proton Wayland",
        description="PROTON_ENABLE_WAYLAND=1 prefers a Wayland-native Proton path on compositors that support it (fewer XWayland issues).",
        env={"PROTON_ENABLE_WAYLAND": "1"},
    ),
    TweakPreset(
        id="fsr",
        label="Wine Fullscreen FSR",
        description="WINE_FULLSCREEN_FSR=1 with a moderate strength enables AMD FidelityFX Super Resolution in the Wine fullscreen path.",
        env={"WINE_FULLSCREEN_FSR": "1", "WINE_FULLSCREEN_FSR_STRENGTH": "2"},
        recommend_for=("handheld",),
    ),
    TweakPreset(
        id="fsync",
        label="Keep Fsync/Esync",
        description="Explicitly leave Proton's futex sync on (the default). Use this to undo a previous PROTON_NO_FSYNC / PROTON_NO_ESYNC.",
        env={"PROTON_NO_FSYNC": "0", "PROTON_NO_ESYNC": "0"},
    ),
    TweakPreset(
        id="hdr",
        label="HDR (Proton)",
        description="PROTON_ENABLE_HDR=1 requests HDR output on displays and compositors that support it.",
        env={"PROTON_ENABLE_HDR": "1"},
    ),
]


PRESET_BY_ID = {preset.id: preset for preset in PRESETS}


def recommended_ids(appid: str | None, *, handheld: bool = False, nvidia: bool = False) -> list[str]:
    ids = ["gamemode"]
    if nvidia or appid in {"1091500", "1938090"}:
        ids.append("nvapi")
    if handheld:
        ids.append("fsr")
    return ids
