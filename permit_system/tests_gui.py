"""
tests_gui.py
------------
Drives the real screens without showing a window (Qt "offscreen" platform):
sign-in, first-time setup, show/hide password, role-based buttons, delete
confirmation, filters, empty states and light/dark switching. No database needed.

Run:  python -m unittest tests_gui -v
"""

import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QApplication, QLineEdit

import auth
import theme
from auth import User, UserRegistry
from login import AuthWindow
from mainwindow import MainWindow
from models import (Applicant, BusinessPermit, GeneralPermit, LicensingOffice,
                    PermitRegistry)
from widgets import ConfirmDialog

OFFICES = (LicensingOffice("Business Licensing Unit", ("business",)),
           LicensingOffice("Building Control Unit", ("building",)),
           LicensingOffice("General Permits Desk", ("general",)))

app = QApplication.instance() or QApplication([])
app.setStyle("Fusion")
auth.PBKDF2_ITERATIONS = 1000


def fresh_world():
    """Registry with two applicants and permits in several states, plus one user per role."""
    registry = PermitRegistry()
    people = [registry.add_applicant(Applicant.create(n, "+232 76 123456", "Bo"))
              for n in ("Aminata Kamara", "Mohamed Sesay")]
    p1 = registry.add_permit(BusinessPermit.create(people[0].applicant_id, "Kamara Stores"))
    p2 = registry.add_permit(GeneralPermit.create(people[1].applicant_id, "Market stall"))
    p2.change_status("Under Review")
    users = UserRegistry()
    admin = users.create_first_admin("Aminata Kamara", "aminata", "Freetown2026")
    clerk = users.add_user(User.create("sulaiman", "Sulaiman Kargbo", "Permit Clerk", "Clerk2026pass"))
    auditor = users.add_user(User.create("mariama", "Mariama Jalloh", "Auditor", "Audit2026pass"))
    return registry, users, admin, clerk, auditor, (p1, p2)


class LoginScreenTests(unittest.TestCase):
    def setUp(self):
        QSettings("PermitHub", "PermitHub").clear()
        theme.manager.apply("light")
        self._keep = []                      # Qt deletes children of a collected window

    def auth_window(self, users, online=True):
        window = AuthWindow(users, online=online, mode_text="")
        self._keep.append(window)
        return window

    def test_first_start_shows_administrator_setup(self):
        window = self.auth_window(UserRegistry(), online=False)
        self.assertTrue(window.setup.isVisibleTo(window))
        self.assertFalse(window.login.isVisibleTo(window))

    def test_setup_creates_admin_and_signs_in(self):
        users = UserRegistry()
        window = self.auth_window(users)
        got = []
        window.authenticated.connect(got.append)
        form = window.setup
        form.full_name.setText("Aminata Kamara")
        form.username.setText("aminata")
        form.password.setText("Freetown2026")
        form.confirm.setText("Freetown2026")
        form.submit()
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].is_admin)
        self.assertTrue(users.has_users())

    def test_setup_explains_problems(self):
        window = self.auth_window(UserRegistry())
        form = window.setup
        form.full_name.setText("Aminata Kamara")
        form.username.setText("aminata")
        form.password.setText("short")
        form.confirm.setText("short")
        form.submit()
        self.assertTrue(form.banner.isVisibleTo(form))
        self.assertIn("password", form.banner.text.text().lower())
        form.password.setText("Freetown2026")
        form.confirm.setText("Different2026")
        form.submit()
        self.assertIn("not the same", form.banner.text.text())

    def test_password_rules_checklist_updates_live(self):
        form = self.auth_window(UserRegistry()).setup
        form.password.setText("abc")
        ok = [l.objectName() == "ruleOk" for l in form.rules._labels]
        self.assertEqual(ok, [False, True, False, True])       # letter + not-common only
        form.password.setText("Freetown2026")
        self.assertTrue(all(l.objectName() == "ruleOk" for l in form.rules._labels))

    def test_show_hide_password(self):
        users = UserRegistry()
        users.create_first_admin("Aminata Kamara", "aminata", "Freetown2026")
        field = self.auth_window(users).login.password
        self.assertEqual(field.echoMode(), QLineEdit.EchoMode.Password)
        field.toggle_visible()
        self.assertEqual(field.echoMode(), QLineEdit.EchoMode.Normal)
        field.toggle_visible()
        self.assertEqual(field.echoMode(), QLineEdit.EchoMode.Password)

    def test_helpful_sign_in_messages_and_success(self):
        users = UserRegistry()
        users.create_first_admin("Aminata Kamara", "aminata", "Freetown2026")
        window = self.auth_window(users)
        form, got = window.login, []
        window.authenticated.connect(got.append)
        form.username.setText("")
        form.password.setText("")
        form.submit()
        self.assertIn("Enter your username and password", form.banner.text.text())
        form.username.setText("aminata")
        form.password.setText("nope")
        form.submit()
        self.assertIn("incorrect", form.banner.text.text())
        self.assertEqual(form.password.text(), "")             # cleared for a retry
        self.assertEqual(got, [])
        form.password.setText("Freetown2026")
        form.submit()
        self.assertEqual(len(got), 1)

    def test_account_locks_and_says_so(self):
        users = UserRegistry()
        users.create_first_admin("Aminata Kamara", "aminata", "Freetown2026")
        form = self.auth_window(users).login
        for _ in range(5):
            form.username.setText("aminata")
            form.password.setText("nope")
            form.submit()
        self.assertIn("locked", form.banner.text.text())

    def test_remember_username(self):
        users = UserRegistry()
        users.create_first_admin("Aminata Kamara", "aminata", "Freetown2026")
        form = self.auth_window(users).login
        form.username.setText("aminata")
        form.password.setText("Freetown2026")
        form.remember.setChecked(True)
        form.submit()
        again = self.auth_window(users).login
        self.assertEqual(again.username.text(), "aminata")


class MainWindowTests(unittest.TestCase):
    def setUp(self):
        QSettings("PermitHub", "PermitHub").clear()
        theme.manager.apply("light")
        (self.registry, self.users, self.admin, self.clerk, self.auditor,
         self.permits) = fresh_world()

    def window(self, user):
        w = MainWindow(self.registry, OFFICES, "OFFLINE mode", user, self.users)
        self.addCleanup(w.sign_out)
        return w

    def test_each_role_sees_only_its_pages(self):
        self.assertEqual(self.window(self.admin).order,
                         ["dashboard", "permits", "applicants", "activity", "users"])
        self.assertEqual(self.window(self.clerk).order,
                         ["dashboard", "permits", "applicants", "activity"])
        self.assertEqual(self.window(self.auditor).order,
                         ["dashboard", "permits", "applicants", "activity"])

    def test_auditor_has_no_write_buttons(self):
        w = self.window(self.auditor)
        page = w.pages["permits"]
        page.select_permit(self.permits[0].permit_id)         # the action area shows with a selection
        for b in (page.b_review, page.b_approve, page.b_reject, page.b_renew,
                  page.b_edit, page.b_delete):
            self.assertFalse(b.isVisibleTo(page))
        self.assertTrue(page.readonly_note.isVisibleTo(page))
        self.assertFalse(w.quick_new.isVisibleTo(w))
        people = w.pages["applicants"]
        for b in (people.b_add, people.b_edit, people.b_delete, people.b_new_permit):
            self.assertFalse(b.isVisibleTo(people))

    def test_clerk_can_decide_but_not_delete(self):
        w = self.window(self.clerk)
        page = w.pages["permits"]
        page.select_permit(self.permits[0].permit_id)
        self.assertTrue(page.b_approve.isVisibleTo(page))
        self.assertFalse(page.b_delete.isVisibleTo(page))
        self.assertFalse(w.pages["applicants"].b_delete.isVisibleTo(w.pages["applicants"]))

    def test_forbidden_action_is_refused_even_if_called_directly(self):
        w = self.window(self.auditor)
        page = w.pages["permits"]
        page.select_permit(self.permits[1].permit_id)          # Under Review
        page.office_action("approve")
        self.assertEqual(self.permits[1].status, "Under Review")
        page.current_id = self.permits[0].permit_id
        page.delete_permit()
        self.assertIsNotNone(self.registry.get_permit(self.permits[0].permit_id))

    def test_admin_approves_and_audit_names_the_user(self):
        from models import Auditable
        Auditable.current_actor = "aminata"
        try:
            w = self.window(self.admin)
            page = w.pages["permits"]
            page.select_permit(self.permits[1].permit_id)
            page.office_action("approve")
        finally:
            Auditable.current_actor = None
        self.assertEqual(self.permits[1].status, "Approved")
        self.assertEqual(self.registry.recent_activity(1)[0][4], "aminata")

    def test_delete_asks_first_and_cancel_keeps_the_record(self):
        w = self.window(self.admin)
        page = w.pages["permits"]
        pid = self.permits[0].permit_id
        page.select_permit(pid)
        with mock.patch.object(ConfirmDialog, "ask", return_value=False) as ask:
            page.delete_permit()
        ask.assert_called_once()
        self.assertIn(pid, self.registry)
        with mock.patch.object(ConfirmDialog, "ask", return_value=True):
            page.delete_permit()
        self.assertNotIn(pid, self.registry)

    def test_confirm_dialog_defaults_to_the_safe_choice(self):
        from PyQt6.QtWidgets import QPushButton
        dialog = ConfirmDialog(None, "Delete?", "Sure?")
        defaults = [b.text() for b in dialog.findChildren(QPushButton) if b.isDefault()]
        self.assertEqual(defaults, ["Cancel"])

    def test_cannot_delete_applicant_with_permits(self):
        w = self.window(self.admin)
        page = w.pages["applicants"]
        page.table.selectRow(0)
        with mock.patch.object(ConfirmDialog, "ask", return_value=True) as ask:
            page.delete_applicant()
        # the only dialog shown is the "cannot complete" notice (OK only), never a delete prompt
        self.assertFalse(ask.call_args.kwargs.get("show_cancel", True))
        self.assertEqual(len(self.registry.applicants()), 2)

    def test_dashboard_welcome_alerts_and_shortcuts(self):
        w = self.window(self.admin)
        dash = w.pages["dashboard"]
        dash.refresh()
        self.assertIn("Aminata", dash.hero_title.text())
        self.assertIn("ADMINISTRATOR", dash.hero_role.text())
        self.assertIn("waiting for a decision", dash.hero_text.text())
        self.assertEqual(w.bell.count, len(self.registry.alerts()))
        self.assertGreater(w.bell.count, 0)
        manage = [b for b in dash.shortcut_buttons if "users" in b.text()][0]
        self.assertTrue(manage.isVisibleTo(dash))
        clerk_dash = self.window(self.clerk).pages["dashboard"]
        self.assertFalse([b for b in clerk_dash.shortcut_buttons if "users" in b.text()][0]
                         .isVisibleTo(clerk_dash))

    def test_shortcut_opens_filtered_permits(self):
        w = self.window(self.admin)
        w.open_permits(status="__pending__")
        page = w.pages["permits"]
        self.assertEqual(w.stack.currentWidget(), page)
        self.assertEqual({p.permit_id for p in page._shown},
                         {p.permit_id for p in self.permits})
        w.open_permits(status="Under Review")
        self.assertEqual([p.permit_id for p in page._shown], [self.permits[1].permit_id])
        self.assertTrue(page.clear_btn.isVisibleTo(page))

    def test_empty_states(self):
        w = self.window(self.admin)
        page = w.pages["permits"]
        page.search.setText("zzzzzz")
        self.assertIs(page.stack.currentWidget(), page.stack.empty)
        self.assertIn("No permits match", page.stack.empty.title.text())
        page.clear_filters()
        self.assertIs(page.stack.currentWidget(), page.table)
        empty = PermitRegistry()
        w2 = MainWindow(empty, OFFICES, "OFFLINE mode", self.admin, self.users)
        self.addCleanup(w2.sign_out)
        self.assertIn("No permit applications yet", w2.pages["permits"].stack.empty.title.text())
        self.assertIn("No applicants registered yet", w2.pages["applicants"].stack.empty.title.text())

    def test_success_message_toast(self):
        w = self.window(self.admin)
        w.show_message("Saved.")
        self.assertEqual(w.toast.text.text(), "Saved.")
        self.assertTrue(w.toast.isVisibleTo(w))

    def test_theme_switch_changes_colours_everywhere(self):
        w = self.window(self.admin)
        light = app.styleSheet()
        theme.manager.toggle()
        self.assertTrue(theme.is_dark())
        self.assertNotEqual(app.styleSheet(), light)
        self.assertIn(theme.DARK["surface"], app.styleSheet())
        w.pages["dashboard"].refresh()                       # charts and pills redraw without error
        w.go_to("permits")
        self.assertEqual(QSettings("PermitHub", "PermitHub").value("theme"), "dark")
        theme.manager.toggle()
        self.assertFalse(theme.is_dark())

    def test_users_page_admin_actions_and_guards(self):
        w = self.window(self.admin)
        page = w.pages["users"]
        for row in range(page.table.rowCount()):             # select myself
            if page.table.item(row, 0).data(0x0100) == self.admin.user_id:
                page.table.selectRow(row)
        self.assertFalse(page.b_delete.isEnabled())          # cannot delete yourself
        page.search.setText("sulaiman")
        self.assertEqual(page.table.rowCount(), 1)
        page.search.setText("nobody-here")
        self.assertIn("No users match", page.stack.empty.title.text())

    def test_sign_out_signal(self):
        w = self.window(self.admin)
        seen = []
        w.signedOut.connect(seen.append)
        w.sign_out("bye")
        self.assertEqual(seen, ["bye"])


if __name__ == "__main__":
    unittest.main()
