"""VetTV Desktop companion palette and QSS (obsidian + crimson/cyan).

Colors follow lanes/vettv-desktop/files/color-schemes/VetTV.colors:
obsidian navy grounds, amber focus, cyan links, crimson negatives,
with crimson/cyan used as the companion chrome accents.
"""

# Official VetTV.colors (RGB from the Plasma scheme).
OBS = "#0A0E1A"       # 10,14,26
BG = "#141825"        # 20,25,37
WINDOW = "#1B2130"    # 27,33,48
CARD = "#1A2238"      # 26,34,56
BUTTON = "#161C2A"    # 22,28,42
AMBER = "#F2B233"     # 242,178,51
CYAN = "#9CC0E8"      # 156,192,232
CRIMSON = "#E0604B"   # 224,96,75
TEXT = "#E6EAF0"      # 230,234,240
TEXT_BRIGHT = "#F4F1EA"
MUTED = "#9AA4B5"     # 154,164,181
GREEN = "#5FD08A"     # 95,208,138
SELECT = "#3469B0"    # 52,105,176
LINE = "#2A3350"

TIER_COLORS = {
    "platinum": "#D9F4FF",
    "gold": AMBER,
    "silver": "#C5CDD8",
    "bronze": "#D18A4A",
    "borked": CRIMSON,
    "native": GREEN,
    "pending": MUTED,
    "unknown": MUTED,
    "n/a": MUTED,
}

QSS = f"""
QMainWindow, QWidget#root {{
    background: {OBS};
    color: {TEXT};
    font-family: "IBM Plex Sans", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
}}
QWidget {{
    color: {TEXT};
    font-family: "IBM Plex Sans", "Noto Sans", "DejaVu Sans", sans-serif;
}}
QLabel#brandMark {{
    color: {CRIMSON};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
}}
QLabel#brandTitle {{
    color: {TEXT_BRIGHT};
    font-size: 22px;
    font-weight: 600;
    letter-spacing: 1px;
}}
QLabel#brandSub {{
    color: {MUTED};
    font-size: 11px;
    letter-spacing: 0.6px;
}}
QFrame#topBar {{
    background: {CARD};
    border: none;
    border-bottom: 2px solid {CRIMSON};
}}
QFrame#card, QFrame#editorCard, QFrame#previewBar, QFrame#backupBar {{
    background: {CARD};
    border: 1px solid {LINE};
    border-radius: 8px;
}}
QFrame#previewBar {{
    background: {BUTTON};
    border: 1px solid {CYAN};
    border-radius: 8px;
}}
QLineEdit, QPlainTextEdit, QTextEdit {{
    background: {BG};
    color: {TEXT};
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: {SELECT};
}}
QLineEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {CYAN};
}}
QListWidget {{
    background: {BG};
    border: 1px solid {LINE};
    border-radius: 8px;
    outline: none;
    padding: 4px;
}}
QListWidget::item {{
    border-radius: 6px;
    padding: 2px;
    margin: 2px 0;
}}
QListWidget::item:selected {{
    background: {SELECT};
}}
QListWidget::item:hover {{
    background: #1E2A44;
}}
QPushButton {{
    background: {BUTTON};
    color: {TEXT};
    border: 1px solid {LINE};
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
    font-size: 12px;
    min-height: 28px;
}}
QPushButton:hover {{
    border: 1px solid {CYAN};
    color: {TEXT_BRIGHT};
}}
QPushButton:pressed {{
    background: {BG};
}}
QPushButton#primary {{
    background: {CRIMSON};
    color: {TEXT_BRIGHT};
    border: 1px solid {CRIMSON};
}}
QPushButton#primary:hover {{
    background: #F06A54;
    border: 1px solid {AMBER};
}}
QPushButton#ghost {{
    background: transparent;
    border: 1px solid {CYAN};
    color: {CYAN};
}}
QPushButton#tweak, QPushButton#preset, QPushButton#scxBtn {{
    background: {BG};
    color: {TEXT};
    border: 1px solid {LINE};
    border-radius: 14px;
    padding: 6px 12px;
    font-weight: 600;
    font-size: 12px;
    min-height: 30px;
    min-width: 72px;
}}
QPushButton#tweak:checked, QPushButton#preset:checked, QPushButton#scxBtn:checked {{
    background: {CYAN};
    border: 1px solid {CYAN};
    color: #0A0E1A;
    font-weight: 700;
}}
QPushButton#scxBtn:checked {{
    background: {AMBER};
    border: 1px solid {AMBER};
    color: #0A0E1A;
    font-weight: 700;
}}
QLabel#section {{
    color: {CYAN};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
}}
QLabel#gameTitle {{
    color: {TEXT_BRIGHT};
    font-size: 24px;
    font-weight: 600;
}}
QLabel#muted, QLabel#status {{
    color: {MUTED};
}}
QLabel#previewCmd {{
    color: {AMBER};
    font-family: "IBM Plex Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
}}
QLabel#badge {{
    border-radius: 9px;
    padding: 2px 8px;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.8px;
}}
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {LINE};
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QHeaderView::section {{
    background: {BUTTON};
    color: {MUTED};
    border: none;
    padding: 6px 8px;
    font-size: 11px;
    letter-spacing: 0.8px;
}}
QTableWidget {{
    background: {BG};
    border: 1px solid {LINE};
    border-radius: 6px;
    gridline-color: {LINE};
    selection-background-color: {SELECT};
}}
QSplitter::handle {{
    background: {OBS};
    width: 8px;
}}
QCheckBox {{
    color: {TEXT};
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid {LINE};
    background: {BG};
}}
QCheckBox::indicator:checked {{
    background: {CYAN};
    border: 1px solid {CYAN};
    image: none;
}}
QCheckBox::indicator:checked {{
    background-color: {CYAN};
}}
QToolTip {{
    background: #3A3631;
    color: #D8D0B8;
    border: 1px solid {AMBER};
}}
"""
