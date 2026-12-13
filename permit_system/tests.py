"""
tests.py
--------
Unit tests for the domain classes (no GUI, no database needed).
Run:  python -m unittest tests -v

If PostgreSQL is reachable (PG* environment variables set), the last test
class also runs the CRUD cycle against a throw-away copy of the tables.
"""

import os
import unittest
from datetime import date, timedelta

from models import (STATUSES, Applicant, BuildingPermit, BusinessPermit,
                    GeneralPermit, InvalidTransitionError, LicensingOffice,
                    NotFoundError, Permit, PermitError, PermitRegistry, Record,
                    RuleViolationError, ValidationError)


def make_registry():
    registry = PermitRegistry()
    applicant = Applicant.create("Aminata Kamara", "+232 76 123456", "Bo")
    registry.add_applicant(applicant)
    return registry, applicant


class RecordAndApplicantTests(unittest.TestCase):
    def test_record_is_abstract(self):
        with self.assertRaises(TypeError):
            Record("x")

    def test_permit_is_abstract(self):
        with self.assertRaises(TypeError):
            Permit("P", "A", "details")

    def test_valid_applicant(self):
        a = Applicant.create("Mohamed Sesay", "076123456", "Kono")
        self.assertTrue(a.applicant_id.startswith("APP-"))
        self.assertEqual(a.describe(), f"[{a.applicant_id}] Mohamed Sesay | Kono")

    def test_invalid_applicant_values_rejected(self):
        for name, phone, district in (("A", "076123456", "Bo"),
                                      ("Mohamed 123", "076123456", "Bo"),
                                      ("Mohamed Sesay", "12345", "Bo"),
                                      ("Mohamed Sesay", "abcdefghij", "Bo"),
                                      ("Mohamed Sesay", "076123456", "Mars")):
            with self.assertRaises(ValueError):
                Applicant.create(name, phone, district)

    def test_failed_validation_does_not_burn_an_id(self):
        first = Applicant.create("Fatmata Bangura", "076123456", "Bo")
        with self.assertRaises(ValueError):
            Applicant.create("X", "076123456", "Bo")
        second = Applicant.create("Ibrahim Conteh", "076123456", "Bo")
        n1 = int(first.applicant_id.split("-")[1])
        n2 = int(second.applicant_id.split("-")[1])
        self.assertEqual(n2, n1 + 1)

    def test_sync_counter_continues_after_highest(self):
        Applicant.sync_counter(["APP-050", "APP-007"])
        self.assertEqual(Applicant.next_id(), "APP-051")

    def test_release_id_reuses_the_number_after_a_refused_save(self):
        a = Applicant.create("Fatmata Bangura", "076123456", "Bo")
        number = a.applicant_id
        Applicant.release_id(number)
        self.assertEqual(Applicant.next_id(), number)

    def test_id_is_read_only(self):
        a = Applicant.create("Mohamed Sesay", "076123456", "Kono")
        with self.assertRaises(AttributeError):
            a.record_id = "HACK"


class PermitTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.applicant = make_registry()
        self.aid = self.applicant.applicant_id

    def test_polymorphism_fee_docs_and_describe(self):
        permits = [GeneralPermit.create(self.aid, "Market stall"),
                   BusinessPermit.create(self.aid, "Kamara Stores"),
                   BuildingPermit.create(self.aid, "Plot 12 Hill Station")]
        self.assertEqual([p.fee() for p in permits], [100, 500, 1500])
        self.assertEqual([len(p.required_documents()) for p in permits], [1, 3, 4])
        self.assertTrue(permits[1].describe().startswith("BUSINESS "))
        self.assertTrue(permits[2].describe().startswith("BUILDING "))
        self.assertFalse(permits[0].describe().startswith(("BUSINESS", "BUILDING")))

    def test_inheritance_chain(self):
        self.assertTrue(issubclass(BusinessPermit, Permit))
        self.assertTrue(issubclass(Permit, Record))
        self.assertTrue(hasattr(BusinessPermit, "log"))       # Auditable mixin

    def test_factory_builds_the_right_subclass(self):
        self.assertIsInstance(BuildingPermit.create(self.aid, "Plot 1 Bo"),
                              BuildingPermit)

    def test_workflow_happy_path(self):
        p = BusinessPermit.create(self.aid, "Kamara Stores")
        p.change_status("Under Review")
        p.approve()
        self.assertEqual(p.status, "Approved")
        self.assertEqual(p.issue_date, date.today())
        self.assertEqual(p.expiry_date, date.today() + timedelta(days=365))

    def test_invalid_transition_rejected(self):
        p = BusinessPermit.create(self.aid, "Kamara Stores")
        with self.assertRaises(ValueError):
            p.approve()                      # Submitted -> Approved not allowed
        p.change_status("Rejected")
        with self.assertRaises(ValueError):
            p.change_status("Under Review")  # Rejected is final

    def test_expiry_and_renewal(self):
        p = GeneralPermit.create(self.aid, "Market stall")
        p.change_status("Under Review")
        p.approve()
        p._expiry_date = date.today() - timedelta(days=1)   # simulate old permit
        self.assertTrue(p.refresh_expiry())
        self.assertEqual(p.status, "Expired")
        p.renew()
        self.assertEqual(p.status, "Approved")
        self.assertGreater(p.expiry_date, date.today())

    def test_cannot_renew_submitted_permit(self):
        p = GeneralPermit.create(self.aid, "Market stall")
        with self.assertRaises(ValueError):
            p.renew()

    def test_audit_history_is_a_tuple_copy(self):
        p = GeneralPermit.create(self.aid, "Market stall")
        p.change_status("Under Review")
        self.assertIsInstance(p.history, tuple)
        self.assertEqual(len(p.history), 2)

    def test_details_validation(self):
        with self.assertRaises(ValueError):
            GeneralPermit.create(self.aid, "ab")
        with self.assertRaises(ValueError):
            GeneralPermit.create(self.aid, "x" * 121)


class OfficeAndRegistryTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.applicant = make_registry()
        self.aid = self.applicant.applicant_id
        self.business = LicensingOffice("Business Licensing Unit", ("business",))
        self.building = LicensingOffice("Building Control Unit", ("building",))

    def test_office_only_handles_its_own_permits(self):
        p = BusinessPermit.create(self.aid, "Kamara Stores")
        ok, message = self.building.start_review(p)
        self.assertFalse(ok)
        self.assertIn("does not handle", message)
        self.assertEqual(p.status, "Submitted")
        ok, _ = self.business.start_review(p)
        self.assertTrue(ok)
        self.assertEqual(p.office, "Business Licensing Unit")

    def test_office_reports_invalid_transition(self):
        p = BusinessPermit.create(self.aid, "Kamara Stores")
        ok, message = self.business.approve(p)
        self.assertFalse(ok)
        self.assertIn("cannot become", message)

    def test_registry_add_filter_count_delete(self):
        p1 = self.registry.add_permit(BusinessPermit.create(self.aid, "Shop A"))
        p2 = self.registry.add_permit(GeneralPermit.create(self.aid, "Stall B"))
        self.business.start_review(p1)
        self.assertEqual(len(self.registry), 2)
        self.assertEqual(self.registry.filter_permits(status="Under Review"), [p1])
        self.assertEqual(self.registry.filter_permits(kind="general"), [p2])
        counts = self.registry.counts_by_status()
        self.assertEqual(counts["Under Review"], 1)
        self.assertEqual(sum(counts.values()), 2)
        self.assertEqual(set(counts), set(STATUSES))
        self.registry.delete_permit(p2.permit_id)
        self.assertEqual(len(self.registry), 1)

    def test_permit_needs_a_known_applicant(self):
        with self.assertRaises(ValueError):
            self.registry.add_permit(GeneralPermit.create("APP-999", "Stall B"))

    def test_cannot_delete_applicant_with_permits(self):
        self.registry.add_permit(GeneralPermit.create(self.aid, "Stall B"))
        with self.assertRaises(ValueError):
            self.registry.delete_applicant(self.aid)

    def test_expiring_soon_and_fee_total(self):
        p = self.registry.add_permit(BusinessPermit.create(self.aid, "Shop A"))
        self.business.start_review(p)
        self.business.approve(p)
        p._expiry_date = date.today() + timedelta(days=10)
        self.assertEqual(self.registry.expiring_soon(30), [p])
        self.assertEqual(self.registry.total_fees_approved(), 500)


class ErrorsAndSpecialMethodsTests(unittest.TestCase):
    """Custom exceptions, __repr__/__eq__/__hash__/__lt__, registry search."""

    def setUp(self):
        self.registry, self.applicant = make_registry()
        self.aid = self.applicant.applicant_id

    def test_custom_errors_are_also_builtin_errors(self):
        # old code that catches ValueError / KeyError keeps working
        with self.assertRaises(ValidationError):
            Applicant.create("Al", "+232 76 123456", "Bo")
        with self.assertRaises(ValueError):
            Applicant.create("Al", "+232 76 123456", "Bo")
        with self.assertRaises(InvalidTransitionError):
            BusinessPermit.create(self.aid, "Kamara Stores").approve()
        with self.assertRaises(RuleViolationError):
            self.registry.add_permit(BusinessPermit.create("APP-999", "Ghost Shop"))
        with self.assertRaises(NotFoundError):
            self.registry.delete_permit("PRM-999")
        with self.assertRaises(KeyError):
            self.registry.delete_permit("PRM-999")

    def test_one_base_class_catches_every_rule_error(self):
        for action in (lambda: Applicant.create("Al", "1", "Bo"),
                       lambda: self.registry.delete_permit("PRM-999")):
            with self.assertRaises(PermitError):
                action()

    def test_not_found_message_has_no_quotes(self):
        try:
            self.registry.delete_permit("PRM-999")
        except NotFoundError as error:
            self.assertEqual(str(error), "Permit PRM-999 does not exist.")

    def test_repr_equality_hash_and_ordering(self):
        a = BusinessPermit.create(self.aid, "Shop One")
        b = BusinessPermit.create(self.aid, "Shop Two")
        self.assertEqual(repr(a), f"BusinessPermit('{a.permit_id}')")
        self.assertEqual(a, a)
        self.assertNotEqual(a, b)
        self.assertEqual(len({a, a, b}), 2)            # usable in sets and dict keys
        self.assertEqual(sorted([b, a]), [a, b])       # sorted() orders by ID
        self.assertNotEqual(a, "PRM-001")              # never equal to a plain string

    def test_registry_search_filters_and_sorts(self):
        for details in ("Kamara Bakery", "Kamara Stores", "Fish Market"):
            self.registry.add_permit(BusinessPermit.create(self.aid, details))
        self.assertEqual(len(self.registry.search("kamara")), 3)  # applicant name matches
        self.assertEqual([p.details for p in self.registry.search("bakery")],
                         ["Kamara Bakery"])
        self.assertEqual(self.registry.search("nothing like this"), [])
        ids = [p.permit_id for p in self.registry.search("")]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(len(self.registry.search("", status="Approved")), 0)

    def test_registry_is_iterable_and_supports_in(self):
        permit = self.registry.add_permit(BusinessPermit.create(self.aid, "Iter Shop"))
        self.assertIn(permit.permit_id, self.registry)
        self.assertNotIn("PRM-999", self.registry)
        self.assertEqual(list(self.registry), [permit])

    def test_recent_activity_in_memory_newest_first(self):
        permit = self.registry.add_permit(BusinessPermit.create(self.aid, "Log Shop"))
        permit.change_status("Under Review")
        events = self.registry.recent_activity(5)
        self.assertEqual(events[0][1], permit.permit_id)
        self.assertIn("Under Review", events[0][2])
        self.assertLessEqual(len(self.registry.recent_activity(1)), 1)


class AuthTests(unittest.TestCase):
    """Accounts, roles, passwords and lockout (no database needed)."""

    @classmethod
    def setUpClass(cls):
        import auth
        auth.PBKDF2_ITERATIONS = 1000          # fast hashing for tests only
        cls.auth = auth

    def setUp(self):
        self.users = self.auth.UserRegistry()
        self.admin = self.users.create_first_admin("Aminata Kamara", "Aminata", "Freetown2026")

    def make(self, name, role):
        return self.users.add_user(self.auth.User.create(
            name, name.title() + " Person", role, "Passw0rd-" + name))

    def test_password_is_hashed_and_salted(self):
        a = self.auth.hash_password("Secret123")
        b = self.auth.hash_password("Secret123")
        self.assertNotEqual(a, b)                       # different salt each time
        self.assertNotIn("Secret123", a)
        self.assertTrue(self.auth.verify_password("Secret123", a))
        self.assertFalse(self.auth.verify_password("secret123", a))
        self.assertFalse(self.auth.verify_password("x", "garbage"))

    def test_password_policy(self):
        User = self.auth.User
        for bad in ("short1", "alllettersonly", "123456789", "password1"):
            with self.assertRaises(ValidationError, msg=bad):
                User.check_policy(bad)
        with self.assertRaises(ValidationError):
            User.check_policy("aminata12", "aminata12")     # same as username
        User.check_policy("Freetown2026")
        self.assertEqual(User.password_strength("")[0], 0)
        self.assertGreater(User.password_strength("Freetown2026!x")[0],
                           User.password_strength("abc12345")[0])

    def test_first_admin_only_once(self):
        self.assertTrue(self.admin.is_admin)
        self.assertEqual(self.admin.username, "aminata")    # normalised to lower case
        with self.assertRaises(RuleViolationError):
            self.users.create_first_admin("Someone Else", "other", "Freetown2026")

    def test_sign_in_messages(self):
        A = self.auth.AuthenticationError
        for name, pw, code in (("", "", "empty"), ("aminata", "", "empty"),
                               ("", "x", "empty"), ("nobody", "Freetown2026", "bad_credentials"),
                               ("aminata", "wrong", "bad_credentials")):
            with self.assertRaises(A) as raised:
                self.users.authenticate(name, pw)
            self.assertEqual(raised.exception.code, code)
        user = self.users.authenticate("  AMINATA ", "Freetown2026")
        self.assertIs(user, self.admin)
        self.assertIsNotNone(user.last_login)

    def test_unknown_user_and_wrong_password_look_the_same(self):
        with self.assertRaises(self.auth.AuthenticationError) as a:
            self.users.authenticate("nobody", "Freetown2026")
        with self.assertRaises(self.auth.AuthenticationError) as b:
            self.users.authenticate("aminata", "wrong")
        self.assertEqual(str(a.exception).split(".")[0], str(b.exception).split(".")[0])

    def test_lockout_after_five_wrong_passwords_then_expires(self):
        from datetime import datetime, timedelta
        now = datetime(2026, 12, 11, 9, 0)
        for _ in range(5):
            with self.assertRaises(self.auth.AuthenticationError):
                self.users.authenticate("aminata", "wrong", now)
        self.assertTrue(self.admin.is_locked(now))
        with self.assertRaises(self.auth.AuthenticationError) as raised:
            self.users.authenticate("aminata", "Freetown2026", now)    # right password, still locked
        self.assertEqual(raised.exception.code, "locked")
        self.assertIn("5 minute", str(raised.exception))
        later = now + timedelta(minutes=6)
        self.assertIs(self.users.authenticate("aminata", "Freetown2026", later), self.admin)
        self.assertEqual(self.admin.failed_attempts, 0)

    def test_deactivated_account_cannot_sign_in(self):
        clerk = self.make("sulaiman", "Permit Clerk")
        self.users.edit_user(clerk, clerk.full_name, clerk.role, False, acting_user=self.admin)
        with self.assertRaises(self.auth.AuthenticationError) as raised:
            self.users.authenticate("sulaiman", "Passw0rd-sulaiman")
        self.assertEqual(raised.exception.code, "disabled")

    def test_role_permissions(self):
        clerk = self.make("sulaiman", "Permit Clerk")
        auditor = self.make("mariama", "Auditor")
        every = set(self.auth.PERMISSIONS)
        self.assertTrue(all(self.admin.can(p) for p in every))
        self.assertTrue(clerk.can("permits.decide") and clerk.can("applicants.manage"))
        self.assertFalse(clerk.can("permits.delete"))
        self.assertFalse(clerk.can("applicants.delete"))
        self.assertFalse(clerk.can("users.manage"))
        self.assertTrue(auditor.can("permits.view") and auditor.can("activity.view"))
        self.assertTrue(auditor.can("permits.export"))
        for p in ("permits.create", "permits.edit", "permits.decide", "permits.delete",
                  "applicants.manage", "applicants.delete", "users.manage"):
            self.assertFalse(auditor.can(p), p)

    def test_session_require_raises_for_forbidden_action(self):
        session = self.auth.Session(self.make("mariama", "Auditor"))
        session.require("permits.view")
        with self.assertRaises(self.auth.PermissionDeniedError) as raised:
            session.require("permits.decide")
        self.assertIn("Auditor", str(raised.exception))

    def test_last_administrator_is_protected(self):
        other = self.make("sulaiman", "Permit Clerk")
        with self.assertRaises(RuleViolationError):
            self.users.delete_user(self.admin.user_id, acting_user=other)    # last admin
        with self.assertRaises(RuleViolationError):
            self.users.edit_user(self.admin, self.admin.full_name, "Auditor", True,
                                 acting_user=other)
        second = self.make("fatmata", "Administrator")
        self.users.delete_user(self.admin.user_id, acting_user=second)       # now allowed
        self.assertNotIn(self.admin.user_id, [u.user_id for u in self.users.users()])

    def test_cannot_delete_or_demote_yourself(self):
        self.make("fatmata", "Administrator")
        with self.assertRaises(RuleViolationError):
            self.users.delete_user(self.admin.user_id, acting_user=self.admin)
        with self.assertRaises(RuleViolationError):
            self.users.edit_user(self.admin, self.admin.full_name, "Auditor", True,
                                 acting_user=self.admin)
        self.assertEqual(self.admin.role, "Administrator")          # unchanged

    def test_duplicate_username_refused(self):
        self.make("sulaiman", "Permit Clerk")
        with self.assertRaises(RuleViolationError):
            self.users.add_user(self.auth.User.create("Sulaiman", "Another Person",
                                                      "Auditor", "Passw0rd-xx"))

    def test_reset_and_change_password(self):
        clerk = self.make("sulaiman", "Permit Clerk")
        self.users.reset_password(clerk, "Temp2026pass")
        self.assertTrue(clerk.must_change_password)
        self.users.authenticate("sulaiman", "Temp2026pass")
        with self.assertRaises(self.auth.AuthenticationError):
            self.users.change_password(clerk, "wrong", "Brandnew2026")
        with self.assertRaises(ValidationError):
            self.users.change_password(clerk, "Temp2026pass", "Temp2026pass")   # same as old
        self.users.change_password(clerk, "Temp2026pass", "Brandnew2026")
        self.assertFalse(clerk.must_change_password)
        self.users.authenticate("sulaiman", "Brandnew2026")

    def test_unlock(self):
        for _ in range(5):
            with self.assertRaises(self.auth.AuthenticationError):
                self.users.authenticate("aminata", "wrong")
        self.users.unlock(self.admin)
        self.assertIs(self.users.authenticate("aminata", "Freetown2026"), self.admin)

    def test_generated_password_always_meets_policy(self):
        for _ in range(50):
            self.auth.User.check_policy(self.auth.generate_password())

    def test_password_hash_never_exported(self):
        self.assertNotIn("password", " ".join(self.admin.to_dict()).lower())


class DashboardLogicTests(unittest.TestCase):
    def setUp(self):
        self.registry, self.applicant = make_registry()
        self.aid = self.applicant.applicant_id

    def test_alerts_for_expired_expiring_and_waiting(self):
        today = date.today()
        expired = self.registry.add_permit(BusinessPermit.create(self.aid, "Old Shop"))
        expired._status, expired._issue_date = "Approved", today - timedelta(days=400)
        expired._expiry_date = today - timedelta(days=5)
        soon = self.registry.add_permit(BusinessPermit.create(self.aid, "Soon Shop"))
        soon._status, soon._issue_date = "Approved", today
        soon._expiry_date = today + timedelta(days=10)
        stale = self.registry.add_permit(GeneralPermit.create(self.aid, "Stale stall"))
        stale._date_applied = today - timedelta(days=12)
        alerts = self.registry.alerts()
        self.assertEqual([a.level for a in alerts], ["danger", "warning", "warning"])
        self.assertEqual(alerts[0].filters, {"status": "Expired"})
        self.assertEqual(alerts[1].filters, {"expiring": True})
        self.assertIn("1 expired permit", alerts[0].title)

    def test_no_alerts_when_everything_is_fine(self):
        self.assertEqual(self.registry.alerts(), [])

    def test_applications_by_month_covers_six_months_oldest_first(self):
        p = self.registry.add_permit(GeneralPermit.create(self.aid, "Market stall"))
        rows = self.registry.applications_by_month(6, today=date(2026, 12, 11))
        self.assertEqual([m for m, _ in rows], ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
        p._date_applied = date(2026, 10, 3)
        rows = dict(self.registry.applications_by_month(6, today=date(2026, 12, 11)))
        self.assertEqual(rows["Oct"], 1)
        self.assertEqual(rows["Dec"], 0)

    def test_search_by_several_statuses_and_expiring(self):
        a = self.registry.add_permit(GeneralPermit.create(self.aid, "Stall one"))
        b = self.registry.add_permit(GeneralPermit.create(self.aid, "Stall two"))
        b.change_status("Under Review")
        c = self.registry.add_permit(GeneralPermit.create(self.aid, "Stall three"))
        c.change_status("Under Review"); c.approve()
        found = self.registry.search(statuses=("Submitted", "Under Review"))
        self.assertEqual({p.permit_id for p in found}, {a.permit_id, b.permit_id})
        self.assertEqual(self.registry.search(expiring_days=30), [])
        c._expiry_date = date.today() + timedelta(days=9)
        self.assertEqual(self.registry.search(expiring_days=30), [c])

    def test_audit_log_records_who_did_it(self):
        from models import Auditable
        Auditable.current_actor = "aminata"
        try:
            p = self.registry.add_permit(GeneralPermit.create(self.aid, "Audit stall"))
            p.change_status("Under Review")
        finally:
            Auditable.current_actor = None
        self.assertTrue(all(text.endswith("- by aminata") for _, text in p.history))
        self.assertEqual(self.registry.recent_activity(1)[0][4], "aminata")
        other = GeneralPermit.create(self.aid, "No actor stall")
        self.assertEqual(other.entries[0][2], None)


@unittest.skipUnless(os.environ.get("PGPASSWORD") is not None
                     or os.environ.get("PGHOST"),
                     "PostgreSQL environment variables not set")
class DatabaseTests(unittest.TestCase):
    """Full CRUD cycle against PostgreSQL (uses the configured database)."""

    def test_crud_cycle(self):
        from database import Database, DatabaseError, config_from_env
        db = Database(**config_from_env())
        db.create_tables()
        registry = PermitRegistry(db)
        registry.load()
        applicant = permit = None
        try:
            applicant = registry.add_applicant(
                Applicant.create("Test Person", "+232 76 000111", "Bo"))
            permit = registry.add_permit(
                BusinessPermit.create(applicant.applicant_id, "Test Shop"))
            office = LicensingOffice("Business Licensing Unit", ("business",))
            office.start_review(permit)
            registry.update_permit(permit)                 # the GUI saves after each step
            office.approve(permit)
            registry.update_permit(permit)

            fresh = PermitRegistry(db)
            fresh.load()                                   # reload from PostgreSQL
            saved = fresh.get_permit(permit.permit_id)
            self.assertIsInstance(saved, BusinessPermit)   # right subclass rebuilt
            self.assertEqual(saved.status, "Approved")
            self.assertEqual(saved.office, "Business Licensing Unit")
            # the database trigger wrote the audit trail
            notes = [text for _, text in fresh.history_of(permit.permit_id)]
            self.assertTrue(any("Approved" in n for n in notes))

            # the audit trail of ALL permits is readable newest-first
            feed = fresh.recent_activity(10)
            self.assertEqual(feed[0][1], permit.permit_id)
            # a broken named rule is explained in plain English
            twin = registry.add_applicant(Applicant("APP-998", "Test Person",
                                                    "+232 76 000111", "Bo"))
            try:
                with self.assertRaises(DatabaseError) as raised:
                    registry.add_applicant(Applicant("APP-998", "Test Person",
                                                     "+232 76 000111", "Bo"))
                self.assertIn("already exists", str(raised.exception))
            finally:
                registry.delete_applicant(twin.applicant_id)

            # the database refuses an illegal jump even if Python is bypassed
            skipped = BusinessPermit.create(applicant.applicant_id, "Another Shop")
            registry.add_permit(skipped)
            skipped._status = "Approved"
            skipped._issue_date = skipped._expiry_date = date.today()
            with self.assertRaises(DatabaseError):
                registry.update_permit(skipped)
            registry.delete_permit(skipped.permit_id)
        finally:                                           # always clean up
            if permit:
                registry.delete_permit(permit.permit_id)
            if applicant:
                registry.delete_applicant(applicant.applicant_id)
            db.close()


    def test_users_and_audit_actor(self):
        """Accounts survive a reload, the hash is stored (not the password), and the
        database audit trigger records which application user made a change."""
        import auth
        from database import Database, config_from_env
        auth.PBKDF2_ITERATIONS = 1000
        db = Database(**config_from_env())
        db.create_tables()
        users = auth.UserRegistry(db)
        users.load()
        registry = PermitRegistry(db)
        registry.load()
        user = applicant = permit = None
        try:
            user = users.add_user(auth.User.create("zz.testuser", "Test Clerk", "Permit Clerk",
                                                   "Passw0rd-test"))
            with self.assertRaises(Exception) as dup:        # duplicate username: friendly text
                users.add_user(auth.User.create("zz.testuser", "Test Clerk", "Auditor",
                                                "Passw0rd-test"))
            self.assertIn("already taken", str(dup.exception))
            fresh = auth.UserRegistry(db)
            fresh.load()
            loaded = fresh.find_by_username("zz.testuser")
            self.assertEqual(loaded.role, "Permit Clerk")
            self.assertTrue(loaded.check_password("Passw0rd-test"))
            self.assertNotIn("Passw0rd-test", loaded.password_hash)
            fresh.authenticate("zz.testuser", "Passw0rd-test")     # saves last_login
            again = auth.UserRegistry(db); again.load()
            self.assertIsNotNone(again.find_by_username("zz.testuser").last_login)

            db.set_actor("zz.testuser")
            applicant = registry.add_applicant(Applicant.create("Audit Person", "+232 76 000222", "Bo"))
            permit = registry.add_permit(BusinessPermit.create(applicant.applicant_id, "Audit Shop"))
            feed = registry.recent_activity(3)
            self.assertEqual(feed[0][1], permit.permit_id)
            self.assertEqual(feed[0][4], "zz.testuser")
            self.assertIn("by zz.testuser", registry.history_of(permit.permit_id)[-1][1])
            db.set_actor("")
        finally:
            db.set_actor("")
            if permit:
                registry.delete_permit(permit.permit_id)
            if applicant:
                registry.delete_applicant(applicant.applicant_id)
            if user:
                users.delete_user(user.user_id)
            db.close()


if __name__ == "__main__":
    unittest.main()
