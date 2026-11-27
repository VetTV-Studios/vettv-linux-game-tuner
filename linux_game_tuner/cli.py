"""Command-line interface for Linux Game Tuner."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, apply as apply_mod, backup, demo, discovery, mangohud, protondb, sched_ext, tweaks
from .models import Game
from .paths import Roots, UnsafePathError, demo_config_root


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="linux-game-tuner",
        description="VetTV Linux Game Tuner — CachyOS / SteamOS / VetTV Desktop companion.",
    )
    parser.add_argument("--version", action="version", version=f"linux-game-tuner {__version__}")
    parser.add_argument("--demo", action="store_true", help="Use an isolated demo fixture (never touches ~/.steam).")
    parser.add_argument("--config-root", type=Path, help="Isolate all reads/writes under this directory.")
    parser.add_argument("--allow-real-home", action="store_true", help="Permit using the real $HOME Steam/Heroic trees.")
    parser.add_argument("--offline", action="store_true", help="Never contact ProtonDB; use the local cache only.")
    parser.add_argument("--screenshot", type=Path, help="With the GUI, grab a window screenshot and exit.")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("list", help="List discovered Steam and Heroic games.")
    show = sub.add_parser("show", help="Show one game and its current launch options.")
    show.add_argument("game")

    preview = sub.add_parser("preview", help="Print the unified diff for a proposed tuning.")
    _add_tune_flags(preview)

    apply_p = sub.add_parser("apply", help="Backup, then apply a tuning (pass --yes).")
    _add_tune_flags(apply_p)
    apply_p.add_argument("--yes", action="store_true", help="Actually write files after printing the diff.")

    revert = sub.add_parser("revert", help="Restore a timestamped backup byte-for-byte.")
    revert.add_argument("backup_id")

    sub.add_parser("backups", help="List snapshots under the config root.")
    gui = sub.add_parser("gui", help="Open the VetTV Desktop companion GUI.")
    gui.add_argument("--screenshot", type=Path, dest="gui_screenshot")
    sub.add_parser("seed-demo", help="(Re)write the isolated demo fixture and exit.")
    return parser


def _add_tune_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("game")
    parser.add_argument("--gamemode", action="store_true", default=None)
    parser.add_argument("--no-gamemode", action="store_false", dest="gamemode")
    parser.add_argument("--mangohud", default=mangohud.PRESET_OFF, help="off, minimal-fps, compact-broadcast, full-telemetry")
    parser.add_argument("--scx", default="none", help="none, scx_lavd, scx_bpfland, scx_rusty")
    parser.add_argument("--tweak", action="append", default=[], help="Curated tweak id (repeatable).")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE")
    parser.add_argument("--clear-env", action="append", default=[], metavar="KEY", help="Remove a managed env var.")


def resolve_roots(args: argparse.Namespace) -> Roots:
    if args.config_root is not None:
        root = Path(args.config_root)
    elif args.demo:
        root = demo_config_root()
    else:
        # Production default is $HOME, but only when explicitly allowed.
        if not args.allow_real_home:
            raise SystemExit(
                "Refusing to use the real home directory. Pass --demo or --config-root "
                "(or --allow-real-home if you really want to edit ~/.steam)."
            )
        from .paths import default_config_root

        root = default_config_root()
    allow = bool(args.allow_real_home) and not args.demo and args.config_root is None
    roots = Roots(config_root=root, allow_real_home=allow)
    if args.demo:
        demo.seed(roots)
    return roots


def _protondb(roots: Roots, args: argparse.Namespace) -> protondb.ProtonDBClient:
    roots.ensure_app_dirs()
    return protondb.ProtonDBClient(roots.protondb_cache)


def _find(roots: Roots, token: str) -> Game:
    try:
        return discovery.get_game(roots, token)
    except KeyError as exc:
        raise SystemExit(str(exc)) from exc


def _plan_from_args(game: Game, roots: Roots, args: argparse.Namespace):
    env_updates: dict[str, str | None] = {}
    wrappers_gamemode = args.gamemode
    for tweak_id in args.tweak:
        preset = tweaks.PRESET_BY_ID.get(tweak_id)
        if preset is None:
            raise SystemExit(f"unknown tweak: {tweak_id}")
        env_updates.update(preset.env)
        if tweaks.GAMEMODE_WRAPPER in preset.wrappers:
            wrappers_gamemode = True
    for item in args.env:
        if "=" not in item:
            raise SystemExit(f"--env expects KEY=VALUE, got {item!r}")
        key, value = item.split("=", 1)
        env_updates[key] = value
    for key in args.clear_env:
        env_updates[key] = None
    return apply_mod.build_plan(
        game,
        roots,
        mangohud_preset=args.mangohud,
        scx_scheduler=args.scx,
        gamemode=wrappers_gamemode,
        env_updates=env_updates or None,
    )


def _print_games(roots: Roots, args: argparse.Namespace) -> int:
    client = _protondb(roots, args)
    games = discovery.discover_games(roots)
    if not games:
        print("No games found under", roots.config_root)
        return 1
    for game in games:
        summary = None
        if game.protondb_appid:
            summary = client.get(game.protondb_appid, offline=args.offline, native=game.native_linux)
        tier = "native" if game.native_linux else (summary.effective_tier if summary else "—")
        store = f"{game.store}/{game.storefront or game.store}"
        print(f"{game.id:28}  {store:16}  {tier:10}  {game.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command or "gui"
    try:
        roots = resolve_roots(args)
    except UnsafePathError as exc:
        raise SystemExit(str(exc)) from exc

    if command == "seed-demo":
        demo.seed(roots)
        print(f"Demo fixture written under {roots.config_root}")
        return 0
    if command == "list":
        return _print_games(roots, args)
    if command == "show":
        game = _find(roots, args.game)
        client = _protondb(roots, args)
        summary = None
        if game.protondb_appid:
            summary = client.get(game.protondb_appid, offline=args.offline, native=game.native_linux)
        payload = {
            "id": game.id,
            "name": game.name,
            "store": game.store,
            "storefront": game.storefront,
            "appid": game.appid,
            "native_linux": game.native_linux,
            "launch_options": game.launch_options,
            "executable": game.executable,
            "install_dir": game.install_dir,
            "protondb": summary.to_dict() if summary else None,
            "source_files": game.source_files,
        }
        print(json.dumps(payload, indent=2))
        return 0
    if command in {"preview", "apply"}:
        game = _find(roots, args.game)
        plan = _plan_from_args(game, roots, args)
        preview = apply_mod.preview(game, roots, plan)
        print("# launch command")
        print(plan.launch_options or "(empty)")
        print()
        diff = preview.unified_diff()
        print(diff or "(no file changes)")
        if command == "preview":
            return 0
        if not args.yes:
            print("\nRefusing to write without --yes.")
            return 2
        manifest = apply_mod.apply(preview, roots, note=f"cli apply {game.id}")
        print(f"\nApplied. Backup id: {manifest.id}")
        return 0
    if command == "revert":
        paths = apply_mod.revert(roots, args.backup_id)
        print(f"Restored {len(paths)} path(s) from {args.backup_id}:")
        for path in paths:
            print(" ", path)
        return 0
    if command == "backups":
        rows = backup.list_backups(roots.backup_root)
        if not rows:
            print("No backups yet.")
            return 0
        for manifest in rows:
            print(f"{manifest.id}  files={len(manifest.files)}  game={manifest.game_id or '—'}  {manifest.note}")
        return 0
    if command == "gui":
        shot = getattr(args, "gui_screenshot", None) or args.screenshot
        from .gui import run_gui

        return run_gui(roots, offline=args.offline, screenshot=shot)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
