"""Isolated path resolution for demo, tests, and (optional) real-home use.

Tests and `--demo` always run under a config root that is not the real
user home. Production may use $HOME when the user explicitly runs without
`--demo` / `--config-root`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "linux-game-tuner"

# Real-system locations that automated tests and --demo must never write.
FORBIDDEN_SUFFIXES = (
    "/.steam",
    "/.steam/steam",
    "/.local/share/Steam",
    "/.config/heroic",
    "/.config/MangoHud",
    "/.var/app/com.valvesoftware.Steam",
    "/.var/app/com.heroicgameslauncher.hgl",
)

STEAM_STEAMAPPS_CANDIDATES = (
    Path("Steam/steamapps"),
    Path(".local/share/Steam/steamapps"),
    Path(".steam/steam/steamapps"),
    Path(".steam/root/steamapps"),
    Path(".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps"),
    Path(".var/app/com.valvesoftware.Steam/data/Steam/steamapps"),
)

STEAM_USERDATA_CANDIDATES = (
    Path("Steam/userdata"),
    Path(".local/share/Steam/userdata"),
    Path(".steam/steam/userdata"),
    Path(".steam/root/userdata"),
    Path(".var/app/com.valvesoftware.Steam/.local/share/Steam/userdata"),
    Path(".var/app/com.valvesoftware.Steam/data/Steam/userdata"),
)

HEROIC_CANDIDATES = (
    Path("heroic"),
    Path(".config/heroic"),
    Path(".var/app/com.heroicgameslauncher.hgl/config/heroic"),
    Path(".var/app/com.heroicgameslauncher.hgl/config/heroic/config"),
)

MANGOHUD_CANDIDATES = (
    Path("MangoHud"),
    Path(".config/MangoHud"),
    Path(".var/app/org.freedesktop.Platform.VulkanLayer.MangoHud/config/MangoHud"),
)


class UnsafePathError(RuntimeError):
    """Raised when a test or demo would touch a real system config tree."""


def is_forbidden_system_path(path: Path) -> bool:
    resolved = path.expanduser().resolve()
    text = str(resolved)
    if text in {"/etc", "/usr", "/usr/local", "/home", "/root"}:
        return True
    for suffix in FORBIDDEN_SUFFIXES:
        if text.endswith(suffix) or f"{suffix}/" in text:
            # Only treat as forbidden when it lives under a real home, not a fixture
            # that happens to use the same relative layout under config-root.
            parts = resolved.parts
            if len(parts) >= 3 and parts[1] == "home" and "/linux-game-tuner/" not in text + "/":
                # /home/<user>/.steam/... is forbidden unless it is clearly inside
                # an isolated config root that itself contains our app dir.
                home_root = Path(*parts[:3])  # /home/user
                if resolved == home_root or _is_under(resolved, home_root) and not _is_under(
                    resolved, home_root / ".local/share" / APP_DIR_NAME
                ):
                    # Flag only the well-known real locations directly under $HOME.
                    rel = resolved.relative_to(home_root)
                    rel_s = str(rel)
                    for suffix in FORBIDDEN_SUFFIXES:
                        key = suffix.lstrip("/")
                        if rel_s == key or rel_s.startswith(key + "/"):
                            return True
    return False


def _is_under(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def assert_isolated(path: Path, *, allow_real_home: bool = False) -> Path:
    resolved = path.expanduser()
    if not allow_real_home and is_forbidden_system_path(resolved):
        raise UnsafePathError(
            f"refusing to use real system path {resolved}. "
            "Pass --config-root or --demo so tests never touch ~/.steam."
        )
    return resolved


@dataclass(frozen=True)
class Roots:
    config_root: Path
    allow_real_home: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "config_root", Path(self.config_root).expanduser())
        if not self.allow_real_home:
            # The root itself may be /tmp/... or a project folder; that's fine.
            # We still refuse if the root *is* a real home steam/heroic tree.
            if is_forbidden_system_path(self.config_root):
                raise UnsafePathError(f"config-root is a real system path: {self.config_root}")

    @property
    def app_data(self) -> Path:
        return self.config_root / APP_DIR_NAME

    @property
    def backup_root(self) -> Path:
        return self.app_data / "backups"

    @property
    def protondb_cache(self) -> Path:
        return self.app_data / "cache" / "protondb"

    @property
    def state_path(self) -> Path:
        return self.app_data / "state.json"

    def ensure_app_dirs(self) -> None:
        self.backup_root.mkdir(parents=True, exist_ok=True)
        self.protondb_cache.mkdir(parents=True, exist_ok=True)

    def iter_existing(self, relatives: tuple[Path, ...]) -> list[Path]:
        found: list[Path] = []
        for rel in relatives:
            candidate = self.config_root / rel
            if candidate.exists():
                found.append(candidate)
        return found

    def steam_steamapps_dirs(self) -> list[Path]:
        return self.iter_existing(STEAM_STEAMAPPS_CANDIDATES)

    def steam_userdata_dirs(self) -> list[Path]:
        return self.iter_existing(STEAM_USERDATA_CANDIDATES)

    def heroic_dirs(self) -> list[Path]:
        return self.iter_existing(HEROIC_CANDIDATES)

    def mangohud_dir(self, *, create: bool = False) -> Path:
        existing = self.iter_existing(MANGOHUD_CANDIDATES)
        if existing:
            return existing[0]
        path = self.config_root / ".config" / "MangoHud"
        if create:
            path.mkdir(parents=True, exist_ok=True)
        return path

    def scx_probe_root(self) -> Path:
        """Optional fixture overlay used by tests and --demo."""
        return self.app_data / "fake-sys"


def default_config_root() -> Path:
    env = os.environ.get("LGT_CONFIG_ROOT")
    if env:
        return Path(env).expanduser()
    return Path.home()


def demo_config_root() -> Path:
    env = os.environ.get("LGT_DEMO_ROOT")
    if env:
        return Path(env).expanduser()
    return Path("/tmp/vettv-linux-game-tuner-demo")
