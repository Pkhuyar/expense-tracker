"""Admin blueprint tests (design §3 Admin, §7 Backend).

Guards (non-admin 403, anonymous redirected) + block/unblock,
reset-password, delete with self-delete and last-admin refusals.
"""

from app.extensions import db
from app.models import Category, Expense, User


def _admin(app, make_user, login_user, username="root"):
    admin = make_user(username=username, password="admin-pw", role="admin")
    login_user(username, "admin-pw")
    return admin


def test_anonymous_redirected_from_admin(client):
    resp = client.get("/admin/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_non_admin_gets_403_on_all_admin_routes(client, app, make_user, login_user):
    alice = make_user(username="alice")
    login_user("alice", "secret-pw")
    assert client.get("/admin/").status_code == 403
    assert client.get(f"/admin/users/{alice.id}").status_code == 403
    assert client.post(f"/admin/users/{alice.id}/block").status_code == 403
    assert client.post(f"/admin/users/{alice.id}/delete").status_code == 403
    with app.app_context():
        assert db.session.get(User, alice.id).is_blocked is False


def test_admin_user_list_and_detail(app, client, make_user, make_expense, login_user, rendered):
    _admin(app, make_user, login_user)
    alice = make_user(username="alice")
    make_expense(user=alice, title="Lunch")
    make_expense(user=alice, title="Dinner")

    resp = client.get("/admin/")
    assert resp.status_code == 200
    rows = {user.username: count for user, count in rendered[-1][1]["users"]}
    assert rows["alice"] == 2
    assert rows["root"] == 0

    resp = client.get(f"/admin/users/{alice.id}")
    assert resp.status_code == 200
    ctx = rendered[-1][1]
    assert ctx["user"].username == "alice"
    assert {e.title for e in ctx["expenses"]} == {"Lunch", "Dinner"}
    assert client.get("/admin/users/99999").status_code == 404


def test_admin_block_and_unblock_user(app, client, make_user, login_user):
    _admin(app, make_user, login_user)
    alice = make_user(username="alice")
    resp = client.post(f"/admin/users/{alice.id}/block")
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(User, alice.id).is_blocked is True
    client.post(f"/admin/users/{alice.id}/unblock")
    with app.app_context():
        assert db.session.get(User, alice.id).is_blocked is False


def test_admin_cannot_block_self_or_last_admin(app, client, make_user, login_user):
    admin = _admin(app, make_user, login_user)
    resp = client.post(f"/admin/users/{admin.id}/block")
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(User, admin.id).is_blocked is False

    # With a second admin present, root2 can block root (root is neither
    # root2 nor the last unblocked admin at that moment).
    other = make_user(username="root2", password="admin-pw", role="admin")
    client.post("/logout")
    login_user("root2", "admin-pw")
    client.post(f"/admin/users/{admin.id}/block")
    with app.app_context():
        assert db.session.get(User, admin.id).is_blocked is True
    # root2 is now the last unblocked admin; blocking themselves is refused.
    client.post(f"/admin/users/{other.id}/block")
    with app.app_context():
        assert db.session.get(User, other.id).is_blocked is False


def test_admin_reset_password(app, client, make_user, login_user):
    _admin(app, make_user, login_user)
    alice = make_user(username="alice", password="old-pw")
    resp = client.post(f"/admin/users/{alice.id}/reset-password", data={"new_password": "new-pw"})
    assert resp.status_code == 302
    with app.app_context():
        user = db.session.get(User, alice.id)
        assert user.check_password("new-pw")
        assert not user.check_password("old-pw")
    # empty new password is refused, old one kept
    client.post(f"/admin/users/{alice.id}/reset-password", data={"new_password": ""})
    with app.app_context():
        assert db.session.get(User, alice.id).check_password("new-pw")


def test_admin_delete_user_cascades(app, client, make_user, make_category, make_expense, login_user):
    _admin(app, make_user, login_user)
    alice = make_user(username="alice")
    cat = make_category(user=alice)
    make_expense(user=alice, category=cat)
    resp = client.post(f"/admin/users/{alice.id}/delete")
    assert resp.status_code == 302
    assert "/admin/" in resp.headers["Location"]
    with app.app_context():
        assert db.session.get(User, alice.id) is None
        assert Category.query.filter_by(user_id=alice.id).count() == 0
        assert Expense.query.filter_by(user_id=alice.id).count() == 0


def test_admin_cannot_delete_self(app, client, make_user, login_user):
    admin = _admin(app, make_user, login_user)
    resp = client.post(f"/admin/users/{admin.id}/delete")
    assert resp.status_code == 302
    with app.app_context():
        assert db.session.get(User, admin.id) is not None


def test_admin_cannot_delete_last_admin(app, client, make_user, login_user):
    # root is the only admin, root2 is a plain user: root still cannot be
    # deleted by... only an admin can call this, and the only admin would
    # be deleting themselves (covered above). So: two admins, admin A
    # deletes admin B (allowed, one admin remains), then A is last admin.
    admin = _admin(app, make_user, login_user)
    other = make_user(username="root2", password="admin-pw", role="admin")
    client.post(f"/admin/users/{other.id}/delete")
    with app.app_context():
        assert db.session.get(User, other.id) is None
        remaining = User.query.filter_by(role="admin").count()
        assert remaining == 1
    # self-delete refusal keeps the last admin in place
    client.post(f"/admin/users/{admin.id}/delete")
    with app.app_context():
        assert db.session.get(User, admin.id) is not None
