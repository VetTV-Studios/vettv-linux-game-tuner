"""Steam library discovery and safe localconfig.vdf LaunchOptions edits."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .models import STORE_STEAM, Game
from .paths import Roots
from . import vdf


@dataclass
class SteamLibrary:
    steamapps: Path
    library_root: Path
    manifests: list[Path]


def _library_paths_from_vdf(libraryfolders: Path) -> list[Path]:
    """Read every library folder listed in libraryfolders.vdf."""
    doc = vdf.load(libraryfolders)
    root = doc.child("libraryfolders") or doc
    paths: list[Path] = []
    # Newer format: "libraryfolders" { "0" { "path" "..." } }
    # Older format: "LibraryFolders" { "0" "/path" }
    for key, value in root.items:
        if key.lower() in {"contentstatsid", "lastmodified"}:
            continue
        if isinstance(value, str) and value.startswith("/"):
            paths.append(Path(value))
            continue
        if isinstance(value, vdf.VDFObject):
            path_s = value.get_str("path")
            if path_s:
                paths.append(Path(path_s))
    # Always include the steamapps dir that holds this file, even if the VDF
    # lists absolute host paths that do not exist inside a fixture root.
    paths.append(libraryfolders.parent.parent)
    # Dedup while preserving order
    seen: set[Path] = set()
    ordered: list[Path] = []
    for path in paths:
        resolved = path
        if resolved not in seen:
            seen.add(resolved)
            ordered.append(resolved)
    return ordered


def discover_libraries(roots: Roots) -> list[SteamLibrary]:
    libraries: list[SteamLibrary] = []
    seen_steamapps: set[Path] = set()

    for steamapps in roots.steam_steamapps_dirs():
        folders_file = steamapps / "libraryfolders.vdf"
        candidates: list[Path] = [steamapps.parent]
        if folders_file.is_file():
            for lib_root in _library_paths_from_vdf(folders_file):
                # Map absolute paths back into the isolated config root when
                # the VDF was written with real-looking prefixes.
                mapped = _map_into_root(roots.config_root, lib_root)
                candidates.append(mapped)
        for lib_root in candidates:
            sapps = lib_root / "steamapps" if lib_root.name != "steamapps" else lib_root
            if not sapps.is_dir() or sapps in seen_steamapps:
                continue
            manifests = sorted(sapps.glob("appmanifest_*.acf"))
            if not manifests and not (sapps / "libraryfolders.vdf").is_file():
                continue
            seen_steamapps.add(sapps)
            libraries.append(SteamLibrary(steamapps=sapps, library_root=sapps.parent, manifests=manifests))
    return libraries


def _map_into_root(config_root: Path, listed: Path) -> Path:
    listed_s = str(listed)
    # Common prefixes we rewrite so fixtures can use realistic VDF paths.
    markers = (
        "/home/user/.local/share/Steam",
        "/home/deck/.local/share/Steam",
        "/home/box/.local/share/Steam",
        "/home/user/.steam/steam",
    )
    for marker in markers:
        if listed_s == marker or listed_s.startswith(marker + "/"):
            suffix = listed_s[len(marker):].lstrip("/")
            return config_root / ".local/share/Steam" / suffix if suffix else config_root / ".local/share/Steam"
    if listed.is_absolute() and not listed.exists():
        # Try the same path relative to config_root (drop the leading slash).
        rel = Path(*listed.parts[1:])  # strip root
        candidate = config_root / rel
        if candidate.exists() or (config_root / listed.name).exists():
            return candidate if candidate.exists() else config_root / listed.name
    return listed


def _is_linux_native(acf: vdf.VDFObject) -> bool:
    state = acf.child("AppState") or acf
    platform = state.path_get_str("UserConfig", "platform")
    if platform.lower() == "linux":
        return True
    # Some manifests record a linux depot only; honor an explicit flag.
    if state.get_str("Linux").lower() in {"1", "true", "yes"}:
        return True
    return False


def _parse_manifest(path: Path) -> Game | None:
    try:
        doc = vdf.load(path)
    except vdf.VDFError:
        return None
    state = doc.child("AppState") or doc
    appid = state.get_str("appid") or state.get_str("appID")
    name = state.get_str("name")
    if not appid or not name:
        return None
    installdir = state.get_str("installdir")
    install_path = None
    if installdir:
        install_path = str(path.parent / "common" / installdir)
    exe = state.path_get_str("UserConfig", "executable") or state.get_str("executable")
    return Game(
        id=f"steam:{appid}",
        name=name,
        store=STORE_STEAM,
        appid=str(appid),
        storefront="steam",
        install_dir=install_path,
        executable=exe or None,
        native_linux=_is_linux_native(doc),
        source_files=[str(path)],
    )


def _iter_localconfig(roots: Roots) -> list[Path]:
    files: list[Path] = []
    for userdata in roots.steam_userdata_dirs():
        files.extend(sorted(userdata.glob("*/config/localconfig.vdf")))
    return files


def _apps_node(doc: vdf.VDFObject) -> vdf.VDFObject | None:
    store = doc.child("UserLocalConfigStore") or doc
    software = store.child("Software") or store.child("software")
    if software is None:
        return None
    valve = software.child("Valve") or software.child("valve")
    if valve is None:
        return None
    steam = valve.child("Steam") or valve.child("steam")
    if steam is None:
        return None
    return steam.child("apps") or steam.child("Apps")


def _ensure_apps_node(doc: vdf.VDFObject) -> vdf.VDFObject:
    store = doc.ensure_child("UserLocalConfigStore")
    software = store.ensure_child("Software")
    valve = software.ensure_child("Valve")
    steam = valve.ensure_child("Steam")
    return steam.ensure_child("apps")


def read_launch_options(localconfig: Path, appid: str) -> str:
    doc = vdf.load(localconfig)
    apps = _apps_node(doc)
    if apps is None:
        return ""
    app = apps.child(str(appid))
    if app is None:
        return ""
    return app.get_str("LaunchOptions")


def set_launch_options(doc: vdf.VDFObject, appid: str, launch_options: str) -> vdf.VDFObject:
    """Set LaunchOptions for appid without dropping any sibling keys."""
    apps = _apps_node(doc) or _ensure_apps_node(doc)
    app = apps.child(str(appid))
    if app is None:
        app = vdf.VDFObject()
        apps.set(str(appid), app)
        app = apps.child(str(appid))
        assert app is not None
    app.set("LaunchOptions", launch_options)
    return doc


def write_launch_options(localconfig: Path, appid: str, launch_options: str) -> str:
    """Return the new file text. Caller is responsible for backup/apply."""
    doc = vdf.load(localconfig) if localconfig.is_file() else vdf.VDFObject()
    set_launch_options(doc, appid, launch_options)
    return vdf.dumps(doc)


def discover_games(roots: Roots) -> list[Game]:
    games: list[Game] = []
    localconfigs = _iter_localconfig(roots)
    launch_by_appid: dict[str, tuple[str, Path]] = {}
    for lc in localconfigs:
        try:
            doc = vdf.load(lc)
        except vdf.VDFError:
            continue
        apps = _apps_node(doc)
        if apps is None:
            continue
        for key, value in apps.items:
            if not isinstance(value, vdf.VDFObject):
                continue
            if key.isdigit():
                launch_by_appid[key] = (value.get_str("LaunchOptions"), lc)

    seen: set[str] = set()
    for library in discover_libraries(roots):
        for manifest in library.manifests:
            game = _parse_manifest(manifest)
            if game is None or game.appid in seen:
                continue
            seen.add(game.appid or game.id)
            if game.appid and game.appid in launch_by_appid:
                opts, lc = launch_by_appid[game.appid]
                game.launch_options = opts
                game.steam_userdata = str(lc)
                if str(lc) not in game.source_files:
                    game.source_files.append(str(lc))
            elif localconfigs:
                game.steam_userdata = str(localconfigs[0])
                if str(localconfigs[0]) not in game.source_files:
                    game.source_files.append(str(localconfigs[0]))
            games.append(game)
    games.sort(key=lambda g: g.name.lower())
    return games
