"""
gui.py
------
The pages of the Permit Hub (PyQt6): Dashboard, Permits, Applicants, Activity.
The window that holds them is in mainwindow.py; the Users page is in users_page.py;
the sign-in screens are in login.py; reusable widgets are in widgets.py.

Only PyQt6 is used (the charts are drawn with QPainter), as the brief requires.

OOP in the GUI
  * every page inherits from BasePage (which inherits from QWidget)
  * every page asks the Session what the signed-in role may do (`self.can(...)`)
    and shows only the buttons that role is allowed to use
  * polymorphism: each permit class supplies its own label, fee and
    document list, which the dialogs display without any if-statements
"""

import csv
from datetime import date
from html import escape

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
    QGridLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit,
    QPushButton, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import icons
import theme
from auth import PermissionDeniedError
from models import DISTRICTS, PERMIT_CLASSES, STATUSES, Applicant
from widgets import (Banner, Card, ColumnChart, ConfirmDialog, DonutChart, BarChart,
                     KpiCard, PillDelegate, TableStack, button, divider,
                     enable_header_sorting, icon_line_edit, label, make_table,
                     pill_style, time_ago)

PENDING = "__pending__"          # status-filter value meaning "Submitted + Under Review"
PENDING_STATUSES = ("Submitted", "Under Review")


def clear_layout(layout):
    """Remove (and delete) every widget in a layout. The widget is detached at once
    (not only scheduled for deletion), so it can never be painted over the new ones."""
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        elif item.layout():
            clear_layout(item.layout())


# =============================================================================
class BasePage(QWidget):
    """Behaviour shared by all pages (inheritance)."""

    data_changed = pyqtSignal()          # a page tells the window to refresh
    TITLE = ""
    SUBTITLE = ""

    def __init__(self, registry, notify, session):
        super().__init__()
        self.setObjectName("page")
        self.registry = registry
        self.notify = notify             # notify(text, ok=True) -> toast
        self.session = session
        theme.manager.changed.connect(self.apply_theme)

    def can(self, permission):
        return self.session.can(permission)

    def guard(self, permission):
        """Defence in depth: even if a button is reachable, a forbidden action stops here."""
        try:
            self.session.require(permission)
        except PermissionDeniedError as error:
            self.notify(str(error), False)
            return False
        return True

    def error(self, message):
        """A refused action: explain it in a dialog the user has to acknowledge."""
        ConfirmDialog.ask(self.window(), "Cannot complete action", message,
                          confirm_text="OK", icon_name="alert-circle", danger=True,
                          show_cancel=False)

    def refresh(self):                   # overridden by each page
        pass

    def apply_theme(self, *_):           # overridden where colours are set in code
        pass

    @staticmethod
    def fill_row(table, row, values):
        for col, value in enumerate(values):
            table.setItem(row, col, QTableWidgetItem(str(value)))

    @staticmethod
    def bold(item):
        font = item.font()
        font.setBold(True)
        return font


# =============================================================================
# Dashboard
# =============================================================================
class AlertRow(QFrame):
    """One notification: coloured icon, headline, explanation. Click to open the list."""

    clicked = pyqtSignal()
    TONES = {"danger": ("alert-circle", "danger"), "warning": ("alert", "warning"),
             "info": ("info", "primary"), "ok": ("check-circle", "success")}

    def __init__(self, level, title, detail, clickable=True):
        super().__init__()
        self.setObjectName("alertRow")
        self.setMinimumHeight(62)
        self._clickable = clickable
        self.level = level
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(12)
        self.badge = QLabel()
        self.badge.setFixedSize(34, 34)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.badge)
        text = QVBoxLayout()
        text.setSpacing(1)
        head = QLabel(title)
        head.setStyleSheet("font-weight: 700; background: transparent;")
        sub = label(detail, "muted", wrap=True)
        sub.setStyleSheet("background: transparent;")
        text.addWidget(head)
        text.addWidget(sub)
        row.addLayout(text, 1)
        self.arrow = QLabel()
        self.arrow.setStyleSheet("background: transparent;")
        if clickable:
            row.addWidget(self.arrow)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        icon_name, tone = self.TONES[self.level]
        colour = QColor(theme.c(tone))
        self.badge.setStyleSheet(
            f"background: rgba({colour.red()},{colour.green()},{colour.blue()},38); "
            "border-radius: 17px;")
        self.badge.setPixmap(icons.pixmap(icon_name, colour.name(), 20))
        self.arrow.setPixmap(icons.pixmap("arrow-right", theme.c("faint"), 16))

    def mouseReleaseEvent(self, event):
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class ActivityRow(QFrame):
    """One line of the 'recent activity' list."""

    def __init__(self, stamp, permit_id, text, office, who):
        super().__init__()
        self.setObjectName("row")
        self.setMinimumHeight(52)
        self.kind = ("approved" if "Approved" in text and "->" in text else
                     "rejected" if "Rejected" in text else
                     "review" if "Under Review" in text else
                     "renewed" if "Renewed" in text else "new")
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 7, 8, 7)
        row.setSpacing(12)
        self.dot = QLabel()
        self.dot.setFixedSize(30, 30)
        self.dot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.dot)
        col = QVBoxLayout()
        col.setSpacing(0)
        head = QLabel(f"<b>{escape(permit_id)}</b> &nbsp;{escape(text)}")
        head.setStyleSheet("background: transparent;")
        who_text = f" • by {who}" if who and who != "-" else ""
        meta = label(f"{time_ago(stamp)} • {office}{who_text}", "muted")
        meta.setStyleSheet("background: transparent; font-size: 12px;")
        meta.setToolTip(stamp)
        col.addWidget(head)
        col.addWidget(meta)
        row.addLayout(col, 1)
        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()

    def apply_theme(self, *_):
        icon_name, tone = {"approved": ("check-circle", "success"),
                           "rejected": ("x", "danger"),
                           "review": ("search", "warning"),
                           "renewed": ("refresh", "primary"),
                           "new": ("file-plus", "primary")}[self.kind]
        colour = QColor(theme.c(tone))
        self.dot.setStyleSheet(
            f"background: rgba({colour.red()},{colour.green()},{colour.blue()},34); "
            "border-radius: 15px;")
        self.dot.setPixmap(icons.pixmap(icon_name, colour.name(), 17))


class DashboardPage(BasePage):
    TITLE = "Dashboard"
    SUBTITLE = "A live overview of applicants, permits and expiry dates"

    def __init__(self, registry, notify, session, actions):
        super().__init__(registry, notify, session)
        self.actions = actions            # {"permits": fn(**filters), "new_application": fn, ...}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("dashInner")
        inner.setStyleSheet("QWidget#dashInner { background: transparent; }")
        root = QVBoxLayout(inner)
        root.setContentsMargins(0, 0, 8, 12)
        root.setSpacing(16)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        root.addWidget(self._build_hero())

        kpis = QHBoxLayout()
        kpis.setSpacing(14)
        self.k_applicants = KpiCard("Registered applicants", "blue", "applicants")
        self.k_permits = KpiCard("Total permits", "violet", "permits")
        self.k_pending = KpiCard("Awaiting a decision", "amber", "clock")
        self.k_expiring = KpiCard("Expiring within 30 days", "red", "calendar")
        self.k_fees = KpiCard("Fees from approved permits", "green", "star")
        for card, tip in ((self.k_applicants, "Open the applicants list"),
                          (self.k_permits, "Open all permits"),
                          (self.k_pending, "Open permits waiting for a decision"),
                          (self.k_expiring, "Open permits that expire soon")):
            card.make_clickable(tip)
            kpis.addWidget(card)
        kpis.addWidget(self.k_fees)
        self.k_applicants.clicked.connect(lambda: self.actions["applicants"]())
        self.k_permits.clicked.connect(lambda: self.actions["permits"]())
        self.k_pending.clicked.connect(lambda: self.actions["permits"](status=PENDING))
        self.k_expiring.clicked.connect(lambda: self.actions["permits"](expiring=True))
        root.addLayout(kpis)

        # ---- statistics and charts
        charts = QHBoxLayout()
        charts.setSpacing(14)
        status_card, sl = self._card("Permits by status",
                                     "Click a status to open those permits")
        self.donut = DonutChart(STATUSES)
        self.donut.statusClicked.connect(lambda s: self.actions["permits"](status=s))
        sl.addWidget(self.donut)
        month_card, ml = self._card("Applications per month", "Last six months")
        self.months = ColumnChart()
        ml.addWidget(self.months)
        status_card.setMinimumHeight(290)
        month_card.setMinimumHeight(290)
        charts.addWidget(status_card, 5)
        charts.addWidget(month_card, 4)
        root.addLayout(charts)

        # ---- notifications and recent activity
        feeds = QHBoxLayout()
        feeds.setSpacing(14)
        alert_card, al = self._card("Notifications and alerts", "Things that need attention")
        self.alert_list = QVBoxLayout()
        self.alert_list.setSpacing(8)
        al.addLayout(self.alert_list)
        al.addStretch(1)
        self.activity_card, cl = self._card("Recent activity", "The latest changes to permits")
        self.activity_list = QVBoxLayout()
        self.activity_list.setSpacing(2)
        cl.addLayout(self.activity_list)
        cl.addStretch(1)
        self.all_activity = button("View all activity", "flat",
                                   lambda: self.actions["activity"](), "arrow-right")
        self.all_activity.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        cl.addWidget(self.all_activity, 0, Qt.AlignmentFlag.AlignLeft)
        feeds.addWidget(alert_card, 4)
        feeds.addWidget(self.activity_card, 5)
        root.addLayout(feeds)

        # ---- expiring list and permit types
        lower = QHBoxLayout()
        lower.setSpacing(14)
        attention, tl = self._card("Needs attention",
                                   "Expiring within 30 days or already expired")
        self.attention_table = QTableWidget(0, 5)
        self.attention_table.setHorizontalHeaderLabels(
            ("Reference", "Applicant", "Details", "Expires", "Days left"))
        t = self.attention_table
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        t.setShowGrid(False)
        t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(36)
        t.setAlternatingRowColors(True)
        t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        tl.addWidget(t)
        self.attention_empty = AlertRow("ok", "Nothing is expiring soon",
                                        "No approved permit expires in the next 30 days.",
                                        clickable=False)
        tl.addWidget(self.attention_empty)
        type_card, bl = self._card("Permits by type", "Click a type to open its permits")
        self.bars = BarChart()
        self.bars.rowClicked.connect(self._type_clicked)
        bl.addWidget(self.bars)
        bl.addStretch(1)
        lower.addWidget(attention, 6)
        lower.addWidget(type_card, 3)
        root.addLayout(lower)
        root.addStretch(1)

    # ---- building blocks ----------------------------------------------------------
    @staticmethod
    def _card(title, subtitle=""):
        card = Card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(6)
        layout.addWidget(label(title, "cardTitle"))
        if subtitle:
            layout.addWidget(label(subtitle, "muted"))
            layout.addSpacing(4)
        return card, layout

    def _build_hero(self):
        hero = QFrame()
        hero.setObjectName("hero")
        column = QVBoxLayout(hero)
        column.setContentsMargins(26, 22, 26, 20)
        column.setSpacing(6)
        top = QHBoxLayout()
        self.hero_role = label("", "heroChip")
        top.addWidget(self.hero_role, 0, Qt.AlignmentFlag.AlignLeft)
        top.addStretch()
        self.hero_date = label("", "heroText")
        top.addWidget(self.hero_date)
        hero.setMinimumHeight(168)
        column.addLayout(top)
        self.hero_title = label("", "heroTitle")
        column.addWidget(self.hero_title)
        self.hero_text = label("", "heroText", wrap=True)
        column.addWidget(self.hero_text)
        column.addSpacing(8)
        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(10)
        defs = (
            ("New application", "file-plus", "permits.create",
             lambda: self.actions["new_application"]()),
            ("Register applicant", "user-plus", "applicants.manage",
             lambda: self.actions["register_applicant"]()),
            ("Review pending", "clock", "permits.view",
             lambda: self.actions["permits"](status=PENDING)),
            ("Expiring soon", "calendar", "permits.view",
             lambda: self.actions["permits"](expiring=True)),
            ("Export permits", "download", "permits.export",
             lambda: self.actions["export"]()),
            ("Manage users", "shield", "users.manage",
             lambda: self.actions["users"]()),
        )
        self.shortcut_buttons = []
        for text, icon_name, permission, handler in defs:
            b = button(text, "heroBtn", handler, icon_name)
            b.setVisible(self.can(permission))
            shortcuts.addWidget(b)
            self.shortcut_buttons.append(b)
        shortcuts.addStretch(1)
        column.addLayout(shortcuts)
        return hero

    def _type_clicked(self, row):
        kind = list(PERMIT_CLASSES)[row]
        self.actions["permits"](kind=kind)

    # ---- data ---------------------------------------------------------------------
    @staticmethod
    def greeting(hour):
        return ("Good morning" if hour < 12 else "Good afternoon" if hour < 17
                else "Good evening")

    def refresh(self):
        from datetime import datetime
        now = datetime.now()
        user = self.session.user
        counts = self.registry.counts_by_status()
        total = sum(counts.values())
        pending = counts["Submitted"] + counts["Under Review"]
        soon = self.registry.expiring_soon(30)

        # welcome
        self.hero_role.setText(user.role.upper())
        self.hero_date.setText(now.strftime("%A, %d %B %Y"))
        self.hero_title.setText(f"{self.greeting(now.hour)}, {user.full_name.split()[0]}")
        notes = []
        if pending:
            notes.append(f"{pending} application{'s are' if pending != 1 else ' is'} "
                         "waiting for a decision")
        if soon:
            notes.append(f"{len(soon)} permit{'s' if len(soon) != 1 else ''} "
                         f"expire{'s' if len(soon) == 1 else ''} within 30 days")
        if notes:
            summary = "You have " + " and ".join(notes) + "."
        elif total == 0:
            summary = "No permit applications yet. Register an applicant to get started."
        else:
            summary = "Everything is up to date. Nothing needs your attention right now."
        if user.role == "Auditor":
            summary += " You have read-only access."
        self.hero_text.setText(summary)

        # statistics
        self.k_applicants.set_value(len(self.registry.applicants()), "in the registry")
        self.k_permits.set_value(total, f"{counts['Approved']} approved")
        self.k_pending.set_value(pending, f"{counts['Submitted']} new, "
                                          f"{counts['Under Review']} in review")
        self.k_expiring.set_value(len(soon), "renewals due soon")
        self.k_fees.set_value(f"Le {self.registry.total_fees_approved():,}", "base fees")
        self.donut.set_data(counts)
        self.months.set_rows(self.registry.applications_by_month(6))
        self.bars.set_rows([(klass.TYPE_NAME, len(self.registry.filter_permits(kind=kind)), kind)
                            for kind, klass in PERMIT_CLASSES.items()])

        # notifications
        clear_layout(self.alert_list)
        alerts = self.registry.alerts()
        if not alerts:
            self.alert_list.addWidget(AlertRow("ok", "All clear",
                                               "Nothing needs attention right now.",
                                               clickable=False))
        for alert in alerts:
            row = AlertRow(alert.level, alert.title, alert.detail)
            row.clicked.connect(lambda f=alert.filters: self.actions["permits"](**f))
            self.alert_list.addWidget(row)

        # recent activity
        clear_layout(self.activity_list)
        allowed = self.can("activity.view")
        self.all_activity.setVisible(allowed)
        events = []
        if allowed:
            try:
                events = self.registry.recent_activity(6)
            except Exception:
                events = []
        if not events:
            self.activity_list.addWidget(AlertRow(
                "info", "No activity yet",
                "Changes to permits will appear here as they happen.", clickable=False))
        for stamp, permit_id, text, office, who in events:
            self.activity_list.addWidget(ActivityRow(stamp, permit_id, text, office, who))

        # expiring table
        rows = [p for p in self.registry.permits()
                if p.days_left() is not None
                and p.status in ("Approved", "Expired") and p.days_left() <= 30]
        rows.sort(key=lambda p: p.days_left())
        rows = rows[:6]
        t = self.attention_table
        t.setVisible(bool(rows))
        self.attention_empty.setVisible(not rows)
        t.setRowCount(len(rows))
        for r, p in enumerate(rows):
            left = p.days_left()
            applicant = self.registry.get_applicant(p.applicant_id)
            text = f"{left} days" if left >= 0 else f"overdue by {-left} days"
            self.fill_row(t, r, (p.permit_id,
                                 applicant.full_name if applicant else p.applicant_id,
                                 f"{p.type_name}: {p.details}",
                                 p.expiry_date.isoformat(), text))
            t.item(r, 4).setForeground(QColor(theme.c("danger" if left < 0 else "warning")))
            t.item(r, 4).setFont(self.bold(t.item(r, 4)))
        t.setFixedHeight(36 * max(len(rows), 1) + 38)


# =============================================================================
# New permit dialog
# =============================================================================
class NewApplicationDialog(QDialog):
    """Form for a new permit application. Validation errors are shown inside
    the dialog, so the user can correct them without losing what was typed."""

    def __init__(self, registry, parent=None, applicant_id=None):
        super().__init__(parent)
        self.registry = registry
        self.created = None
        self.setWindowTitle("New permit application")
        self.setMinimumWidth(540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(14)
        layout.addWidget(label("New permit application", "h2"))
        layout.addWidget(label("Choose the applicant and the type of permit. The fee and "
                               "documents are shown below.", "muted", wrap=True))

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        self.applicant_box = QComboBox()
        for a in registry.applicants():
            self.applicant_box.addItem(f"{a.applicant_id}  -  {a.full_name}", a.applicant_id)
        if applicant_id:
            self.applicant_box.setCurrentIndex(self.applicant_box.findData(applicant_id))
        self.type_box = QComboBox()
        for kind, klass in PERMIT_CLASSES.items():
            self.type_box.addItem(klass.TYPE_NAME, kind)
        self.type_box.currentIndexChanged.connect(self.update_info)
        self.details_label = QLabel()
        self.details_edit = QLineEdit()
        form.addRow("Applicant", self.applicant_box)
        form.addRow("Permit type", self.type_box)
        form.addRow(self.details_label, self.details_edit)
        layout.addLayout(form)

        self.info = QLabel()
        self.info.setObjectName("info")
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.info)
        self.banner = Banner()
        layout.addWidget(self.banner)

        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancel", handler=self.reject))
        row.addWidget(button("Submit application", "primary", self.submit, "check"))
        layout.addLayout(row)
        self.details_edit.returnPressed.connect(self.submit)
        self.update_info()
        self.details_edit.setFocus()

    def update_info(self):
        """Polymorphism: the chosen class supplies its own label, fee and
        documents. There is no if-statement per permit type."""
        klass = PERMIT_CLASSES[self.type_box.currentData()]
        sample = klass("SAMPLE", "-", "sample")
        self.details_label.setText(klass.DETAILS_LABEL)
        self.details_edit.setPlaceholderText(f"Enter the {klass.DETAILS_LABEL.lower()}")
        docs = "".join(f"<li>{d}</li>" for d in sample.required_documents())
        self.info.setText(
            f"<b>Fee:</b> Le {sample.fee():,} &nbsp;&nbsp; "
            f"<b>Valid for:</b> {klass.VALIDITY_YEARS} year(s)"
            f"<br><b>Documents to bring:</b><ul style='margin:4px 0 0 0'>{docs}</ul>")

    def submit(self):
        applicant_id = self.applicant_box.currentData()
        if applicant_id is None:
            self.banner.show_message("Register an applicant first (Applicants page).")
            return
        klass = PERMIT_CLASSES[self.type_box.currentData()]
        try:
            permit = klass.create(applicant_id, self.details_edit.text())
            self.registry.add_permit(permit)
        except Exception as error:          # ValueError or database error
            self.banner.show_message(str(error))
            return
        self.created = permit
        self.accept()


# =============================================================================
# Permits page
# =============================================================================
class PermitsPage(BasePage):
    TITLE = "Permits"
    SUBTITLE = "Review, approve, reject and renew permit applications"
    COLUMNS = ("Reference", "Applicant", "Permit", "Status", "Expires")

    def __init__(self, registry, offices, notify, session):
        super().__init__(registry, notify, session)
        self.offices = {o.name: o for o in offices}
        self.current_id = None
        self._shown = []

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addLayout(self._build_toolbar())
        self.table = make_table(self.COLUMNS, 2)
        enable_header_sorting(self.table, self.COLUMNS, self.refresh)
        self.table.setItemDelegateForColumn(3, PillDelegate(self.table))
        self.table.itemSelectionChanged.connect(self.on_selection)
        self.stack = TableStack(self.table)
        left.addWidget(self.stack, 1)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        left.addWidget(self.summary)
        root.addLayout(left, 1)
        root.addWidget(self._build_detail_panel())
        self.refresh()

    # ---- building the page ---------------------------------------------------
    def _build_toolbar(self):
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.search = icon_line_edit("Search permits...", "search")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(180)
        self.search.setToolTip("Search by reference, applicant name, business or office")
        self.search.textChanged.connect(self.refresh)
        self.status_filter = QComboBox()
        self.status_filter.addItem("All statuses", None)
        self.status_filter.addItem("Awaiting decision", PENDING)
        for status in STATUSES:
            self.status_filter.addItem(status, status)
        self.status_filter.currentIndexChanged.connect(self.refresh)
        self.type_filter = QComboBox()
        self.type_filter.addItem("All types", None)
        for kind, klass in PERMIT_CLASSES.items():
            self.type_filter.addItem(klass.TYPE_NAME, kind)
        self.type_filter.currentIndexChanged.connect(self.refresh)
        self.expiring_chip = button("Expiring soon", "chip", self.refresh, "calendar",
                                    "Show approved permits that expire within 30 days")
        self.expiring_chip.setCheckable(True)
        self.expiring_chip.setMinimumHeight(34)
        self.clear_btn = button("Clear", "flat", self.clear_filters, "x", "Remove all filters")
        self.clear_btn.hide()
        bar.addWidget(self.search, 1)
        bar.addWidget(self.status_filter)
        bar.addWidget(self.type_filter)
        bar.addWidget(self.expiring_chip)
        bar.addWidget(self.clear_btn)
        self.b_export = button("Export", None, self.export_csv, "download",
                               "Save the permits shown in the table as a CSV file")
        self.b_export.setVisible(self.can("permits.export"))
        bar.addWidget(self.b_export)
        return bar

    def _build_detail_panel(self):
        self.panel = Card()
        self.panel.setFixedWidth(320)
        outer = QVBoxLayout(self.panel)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(10)

        self.placeholder = QWidget()
        pl = QVBoxLayout(self.placeholder)
        pl.addStretch(1)
        self.placeholder_icon = QLabel()
        self.placeholder_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        pl.addWidget(self.placeholder_icon)
        pl.addWidget(label("No permit selected", "cardTitle",
                           align=Qt.AlignmentFlag.AlignCenter))
        pl.addWidget(label("Select a permit in the table to see its details, "
                           "documents and history.", "muted", wrap=True,
                           align=Qt.AlignmentFlag.AlignCenter))
        pl.addStretch(2)
        outer.addWidget(self.placeholder, 1)

        self.body = QWidget()
        self.body.setObjectName("bodyHost")
        self.body.setStyleSheet("QWidget#bodyHost { background: transparent; }")
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 8, 0)
        body.setSpacing(9)
        head = QHBoxLayout()
        self.d_id = label("", "h2")
        self.d_pill = QLabel()
        head.addWidget(self.d_id)
        head.addStretch()
        head.addWidget(self.d_pill)
        body.addLayout(head)
        self.d_type = label("", "muted", wrap=True)
        body.addWidget(self.d_type)
        body.addWidget(divider())

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(6)
        self.d_fields = {}
        for r, name in enumerate(("Applicant", "Office", "Applied", "Issued", "Expires", "Fee")):
            cap = label(name, "fieldName")
            value = label("-", "fieldValue", wrap=True)
            value.setMinimumHeight(20)
            cap.setMinimumHeight(20)
            grid.addWidget(cap, r, 0)
            grid.addWidget(value, r, 1)
            self.d_fields[name] = value
        grid.setColumnStretch(1, 1)
        body.addLayout(grid)
        body.addWidget(divider())

        body.addWidget(label("Documents required", "fieldName"))
        self.d_docs = label("", wrap=True)
        body.addWidget(self.d_docs)
        body.addWidget(label("Recent history", "fieldName"))
        self.d_history = label("", wrap=True)
        self.d_history.setTextFormat(Qt.TextFormat.RichText)
        body.addWidget(self.d_history)
        body.addStretch(1)
        body.addWidget(divider())

        # action area: only the buttons the signed-in role may use are shown
        self.actions_box = QWidget()
        actions_layout = QVBoxLayout(self.actions_box)
        actions_layout.setContentsMargins(0, 0, 0, 0)
        actions_layout.setSpacing(8)
        self.office_caption = label("Acting office", "fieldName")
        actions_layout.addWidget(self.office_caption)
        self.office_box = QComboBox()
        self.office_box.addItems(self.offices.keys())
        actions_layout.addWidget(self.office_box)
        grid2 = QGridLayout()
        grid2.setSpacing(8)
        self.b_review = button("Start review", "warn", lambda: self.office_action("start_review"),
                               "search")
        self.b_approve = button("Approve", "success", lambda: self.office_action("approve"),
                                "check")
        self.b_reject = button("Reject", "danger", lambda: self.office_action("reject"), "x")
        self.b_renew = button("Renew", "primary", lambda: self.office_action("renew"), "refresh")
        self.b_edit = button("Edit details", None, self.edit_details, "edit")
        self.b_delete = button("Delete", "ghostDanger", self.delete_permit, "trash")
        decide = self.can("permits.decide")
        for b, visible in ((self.b_review, decide), (self.b_approve, decide),
                           (self.b_reject, decide), (self.b_renew, decide),
                           (self.b_edit, self.can("permits.edit")),
                           (self.b_delete, self.can("permits.delete"))):
            b.setVisible(visible)
        self.office_caption.setVisible(decide)
        self.office_box.setVisible(decide)
        grid2.addWidget(self.b_review, 0, 0)
        grid2.addWidget(self.b_approve, 0, 1)
        grid2.addWidget(self.b_reject, 1, 0)
        grid2.addWidget(self.b_renew, 1, 1)
        grid2.addWidget(self.b_edit, 2, 0)
        grid2.addWidget(self.b_delete, 2, 1)
        actions_layout.addLayout(grid2)
        self.readonly_note = label("You have read-only access, so no actions are available.",
                                   "info", wrap=True)
        actions_layout.addWidget(self.readonly_note)
        any_action = any(self.can(p) for p in ("permits.decide", "permits.edit",
                                               "permits.delete"))
        self.readonly_note.setVisible(not any_action)
        body.addWidget(self.actions_box)

        # scroll area: on small or high-DPI screens the panel scrolls
        # instead of squashing its labels and buttons
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.body)
        self.scroll.viewport().setAutoFillBackground(False)
        outer.addWidget(self.scroll, 100)
        self.scroll.hide()
        self.apply_theme()
        return self.panel

    def apply_theme(self, *_):
        if hasattr(self, "placeholder_icon"):
            self.placeholder_icon.setPixmap(icons.pixmap("permits", theme.c("faint"), 40))
            self.show_detail(self.current_id)

    # ---- filters ----------------------------------------------------------------------
    def filters_active(self):
        return bool(self.search.text().strip() or self.status_filter.currentData()
                    or self.type_filter.currentData() or self.expiring_chip.isChecked())

    def clear_filters(self):
        for widget in (self.status_filter, self.type_filter):
            widget.blockSignals(True)
            widget.setCurrentIndex(0)
            widget.blockSignals(False)
        self.expiring_chip.setChecked(False)
        self.search.clear()
        self.refresh()

    def apply_filters(self, status=None, kind=None, expiring=False, search=""):
        """Used by dashboard shortcuts and notifications to open a ready-made list."""
        for widget in (self.status_filter, self.type_filter):
            widget.blockSignals(True)
        self.status_filter.setCurrentIndex(max(0, self.status_filter.findData(status)))
        self.type_filter.setCurrentIndex(max(0, self.type_filter.findData(kind)))
        for widget in (self.status_filter, self.type_filter):
            widget.blockSignals(False)
        self.expiring_chip.setChecked(bool(expiring))
        self.search.setText(search)
        self.current_id = None
        self.refresh()

    # ---- table ----------------------------------------------------------------
    def refresh(self):
        status = self.status_filter.currentData()
        permits = self.registry.search(
            self.search.text(),
            status=None if status in (None, PENDING) else status,
            statuses=PENDING_STATUSES if status == PENDING else None,
            kind=self.type_filter.currentData(),
            expiring_days=30 if self.expiring_chip.isChecked() else None)
        permits.sort(key=self._sort_key(self.table.sort_col),
                     reverse=not self.table.sort_asc)
        self._shown = permits            # what the table shows (used by Export CSV)
        keep = self.current_id
        self.clear_btn.setVisible(self.filters_active())
        self.table.blockSignals(True)
        self.table.setRowCount(len(permits))
        for row, p in enumerate(permits):
            d = p.to_dict()
            self.fill_row(self.table, row, (
                d["permit_id"], self._applicant_name(p.applicant_id),
                f"{d['type_name']}: {d['details']}", d["status"], d["expiry_date"] or "-"))
            self.table.item(row, 0).setFont(self.bold(self.table.item(row, 0)))
        self.table.blockSignals(False)
        total = len(self.registry)
        self.summary.setText(f"Showing {len(permits)} of {total} permits")
        self.b_export.setEnabled(bool(permits))
        if permits:
            self.stack.show_rows()
        elif total == 0:
            can_create = self.can("permits.create")
            self.stack.show_empty(
                "permits", "No permit applications yet",
                "Applications you submit will appear here, where you can review, approve "
                "and renew them." if can_create else
                "Permit applications will appear here once they have been submitted.",
                "New application" if can_create and self.registry.applicants() else None,
                self.new_application, "plus")
        else:
            self.stack.show_empty(
                "search", "No permits match your search",
                "Try a different word, or remove some of the filters.",
                "Clear filters", self.clear_filters, "x")
        self._reselect(keep)

    def _sort_key(self, column):
        """How to order the permits for each column of the table."""
        return {
            0: lambda p: p.permit_id,
            1: lambda p: self._applicant_name(p.applicant_id).lower(),
            2: lambda p: (p.type_name, p.details.lower()),
            3: lambda p: STATUSES.index(p.status),
            4: lambda p: (p.expiry_date is None, p.expiry_date or date.max),
        }[column]

    def _reselect(self, permit_id):
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == permit_id:
                self.table.selectRow(row)
                self.show_detail(permit_id)
                return
        self.current_id = None
        self.show_detail(None)

    def _applicant_name(self, applicant_id):
        a = self.registry.get_applicant(applicant_id)
        return a.full_name if a else applicant_id

    def select_permit(self, permit_id):
        """Used by the New application flow (and by tests/demos)."""
        self.clear_filters()
        self.current_id = permit_id
        self.refresh()

    # ---- detail panel -----------------------------------------------------------
    def on_selection(self):
        row = self.table.currentRow()
        self.current_id = self.table.item(row, 0).text() if row >= 0 else None
        self.show_detail(self.current_id)

    def show_detail(self, permit_id):
        permit = self.registry.get_permit(permit_id) if permit_id else None
        self.placeholder.setVisible(permit is None)
        self.scroll.setVisible(permit is not None)
        if permit is None:
            return
        self.d_id.setText(permit.permit_id)
        self.d_pill.setText(permit.status)
        self.d_pill.setStyleSheet(pill_style(permit.status))
        self.d_type.setText(f"{permit.type_name}: {permit.details}")
        left = permit.days_left()
        expiry = permit.expiry_date.isoformat() if permit.expiry_date else "-"
        if left is not None:
            expiry += f"  ({left} days left)" if left >= 0 else f"  (overdue {-left} d)"
        values = {"Applicant": self._applicant_name(permit.applicant_id),
                  "Office": permit.office if permit.office != "Unassigned" else "Not assigned yet",
                  "Applied": permit.date_applied.isoformat(),
                  "Issued": permit.issue_date.isoformat() if permit.issue_date else "-",
                  "Expires": expiry, "Fee": f"Le {permit.fee():,}"}
        for name, value in values.items():
            self.d_fields[name].setText(value)
        colour = theme.c("danger") if left is not None and left < 0 else \
            theme.c("warning") if left is not None and left <= 30 else theme.c("text")
        self.d_fields["Expires"].setStyleSheet(f"font-weight: 600; color: {colour};")
        self.d_docs.setText("\n".join("•  " + d for d in permit.required_documents()))
        try:
            events = self.registry.history_of(permit.permit_id)[-4:]
        except Exception:
            events = []
        self.d_history.setText("<br>".join(
            f"<span style='color:{theme.c('faint')}'>{stamp[5:16]}</span>&nbsp; {text}"
            for stamp, text in events) or "No history recorded.")

        # suggest the office that is responsible for this permit type
        for name, office in self.offices.items():
            if office.can_handle(permit):
                self.office_box.setCurrentText(name)
                break
        s = permit.status
        self.b_review.setEnabled(s == "Submitted")
        self.b_approve.setEnabled(s == "Under Review")
        self.b_reject.setEnabled(s in ("Submitted", "Under Review"))
        self.b_renew.setEnabled(s in ("Approved", "Expired"))
        self.b_edit.setEnabled(permit.can_edit)
        self.b_edit.setToolTip("" if permit.can_edit else
                               "Only open applications (Submitted or Under Review) can be edited.")

    # ---- actions ------------------------------------------------------------------
    def export_csv(self, path=None):
        """Save the permits currently shown (after search and filters) as a CSV file."""
        if not self.guard("permits.export"):
            return
        rows = self._shown
        if not rows:
            self.error("There are no permits to export.")
            return
        if not isinstance(path, str):
            path, _ = QFileDialog.getSaveFileName(
                self, "Export permits", f"permits_{date.today():%Y%m%d}.csv",
                "CSV files (*.csv)")
            if not path:
                return
        columns = ("permit_id", "applicant_id", "applicant", "type_name", "details",
                   "status", "office", "date_applied", "issue_date", "expiry_date")
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.writer(handle)
                writer.writerow(columns)
                for p in rows:
                    d = p.to_dict()
                    d["applicant"] = self._applicant_name(p.applicant_id)
                    d["office"] = p.office
                    writer.writerow([d.get(c, "") or "" for c in columns])
        except OSError as error:
            self.error(f"Could not save the file: {error}")
            return
        self.notify(f"Exported {len(rows)} permits to {path}")

    def new_application(self):
        if not self.guard("permits.create"):
            return
        if not self.registry.applicants():
            self.error("Register an applicant first (Applicants page).")
            return
        dialog = NewApplicationDialog(self.registry, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            permit = dialog.created
            self.select_permit(permit.permit_id)
            self.data_changed.emit()
            self.notify(f"Application submitted. Reference {permit.permit_id}, "
                        f"fee Le {permit.fee():,}.")

    def _save(self, permit):
        try:
            self.registry.update_permit(permit)
        except Exception as error:
            self.error(f"Database error: {error}")
            try:
                self.registry.load()         # the database refused: resync
            except Exception:
                pass
        self.refresh()
        self.data_changed.emit()

    def office_action(self, method_name):
        if not self.guard("permits.decide"):
            return
        permit = self.registry.get_permit(self.current_id)
        if permit is None:
            return
        office = self.offices[self.office_box.currentText()]
        ok, message = getattr(office, method_name)(permit)
        if ok:
            self._save(permit)
            self.notify(message)
        else:
            self.error(message)

    def edit_details(self):
        if not self.guard("permits.edit"):
            return
        permit = self.registry.get_permit(self.current_id)
        if permit is None:
            return
        text, accepted = QInputDialog.getText(
            self, "Edit details", f"{permit.DETAILS_LABEL}:", text=permit.details)
        if not accepted:
            return
        old = permit.details
        try:
            permit.details = text
            permit.log("Details updated")
            self.registry.update_permit(permit)
        except Exception as error:
            permit._details = old
            self.error(str(error))
            return
        self.refresh()
        self.data_changed.emit()
        self.notify(f"Updated details of {permit.permit_id}.")

    def delete_permit(self):
        if not self.guard("permits.delete"):
            return
        pid = self.current_id
        permit = self.registry.get_permit(pid) if pid else None
        if permit is None:
            return
        extra = ("<br><br><b>This permit is currently approved.</b> Deleting it also removes "
                 "its history." if permit.status == "Approved" else
                 "<br><br>Its history will be removed too.")
        detail = (f"<b>{permit.permit_id}</b> &nbsp;{permit.type_name}: {permit.details}"
                  f"<br>Applicant: {self._applicant_name(permit.applicant_id)} "
                  f"&nbsp;•&nbsp; Status: {permit.status}{extra}")
        if not ConfirmDialog.ask(self.window(), "Delete this permit?",
                                 "This cannot be undone.", detail, "Delete permit"):
            return
        try:
            self.registry.delete_permit(pid)
        except Exception as error:
            self.error(f"Database error: {error}")
            return
        self.current_id = None
        self.refresh()
        self.data_changed.emit()
        self.notify(f"Deleted {pid}.")

    def reload_from_database(self):
        try:
            self.registry.load()
        except Exception as error:
            self.error(f"Database error: {error}")
        self.refresh()


# =============================================================================
# Applicants
# =============================================================================
class ApplicantDialog(QDialog):
    """Add a new applicant, or edit an existing one."""

    def __init__(self, registry, parent=None, applicant=None):
        super().__init__(parent)
        self.registry = registry
        self.applicant = applicant
        self.saved = None
        editing = applicant is not None
        self.setWindowTitle("Edit applicant" if editing else "Register applicant")
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 22)
        layout.setSpacing(14)
        layout.addWidget(label("Edit applicant" if editing else "Register applicant", "h2"))
        layout.addWidget(label("Privacy: we keep only a name, phone number and district. "
                               "Never enter ID numbers or home addresses.", "info", wrap=True))

        form = QFormLayout()
        form.setSpacing(12)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("e.g. Aminata Kamara")
        self.phone_edit = QLineEdit()
        self.phone_edit.setPlaceholderText("e.g. +232 76 123456")
        self.district_box = QComboBox()
        self.district_box.addItems(DISTRICTS)
        form.addRow("Full name", self.name_edit)
        form.addRow("Phone", self.phone_edit)
        form.addRow("District", self.district_box)
        layout.addLayout(form)
        if editing:
            self.name_edit.setText(applicant.full_name)
            self.phone_edit.setText(applicant.phone)
            self.district_box.setCurrentText(applicant.district)

        self.banner = Banner()
        layout.addWidget(self.banner)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancel", handler=self.reject))
        row.addWidget(button("Save changes" if editing else "Register applicant",
                             "primary", self.save, "check"))
        layout.addLayout(row)
        for edit in (self.name_edit, self.phone_edit):
            edit.returnPressed.connect(self.save)
        self.name_edit.setFocus()

    def save(self):
        name = self.name_edit.text()
        phone = self.phone_edit.text()
        district = self.district_box.currentText()
        try:
            if self.applicant is None:
                applicant = Applicant.create(name, phone, district)
                self.registry.add_applicant(applicant)
            else:
                applicant = self.applicant
                backup = (applicant.full_name, applicant.phone, applicant.district)
                try:
                    applicant.full_name = name
                    applicant.phone = phone
                    applicant.district = district
                    self.registry.update_applicant(applicant)
                except Exception:
                    applicant.full_name, applicant.phone, applicant.district = backup
                    raise
        except Exception as error:
            self.banner.show_message(str(error))
            return
        self.saved = applicant
        self.accept()


class ApplicantsPage(BasePage):
    TITLE = "Applicants"
    SUBTITLE = "People and business owners who apply for permits"
    COLUMNS = ("Reference", "Full name", "Phone", "District", "Registered", "Permits")

    def __init__(self, registry, notify, session):
        super().__init__(registry, notify, session)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.search = icon_line_edit("Search by name, phone, district or reference...", "search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        bar.addWidget(self.search, 1)
        self.district_filter = QComboBox()
        self.district_filter.addItem("All districts", None)
        for name in DISTRICTS:
            self.district_filter.addItem(name, name)
        self.district_filter.currentIndexChanged.connect(self.refresh)
        bar.addWidget(self.district_filter)
        self.clear_btn = button("Clear", "flat", self.clear_filters, "x", "Remove all filters")
        self.clear_btn.hide()
        bar.addWidget(self.clear_btn)
        self.b_new_permit = button("New application", None, self.apply_for_selected, "file-plus",
                                   "Start a permit application for the selected applicant")
        self.b_edit = button("Edit", None, self.edit_applicant, "edit")
        self.b_delete = button("Delete", "ghostDanger", self.delete_applicant, "trash")
        self.b_add = button("Register applicant", "primary", self.add_applicant, "user-plus")
        self.b_new_permit.setVisible(self.can("permits.create"))
        self.b_edit.setVisible(self.can("applicants.manage"))
        self.b_delete.setVisible(self.can("applicants.delete"))
        self.b_add.setVisible(self.can("applicants.manage"))
        for b in (self.b_new_permit, self.b_edit, self.b_delete, self.b_add):
            bar.addWidget(b)
        root.addLayout(bar)
        self.table = make_table(self.COLUMNS, 1)
        enable_header_sorting(self.table, self.COLUMNS, self.refresh)
        self.table.itemSelectionChanged.connect(self.update_buttons)
        self.table.doubleClicked.connect(lambda _: self.edit_applicant())
        self.stack = TableStack(self.table)
        root.addWidget(self.stack, 1)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        root.addWidget(self.summary)
        self.refresh()

    def selected_id(self):
        row = self.table.currentRow()
        return self.table.item(row, 0).text() if row >= 0 else None

    def update_buttons(self):
        has = self.selected_id() is not None
        for b in (self.b_edit, self.b_delete, self.b_new_permit):
            b.setEnabled(has)

    def filters_active(self):
        return bool(self.search.text().strip() or self.district_filter.currentData())

    def clear_filters(self):
        self.district_filter.blockSignals(True)
        self.district_filter.setCurrentIndex(0)
        self.district_filter.blockSignals(False)
        self.search.clear()
        self.refresh()

    def refresh(self):
        keep = self.selected_id()
        needle = self.search.text().strip().lower()
        district = self.district_filter.currentData()
        people = [a for a in self.registry.applicants()
                  if (not district or a.district == district)
                  and (not needle or needle in " ".join(
                      (a.applicant_id, a.full_name, a.phone, a.district)).lower())]
        keys = (lambda a: a.applicant_id, lambda a: a.full_name.lower(),
                lambda a: a.phone, lambda a: a.district,
                lambda a: a.date_registered,
                lambda a: len(self.registry.permits_of(a.applicant_id)))
        people.sort(key=keys[self.table.sort_col], reverse=not self.table.sort_asc)
        self.clear_btn.setVisible(self.filters_active())
        self.table.blockSignals(True)
        self.table.setRowCount(len(people))
        for row, a in enumerate(people):
            d = a.to_dict()
            self.fill_row(self.table, row, (
                d["applicant_id"], d["full_name"], d["phone"], d["district"],
                d["date_registered"], len(self.registry.permits_of(a.applicant_id))))
            self.table.item(row, 0).setFont(self.bold(self.table.item(row, 0)))
            self.table.item(row, 5).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.blockSignals(False)
        everyone = len(self.registry.applicants())
        self.summary.setText(f"{len(people)} of {everyone} applicants")
        if people:
            self.stack.show_rows()
        elif everyone == 0:
            can_add = self.can("applicants.manage")
            self.stack.show_empty(
                "applicants", "No applicants registered yet",
                "Register a person or business owner first, then you can file permit "
                "applications for them." if can_add else
                "Applicants will appear here once they have been registered.",
                "Register applicant" if can_add else None, self.add_applicant, "user-plus")
        else:
            self.stack.show_empty("search", "No applicants match your search",
                                  "Check the spelling, or remove the filters.",
                                  "Clear filters", self.clear_filters, "x")
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).text() == keep:
                self.table.selectRow(row)
        self.update_buttons()

    def add_applicant(self):
        if not self.guard("applicants.manage"):
            return
        dialog = ApplicantDialog(self.registry, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.data_changed.emit()
            self.notify(f"Registered {dialog.saved.full_name} as {dialog.saved.applicant_id}.")

    def edit_applicant(self):
        if not self.can("applicants.manage"):
            return                      # double-click is harmless for read-only roles
        aid = self.selected_id()
        if aid is None:
            return
        dialog = ApplicantDialog(self.registry, self.window(), self.registry.get_applicant(aid))
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.data_changed.emit()
            self.notify(f"Updated {aid}.")

    def apply_for_selected(self):
        if not self.guard("permits.create"):
            return
        aid = self.selected_id()
        if aid is None:
            return
        dialog = NewApplicationDialog(self.registry, self.window(), aid)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.data_changed.emit()
            self.notify(f"Application submitted. Reference {dialog.created.permit_id}.")

    def delete_applicant(self):
        if not self.guard("applicants.delete"):
            return
        aid = self.selected_id()
        applicant = self.registry.get_applicant(aid) if aid else None
        if applicant is None:
            return
        owned = len(self.registry.permits_of(aid))
        if owned:
            self.error(f"{applicant.full_name} still has {owned} permit"
                       f"{'s' if owned != 1 else ''}. Delete those permits first.")
            return
        detail = (f"<b>{aid}</b> &nbsp;{applicant.full_name}<br>"
                  f"{applicant.phone} • {applicant.district}")
        if not ConfirmDialog.ask(self.window(), "Delete this applicant?",
                                 "This cannot be undone.", detail, "Delete applicant"):
            return
        try:
            self.registry.delete_applicant(aid)
        except Exception as error:
            self.error(str(error))
            return
        self.refresh()
        self.data_changed.emit()
        self.notify(f"Deleted {aid}.")


# =============================================================================
# Activity
# =============================================================================
class ActivityPage(BasePage):
    """The audit trail: every status change, newest first, with who did it. When
    connected, these rows are written by the database trigger trg_5_log_history,
    not by Python."""
    TITLE = "Activity"
    SUBTITLE = "Everything that happened to permits, newest first"
    COLUMNS = ("Time", "Permit", "What happened", "Office", "By")
    LIMIT = 200

    def __init__(self, registry, notify, session):
        super().__init__(registry, notify, session)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        bar = QHBoxLayout()
        self.search = icon_line_edit("Search by permit, action, office or user...", "search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        bar.addWidget(self.search, 1)
        root.addLayout(bar)
        self.table = make_table(self.COLUMNS, 2)
        self.stack = TableStack(self.table)
        root.addWidget(self.stack, 1)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        root.addWidget(self.summary)
        self.refresh()

    def refresh(self):
        try:
            events = self.registry.recent_activity(self.LIMIT)
            failed = None
        except Exception as error:
            events, failed = [], error
        needle = self.search.text().strip().lower()
        shown = [e for e in events if not needle or needle in " ".join(map(str, e)).lower()]
        self.table.setRowCount(len(shown))
        for row, (stamp, permit_id, text, office, who) in enumerate(shown):
            self.fill_row(self.table, row, (stamp, permit_id, text, office, who))
            self.table.item(row, 1).setFont(self.bold(self.table.item(row, 1)))
            self.table.item(row, 0).setToolTip(time_ago(stamp))
        if failed:
            self.summary.setText(f"Could not read the activity log: {failed}")
        else:
            self.summary.setText(f"Showing {len(shown)} of the latest {len(events)} events")
        if shown:
            self.stack.show_rows()
        elif events:
            self.stack.show_empty("search", "No activity matches your search",
                                  "Try a different word.", "Clear search",
                                  self.search.clear, "x")
        else:
            self.stack.show_empty("activity", "No activity recorded yet",
                                  "Every submission, review, approval and renewal is "
                                  "recorded here with the time and the person who did it.")
