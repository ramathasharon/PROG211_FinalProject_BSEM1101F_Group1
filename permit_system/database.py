"""
database.py
-----------
PostgreSQL layer (psycopg2). Only this file talks to the database, so the
rest of the program never contains SQL.

Connection settings come from environment variables so that no password is
ever written in the source code or pushed to GitHub:

    PGHOST (default localhost)   PGPORT (default 5432)
    PGDATABASE (default permits_db)
    PGUSER (default postgres)    PGPASSWORD (no default)
"""

import functools
import logging
import os
from pathlib import Path

import psycopg2
import psycopg2.extras

from auth import User
from models import Applicant, LicensingOffice, Permit

log = logging.getLogger("permits.db")      # messages go to the console (see main.py)

# Scripts run at start-up, in this order (all safe to repeat). They live in
# db/sql/ together with the sample data; queries and tests are in db/queries, db/tests.
SQL_FOLDER = Path(__file__).with_name("db") / "sql"
SETUP_SCRIPTS = ("01_tables.sql", "02_reference_data.sql", "03_indexes.sql",
                 "04_functions_procedures.sql", "05_triggers.sql", "06_views.sql",
                 "09_users.sql")


class DatabaseError(Exception):
    """A clean, readable database problem (no long PostgreSQL context lines)."""


# Plain-English text for every rule that has a name in sql/01_tables.sql.
# Because each constraint has its own unique name, the database tells us EXACTLY
# which rule was broken and the app can explain it instead of showing SQL text.
FRIENDLY_MESSAGES = {
    "ck_applicants_phone_format": "The phone number is not valid. Use digits, for example +232 76 123456.",
    "ck_applicants_full_name_length": "The name must be between 3 and 60 characters.",
    "ck_applicants_id_format": "The applicant ID must look like APP-001.",
    "fk_applicants_district": "That district does not exist. Choose one from the list.",
    "ck_permits_details_length": "The description must be between 3 and 120 characters.",
    "ck_permits_id_format": "The permit reference must look like PRM-001.",
    "ck_permits_status_values": "That status is not allowed.",
    "ck_permits_expiry_after_issue": "The expiry date cannot be before the issue date.",
    "ck_permits_approved_has_expiry": "An approved permit must have an expiry date.",
    "fk_permits_applicant": "This applicant does not exist, or still has permits and cannot be deleted.",
    "fk_permits_kind": "That permit type does not exist.",
    "fk_permits_office": "That licensing office does not exist.",
    "pk_applicants": "An applicant with this ID already exists.",
    "pk_permits": "A permit with this reference already exists.",
    "uq_app_users_username": "That username is already taken. Choose another one.",
    "pk_app_users": "A user with this ID already exists.",
    "ck_app_users_username_format": "Username must be 3-30 characters: letters, digits, dot, dash or underscore.",
    "ck_app_users_full_name_length": "The name must be between 3 and 60 characters.",
    "ck_app_users_role_values": "That role does not exist.",
}


def translate_errors(method):
    """Decorator: turn psycopg2 errors into DatabaseError with a short message.

    * A broken named rule (CHECK / FOREIGN KEY / PRIMARY KEY) becomes a
      plain-English sentence from FRIENDLY_MESSAGES.
    * A trigger message such as "A Rejected permit cannot become Under Review"
      is shown exactly as the database wrote it.
    """
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except psycopg2.Error as error:
            diag = error.diag
            friendly = FRIENDLY_MESSAGES.get(diag.constraint_name) if diag else None
            message = friendly or (diag.message_primary if diag else None) or str(error)
            log.warning("%s refused: %s [%s]", method.__name__, message,
                        diag.constraint_name if diag and diag.constraint_name else error.pgcode)
            raise DatabaseError(message) from error
    return wrapper


def config_from_env():
    return {
        "host": os.environ.get("PGHOST", "localhost"),
        "port": os.environ.get("PGPORT", "5432"),
        "dbname": os.environ.get("PGDATABASE", "permits_db"),
        "user": os.environ.get("PGUSER", "postgres"),
        "password": os.environ.get("PGPASSWORD", ""),
    }


class Database:
    """Thin wrapper: one connection, one method per database operation.

    Every method uses `with self._conn`, which commits on success and rolls
    back automatically if anything fails (a transaction).
    """

    def __init__(self, **config):
        self._config = config or config_from_env()
        self._conn = psycopg2.connect(connect_timeout=5, **self._config)
        log.info("Connected to %s on %s as %s", self._config.get("dbname"),
                 self._config.get("host"), self._config.get("user"))

    # ---- setup --------------------------------------------------------------
    @translate_errors
    def create_tables(self):
        """Run the setup scripts in db/ (safe to repeat)."""
        with self._conn, self._conn.cursor() as cur:
            for name in SETUP_SCRIPTS:
                cur.execute((SQL_FOLDER / name).read_text(encoding="utf-8"))

    # ---- Applicants: Create / Read / Update / Delete ------------------------
    @translate_errors
    def insert_applicant(self, a):
        sql = """INSERT INTO applicants
                 (applicant_id, full_name, phone, district, date_registered)
                 VALUES (%s,%s,%s,%s,%s)"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (a.applicant_id, a.full_name, a.phone,
                              a.district, a.date_registered))

    @translate_errors
    def fetch_applicants(self):
        with self._conn, self._conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM applicants ORDER BY applicant_id")
            return [Applicant.from_row(row) for row in cur.fetchall()]

    @translate_errors
    def update_applicant(self, a):
        sql = """UPDATE applicants SET full_name=%s, phone=%s, district=%s
                 WHERE applicant_id=%s"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (a.full_name, a.phone, a.district, a.applicant_id))

    @translate_errors
    def delete_applicant(self, applicant_id):
        with self._conn, self._conn.cursor() as cur:
            cur.execute("DELETE FROM applicants WHERE applicant_id=%s",
                        (applicant_id,))

    # ---- Permits: Create / Read / Update / Delete ---------------------------
    @translate_errors
    def insert_permit(self, p):
        sql = """INSERT INTO permits
                 (permit_id, applicant_ref, kind_ref, details, status, office_ref,
                  date_applied, issue_date, expiry_date)
                 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (p.permit_id, p.applicant_id, p.kind, p.details,
                              p.status, self._office_or_none(p),
                              p.date_applied, p.issue_date, p.expiry_date))

    @translate_errors
    def fetch_permits(self):
        with self._conn, self._conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM permits ORDER BY permit_id")
            return [Permit.from_row(row) for row in cur.fetchall()]

    @translate_errors
    def update_permit(self, p):
        sql = """UPDATE permits
                 SET details=%s, status=%s, office_ref=%s,
                     issue_date=%s, expiry_date=%s
                 WHERE permit_id=%s"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (p.details, p.status, self._office_or_none(p),
                              p.issue_date, p.expiry_date, p.permit_id))

    @translate_errors
    def delete_permit(self, permit_id):
        with self._conn, self._conn.cursor() as cur:
            cur.execute("DELETE FROM permits WHERE permit_id=%s", (permit_id,))

    # ---- Offices (read only) -------------------------------------------------
    @translate_errors
    def fetch_offices(self):
        """Offices and the permit kinds they handle (many-to-many junction table)."""
        sql = """SELECT o.office_name, array_agg(opt.handled_kind ORDER BY opt.handled_kind)
                   FROM offices o
                   JOIN office_permit_types opt ON opt.handled_by_office = o.office_name
                  GROUP BY o.office_name ORDER BY o.office_name"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql)
            return [LicensingOffice(name, handles)
                    for name, handles in cur.fetchall()]

    # ---- Users (application accounts) ----------------------------------------
    @translate_errors
    def fetch_users(self):
        with self._conn, self._conn.cursor(
                cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM app_users ORDER BY user_id")
            return [User.from_row(row) for row in cur.fetchall()]

    @translate_errors
    def insert_user(self, u):
        sql = """INSERT INTO app_users
                 (user_id, username, full_name, role, password_hash, is_active,
                  must_change_password, failed_attempts, locked_until, last_login,
                  created_at)
                 VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (u.user_id, u.username, u.full_name, u.role,
                              u.password_hash, u.active, u.must_change_password,
                              u.failed_attempts, u.locked_until, u.last_login,
                              u.created_at))

    @translate_errors
    def update_user(self, u):
        sql = """UPDATE app_users
                 SET full_name=%s, role=%s, password_hash=%s, is_active=%s,
                     must_change_password=%s, failed_attempts=%s, locked_until=%s,
                     last_login=%s
                 WHERE user_id=%s"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (u.full_name, u.role, u.password_hash, u.active,
                              u.must_change_password, u.failed_attempts,
                              u.locked_until, u.last_login, u.user_id))

    @translate_errors
    def delete_user(self, user_id):
        with self._conn, self._conn.cursor() as cur:
            cur.execute("DELETE FROM app_users WHERE user_id=%s", (user_id,))

    @translate_errors
    def set_actor(self, username):
        """Tell the audit trigger who is signed in. Every permit change made
        through this connection is then recorded with that username."""
        with self._conn, self._conn.cursor() as cur:
            cur.execute("SELECT set_config('app.current_user', %s, false)",
                        (username or "",))

    # ---- Stored function and audit trail -------------------------------------
    @translate_errors
    def expire_overdue(self):
        """Call fn_expire_overdue_permits(): returns how many permits expired."""
        with self._conn, self._conn.cursor() as cur:
            cur.execute("SELECT fn_expire_overdue_permits()")
            return cur.fetchone()[0]

    @translate_errors
    def fetch_history(self, permit_id):
        """Audit trail written by the database trigger: [(time, text), ...]."""
        sql = """SELECT to_char(changed_at, 'YYYY-MM-DD HH24:MI:SS'), note,
                        office_at_change, changed_by
                   FROM permit_history WHERE permit_ref = %s
                  ORDER BY history_id"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (permit_id,))
            return [(stamp, note + (f" ({office})" if office else "")
                     + (f" - by {who}" if who else ""))
                    for stamp, note, office, who in cur.fetchall()]

    @translate_errors
    def fetch_recent_history(self, limit=25):
        """Newest audit events of ALL permits:
        [(time, permit_id, text, office, user)]."""
        sql = """SELECT to_char(changed_at, 'YYYY-MM-DD HH24:MI:SS'), permit_ref,
                        note, COALESCE(office_at_change, 'Unassigned'),
                        COALESCE(changed_by, '-')
                   FROM permit_history
                  ORDER BY history_id DESC LIMIT %s"""
        with self._conn, self._conn.cursor() as cur:
            cur.execute(sql, (int(limit),))
            return cur.fetchall()

    # ---- helpers --------------------------------------------------------------
    @staticmethod
    def _office_or_none(p):
        return None if p.office == "Unassigned" else p.office

    def close(self):
        self._conn.close()
