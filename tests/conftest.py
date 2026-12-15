"""Isolated app + temp SQLite DB fixture (design §7).

Plus backend-branch helpers: a test client, a login helper, and stub
templates. Templates are the frontend branch's layer (design §6), so
backend tests render Jinja stubs and assert on the context captured via
the ``template_rendered`` signal instead of page HTML.
"""

import pytest
from flask.signals import template_rendered
from jinja2 import ChoiceLoader, DictLoader

from app import create_app
from app.extensions import db
from app.models import Category, Expense, User

#: Backend tests never assert on real HTML (frontend branch owns pages);
#: these stubs only need to exist so render_template() succeeds.
STUB_TEMPLATES = [
    "auth/login.html",
    "auth/register.html",
    "expenses/dashboard.html",
    "expenses/list.html",
    "expenses/form.html",
    "expenses/categories.html",
    "admin/users.html",
    "admin/user_detail.html",
]


@pytest.fixture()
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
        }
    )
    app.jinja_env.loader = ChoiceLoader(
        [DictLoader({name: "stub template\n" for name in STUB_TEMPLATES}), app.jinja_env.loader]
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def rendered(app):
    """Record (template_name, context) for every render_template call."""
    records = []

    def _record(sender, template, context, **extra):
        records.append((template.name if template is not None else None, dict(context)))

    template_rendered.connect(_record, sender=app)
    yield records
    template_rendered.disconnect(_record, sender=app)


@pytest.fixture()
def login_user(client):
    """Factory: login_user('alice', 'secret-pw') posts to /login."""

    def _login(username="alice", password="secret-pw"):
        return client.post(
            "/login", data={"username": username, "password": password}
        )

    return _login


@pytest.fixture()
def make_user(app):
    """Factory: make_user(username='alice', password='pw', role='user')."""

    def _make(username="alice", password="secret-pw", role="user", **kwargs):
        user = User(username=username, role=role, **kwargs)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    return _make


@pytest.fixture()
def make_category(app, make_user):
    _users = {}

    def _make(name="Food", user=None, username="alice"):
        if user is None:
            user = _users.get(username)
            if user is None:
                user = make_user(username=username)
                _users[username] = user
        category = Category(name=name, user_id=user.id)
        db.session.add(category)
        db.session.commit()
        return category

    return _make


@pytest.fixture()
def make_expense(app, make_category):
    _categories = {}

    def _make(user=None, category=None, title="Lunch", amount_cents=1200,
              payment_method="UPI", **kwargs):
        if category is None:
            key = user.username if user is not None else "alice"
            category = _categories.get(key)
            if category is None:
                category = make_category(user=user, username=key)
                _categories[key] = category
        if user is None:
            user_id = category.user_id
        else:
            user_id = user.id
        expense = Expense(
            title=title,
            amount_cents=amount_cents,
            payment_method=payment_method,
            user_id=user_id,
            category_id=category.id,
            **kwargs,
        )
        db.session.add(expense)
        db.session.commit()
        return expense

    return _make
