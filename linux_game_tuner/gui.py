"""VetTV Desktop companion GUI for Linux Game Tuner."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import apply as apply_mod
from . import backup, discovery, mangohud, protondb, sched_ext, tweaks
from .launch_options import compose, parse
from .models import Game
from .paths import Roots
from .style import CRIMSON, CYAN, MUTED, QSS, TIER_COLORS, TEXT, TEXT_BRIGHT


def _badge_qss(bg: str, fg: str = "#0A0E1A") -> str:
    return (
        f"QLabel#badge {{ background: {bg}; color: {fg}; border-radius: 9px; "
        f"padding: 2px 8px; font-size: 10px; font-weight: 700; letter-spacing: 0.8px; }}"
    )


def _tier_fg(tier: str) -> str:
    if tier in {"platinum", "silver"}:
        return "#0A0E1A"
    if tier in {"gold", "native", "bronze"}:
        return "#0A0E1A"
    return TEXT_BRIGHT



def _style_pill(btn: QPushButton) -> QPushButton:
    btn.setMinimumHeight(32)
    btn.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    return btn

class Pill(QLabel):
    def __init__(self, text: str, color: str, *, fg: str | None = None, parent=None) -> None:
        super().__init__(text.upper(), parent)
        self.setObjectName("badge")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(_badge_qss(color, fg or _tier_fg(text.lower())))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)


class GameRow(QWidget):
    def __init__(self, game: Game, tier: str, parent=None) -> None:
        super().__init__(parent)
        self.game = game
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(4)
        title = QLabel(game.name)
        title.setStyleSheet(f"color: {TEXT_BRIGHT}; font-weight: 600; font-size: 13px;")
        title.setWordWrap(False)
        meta = QHBoxLayout()
        meta.setSpacing(6)
        store = "STEAM" if game.store == "steam" else f"HEROIC · {(game.storefront or '').upper()}"
        store_color = CYAN if game.store == "steam" else CRIMSON
        meta.addWidget(Pill(store, store_color, fg="#0A0E1A"))
        meta.addWidget(Pill(tier, TIER_COLORS.get(tier, MUTED), fg=_tier_fg(tier)))
        meta.addStretch(1)
        layout.addWidget(title)
        layout.addLayout(meta)
        self.setMinimumHeight(62)


class MainWindow(QMainWindow):
    def __init__(self, roots: Roots, *, offline: bool = False) -> None:
        super().__init__()
        self.roots = roots
        self.offline = offline
        self.roots.ensure_app_dirs()
        self.client = protondb.ProtonDBClient(self.roots.protondb_cache)
        self.games: list[Game] = []
        self.summaries: dict[str, protondb.ProtonDBSummary] = {}
        self.current: Game | None = None
        self._filter = "all"
        self._search = ""
        self._updating = False

        self.setWindowTitle("VetTV Linux Game Tuner")
        self.resize(1600, 1000)
        self.setMinimumSize(QSize(1280, 860))

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_topbar())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, 16, 16, 16)
        body_layout.setSpacing(12)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self._build_sidebar())
        split.addWidget(self._build_editor())
        split.setSizes([380, 1060])
        split.setStretchFactor(1, 1)
        body_layout.addWidget(split, 1)
        body_layout.addWidget(self._build_backups())
        outer.addWidget(body, 1)

        self.reload()
        self._preselect_demo_game()

    # --- chrome ---------------------------------------------------------
    def _build_topbar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("topBar")
        bar.setFixedHeight(72)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(22, 8, 22, 8)
        brand = QVBoxLayout()
        brand.setSpacing(0)
        mark = QLabel("VETTV STUDIOS")
        mark.setObjectName("brandMark")
        title = QLabel("LINUX GAME TUNER")
        title.setObjectName("brandTitle")
        sub = QLabel("CachyOS  ·  SteamOS  ·  VetTV Desktop companion")
        sub.setObjectName("brandSub")
        brand.addWidget(mark)
        brand.addWidget(title)
        brand.addWidget(sub)
        layout.addLayout(brand)
        layout.addStretch(1)
        self.mode_pill = Pill("DEMO SANDBOX", CRIMSON, fg=TEXT_BRIGHT)
        self.scx_pill = Pill("SCX —", MUTED, fg=TEXT_BRIGHT)
        self.sync_pill = Pill("PROTONDB CACHE", CYAN, fg="#0A0E1A")
        layout.addWidget(self.mode_pill)
        layout.addWidget(self.scx_pill)
        layout.addWidget(self.sync_pill)
        return bar

    def _build_sidebar(self) -> QWidget:
        box = QFrame()
        box.setObjectName("card")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        heading = QLabel("GAME LIBRARY")
        heading.setObjectName("section")
        layout.addWidget(heading)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search Steam & Heroic…")
        self.search.textChanged.connect(self._on_search)
        layout.addWidget(self.search)
        filters = QHBoxLayout()
        self.filter_group = QButtonGroup(self)
        self.filter_group.setExclusive(True)
        for key, label in (("all", "All"), ("steam", "Steam"), ("heroic", "Heroic")):
            btn = QPushButton(label)
            btn.setObjectName("tweak")
            _style_pill(btn)
            btn.setCheckable(True)
            btn.setChecked(key == "all")
            btn.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.filter_group.addButton(btn)
            filters.addWidget(btn)
        layout.addLayout(filters)
        self.list_widget = QListWidget()
        self.list_widget.setSpacing(2)
        self.list_widget.currentItemChanged.connect(self._on_select)
        layout.addWidget(self.list_widget, 1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("muted")
        layout.addWidget(self.count_label)
        return box

    def _build_editor(self) -> QWidget:
        wrap = QWidget()
        layout = QVBoxLayout(wrap)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        header = QFrame()
        header.setObjectName("editorCard")
        head = QVBoxLayout(header)
        head.setContentsMargins(18, 14, 18, 14)
        top = QHBoxLayout()
        titles = QVBoxLayout()
        self.game_title = QLabel("Select a game")
        self.game_title.setObjectName("gameTitle")
        self.game_meta = QLabel("Steam and Heroic libraries appear here.")
        self.game_meta.setObjectName("muted")
        titles.addWidget(self.game_title)
        titles.addWidget(self.game_meta)
        top.addLayout(titles, 1)
        self.store_pill = Pill("—", MUTED)
        self.tier_pill = Pill("—", MUTED)
        self.tier_detail = QLabel("")
        self.tier_detail.setObjectName("muted")
        self.tier_detail.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        top.addWidget(self.store_pill, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self.tier_pill, 0, Qt.AlignmentFlag.AlignTop)
        head.addLayout(top)
        head.addWidget(self.tier_detail)
        layout.addWidget(header)

        tweaks_card = QFrame()
        tweaks_card.setObjectName("editorCard")
        tweaks_card.setMinimumHeight(148)
        tlayout = QVBoxLayout(tweaks_card)
        tlayout.setContentsMargins(18, 14, 18, 14)
        tlayout.addWidget(self._section("COMMUNITY TWEAK PRESETS"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.tweak_buttons: dict[str, QPushButton] = {}
        for preset in tweaks.PRESETS:
            btn = QPushButton(preset.label)
            btn.setObjectName("tweak")
            _style_pill(btn)
            btn.setCheckable(True)
            btn.setToolTip(preset.description)
            btn.toggled.connect(self._refresh_preview)
            self.tweak_buttons[preset.id] = btn
            row.addWidget(btn)
        row.addStretch(1)
        tlayout.addLayout(row)
        # Hidden state holders — GameMode pill and MangoHud presets are the visible controls.
        self.gamemode_box = QCheckBox("gamemoderun wrapper")
        self.mangohud_box = QCheckBox("mangohud wrapper")
        self.gamemode_box.hide()
        self.mangohud_box.hide()
        self.gamemode_box.toggled.connect(self._refresh_preview)
        self.mangohud_box.toggled.connect(self._on_mangohud_wrapper)
        self.tweak_buttons["gamemode"].toggled.connect(self.gamemode_box.setChecked)
        layout.addWidget(tweaks_card)

        mid = QHBoxLayout()
        mid.addWidget(self._build_scx_card(), 1)
        mid.addWidget(self._build_hud_card(), 1)
        layout.addLayout(mid)

        args_card = QFrame()
        args_card.setObjectName("editorCard")
        al = QVBoxLayout(args_card)
        al.setContentsMargins(18, 14, 18, 14)
        al.addWidget(self._section("CUSTOM USER ARGS"))
        self.user_args = QLineEdit()
        self.user_args.setPlaceholderText("Kept as-is. Example: -skipStartScreen -novid")
        self.user_args.textChanged.connect(self._refresh_preview)
        al.addWidget(self.user_args)
        layout.addWidget(args_card)

        preview = QFrame()
        preview.setObjectName("previewBar")
        pl = QVBoxLayout(preview)
        pl.setContentsMargins(16, 10, 16, 10)
        pl.addWidget(self._section("LAUNCH COMMAND PREVIEW"))
        self.preview_label = QLabel("%command%")
        self.preview_label.setObjectName("previewCmd")
        self.preview_label.setWordWrap(True)
        self.preview_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        pl.addWidget(self.preview_label)
        layout.addWidget(preview)

        actions = QHBoxLayout()
        self.diff_view = QPlainTextEdit()
        self.diff_view.setReadOnly(True)
        self.diff_view.setPlaceholderText("Click Preview Diff to see the exact file changes before Apply.")
        self.diff_view.setFixedHeight(100)
        self.diff_view.setStyleSheet("font-family: 'IBM Plex Mono', monospace; font-size: 11px;")
        layout.addWidget(self.diff_view)
        self.preview_btn = QPushButton("Preview Diff")
        self.preview_btn.setMinimumHeight(34)
        self.preview_btn.setObjectName("ghost")
        self.preview_btn.clicked.connect(self.show_diff)
        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setMinimumHeight(34)
        self.apply_btn.setObjectName("primary")
        self.apply_btn.clicked.connect(self.apply_current)
        self.revert_btn = QPushButton("Revert Last")
        self.revert_btn.setMinimumHeight(34)
        self.revert_btn.clicked.connect(self.revert_last)
        actions.addWidget(self.preview_btn)
        actions.addStretch(1)
        actions.addWidget(self.revert_btn)
        actions.addWidget(self.apply_btn)
        layout.addLayout(actions)
        return wrap

    def _build_scx_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("editorCard")
        card.setMinimumHeight(132)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.addWidget(self._section("SCHED-EXT SELECTOR"))
        self.scx_group = QButtonGroup(self)
        self.scx_group.setExclusive(True)
        self.scx_buttons: dict[str, QPushButton] = {}
        row = QHBoxLayout()
        for key, label in (
            ("none", "none / default"),
            ("scx_lavd", "scx_lavd"),
            ("scx_bpfland", "scx_bpfland"),
            ("scx_rusty", "scx_rusty"),
        ):
            btn = QPushButton(label)
            btn.setObjectName("scxBtn")
            _style_pill(btn)
            btn.setCheckable(True)
            btn.clicked.connect(self._refresh_preview)
            self.scx_group.addButton(btn)
            self.scx_buttons[key] = btn
            row.addWidget(btn)
        layout.addLayout(row)
        self.scx_note = QLabel("")
        self.scx_note.setObjectName("muted")
        self.scx_note.setWordWrap(True)
        self.scx_note.setMaximumHeight(40)
        layout.addWidget(self.scx_note)
        return card

    def _build_hud_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("editorCard")
        card.setMinimumHeight(132)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.addWidget(self._section("MANGOHUD PRESET"))
        self.hud_group = QButtonGroup(self)
        self.hud_group.setExclusive(True)
        self.hud_buttons: dict[str, QPushButton] = {}
        row = QHBoxLayout()
        for key, label in mangohud.PRESET_LABELS.items():
            btn = QPushButton(label)
            btn.setObjectName("preset")
            _style_pill(btn)
            btn.setCheckable(True)
            btn.setChecked(key == mangohud.PRESET_OFF)
            btn.clicked.connect(self._on_hud_preset)
            self.hud_group.addButton(btn)
            self.hud_buttons[key] = btn
            row.addWidget(btn)
        layout.addLayout(row)
        self.hud_note = QLabel("Off leaves the player's MangoHud config untouched.")
        self.hud_note.setObjectName("muted")
        self.hud_note.setWordWrap(True)
        layout.addWidget(self.hud_note)
        return card

    def _build_backups(self) -> QWidget:
        card = QFrame()
        card.setObjectName("backupBar")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        heading = QHBoxLayout()
        heading.addWidget(self._section("BACKUP / REVERT HISTORY"))
        heading.addStretch(1)
        self.backup_status = QLabel("")
        self.backup_status.setObjectName("muted")
        heading.addWidget(self.backup_status)
        layout.addLayout(heading)
        self.backup_table = QTableWidget(0, 5)
        self.backup_table.setHorizontalHeaderLabels(["Snapshot", "Game", "Files", "SHA-256", "Note"])
        self.backup_table.verticalHeader().setVisible(False)
        self.backup_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.backup_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.backup_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.backup_table.setFixedHeight(78)
        self.backup_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.backup_table)
        row = QHBoxLayout()
        restore = QPushButton("Restore Selected")
        restore.clicked.connect(self.restore_selected)
        row.addStretch(1)
        row.addWidget(restore)
        layout.addLayout(row)
        return card

    def _section(self, text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section")
        return label

    # --- data -----------------------------------------------------------
    def reload(self) -> None:
        self.games = discovery.discover_games(self.roots)
        self.summaries = {}
        for game in self.games:
            if game.protondb_appid:
                self.summaries[game.id] = self.client.get(
                    game.protondb_appid, offline=self.offline, native=game.native_linux
                )
            elif game.native_linux:
                self.summaries[game.id] = protondb.ProtonDBSummary(appid="", tier="native", source="native")
        status = sched_ext.detect(probe_root=self.roots.scx_probe_root() if self.roots.scx_probe_root().exists() else None)
        active = status.active
        available = ", ".join(status.available) or "none found"
        self.scx_pill.setText(f"SCX {active.upper()}")
        self.scx_pill.setStyleSheet(_badge_qss(CYAN if active != "none" else MUTED, "#0A0E1A"))
        self.scx_pill.setToolTip(f"Active: {active}\nInstalled: {available}")
        self.mode_pill.setText("DEMO SANDBOX" if "demo" in str(self.roots.config_root) or str(self.roots.config_root).startswith("/tmp/") else "CONFIG ROOT")
        self._populate_list()
        self._reload_backups()

    def _tier_for(self, game: Game) -> str:
        summary = self.summaries.get(game.id)
        if game.native_linux:
            return "native"
        if summary is None:
            return "n/a"
        return summary.effective_tier

    def _populate_list(self) -> None:
        self.list_widget.clear()
        visible = 0
        for game in self.games:
            if self._filter != "all" and game.store != self._filter:
                continue
            if self._search and self._search.lower() not in game.name.lower() and self._search not in (game.appid or ""):
                continue
            item = QListWidgetItem()
            row = GameRow(game, self._tier_for(game))
            item.setSizeHint(row.sizeHint())
            item.setData(Qt.ItemDataRole.UserRole, game.id)
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, row)
            visible += 1
        self.count_label.setText(f"{visible} of {len(self.games)} games")

    def _preselect_demo_game(self) -> None:
        prefer = ("steam:1091500", "Cyberpunk 2077")
        for index in range(self.list_widget.count()):
            item = self.list_widget.item(index)
            if item.data(Qt.ItemDataRole.UserRole) in prefer:
                self.list_widget.setCurrentItem(item)
                self.list_widget.scrollToItem(item, self.list_widget.ScrollHint.PositionAtCenter)
                self._apply_screenshot_defaults()
                return
        if self.list_widget.count():
            self.list_widget.setCurrentRow(0)

    def _apply_screenshot_defaults(self) -> None:
        """Fill the editor with a realistic recommended setup for the screenshot."""
        if self.current is None:
            return
        self._updating = True
        self.gamemode_box.setChecked(True)
        self.tweak_buttons["gamemode"].setChecked(True)
        self.tweak_buttons["nvapi"].setChecked(True)
        if "cyberpunk" in self.current.name.lower():
            self.tweak_buttons["fsr"].setChecked(True)
            self._set_checked(self.hud_buttons, mangohud.PRESET_COMPACT)
            self.mangohud_box.setChecked(True)
            self._set_checked(self.scx_buttons, "scx_bpfland")
        self._updating = False
        self._refresh_preview()
        self.show_diff()

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._populate_list()

    def _on_search(self, text: str) -> None:
        self._search = text
        self._populate_list()

    def _on_select(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        if current is None:
            return
        game_id = current.data(Qt.ItemDataRole.UserRole)
        try:
            game = discovery.get_game(self.roots, game_id)
        except KeyError:
            return
        self.load_game(game)

    def load_game(self, game: Game) -> None:
        self.current = game
        self._updating = True
        self.game_title.setText(game.name)
        bits = [game.store.upper()]
        if game.storefront:
            bits.append(game.storefront)
        if game.appid:
            bits.append(f"appid {game.appid}")
        if game.executable:
            bits.append(game.executable)
        self.game_meta.setText("  ·  ".join(bits))
        store_label = "STEAM" if game.store == "steam" else f"HEROIC · {(game.storefront or '').upper()}"
        self.store_pill.setText(store_label)
        self.store_pill.setStyleSheet(_badge_qss(CYAN if game.store == "steam" else CRIMSON, "#0A0E1A"))
        tier = self._tier_for(game)
        self.tier_pill.setText(tier.upper())
        self.tier_pill.setStyleSheet(_badge_qss(TIER_COLORS.get(tier, MUTED), _tier_fg(tier)))
        summary = self.summaries.get(game.id)
        if summary:
            details = [f"ProtonDB {summary.effective_tier}"]
            if summary.total:
                details.append(f"{summary.total} reports")
            if summary.confidence:
                details.append(f"confidence {summary.confidence}")
            if summary.source:
                details.append(f"source {summary.source}")
            if summary.cached_at:
                details.append(f"cached {summary.cached_at}")
            self.tier_detail.setText("  ·  ".join(details))
        else:
            self.tier_detail.setText("No ProtonDB summary (Heroic titles use Steam appid only when known).")

        parsed = parse(game.launch_options)
        self.user_args.setText(" ".join(parsed.user_args))
        self.gamemode_box.setChecked(parsed.gamemode)
        self.mangohud_box.setChecked(parsed.mangohud)
        for tweak_id, btn in self.tweak_buttons.items():
            preset = tweaks.PRESET_BY_ID[tweak_id]
            on = all(parsed.env.get(k) == v for k, v in preset.env.items()) if preset.env else (preset.id == "gamemode" and parsed.gamemode)
            if preset.id == "gamemode":
                on = parsed.gamemode
            btn.setChecked(bool(on))
        recommended = sched_ext.recommend_for(game.name, native=game.native_linux)
        self._set_checked(self.scx_buttons, recommended)
        hud_preset = mangohud.PRESET_OFF
        if parsed.mangohud:
            hud_preset = mangohud.PRESET_COMPACT
        self._set_checked(self.hud_buttons, hud_preset)
        self.mangohud_box.setChecked(hud_preset != mangohud.PRESET_OFF)
        self._updating = False
        self._refresh_preview()

    def _set_checked(self, buttons: dict[str, QPushButton], key: str) -> None:
        if key in buttons:
            buttons[key].setChecked(True)

    def _selected_hud(self) -> str:
        for key, btn in self.hud_buttons.items():
            if btn.isChecked():
                return key
        return mangohud.PRESET_OFF

    def _selected_scx(self) -> str:
        for key, btn in self.scx_buttons.items():
            if btn.isChecked():
                return key
        return "none"

    def _on_hud_preset(self) -> None:
        preset = self._selected_hud()
        self.mangohud_box.setChecked(preset != mangohud.PRESET_OFF)
        self._refresh_preview()

    def _on_mangohud_wrapper(self, checked: bool) -> None:
        if self._updating:
            return
        if not checked:
            self._set_checked(self.hud_buttons, mangohud.PRESET_OFF)
        elif self._selected_hud() == mangohud.PRESET_OFF:
            self._set_checked(self.hud_buttons, mangohud.PRESET_MINIMAL)
        self._refresh_preview()

    def current_plan(self):
        game = self.current
        if game is None:
            return None
        env_updates: dict[str, str | None] = {}
        gamemode = self.gamemode_box.isChecked() or self.tweak_buttons["gamemode"].isChecked()
        for tweak_id, btn in self.tweak_buttons.items():
            preset = tweaks.PRESET_BY_ID[tweak_id]
            if not preset.env:
                continue
            if btn.isChecked():
                env_updates.update(preset.env)
            else:
                for key in preset.env:
                    env_updates.setdefault(key, None)
        user = self.user_args.text().strip()
        base = compose(game.launch_options, user_args=user.split() if user else [], replace_user_args=True)
        return apply_mod.build_plan(
            game,
            self.roots,
            launch_options_text=base,
            mangohud_preset=self._selected_hud(),
            scx_scheduler=self._selected_scx(),
            gamemode=gamemode,
            env_updates=env_updates or None,
        )

    def _refresh_preview(self) -> None:
        if self._updating:
            return
        plan = self.current_plan()
        if plan is None:
            self.preview_label.setText("%command%")
            return
        self.preview_label.setText(plan.launch_options or "(no launch options)")
        rec = sched_ext.recommend_for(self.current.name if self.current else "", native=bool(self.current and self.current.native_linux))
        chosen = self._selected_scx()
        blurb = sched_ext.RECOMMENDATIONS.get(chosen, "")
        if rec == chosen:
            note = f"Recommended: {rec}. {blurb}"
        else:
            note = f"Recommended for this title: {rec}. Selected: {chosen}. {blurb}"
        self.scx_note.setText(note)
        hud = self._selected_hud()
        if hud == mangohud.PRESET_OFF:
            self.hud_note.setText("Off leaves the player's MangoHud config untouched.")
        else:
            path = plan.mangohud_path or "wine-<exe>.conf"
            self.hud_note.setText(f"Will write {path} and set MANGOHUD_CONFIGFILE. sched-ext is preview-only (no root).")

    def show_diff(self) -> None:
        plan = self.current_plan()
        if plan is None or self.current is None:
            return
        preview = apply_mod.preview(self.current, self.roots, plan)
        text = preview.unified_diff() or "(no file changes)"
        self.diff_view.setPlainText(text)

    def apply_current(self) -> None:
        plan = self.current_plan()
        if plan is None or self.current is None:
            return
        preview = apply_mod.preview(self.current, self.roots, plan)
        self.diff_view.setPlainText(preview.unified_diff() or "(no file changes)")
        if not preview.has_changes:
            QMessageBox.information(self, "Nothing to apply", "The files already match this plan.")
            return
        manifest = apply_mod.apply(preview, self.roots, note=f"gui apply {self.current.id}")
        # Refresh the in-memory launch options so a second apply is a no-op / based on new state.
        self.current.launch_options = plan.launch_options
        self.backup_status.setText(f"Applied. Snapshot {manifest.id} verified.")
        self._reload_backups()

    def revert_last(self) -> None:
        rows = backup.list_backups(self.roots.backup_root)
        if not rows:
            QMessageBox.information(self, "No backups", "There is nothing to restore yet.")
            return
        self._restore(rows[0].id)

    def restore_selected(self) -> None:
        row = self.backup_table.currentRow()
        if row < 0:
            self.revert_last()
            return
        item = self.backup_table.item(row, 0)
        if item:
            self._restore(item.text())

    def _restore(self, backup_id: str) -> None:
        apply_mod.revert(self.roots, backup_id)
        self.backup_status.setText(f"Restored {backup_id} (SHA-256 verified, byte-for-byte).")
        self.reload()
        # Reselect the same game if possible.
        if self.current:
            for index in range(self.list_widget.count()):
                item = self.list_widget.item(index)
                if item.data(Qt.ItemDataRole.UserRole) == self.current.id:
                    self.list_widget.setCurrentItem(item)
                    break

    def _reload_backups(self) -> None:
        rows = backup.list_backups(self.roots.backup_root)
        self.backup_table.setRowCount(len(rows))
        for index, manifest in enumerate(rows):
            verified = "ok"
            try:
                backup.verify_snapshot(manifest)
            except backup.BackupError:
                verified = "FAILED"
            values = [
                manifest.id,
                manifest.game_id or "—",
                str(len(manifest.files)),
                verified,
                manifest.note,
            ]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setForeground(QColor(TEXT if verified == "ok" else CRIMSON))
                self.backup_table.setItem(index, col, item)
        if not rows:
            self.backup_status.setText("No snapshots yet. Apply creates a SHA-256 verified backup first.")


def run_gui(roots: Roots, *, offline: bool = False, screenshot: Path | None = None) -> int:
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    font = QFont("IBM Plex Sans", 11)
    app.setFont(font)
    window = MainWindow(roots, offline=offline)
    window.show()
    if screenshot:
        screenshot = Path(screenshot)
        screenshot.parent.mkdir(parents=True, exist_ok=True)

        def _grab() -> None:
            QApplication.processEvents()
            window.repaint()
            QApplication.processEvents()
            pix: QPixmap = window.grab()
            if pix.width() < 100:
                # Fallback to the window's backing store via render.
                pix = QPixmap(window.size())
                pix.fill(QColor("#0A0E1A"))
                painter = QPainter(pix)
                window.render(painter)
                painter.end()
            ok = pix.save(str(screenshot), "PNG")
            if not ok:
                raise SystemExit(f"failed to write screenshot {screenshot}")
            app.quit()

        QTimer.singleShot(800, _grab)
        return app.exec()
    return app.exec()
