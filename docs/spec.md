# Expense Tracker — Specification

## 1. Overview

A multi-user web application for tracking daily expenses.

Each user registers/logs in with their own account and manages their own
expenses. A special **admin** user has a separate dashboard with oversight
of all users and their data, plus user-management actions.

## 2. Users and Roles

### 2.1 Regular user

- Has their own account with their own login credentials.
- Logs in to access only their own data.
- Records and manages their own daily expenses (see §3.2).

### 2.2 Admin user

- Has an admin account with elevated privileges.
- Has a dedicated admin dashboard (see §3.3).
- Can view data belonging to all other users.

## 3. Functional Requirements

### 3.1 Authentication and accounts

- A user can log in with their own credentials.
- A user can only access their own expenses and account data.
- A blocked user cannot use the application (see §3.3).
  - Exact block semantics (e.g. blocked at login) — **TBD**.

> Open questions: How do accounts get created (self-registration vs.
> created by an admin)? How is the first admin account created?
> Password rules / recovery flow?

### 3.2 Expense management (regular user)

Each user can, for their own expenses:

- **Add** an expense.
- **Edit** an expense.
- **Delete** an expense.
- **View** their expenses.

An expense captures:

| Field          | Notes                          |
|----------------|--------------------------------|
| Title / description | What the expense was for |
| Amount         | Monetary value of the expense  |
| Category       | Grouping for the expense       |
| Date           | Date the expense occurred      |
| Note           | Optional free-text note        |
| Payment method | How the expense was paid       |

> Open questions: Are categories predefined, user-created, or both?
> Is editing/deleting limited to any time window?

### 3.3 Admin dashboard

The admin can, from the admin dashboard:

- See data of **all** users (including other users' expenses).
- **Change a user's password.**
- **Delete a user.**
- **Block a user.**

> Open questions: Can the admin also *unblock* a user? When a user is
> deleted, is their expense data deleted with them or retained?
> Can there be more than one admin, and can an admin manage other admins?

### 3.4 Regular-user dashboard

**TBD — not yet specified.**

Candidate features to confirm (none decided yet):

- Total spending for the current month / a selected period
- Breakdown by category
- Spending trends / charts over time
- Search and filtering of expenses
- Export of expense data

## 4. Non-Functional Requirements

- **Per-user isolation:** a regular user must never be able to see or
  modify another user's expenses or account.
- **Role separation:** admin-only actions (viewing all users' data,
  changing passwords, deleting/blocking users) must only be available
  to admin accounts.
- **Credential security:** passwords must not be stored in plain text
  and must be changeable by the admin (see §3.3).
- **Platform:** the application is a web app, accessed through a browser
  after login.

## 5. Out of Scope

**TBD — not yet specified.**

The following have not been decided either way and must be confirmed
before being treated as in or out of scope:

- Budgets / spending limits and alerts
- Receipt or image uploads
- Multi-currency support
- Sharing expenses/accounts between users
- Recurring expenses / reminders
- Import/export and third-party integrations (e.g. bank sync)
- Native mobile apps

## 6. Open Questions

1. Regular-user dashboard: which metrics, charts, search/filter, and
   export features are wanted? (§3.4)
2. Account creation: self-registration or admin-created? How is the
   first admin created?
3. Categories: predefined, user-created, or both?
4. Block semantics: what exactly happens when a user is blocked, and
   can an admin unblock them?
5. User deletion: is the deleted user's expense data removed too?
6. Multiple admins: allowed or exactly one admin account?
7. Out of scope: confirm the list in §5.

## 7. Status

Draft — created from initial requirements discussion. Sections marked
**TBD** / open questions above still need decisions before development
of those areas begins.
