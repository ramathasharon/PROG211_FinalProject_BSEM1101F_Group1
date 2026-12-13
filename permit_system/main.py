"""
main.py
-------
Entry point:  python main.py

Flow:  connect to PostgreSQL  ->  sign-in screen (or first-time Administrator setup
when no accounts exist)  ->  main window  ->  sign out returns to the sign-in screen.

If the database is not reachable, the user may continue in OFFLINE mode (records
and accounts live in memory only) so the program can still be demonstrated.
"""

import logging
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox

import theme
from auth import Session, UserRegistry
from database import Database, config_from_env
from login import AuthWindow
from mainwindow import MainWindow
from models import Auditable, LicensingOffice, PermitRegistry

OFFLINE_OFFICES = (
    LicensingOffice("Business Licensing Unit", ("business",)),
    LicensingOffice("Building Control Unit", ("building",)),
    LicensingOffice("General Permits Desk", ("general",)),
)


class PermitHubApp:
    """Owns the data and swaps between the sign-in screen and the main window."""

    def __init__(self, registry, users, offices, mode, db=None):
        self.registry, self.users, self.offices, self.mode, self.db = (
            registry, users, offices, mode, db)
        self.online = db is not None
        self.window = None
        self.auth = AuthWindow(users, self.online, mode)
        self.auth.authenticated.connect(self.start_session)

    def show_auth(self, message=None, level="info"):
        self.auth.reset(message, level)
        self.auth.show()
        self.auth.raise_()
        self.auth.activateWindow()

    def start_session(self, user):
        Auditable.current_actor = user.username          # in-memory audit lines
        if self.db is not None:
            self.db.set_actor(user.username)             # database audit trigger
        self.auth.hide()
        self.window = MainWindow(self.registry, self.offices, self.mode, user, self.users)
        self.window.signedOut.connect(self.end_session)
        self.window.show()

    def end_session(self, reason=""):
        Auditable.current_actor = None
        if self.db is not None:
            try:
                self.db.set_actor("")
            except Exception:
                pass
        if self.window is not None:
            self.window.hide()
            self.window.deleteLater()
            self.window = None
        self.show_auth(reason or "You have been signed out.", "info")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(name)s  %(message)s",
                        datefmt="%H:%M:%S")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")   # same look on every operating system
    theme.manager.apply()    # saved choice, or the operating system's light / dark setting
    db = None
    try:
        db = Database(**config_from_env())
        db.create_tables()
        registry = PermitRegistry(db)
        registry.load()
        users = UserRegistry(db)
        users.load()
        offices = db.fetch_offices()
        mode = "Connected to PostgreSQL"
    except Exception as error:
        db = None
        answer = QMessageBox.question(
            None, "Database unavailable",
            f"Could not connect to PostgreSQL:\n{error}\n\n"
            "Continue in offline mode? (nothing will be saved)")
        if answer != QMessageBox.StandardButton.Yes:
            return 1
        registry = PermitRegistry()
        users = UserRegistry()
        offices = OFFLINE_OFFICES
        mode = "OFFLINE mode - data is not saved"

    hub = PermitHubApp(registry, users, offices, mode, db)
    hub.show_auth()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
