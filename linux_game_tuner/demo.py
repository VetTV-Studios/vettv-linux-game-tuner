"""Build an isolated, realistic Steam + Heroic fixture tree for --demo and tests."""

from __future__ import annotations

import json
from pathlib import Path

from . import vdf
from .paths import Roots

# Realistic popular titles. ProtonDB tiers below are only used as *offline cache
# seeds* so the GUI works without a network; live fetches overwrite them.
STEAM_GAMES = [
    # appid, name, installdir, exe, native, launch_options, seed_tier
    ("1091500", "Cyberpunk 2077", "Cyberpunk 2077", "Cyberpunk2077.exe", False, "-skipStartScreen", "gold"),
    ("730", "Counter-Strike 2", "Counter-Strike Global Offensive", "cs2", True, "-novid -freq 144", "native"),
    ("292030", "The Witcher 3: Wild Hunt", "The Witcher 3", "bin/witcher3.exe", False, "", "platinum"),
    ("1245620", "ELDEN RING", "ELDEN RING", "eldenring.exe", False, "PROTON_NO_FSYNC=0 %command%", "gold"),
    ("620", "Portal 2", "Portal 2", "portal2.sh", True, "", "native"),
    ("1086940", "Baldur's Gate 3", "Baldurs Gate 3", "bg3.exe", False, "", "platinum"),
    ("220", "Half-Life 2", "Half-Life 2", "hl2.sh", True, "-console", "native"),
]

HEROIC_GAMES = [
    {
        "app_name": "Control",
        "title": "Control",
        "store": "epic",
        "install_path": "/games/Heroic/Control",
        "executable": "Control.exe",
        "env": [{"key": "PROTON_ENABLE_NVAPI", "value": "1"}],
        "wrappers": [],
        "launcherArgs": "",
    },
    {
        "app_name": "Hades",
        "title": "Hades",
        "store": "epic",
        "install_path": "/games/Heroic/Hades",
        "executable": "Hades.exe",
        "env": [],
        "wrappers": [{"key": "wrapper", "value": "gamemoderun"}],
        "launcherArgs": "",
        "platform": "windows",
    },
    {
        "app_name": "Celeste",
        "title": "Celeste",
        "store": "gog",
        "install_path": "/games/Heroic/Celeste",
        "executable": "Celeste.exe",
        "env": [],
        "wrappers": [],
        "launcherArgs": "",
    },
    {
        "app_name": "OuterWilds",
        "title": "Outer Wilds",
        "store": "gog",
        "install_path": "/games/Heroic/OuterWilds",
        "executable": "OuterWilds.exe",
        "env": [],
        "wrappers": [],
        "launcherArgs": "--force-opengl",
    },
]

# Seeded ProtonDB summaries used when offline. Values are plausible placeholders
# and get replaced whenever a live fetch succeeds.
PROTONDB_SEEDS = {
    "1091500": {"tier": "gold", "trendingTier": "gold", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.78, "total": 4200},
    "730": {"tier": "platinum", "trendingTier": "platinum", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.92, "total": 8900},
    "292030": {"tier": "platinum", "trendingTier": "platinum", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.95, "total": 6100},
    "1245620": {"tier": "gold", "trendingTier": "gold", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.74, "total": 5100},
    "620": {"tier": "platinum", "trendingTier": "platinum", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.99, "total": 2400},
    "1086940": {"tier": "platinum", "trendingTier": "platinum", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.91, "total": 3800},
    "220": {"tier": "platinum", "trendingTier": "platinum", "bestReportedTier": "platinum", "confidence": "strong", "score": 0.99, "total": 1800},
}


def _acf(appid: str, name: str, installdir: str, exe: str, native: bool) -> str:
    user = vdf.VDFObject([
        ("language", "english"),
        ("executable", exe),
    ])
    if native:
        user.set("platform", "linux")
    state = vdf.VDFObject([
        ("appid", appid),
        ("Universe", "1"),
        ("name", name),
        ("StateFlags", "4"),
        ("installdir", installdir),
        ("LastUpdated", "1730000000"),
        ("UserConfig", user),
        ("InstalledDepots", vdf.VDFObject([(appid, vdf.VDFObject([("manifest", "1")]))])),
    ])
    return vdf.dumps(vdf.VDFObject([("AppState", state)]))


def _localconfig(options_by_appid: dict[str, str]) -> str:
    apps = vdf.VDFObject()
    for appid, opts in options_by_appid.items():
        items = [("LastPlayed", "1730000000")]
        if opts:
            items.append(("LaunchOptions", opts))
        # A sibling key that tests must prove survives an edit.
        items.append(("cloud", "1"))
        apps.set(appid, vdf.VDFObject(items))
    # Extra unrelated branches that must never be dropped.
    store = vdf.VDFObject([
        ("Software", vdf.VDFObject([
            ("Valve", vdf.VDFObject([
                ("Steam", vdf.VDFObject([
                    ("apps", apps),
                    ("StartMenuConfig", vdf.VDFObject([("games", "1")])),
                ])),
            ])),
        ])),
        ("streaming_v2", vdf.VDFObject([("EnableStreaming", "1")])),
    ])
    return vdf.dumps(vdf.VDFObject([("UserLocalConfigStore", store)]))


def seed(roots: Roots, *, overwrite: bool = True) -> Roots:
    """Write a complete isolated fixture tree under ``roots.config_root``."""
    root = roots.config_root
    steam = root / ".local/share/Steam"
    steamapps = steam / "steamapps"
    common = steamapps / "common"
    userdata = steam / "userdata" / "76561198000000000" / "config"
    heroic = root / ".config/heroic"
    gamesconfig = heroic / "GamesConfig"
    legendary = heroic / "legendaryConfig"
    gog_store = heroic / "gog_store"
    mangohud = root / ".config/MangoHud"
    fake = roots.scx_probe_root()
    fake_bin = fake / "bin"
    fake_sys = fake / "sched_ext" / "root"

    for path in (steamapps, common, userdata, gamesconfig, legendary, gog_store, mangohud, fake_bin, fake_sys):
        path.mkdir(parents=True, exist_ok=True)

    # libraryfolders.vdf lists a realistic absolute path plus a second library.
    lib2 = root / "mnt" / "games" / "SteamLibrary" / "steamapps"
    lib2.mkdir(parents=True, exist_ok=True)
    library = vdf.VDFObject([
        ("libraryfolders", vdf.VDFObject([
            ("0", vdf.VDFObject([
                ("path", str(steam)),
                ("label", ""),
                ("contentid", "0"),
                ("apps", vdf.VDFObject([(g[0], "1") for g in STEAM_GAMES[:5]])),
            ])),
            ("1", vdf.VDFObject([
                ("path", str(lib2.parent)),
                ("label", "HDD"),
                ("apps", vdf.VDFObject([(g[0], "1") for g in STEAM_GAMES[5:]])),
            ])),
        ])),
    ])
    (steamapps / "libraryfolders.vdf").write_text(vdf.dumps(library), encoding="utf-8")

    options_by_appid: dict[str, str] = {}
    for index, (appid, name, installdir, exe, native, opts, _tier) in enumerate(STEAM_GAMES):
        target_apps = steamapps if index < 5 else lib2
        (target_apps / "common" / installdir).mkdir(parents=True, exist_ok=True)
        (target_apps / f"appmanifest_{appid}.acf").write_text(
            _acf(appid, name, installdir, exe, native), encoding="utf-8"
        )
        options_by_appid[appid] = opts
    (userdata / "localconfig.vdf").write_text(_localconfig(options_by_appid), encoding="utf-8")

    # Heroic installed maps split by storefront.
    epic = {
        game["app_name"]: {
            "app_name": game["app_name"],
            "title": game["title"],
            "platform": game.get("platform", "windows"),
            "install_path": game["install_path"],
            "executable": game["executable"],
            "is_native": False,
        }
        for game in HEROIC_GAMES
        if game["store"] == "epic"
    }
    gog = {
        game["app_name"]: {
            "app_name": game["app_name"],
            "title": game["title"],
            "store": "gog",
            "platform": "windows",
            "install_path": game["install_path"],
            "executable": game["executable"],
        }
        for game in HEROIC_GAMES
        if game["store"] == "gog"
    }
    (legendary / "installed.json").write_text(json.dumps(epic, indent=2) + "\n", encoding="utf-8")
    (gog_store / "installed.json").write_text(json.dumps(gog, indent=2) + "\n", encoding="utf-8")
    for game in HEROIC_GAMES:
        payload = {
            game["app_name"]: {
                "enviromentOptions": game["env"],
                "wrapperOptions": game["wrappers"],
                "launcherArgs": game["launcherArgs"],
                "autoInstallDxvk": True,
            }
        }
        (gamesconfig / f"{game['app_name']}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # sched-ext probe: tools present, lavd currently active (handheld / SteamOS flavour).
    for name in ("scx_bpfland", "scx_lavd", "scx_rusty"):
        tool = fake_bin / name
        tool.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        tool.chmod(0o755)
    (fake / "sched_ext" / "state").write_text("enabled\n", encoding="utf-8")
    (fake_sys / "ops").write_text("scx_lavd\n", encoding="utf-8")

    roots.ensure_app_dirs()
    # Seed ProtonDB cache so --demo is useful offline.
    from datetime import datetime, timezone

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for appid, summary in PROTONDB_SEEDS.items():
        record = {
            "cached_at": stamp,
            "http_status": 200,
            "summary": summary,
            "url": f"https://www.protondb.com/api/v1/reports/summaries/{appid}.json",
        }
        (roots.protondb_cache / f"{appid}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return roots
