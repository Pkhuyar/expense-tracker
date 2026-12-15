"""CLI commands for the database layer (design §3, CLI table).

- ``flask init-db`` — create tables (``db.create_all()``; no Alembic in v1).
- ``flask create-admin <username> <password>`` — create/promote an admin.
  This is the only way the first admin exists; never via public signup.
"""

import click
from flask.cli import with_appcontext

from .extensions import db
from .models import User


def register_cli(app):
    app.cli.add_command(init_db)
    app.cli.add_command(create_admin)


@click.command("init-db")
@with_appcontext
def init_db():
    """Create all database tables."""
    db.create_all()
    click.echo("Initialized the database.")


@click.command("create-admin")
@click.argument("username")
@click.argument("password")
@with_appcontext
def create_admin(username, password):
    """Create an admin user, or promote an existing user to admin."""
    user = User.query.filter_by(username=username).first()
    if user is None:
        user = User(username=username, role="admin")
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Created admin user {username!r}.")
    else:
        user.role = "admin"
        user.set_password(password)
        db.session.commit()
        click.echo(f"Promoted user {username!r} to admin and reset password.")
