"""Application factory.

Wires config + extensions + CLI commands (database layer) and registers
the backend blueprints (auth / expenses / admin). Templates are the
frontend branch's layer; this branch registers only the small Jinja
filter design §4 calls for (``amount``: cents -> display string).
"""

from pathlib import Path

from flask import Flask

from .config import Config
from .extensions import db, login_manager


def _ensure_sqlite_dir(app):
    uri = app.config.get("SQLALCHEMY_DATABASE_URI", "")
    # sqlite:////abs/path.db -> /abs/path.db ; sqlite:///rel.db -> rel.db
    if uri.startswith("sqlite:///"):
        path = uri[len("sqlite:///"):]
        if path and path != ":memory:":
            parent = Path(path).parent
            # anchor relative paths at the instance folder, like Flask does
            if not parent.is_absolute():
                parent = Path(app.instance_path) / parent
            parent.mkdir(parents=True, exist_ok=True)


def _format_amount_cents(cents):
    """1234 -> '12.34' (design §5.1: conversion happens for display only)."""
    cents = int(cents)
    sign = "-" if cents < 0 else ""
    cents = abs(cents)
    return f"{sign}{cents // 100}.{cents % 100:02d}"


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    _ensure_sqlite_dir(app)
    db.init_app(app)
    login_manager.init_app(app)

    # Import models so metadata is populated before create_all()/CLI run.
    from . import models  # noqa: F401

    from .cli import register_cli

    register_cli(app)

    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .expenses import bp as expenses_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(admin_bp)

    app.jinja_env.filters["amount"] = _format_amount_cents
    return app
