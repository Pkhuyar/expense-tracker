# Expense Tracker

Python expense tracker, built with spec-driven development.

## Docs

- Spec: docs/spec.md
- Design: docs/design.md
  Read both before starting any feature.

## Stack

- Python 3.12, Flask
- SQLite (via sqlite3 or SQLAlchemy, pick one and be consistent)
- Jinja2 templates + Tailwind CSS
- pytest for tests

## Workflow rules

- One feature per branch and session (database, backend, frontend).
- Implement only the layer I ask for. Do not touch other layers.
- If the code and the spec disagree, ask me before changing either.

## Commands

- Run app: [command] _(backend branch)_
- Run tests: `pytest`
- Init DB: `flask init-db`
- Create admin: `flask create-admin <username> <password>`
