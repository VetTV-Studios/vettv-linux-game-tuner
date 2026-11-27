#!/bin/sh
set -eu
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$HERE"
PYTHON=${PYTHON:-"$HERE/venv/bin/python"}
if [ ! -x "$PYTHON" ]; then
  PYTHON=python3
fi
exec "$PYTHON" -m linux_game_tuner --demo --offline gui "$@"
