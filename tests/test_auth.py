"""Auth blueprint tests (design §3 Auth, §7 Backend).

Registration seeds categories; login refuses blocked users; role can
never arrive via the registration form; blocked users are cut
mid-session on their next request.
"""

from app.extensions import db
from app.models import DEFAULT_CATEGORIES, Category, User


def test_register_creates_user_and_seeds_categories(client, app):
    resp = client.post("/register", data={"username": "alice", "password": "pw"})
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    with app.app_context():
        user = User.query.filter_by(username="alice").one()
        assert user.role == "user"
        assert user.check_password("pw")
        names = {c.name for c in Category.query.filter_by(user_id=user.id)}
        assert names == set(DEFAULT_CATEGORIES)


def test_register_ignores_submitted_admin_role(client, app):
    client.post(
        "/register",
        data={"username": "mallory", "password": "pw", "role": "admin"},
    )
    with app.app_context():
        user = User.query.filter_by(username="mallory").one()
        assert user.role == "user"


def test_register_duplicate_username_rejected(client, app, make_user):
    make_user(username="alice")
    resp = client.post("/register", data={"username": "alice", "password": "pw"})
    assert resp.status_code == 400
    with app.app_context():
        assert User.query.filter_by(username="alice").count() == 1


def test_register_empty_fields_rejected(client, app):
    resp = client.post("/register", data={"username": "  ", "password": ""})
    assert resp.status_code == 400
    with app.app_context():
        assert User.query.count() == 0


def test_login_success_redirects_to_dashboard(client, app, make_user):
    make_user(username="alice", password="secret-pw")
    resp = client.post("/login", data={"username": "alice", "password": "secret-pw"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"


def test_login_wrong_password_rejected_and_not_logged_in(client, app, make_user):
    make_user(username="alice", password="secret-pw")
    resp = client.post("/login", data={"username": "alice", "password": "nope"})
    assert resp.status_code == 400
    # not logged in: the protected dashboard redirects to /login
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_login_blocked_user_refused(client, app, make_user):
    make_user(username="alice", password="secret-pw", is_blocked=True)
    resp = client.post("/login", data={"username": "alice", "password": "secret-pw"})
    assert resp.status_code == 400


def test_blocked_user_cut_on_next_request(client, app, make_user):
    user = make_user(username="alice", password="secret-pw")
    client.post("/login", data={"username": "alice", "password": "secret-pw"})
    assert client.get("/").status_code == 200
    db.session.get(User, user.id).is_blocked = True
    db.session.commit()
    # The fixture keeps one app context alive for the whole test, so
    # Flask-Login's per-context cached user would survive into the next
    # request. Pop/re-push it to simulate what a real server does between
    # requests (each request gets a fresh context + session).
    from flask.ctx import _cv_app

    ctx = _cv_app.get(None)
    assert ctx is not None
    ctx.pop()
    try:
        resp = client.get("/")
    finally:
        ctx.push()
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_protected_pages_require_login(client, app):
    for path in ("/", "/expenses", "/expenses/new", "/categories"):
        resp = client.get(path)
        assert resp.status_code == 302, path
        assert "/login" in resp.headers["Location"]


def test_logout_is_post_only_and_ends_session(client, app, make_user):
    make_user(username="alice", password="secret-pw")
    client.post("/login", data={"username": "alice", "password": "secret-pw"})
    assert client.get("/logout").status_code == 405
    resp = client.post("/logout")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]
    assert client.get("/").status_code == 302
