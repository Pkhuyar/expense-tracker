# Expense Tracker — Design

Design for the requirements in `docs/spec.md`, following the stack and
workflow rules in `CLAUDE.md` (Python 3.12 + Flask, SQLite, Jinja2 +
Tailwind, pytest; one layer per branch).

Decisions confirmed while writing this design:

- Data layer: **SQLAlchemy ORM** over SQLite (consistent, per CLAUDE.md).
- Accounts: **self-registration** for regular users; the first admin is
  created via a **CLI command**, never via public signup.
- Categories: **per-user**, seeded with defaults on signup.
- Regular-user dashboard (v1): **summary + filtered list** — this-month
  total, count, per-category totals, recent expenses. No charts/export
  in v1 (see spec §3.4 / §6).

Defaults proposed for remaining spec TBDs (confirm or change in spec):

- Admin can **unblock** a user (block/unblock toggle).
- Deleting a user **cascades** to their categories and expenses.
- **Multiple admins** allowed (a `role` column, no special-casing).

## 1. Folder Structure

A Flask app-package layout, with one directory per layer so each branch
(database / backend / frontend) mainly touches its own folder:

```
expense-tracker/
├── CLAUDE.md
├── README.md
├── requirements.txt              # flask, flask-sqlalchemy, flask-login, werkzeug, pytest
├── run.py                        # entrypoint: `python run.py` → app.run()
├── docs/
│   ├── spec.md
│   └── design.md                 # this file
├── app/
│   ├── __init__.py               # create_app() factory, extension wiring
│   ├── config.py                 # Config (DATABASE_URL, SECRET_KEY from env)
│   ├── extensions.py             # db = SQLAlchemy(), login_manager
│   ├── models.py                 # User, Category, Expense (the database layer)
│   ├── auth.py                   # auth blueprint: register/login/logout
│   ├── expenses.py               # expense blueprint: dashboard + CRUD + categories
│   ├── admin.py                  # admin blueprint: user list/actions, guarded
│   ├── cli.py                    # `flask create-admin`, `flask init-db`
│   └── templates/
│       ├── base.html             # layout, nav (changes by role/login state)
│       ├── auth/
│       │   ├── login.html
│       │   └── register.html
│       ├── expenses/
│       │   ├── dashboard.html    # summary cards + category totals + recent list
│       │   ├── list.html         # filterable expense list
│       │   ├── form.html         # add/edit expense (shared)
│       │   └── categories.html   # manage own categories
│       └── admin/
│           ├── users.html        # all users: role, status, expense count
│           └── user_detail.html  # one user's info + expenses + actions
└── tests/
    ├── conftest.py               # isolated app/SQLite DB fixture
    ├── test_auth.py
    ├── test_expenses.py          # CRUD + per-user isolation
    └── test_admin.py             # guards + block/delete/reset-password
```

Why this shape:

- Blueprints (`auth`, `expenses`, `admin`) mirror the three permission
  zones of the spec, so the admin guard lives in exactly one place.
- `models.py` alone is the database layer: the `feature/database-setup`
  branch creates it without touching routes or templates.
- The `create_app()` factory lets tests build an isolated app+DB per test.
- No `services/`/`repositories/` layer: at this size, routes calling
  models directly is clearest; query logic can be extracted later
  without changing routes or templates.
- The SQLite file lives in a git-ignored `data/` directory; its path
  comes from `DATABASE_URL` with a local default.

## 2. Database Tables (SQLite via SQLAlchemy)

Three tables only — everything in the spec maps onto them.

### `users`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `username` | String, unique, not null | login identifier; unique index |
| `password_hash` | String, not null | Werkzeug `generate_password_hash` — spec §4 "never plain text" |
| `role` | String, not null, default `'user'` | `'user'` \| `'admin'`, check constraint. Settable only via CLI/admin, never from the registration form |
| `is_blocked` | Boolean, not null, default `False` | blocked users are refused at login and on each request (Flask-Login loader / request hook) |
| `created_at` | DateTime, default now | |

Deleting a user cascades to their categories and expenses; multiple
admins are allowed; admin can unblock (see defaults above).

### `categories` (per-user)

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `user_id` | FK → `users.id`, not null, indexed | owner; cascade-delete from user |
| `name` | String, not null | |
| `created_at` | DateTime | |

Unique constraint on `(user_id, name)`; case-insensitive uniqueness is
handled in app code. Seeded on registration with: Food, Transport,
Housing, Utilities, Entertainment, Health, Shopping, Other.

### `expenses`

| Column | Type | Notes |
|---|---|---|
| `id` | Integer PK | |
| `user_id` | FK → `users.id`, not null, indexed | owner — every expense query filters on this; the isolation guarantee |
| `category_id` | FK → `categories.id`, not null | `ondelete='RESTRICT'`: a category in use can't be deleted |
| `title` | String, not null | check: non-empty after trim |
| `amount_cents` | Integer, not null | check `> 0`. Money as integer cents — no floats, no rounding bugs; templates display `amount_cents / 100`. Single currency in v1 |
| `expense_date` | Date, not null | defaults to today |
| `payment_method` | String, not null | fixed list in app code: Cash, Card, UPI, Bank Transfer, Other |
| `note` | Text, nullable | the only optional field |
| `created_at` / `updated_at` | DateTime | `updated_at` via `onupdate` |

Indexes: `expenses(user_id, expense_date)`, `expenses(user_id, category_id)`,
`categories(user_id)` — the dashboard's month and per-category totals are
the hot queries. No `users.email` in v1 (username-based login); adding it
later is an additive change.

Why SQLAlchemy over raw sqlite3: models give one declarative place for
constraints/FKs/indexes, parameterized queries by construction (no
string-built SQL), and Flask-Login-friendly user objects. Cost: one
dependency and basic ORM concepts — acceptable, and CLAUDE.md says pick
one and be consistent.

## 3. Routes

`@login_required` everywhere except auth pages; admin routes additionally
require the admin role. Backend-only (no JSON API in v1).

### Auth (`auth.py`)

| Method & path | Purpose |
|---|---|
| `GET/POST /register` | Self-register; creates user + seeded categories. Role is always `'user'` — any submitted `role` field is ignored |
| `GET/POST /login` | Verify password hash; refuse blocked users |
| `POST /logout` | End session (POST, not GET) |

### Expenses (`expenses.py`, own data only)

| Method & path | Purpose |
|---|---|
| `GET /` (dashboard) | This-month total, expense count, per-category totals, 5 most recent expenses |
| `GET /expenses` | Full list, with `?month=YYYY-MM`, `?category_id=`, `?q=` filters |
| `GET/POST /expenses/new` | Add expense |
| `GET/POST /expenses/<id>/edit` | Edit; scoped by `user_id`, so another user's id returns 404 |
| `POST /expenses/<id>/delete` | Delete (POST-only) |
| `GET/POST /categories`, `POST /categories/<id>/delete` | Manage own categories (delete RESTRICTed while in use) |

### Admin (`admin.py`, admin role required)

| Method & path | Purpose |
|---|---|
| `GET /admin` | User list: username, role, blocked status, expense count, join date |
| `GET /admin/users/<id>` | One user's info + their expenses (read-only oversight) |
| `POST /admin/users/<id>/block` · `/unblock` | Toggle `is_blocked`; takes effect on the user's next request |
| `POST /admin/users/<id>/reset-password` | Admin sets a new password (stored hashed) |
| `POST /admin/users/<id>/delete` | Delete user (cascades). Refuse deleting your own account and the last admin |

### CLI (`cli.py`)

| Command | Purpose |
|---|---|
| `flask create-admin <username> <password>` | Create/promote an admin — the only way the first admin exists |
| `flask init-db` | Create tables (`db.create_all()`; no Alembic in v1) |

## 4. Pages

Server-rendered Jinja2 + Tailwind — no JS framework, no SPA.

| Page | Template | Shows |
|---|---|---|
| Register / Login | `auth/register.html`, `auth/login.html` | centered form, flash errors |
| Dashboard | `expenses/dashboard.html` | this-month total + count cards, per-category totals, recent expenses, "Add expense" |
| Expense list | `expenses/list.html` | filter bar (month, category, search), table with edit/delete per row |
| Expense form | `expenses/form.html` | title, amount (input converted to cents server-side), own-category dropdown, date, payment-method select, note |
| Categories | `expenses/categories.html` | own categories, add/delete |
| Admin users | `admin/users.html` | all users with role/status/counts and Block/Unblock, Reset password, Delete actions |
| Admin user detail | `admin/user_detail.html` | user info + their expenses |

`base.html` renders nav by state: logged-out → Login/Register;
user → Dashboard, Expenses, Categories, Logout; admin → plus an
"Admin" link. Amounts are formatted from cents in templates via a
small Jinja filter registered in `__init__.py`.

## 5. Key Choices, Explained

1. **Money as `amount_cents` (integer)** — eliminates float rounding in
   totals; conversion happens only at the form boundary.
2. **Every query scoped by `user_id`** — per-user isolation (spec §4) is
   enforced in the data layer, not just hidden UI; another user's
   expense id returns 404.
3. **Role column + CLI-created admin** — the registration form can never
   mint an admin, closing the obvious privilege-escalation hole.
4. **Block flag checked on login *and* per request** — blocking takes
   effect immediately, even for already-logged-in sessions.
5. **FK behaviors encode the defaults** — user delete cascades (no
   orphan expenses), category delete is RESTRICTed (no expenses left
   without a category), enforced by SQLite, not just the UI.
6. **Server-rendered pages, no JSON API** — matches the CLAUDE.md stack;
   a future API layer would reuse the same models.
7. **No Alembic in v1** — `create_all()` suffices until the first schema
   change; a conscious choice, not an oversight.

## 6. Build Order (one layer per branch/session)

1. **`feature/database-setup`** (current branch): `requirements.txt`,
   `app/config.py`, `app/extensions.py`, `app/models.py`, `app/cli.py`
   (`init-db`, `create-admin`), `app/__init__.py` factory skeleton,
   `tests/conftest.py` skeleton. Verify: `flask init-db` creates the
   three tables; constraint/FK checks pass in tests.
2. **`feature/backend`**: blueprints `auth.py`, `expenses.py`, `admin.py`
   with guards; pytest suites per blueprint.
3. **`feature/frontend`**: `base.html` + all page templates + Tailwind;
   manual smoke test of every route above.

## 7. Verification

- **Database**: pytest against a temp SQLite DB — tables/indexes exist,
  amount/title check constraints reject bad rows, category-in-use delete
  is RESTRICTed, user delete cascades.
- **Backend**: `pytest` — registration seeds categories; login refuses
  blocked users; user A cannot see/edit/delete user B's expense (404);
  non-admin gets 403 on `/admin`; admin block/unblock/reset-password/
  delete work; last-admin and self-delete refused; dashboard totals
  match seeded data.
- **Frontend**: `python run.py`, click through every page as user and
  as admin; nav changes by role; blocked user is logged out on next
  navigation.
