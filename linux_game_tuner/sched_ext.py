"""Detect sched-ext (scx_*) schedulers and generate safe, root-free previews."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

KNOWN_SCHEDULERS = ("scx_bpfland", "scx_lavd", "scx_rusty")

RECOMMENDATIONS = {
    "scx_lavd": "Low-latency pick for handhelds and competitive play (Steam Deck / SteamOS).",
    "scx_bpfland": "Best fit for a desktop that is gaming and multitasking at once.",
    "scx_rusty": "Solid general-purpose sched-ext default when you do not need a more specific pick.",
    "none": "Stock kernel scheduler (CFS / EEVDF). Use this to undo a previous scx_* choice or when sched-ext is not installed.",
}

# Per-game (or per-class) notes. sched-ext is system-wide today, so these are
# recommendations plus a generated drop-in / wrapper — never silently applied.
CLASS_HINTS = {
    "competitive": "scx_lavd",
    "handheld": "scx_lavd",
    "desktop": "scx_bpfland",
    "heavy": "scx_bpfland",
    "general": "scx_rusty",
}


@dataclass
class SchedExtStatus:
    available: list[str] = field(default_factory=list)
    active: str = "none"
    kernel_support: bool = False
    notes: list[str] = field(default_factory=list)
    probe_root: Path | None = None


@dataclass
class SchedExtPlan:
    scheduler: str
    recommended: str
    recommendation_note: str
    default_file: str
    systemd_dropin: str
    shell_command: str
    wrapper_script: str
    requires_root_to_apply: bool = True

    def preview_text(self) -> str:
        return (
            f"# sched-ext preview — nothing here is applied (does not require root)\n"
            f"# Recommended: {self.recommended}\n"
            f"# {self.recommendation_note}\n\n"
            f"# 1) CachyOS / scx.service environment file (/etc/default/scx):\n"
            f"{self.default_file}\n\n"
            f"# 2) systemd drop-in (/etc/systemd/system/scx.service.d/vettv.conf):\n"
            f"{self.systemd_dropin}\n\n"
            f"# 3) One-shot (requires root when you choose to apply):\n"
            f"{self.shell_command}\n"
        )


def detect(
    *,
    probe_root: Path | None = None,
    path_extra: Path | None = None,
    path: str | None = None,
) -> SchedExtStatus:
    """Detect installed and active scx_* schedulers.

    ``probe_root`` lets tests/--demo supply a fake sysfs tree:
        <probe_root>/sched_ext/state
        <probe_root>/sched_ext/root/ops
    ``path_extra`` is prepended to PATH for binary discovery.
    """
    status = SchedExtStatus(probe_root=probe_root)
    search_path = path if path is not None else os.environ.get("PATH", "")
    if path_extra is not None:
        search_path = f"{path_extra}:{search_path}"

    available: list[str] = []
    for name in KNOWN_SCHEDULERS:
        located = shutil.which(name, path=search_path)
        if located:
            available.append(name)
        elif probe_root is not None and (Path(probe_root) / "bin" / name).exists():
            available.append(name)
    status.available = available

    sysfs = Path("/sys/kernel/sched_ext")
    if probe_root is not None:
        sysfs = Path(probe_root) / "sched_ext"
    state_file = sysfs / "state"
    ops_file = sysfs / "root" / "ops"
    # Older kernels used `root/ops`; some builds expose `root/ops` or `ops`.
    if not ops_file.is_file():
        alt = sysfs / "ops"
        if alt.is_file():
            ops_file = alt

    if state_file.is_file():
        status.kernel_support = True
        state = state_file.read_text(encoding="utf-8", errors="replace").strip()
        status.notes.append(f"sched_ext state: {state}")
        if ops_file.is_file():
            active = ops_file.read_text(encoding="utf-8", errors="replace").strip()
            if active:
                # ops may be a scheduler name or "none"
                if active in KNOWN_SCHEDULERS or active.startswith("scx_"):
                    status.active = active
                elif active.lower() in {"", "none", "(none)"}:
                    status.active = "none"
                else:
                    status.active = active
        elif state.lower() in {"disabled", "off", "none"}:
            status.active = "none"
    else:
        status.kernel_support = False
        if available:
            status.notes.append("scx tools are installed, but /sys/kernel/sched_ext is not present (kernel support off or not mounted).")
        else:
            status.notes.append("No scx_* tools detected and no sched_ext sysfs. Stock kernel scheduler is in use.")
    return status


def recommend_for(game_name: str, *, native: bool = False, handheld: bool = False, storefront: str | None = None) -> str:
    lowered = game_name.lower()
    if handheld:
        return "scx_lavd"
    competitive = ("counter-strike", "cs2", "valorant", "overwatch", "quake", "doom", "ultrakill", "osu")
    heavy = ("cyberpunk", "witcher", "elden", "red dead", "starfield", "baldur", "horizon")
    if any(token in lowered for token in competitive):
        return "scx_lavd"
    if any(token in lowered for token in heavy):
        return "scx_bpfland"
    return "scx_lavd" if handheld else "scx_bpfland" if not native else "scx_rusty"


def generate_plan(scheduler: str, *, recommended: str | None = None, game_name: str = "") -> SchedExtPlan:
    scheduler = _normalize(scheduler)
    recommended = _normalize(recommended or scheduler)
    note = RECOMMENDATIONS.get(scheduler, RECOMMENDATIONS["none"])
    if recommended != scheduler:
        note = f"You chose {scheduler}. Recommended for this title: {recommended}. " + RECOMMENDATIONS.get(recommended, "")

    if scheduler == "none":
        default_file = "SCX_SCHEDULER=\nSCX_FLAGS=\n"
        dropin = (
            "[Service]\n"
            "# Restore the distro default by removing this drop-in.\n"
            "Environment=SCX_SCHEDULER=\n"
        )
        command = "# sudo systemctl stop scx.service   # or: scxctl switch --mode none\n"
        wrapper = _wrapper_script("none")
    else:
        default_file = f"SCX_SCHEDULER={scheduler}\nSCX_FLAGS=\n"
        dropin = (
            "[Service]\n"
            f"Environment=SCX_SCHEDULER={scheduler}\n"
        )
        command = (
            f"# sudo sh -c 'echo SCX_SCHEDULER={scheduler} > /etc/default/scx'\n"
            f"# sudo systemctl restart scx.service\n"
            f"# alternative: sudo {scheduler}\n"
        )
        wrapper = _wrapper_script(scheduler)

    return SchedExtPlan(
        scheduler=scheduler,
        recommended=recommended,
        recommendation_note=note if not game_name else f"{game_name}: {note}",
        default_file=default_file,
        systemd_dropin=dropin,
        shell_command=command,
        wrapper_script=wrapper,
        requires_root_to_apply=True,
    )


def _normalize(value: str) -> str:
    key = (value or "none").strip().lower()
    aliases = {
        "none": "none",
        "default": "none",
        "off": "none",
        "cfs": "none",
        "eevdf": "none",
        "bpfland": "scx_bpfland",
        "scx_bpfland": "scx_bpfland",
        "lavd": "scx_lavd",
        "scx_lavd": "scx_lavd",
        "rusty": "scx_rusty",
        "scx_rusty": "scx_rusty",
    }
    if key not in aliases:
        raise ValueError(f"unknown sched-ext scheduler: {value!r}")
    return aliases[key]


def _wrapper_script(scheduler: str) -> str:
    # A user-level helper that *prints* the action. It never calls sudo by itself.
    return (
        "#!/bin/sh\n"
        "# Generated by VetTV Linux Game Tuner. Preview only — it does not escalate.\n"
        "set -eu\n"
        f"SCHEDULER='{scheduler}'\n"
        "echo \"linux-game-tuner: requested sched-ext scheduler is $SCHEDULER\"\n"
        "echo \"This is a system-wide change and needs root when you decide to apply it.\"\n"
        "if [ \"$SCHEDULER\" = none ]; then\n"
        "  echo \"To apply: sudo systemctl stop scx.service\"\n"
        "else\n"
        "  echo \"To apply: echo SCX_SCHEDULER=$SCHEDULER | sudo tee /etc/default/scx && sudo systemctl restart scx.service\"\n"
        "fi\n"
        "exec \"$@\"\n"
    )
