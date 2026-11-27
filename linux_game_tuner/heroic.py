"""Heroic Games Launcher discovery and GamesConfig launch-option edits."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import STORE_HEROIC, Game
from .paths import Roots


INSTALLED_CANDIDATES = (
    Path("installed.json"),
    Path("store/installed.json"),
    Path("legendaryConfig/installed.json"),
    Path("legendaryConfig/legendary/installed.json"),
    Path("gog_store/installed.json"),
    Path("gogInstalledGameList.json"),
    Path("nile_config/installed.json"),
    Path("nile_config/nile/installed.json"),
    Path("epic/installed.json"),
    Path("gog/installed.json"),
    Path("amazon/installed.json"),
)


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _as_game_dicts(payload: Any, storefront_hint: str | None, source: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                item = dict(item)
                item.setdefault("_source", str(source))
                if storefront_hint:
                    item.setdefault("_storefront", storefront_hint)
                rows.append(item)
        return rows
    if isinstance(payload, dict):
        # Heroic sometimes wraps a list.
        for key in ("installed", "games", "installedGames"):
            if key in payload:
                return _as_game_dicts(payload[key], storefront_hint, source)
        # Legendary-style map of appName -> record.
        for key, value in payload.items():
            if key.startswith("_") or not isinstance(value, dict):
                continue
            rec = dict(value)
            rec.setdefault("app_name", rec.get("appName", key))
            rec.setdefault("_source", str(source))
            if storefront_hint:
                rec.setdefault("_storefront", storefront_hint)
            rows.append(rec)
    return rows


def _hint_from_path(path: Path) -> str | None:
    text = str(path).lower()
    if "gog" in text:
        return "gog"
    if "nile" in text or "amazon" in text:
        return "amazon"
    if "legendary" in text or "epic" in text:
        return "epic"
    return None


def _title(rec: dict[str, Any]) -> str:
    for key in ("title", "app_title", "install_name", "name", "gameName", "art_title"):
        value = rec.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return str(rec.get("app_name") or rec.get("appName") or rec.get("app_name") or "Unknown")


def _app_name(rec: dict[str, Any]) -> str:
    for key in ("app_name", "appName", "appName", "id", "app_id", "appId"):
        value = rec.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return _title(rec)


def _executable(rec: dict[str, Any]) -> str | None:
    for key in ("executable", "exe", "baseExe", "install_folder"):
        value = rec.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _install_path(rec: dict[str, Any]) -> str | None:
    for key in ("install_path", "installPath", "folder_name", "install_folder"):
        value = rec.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _storefront(rec: dict[str, Any]) -> str:
    hinted = rec.get("_storefront") or rec.get("store") or rec.get("runner") or rec.get("platform")
    if isinstance(hinted, str):
        lowered = hinted.lower()
        if lowered in {"legendary", "epic", "egs"}:
            return "epic"
        if lowered in {"gog", "gogdl"}:
            return "gog"
        if lowered in {"nile", "amazon"}:
            return "amazon"
        if lowered in {"epic", "gog", "amazon"}:
            return lowered
    return hinted if isinstance(hinted, str) and hinted else "epic"


def _is_native(rec: dict[str, Any]) -> bool:
    platform = str(rec.get("platform") or rec.get("installedPlatform") or "").lower()
    if platform in {"linux", "native"}:
        return True
    return bool(rec.get("is_native") or rec.get("native"))


def gamesconfig_dir(heroic_root: Path) -> Path:
    for name in ("GamesConfig", "gamesConfig", "games-config"):
        path = heroic_root / name
        if path.is_dir():
            return path
    return heroic_root / "GamesConfig"


def gamesconfig_path(heroic_root: Path, app_name: str) -> Path:
    directory = gamesconfig_dir(heroic_root)
    # Heroic uses <appName>.json; some builds used the title.
    for candidate in (directory / f"{app_name}.json",):
        if candidate.is_file():
            return candidate
    return directory / f"{app_name}.json"


def _unwrap_game_config(payload: Any, app_name: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    if app_name in payload and isinstance(payload[app_name], dict):
        return payload[app_name]
    # Sometimes a single-key wrapper uses a different spelling.
    if len(payload) == 1:
        only = next(iter(payload.values()))
        if isinstance(only, dict) and any(
            k in only for k in ("enviromentOptions", "environmentOptions", "wrapperOptions", "launcherArgs")
        ):
            return only
    if any(k in payload for k in ("enviromentOptions", "environmentOptions", "wrapperOptions", "launcherArgs")):
        return payload
    return payload


def read_heroic_launch_options(path: Path, app_name: str) -> str:
    if not path.is_file():
        return ""
    payload = _load_json(path)
    cfg = _unwrap_game_config(payload, app_name)
    return compose_from_gamesconfig(cfg)


def compose_from_gamesconfig(cfg: dict[str, Any]) -> str:
    env_entries = cfg.get("enviromentOptions") or cfg.get("environmentOptions") or []
    wrappers = cfg.get("wrapperOptions") or []
    args = cfg.get("launcherArgs") or cfg.get("targetExe") or ""
    parts: list[str] = []
    if isinstance(wrappers, list):
        for item in wrappers:
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
            elif isinstance(item, dict):
                value = item.get("value") or item.get("exe") or item.get("key")
                if value:
                    parts.append(str(value).strip())
    if isinstance(env_entries, list):
        for item in env_entries:
            if isinstance(item, dict):
                key = item.get("key") or item.get("name")
                value = item.get("value", "")
                if key:
                    val = str(value)
                    if val == "" or any(ch.isspace() for ch in val) or any(ch in val for ch in "\"'"):
                        parts.append(f"{key}={_quote_if_needed(val)}")
                    else:
                        parts.append(f"{key}={val}")
    parts.append("%command%")
    if isinstance(args, str) and args.strip():
        parts.append(args.strip())
    # If there is nothing but %command%, treat as empty (Heroic default).
    if parts == ["%command%"]:
        return ""
    return " ".join(parts)


def _quote_if_needed(value: str) -> str:
    if not value:
        return '""'
    if any(ch.isspace() for ch in value) or any(ch in value for ch in "\"'"):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f"\"{escaped}\""
    return value


def apply_launch_options_to_gamesconfig(
    payload: dict[str, Any],
    app_name: str,
    wrappers: list[str],
    env: dict[str, str],
    launcher_args: str,
) -> dict[str, Any]:
    """Merge managed launch fields into an existing GamesConfig document."""
    # Keep the original wrapper shape (top-level vs {app_name: {...}}).
    wrapped = app_name in payload and isinstance(payload.get(app_name), dict)
    cfg = _unwrap_game_config(payload, app_name)
    cfg = dict(cfg)

    wrapper_options = []
    for wrap in wrappers:
        wrapper_options.append({"key": "wrapper", "value": wrap})
    env_options = [{"key": k, "value": v} for k, v in env.items()]
    cfg["wrapperOptions"] = wrapper_options
    # Heroic typo "enviromentOptions" is the real key; write both for safety
    # but prefer the typo that Heroic itself uses so we don't fork the file.
    if "environmentOptions" in cfg and "enviromentOptions" not in cfg:
        cfg["environmentOptions"] = env_options
    else:
        cfg["enviromentOptions"] = env_options
        if "environmentOptions" in cfg:
            cfg["environmentOptions"] = env_options
    cfg["launcherArgs"] = launcher_args

    if wrapped or (len(payload) == 1 and next(iter(payload.keys())) != app_name and isinstance(next(iter(payload.values())), dict)):
        # Preserve original top-level key spelling when it already existed.
        if wrapped:
            out = dict(payload)
            out[app_name] = cfg
            return out
        key = next(iter(payload.keys()))
        return {key: cfg}
    if any(k in payload for k in ("enviromentOptions", "environmentOptions", "wrapperOptions", "launcherArgs")) or not payload:
        return cfg
    return {app_name: cfg}


def write_gamesconfig_text(
    path: Path,
    app_name: str,
    wrappers: list[str],
    env: dict[str, str],
    launcher_args: str,
) -> str:
    payload: dict[str, Any]
    if path.is_file():
        loaded = _load_json(path)
        payload = loaded if isinstance(loaded, dict) else {app_name: {}}
    else:
        payload = {app_name: {}}
    updated = apply_launch_options_to_gamesconfig(payload, app_name, wrappers, env, launcher_args)
    return json.dumps(updated, indent=2, ensure_ascii=False) + "\n"


def discover_games(roots: Roots) -> list[Game]:
    games: list[Game] = []
    seen: set[str] = set()
    for heroic_root in roots.heroic_dirs():
        records: list[dict[str, Any]] = []
        for rel in INSTALLED_CANDIDATES:
            path = heroic_root / rel
            if not path.is_file():
                continue
            try:
                payload = _load_json(path)
            except json.JSONDecodeError:
                continue
            records.extend(_as_game_dicts(payload, _hint_from_path(path), path))

        # Also accept a combined installed.json that a fixture dropped at the root.
        for rec in records:
            app_name = _app_name(rec)
            game_id = f"heroic:{app_name}"
            if game_id in seen:
                continue
            seen.add(game_id)
            cfg_path = gamesconfig_path(heroic_root, app_name)
            launch = read_heroic_launch_options(cfg_path, app_name) if cfg_path.is_file() else ""
            sources = [str(rec.get("_source"))] if rec.get("_source") else []
            if cfg_path.is_file():
                sources.append(str(cfg_path))
            games.append(
                Game(
                    id=game_id,
                    name=_title(rec),
                    store=STORE_HEROIC,
                    appid=str(rec.get("app_id") or rec.get("appid") or rec.get("steamAppId") or "") or None,
                    storefront=_storefront(rec),
                    install_dir=_install_path(rec),
                    executable=_executable(rec),
                    native_linux=_is_native(rec),
                    launch_options=launch,
                    heroic_config_path=str(cfg_path),
                    heroic_app_name=app_name,
                    source_files=sources,
                )
            )
    games.sort(key=lambda g: g.name.lower())
    return games
