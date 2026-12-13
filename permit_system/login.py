"""
login.py
--------
Everything the user sees before reaching the Permit Hub:

  * AuthWindow ........ the full-window sign-in screen (brand panel + form)
  * LoginForm ......... username, password with show / hide, helpful messages
  * SetupForm ......... first-time setup: create the first Administrator
  * ChangePasswordDialog  used after an administrator reset and from the user menu

The screens only collect input and show messages. The rules (who may sign in,
lockout, password policy) live in auth.py.
"""

from PyQt6.QtCore import QSettings, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QScrollArea,
    QVBoxLayout, QWidget,
)

import icons
import theme
from auth import MAX_FAILED_ATTEMPTS, AuthenticationError, User
from widgets import (Banner, Emblem, PasswordField, StrengthMeter, button, icon_button,
                     icon_line_edit, label, set_invalid)

APP_NAME = "Permit Hub"
APP_TAGLINE = "Digital Permit & License Management System"


def _settings():
    return QSettings("PermitHub", "PermitHub")


def _field(caption, widget, hint=None):
    """A label above an input (clearer than a form row on a narrow card)."""
    box = QVBoxLayout()
    box.setSpacing(5)
    cap = label(caption)
    cap.setStyleSheet("font-weight: 650;")
    box.addWidget(cap)
    box.addWidget(widget)
    if hint:
        box.addWidget(label(hint, "hint", wrap=True))
    return box


class RuleList(QWidget):
    """The password checklist: each rule turns green when it is met."""

    def __init__(self):
        super().__init__()
        self._labels = []
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(3)
        self._last = []

    def update_rules(self, rules):
        """rules: [(text, ok)]"""
        self._last = rules
        while len(self._labels) < len(rules):
            lab = QLabel()
            self._labels.append(lab)
            self._column.addWidget(lab)
        for lab, (text, ok) in zip(self._labels, rules):
            lab.setObjectName("ruleOk" if ok else "ruleTodo")
            lab.setText(("✓  " if ok else "○  ") + text)
            lab.style().unpolish(lab)
            lab.style().polish(lab)


# =============================================================================
class LoginForm(QWidget):
    """Username + password. Emits `signedIn(user)` when the account checks out."""

    signedIn = pyqtSignal(object)

    def __init__(self, users):
        super().__init__()
        self.users = users
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(14)
        column.addWidget(label("Sign in", "h1"))
        column.addWidget(label("Enter the username and password you were given.",
                               "muted", wrap=True))
        column.addSpacing(4)

        self.banner = Banner()
        column.addWidget(self.banner)

        self.username = icon_line_edit("e.g. aminata.kamara", "user")
        self.username.setAccessibleName("Username")
        self.username.setMaxLength(40)
        column.addLayout(_field("Username", self.username))

        self.password = PasswordField("Enter your password")
        self.password.setAccessibleName("Password")
        column.addLayout(_field("Password", self.password))
        self.caps = label("Caps Lock is on. Passwords are case-sensitive.", "warnNote")
        self.caps.hide()
        column.addWidget(self.caps)
        self.password.capsLockChanged.connect(self.caps.setVisible)

        self.remember = QCheckBox("Remember my username on this computer")
        column.addWidget(self.remember)

        self.submit_btn = button("Sign in", "primary", self.submit, "arrow-right")
        self.submit_btn.setMinimumHeight(46)
        column.addWidget(self.submit_btn)
        column.addWidget(label("Forgot your password? Ask an Administrator to reset it "
                               "for you.", "hint", wrap=True))

        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.submit)
        self.username.textChanged.connect(lambda _: set_invalid(self.username, False))
        self.password.textChanged.connect(lambda _: set_invalid(self.password, False))

        saved = _settings().value("last_username", "")
        if saved:
            self.username.setText(str(saved))
            self.remember.setChecked(True)

    def reset(self, message=None, level="info"):
        """Called after sign out: clear the password, optionally explain why."""
        self.password.clear()
        self.password.hide_password()
        self.caps.hide()
        self.banner.clear()
        if message:
            self.banner.show_message(message, level)
        (self.password if self.username.text() else self.username).setFocus()

    def submit(self):
        self.banner.clear()
        name, secret = self.username.text(), self.password.text()
        set_invalid(self.username, not name.strip())
        set_invalid(self.password, not secret)
        self.submit_btn.setEnabled(False)
        self.submit_btn.setText("Signing in...")
        QApplication.processEvents()          # paint the busy state before hashing
        try:
            user = self.users.authenticate(name, secret)
        except AuthenticationError as error:
            self.banner.show_message(str(error), "warning" if error.code in
                                     ("locked", "disabled") else "error")
            if error.code == "bad_credentials":
                self.password.clear()
                self.password.setFocus()
            elif error.code == "empty":
                (self.username if not name.strip() else self.password).setFocus()
            return
        except Exception as error:               # e.g. the database went away
            self.banner.show_message(
                f"We could not check your details because of a system problem: {error}. "
                "Please try again in a moment.", "error")
            return
        finally:
            self.submit_btn.setEnabled(True)
            self.submit_btn.setText("Sign in")

        if user.must_change_password:
            dialog = ChangePasswordDialog(self.users, user, forced=True,
                                          current_password=secret, parent=self.window())
            if dialog.exec() != QDialog.DialogCode.Accepted:
                self.reset("You must choose a new password before you can continue.", "info")
                return
        try:
            if self.remember.isChecked():
                _settings().setValue("last_username", user.username)
            else:
                _settings().remove("last_username")
        except Exception:
            pass
        self.password.clear()
        self.password.hide_password()
        self.signedIn.emit(user)


# =============================================================================
class SetupForm(QWidget):
    """First start: nobody has an account yet, so create the first Administrator."""

    signedIn = pyqtSignal(object)

    def __init__(self, users, offline=False):
        super().__init__()
        self.users = users
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        chip = label("FIRST-TIME SETUP", "heroChip")

        def style_chip():
            chip.setStyleSheet(f"background: {theme.c('primary_soft')}; color: {theme.c('primary_text')};"
                               " border-radius: 10px; padding: 3px 10px; font-size: 11px; font-weight: 700;")
        style_chip()
        theme.bind(chip, style_chip)
        column.addWidget(chip, 0, Qt.AlignmentFlag.AlignLeft)
        column.addWidget(label("Welcome! Let's create the Administrator account", "h1", wrap=True))
        column.addWidget(label(
            "Nobody has signed in to the Permit Hub yet. This first account can add "
            "Permit Clerks and Auditors afterwards.", "muted", wrap=True))
        if offline:
            column.addWidget(label(
                "Offline demo mode: accounts are kept in memory and disappear when you "
                "close the program.", "warnNote", wrap=True))
        self.banner = Banner()
        column.addWidget(self.banner)

        self.full_name = icon_line_edit("e.g. Aminata Kamara", "user")
        self.full_name.setMaxLength(60)
        column.addLayout(_field("Full name", self.full_name))
        self.username = icon_line_edit("e.g. aminata.kamara", "key")
        self.username.setMaxLength(30)
        column.addLayout(_field("Username", self.username,
                                "You will use this to sign in. Letters, digits, dot, dash."))
        self.password = PasswordField("Choose a password")
        column.addLayout(_field("Password", self.password))
        self.meter = StrengthMeter()
        self.meter_text = label("", "hint")
        meter_row = QHBoxLayout()
        meter_row.addWidget(self.meter, 1)
        meter_row.addWidget(self.meter_text)
        column.addLayout(meter_row)
        self.rules = RuleList()
        column.addWidget(self.rules)
        self.confirm = PasswordField("Type the password again")
        column.addLayout(_field("Confirm password", self.confirm))
        self.match = label("", "hint")
        column.addWidget(self.match)

        self.submit_btn = button("Create administrator account", "primary", self.submit,
                                 "shield")
        self.submit_btn.setMinimumHeight(46)
        column.addWidget(self.submit_btn)

        self.password.capsLockChanged.connect(
            lambda on: self.banner.show_message("Caps Lock is on.", "warning") if on
            else self.banner.clear())
        for edit in (self.full_name, self.username, self.password, self.confirm):
            edit.textChanged.connect(self.update_feedback)
            edit.returnPressed.connect(self.submit)
        self.update_feedback()

    def update_feedback(self, *_):
        text = self.password.text()
        rules = User.password_rules(text, self.username.text())
        self.rules.update_rules(rules)
        score, name = User.password_strength(text)
        self.meter.set_score(score)
        self.meter_text.setText(name)
        confirm = self.confirm.text()
        if not confirm:
            self.match.setText("")
        elif confirm == text:
            self.match.setText("✓  Passwords match")
            self.match.setObjectName("ruleOk")
        else:
            self.match.setText("The two passwords are not the same yet")
            self.match.setObjectName("ruleTodo")
        self.match.style().unpolish(self.match)
        self.match.style().polish(self.match)
        for edit in (self.full_name, self.username, self.password, self.confirm):
            set_invalid(edit, False)

    def submit(self):
        self.banner.clear()
        ok_name, name_msg = User.is_valid_name_text(self.full_name.text())
        ok_user, user_msg = User.is_valid_username(self.username.text())
        problems = []
        if not ok_name:
            set_invalid(self.full_name, True)
            problems.append(name_msg)
        if not ok_user:
            set_invalid(self.username, True)
            problems.append(user_msg)
        unmet = [t for t, ok in User.password_rules(self.password.text(),
                                                    self.username.text()) if not ok]
        if unmet:
            set_invalid(self.password, True)
            problems.append("The password needs: " + "; ".join(t.lower() for t in unmet) + ".")
        elif self.password.text() != self.confirm.text():
            set_invalid(self.confirm, True)
            problems.append("The two passwords are not the same.")
        if problems:
            self.banner.show_message(problems[0], "error")
            return
        try:
            user = self.users.create_first_admin(
                self.full_name.text(), self.username.text(), self.password.text())
        except Exception as error:
            self.banner.show_message(str(error), "error")
            return
        self.password.clear()
        self.confirm.clear()
        self.signedIn.emit(user)


# =============================================================================
class ChangePasswordDialog(QDialog):
    """Choose a new password. `forced` is used right after an administrator reset:
    the dialog cannot be skipped and does not ask for the temporary password again."""

    def __init__(self, users, user, forced=False, current_password=None, parent=None):
        super().__init__(parent)
        self.users, self.user = users, user
        self.forced = forced
        self._known_current = current_password
        self.setWindowTitle("Choose a new password" if forced else "Change password")
        self.setModal(True)
        self.setMinimumWidth(440)
        column = QVBoxLayout(self)
        column.setContentsMargins(26, 24, 26, 22)
        column.setSpacing(12)
        column.addWidget(label("Choose a new password" if forced else "Change your password",
                               "h2"))
        if forced:
            column.addWidget(label("An Administrator reset your password. Please choose "
                                   "your own before you continue.", "info", wrap=True))
        self.banner = Banner()
        column.addWidget(self.banner)
        self.current = PasswordField("Current password")
        if not forced:
            column.addLayout(_field("Current password", self.current))
        self.new = PasswordField("New password")
        column.addLayout(_field("New password", self.new))
        self.meter = StrengthMeter()
        self.meter_text = label("", "hint")
        meter_row = QHBoxLayout()
        meter_row.addWidget(self.meter, 1)
        meter_row.addWidget(self.meter_text)
        column.addLayout(meter_row)
        self.rules = RuleList()
        column.addWidget(self.rules)
        self.again = PasswordField("Type the new password again")
        column.addLayout(_field("Confirm new password", self.again))
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancel", handler=self.reject))
        row.addWidget(button("Save password", "primary", self.save, "check"))
        column.addLayout(row)
        self.new.textChanged.connect(self.update_feedback)
        self.update_feedback()
        (self.new if forced else self.current).setFocus()

    def update_feedback(self, *_):
        text = self.new.text()
        self.rules.update_rules(User.password_rules(text, self.user.username))
        score, name = User.password_strength(text)
        self.meter.set_score(score)
        self.meter_text.setText(name)

    def save(self):
        self.banner.clear()
        if self.new.text() != self.again.text():
            self.banner.show_message("The two new passwords are not the same.", "error")
            return
        current = self._known_current if self.forced else self.current.text()
        try:
            self.users.change_password(self.user, current, self.new.text())
        except Exception as error:
            self.banner.show_message(str(error), "error")
            return
        self.accept()


# =============================================================================
class AuthWindow(QWidget):
    """Full-window sign-in screen: brand panel on the left, form on the right."""

    authenticated = pyqtSignal(object)

    def __init__(self, users, online, mode_text):
        super().__init__()
        self.setObjectName("authPage")
        self.setWindowTitle(f"{APP_NAME} - Sign in")
        self.resize(1180, 760)
        self.setMinimumSize(900, 640)
        self.users = users
        self.offline = not online

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_brand_panel(), 5)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        top = QHBoxLayout()
        top.setContentsMargins(40, 22, 28, 0)
        top.addStretch()
        self.theme_btn = icon_button("moon", "Switch between light and dark mode",
                                     theme.manager.toggle)
        top.addWidget(self.theme_btn)
        right.addLayout(top)

        # the form sits in a scroll area so a short window never cuts it off
        holder = QWidget()
        holder.setObjectName("authPage")
        holder_layout = QVBoxLayout(holder)
        holder_layout.setContentsMargins(40, 10, 40, 10)
        self.login = LoginForm(users)
        self.setup = SetupForm(users, offline=self.offline)
        self.login.signedIn.connect(self.authenticated)
        self.setup.signedIn.connect(self.authenticated)
        for form in (self.login, self.setup):
            form.setMaximumWidth(420)
            form.setMinimumWidth(340)
        holder_layout.addStretch(1)
        for form in (self.login, self.setup):
            wrap = QHBoxLayout()
            wrap.addStretch()
            wrap.addWidget(form)
            wrap.addStretch()
            holder_layout.addLayout(wrap)
        holder_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(holder)
        right.addWidget(scroll, 1)

        chip = QLabel(("Connected to PostgreSQL" if online else "Offline mode: data is not saved"))
        chip.setObjectName("muted")
        self.status = chip
        self.status_dot = QLabel()
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 6, 0, 22)
        status_row.addStretch()
        status_row.addWidget(self.status_dot)
        status_row.addWidget(chip)
        status_row.addStretch()
        right.addLayout(status_row)
        root.addLayout(right, 5)

        theme.manager.changed.connect(self.apply_theme)
        self.apply_theme()
        self.reset()

    def apply_theme(self, *_):
        self.theme_btn.set_icon_name("sun" if theme.is_dark() else "moon")
        colour = theme.c("success") if not self.offline else theme.c("warning")
        self.status_dot.setPixmap(icons.pixmap("check-circle" if not self.offline else "alert",
                                               colour, 16))

    def _build_brand_panel(self):
        panel = QFrame()
        panel.setObjectName("authBrand")
        column = QVBoxLayout(panel)
        column.setContentsMargins(56, 56, 56, 40)
        column.setSpacing(14)
        column.addWidget(Emblem(58), 0, Qt.AlignmentFlag.AlignLeft)
        column.addSpacing(8)
        column.addWidget(label(APP_NAME, "authBrandTitle"))
        column.addWidget(label(APP_TAGLINE, "authBrandText", wrap=True))
        column.addSpacing(26)
        column.addWidget(label("Apply, review and track licences and permits in one "
                               "secure place.", "authBrandText", wrap=True))
        column.addSpacing(18)
        for icon_name, text in (("shield", "Role-based access for every officer"),
                                ("activity", "Every decision is recorded in the audit trail"),
                                ("calendar", "Renewal reminders before permits expire")):
            row = QHBoxLayout()
            row.setSpacing(12)
            glyph = QLabel()
            glyph.setPixmap(icons.pixmap(icon_name, "#ffffff", 22))
            glyph.setStyleSheet("background: transparent;")
            row.addWidget(glyph)
            row.addWidget(label(text, "authPoint"), 1)
            column.addLayout(row)
        column.addStretch(1)
        column.addWidget(label("PROG211 Object-Oriented Programming 1 • Group project",
                               "authBrandText"))
        return panel

    def reset(self, message=None, level="info"):
        """Show the right form: setup when there are no accounts, otherwise sign in."""
        has_accounts = self.users.has_users()
        self.login.setVisible(has_accounts)
        self.setup.setVisible(not has_accounts)
        if has_accounts:
            self.setWindowTitle(f"{APP_NAME} - Sign in")
            self.login.reset(message, level)
        else:
            self.setWindowTitle(f"{APP_NAME} - First-time setup")
            self.setup.full_name.setFocus()
