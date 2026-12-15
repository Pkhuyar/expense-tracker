"""Shared extensions.

SQLite does not enforce foreign keys by default (it is a per-connection
setting), so CASCADE / RESTRICT declared in ``models.py`` would silently
do nothing without this listener. ``login_manager`` (Flask-Login) is the
backend layer's session handling.
"""

from flask_login import LoginManager
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    # Only SQLite connections expose this cursor API; guard so other
    # drivers (if ever used) are unaffected.
    cursor = getattr(dbapi_connection, "cursor", None)
    if cursor is None:
        return
    try:
        cur = dbapi_connection.cursor()
    except Exception:
        return
    try:
        cur.execute("PRAGMA foreign_keys=ON")
    finally:
        cur.close()
