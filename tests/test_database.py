"""Database-layer tests (design §7, "Database" bullet)."""

from datetime import date

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Category, Expense, User


# --- schema -----------------------------------------------------------------

def test_tables_exist(app):
    tables = set(inspect(db.engine).get_table_names())
    assert {"users", "categories", "expenses"} <= tables


def test_expense_dashboard_indexes_exist(app):
    indexes = {ix["name"] for ix in inspect(db.engine).get_indexes("expenses")}
    assert "ix_expenses_user_date" in indexes
    assert "ix_expenses_user_category" in indexes


# --- users ------------------------------------------------------------------

def test_user_defaults(app, make_user):
    user = make_user()
    assert user.role == "user"
    assert user.is_blocked is False
    assert user.created_at is not None


def test_password_is_stored_hashed(app, make_user):
    user = make_user(password="hunter2")
    assert user.password_hash != "hunter2"
    assert user.check_password("hunter2")
    assert not user.check_password("wrong")


def test_duplicate_username_rejected(app, make_user):
    make_user(username="alice")
    dupe = User(username="alice")
    dupe.set_password("pw")
    db.session.add(dupe)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_invalid_role_rejected(app):
    user = User(username="mallory", role="superadmin")
    user.set_password("pw")
    db.session.add(user)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# --- categories -------------------------------------------------------------

def test_duplicate_category_name_per_user_rejected(app, make_user, make_category):
    user = make_user()
    make_category(name="Food", user=user)
    db.session.add(Category(name="Food", user_id=user.id))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_same_category_name_allowed_for_different_users(app, make_user, make_category):
    alice = make_user(username="alice")
    bob = make_user(username="bob")
    make_category(name="Food", user=alice)
    make_category(name="Food", user=bob)  # must not raise
    assert Category.query.filter_by(name="Food").count() == 2


# --- expenses: constraints --------------------------------------------------

def test_expense_defaults(app, make_expense):
    expense = make_expense()
    assert expense.expense_date == date.today()
    assert expense.note is None
    assert expense.created_at is not None
    assert expense.updated_at is not None


@pytest.mark.parametrize("amount_cents", [0, -500])
def test_non_positive_amount_rejected(app, make_expense, make_category, make_user, amount_cents):
    user = make_user()
    category = make_category(user=user)
    db.session.add(
        Expense(
            title="Bad", amount_cents=amount_cents, payment_method="Cash",
            user_id=user.id, category_id=category.id,
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


@pytest.mark.parametrize("title", ["", "   "])
def test_blank_title_rejected(app, make_category, make_user, title):
    user = make_user()
    category = make_category(user=user)
    db.session.add(
        Expense(
            title=title, amount_cents=100, payment_method="Cash",
            user_id=user.id, category_id=category.id,
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_expense_requires_valid_user_and_category(app, make_category):
    category = make_category()
    db.session.add(
        Expense(
            title="Orphan", amount_cents=100, payment_method="Cash",
            user_id=99999, category_id=category.id,
        )
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


# --- FK behaviour: cascade & restrict ---------------------------------------

def test_deleting_user_cascades_to_categories_and_expenses(
    app, make_user, make_category, make_expense
):
    user = make_user()
    category = make_category(user=user)
    make_expense(user=user, category=category)
    user_id = user.id

    db.session.delete(user)
    db.session.commit()

    assert db.session.get(User, user_id) is None
    assert Category.query.filter_by(user_id=user_id).count() == 0
    assert Expense.query.filter_by(user_id=user_id).count() == 0


def test_deleting_in_use_category_is_restricted(app, make_category, make_expense):
    category = make_category()
    make_expense(category=category)

    db.session.delete(category)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
    assert db.session.get(Category, category.id) is not None


def test_deleting_unused_category_succeeds(app, make_category):
    category = make_category()
    db.session.delete(category)
    db.session.commit()
    assert db.session.get(Category, category.id) is None


# --- CLI --------------------------------------------------------------------

def test_init_db_cli_is_idempotent(app):
    result = app.test_cli_runner().invoke(args=["init-db"])
    assert result.exit_code == 0
    assert "Initialized" in result.output


def test_create_admin_cli_creates_hashed_admin(app):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["create-admin", "root", "admin-pw"])
    assert result.exit_code == 0, result.output

    admin = User.query.filter_by(username="root").first()
    assert admin is not None
    assert admin.role == "admin"
    assert admin.password_hash != "admin-pw"
    assert admin.check_password("admin-pw")


def test_create_admin_cli_promotes_existing_user(app, make_user):
    make_user(username="alice")
    result = app.test_cli_runner().invoke(args=["create-admin", "alice", "new-pw"])
    assert result.exit_code == 0, result.output

    admin = User.query.filter_by(username="alice").first()
    assert admin.role == "admin"
    assert admin.check_password("new-pw")
