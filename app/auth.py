"""Auth blueprint: register / login / logout (design §3).

Self-registration always creates a plain ``'user'`` — any submitted
``role`` field is ignored, so signup can never mint an admin (design §5.3).
Registration seeds the user's categories with ``DEFAULT_CATEGORIES``.
Blocked users are refused at login, and the user loader returns ``None``
for them, so an already-active session is cut on the next request.
"""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .extensions import db, login_manager
from .models import DEFAULT_CATEGORIES, Category, User

bp = Blueprint("auth", __name__)


@login_manager.user_loader
def load_user(user_id):
    try:
        user = db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None
    if user is None or user.is_blocked:
        return None
    return user


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not username or not password:
            flash("Username and password are required.")
            return render_template("auth/register.html", errors=[]), 400
        if User.query.filter_by(username=username).first() is not None:
            flash("Username already taken.")
            return render_template("auth/register.html", errors=[]), 400

        user = User(username=username, role="user")
        user.set_password(password)
        db.session.add(user)
        db.session.flush()  # get user.id for the seeded categories
        for name in DEFAULT_CATEGORIES:
            db.session.add(Category(name=name, user_id=user.id))
        db.session.commit()
        flash("Registration successful. Please log in.")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", errors=[])


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("expenses.dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = User.query.filter_by(username=username).first()
        if user is not None and user.check_password(password):
            if user.is_blocked:
                flash("This account is blocked. Please contact an admin.")
                return render_template("auth/login.html", errors=[]), 400
            login_user(user)
            return redirect(url_for("expenses.dashboard"))
        flash("Invalid username or password.")
        return render_template("auth/login.html", errors=[]), 400
    return render_template("auth/login.html", errors=[])


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
