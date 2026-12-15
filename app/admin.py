"""Admin blueprint: user oversight and management (design §3).

Every route requires login plus the ``admin`` role — the guard lives
here, in exactly one place, so non-admins get 403 (design §1).
Refusals: an admin cannot delete or block their own account, and cannot
delete/block the last admin (block refusals confirmed for this branch).
"""

import functools

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from .extensions import db
from .models import Expense, User

bp = Blueprint("admin", __name__, url_prefix="/admin")


def admin_required(view):
    @functools.wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def _get_user_or_404(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


def _unblocked_admin_count():
    return User.query.filter_by(role="admin", is_blocked=False).count()


def _admin_count():
    return User.query.filter_by(role="admin").count()


@bp.route("/", methods=["GET"])
@admin_required
def users():
    rows = (
        db.session.query(User, func.count(Expense.id).label("expense_count"))
        .outerjoin(Expense, Expense.user_id == User.id)
        .group_by(User.id)
        .order_by(User.created_at, User.id)
        .all()
    )
    return render_template("admin/users.html", users=rows)


@bp.route("/users/<int:user_id>", methods=["GET"])
@admin_required
def user_detail(user_id):
    user = _get_user_or_404(user_id)
    expenses = (
        Expense.query.filter_by(user_id=user.id)
        .order_by(
            Expense.expense_date.desc(),
            Expense.created_at.desc(),
            Expense.id.desc(),
        )
        .all()
    )
    return render_template("admin/user_detail.html", user=user, expenses=expenses)


@bp.route("/users/<int:user_id>/block", methods=["POST"])
@admin_required
def block_user(user_id):
    user = _get_user_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot block your own account.")
    elif (
        user.role == "admin"
        and not user.is_blocked
        and _unblocked_admin_count() <= 1
    ):
        flash("You cannot block the last admin account.")
    else:
        user.is_blocked = True
        db.session.commit()
        flash(f"User {user.username!r} blocked.")
    return redirect(url_for("admin.user_detail", user_id=user.id))


@bp.route("/users/<int:user_id>/unblock", methods=["POST"])
@admin_required
def unblock_user(user_id):
    user = _get_user_or_404(user_id)
    user.is_blocked = False
    db.session.commit()
    flash(f"User {user.username!r} unblocked.")
    return redirect(url_for("admin.user_detail", user_id=user.id))


@bp.route("/users/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def reset_password(user_id):
    user = _get_user_or_404(user_id)
    new_password = request.form.get("new_password", "")
    if not new_password:
        flash("A new password is required.")
    else:
        user.set_password(new_password)
        db.session.commit()
        flash(f"Password updated for user {user.username!r}.")
    return redirect(url_for("admin.user_detail", user_id=user.id))


@bp.route("/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def delete_user(user_id):
    user = _get_user_or_404(user_id)
    if user.id == current_user.id:
        flash("You cannot delete your own account.")
        return redirect(url_for("admin.user_detail", user_id=user.id))
    if user.role == "admin" and _admin_count() <= 1:
        flash("You cannot delete the last admin account.")
        return redirect(url_for("admin.user_detail", user_id=user.id))
    username = user.username
    db.session.delete(user)  # cascades to categories + expenses (FK ON DELETE CASCADE)
    db.session.commit()
    flash(f"User {username!r} deleted.")
    return redirect(url_for("admin.users"))
