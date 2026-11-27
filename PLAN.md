# VetTV Linux Game Tuner — Plan (v1)

Local prototype of a CachyOS / SteamOS / VetTV Desktop companion. It sits
*alongside* Steam, Heroic, and the VetTV Launcher: it does not replace them
and it does not launch games itself in v1.

Hard lines for this tree: $0 spend, no GitHub repo, no push, no public
release, no writes to Vet's laptops. Tests and `--demo` are confined to an
isolated `--config-root` and never touch `~/.steam` or real system config.

## 1. v1 scope

**In**

- Discover installed Steam games from `libraryfolders.vdf` + `appmanifest_*.acf`,
  and read/write `LaunchOptions` in `localconfig.vdf` without dropping sibling
  keys or unrelated branches.
- Discover Heroic Epic / GOG / Amazon titles from `installed.json` and
  `GamesConfig/<app>.json` (the real Heroic typo `enviromentOptions` is honored).
- Fetch ProtonDB summary tiers from the public
  `https://www.protondb.com/api/v1/reports/summaries/<appid>.json` endpoint,
  with a local JSON disk cache and graceful offline fallback. Native Linux
  titles are labeled `native`.
- Compose launch options: `gamemoderun`, `mangohud`, managed `PROTON_*` /
  `DXVK_*` / FSR / Wayland env vars, `%command%`, and the player's own args.
  Managed flags can be added or removed without losing unmanaged wrappers or
  `WINEDLLOVERRIDES`.
- Curated tweak presets (GameMode, NVAPI, DXVK Async, Wayland, FSR, Fsync, HDR).
- MangoHud presets: Off, Minimal FPS, Compact Broadcast, Full Telemetry.
  Writes `~/.config/MangoHud/wine-<exe>.conf` and sets `MANGOHUD_CONFIGFILE`.
- `sched-ext` selector for `scx_lavd`, `scx_bpfland`, `scx_rusty`, or stock.
  Detects installed tools and the active scheduler via PATH +
  `/sys/kernel/sched_ext`. Generates `/etc/default/scx`, a systemd drop-in,
  and a wrapper *preview*. Nothing is applied as root in v1.
- One-click Preview Diff, Apply (timestamped snapshot + SHA-256 verify), and
  Revert / Restore that puts the exact original bytes back.
- Dark VetTV companion GUI (Plasma `VetTV.colors`: obsidian navy, crimson
  chrome, cyan highlights, amber focus) plus a CLI for the same operations.

**Out of v1**

- Changing the system `sched-ext` scheduler (needs root; preview only).
- Picking a Proton / Wine version, gamescope session editor, or per-game
  cgroup CPU affinity.
- Writing to Vet's MSI or Steam Deck; Flatpak/AUR publication; a GitHub repo.
- Shipping copyrighted art, Steam/Heroic trade dress, or game files.

## 2. Architecture

```
linux_game_tuner/
  paths.py           isolated --config-root / --demo / safety guards
  vdf.py             order-preserving Valve KeyValues reader/writer
  steam.py           libraryfolders + appmanifest + localconfig LaunchOptions
  heroic.py          installed.json + GamesConfig merge
  discovery.py       unified library
  protondb.py        summary fetch + cache + offline fallback
  tweaks.py          curated community presets
  launch_options.py  parse / compose / managed-flag merge
  mangohud.py        preset .conf and MANGOHUD_CONFIG
  sched_ext.py       detect + recommend + root-free preview
  backup.py          backups/<timestamp>/ + manifest + sha256
  apply.py           unified diff, apply, revert
  demo.py            realistic isolated fixture
  gui.py / style.py  Qt 6 (PySide6) VetTV companion UI
  cli.py             list / show / preview / apply --yes / revert / gui
```

Config layout under `--config-root` (and the real `$HOME` only with
`--allow-real-home`):

- Steam: `.local/share/Steam/steamapps`, `.steam/steam`, Flatpak Steam paths
- Heroic: `.config/heroic`, Flatpak Heroic paths
- MangoHud: `.config/MangoHud`
- Tuner state: `linux-game-tuner/cache/protondb/`, `linux-game-tuner/backups/`

Apply always snapshots every target file (or records that it did not exist)
*before* writing. Restore is byte-for-byte and refuses a tampered snapshot.

## 3. VetTV Desktop integration

The tuner is a companion app, not part of the Plasma look-and-feel package.

- Installs a `.desktop` file (`packaging/vettv-linux-game-tuner.desktop`) in
  the same Applications category as the VetTV Launcher.
- Uses the official `VetTV.colors` palette so it matches the desktop chrome
  (obsidian grounds, crimson wordmark bar, cyan interactive chips, amber
  launch-command preview).
- Does not replace the launcher's library; it deep-links later (v2) with
  `steam://` / `heroic://` and a "Tune…" action on launcher cards.
- Optional later: a small plasmoid ("untuned games", ProtonDB badges). Not v1.
- Packaging can ship as a *second* pacman package (`vettv-linux-game-tuner`)
  next to `vettv-desktop`, with a weak dependency the other way so uninstall
  of the theme does not remove the tuner.

## 4. Packaging plan (not published)

**CachyOS / Arch — pacman PKGBUILD, then AUR (needs Vet's yes)**

- Package: `vettv-linux-game-tuner`
- Depends: `python`, `pyside6` / `pyside6-essentials`
- Optdepends: `gamemode`, `mangohud`, `scx-scheds`, `steam`, `heroic-games-launcher`
- Same pattern as `vettv-desktop`: a PKGBUILD that can later go to the AUR,
  but v1 stays a local file under `packaging/PKGBUILD`. No AUR listing yet.

**SteamOS / Bazzite / RetroOS — Flatpak sketch**

- App id: `com.vettvstudios.LinuxGameTuner`
- Runtime: `org.kde.Platform//6.8` (same family as a KDE companion)
- finish-args: Wayland + fallback X11, DRI, and *rw* only on Steam, Heroic,
  and MangoHud config/data paths (host and Flatpak variants). No `--filesystem=home`.
- Manifest sketch: `packaging/com.vettvstudios.LinuxGameTuner.yaml`.
  Not a Flathub submission.

**VetTV Desktop image**

- Once Vet signs off, Linux Build can add the pacman/Flatpak package to the
  image package list. The tuner must keep working if Steam, Heroic, MangoHud,
  or scx tools are absent (discovery just shows an empty library / "none").

## 5. v2 roadmap

- Optional root-helper (polkit) to apply `scx_*` system-wide, still never
  silently, with a revert to the previous `/etc/default/scx`.
- Proton / GE-Proton / Wine-TKG version picker via compatibilitytools.d.
- Gamescope session builder (HDR, FSR, FPS cap) as a managed opaque prefix.
- Per-game MangoHud / vkBasalt / LSFG profiles shared with the handheld image.
- Launcher integration: "Tune" on a VetTV Launcher card, plus a SteamOS
  Game Mode tab if that track wants it.
- Live ProtonDB refresh with a visible cache age and a manual Refresh.
- Import of common community command snippets (without scraping paywalled or
  copyrighted lists).
- Windows build is out of scope; this is a Linux companion.

## 6. Verification (v1)

- `python -m unittest discover -s tests -v` covers VDF and Heroic parsing,
  ProtonDB cache/fallback, launch-option composition, MangoHud generation,
  sched-ext previews, and byte-for-byte backup/restore.
- `./run-demo.sh` opens the GUI against an isolated fixture.
- `screenshots/app-main.png` is a 1440×900 (nominal) Xvfb capture of that GUI,
  stored next to the project — never under `dist/` or `build/`.
