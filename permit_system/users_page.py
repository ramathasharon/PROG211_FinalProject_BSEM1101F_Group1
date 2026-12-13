"""
users_page.py
-------------
User management (Administrator only): add, edit, deactivate, unlock, reset the
password of, and delete accounts, plus a plain table of what each role may do.
The rules (last administrator, no self-delete ...) are in auth.UserRegistry; this
file only collects input and shows the result.
"""

from datetime import datetime

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QScrollArea, QVBoxLayout, QWidget,
)

import icons
import theme
from auth import (CAPABILITIES, ROLE_PERMISSIONS, ROLE_SUMMARY, ROLES, User,
                  generate_password)
from gui import BasePage
from widgets import (Banner, Card, ConfirmDialog, PasswordField, PillDelegate,
                     StrengthMeter, TableStack, button, divider, enable_header_sorting,
                     icon_line_edit, label, make_table, pill_style, set_invalid)
from login import RuleList, _field
from PyQt6.QtWidgets import QLineEdit


def account_state(user):
    """'Locked', 'Inactive' or 'Active' (shown as a coloured pill)."""
    if not user.active:
        return "Inactive"
    return "Locked" if user.is_locked() else "Active"


class PasswordPair(QWidget):
    """Password + confirmation + strength + checklist + a Generate button.
    Used for a new account and for an administrator reset."""

    def __init__(self, username_getter=lambda: ""):
        super().__init__()
        self._username = username_getter
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        self.password = PasswordField("Temporary password", leading_icon=False)
        self.generate = button("Generate", "flat", self.fill_generated, "key",
                               "Create a random password that meets the rules")
        head = QHBoxLayout()
        head.addWidget(label("Temporary password"), 1)
        head.addWidget(self.generate)
        column.addLayout(head)
        column.addWidget(self.password)
        meter_row = QHBoxLayout()
        self.meter = StrengthMeter()
        self.meter_text = label("", "hint")
        meter_row.addWidget(self.meter, 1)
        meter_row.addWidget(self.meter_text)
        column.addLayout(meter_row)
        self.rules = RuleList()
        column.addWidget(self.rules)
        column.addWidget(label("Confirm password"))
        self.confirm = PasswordField("Type it again", leading_icon=False)
        column.addWidget(self.confirm)
        self.password.textChanged.connect(self.update_feedback)
        self.update_feedback()

    def fill_generated(self):
        text = generate_password()
        self.password.setText(text)
        self.confirm.setText(text)
        for field in (self.password, self.confirm):
            if field.echoMode() == QLineEdit.EchoMode.Password:
                field.toggle_visible()        # show it so the administrator can pass it on

    def update_feedback(self, *_):
        text = self.password.text()
        self.rules.update_rules(User.password_rules(text, self._username()))
        score, name = User.password_strength(text)
        self.meter.set_score(score)
        self.meter_text.setText(name)

    def value(self):
        """The password, or raise ValueError with a sentence for the banner."""
        if self.password.text() != self.confirm.text():
            raise ValueError("The two passwords are not the same.")
        User.check_policy(self.password.text(), self._username())
        return self.password.text()


class UserDialog(QDialog):
    """Add a new user, or edit an existing one."""

    def __init__(self, users, session, parent=None, user=None):
        super().__init__(parent)
        self.users, self.session, self.user = users, session, user
        self.saved = None
        self.editing = user is not None
        self.setWindowTitle("Edit user" if self.editing else "Add user")
        self.setMinimumWidth(480)
        column = QVBoxLayout(self)
        column.setContentsMargins(28, 24, 28, 22)
        column.setSpacing(12)
        column.addWidget(label("Edit user" if self.editing else "Add a new user", "h2"))
        self.banner = Banner()
        column.addWidget(self.banner)

        self.full_name = icon_line_edit("e.g. Mariama Jalloh", "user")
        self.full_name.setMaxLength(60)
        column.addLayout(_field("Full name", self.full_name))
        self.username = icon_line_edit("e.g. mariama.jalloh", "key")
        self.username.setMaxLength(30)
        column.addLayout(_field("Username", self.username,
                                None if self.editing else
                                "Used to sign in. Cannot be changed later."))
        self.role = QComboBox()
        self.role.addItems(ROLES)
        self.role_note = label("", "info", wrap=True)
        column.addLayout(_field("Role", self.role))
        column.addWidget(self.role_note)
        self.role.currentTextChanged.connect(self.show_role_note)
        self.show_role_note(self.role.currentText())

        self.active = QCheckBox("Account is active (can sign in)")
        self.active.setChecked(True)
        self.must_change = QCheckBox("Ask for a new password at first sign-in")
        self.must_change.setChecked(True)
        self.pair = PasswordPair(lambda: self.username.text())
        if self.editing:
            self.full_name.setText(user.full_name)
            self.username.setText(user.username)
            self.username.setReadOnly(True)
            self.role.setCurrentText(user.role)
            self.active.setChecked(user.active)
            column.addWidget(self.active)
            self.pair.hide()
            self.must_change.hide()
            if user == session.user:
                self.role.setEnabled(False)
                self.active.setEnabled(False)
                column.addWidget(label("You cannot change your own role or deactivate "
                                       "yourself. Ask another Administrator.", "hint", wrap=True))
        else:
            column.addWidget(divider())
            column.addWidget(self.pair)
            column.addWidget(self.must_change)

        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancel", handler=self.reject))
        row.addWidget(button("Save changes" if self.editing else "Create account",
                             "primary", self.save, "check"))
        column.addLayout(row)
        self.full_name.setFocus()

    def show_role_note(self, role):
        self.role_note.setText(ROLE_SUMMARY.get(role, ""))

    def save(self):
        self.banner.clear()
        try:
            if self.editing:
                self.users.edit_user(self.user, self.full_name.text(), self.role.currentText(),
                                     self.active.isChecked(), acting_user=self.session.user)
                self.saved = self.user
            else:
                set_invalid(self.username, False)
                password = self.pair.value()
                user = User.create(self.username.text(), self.full_name.text(),
                                   self.role.currentText(), password,
                                   self.must_change.isChecked())
                try:
                    self.users.add_user(user)
                except Exception:
                    User.release_id(user.user_id)
                    raise
                self.saved = user
        except Exception as error:
            self.banner.show_message(str(error))
            return
        self.accept()


class ResetPasswordDialog(QDialog):
    """Administrator sets a temporary password; the user must replace it."""

    def __init__(self, users, user, parent=None):
        super().__init__(parent)
        self.users, self.user = users, user
        self.setWindowTitle("Reset password")
        self.setMinimumWidth(460)
        column = QVBoxLayout(self)
        column.setContentsMargins(28, 24, 28, 22)
        column.setSpacing(12)
        column.addWidget(label(f"Reset password for {user.full_name}", "h2", wrap=True))
        column.addWidget(label("Choose a temporary password and give it to the person "
                               "privately. They will be asked to choose their own the next "
                               "time they sign in.", "muted", wrap=True))
        self.banner = Banner()
        column.addWidget(self.banner)
        self.pair = PasswordPair(lambda: user.username)
        column.addWidget(self.pair)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(button("Cancel", handler=self.reject))
        row.addWidget(button("Reset password", "primary", self.save, "key"))
        column.addLayout(row)

    def save(self):
        try:
            self.users.reset_password(self.user, self.pair.value())
        except Exception as error:
            self.banner.show_message(str(error))
            return
        self.accept()


# =============================================================================
class UsersPage(BasePage):
    TITLE = "Users"
    SUBTITLE = "Accounts, roles and what each role is allowed to do"
    COLUMNS = ("Username", "Full name", "Role", "Status", "Last sign-in")

    def __init__(self, registry, notify, session, users):
        super().__init__(registry, notify, session)
        self.users = users
        self.current_id = None
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(16)

        left = QVBoxLayout()
        left.setSpacing(12)
        bar = QHBoxLayout()
        bar.setSpacing(10)
        self.search = icon_line_edit("Search by name or username...", "search")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh)
        self.role_filter = QComboBox()
        self.role_filter.addItem("All roles", None)
        for role in ROLES:
            self.role_filter.addItem(role, role)
        self.role_filter.currentIndexChanged.connect(self.refresh)
        self.state_filter = QComboBox()
        self.state_filter.addItem("Any status", None)
        for state in ("Active", "Inactive", "Locked"):
            self.state_filter.addItem(state, state)
        self.state_filter.currentIndexChanged.connect(self.refresh)
        self.clear_btn = button("Clear filters", "flat", self.clear_filters, "x")
        self.clear_btn.hide()
        self.b_add = button("Add user", "primary", self.add_user, "user-plus")
        for w in (self.search,):
            bar.addWidget(w, 1)
        for w in (self.role_filter, self.state_filter, self.clear_btn, self.b_add):
            bar.addWidget(w)
        left.addLayout(bar)
        self.table = make_table(self.COLUMNS, 1)
        enable_header_sorting(self.table, self.COLUMNS, self.refresh)
        self.table.setItemDelegateForColumn(2, PillDelegate(self.table))
        self.table.setItemDelegateForColumn(3, PillDelegate(self.table))
        self.table.itemSelectionChanged.connect(self.on_selection)
        self.table.doubleClicked.connect(lambda _: self.edit_user())
        self.stack = TableStack(self.table)
        left.addWidget(self.stack, 1)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        left.addWidget(self.summary)
        root.addLayout(left, 1)
        root.addWidget(self._build_side())
        self.refresh()

    # ---- right-hand side: selected user + role table ---------------------------
    def _build_side(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(372)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        host = QWidget()
        host.setObjectName("sideHost")
        host.setStyleSheet("QWidget#sideHost { background: transparent; }")
        column = QVBoxLayout(host)
        column.setContentsMargins(0, 0, 8, 8)
        column.setSpacing(14)

        self.detail = Card()
        dl = QVBoxLayout(self.detail)
        dl.setContentsMargins(20, 16, 20, 16)
        dl.setSpacing(8)
        self.d_empty = label("Select a user to see their details and actions.", "muted",
                             wrap=True)
        dl.addWidget(self.d_empty)
        self.d_body = QWidget()
        bl = QVBoxLayout(self.d_body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(8)
        head = QHBoxLayout()
        self.d_name = label("", "h2", wrap=True)
        self.d_pill = QLabel()
        head.addWidget(self.d_name, 1)
        head.addWidget(self.d_pill, 0, Qt.AlignmentFlag.AlignTop)
        bl.addLayout(head)
        self.d_role = label("", "muted", wrap=True)
        bl.addWidget(self.d_role)
        self.d_notice = label("", "warnNote", wrap=True)
        bl.addWidget(self.d_notice)
        grid = QGridLayout()
        grid.setVerticalSpacing(5)
        self.d_fields = {}
        for r, name in enumerate(("Username", "Created", "Last sign-in")):
            grid.addWidget(label(name, "fieldName"), r, 0)
            value = label("-", "fieldValue", wrap=True)
            grid.addWidget(value, r, 1)
            self.d_fields[name] = value
        grid.setColumnStretch(1, 1)
        bl.addLayout(grid)
        buttons = QGridLayout()
        buttons.setSpacing(8)
        self.b_edit = button("Edit", None, self.edit_user, "edit")
        self.b_reset = button("Reset password", None, self.reset_password, "key")
        self.b_unlock = button("Unlock", None, self.unlock_user, "unlock")
        self.b_delete = button("Delete", "ghostDanger", self.delete_user, "trash")
        buttons.addWidget(self.b_edit, 0, 0)
        buttons.addWidget(self.b_reset, 0, 1)
        buttons.addWidget(self.b_unlock, 1, 0)
        buttons.addWidget(self.b_delete, 1, 1)
        bl.addLayout(buttons)
        dl.addWidget(self.d_body)
        self.d_body.hide()
        column.addWidget(self.detail)

        matrix = Card()
        ml = QVBoxLayout(matrix)
        ml.setContentsMargins(20, 16, 20, 16)
        ml.setSpacing(8)
        ml.addWidget(label("What each role can do", "cardTitle"))
        self.matrix_grid = QGridLayout()
        self.matrix_grid.setHorizontalSpacing(8)
        self.matrix_grid.setVerticalSpacing(7)
        ml.addLayout(self.matrix_grid)
        column.addWidget(matrix)
        column.addStretch(1)
        scroll.setWidget(host)
        self.build_matrix()
        return scroll

    def build_matrix(self):
        grid = self.matrix_grid
        while grid.count():
            item = grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)      # gone immediately, never painted twice
                widget.deleteLater()
        short = {"Administrator": "Admin", "Permit Clerk": "Clerk", "Auditor": "Auditor"}
        for col, role in enumerate(ROLES, start=1):
            grid.setColumnMinimumWidth(col, 58)
            head = QLabel(short[role])
            head.setStyleSheet("QLabel { " + pill_style(role) + " padding: 3px 6px; }")
            head.setToolTip(role)
            head.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(head, 0, col)
        for row, (text, permissions) in enumerate(CAPABILITIES, start=1):
            grid.addWidget(label(text, wrap=True), row, 0)
            for col, role in enumerate(ROLES, start=1):
                allowed = all(p in ROLE_PERMISSIONS[role] for p in permissions)
                mark = QLabel()
                mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
                if allowed:
                    mark.setPixmap(icons.pixmap("check-circle", theme.c("success"), 20))
                    mark.setToolTip(f"{role}: allowed")
                else:
                    mark.setText("–")
                    mark.setObjectName("faint")
                    mark.setToolTip(f"{role}: not allowed")
                grid.addWidget(mark, row, col)
        grid.setColumnStretch(0, 1)

    def apply_theme(self, *_):
        if hasattr(self, "matrix_grid"):
            self.build_matrix()
            self.show_detail(self.current_id)
            self.refresh()

    # ---- list --------------------------------------------------------------------
    def filters_active(self):
        return bool(self.search.text().strip() or self.role_filter.currentData()
                    or self.state_filter.currentData())

    def clear_filters(self):
        for box in (self.role_filter, self.state_filter):
            box.blockSignals(True)
            box.setCurrentIndex(0)
            box.blockSignals(False)
        self.search.clear()
        self.refresh()

    def refresh(self):
        keep = self.current_id
        needle = self.search.text().strip().lower()
        role = self.role_filter.currentData()
        state = self.state_filter.currentData()
        people = [u for u in self.users.users()
                  if (not role or u.role == role) and (not state or account_state(u) == state)
                  and (not needle or needle in f"{u.username} {u.full_name}".lower())]
        keys = (lambda u: u.username, lambda u: u.full_name.lower(),
                lambda u: ROLES.index(u.role), lambda u: account_state(u),
                lambda u: u.last_login or datetime.min)
        people.sort(key=keys[self.table.sort_col], reverse=not self.table.sort_asc)
        self.clear_btn.setVisible(self.filters_active())
        self.table.blockSignals(True)
        self.table.setRowCount(len(people))
        for row, u in enumerate(people):
            you = "  (you)" if u == self.session.user else ""
            last = u.last_login.strftime("%Y-%m-%d %H:%M") if u.last_login else "Never"
            self.fill_row(self.table, row, (u.username + you, u.full_name, u.role,
                                            account_state(u), last))
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, u.user_id)
            self.table.item(row, 0).setFont(self.bold(self.table.item(row, 0)))
        self.table.blockSignals(False)
        total = len(self.users)
        admins = len(self.users.active_admins())
        self.summary.setText(f"{len(people)} of {total} accounts • "
                             f"{admins} active administrator{'s' if admins != 1 else ''}")
        if people:
            self.stack.show_rows()
        else:
            self.stack.show_empty("users", "No users match your search",
                                  "Try a different word, or remove the filters.",
                                  "Clear filters", self.clear_filters, "x")
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) == keep:
                self.table.selectRow(row)
                break
        else:
            self.current_id = None
        self.show_detail(self.current_id)

    def on_selection(self):
        row = self.table.currentRow()
        self.current_id = (self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
                           if row >= 0 else None)
        self.show_detail(self.current_id)

    def selected(self):
        return self.users.get(self.current_id) if self.current_id else None

    def show_detail(self, user_id):
        user = self.users.get(user_id) if user_id else None
        self.d_empty.setVisible(user is None)
        self.d_body.setVisible(user is not None)
        if user is None:
            return
        state = account_state(user)
        self.d_name.setText(user.full_name)
        self.d_pill.setText(state)
        self.d_pill.setStyleSheet(pill_style(state))
        self.d_role.setText(f"{user.role}: {ROLE_SUMMARY[user.role]}")
        self.d_fields["Username"].setText(user.username)
        self.d_fields["Created"].setText(user.created_at.strftime("%Y-%m-%d"))
        self.d_fields["Last sign-in"].setText(
            user.last_login.strftime("%Y-%m-%d %H:%M") if user.last_login else "Never")
        notice = ""
        if user.is_locked():
            notice = (f"Locked after too many wrong passwords. It unlocks by itself in "
                      f"{user.minutes_locked()} minute(s), or press Unlock.")
        elif user.must_change_password:
            notice = "Has a temporary password and must choose a new one at the next sign-in."
        self.d_notice.setText(notice)
        self.d_notice.setVisible(bool(notice))
        me = user == self.session.user
        self.b_unlock.setEnabled(user.is_locked() or user.failed_attempts > 0)
        self.b_delete.setEnabled(not me)
        self.b_delete.setToolTip("You cannot delete the account you are signed in with."
                                 if me else "")

    # ---- actions --------------------------------------------------------------------
    def add_user(self):
        if not self.guard("users.manage"):
            return
        dialog = UserDialog(self.users, self.session, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.current_id = dialog.saved.user_id
            self.refresh()
            self.data_changed.emit()
            self.notify(f"Created the account for {dialog.saved.full_name} "
                        f"({dialog.saved.role}).")

    def edit_user(self):
        user = self.selected()
        if user is None or not self.guard("users.manage"):
            return
        dialog = UserDialog(self.users, self.session, self.window(), user)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.data_changed.emit()
            self.notify(f"Updated {user.full_name}.")

    def reset_password(self):
        user = self.selected()
        if user is None or not self.guard("users.manage"):
            return
        dialog = ResetPasswordDialog(self.users, user, self.window())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh()
            self.notify(f"Temporary password set for {user.full_name}. "
                        "They will choose a new one at the next sign-in.")

    def unlock_user(self):
        user = self.selected()
        if user is None or not self.guard("users.manage"):
            return
        try:
            self.users.unlock(user)
        except Exception as error:
            self.error(str(error))
            return
        self.refresh()
        self.notify(f"Unlocked {user.full_name}.")

    def delete_user(self):
        user = self.selected()
        if user is None or not self.guard("users.manage"):
            return
        detail = (f"<b>{user.full_name}</b> ({user.username})<br>{user.role}<br><br>"
                  "They will no longer be able to sign in. Their past actions stay in the "
                  "activity trail. To keep the account but stop access, edit it and "
                  "turn off <i>Account is active</i> instead.")
        if not ConfirmDialog.ask(self.window(), "Delete this user?",
                                 "This cannot be undone.", detail, "Delete user"):
            return
        try:
            self.users.delete_user(user.user_id, acting_user=self.session.user)
        except Exception as error:
            self.error(str(error))
            return
        self.current_id = None
        self.refresh()
        self.data_changed.emit()
        self.notify(f"Deleted the account of {user.full_name}.")
