"""Compose Steam-style launch options without dropping the user's own args."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

# Wrappers this tuner manages (order is the usual "nice" prefix).
MANAGED_WRAPPERS = ("gamemoderun", "mangohud")

# Environment prefixes / exact keys the tuner is allowed to add or remove.
MANAGED_ENV_PREFIXES = (
    "PROTON_",
    "DXVK_",
    "VKD3D_",
    "MANGOHUD",
    "WINE_FULLSCREEN_FSR",
    "ENABLE_VKBASALT",
    "ENABLE_GAMESCOPE",
    "SDL_VIDEODRIVER",
    "__GL_",
)
MANAGED_ENV_EXACT = {
    "gamemoderun",  # not an env, defensive
    "MANGOHUD",
    "MANGOHUD_CONFIG",
    "MANGOHUD_CONFIGFILE",
    "DXVK_ASYNC",
    "ENABLE_VKBASALT",
    "SDL_VIDEODRIVER",
}

MANGOHUD_WRAPPER = "mangohud"
GAMEMODE_WRAPPER = "gamemoderun"
COMMAND_TOKEN = "%command%"


def is_managed_env(key: str) -> bool:
    if key in MANAGED_ENV_EXACT:
        return True
    return any(key.startswith(prefix) for prefix in MANAGED_ENV_PREFIXES)


def tokenize(text: str) -> list[str]:
    """Split a launch-options string, keeping quoted env values intact."""
    tokens: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        buf: list[str] = []
        if text[i] in {'"', "'"}:
            buf.append(_consume_quoted(text, i)[0])
            i = _consume_quoted(text, i)[1]
            tokens.append(buf[0])
            continue
        while i < n and not text[i].isspace():
            if text[i] in {'"', "'"}:
                chunk, i = _consume_quoted(text, i, keep_quotes=True)
                buf.append(chunk)
            else:
                buf.append(text[i])
                i += 1
        tokens.append("".join(buf))
    return tokens


def _consume_quoted(text: str, i: int, *, keep_quotes: bool = False) -> tuple[str, int]:
    quote = text[i]
    i += 1
    out: list[str] = [quote] if keep_quotes else []
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            if keep_quotes:
                out.append(ch)
                out.append(text[i + 1])
            else:
                out.append(text[i + 1])
            i += 2
            continue
        if ch == quote:
            if keep_quotes:
                out.append(ch)
            return "".join(out), i + 1
        out.append(ch)
        i += 1
    return "".join(out), i


def split_env_token(token: str) -> tuple[str, str] | None:
    if token.startswith("=") or "=" not in token:
        return None
    key, value = token.split("=", 1)
    if not key or not _is_env_name(key):
        return None
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]
    return key, value


def _is_env_name(key: str) -> bool:
    if not key or key[0].isdigit():
        return False
    return all(ch.isalnum() or ch == "_" for ch in key)


@dataclass
class LaunchOptions:
    wrappers: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    opaque_prefix: list[str] = field(default_factory=list)  # e.g. gamescope ... --
    user_args: list[str] = field(default_factory=list)
    had_command: bool = False

    @property
    def gamemode(self) -> bool:
        return GAMEMODE_WRAPPER in self.wrappers

    @property
    def mangohud(self) -> bool:
        return MANGOHUD_WRAPPER in self.wrappers or "MANGOHUD" in self.env

    def compose(self) -> str:
        parts: list[str] = []
        parts.extend(self.opaque_prefix)
        for wrapper in MANAGED_WRAPPERS:
            if wrapper in self.wrappers:
                parts.append(wrapper)
        for wrapper in self.wrappers:
            if wrapper not in MANAGED_WRAPPERS:
                parts.append(wrapper)
        for key, value in self.env.items():
            parts.append(f"{key}={_format_env_value(value)}")
        # Only emit %command% when there is a wrapper, env var, or opaque prefix
        # that must sit in front of the real executable. Bare user args stay bare.
        if parts:
            parts.append(COMMAND_TOKEN)
        parts.extend(self.user_args)
        return " ".join(parts).strip()


def _format_env_value(value: str) -> str:
    if value == "" or any(ch.isspace() for ch in value) or any(ch in value for ch in "\"'"):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f"\"{escaped}\""
    return value


def parse(text: str) -> LaunchOptions:
    tokens = tokenize(text or "")
    wrappers: list[str] = []
    env: dict[str, str] = {}
    opaque: list[str] = []
    user_args: list[str] = []
    had_command = False
    before_command = True
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token.lower() == COMMAND_TOKEN:
            had_command = True
            before_command = False
            i += 1
            continue
        if not before_command:
            user_args.append(token)
            i += 1
            continue
        env_pair = split_env_token(token)
        if env_pair is not None:
            env[env_pair[0]] = env_pair[1]
            i += 1
            continue
        name = Path_name(token)
        if name == "gamescope" or token == "gamescope":
            opaque.append(token)
            i += 1
            while i < len(tokens) and tokens[i].lower() != COMMAND_TOKEN:
                opaque.append(tokens[i])
                if tokens[i] == "--":
                    i += 1
                    break
                i += 1
            continue
        if name in MANAGED_WRAPPERS or _looks_like_wrapper(token):
            wrappers.append(name)
            i += 1
            continue
        # Unknown token before %command% — keep it (user wrapper or flag).
        wrappers.append(token)
        i += 1

    # If there was no %command% and no wrappers/env, every token is a user arg.
    if not had_command and not env and not any(_is_known_wrapper(w) for w in wrappers) and not opaque:
        user_args = list(wrappers)
        wrappers = []

    # De-dup managed wrappers, preserve first-seen unmanaged ones.
    cleaned: list[str] = []
    seen: set[str] = set()
    for wrapper in wrappers:
        key = Path_name(wrapper)
        if key in seen and key in MANAGED_WRAPPERS:
            continue
        seen.add(key)
        cleaned.append(key if key in MANAGED_WRAPPERS else wrapper)

    return LaunchOptions(
        wrappers=cleaned,
        env=env,
        opaque_prefix=opaque,
        user_args=user_args,
        had_command=had_command,
    )


def Path_name(token: str) -> str:
    return token.replace("\\", "/").split("/")[-1]


def _looks_like_wrapper(token: str) -> bool:
    name = Path_name(token)
    return name in MANAGED_WRAPPERS


def _is_known_wrapper(token: str) -> bool:
    return Path_name(token) in MANAGED_WRAPPERS


def compose(
    existing: str,
    *,
    gamemode: bool | None = None,
    mangohud: bool | None = None,
    env_updates: dict[str, str | None] | None = None,
    user_args: Iterable[str] | None = None,
    replace_user_args: bool = False,
) -> str:
    """Merge managed flags into an existing LaunchOptions string.

    ``env_updates`` maps env var names to new values. A value of ``None``
    removes a *managed* env var. Unmanaged env vars are never removed.
    """
    opts = parse(existing)
    if gamemode is True and GAMEMODE_WRAPPER not in opts.wrappers:
        opts.wrappers.insert(0, GAMEMODE_WRAPPER)
    elif gamemode is False:
        opts.wrappers = [w for w in opts.wrappers if Path_name(w) != GAMEMODE_WRAPPER]

    if mangohud is True and MANGOHUD_WRAPPER not in opts.wrappers:
        # Place mangohud after gamemoderun when both are present.
        if GAMEMODE_WRAPPER in opts.wrappers:
            idx = opts.wrappers.index(GAMEMODE_WRAPPER) + 1
            opts.wrappers.insert(idx, MANGOHUD_WRAPPER)
        else:
            opts.wrappers.insert(0, MANGOHUD_WRAPPER)
    elif mangohud is False:
        opts.wrappers = [w for w in opts.wrappers if Path_name(w) != MANGOHUD_WRAPPER]
        for key in list(opts.env):
            if key in {"MANGOHUD", "MANGOHUD_CONFIG", "MANGOHUD_CONFIGFILE"}:
                del opts.env[key]

    if env_updates:
        for key, value in env_updates.items():
            if value is None:
                if is_managed_env(key) and key in opts.env:
                    del opts.env[key]
                continue
            opts.env[key] = value

    if user_args is not None:
        incoming = list(user_args)
        if replace_user_args:
            opts.user_args = incoming
        else:
            # Keep existing args, then append any that are not already present.
            have = set(opts.user_args)
            for arg in incoming:
                if arg not in have:
                    opts.user_args.append(arg)
                    have.add(arg)

    if opts.wrappers or opts.env or opts.opaque_prefix:
        opts.had_command = True
    return opts.compose()


def decompose_for_heroic(text: str) -> tuple[list[str], dict[str, str], str]:
    opts = parse(text)
    wrappers = [w for w in opts.wrappers]
    args = " ".join(opts.user_args)
    return wrappers, dict(opts.env), args
