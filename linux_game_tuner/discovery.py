"""Unify Steam + Heroic library discovery under an isolated config root."""

from __future__ import annotations

from . import heroic, steam
from .models import Game
from .paths import Roots


def discover_games(roots: Roots) -> list[Game]:
    games = steam.discover_games(roots) + heroic.discover_games(roots)
    games.sort(key=lambda game: game.name.lower())
    return games


def get_game(roots: Roots, game_id: str) -> Game:
    for game in discover_games(roots):
        if game.id == game_id or game.appid == game_id or game.name.lower() == game_id.lower():
            return game
    raise KeyError(f"no game matching {game_id!r}")
