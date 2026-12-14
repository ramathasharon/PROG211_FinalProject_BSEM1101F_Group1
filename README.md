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

![Dashboard](<img width="1440" height="900" alt="05_dashboard_dark" src="https://github.com/user-attachments/assets/f158d905-f12b-4383-9c2f-5ccbebef8fae" />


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

![First administrator setup]<img width="1180" height="760" alt="01_first_administrator_setup" src="https://github.com/user-attachments/assets/7ac5463b-eca8-47a6-8323-65831ccb66e5" />

![Helpful error and show password]<img width="1180" height="760" alt="02_login_helpful_error" src="https://github.com/user-attachments/assets/9c0a3123-75dc-464f-a270-c10871101edd" />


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

![User management]<img width="1440" height="900" alt="07_user_management_roles" src="https://github.com/user-attachments/assets/7e47e0ff-a2bc-4d4b-bafb-9a4246c41f55" />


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

![Permits in dark mode]<img width="1440" height="900" alt="06_permits_dark" src="https://github.com/user-attachments/assets/172210c2-77cb-4ea9-8768-8aca1f34dd6d" />

![Empty state]<img width="1440" height="900" alt="08_empty_state" src="https://github.com/user-attachments/assets/511545ec-f94f-4d99-8a54-2a3489f412a0" />

![Confirm before delete]<img width="440" height="273" alt="10_confirm_delete" src="https://github.com/user-attachments/assets/c2712856-9039-4bbe-bda8-565ad43884d7" />

![Auditor sees read-only]<img width="1440" height="900" alt="11_auditor_read_only" src="https://github.com/user-attachments/assets/b02095fb-3b8a-40ab-b2e4-bc4c5de9e759" />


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

## Alignment with the Digital Public Goods (DPG) Standard

Permit Hub is a student project, not a registered Digital Public Good. This section shows how it
meets each of the nine indicators of the [DPG Standard](https://digitalpublicgoods.net/standard/),
and where more work would be needed for a real deployment.

| # | DPG indicator | How Permit Hub meets it |
|---|---|---|
| 1 | Relevance to the Sustainable Development Goals | **SDG 16** (effective, accountable and transparent institutions, target 16.6): every permit decision is recorded with who made it and when. **SDG 8** (target 8.3, formalisation of small businesses): one place to apply for and renew business licences. **SDG 11**: building permits are tracked from application to expiry. |
| 2 | Use of approved open licences | All code and SQL are released under the **MIT licence** (`LICENSE`). Every dependency (Python, PyQt6, psycopg2, PostgreSQL) is open source. |
| 3 | Clear ownership | The repository is owned by the five team members listed below, supervised by the lecturer, who is added as a collaborator. Copyright is stated in `LICENSE`. |
| 4 | Platform independence | Runs on Windows, Linux and macOS. The only runtime requirements are Python 3.10+ and PostgreSQL 14+, both free and open source. No proprietary service or cloud account is needed, and an offline demo mode works without a database. |
| 5 | Documentation | This README (setup, example usage, structure), `db/README.md`, `db/docs/` (data dictionary, normalisation, physical model), and the full reports in `docs/`: *Database Design and Implementation Report* and *Object-Oriented Design Report*. |
| 6 | Mechanism for extracting data | Data is held in standard PostgreSQL tables (`pg_dump` works), the SQL schema is plain text in `db/sql/`, eight reporting views are provided, and the application exports permit lists to **CSV**. |
| 7 | Adherence to privacy and applicable laws | **Data minimisation:** only a name, phone number and district are stored. No national ID number, address or photo. Passwords are never stored, only salted PBKDF2 hashes. Role-based access and a full audit trail. *A real deployment would need a review against Sierra Leone data-protection law and a retention policy.* |
| 8 | Adherence to standards and best practices | Standard SQL and PostgreSQL features, third normal form, named constraints, parameterised queries (no SQL injection), PBKDF2-HMAC-SHA256 with 600,000 rounds, constant-time password comparison, 76 Python tests and 64 SQL tests. |
| 9 | Do no harm by design | No sensitive personal data is collected. Illegal status changes are refused by both the code and the database. Destructive actions ask for confirmation and name what will be deleted. The last administrator cannot be removed. Accounts lock after five wrong passwords. |

## Documentation
- `docs/Permit_Hub_Database_Report.docx`: database design, normalisation, data dictionary, triggers, security and tests.
- `docs/Permit_Hub_OOP_Report.docx`: class design, OOP concepts, security, GUI and tests.
- `docs/Permit_Hub_Presentation.pptx`: presentation slides.
- `db/README.md`: how to build and test the database.

## Team and contributions

| Name | Student ID | Contribution |
|---|---|---|
| Sharon M. Koroma | 905006201 | **Project lead and integration.** Requirements and system architecture, entry point and sign-in flow (`main.py`), README and DPG alignment, GitHub repository, final integration and presentation opening and closing. |
| Marian Nyandebo| 905005859 | **Database design.** Physical model and ER diagram, normalisation (1NF to 3NF), tables, keys and constraints (`db/sql/01_tables.sql`), reference and sample data, data dictionary (`db/docs/`). |
| Jospeh Kambay | 905005951 | **Database logic and security.** Triggers, functions and stored procedures, views, indexes and the index performance test, roles and permissions (`db/sql/03` to `06`, `08`), SQL test suite (`db/tests/`), transaction demos. |
| Gleekan David Williams | 905005907 | **Object-oriented domain model.** `Record`, `Auditable`, `Applicant`, `Permit` and its three subclasses, `LicensingOffice`, `PermitRegistry`, custom exceptions (`models.py`), model unit tests (`tests.py`). |
| Marian Kargbo | 905005052| **Users, GUI and persistence.** Accounts, roles and sessions (`auth.py`), PyQt6 interface (`gui.py`, `login.py`, `mainwindow.py`, `users_page.py`, `widgets.py`, `theme.py`), database layer (`database.py`), screen tests (`tests_gui.py`), screenshots and live demo. |

**Shared by all five members:** testing the application, writing the group reports in `docs/`,
preparing the presentation, and being able to run queries and explain every part of the system.

Lecturer: Mr. Amadu Kamara


---

## License

This project is licensed under the **MIT License**.

You are free to use, copy, modify, merge, publish, distribute, sublicense and/or sell copies of this software, subject to the conditions of the MIT License.

See the [LICENSE](LICENSE) file for the complete license terms.

Copyright (c) 2026 Permit Hub Development Team.