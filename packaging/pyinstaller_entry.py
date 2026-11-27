"""PyInstaller entry point for the packaged Linux Game Tuner (AppImage / binary)."""
import sys

from linux_game_tuner.cli import main

if __name__ == "__main__":
    argv = sys.argv[1:]
    # Launched with no arguments (e.g. double-clicking the AppImage): open the GUI on the real library.
    if not argv:
        argv = ["--allow-real-home", "gui"]
    raise SystemExit(main(argv))
