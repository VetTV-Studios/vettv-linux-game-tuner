"""Preview (unified diff), apply, and revert game tunings with automatic backups."""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from pathlib import Path

from . import backup as backup_mod
from . import heroic, launch_options, mangohud, sched_ext, steam
from .backup import BackupManifest
from .models import STORE_HEROIC, STORE_STEAM, Game, TuningPlan
from .paths import Roots


@dataclass
class FileChange:
    path: Path
    original: str | None  # None = file did not exist
    updated: str | None   # None = file should be removed
    binary: bool = False

    @property
    def kind(self) -> str:
        if self.original is None and self.updated is not None:
            return "create"
        if self.original is not None and self.updated is None:
            return "delete"
        if self.original == self.updated:
            return "unchanged"
        return "modify"

    def unified_diff(self) -> str:
        if self.kind == "unchanged":
            return ""
        a = (self.original or "").splitlines(keepends=True)
        b = (self.updated or "").splitlines(keepends=True)
        from_name = f"{self.path} (before)"
        to_name = f"{self.path} (after)"
        if self.kind == "create":
            from_name = "/dev/null"
        if self.kind == "delete":
            to_name = "/dev/null"
        return "".join(difflib.unified_diff(a, b, fromfile=from_name, tofile=to_name))


@dataclass
class ApplyPreview:
    game: Game
    plan: TuningPlan
    changes: list[FileChange] = field(default_factory=list)
    scx_preview: str = ""

    @property
    def has_changes(self) -> bool:
        return any(change.kind != "unchanged" for change in self.changes)

    def unified_diff(self) -> str:
        chunks = [change.unified_diff() for change in self.changes if change.kind != "unchanged"]
        text = "".join(chunks)
        if self.scx_preview:
            text += "\n# --- sched-ext (preview only, not written) ---\n" + self.scx_preview
        return text


def build_plan(
    game: Game,
    roots: Roots,
    *,
    launch_options_text: str | None = None,
    mangohud_preset: str = mangohud.PRESET_OFF,
    scx_scheduler: str = "none",
    gamemode: bool | None = None,
    env_updates: dict[str, str | None] | None = None,
) -> TuningPlan:
    hud = mangohud.plan_for(game, roots, mangohud_preset)
    text = game.launch_options if launch_options_text is None else launch_options_text
    merged_env = dict(env_updates or {})
    merged_env.update(hud.env)
    text = launch_options.compose(
        text,
        gamemode=gamemode,
        mangohud=hud.enable_wrapper if mangohud_preset else False,
        env_updates=merged_env,
    )
    recommended = sched_ext.recommend_for(game.name, native=game.native_linux)
    scx = sched_ext.generate_plan(scx_scheduler, recommended=recommended, game_name=game.name)
    return TuningPlan(
        game_id=game.id,
        launch_options=text,
        mangohud_preset=hud.preset,
        mangohud_conf=hud.conf_text,
        mangohud_path=str(hud.conf_path) if hud.conf_path else None,
        scx_scheduler=scx.scheduler,
        scx_preview=scx.preview_text(),
        notes=[scx.recommendation_note],
    )


def preview(game: Game, roots: Roots, plan: TuningPlan) -> ApplyPreview:
    changes: list[FileChange] = []
    if game.store == STORE_STEAM:
        if not game.steam_userdata:
            raise FileNotFoundError(f"no localconfig.vdf associated with {game.id}")
        path = Path(game.steam_userdata)
        original = path.read_text(encoding="utf-8", errors="surrogateescape") if path.is_file() else ""
        updated = steam.write_launch_options(path, game.appid or "", plan.launch_options)
        changes.append(FileChange(path=path, original=original if path.is_file() else None, updated=updated))
    elif game.store == STORE_HEROIC:
        if not game.heroic_config_path or not game.heroic_app_name:
            raise FileNotFoundError(f"no Heroic GamesConfig associated with {game.id}")
        path = Path(game.heroic_config_path)
        original = path.read_text(encoding="utf-8") if path.is_file() else None
        wrappers, env, args = launch_options.decompose_for_heroic(plan.launch_options)
        updated = heroic.write_gamesconfig_text(path, game.heroic_app_name, wrappers, env, args)
        changes.append(FileChange(path=path, original=original, updated=updated))
    else:
        raise ValueError(f"unsupported store {game.store}")

    if plan.mangohud_path:
        path = Path(plan.mangohud_path)
        original = path.read_text(encoding="utf-8") if path.is_file() else None
        changes.append(FileChange(path=path, original=original, updated=plan.mangohud_conf))

    return ApplyPreview(game=game, plan=plan, changes=changes, scx_preview=plan.scx_preview)


def apply(preview_obj: ApplyPreview, roots: Roots, *, note: str = "") -> BackupManifest:
    roots.ensure_app_dirs()
    sources = [change.path for change in preview_obj.changes]
    manifest = backup_mod.snapshot(
        sources,
        roots.backup_root,
        note=note or f"apply {preview_obj.game.id}",
        game_id=preview_obj.game.id,
    )
    try:
        for change in preview_obj.changes:
            if change.kind == "unchanged":
                continue
            if change.updated is None:
                if change.path.is_file():
                    change.path.unlink()
                continue
            change.path.parent.mkdir(parents=True, exist_ok=True)
            change.path.write_text(change.updated, encoding="utf-8", errors="surrogateescape")
    except Exception:
        # Best-effort rollback if a write fails mid-apply.
        backup_mod.restore(manifest)
        raise
    return manifest


def revert(roots: Roots, backup_id: str) -> list[Path]:
    dest = roots.backup_root / backup_id
    manifest = backup_mod.load_manifest(dest)
    return backup_mod.restore(manifest)
