# VetTV Linux Game Tuner

A CachyOS / SteamOS / VetTV Desktop companion that finds your **Steam** and **Heroic** games, shows **ProtonDB** tiers, composes launch options, writes per-game **MangoHud** presets, and previews **`sched-ext`** scheduler picks. Every change is applied only after a SHA-256-verified backup, with byte-for-byte revert.

**Website:** https://vettv-linux-game-tuner.vercel.app

![Linux Game Tuner](screenshots/app-main.png)

## Features
- Reads Steam (`libraryfolders.vdf`, `appmanifest_*.acf`, `localconfig.vdf`) and Heroic (`installed.json`, `GamesConfig/*.json`).
- ProtonDB summary tiers with a disk cache and offline fallback.
- Launch-option composer (`gamemoderun`, MangoHud, Proton/DXVK tweaks) that never drops your existing custom args.
- MangoHud presets: Off / Minimal FPS / Compact Broadcast / Full Telemetry.
- `sched-ext` recommendations (`scx_bpfland`, `scx_lavd`, `scx_rusty`) previewed with no root required.
- Live unified diff, SHA-256-verified backups before any write, and one-click revert.

## Safety
- `--demo` seeds an isolated fixture under `/tmp/vettv-linux-game-tuner-demo`.
- `--config-root DIR` confines every read and write to that tree.
- Touching your real home directory requires `--allow-real-home`.
- Quit Steam before applying launch-option changes (Steam rewrites `localconfig.vdf` on exit).

## Install and run (from source)
Requires Python 3.11+.

**CachyOS / Arch**
```sh
sudo pacman -S --needed python git
git clone https://github.com/VetTV-Studios/vettv-linux-game-tuner && cd vettv-linux-game-tuner
python -m venv .venv && source .venv/bin/activate   # fish: source .venv/bin/activate.fish
pip install -e .
./run-demo.sh                                       # safe sandboxed demo GUI
linux-game-tuner --allow-real-home gui              # your real Steam/Heroic library
```

**SteamOS (Desktop Mode)**: same steps in Konsole; keep the venv in your home folder.

**CLI**
```sh
linux-game-tuner --demo list
linux-game-tuner --config-root /tmp/vettv-linux-game-tuner-demo \
    preview "Cyberpunk 2077" --gamemode --mangohud compact-broadcast --scx scx_bpfland --tweak nvapi
```

## Download
Grab the AppImage, a standalone tarball, or the Python wheel from the [v0.1.0 release](https://github.com/VetTV-Studios/vettv-linux-game-tuner/releases/tag/v0.1.0). The [release workflow](.github/workflows/release.yml) builds and publishes them on every `v*` tag.

## Packaging
Sketches under [`packaging/`](packaging/): an Arch [`PKGBUILD`](packaging/PKGBUILD), a Flatpak manifest, and a `.desktop` entry.

## Tests
```sh
python -m unittest discover -s tests -v
```

See [`PLAN.md`](PLAN.md) for architecture and the VetTV Desktop integration plan. The marketing/docs site lives in [`site/`](site/).

## License
GPL-2.0-or-later. Made by [VetTV Studios](https://vettvstudios.com). Not affiliated with Valve, Heroic, ProtonDB, or MangoHud.
