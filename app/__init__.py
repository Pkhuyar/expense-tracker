"""Application factory — skeleton for the database layer.

Wires config + the SQLAlchemy extension + DB CLI commands only.
Blueprints (auth / expenses / admin) and login handling belong to the
backend branch and are intentionally absent here.
"""

from pathlib import Path

from flask import Flask

from .config import Config
from .extensions import db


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


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    _ensure_sqlite_dir(app)
    db.init_app(app)

    # Import models so metadata is populated before create_all()/CLI run.
    from . import models  # noqa: F401

    from .cli import register_cli

    register_cli(app)
    return app
