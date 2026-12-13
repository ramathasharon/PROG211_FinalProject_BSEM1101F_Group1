# Digital Permit & License Management System ("Permit Hub")

PROG211 Object-Oriented Programming 1 group project (Limkokwing University of
Creative Technology, Sierra Leone). A Python OOP application with a **PyQt6**
interface and a **PostgreSQL** database. Citizens register once, apply for
business licences, building permits and general permits, and licensing offices
review, approve, reject and renew them. Approved permits that pass their expiry
date are marked **Expired** automatically.

It is built to feel like a real government digital service: a proper sign-in,
role-based access, an interactive dashboard, light and dark mode, and clear
messages instead of database jargon.

![Dashboard](screenshots/04_dashboard.png)

## What the app can do

### 1. Friendly sign-in
- **First-time setup**: on the very first start there are no accounts, so the app asks
  you to create the first **Administrator** (with a live password checklist and strength meter).
- **Clean sign-in screen** with **show / hide password**, an optional *remember my username*,
  and a Caps Lock warning.
- **Helpful messages**: "Enter your password", "The username or password is incorrect"
  (with attempts left), "This account is locked, try again in 4 minutes", "This account has
  been deactivated". Unknown usernames and wrong passwords look identical (no username guessing).
- Five wrong passwords lock the account for five minutes. Passwords are stored only as a
  salted **PBKDF2-SHA256** hash. The app signs you out after **15 minutes of inactivity**.

![First administrator setup](screenshots/01_first_administrator_setup.png)
![Helpful error and show password](screenshots/02_login_helpful_error.png)

### 2. Interactive dashboard
- **Welcome** message that adapts to the time of day and your role.
- **Quick shortcuts**: New application, Register applicant, Review pending, Expiring soon,
  Export permits, Manage users (each shown only if your role may use it).
- **Statistics and charts**: five clickable KPI cards, permits by status (click a status to open
  those permits), applications per month, permits by type.
- **Notifications and alerts** (also a bell with a count in the header): expired permits,
  permits expiring within 30 days, applications waiting more than a week.
- **Recent activity** with who did what and when.

### 3. Users and roles (Administrator only)
Add, edit, deactivate, unlock, reset the password of, and delete accounts. A temporary password
can be generated; the person must choose their own at the next sign-in. The system never lets you
delete or demote yourself or remove the last active Administrator.

| Can... | Administrator | Permit Clerk | Auditor |
|---|:-:|:-:|:-:|
| View dashboard, permits, applicants | yes | yes | yes |
| View the activity (audit) trail, export CSV | yes | yes | yes |
| Register and edit applicants | yes | yes | - |
| Submit and edit permit applications | yes | yes | - |
| Review, approve, reject, renew permits | yes | yes | - |
| Delete permits and applicants | yes | - | - |
| Manage user accounts | yes | - | - |

Pages and buttons a role may not use are hidden, and every action is checked again in code, so a
hidden button cannot be bypassed. Every change is recorded in the audit trail **with the username**
(by a database trigger when connected to PostgreSQL).

![User management](screenshots/07_user_management_roles.png)

### 4. Better everyday experience
- **Light and dark mode** (button in the header; remembers your choice, starts with your
  operating system's setting).
- **Clear navigation**: sidebar with icons grouped into Workspace and Administration, a page
  title and description, keyboard shortcuts (`Ctrl+N` new application, `Ctrl+F` search,
  `F5` reload, `Ctrl+1` to `Ctrl+5` switch page).
- **Confirmation before deleting**: a clear dialog names exactly what will be deleted; *Cancel* is
  the default choice.
- **Search and filters** on permits (text, status, type, "awaiting decision", "expiring soon"),
  applicants (text, district), activity and users, with a **Clear filters** button, sortable columns
  and **Export CSV** of whatever the table shows.
- **Helpful empty states** ("No permit applications yet - New application", "No permits match
  your search - Clear filters") and **success / error messages** that appear and fade on their own.
- **Plain-English errors**: a refused entry (bad phone number, duplicate ID, ...) is explained in a
  sentence instead of showing database text.

![Permits in dark mode](screenshots/06_permits_dark.png)
![Empty state](screenshots/08_empty_state.png)
![Confirm before delete](screenshots/10_confirm_delete.png)
![Auditor sees read-only](screenshots/11_auditor_read_only.png)

## Requirements
- Python 3.10 or newer
- PostgreSQL 14 or newer
- `pip install -r requirements.txt`

## Setup
```bash
createdb permits_db                 # or: psql -U postgres -c "CREATE DATABASE permits_db"

# Linux / macOS
export PGUSER=postgres PGPASSWORD=your_password
# Windows (PowerShell)
$env:PGUSER="postgres"; $env:PGPASSWORD="your_password"

python main.py                      # tables, functions, triggers and views are created automatically (db/sql)
```
**First start:** the app shows *First-time setup*. Create the Administrator account, then use
**Users** in the sidebar to add Permit Clerks and Auditors. (Upgrading an existing database is
automatic: the `app_users` table and the audit column are added on start-up.)
Optional variables: `PGHOST`, `PGPORT`, `PGDATABASE`. Passwords are never stored in the code.
If the database is unreachable the app offers **offline mode** (memory only) for demos; accounts
then also live in memory only, so first-time setup appears each time.

Optional demo data (fictional people): `psql -U postgres -d permits_db -f db/sql/07_sample_data.sql`

## Example usage

| Step | Input | Output |
|---|---|---|
| 0. First start | Full name `Aminata Kamara`, username `aminata`, a password that ticks all four rules | Signed in as Administrator; dashboard says *Good morning, Aminata* |
| 1. Applicants tab | Name `Ibrahim Conteh`, phone `+232 79 456789`, district `Kono`, press **Register new applicant** | Row `APP-004` appears; status bar: *Registered Ibrahim Conteh as APP-004.* |
| 2. Permits tab | Applicant `APP-003`, type `Business License`, business name `Bangura Pharmacy`, press **Submit application** | Message: *Your permit reference is: PRM-006. Fee to pay: Le 500.* |
| 3. Choose office `Business Licensing Unit`, select `PRM-006`, press **Start review** | | Status becomes *Under Review* |
| 4. Press **Approve** | | Status *Approved*, expiry date set one year ahead |
| 5. Select an *Expired* permit, press **Renew** | | Status *Approved*, new expiry date |
| 6. Wrong office (e.g. Building Control Unit on a business permit) | | Warning: *Building Control Unit does not handle Business Licenses.* |
| 7. Phone `123` | | Warning: *Phone number must have 8 to 12 digits.* |
| 8. **History** | | Time-stamped list of every change, read from the `permit_history` table (written by a database trigger) |

More screenshots are in the `screenshots/` folder.

## Project structure
| File | Purpose |
|---|---|
| `models.py` | All domain classes and the in-memory registry (also the alert and chart logic) |
| `auth.py` | `User`, roles and permissions, password hashing, lockout, `UserRegistry`, `Session` |
| `database.py` | psycopg2 layer: the only file that contains database calls |
| `db/` | The complete PostgreSQL backend: `sql/` (tables, indexes, functions, triggers, views, sample data, `09_users.sql`), `queries/`, `tests/`, `docs/`. See `db/README.md` |
| `theme.py`, `icons.py` | Light and dark colour tokens, style sheet, and the built-in icon set |
| `widgets.py` | Reusable widgets: cards, charts, pills, empty states, toast, confirm dialog, password field |
| `login.py` | Sign-in, first-time setup and change-password screens |
| `gui.py` | Pages: Dashboard, Permits, Applicants, Activity (and their dialogs) |
| `users_page.py` | The Users page and its dialogs |
| `mainwindow.py` | Window with sidebar, header, notifications, shortcuts, idle sign-out |
| `main.py` | Entry point (connects, offline fallback, sign-in / sign-out loop) |
| `tests.py`, `tests_gui.py` | 53 model, security and database tests; 23 screen tests |

## OOP concepts and where to find them
| Concept | Location |
|---|---|
| Abstract base classes + abstract methods | `Record` (`describe`, `to_dict`), `Permit` (`required_documents`) |
| Encapsulation (private `_attrs`, `@property`, validating setters) | `Applicant`, `Permit`, `LicensingOffice` |
| Single inheritance, `super()`, overriding | `Record` to `Permit` to `BusinessPermit` (`describe` calls `super()`) |
| Multiple inheritance (mixin) | `Permit(Record, Auditable)` |
| Hierarchical inheritance | `GeneralPermit`, `BusinessPermit`, `BuildingPermit` all extend `Permit`; `Applicant`, `Permit`, `LicensingOffice` all extend `Record` |
| Polymorphism | `required_documents()`, `describe()`, `fee()` differ per permit class; the GUI shows each class's own fee and documents |
| Instance / class / static methods | `approve`, `renew`, `change_status`; `create`, `from_row`, `next_id`, `sync_counter`; `Applicant.is_valid_phone`, `is_valid_name` |
| Custom exceptions | `PermitError` with `ValidationError`, `InvalidTransitionError`, `RuleViolationError`, `NotFoundError` (each is also a built-in `ValueError` or `KeyError`, so older code still works) |
| Inheritance reused for security | `User(Record)` gets IDs, equality and sorting for free; its password hash is a private attribute |
| Special (dunder) methods | `Record.__repr__`, `__eq__`, `__hash__`, `__lt__`; `PermitRegistry.__len__`, `__iter__`, `__contains__` |
| Separation of concerns | `PermitRegistry.search()` and `recent_activity()` hold the logic; the GUI only displays the result |
| Data structures | dicts `{id: object}` in `PermitRegistry`; `TRANSITIONS` and `PERMIT_CLASSES` dicts; tuples for `STATUSES`, `DISTRICTS`, `LicensingOffice.handles`, `Auditable.history` |

## Testing
```bash
python -m unittest tests -v         # 53 tests: models, passwords, roles, lockout, alerts, audit
python -m unittest tests_gui -v     # 23 tests: drives the real screens without a display
```
If the `PG*` environment variables are set, `tests.py` also runs a full create / read / update /
delete cycle against PostgreSQL, including a check that the database triggers refuse an illegal
status change, that accounts persist, and that the audit trigger records the signed-in user.
Database-level tests (64) are in `db/tests/run_tests.sql`. The screen tests need no display
(`QT_QPA_PLATFORM=offscreen` is set automatically).

## Security notes
- Passwords: salted PBKDF2-HMAC-SHA256 (600,000 rounds), constant-time comparison, policy
  (8+ characters, a letter, a number, not a common password or the username).
- The `permit_clerk` and `permit_auditor` database roles cannot read `app_users`
  (`db/sql/08_security.sql`), so a read-only database login cannot copy password hashes.
- The audit trail stores the username of whoever made each change (`permit_history.changed_by`).

## Known limitations
- Role checks happen in the application. The app itself connects to PostgreSQL with one database login;
  connecting each user with the matching database role (`db/sql/08_security.sql`) is future work.
- There is no "forgot password by email": an Administrator resets it (Users page).
- In offline demo mode accounts are not saved.

## Team
| Name | Student ID | Role |
|---|---|---|
| Sharon M. Koroma | 905006201 | [write your role] |
| Marian Nyandebo | 905005859 | [write your role] |
| Joseph Kambay | 905005951 | [write your role] |
| Gleekan David Williams | 905005907 | [write your role] |
| Marian Kargbo | 905005052 | [write your role] |

Lecturer: Amandus Benjamin Coker (add as a repository collaborator).
