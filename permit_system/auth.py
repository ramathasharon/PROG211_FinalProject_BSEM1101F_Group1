"""
auth.py
-------
Accounts, roles and permissions for the Permit Hub.

OOP concepts used here (same style as models.py)
  * Inheritance ............ User extends Record (so it gets an ID, __eq__, __lt__ ...)
  * Encapsulation .......... the password hash is private; only check_password() and
                             set_password() touch it, and it never appears in to_dict()
  * Custom exceptions ...... AuthenticationError, PermissionDeniedError (PermitError family)
  * Static methods ......... User.is_valid_username(), User.password_rules()
  * Separation of concerns . UserRegistry holds the sign-in / user-management logic;
                             the GUI only shows its results

Security notes
  * Passwords are never stored. Only a salted PBKDF2-HMAC-SHA256 hash is kept
    (Python standard library, no extra package).
  * Five wrong passwords lock the account for five minutes.
  * Checking an unknown username takes as long as checking a known one, so the
    response time does not reveal which usernames exist.
"""

import base64
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta

from models import (Applicant, NotFoundError, PermitError, Record,
                    RuleViolationError, ValidationError)

# =============================================================================
# Roles and permissions
# =============================================================================
ROLES = ("Administrator", "Permit Clerk", "Auditor")

ROLE_SUMMARY = {
    "Administrator": "Full access, including user accounts and deleting records.",
    "Permit Clerk": "Front-desk work: register applicants, file and decide permits.",
    "Auditor": "Read-only access to permits, applicants and the activity trail.",
}

# Every action the program can guard, with a plain-English name.
PERMISSIONS = {
    "permits.view": "View permits",
    "permits.create": "Submit permit applications",
    "permits.edit": "Edit permit details",
    "permits.decide": "Review, approve, reject and renew permits",
    "permits.export": "Export permit lists to CSV",
    "permits.delete": "Delete permits",
    "applicants.view": "View applicants",
    "applicants.manage": "Register and edit applicants",
    "applicants.delete": "Delete applicants",
    "activity.view": "View the activity (audit) trail",
    "users.manage": "Manage user accounts",
}

_VIEW = ("permits.view", "applicants.view", "activity.view", "permits.export")
_CLERK = _VIEW + ("permits.create", "permits.edit", "permits.decide",
                  "applicants.manage")

# Dictionary of frozensets: role -> everything that role may do (the single
# place to change when a role's rights change).
ROLE_PERMISSIONS = {
    "Administrator": frozenset(PERMISSIONS),
    "Permit Clerk": frozenset(_CLERK),
    "Auditor": frozenset(_VIEW),
}

# Rows of the "who can do what" table shown on the Users page.
CAPABILITIES = (
    ("View permits, applicants and the dashboard", ("permits.view", "applicants.view")),
    ("View the activity (audit) trail", ("activity.view",)),
    ("Export permit lists to CSV", ("permits.export",)),
    ("Register and edit applicants", ("applicants.manage",)),
    ("Submit and edit permit applications", ("permits.create", "permits.edit")),
    ("Review, approve, reject and renew permits", ("permits.decide",)),
    ("Delete permits and applicants", ("permits.delete", "applicants.delete")),
    ("Manage user accounts", ("users.manage",)),
)

MAX_FAILED_ATTEMPTS = 5
LOCK_MINUTES = 5
PBKDF2_ITERATIONS = 600_000          # OWASP 2023 guidance for PBKDF2-HMAC-SHA256
MIN_PASSWORD_LENGTH = 8
COMMON_PASSWORDS = frozenset((
    "password", "password1", "password123", "12345678", "123456789", "1234567890",
    "qwerty123", "qwertyuiop", "admin123", "letmein123", "welcome1", "welcome123",
    "iloveyou1", "abc12345", "sierraleone1",
))


# =============================================================================
# Exceptions
# =============================================================================
class AuthenticationError(PermitError):
    """Sign-in refused. `code` lets the screen react (empty, bad_credentials,
    locked, disabled)."""

    def __init__(self, message, code="bad_credentials"):
        super().__init__(message)
        self.code = code


class PermissionDeniedError(PermitError):
    """The signed-in user's role does not allow this action."""


# =============================================================================
# Password hashing (standard library only)
# =============================================================================
def hash_password(plain, iterations=None):
    """Return 'pbkdf2_sha256$<iterations>$<salt>$<hash>' (all text, safe to store)."""
    iterations = iterations or PBKDF2_ITERATIONS
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256${}${}${}".format(
        iterations, base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(plain, stored):
    """True when `plain` matches the stored hash (constant-time comparison)."""
    try:
        scheme, iterations, salt, digest = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        expected = base64.b64decode(digest)
        actual = hashlib.pbkdf2_hmac("sha256", plain.encode("utf-8"),
                                     base64.b64decode(salt), int(iterations))
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(actual, expected)


def generate_password(length=12):
    """A random temporary password that always satisfies the policy.
    Look-alike characters (0/O, 1/l/I) are left out so it can be read out loud."""
    letters = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"
    digits = "23456789"
    while True:
        text = "".join(secrets.choice(letters + digits) for _ in range(length))
        if any(ch in digits for ch in text) and any(ch in letters for ch in text):
            return text


_DUMMY_HASH = hash_password("not-a-real-password", iterations=PBKDF2_ITERATIONS)


# =============================================================================
# User
# =============================================================================
class User(Record):
    """A person who signs in to the Permit Hub."""

    PREFIX = "USR"

    def __init__(self, user_id, username, full_name, role, password_hash,
                 active=True, must_change_password=False, failed_attempts=0,
                 locked_until=None, last_login=None, created_at=None):
        super().__init__(user_id)
        self._username = None
        self._full_name = None
        self._role = None
        self._password_hash = password_hash       # private: never shown or exported
        self.active = active
        self.must_change_password = must_change_password
        self.failed_attempts = failed_attempts
        self.locked_until = locked_until
        self.last_login = last_login
        self._created_at = created_at or datetime.now().replace(microsecond=0)
        self.username = username                  # setters validate
        self.full_name = full_name
        self.role = role

    # ---- encapsulated attributes -------------------------------------------
    @property
    def user_id(self):
        return self._record_id

    @property
    def username(self):
        return self._username

    @username.setter
    def username(self, value):
        valid, message = User.is_valid_username(value)
        if not valid:
            raise ValidationError(message)
        self._username = value.strip().lower()

    @property
    def full_name(self):
        return self._full_name

    @full_name.setter
    def full_name(self, value):
        valid, message = Applicant.is_valid_name(value)
        if not valid:
            raise ValidationError(message)
        self._full_name = " ".join(value.split())

    @property
    def role(self):
        return self._role

    @role.setter
    def role(self, value):
        if value not in ROLES:
            raise ValidationError("Please choose a role.")
        self._role = value

    @property
    def created_at(self):
        return self._created_at

    @property
    def password_hash(self):
        return self._password_hash

    @property
    def is_admin(self):
        return self._role == "Administrator"

    @property
    def initials(self):
        parts = self._full_name.split()
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    # ---- permissions -------------------------------------------------------
    def can(self, permission):
        """True when this user's role includes `permission`."""
        return self.active and permission in ROLE_PERMISSIONS[self._role]

    # ---- passwords -----------------------------------------------------------
    @staticmethod
    def is_valid_username(text):
        text = (text or "").strip().lower()
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{2,29}", text):
            return (False, "Username must be 3-30 characters: letters, digits, "
                           "dot, dash or underscore, starting with a letter or digit.")
        return (True, "OK")

    @staticmethod
    def is_valid_name_text(text):
        """Same rule as an applicant's name: (is_valid, message)."""
        return Applicant.is_valid_name(text)

    @staticmethod
    def password_rules(plain, username=""):
        """The password policy as a checklist: [(rule text, satisfied), ...]."""
        plain = plain or ""
        username = (username or "").strip().lower()
        return [
            (f"At least {MIN_PASSWORD_LENGTH} characters", len(plain) >= MIN_PASSWORD_LENGTH),
            ("Contains a letter", bool(re.search(r"[A-Za-z]", plain))),
            ("Contains a number", bool(re.search(r"\d", plain))),
            ("Is not a common password or your username",
             bool(plain) and plain.lower() not in COMMON_PASSWORDS
             and plain.lower() != username),
        ]

    @staticmethod
    def password_strength(plain):
        """(score 0-4, label). 0 = nothing typed. Only a hint for the meter;
        the real gate is password_rules()."""
        plain = plain or ""
        if not plain:
            return (0, "")
        score = sum((len(plain) >= 8, len(plain) >= 12,
                     bool(re.search(r"[a-z]", plain) and re.search(r"[A-Z]", plain)),
                     bool(re.search(r"\d", plain) and re.search(r"[^A-Za-z0-9]", plain))))
        if plain.lower() in COMMON_PASSWORDS or len(plain) < 6:
            score = min(score, 1)
        score = max(score, 1)
        return (score, ("Too weak", "Weak", "Fair", "Good", "Strong")[score])

    @staticmethod
    def check_policy(plain, username=""):
        """Raise ValidationError with the first unmet rule."""
        for text, ok in User.password_rules(plain, username):
            if not ok:
                raise ValidationError(f"The password is not strong enough: {text.lower()}.")

    def set_password(self, plain):
        User.check_policy(plain, self._username)
        self._password_hash = hash_password(plain)

    def check_password(self, plain):
        return verify_password(plain or "", self._password_hash)

    # ---- sign-in bookkeeping -------------------------------------------------
    def is_locked(self, now=None):
        return self.locked_until is not None and self.locked_until > (now or datetime.now())

    def minutes_locked(self, now=None):
        """Whole minutes left on the lock (rounded up, at least 1)."""
        if not self.is_locked(now):
            return 0
        seconds = (self.locked_until - (now or datetime.now())).total_seconds()
        return max(1, -(-int(seconds) // 60))

    def register_failure(self, now=None):
        self.failed_attempts += 1
        if self.failed_attempts >= MAX_FAILED_ATTEMPTS:
            self.locked_until = (now or datetime.now()) + timedelta(minutes=LOCK_MINUTES)

    def register_success(self, now=None):
        self.failed_attempts = 0
        self.locked_until = None
        self.last_login = (now or datetime.now()).replace(microsecond=0)

    def unlock(self):
        self.failed_attempts = 0
        self.locked_until = None

    # ---- factories -------------------------------------------------------------
    @classmethod
    def create(cls, username, full_name, role, password, must_change_password=False):
        """Validate everything first, then take the next ID (no burnt IDs)."""
        User.check_policy(password, username)
        obj = cls("PENDING", username, full_name, role, hash_password(password),
                  must_change_password=must_change_password)
        obj._record_id = cls.next_id()
        return obj

    @classmethod
    def from_row(cls, row):
        return cls(row["user_id"], row["username"], row["full_name"], row["role"],
                   row["password_hash"], row["is_active"], row["must_change_password"],
                   row["failed_attempts"], row["locked_until"], row["last_login"],
                   row["created_at"])

    # ---- Record's abstract methods ---------------------------------------------
    def describe(self):
        return f"[{self.user_id}] {self.full_name} ({self.role})"

    def to_dict(self):
        return {"user_id": self.user_id, "username": self.username,
                "full_name": self.full_name, "role": self.role,
                "active": self.active,
                "last_login": self.last_login.isoformat(sep=" ") if self.last_login else ""}


# =============================================================================
# Session: who is signed in right now
# =============================================================================
class Session:
    """The signed-in user plus permission helpers used by every page."""

    def __init__(self, user):
        self.user = user

    def can(self, permission):
        return self.user.can(permission)

    def require(self, permission):
        """Raise PermissionDeniedError unless the user may do `permission`."""
        if not self.can(permission):
            raise PermissionDeniedError(
                f"Your role ({self.user.role}) is not allowed to "
                f"{PERMISSIONS[permission].lower()}.")


# =============================================================================
# UserRegistry: sign-in and user management (mirrors PermitRegistry)
# =============================================================================
class UserRegistry:
    """Dictionary {user_id: User} kept in step with the database (optional)."""

    def __init__(self, repository=None):
        self._users = {}
        self._repo = repository

    def load(self):
        if self._repo is None:
            return
        self._users = {u.user_id: u for u in self._repo.fetch_users()}
        User.sync_counter(self._users.keys())

    # ---- reading ---------------------------------------------------------------
    def users(self):
        return sorted(self._users.values())

    def get(self, user_id):
        return self._users.get(user_id)

    def find_by_username(self, username):
        wanted = (username or "").strip().lower()
        return next((u for u in self._users.values() if u.username == wanted), None)

    def has_users(self):
        return bool(self._users)

    def active_admins(self):
        return [u for u in self._users.values() if u.is_admin and u.active]

    def __len__(self):
        return len(self._users)

    # ---- internal helpers --------------------------------------------------------
    def _save(self, user):
        if self._repo is not None:
            self._repo.update_user(user)

    def _protect_last_admin(self, user, becomes_admin):
        """An active administrator may only stop being one if another remains."""
        if user.is_admin and user.active and not becomes_admin \
                and len(self.active_admins()) <= 1:
            raise RuleViolationError(
                "There must always be at least one active Administrator.")

    # ---- first-time setup -----------------------------------------------------
    def create_first_admin(self, full_name, username, password):
        if self._users:
            raise RuleViolationError("Setup is already complete. Please sign in.")
        user = User.create(username, full_name, "Administrator", password)
        return self.add_user(user)

    # ---- sign in -------------------------------------------------------------------
    def authenticate(self, username, password, now=None):
        """Return the User for a correct username and password, or raise
        AuthenticationError with a message the login screen can show as it is."""
        now = now or datetime.now()
        username = (username or "").strip().lower()
        if not username and not password:
            raise AuthenticationError("Enter your username and password.", "empty")
        if not username:
            raise AuthenticationError("Enter your username.", "empty")
        if not password:
            raise AuthenticationError("Enter your password.", "empty")

        user = self.find_by_username(username)
        if user is None:
            verify_password(password, _DUMMY_HASH)         # same delay as a real check
            raise AuthenticationError(
                "The username or password is incorrect. Please check them and try again.")
        if user.is_locked(now):
            raise AuthenticationError(
                "This account is locked after too many incorrect attempts. Try again in "
                f"{user.minutes_locked(now)} minute(s), or ask an administrator to unlock it.",
                "locked")
        if not user.check_password(password):
            user.register_failure(now)
            self._save(user)
            if user.is_locked(now):
                raise AuthenticationError(
                    f"Too many incorrect attempts. This account is locked for {LOCK_MINUTES} "
                    "minutes. An administrator can unlock it sooner.", "locked")
            left = MAX_FAILED_ATTEMPTS - user.failed_attempts
            hint = f" {left} attempt(s) left before the account is locked." if left <= 3 else ""
            raise AuthenticationError(
                "The username or password is incorrect. Please check them and try again." + hint)
        if not user.active:
            raise AuthenticationError(
                "This account has been deactivated. Please contact an administrator.",
                "disabled")
        user.register_success(now)
        self._save(user)
        return user

    # ---- user management --------------------------------------------------------
    def add_user(self, user):
        if self.find_by_username(user.username):
            User.release_id(user.user_id)
            raise RuleViolationError(f"The username '{user.username}' is already taken.")
        if self._repo is not None:
            try:
                self._repo.insert_user(user)
            except Exception:
                User.release_id(user.user_id)
                raise
        self._users[user.user_id] = user
        return user

    def edit_user(self, user, full_name, role, active, acting_user=None):
        """Change name, role and active flag; refuses changes that would lock
        everybody out. The user object is restored if anything is refused."""
        if user.user_id not in self._users:
            raise NotFoundError(f"User {user.user_id} does not exist.")
        if acting_user is not None and acting_user == user and (
                role != user.role or not active):
            raise RuleViolationError(
                "You cannot change your own role or deactivate your own account. "
                "Ask another Administrator.")
        self._protect_last_admin(user, becomes_admin=(role == "Administrator" and active))
        backup = (user.full_name, user.role, user.active)
        try:
            user.full_name, user.role, user.active = full_name, role, active
            self._save(user)
        except Exception:
            user._full_name, user._role, user.active = backup
            raise
        return user

    def delete_user(self, user_id, acting_user=None):
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError(f"User {user_id} does not exist.")
        if acting_user is not None and acting_user == user:
            raise RuleViolationError("You cannot delete the account you are signed in with.")
        self._protect_last_admin(user, becomes_admin=False)
        if self._repo is not None:
            self._repo.delete_user(user_id)
        del self._users[user_id]

    def reset_password(self, user, new_password):
        """Administrator sets a temporary password; the user must replace it."""
        User.check_policy(new_password, user.username)
        user._password_hash = hash_password(new_password)
        user.must_change_password = True
        user.unlock()
        self._save(user)

    def change_password(self, user, current, new):
        if not user.check_password(current):
            raise AuthenticationError("Your current password is not correct.", "bad_credentials")
        if user.check_password(new):
            raise ValidationError("Choose a new password that is different from the current one.")
        user.set_password(new)
        user.must_change_password = False
        self._save(user)

    def unlock(self, user):
        user.unlock()
        self._save(user)
