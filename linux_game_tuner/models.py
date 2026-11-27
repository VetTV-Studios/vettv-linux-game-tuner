"""Shared dataclasses for discovered games and planned tunings."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any


STORE_STEAM = "steam"
STORE_HEROIC = "heroic"


@dataclass
class Game:
    id: str
    name: str
    store: str
    appid: str | None = None
    storefront: str | None = None  # steam, epic, gog, amazon
    install_dir: str | None = None
    executable: str | None = None
    native_linux: bool = False
    launch_options: str = ""
    heroic_config_path: str | None = None
    heroic_app_name: str | None = None
    steam_userdata: str | None = None
    source_files: list[str] = field(default_factory=list)

    @property
    def protondb_appid(self) -> str | None:
        return self.appid if self.store == STORE_STEAM and self.appid else None

    @property
    def wine_conf_stem(self) -> str:
        exe = (self.executable or self.name).strip()
        stem = exe.replace("\\", "/").split("/")[-1]
        if stem.lower().endswith(".exe"):
            stem = stem[:-4]
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "-" for ch in stem)
        return safe or self.id


@dataclass
class TuningPlan:
    game_id: str
    launch_options: str
    mangohud_preset: str = "off"
    mangohud_conf: str | None = None
    mangohud_path: str | None = None
    scx_scheduler: str = "none"
    scx_preview: str = ""
    notes: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def with_updates(self, **kwargs: Any) -> "TuningPlan":
        return replace(self, **kwargs)
