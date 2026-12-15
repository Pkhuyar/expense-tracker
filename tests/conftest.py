"""Isolated app + temp SQLite DB fixture (design §7)."""

import pytest

from app import create_app
from app.extensions import db
from app.models import Category, Expense, User


@pytest.fixture()
def app(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{tmp_path / 'test.db'}",
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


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
