"""
theme.py
--------
Light and dark mode for the whole program.

  * LIGHT and DARK are dictionaries of named colours ("tokens"). Nothing else in
    the program writes a colour code: widgets ask `c("surface")`, so switching
    theme re-colours everything.
  * `build_stylesheet()` turns the tokens into one Qt style sheet.
  * `manager` remembers the choice (QSettings), applies it to the application and
    tells widgets that paint themselves (charts, pills) to redraw.
"""

import os
import tempfile
from string import Template

from PyQt6.QtCore import QObject, QSettings, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPalette
from PyQt6.QtWidgets import QApplication

import icons

LIGHT = {
    "bg": "#f3f6fb", "surface": "#ffffff", "surface2": "#f1f4f9", "border": "#e1e7f0",
    "border_strong": "#cdd6e3", "text": "#14202f", "muted": "#59697f", "faint": "#8696ab",
    "primary": "#1d5fbf", "primary_hover": "#174f9f", "primary_soft": "#e4eefc",
    "primary_text": "#1d5fbf", "on_primary": "#ffffff",
    "success": "#13795b", "success_hover": "#0f6249", "success_soft": "#dcf5ea",
    "warning": "#a85a07", "warning_hover": "#8a4905", "warning_soft": "#fdf0d5",
    "danger": "#b42318", "danger_hover": "#951c13", "danger_soft": "#fde8e6",
    "info_soft": "#e8f1fd", "info_text": "#1b4a8a",
    "selection": "#e3eefd", "row_alt": "#f8fafd", "input_bg": "#ffffff",
    "sidebar": "#0f2742", "sidebar_text": "#c3d0e2", "sidebar_muted": "#7f95b3",
    "sidebar_hover": "#1a3a60", "sidebar_active": "#244b7c", "sidebar_line": "#1f3a5d",
    "hero_a": "#103a6b", "hero_b": "#0e6b6f", "accent": "#16a37f",
    "scroll": "#c3cddb", "shadow": 40, "track": "#eaeff6",
    "toast_text": "#0f2742",
}

DARK = {
    "bg": "#0c131f", "surface": "#141d2c", "surface2": "#1a2638", "border": "#243247",
    "border_strong": "#33455f", "text": "#e5ebf4", "muted": "#9aa9bf", "faint": "#6f7f96",
    "primary": "#3b7de8", "primary_hover": "#2f6bd0", "primary_soft": "#1b2f52",
    "primary_text": "#8ab8ff", "on_primary": "#ffffff",
    "success": "#1f9d73", "success_hover": "#188260", "success_soft": "#10342a",
    "warning": "#c97a12", "warning_hover": "#a9650d", "warning_soft": "#3a2c10",
    "danger": "#d64545", "danger_hover": "#b73636", "danger_soft": "#3e1a1c",
    "info_soft": "#16273f", "info_text": "#9cc2f5",
    "selection": "#1f3558", "row_alt": "#171f30", "input_bg": "#101827",
    "sidebar": "#09101b", "sidebar_text": "#b4c2d6", "sidebar_muted": "#6c819f",
    "sidebar_hover": "#141f31", "sidebar_active": "#1d3557", "sidebar_line": "#18253a",
    "hero_a": "#14335c", "hero_b": "#0d5558", "accent": "#2ec29a",
    "scroll": "#33455f", "shadow": 110, "track": "#1f2b3f",
    "toast_text": "#e5ebf4",
}

THEMES = {"light": LIGHT, "dark": DARK}

# (text colour, background colour) for every coloured label ("pill").
PILLS = {
    "light": {
        "Submitted": ("#475569", "#e4e9f0"), "Under Review": ("#a85a07", "#fdf0d5"),
        "Approved": ("#13795b", "#dcf5ea"), "Rejected": ("#b42318", "#fde8e6"),
        "Expired": ("#5b6472", "#e7e9ee"),
        "Active": ("#13795b", "#dcf5ea"), "Inactive": ("#5b6472", "#e7e9ee"),
        "Locked": ("#b42318", "#fde8e6"),
        "Administrator": ("#5b34c4", "#ece6fd"), "Permit Clerk": ("#1d5fbf", "#e4eefc"),
        "Auditor": ("#a85a07", "#fdf0d5"),
    },
    "dark": {
        "Submitted": ("#b9c5d8", "#2a364b"), "Under Review": ("#f3b95f", "#3a2c10"),
        "Approved": ("#5dd6a5", "#10342a"), "Rejected": ("#ff8f8f", "#3e1a1c"),
        "Expired": ("#9ba7b8", "#272f3c"),
        "Active": ("#5dd6a5", "#10342a"), "Inactive": ("#9ba7b8", "#272f3c"),
        "Locked": ("#ff8f8f", "#3e1a1c"),
        "Administrator": ("#b9a3ff", "#2b2250"), "Permit Clerk": ("#8ab8ff", "#1b2f52"),
        "Auditor": ("#f3b95f", "#3a2c10"),
    },
}
# Chart colours (same hue family in both themes, brighter on dark).
CHART = {
    "light": {"Submitted": "#64748b", "Under Review": "#d97706", "Approved": "#15935f",
              "Rejected": "#dc3a3a", "Expired": "#94a3b8",
              "general": "#7c4ddb", "business": "#2563eb", "building": "#e08a0b",
              "bars": "#2563eb"},
    "dark": {"Submitted": "#8b9ab0", "Under Review": "#f0a43a", "Approved": "#34c58a",
             "Rejected": "#f06a6a", "Expired": "#6b7789",
             "general": "#a98bff", "business": "#5b9bff", "building": "#f5b04a",
             "bars": "#5b9bff"},
}
# Accent colours of the five dashboard cards.
ACCENTS = {
    "light": {"blue": "#1d5fbf", "violet": "#6d3fd0", "amber": "#b86a06",
              "red": "#c0332a", "green": "#13795b"},
    "dark": {"blue": "#6ea6ff", "violet": "#b39bff", "amber": "#f0a43a",
             "red": "#ff7b7b", "green": "#3fd1a0"},
}

_state = {"name": "light"}
_png_dir = None


def name():
    return _state["name"]


def is_dark():
    return _state["name"] == "dark"


def c(token):
    """Colour code for a token in the current theme."""
    return THEMES[_state["name"]][token]


def pill(key):
    """(text, background) for a status / role / account-state label."""
    return PILLS[_state["name"]].get(key, PILLS[_state["name"]]["Submitted"])


def chart(key):
    return CHART[_state["name"]][key]


def accent(key):
    return ACCENTS[_state["name"]][key]


# =============================================================================
STYLE = Template("""
* { font-family: "Inter", "Segoe UI", "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px; color: $text; }
QMainWindow, QDialog, QWidget#page, QWidget#authPage { background: $bg; }
QStatusBar { background: $surface; color: $muted; border-top: 1px solid $border; }
QStatusBar::item { border: none; }
QToolTip { background: $sidebar; color: #ffffff; border: none; padding: 7px 10px; }

/* ---- sidebar ---- */
QFrame#sidebar { background: $sidebar; }
QLabel#brand { color: #ffffff; font-size: 18px; font-weight: 800; letter-spacing: 0.3px; }
QLabel#brandSub { color: $sidebar_muted; font-size: 11px; }
QLabel#navCaption { color: $sidebar_muted; font-size: 10px; font-weight: 700; letter-spacing: 1.4px; }
QFrame#sideLine { background: $sidebar_line; max-height: 1px; min-height: 1px; }
QPushButton#nav { background: transparent; color: $sidebar_text; text-align: left;
    padding: 11px 14px; border: none; border-radius: 9px; margin: 1px 12px;
    font-size: 13px; font-weight: 600; }
QPushButton#nav:hover { background: $sidebar_hover; color: #ffffff; }
QPushButton#nav:focus { border: 2px solid $accent; padding: 9px 12px; }
QPushButton#nav:checked { background: $sidebar_active; color: #ffffff; font-weight: 700; }
QLabel#chipOnline { background: rgba(46,194,154,16%); color: #7ae6c3; border-radius: 9px;
    padding: 7px 10px; font-weight: 600; font-size: 12px; }
QLabel#chipOffline { background: rgba(245,176,74,18%); color: #f7c97c; border-radius: 9px;
    padding: 7px 10px; font-weight: 600; font-size: 12px; }
QFrame#userCard { background: $sidebar_hover; border-radius: 12px; }
QLabel#userName { color: #ffffff; font-weight: 700; font-size: 13px; }
QLabel#userRole { color: $sidebar_muted; font-size: 11px; }
QPushButton#sideIcon { background: transparent; border: none; border-radius: 8px; padding: 4px 8px;
    color: $sidebar_text; font-weight: 600; font-size: 12px; text-align: left; }
QPushButton#sideIcon:hover { background: $sidebar_active; }
QPushButton#sideIcon:focus { border: 2px solid $accent; }

/* ---- text ---- */
QLabel#pageTitle { font-size: 24px; font-weight: 800; color: $text; }
QLabel#pageSub { color: $muted; font-size: 13px; }
QLabel#cardTitle { font-size: 15px; font-weight: 700; color: $text; }
QLabel#muted { color: $muted; }
QLabel#faint { color: $faint; }
QLabel#fieldName { color: $muted; font-size: 12px; }
QLabel#fieldValue { color: $text; font-weight: 600; }
QLabel#h1 { font-size: 26px; font-weight: 800; color: $text; }
QLabel#h2 { font-size: 19px; font-weight: 750; color: $text; }
QLabel#link { color: $primary_text; font-weight: 600; }
QLabel#error { color: $danger; background: $danger_soft; border-radius: 9px; padding: 10px 12px;
    border: 1px solid $danger; }
QLabel#success { color: $success; background: $success_soft; border-radius: 9px; padding: 10px 12px; }
QLabel#info { color: $info_text; background: $info_soft; border-radius: 10px; padding: 11px 13px; }
QLabel#warnNote { color: $warning; background: $warning_soft; border-radius: 10px; padding: 11px 13px; }
QLabel#hint { color: $faint; font-size: 12px; }
QLabel#ruleOk { color: $success; font-size: 12px; }
QLabel#ruleTodo { color: $muted; font-size: 12px; }

/* ---- surfaces ---- */
QFrame#card { background: $surface; border: 1px solid $border; border-radius: 14px; }
QFrame#divider { background: $border; max-height: 1px; min-height: 1px; border: none; }
QFrame#hero { border-radius: 16px; border: none;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $hero_a, stop:1 $hero_b); }
QLabel#heroTitle { color: #ffffff; font-size: 24px; font-weight: 800; background: transparent; }
QLabel#heroText { color: rgba(255,255,255,86%); font-size: 13px; background: transparent; }
QLabel#heroChip { color: #ffffff; background: rgba(255,255,255,16%); border-radius: 10px;
    padding: 3px 10px; font-size: 11px; font-weight: 700; }
QFrame#authBrand { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 $hero_a, stop:1 $hero_b); }
QLabel#authBrandTitle { color: #ffffff; font-size: 30px; font-weight: 800; background: transparent; }
QLabel#authBrandText { color: rgba(255,255,255,88%); font-size: 14px; background: transparent; }
QLabel#authPoint { color: #ffffff; font-size: 13px; font-weight: 600; background: transparent; }
QFrame#row { background: transparent; border-radius: 10px; }
QFrame#row:hover { background: $surface2; }
QFrame#alertRow { background: $surface2; border-radius: 10px; border: none; }
QFrame#alertRow:hover { background: $selection; }
QFrame#segment { background: $track; border-radius: 3px; max-height: 6px; min-height: 6px; }

/* ---- inputs ---- */
QLineEdit, QComboBox { background: $input_bg; border: 1px solid $border_strong;
    border-radius: 9px; padding: 9px 11px; min-height: 20px; selection-background-color: $primary;
    selection-color: #ffffff; color: $text; }
QLineEdit:hover, QComboBox:hover { border-color: $faint; }
QLineEdit:focus, QComboBox:focus { border: 2px solid $primary; padding: 8px 10px; }
QLineEdit:disabled, QComboBox:disabled { background: $surface2; color: $faint; }
QLineEdit[invalid="true"] { border: 2px solid $danger; padding: 8px 10px; }
QComboBox::drop-down { border: none; width: 30px; }
QComboBox::down-arrow { image: url($chevron); width: 14px; height: 14px; }
QComboBox QAbstractItemView { background: $surface; color: $text; border: 1px solid $border_strong;
    selection-background-color: $selection; selection-color: $text; outline: 0; padding: 4px; }
QCheckBox { spacing: 8px; color: $text; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1.5px solid $border_strong;
    border-radius: 5px; background: $input_bg; }
QCheckBox::indicator:hover { border-color: $primary; }
QCheckBox::indicator:checked { background: $primary; border-color: $primary; image: url($tick); }
QCheckBox:focus { color: $text; }

/* ---- buttons ---- */
QPushButton { background: $surface; border: 1px solid $border_strong; border-radius: 9px;
    padding: 9px 15px; font-weight: 600; color: $text; }
QPushButton:hover { background: $surface2; border-color: $faint; }
QPushButton:focus { border: 2px solid $primary; padding: 8px 14px; }
QPushButton:disabled { color: $faint; background: $surface2; border: 1px solid $border; }
QPushButton#primary { background: $primary; color: $on_primary; border: 1px solid $primary; }
QPushButton#primary:hover { background: $primary_hover; border-color: $primary_hover; }
QPushButton#success { background: $success; color: #ffffff; border: 1px solid $success; }
QPushButton#success:hover { background: $success_hover; border-color: $success_hover; }
QPushButton#danger { background: $danger; color: #ffffff; border: 1px solid $danger; }
QPushButton#danger:hover { background: $danger_hover; border-color: $danger_hover; }
QPushButton#warn { background: $warning; color: #ffffff; border: 1px solid $warning; }
QPushButton#warn:hover { background: $warning_hover; border-color: $warning_hover; }
QPushButton#primary:disabled, QPushButton#success:disabled,
QPushButton#danger:disabled, QPushButton#warn:disabled {
    background: $surface2; color: $faint; border: 1px solid $border; }
QPushButton#ghostDanger { background: $surface; color: $danger; border: 1px solid $danger; }
QPushButton#ghostDanger:hover { background: $danger_soft; }
QPushButton#ghostDanger:disabled { color: $faint; border: 1px solid $border; background: $surface2; }
QPushButton#flat { background: transparent; border: 1px solid transparent; color: $primary_text;
    padding: 6px 10px; }
QPushButton#flat:hover { background: $primary_soft; }
QPushButton#chip { background: $surface; border: 1px solid $border_strong; border-radius: 15px;
    padding: 6px 13px; font-weight: 600; color: $muted; }
QPushButton#chip:hover { background: $surface2; }
QPushButton#chip:checked { background: $primary_soft; color: $primary_text; border-color: $primary; }
QPushButton#heroBtn { background: rgba(255,255,255,14%); color: #ffffff;
    border: 1px solid rgba(255,255,255,28%); }
QPushButton#heroBtn:hover { background: rgba(255,255,255,26%); }
QPushButton#heroBtn:disabled { color: rgba(255,255,255,40%); background: rgba(255,255,255,6%);
    border: 1px solid rgba(255,255,255,12%); }
QPushButton#heroBtn:focus { border: 2px solid #ffffff; padding: 8px 14px; }
QPushButton#iconBtn { background: $surface; border: 1px solid $border_strong; border-radius: 9px;
    padding: 8px; }
QPushButton#iconBtn:hover { background: $surface2; }

/* ---- tables ---- */
QTableWidget { background: $surface; border: 1px solid $border; border-radius: 12px;
    alternate-background-color: $row_alt; gridline-color: transparent;
    selection-background-color: $selection; selection-color: $text; outline: 0; }
QTableWidget::item { padding: 6px 9px; border: none; }
QHeaderView { background: transparent; }
QHeaderView::section { background: $surface2; color: $muted; border: none;
    padding: 11px 9px; font-weight: 700; font-size: 11px; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical { background: $scroll; border-radius: 5px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
QScrollBar::handle:horizontal { background: $scroll; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }

/* ---- menus ---- */
QMenu { background: $surface; border: 1px solid $border_strong; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 16px 8px 10px; border-radius: 7px; color: $text; }
QMenu::item:selected { background: $selection; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
QMessageBox { background: $surface; }
""")


def _png(name_, colour, filename, size=14, width=2.6):
    global _png_dir
    if _png_dir is None:
        _png_dir = tempfile.mkdtemp(prefix="permithub_")
    path = os.path.join(_png_dir, filename)
    icons.save_png(name_, colour, path, size, width)
    return path.replace("\\", "/")


def build_stylesheet():
    tokens = dict(THEMES[_state["name"]])
    tokens["chevron"] = _png("chevron-down", tokens["muted"], f"chevron_{_state['name']}.png")
    tokens["tick"] = _png("check", "#ffffff", "tick.png", 14, 3)
    return STYLE.substitute(tokens)


def build_palette():
    """Palette so that parts Qt draws itself (menus, scrollbars, dialogs) match."""
    p = QPalette()
    roles = {
        QPalette.ColorRole.Window: c("bg"), QPalette.ColorRole.WindowText: c("text"),
        QPalette.ColorRole.Base: c("input_bg"), QPalette.ColorRole.AlternateBase: c("row_alt"),
        QPalette.ColorRole.Text: c("text"), QPalette.ColorRole.Button: c("surface"),
        QPalette.ColorRole.ButtonText: c("text"), QPalette.ColorRole.ToolTipBase: c("sidebar"),
        QPalette.ColorRole.ToolTipText: "#ffffff", QPalette.ColorRole.Highlight: c("primary"),
        QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.PlaceholderText: c("faint"),
    }
    for role, colour in roles.items():
        p.setColor(role, QColor(colour))
    return p


class ThemeManager(QObject):
    """Remembers the chosen theme and applies it to the whole application."""

    changed = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._settings = None

    def _store(self):
        if self._settings is None:
            self._settings = QSettings("PermitHub", "PermitHub")
        return self._settings

    def initial_name(self):
        """Saved choice, otherwise the operating system's light / dark setting."""
        try:
            saved = self._store().value("theme", "")
        except Exception:
            saved = ""
        if saved in THEMES:
            return saved
        try:
            scheme = QApplication.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
        except Exception:
            pass
        return "light"

    def apply(self, name_=None, save=False):
        name_ = name_ if name_ in THEMES else self.initial_name()
        _state["name"] = name_
        app = QApplication.instance()
        if app is not None:
            app.setPalette(build_palette())
            app.setStyleSheet(build_stylesheet())
        if save:
            try:
                self._store().setValue("theme", name_)
            except Exception:
                pass
        self.changed.emit(name_)

    def toggle(self):
        self.apply("light" if _state["name"] == "dark" else "dark", save=True)


manager = ThemeManager()


def bind(owner, callback):
    """Call `callback()` whenever the theme changes, for as long as the Qt object
    `owner` is alive. (A plain closure would outlive the widget it colours and
    crash after the window was closed, e.g. after signing out.)"""
    def call(*_):
        try:
            callback()
        except RuntimeError:               # the widget is already gone
            pass

    manager.changed.connect(call)

    def forget(*_):
        try:
            manager.changed.disconnect(call)
        except (TypeError, RuntimeError):
            pass
    owner.destroyed.connect(forget)
