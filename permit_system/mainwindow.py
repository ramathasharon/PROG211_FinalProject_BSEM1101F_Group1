"""
mainwindow.py
-------------
The window shown after sign-in: sidebar navigation (only the pages the role may
open), header with notifications and the theme switch, the pages, toast messages,
keyboard shortcuts and automatic sign-out after a period of inactivity.
"""

import time

from PyQt6.QtCore import QEvent, QObject, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

import icons
import theme
from auth import Session
from gui import (ActivityPage, ApplicantsPage, ApplicantDialog, DashboardPage, PermitsPage,
                 PENDING)
from login import APP_NAME, APP_TAGLINE, ChangePasswordDialog
from users_page import UsersPage
from widgets import Avatar, Emblem, ThemedButton, Toast, button, icon_button, label

IDLE_MINUTES = 15          # signed out automatically after this long without use

# key, label, icon, permission needed, tooltip, section
NAV = (
    ("dashboard", "Dashboard", "dashboard", None, "Overview and key figures", "WORKSPACE"),
    ("permits", "Permits", "permits", "permits.view", "Search, review and manage permits", "WORKSPACE"),
    ("applicants", "Applicants", "applicants", "applicants.view", "Manage applicant records", "WORKSPACE"),
    ("activity", "Activity", "activity", "activity.view", "Audit trail of every change", "WORKSPACE"),
    ("users", "Users", "shield", "users.manage", "Accounts, roles and permissions", "ADMINISTRATION"),
)


class NavButton(QPushButton):
    def __init__(self, text, icon_name, tooltip):
        super().__init__("  " + text)
        self.icon_name = icon_name
        self.setObjectName("nav")
        self.setCheckable(True)
        self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setIconSize(QSize(20, 20))
        self.toggled.connect(self.refresh_icon)
        theme.manager.changed.connect(self.refresh_icon)
        self.refresh_icon()

    def refresh_icon(self, *_):
        colour = "#ffffff" if self.isChecked() else theme.c("sidebar_text")
        self.setIcon(QIcon(icons.pixmap(self.icon_name, colour, 20)))


class SideIconButton(QPushButton):
    def __init__(self, icon_name, tooltip, handler, text=""):
        super().__init__(text)
        self.icon_name = icon_name
        self.setObjectName("sideIcon")
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(32)
        self.setIconSize(QSize(16, 16))
        self.clicked.connect(handler)
        theme.manager.changed.connect(self.refresh_icon)
        self.refresh_icon()

    def refresh_icon(self, *_):
        self.setIcon(QIcon(icons.pixmap(self.icon_name, theme.c("sidebar_text"), 16)))


class BellButton(ThemedButton):
    """Notification bell with a red count badge."""

    def __init__(self):
        super().__init__("", "iconBtn", "bell")
        self.setFixedSize(40, 40)
        self.count = 0
        self.setToolTip("Notifications")
        self.setAccessibleName("Notifications")

    def set_count(self, n):
        self.count = n
        self.setToolTip(f"{n} notification{'s' if n != 1 else ''}" if n else "No new notifications")
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.count:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.c("danger")))
        r = self.rect().adjusted(self.width() - 20, 1, -1, -(self.height() - 19))
        p.drawEllipse(r)
        font = QFont(self.font())
        font.setPixelSize(10)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("#ffffff"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(min(self.count, 9)) + ("+" if self.count > 9 else ""))


class ActivityWatcher(QObject):
    """Application-wide event filter: remembers when the user last did anything."""

    def __init__(self):
        super().__init__()
        self.last = time.monotonic()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress,
                            QEvent.Type.MouseMove, QEvent.Type.Wheel):
            self.last = time.monotonic()
        return False


class MainWindow(QMainWindow):
    signedOut = pyqtSignal(str)            # reason text ("" = the user chose to sign out)

    def __init__(self, registry, offices, mode_text, user, users):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} - {APP_TAGLINE}")
        self.resize(1440, 900)
        self.setMinimumSize(1060, 660)
        self.registry, self.users = registry, users
        self.session = Session(user)
        self.online = "PostgreSQL" in mode_text and "OFFLINE" not in mode_text.upper()

        central = QWidget()
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())

        content = QWidget()
        content.setObjectName("page")
        col = QVBoxLayout(content)
        col.setContentsMargins(30, 24, 30, 16)
        col.setSpacing(16)
        col.addLayout(self._build_header())
        self.stack = QStackedWidget()
        col.addWidget(self.stack, 1)
        root.addWidget(content, 1)
        self.setCentralWidget(central)
        central.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        central.setFocus()                 # no focus ring on the first button at start-up

        actions = {"permits": self.open_permits, "applicants": lambda: self.go_to("applicants"),
                   "activity": lambda: self.go_to("activity"), "users": lambda: self.go_to("users"),
                   "new_application": self.new_application,
                   "register_applicant": self.register_applicant,
                   "export": self.export_permits}
        self.toast = Toast(self)
        notify = self.show_message
        s = self.session
        self.pages = {"dashboard": DashboardPage(registry, notify, s, actions),
                      "permits": PermitsPage(registry, offices, notify, s),
                      "applicants": ApplicantsPage(registry, notify, s),
                      "activity": ActivityPage(registry, notify, s)}
        if s.can("users.manage"):
            self.pages["users"] = UsersPage(registry, notify, s, users)
        self.order = [key for key, *_ in NAV if key in self.pages and self._allowed(key)]
        for key in self.order:
            self.stack.addWidget(self.pages[key])
            self.pages[key].data_changed.connect(self.refresh_all)
        self.nav_group.idClicked.connect(lambda i: self.go_to(self.order[i]))

        self.statusBar().showMessage(mode_text)
        self.statusBar().addPermanentWidget(QLabel(
            f"Signed in as {user.full_name} ({user.role})   "))
        self._add_shortcuts()
        theme.manager.changed.connect(self._theme_changed)
        self._theme_changed()
        self.go_to("dashboard")
        self.update_bell()

        # automatic sign-out after inactivity
        self.watcher = ActivityWatcher()
        QApplication.instance().installEventFilter(self.watcher)
        self.idle_timer = QTimer(self)
        self.idle_timer.timeout.connect(self._check_idle)
        self.idle_timer.start(20_000)

    def _allowed(self, key):
        perm = next(n[3] for n in NAV if n[0] == key)
        return perm is None or self.session.can(perm)

    # ---- sidebar ----------------------------------------------------------------
    def _build_sidebar(self):
        bar = QFrame()
        bar.setObjectName("sidebar")
        bar.setFixedWidth(236)
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(0, 24, 0, 16)
        layout.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(18, 0, 12, 0)
        brand_row.setSpacing(11)
        brand_row.addWidget(Emblem(40))
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(APP_NAME, "brand"))
        names.addWidget(label("Permits & Licences", "brandSub"))
        brand_row.addLayout(names)
        brand_row.addStretch()
        layout.addLayout(brand_row)
        layout.addSpacing(26)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = {}
        section = None
        index = 0
        for key, text, icon_name, perm, tip, group in NAV:
            if perm and not self.session.can(perm):
                continue
            if group != section:
                section = group
                layout.addSpacing(10)
                cap = label("   " + group, "navCaption")
                layout.addWidget(cap)
                layout.addSpacing(6)
            b = NavButton(text, icon_name, f"{tip}  (Ctrl+{index + 1})")
            self.nav_group.addButton(b, index)
            self.nav_buttons[key] = b
            layout.addWidget(b)
            index += 1
        layout.addStretch(1)

        chip = QLabel("  Connected to PostgreSQL" if self.online else "  Offline: data is not saved")
        chip.setObjectName("chipOnline" if self.online else "chipOffline")
        chip.setWordWrap(True)
        wrap = QHBoxLayout()
        wrap.setContentsMargins(16, 0, 16, 0)
        wrap.addWidget(chip)
        layout.addLayout(wrap)
        layout.addSpacing(12)

        card = QFrame()
        card.setObjectName("userCard")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(10, 10, 10, 8)
        cl.setSpacing(8)
        user = self.session.user
        top = QHBoxLayout()
        top.setSpacing(10)
        self.avatar = Avatar(user.initials, 38)
        top.addWidget(self.avatar)
        who = QVBoxLayout()
        who.setSpacing(0)
        self.user_name = label(user.full_name, "userName")
        self.user_name.setToolTip(user.full_name)
        who.addWidget(self.user_name)
        who.addWidget(label(user.role, "userRole"))
        top.addLayout(who, 1)
        cl.addLayout(top)
        links = QHBoxLayout()
        links.setSpacing(4)
        links.addWidget(SideIconButton("key", "Change my password", self.change_password,
                                       "Password"))
        links.addWidget(SideIconButton("logout", "Sign out", lambda: self.sign_out(),
                                       "Sign out"))
        cl.addLayout(links)
        outer = QHBoxLayout()
        outer.setContentsMargins(12, 0, 12, 0)
        outer.addWidget(card)
        layout.addLayout(outer)
        return bar

    # ---- header -----------------------------------------------------------------------
    def _build_header(self):
        header = QHBoxLayout()
        header.setSpacing(10)
        heading = QVBoxLayout()
        heading.setSpacing(3)
        self.title = label("", "pageTitle")
        self.subtitle = label("", "pageSub")
        heading.addWidget(self.title)
        heading.addWidget(self.subtitle)
        header.addLayout(heading, 1)
        self.refresh_btn = icon_button("refresh", "Reload the latest records (F5)", self.reload)
        self.bell = BellButton()
        self.bell.clicked.connect(self.show_notifications)
        self.theme_btn = icon_button("moon", "Switch between light and dark mode",
                                     theme.manager.toggle)
        header.addWidget(self.refresh_btn)
        header.addWidget(self.bell)
        header.addWidget(self.theme_btn)
        self.quick_new = button("New application", "primary", self.new_application, "plus",
                                "Create a permit application (Ctrl+N)")
        self.quick_new.setMinimumHeight(40)
        self.quick_new.setVisible(self.session.can("permits.create"))
        header.addWidget(self.quick_new)
        return header

    def _theme_changed(self, *_):
        self.theme_btn.set_icon_name("sun" if theme.is_dark() else "moon")

    # ---- shortcuts ---------------------------------------------------------------------
    def _add_shortcuts(self):
        """Ctrl+N new application, Ctrl+F search, F5 reload, Ctrl+1.. switch page."""
        def bind(keys, action):
            QShortcut(QKeySequence(keys), self, activated=action)
        bind("Ctrl+N", self.new_application)
        bind("Ctrl+F", self.focus_search)
        bind("F5", self.reload)
        for number, key in enumerate(self.order):
            bind(f"Ctrl+{number + 1}", lambda k=key: self.go_to(k))

    def focus_search(self):
        page = self.pages[self.order[self.stack.currentIndex()]]
        search = getattr(page, "search", None)
        if search is not None:
            search.setFocus()
            search.selectAll()

    # ---- navigation ----------------------------------------------------------------------
    def go_to(self, key):
        if key not in self.order:
            return
        index = self.order.index(key)
        self.nav_group.button(index).setChecked(True)
        page = self.pages[key]
        self.title.setText(page.TITLE)
        self.subtitle.setText(page.SUBTITLE)
        self.stack.setCurrentIndex(index)
        page.refresh()

    def open_permits(self, status=None, kind=None, expiring=False):
        """Open the Permits page with a ready-made filter (dashboard shortcuts)."""
        if "permits" not in self.order:
            return
        self.pages["permits"].apply_filters(status=status, kind=kind, expiring=expiring)
        self.go_to("permits")

    def new_application(self):
        if self.session.can("permits.create"):
            self.go_to("permits")
            self.pages["permits"].new_application()

    def register_applicant(self):
        if self.session.can("applicants.manage"):
            self.go_to("applicants")
            self.pages["applicants"].add_applicant()

    def export_permits(self):
        if self.session.can("permits.export"):
            self.go_to("permits")
            self.pages["permits"].export_csv()

    def refresh_all(self):
        for page in self.pages.values():
            page.refresh()
        self.update_bell()

    def reload(self):
        """Read everything again from PostgreSQL (or just redraw when offline)."""
        try:
            self.registry.load()
            self.users.load()
        except Exception as error:
            self.show_message(f"Could not reload: {error}", False)
            return
        self.refresh_all()
        self.show_message("Reloaded the latest data.")

    # ---- notifications ------------------------------------------------------------------
    def update_bell(self):
        self.bell.set_count(len(self.registry.alerts()))

    def show_notifications(self):
        menu = QMenu(self)
        alerts = self.registry.alerts()
        if not alerts:
            none = menu.addAction("You're all caught up")
            none.setEnabled(False)
        tones = {"danger": "danger", "warning": "warning", "info": "primary"}
        for alert in alerts:
            action = menu.addAction(QIcon(icons.pixmap(
                "alert-circle" if alert.level == "danger" else
                "alert" if alert.level == "warning" else "info",
                theme.c(tones[alert.level]), 18)), alert.title)
            action.triggered.connect(lambda _=False, f=alert.filters: self.open_permits(**f))
        menu.addSeparator()
        menu.addAction("Open the dashboard").triggered.connect(lambda: self.go_to("dashboard"))
        menu.exec(self.bell.mapToGlobal(self.bell.rect().bottomLeft()))

    # ---- account ---------------------------------------------------------------------------
    def change_password(self):
        dialog = ChangePasswordDialog(self.users, self.session.user, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.show_message("Your password was changed.")

    def sign_out(self, reason=""):
        self.idle_timer.stop()
        QApplication.instance().removeEventFilter(self.watcher)
        self.signedOut.emit(reason)

    def _check_idle(self):
        if time.monotonic() - self.watcher.last > IDLE_MINUTES * 60:
            self.sign_out(f"You were signed out after {IDLE_MINUTES} minutes without activity, "
                          "to keep the records safe.")

    # ---- toast messages ------------------------------------------------------------------------
    def show_message(self, text, ok=True):
        level = ok if isinstance(ok, str) else ("success" if ok else "error")
        self.toast.show_message(text, level)
        self.statusBar().showMessage(text, 8000)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.place()
