"""
widgets.py
----------
Reusable building blocks used by every screen. All colours come from theme.py,
so each widget redraws itself when the user switches between light and dark.

OOP in the GUI: every class here inherits from a Qt class (QFrame, QWidget,
QPushButton, QLineEdit, QDialog, QStyledItemDelegate) and adds its own behaviour.
"""

from datetime import date, datetime

from PyQt6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractItemView, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPushButton, QSizePolicy, QStackedWidget,
    QStyle, QStyledItemDelegate, QTableWidget, QToolTip, QVBoxLayout, QWidget,
)

import icons
import theme


# =============================================================================
# Small helpers
# =============================================================================
def shadow(widget, blur=22):
    """Soft drop shadow that lifts a card off the page (re-coloured per theme)."""
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, 2)
    effect.setColor(QColor(10, 30, 60, theme.c("shadow")))
    widget.setGraphicsEffect(effect)
    theme.bind(effect, lambda: effect.setColor(QColor(10, 30, 60, theme.c("shadow"))))


def divider():
    line = QFrame()
    line.setObjectName("divider")
    return line


def label(text="", name=None, wrap=False, align=None):
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    if align is not None:
        lab.setAlignment(align)
    return lab


def time_ago(stamp, now=None):
    """'2026-12-11 09:05:00' -> '2 h ago'. Falls back to the text itself."""
    try:
        then = datetime.strptime(stamp[:19], "%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return str(stamp)
    seconds = ((now or datetime.now()) - then).total_seconds()
    if seconds < 0 or seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} h ago"
    if seconds < 172800:
        return "yesterday"
    if seconds < 7 * 86400:
        return f"{int(seconds // 86400)} days ago"
    return then.strftime("%d %b %Y")


# =============================================================================
# Buttons
# =============================================================================
class ThemedButton(QPushButton):
    """A button with an optional icon that keeps the right colour in both themes."""

    WHITE_ICON = {"primary", "success", "danger", "warn", "heroBtn"}

    def __init__(self, text, kind=None, icon_name=None):
        super().__init__(text)
        self._icon_name = icon_name
        if kind:
            self.setObjectName(kind)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)    # focus ring for keyboard users only
        self.setMinimumHeight(38)
        self.setIconSize(QSize(18, 18))
        theme.manager.changed.connect(self.refresh_icon)
        self.refresh_icon()

    def set_icon_name(self, name):
        self._icon_name = name
        self.refresh_icon()

    def refresh_icon(self, *_):
        if not self._icon_name:
            return
        kind = self.objectName()
        if kind in self.WHITE_ICON:
            normal = "#ffffff"
        elif kind == "ghostDanger":
            normal = theme.c("danger")
        elif kind in ("flat", "chip"):
            normal = theme.c("primary_text")
        else:
            normal = theme.c("text")
        icon = QIcon()
        icon.addPixmap(icons.pixmap(self._icon_name, normal, 18), QIcon.Mode.Normal)
        icon.addPixmap(icons.pixmap(self._icon_name, theme.c("faint"), 18), QIcon.Mode.Disabled)
        self.setIcon(icon)


def button(text, kind=None, handler=None, icon_name=None, tooltip=None):
    b = ThemedButton(text, kind, icon_name)
    if handler:
        b.clicked.connect(handler)
    if tooltip:
        b.setToolTip(tooltip)
        b.setAccessibleName(tooltip)
    return b


def icon_button(icon_name, tooltip, handler=None):
    """Square button that shows only an icon (theme switch, refresh ...)."""
    b = ThemedButton("", "iconBtn", icon_name)
    b.setFixedSize(40, 40)
    b.setToolTip(tooltip)
    b.setAccessibleName(tooltip)
    if handler:
        b.clicked.connect(handler)
    return b


# =============================================================================
# Cards and statistics
# =============================================================================
class Card(QFrame):
    """A rounded panel with a soft shadow."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        shadow(self)


class KpiCard(Card):
    """A big number with a title and an icon. Click it to open the matching list."""

    clicked = pyqtSignal()

    def __init__(self, title, accent_key, icon_name):
        super().__init__()
        self.accent_key = accent_key
        self.icon_name = icon_name
        self._clickable = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 14, 12, 14)
        layout.setSpacing(12)
        self.badge = QLabel()
        self.badge.setFixedSize(46, 46)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(1)
        self.title = label(title, "muted", wrap=True)
        self.value = QLabel("0")
        self.note = label("", "muted", wrap=True)
        self.setMinimumHeight(108)
        text.addWidget(self.title)
        text.addWidget(self.value)
        text.addWidget(self.note)
        layout.addLayout(text, 1)
        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        colour = theme.accent(self.accent_key)
        soft = QColor(colour)
        soft.setAlpha(34)
        self.badge.setStyleSheet(
            f"background: rgba({soft.red()},{soft.green()},{soft.blue()},{soft.alpha()}); "
            "border-radius: 23px;")
        self.badge.setPixmap(icons.pixmap(self.icon_name, colour, 24))
        self.value.setStyleSheet(f"font-size: 28px; font-weight: 800; color: {colour};")

    def set_value(self, value, note=""):
        self.value.setText(str(value))
        self.note.setText(note)

    def make_clickable(self, tooltip):
        self._clickable = True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(tooltip)

    def mouseReleaseEvent(self, event):
        if self._clickable and event.button() == Qt.MouseButton.LeftButton \
                and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class _Chart(QWidget):
    """Base for the painted charts: repaints itself when the theme changes."""

    def __init__(self):
        super().__init__()
        theme.manager.changed.connect(self.update)

    def fonts(self):
        base = QFont(self.font())
        base.setPixelSize(13)
        bold = QFont(base)
        bold.setBold(True)
        return base, bold


class DonutChart(_Chart):
    """Donut chart of permits per status with a clickable legend."""

    statusClicked = pyqtSignal(str)

    def __init__(self, statuses):
        super().__init__()
        self.statuses = tuple(statuses)
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self._data = {}
        self._legend = []          # [(status, QRectF)]
        self._hover = None

    def set_data(self, data):
        self._data = dict(data)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        base, bold = self.fonts()
        total = sum(self._data.values())
        side = max(110, min(self.height() - 16, 176, self.width() * 0.42))
        ring = 24
        box = QRectF(10, (self.height() - side) / 2, side, side)
        arc = box.adjusted(ring / 2, ring / 2, -ring / 2, -ring / 2)

        p.setPen(QPen(QColor(theme.c("track")), ring))
        p.drawEllipse(arc)
        start = 90 * 16
        if total:
            for status in self.statuses:
                count = self._data.get(status, 0)
                if not count:
                    continue
                span = -round(count / total * 360 * 16)
                width = ring + (4 if status == self._hover else 0)
                p.setPen(QPen(QColor(theme.chart(status)), width,
                              Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                p.drawArc(arc, start, span)
                start += span

        big = QFont(base); big.setPixelSize(30); big.setBold(True)
        p.setFont(big)
        p.setPen(QColor(theme.c("text")))
        p.drawText(box.adjusted(0, -8, 0, 0), Qt.AlignmentFlag.AlignCenter, str(total))
        small = QFont(base); small.setPixelSize(12)
        p.setFont(small)
        p.setPen(QColor(theme.c("muted")))
        p.drawText(box.adjusted(0, 34, 0, 0), Qt.AlignmentFlag.AlignHCenter
                   | Qt.AlignmentFlag.AlignTop, "permits")

        # legend (each row is clickable)
        x = box.right() + 26
        row_h = 30
        y = (self.height() - len(self.statuses) * row_h) / 2
        legend_w = max(150, self.width() - x - 8)
        self._legend = []
        for status in self.statuses:
            rect = QRectF(x - 6, y, legend_w, row_h)
            self._legend.append((status, rect))
            if status == self._hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.c("surface2")))
                p.drawRoundedRect(rect, 7, 7)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.chart(status)))
            p.drawRoundedRect(QRectF(x + 2, y + 9, 12, 12), 4, 4)
            p.setPen(QColor(theme.c("text")))
            p.setFont(base)
            p.drawText(QPointF(x + 22, y + 20), status)
            count = self._data.get(status, 0)
            p.setFont(bold)
            share = f"{count}  ({count / total:.0%})" if total else "0"
            p.drawText(QRectF(x, y, legend_w - 4, row_h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, share)
            y += row_h

    def _status_at(self, pos):
        return next((s for s, rect in self._legend if rect.contains(pos)), None)

    def mouseMoveEvent(self, event):
        hover = self._status_at(event.position())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover
                           else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event):
        self._hover = None
        self.update()

    def mouseReleaseEvent(self, event):
        status = self._status_at(event.position())
        if status:
            self.statusClicked.emit(status)


class BarChart(_Chart):
    """Horizontal bars: [(label, value, colour_key)]. Rows are clickable."""

    rowClicked = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(180)
        self.setMouseTracking(True)
        self._rows = []
        self._rects = []
        self._hover = -1

    def set_rows(self, rows):
        self._rows = list(rows)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._rects = []
        if not self._rows:
            return
        base, bold = self.fonts()
        top = max(v for _, v, _ in self._rows) or 1
        row_h = min(54, (self.height() - 8) / len(self._rows))
        label_w, value_w = 118, 40
        bar_x = label_w + 8
        bar_w = max(40, self.width() - bar_x - value_w - 6)
        y = 4
        for i, (text, value, key) in enumerate(self._rows):
            self._rects.append(QRectF(0, y, self.width(), row_h))
            if i == self._hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.c("surface2")))
                p.drawRoundedRect(QRectF(0, y, self.width(), row_h), 8, 8)
            p.setPen(QColor(theme.c("text")))
            p.setFont(base)
            p.drawText(QRectF(8, y, label_w, row_h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.c("track")))
            track = QRectF(bar_x, y + row_h / 2 - 9, bar_w, 18)
            p.drawRoundedRect(track, 9, 9)
            p.setBrush(QColor(theme.chart(key)))
            p.drawRoundedRect(QRectF(bar_x, track.y(), max(18, bar_w * value / top), 18), 9, 9)
            p.setFont(bold)
            p.setPen(QColor(theme.c("text")))
            p.drawText(QRectF(bar_x + bar_w + 8, y, value_w, row_h),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, str(value))
            y += row_h

    def _row_at(self, pos):
        return next((i for i, r in enumerate(self._rects) if r.contains(pos)), -1)

    def mouseMoveEvent(self, event):
        hover = self._row_at(event.position())
        if hover != self._hover:
            self._hover = hover
            self.setCursor(Qt.CursorShape.PointingHandCursor if hover >= 0
                           else Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event):
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, event):
        row = self._row_at(event.position())
        if row >= 0:
            self.rowClicked.emit(row)


class ColumnChart(_Chart):
    """Vertical columns: [(label, value)], newest on the right, with value labels."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self._rows = []
        self._rects = []

    def set_rows(self, rows):
        self._rows = list(rows)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._rects = []
        base, bold = self.fonts()
        if not self._rows:
            return
        top = max(v for _, v in self._rows)
        if top == 0:
            p.setFont(base)
            p.setPen(QColor(theme.c("muted")))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "No applications in this period yet")
            return
        n = len(self._rows)
        label_h, value_h = 22, 20
        plot = QRectF(8, value_h, self.width() - 16, self.height() - label_h - value_h - 4)
        slot = plot.width() / n
        bar_w = min(46, slot * 0.58)
        # light guide lines
        p.setPen(QPen(QColor(theme.c("border")), 1))
        for frac in (0.5, 1.0):
            y = plot.bottom() - plot.height() * frac
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
        for i, (text, value) in enumerate(self._rows):
            cx = plot.left() + slot * (i + 0.5)
            h = plot.height() * value / top * 0.96
            rect = QRectF(cx - bar_w / 2, plot.bottom() - h, bar_w, max(h, 3))
            self._rects.append((QRectF(cx - slot / 2, 0, slot, self.height()), text, value))
            last = i == n - 1
            colour = QColor(theme.chart("bars"))
            if not last:
                colour.setAlpha(150)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(colour)
            p.drawRoundedRect(rect, 6, 6)
            p.setFont(bold if last else base)
            p.setPen(QColor(theme.c("text")))
            p.drawText(QRectF(cx - slot / 2, rect.top() - value_h, slot, value_h),
                       Qt.AlignmentFlag.AlignCenter, str(value))
            p.setFont(base)
            p.setPen(QColor(theme.c("muted")))
            p.drawText(QRectF(cx - slot / 2, plot.bottom() + 4, slot, label_h),
                       Qt.AlignmentFlag.AlignCenter, text)

    def mouseMoveEvent(self, event):
        for rect, text, value in self._rects:
            if rect.contains(event.position()):
                QToolTip.showText(event.globalPosition().toPoint(),
                                  f"{text}: {value} application{'s' * (value != 1)}", self)
                return
        QToolTip.hideText()


class StrengthMeter(QWidget):
    """Four little bars that fill up as a password gets stronger."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(8)
        self._score = 0
        theme.manager.changed.connect(self.update)

    def set_score(self, score):
        self._score = score
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        colours = {1: theme.c("danger"), 2: theme.c("warning"), 3: theme.c("success"),
                   4: theme.c("success")}
        gap = 5
        w = (self.width() - 3 * gap) / 4
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(4):
            p.setBrush(QColor(colours[self._score] if i < self._score else theme.c("track")))
            p.drawRoundedRect(QRectF(i * (w + gap), 0, w, 6), 3, 3)


class Avatar(QWidget):
    """Round badge with a person's initials."""

    def __init__(self, text="?", size=38):
        super().__init__()
        self.text = text
        self.setFixedSize(size, size)

    def set_text(self, text):
        self.text = text
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.c("accent")))
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        font = QFont(self.font())
        font.setPixelSize(int(self.height() * 0.38))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#06261d"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)


class Emblem(QWidget):
    """The Permit Hub mark: a shield with a document and a tick (original artwork)."""

    def __init__(self, size=44, on_dark=True):
        super().__init__()
        self.setFixedSize(size, size)
        self.on_dark = on_dark

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = self.width()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 40) if self.on_dark else QColor(theme.c("primary_soft")))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.26, s * 0.26)
        pix = icons.pixmap("shield", "#ffffff" if self.on_dark else theme.c("primary"),
                           int(s * 0.62), 1.8)
        off = (s - s * 0.62) / 2
        p.drawPixmap(int(off), int(off), pix)


# =============================================================================
# Tables, pills and empty states
# =============================================================================
class PillDelegate(QStyledItemDelegate):
    """Paints the text of a table cell as a coloured pill (status, role, state)."""

    def paint(self, painter, option, index):
        text = index.data(Qt.ItemDataRole.DisplayRole)
        if text not in theme.PILLS["light"]:
            return super().paint(painter, option, index)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(theme.c("selection")))
        elif index.row() % 2:
            painter.fillRect(option.rect, QColor(theme.c("row_alt")))
        else:
            painter.fillRect(option.rect, QColor(theme.c("surface")))
        fg, bg = theme.pill(text)
        font = QFont(option.font)
        font.setBold(True)
        font.setPixelSize(12)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 26
        rect = QRectF(option.rect.x() + 8, option.rect.center().y() - 11, width, 22)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(bg))
        painter.drawRoundedRect(rect, 11, 11)
        painter.setPen(QColor(fg))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(130, 42)


def pill_style(key):
    fg, bg = theme.pill(key)
    return (f"background: {bg}; color: {fg}; border-radius: 11px; "
            f"padding: 4px 12px; font-weight: 700; font-size: 12px;")


def make_table(columns, stretch_column):
    table = QTableWidget(0, len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.setShowGrid(False)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(42)
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    header.setHighlightSections(False)
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    header.setStretchLastSection(False)
    return table


def enable_header_sorting(table, columns, on_change, default_col=0):
    """Click a column header to sort by it; click again to reverse.

    The table itself is not sorted by Qt. The page reads table.sort_col and
    table.sort_asc and orders its own data in refresh(), so selection and the
    custom pill delegate keep working. An arrow in the header shows the order.
    """
    table.sort_col, table.sort_asc = default_col, True
    header = table.horizontalHeader()
    header.setSectionsClickable(True)

    def show_arrows():
        arrow = " ▲" if table.sort_asc else " ▼"
        table.setHorizontalHeaderLabels(
            [name + (arrow if i == table.sort_col else "")
             for i, name in enumerate(columns)])

    def clicked(col):
        if table.sort_col == col:
            table.sort_asc = not table.sort_asc
        else:
            table.sort_col, table.sort_asc = col, True
        show_arrows()
        on_change()

    header.sectionClicked.connect(clicked)
    show_arrows()


class EmptyState(QFrame):
    """Friendly 'nothing here' panel: icon, headline, one sentence, one next step."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self._icon_name = "inbox"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(30, 30, 30, 30)
        outer.addStretch(1)
        self.badge = QLabel()
        self.badge.setFixedSize(76, 76)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addSpacing(10)
        self.title = label("", "h2", align=Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(self.title)
        self.message = label("", "muted", wrap=True, align=Qt.AlignmentFlag.AlignCenter)
        self.message.setMaximumWidth(420)
        self.message.setMinimumWidth(300)
        self.message.setMinimumHeight(48)
        outer.addWidget(self.message, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addSpacing(8)
        self.action = button("", "primary")
        self.action.hide()
        outer.addWidget(self.action, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(2)
        self._handler = None
        self.action.clicked.connect(lambda: self._handler and self._handler())
        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        self.badge.setStyleSheet(f"background: {theme.c('primary_soft')}; border-radius: 38px;")
        self.badge.setPixmap(icons.pixmap(self._icon_name, theme.c("primary_text"), 34))

    def set_content(self, icon_name, title, message, action_text=None, action=None,
                    action_icon=None):
        self._icon_name = icon_name
        self.title.setText(title)
        self.message.setText(message)
        self._handler = action
        self.action.setVisible(bool(action_text and action))
        if action_text:
            self.action.setText(action_text)
            self.action.set_icon_name(action_icon) if action_icon else None
        self.apply_theme()


class TableStack(QStackedWidget):
    """A table that swaps itself for an EmptyState when there is nothing to show."""

    def __init__(self, table):
        super().__init__()
        self.table = table
        self.empty = EmptyState()
        self.addWidget(table)
        self.addWidget(self.empty)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def show_rows(self):
        self.setCurrentWidget(self.table)

    def show_empty(self, *args, **kwargs):
        self.empty.set_content(*args, **kwargs)
        self.setCurrentWidget(self.empty)


# =============================================================================
# Messages: toast, confirmation
# =============================================================================
class Toast(QFrame):
    """A short message in the top-right corner (success, error or information)."""

    LEVELS = {"success": ("check-circle", "success_soft", "success"),
              "error": ("alert-circle", "danger_soft", "danger"),
              "info": ("info", "info_soft", "primary")}

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self._level = "success"
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 11, 8, 11)
        row.setSpacing(10)
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setMaximumWidth(420)
        self.close_btn = QPushButton()
        self.close_btn.setFlat(True)
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.close_btn.setToolTip("Dismiss")
        self.close_btn.setAccessibleName("Dismiss message")
        self.close_btn.clicked.connect(self.hide)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.text, 1)
        row.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignTop)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        shadow(self, 26)
        self.hide()
        theme.manager.changed.connect(self.apply_theme)

    def apply_theme(self, *_):
        icon_name, bg, edge = self.LEVELS[self._level]
        self.setStyleSheet(
            f"QFrame#toast {{ background: {theme.c(bg)}; border: 1px solid {theme.c(edge)}; "
            f"border-radius: 12px; }} QFrame#toast QLabel {{ background: transparent; "
            f"color: {theme.c('text')}; font-weight: 600; }} "
            f"QFrame#toast QPushButton {{ border: none; background: transparent; }}")
        self.icon.setPixmap(icons.pixmap(icon_name, theme.c(edge), 22))
        self.close_btn.setIcon(QIcon(icons.pixmap("x", theme.c("muted"), 14)))

    def show_message(self, text, level="success", msec=5000):
        self._level = level if level in self.LEVELS else "info"
        self.apply_theme()
        self.text.setText(text)
        self.adjustSize()
        self.place()
        self.raise_()
        self.show()
        self._timer.start(msec)

    def place(self):
        parent = self.parentWidget()
        if parent is not None:
            self.adjustSize()
            self.move(parent.width() - self.width() - 28, 22)


class ConfirmDialog(QDialog):
    """'Are you sure?' box for anything that cannot be undone. The safe choice
    (Cancel) is the default, so pressing Enter by accident does not delete."""

    def __init__(self, parent, title, message, detail="", confirm_text="Delete",
                 icon_name="trash", danger=True, show_cancel=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 22)
        layout.setSpacing(18)
        badge = QLabel()
        badge.setFixedSize(52, 52)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tone = "danger" if danger else "primary"
        badge.setStyleSheet(f"background: {theme.c(tone + '_soft' if danger else 'primary_soft')};"
                            " border-radius: 26px;")
        badge.setPixmap(icons.pixmap(icon_name, theme.c(tone), 26))
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(8)
        col.addWidget(label(title, "h2"))
        col.addWidget(label(message, wrap=True))
        if detail:
            box = label(detail, "info", wrap=True)
            box.setTextFormat(Qt.TextFormat.RichText)
            col.addWidget(box)
        col.addSpacing(8)
        row = QHBoxLayout()
        row.addStretch()
        cancel = button("Cancel", handler=self.reject)
        confirm = button(confirm_text, "danger" if danger else "primary", self.accept)
        if show_cancel:
            row.addWidget(cancel)
        row.addWidget(confirm)
        col.addLayout(row)
        layout.addLayout(col, 1)
        (cancel if show_cancel else confirm).setDefault(True)   # safe choice is the default
        (cancel if show_cancel else confirm).setFocus()

    @staticmethod
    def ask(parent, title, message, detail="", confirm_text="Delete",
            icon_name="trash", danger=True, show_cancel=True):
        dialog = ConfirmDialog(parent, title, message, detail, confirm_text,
                               icon_name, danger, show_cancel)
        return dialog.exec() == QDialog.DialogCode.Accepted


# =============================================================================
# Inputs
# =============================================================================
class PasswordField(QLineEdit):
    """Password box with a show / hide eye and a Caps Lock warning signal."""

    capsLockChanged = pyqtSignal(bool)

    def __init__(self, placeholder="Password", leading_icon=True):
        super().__init__()
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(placeholder)
        self._leading = None
        if leading_icon:
            self._leading = self.addAction(icons.icon("lock", "#888888", 18),
                                           QLineEdit.ActionPosition.LeadingPosition)
        self._eye = self.addAction(icons.icon("eye", "#888888", 18),
                                   QLineEdit.ActionPosition.TrailingPosition)
        self._eye.setToolTip("Show password")
        self._eye.triggered.connect(self.toggle_visible)
        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        if self._leading:
            self._leading.setIcon(icons.icon("lock", theme.c("faint"), 18))
        shown = self.echoMode() == QLineEdit.EchoMode.Normal
        self._eye.setIcon(icons.icon("eye-off" if shown else "eye", theme.c("muted"), 18))

    def toggle_visible(self):
        shown = self.echoMode() == QLineEdit.EchoMode.Password
        self.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)
        self._eye.setToolTip("Hide password" if shown else "Show password")
        self.apply_theme()

    def hide_password(self):
        self.setEchoMode(QLineEdit.EchoMode.Password)
        self._eye.setToolTip("Show password")
        self.apply_theme()

    def keyPressEvent(self, event):
        super().keyPressEvent(event)
        text = event.text()
        if text and text.isalpha():
            shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.capsLockChanged.emit((text.isupper() and not shift)
                                      or (text.islower() and shift))

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.capsLockChanged.emit(False)


def icon_line_edit(placeholder, icon_name):
    """A QLineEdit with a small icon at its left edge (username, search ...)."""
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    edit.setAccessibleName(placeholder)
    action = edit.addAction(icons.icon(icon_name, "#888888", 18),
                            QLineEdit.ActionPosition.LeadingPosition)

    def recolour():
        action.setIcon(icons.icon(icon_name, theme.c("faint"), 18))
    theme.bind(edit, recolour)
    recolour()
    return edit


def set_invalid(edit, invalid):
    """Red outline on a field that needs attention."""
    edit.setProperty("invalid", "true" if invalid else "false")
    edit.style().unpolish(edit)
    edit.style().polish(edit)


class Banner(QFrame):
    """An inline message with an icon: error, success, info or warning."""

    LEVELS = {"error": ("alert-circle", "danger_soft", "danger"),
              "success": ("check-circle", "success_soft", "success"),
              "info": ("info", "info_soft", "primary"),
              "warning": ("alert", "warning_soft", "warning")}

    def __init__(self):
        super().__init__()
        self.setObjectName("banner")
        self._level = "info"
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addWidget(self.text, 1)
        self.setAccessibleName("Message")
        theme.manager.changed.connect(self.apply_theme)
        self.hide()

    def apply_theme(self, *_):
        icon_name, bg, edge = self.LEVELS[self._level]
        self.setStyleSheet(
            f"QFrame#banner {{ background: {theme.c(bg)}; border: 1px solid {theme.c(edge)};"
            f" border-radius: 10px; }} QFrame#banner QLabel {{ background: transparent;"
            f" color: {theme.c('text')}; border: none; padding: 0; }}")
        self.icon.setPixmap(icons.pixmap(icon_name, theme.c(edge), 20))

    def show_message(self, text, level="error"):
        self._level = level if level in self.LEVELS else "info"
        self.text.setText(text)
        self.apply_theme()
        self.setAccessibleDescription(text)
        self.show()

    def clear(self):
        self.hide()
