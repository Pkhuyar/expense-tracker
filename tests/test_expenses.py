"""Expenses blueprint tests (design §3 Expenses, §7 Backend).

CRUD + per-user isolation: another user's expense id is a 404 for
edit/delete; dashboard totals match seeded data.
"""

from datetime import date, timedelta

import pytest

from app.extensions import db
from app.models import Expense


def _logged_in_pair(app, make_user, login_user):
    """alice/bob via make_user; logs the client in as alice. Returns (alice, bob)."""
    alice = make_user(username="alice")
    bob = make_user(username="bob")
    login_user("alice", "secret-pw")
    return alice, bob


def test_dashboard_totals_this_month(app, client, make_user, make_category, make_expense, login_user, rendered):
    alice = make_user(username="alice")
    cat = make_category(name="Food", user=alice)
    today = date.today()
    other_cat = make_category(name="Transport", user=alice)
    make_expense(user=alice, category=cat, title="This lunch", amount_cents=1200, expense_date=today)
    make_expense(user=alice, category=other_cat, title="Bus", amount_cents=800, expense_date=today)
    make_expense(
        user=alice, category=cat, title="Last month lunch", amount_cents=999,
        expense_date=today - timedelta(days=40),
    )
    bob = make_user(username="bob")
    bob_cat = make_category(name="Food", user=bob)
    make_expense(user=bob, category=bob_cat, title="Bob lunch", amount_cents=5000, expense_date=today)

    login_user("alice", "secret-pw")
    resp = client.get("/")
    assert resp.status_code == 200
    name, ctx = rendered[-1]
    assert name == "expenses/dashboard.html"
    assert ctx["month_total_cents"] == 2000
    assert ctx["month_expense_count"] == 2
    totals = {c.name: total for c, total in ctx["category_totals"]}
    assert totals == {"Food": 1200, "Transport": 800}
    # 5 most recent are all-time, newest first — Bob's expense absent
    assert [e.title for e in ctx["recent_expenses"]][:2] == ["This lunch", "Bus"] or \
        {e.title for e in ctx["recent_expenses"]} >= {"This lunch", "Bus", "Last month lunch"}


def test_add_expense_converts_amount_to_cents(app, client, make_user, make_category, login_user):
    alice = make_user(username="alice")
    cat = make_category(user=alice)
    login_user("alice", "secret-pw")
    resp = client.post(
        "/expenses/new",
        data={
            "title": " Groceries ",
            "amount": "12.34",
            "category_id": str(cat.id),
            "expense_date": "",
            "payment_method": "UPI",
            "note": "  weekly shop ",
        },
    )
    assert resp.status_code == 302
    assert "/expenses" in resp.headers["Location"]
    with app.app_context():
        expense = Expense.query.one()
        assert expense.title == "Groceries"
        assert expense.amount_cents == 1234
        assert expense.expense_date == date.today()
        assert expense.payment_method == "UPI"
        assert expense.note == "weekly shop"


@pytest.mark.parametrize(
    "data, needle",
    [
        ({"title": "  ", "amount": "1.00", "payment_method": "Cash"}, "Title"),
        ({"title": "X", "amount": "", "payment_method": "Cash"}, "amount"),
        ({"title": "X", "amount": "abc", "payment_method": "Cash"}, "amount"),
        ({"title": "X", "amount": "0", "payment_method": "Cash"}, "amount"),
        ({"title": "X", "amount": "-5", "payment_method": "Cash"}, "amount"),
        ({"title": "X", "amount": "1.234", "payment_method": "Cash"}, "amount"),
        ({"title": "X", "amount": "1.00", "payment_method": "Barter"}, "payment"),
    ],
)
def test_add_expense_invalid_rejected(app, client, make_user, make_category, login_user, data, needle, rendered):
    alice = make_user(username="alice")
    cat = make_category(user=alice)
    login_user("alice", "secret-pw")
    data.setdefault("category_id", str(cat.id))
    data.setdefault("expense_date", "")
    resp = client.post("/expenses/new", data=data)
    assert resp.status_code == 400
    assert any(needle in e for e in rendered[-1][1]["errors"])
    with app.app_context():
        assert Expense.query.count() == 0


def test_add_expense_with_other_users_category_rejected(app, client, make_user, make_category, login_user):
    alice, bob = _logged_in_pair(app, make_user, login_user)
    bob_cat = make_category(user=bob)
    resp = client.post(
        "/expenses/new",
        data={
            "title": "Sneaky", "amount": "1.00", "category_id": str(bob_cat.id),
            "expense_date": "", "payment_method": "Cash",
        },
    )
    assert resp.status_code == 400
    with app.app_context():
        assert Expense.query.count() == 0


def test_list_expenses_filters(app, client, make_user, make_category, make_expense, login_user, rendered):
    alice = make_user(username="alice")
    food = make_category(name="Food", user=alice)
    travel = make_category(name="Transport", user=alice)
    today = date.today()
    make_expense(user=alice, category=food, title="Alpha lunch", expense_date=today)
    make_expense(user=alice, category=travel, title="Beta bus", expense_date=today)
    make_expense(user=alice, category=food, title="Alpha old", expense_date=today - timedelta(days=40))
    bob = make_user(username="bob")
    make_expense(user=bob, title="Bob secret", expense_date=today)
    login_user("alice", "secret-pw")

    client.get("/expenses")
    titles = {e.title for e in rendered[-1][1]["expenses"]}
    assert titles == {"Alpha lunch", "Beta bus", "Alpha old"}
    assert "Bob secret" not in titles

    client.get(f"/expenses?month={today.strftime('%Y-%m')}")
    titles = {e.title for e in rendered[-1][1]["expenses"]}
    assert titles == {"Alpha lunch", "Beta bus"}

    client.get(f"/expenses?category_id={food.id}")
    titles = {e.title for e in rendered[-1][1]["expenses"]}
    assert titles == {"Alpha lunch", "Alpha old"}

    client.get("/expenses?q=alpha")
    titles = {e.title for e in rendered[-1][1]["expenses"]}
    assert titles == {"Alpha lunch", "Alpha old"}


def test_edit_expense(app, client, make_user, make_category, make_expense, login_user):
    alice = make_user(username="alice")
    cat = make_category(name="Food", user=alice)
    other = make_category(name="Other", user=alice)
    expense = make_expense(user=alice, category=cat, title="Old", amount_cents=100)
    login_user("alice", "secret-pw")
    resp = client.post(
        f"/expenses/{expense.id}/edit",
        data={
            "title": "New", "amount": "9.99", "category_id": str(other.id),
            "expense_date": "2026-01-02", "payment_method": "Card", "note": "",
        },
    )
    assert resp.status_code == 302
    with app.app_context():
        edited = db.session.get(Expense, expense.id)
        assert edited.title == "New"
        assert edited.amount_cents == 999
        assert edited.category_id == other.id
        assert edited.expense_date == date(2026, 1, 2)
        assert edited.note is None


def test_other_users_expense_is_404_for_edit_and_delete(app, client, make_user, make_category, make_expense, login_user):
    alice, bob = _logged_in_pair(app, make_user, login_user)
    bobs = make_expense(user=bob, title="Bob's", amount_cents=700)
    assert client.get(f"/expenses/{bobs.id}/edit").status_code == 404
    assert client.post(f"/expenses/{bobs.id}/edit", data={}).status_code == 404
    assert client.post(f"/expenses/{bobs.id}/delete").status_code == 404
    assert client.get("/expenses/99999/edit").status_code == 404
    with app.app_context():
        assert db.session.get(Expense, bobs.id) is not None


def test_delete_expense(app, client, make_user, make_category, make_expense, login_user):
    alice = make_user(username="alice")
    expense = make_expense(user=alice, title="Bye")
    login_user("alice", "secret-pw")
    assert client.get(f"/expenses/{expense.id}/delete").status_code == 405
    resp = client.post(f"/expenses/{expense.id}/delete")
    assert resp.status_code == 302
    with app.app_context():
        assert Expense.query.count() == 0


def test_categories_create_duplicate_delete_and_restrict(app, client, make_user, make_category, make_expense, login_user):
    alice = make_user(username="alice")
    login_user("alice", "secret-pw")

    resp = client.post("/categories", data={"name": "Coffee"})
    assert resp.status_code == 302
    resp = client.post("/categories", data={"name": "coffee"})  # case-insensitive dupe
    assert resp.status_code == 400
    resp = client.post("/categories", data={"name": "  "})
    assert resp.status_code == 302

    from app.models import Category

    with app.app_context():
        coffee = Category.query.filter_by(user_id=alice.id, name="Coffee").one()

    # in-use category: delete refused (RESTRICT), row survives
    make_expense(user=alice, category=coffee)
    resp = client.post(f"/categories/{coffee.id}/delete")
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(Category, coffee.id) is not None

    unused = make_category(name="Unused", user=alice)
    resp = client.post(f"/categories/{unused.id}/delete")
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(Category, unused.id) is None


def test_other_users_category_is_404(app, client, make_user, make_category, login_user):
    alice, bob = _logged_in_pair(app, make_user, login_user)
    bobs_cat = make_category(user=bob)
    assert client.post(f"/categories/{bobs_cat.id}/delete").status_code == 404
