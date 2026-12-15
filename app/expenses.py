"""Expenses blueprint: dashboard + expense CRUD + categories (design §3).

Own data only: every query is scoped by ``current_user.id``, so another
user's expense/category id behaves as if it does not exist (404).
Money arrives as a decimal string in the form and is converted to integer
cents server-side (design §5.1).
"""

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required, current_user
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .models import PAYMENT_METHODS, Category, Expense

bp = Blueprint("expenses", __name__)


def _month_bounds(day):
    """Return [start, next_start) dates for the month containing ``day``."""
    start = day.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def _parse_amount_cents(raw):
    """'12.34' -> 1234. None for empty/invalid/>2dp/non-positive input."""
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    cents = value * 100
    if cents != cents.to_integral_value():
        return None
    cents_int = int(cents)
    return cents_int if cents_int > 0 else None


def _validate_expense_form(form, user_id):
    """Return (cleaned dict, None) or (None, error message)."""
    title = form.get("title", "").strip()
    if not title:
        return None, "Title is required."

    amount_cents = _parse_amount_cents(form.get("amount", ""))
    if amount_cents is None:
        return None, "Enter a valid amount greater than zero (up to 2 decimal places)."

    try:
        category_id = int(form.get("category_id", ""))
    except ValueError:
        return None, "Please choose a category."
    category = Category.query.filter_by(id=category_id, user_id=user_id).first()
    if category is None:
        return None, "Please choose one of your categories."

    raw_date = form.get("expense_date", "").strip()
    if not raw_date:
        expense_date = date.today()
    else:
        try:
            expense_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
        except ValueError:
            return None, "Enter the date as YYYY-MM-DD."

    payment_method = form.get("payment_method", "")
    if payment_method not in PAYMENT_METHODS:
        return None, "Please choose a valid payment method."

    note = form.get("note", "").strip() or None
    return {
        "title": title,
        "amount_cents": amount_cents,
        "category_id": category.id,
        "expense_date": expense_date,
        "payment_method": payment_method,
        "note": note,
    }, None


def _own_expense_or_404(expense_id):
    expense = Expense.query.filter_by(
        id=expense_id, user_id=current_user.id
    ).first()
    if expense is None:
        from flask import abort

        abort(404)
    return expense


def _own_category_or_404(category_id):
    category = Category.query.filter_by(
        id=category_id, user_id=current_user.id
    ).first()
    if category is None:
        from flask import abort

        abort(404)
    return category


def _form_context(expense=None, errors=None):
    return {
        "expense": expense,
        "errors": errors or [],
        "categories": Category.query.filter_by(user_id=current_user.id)
        .order_by(Category.name)
        .all(),
        "payment_methods": PAYMENT_METHODS,
    }


@bp.route("/", methods=["GET"])
@login_required
def dashboard():
    start, end = _month_bounds(date.today())
    month_query = Expense.query.filter(
        Expense.user_id == current_user.id,
        Expense.expense_date >= start,
        Expense.expense_date < end,
    )
    month_total_cents = (
        month_query.with_entities(func.coalesce(func.sum(Expense.amount_cents), 0))
        .scalar()
        or 0
    )
    month_expense_count = month_query.count()
    category_totals = (
        db.session.query(Category, func.sum(Expense.amount_cents).label("total"))
        .join(Expense, Expense.category_id == Category.id)
        .filter(
            Expense.user_id == current_user.id,
            Expense.expense_date >= start,
            Expense.expense_date < end,
        )
        .group_by(Category.id)
        .order_by(func.sum(Expense.amount_cents).desc())
        .all()
    )
    recent_expenses = (
        Expense.query.filter_by(user_id=current_user.id)
        .order_by(
            Expense.expense_date.desc(),
            Expense.created_at.desc(),
            Expense.id.desc(),
        )
        .limit(5)
        .all()
    )
    return render_template(
        "expenses/dashboard.html",
        month_total_cents=month_total_cents,
        month_expense_count=month_expense_count,
        category_totals=category_totals,
        recent_expenses=recent_expenses,
    )


@bp.route("/expenses", methods=["GET"])
@login_required
def list_expenses():
    query = Expense.query.filter_by(user_id=current_user.id)

    raw_month = request.args.get("month", "").strip()
    selected_month = ""
    if raw_month:
        try:
            parsed = datetime.strptime(raw_month, "%Y-%m").date()
        except ValueError:
            flash("Invalid month filter; showing all expenses.")
        else:
            start, end = _month_bounds(parsed)
            query = query.filter(
                Expense.expense_date >= start, Expense.expense_date < end
            )
            selected_month = raw_month

    raw_category = request.args.get("category_id", "").strip()
    selected_category_id = ""
    if raw_category:
        try:
            category_id = int(raw_category)
        except ValueError:
            flash("Invalid category filter; showing all expenses.")
        else:
            query = query.filter(Expense.category_id == category_id)
            selected_category_id = category_id

    search = request.args.get("q", "").strip()
    if search:
        query = query.filter(Expense.title.ilike(f"%{search}%"))

    expenses = query.order_by(
        Expense.expense_date.desc(), Expense.created_at.desc(), Expense.id.desc()
    ).all()
    return render_template(
        "expenses/list.html",
        expenses=expenses,
        categories=Category.query.filter_by(user_id=current_user.id)
        .order_by(Category.name)
        .all(),
        selected_month=selected_month,
        selected_category_id=selected_category_id,
        query=search,
    )


@bp.route("/expenses/new", methods=["GET", "POST"])
@login_required
def new_expense():
    if request.method == "POST":
        cleaned, error = _validate_expense_form(request.form, current_user.id)
        if error is not None:
            flash(error)
            return render_template("expenses/form.html", **_form_context(errors=[error])), 400
        expense = Expense(user_id=current_user.id, **cleaned)
        db.session.add(expense)
        db.session.commit()
        flash("Expense added.")
        return redirect(url_for("expenses.list_expenses"))
    return render_template("expenses/form.html", **_form_context())


@bp.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(expense_id):
    expense = _own_expense_or_404(expense_id)
    if request.method == "POST":
        cleaned, error = _validate_expense_form(request.form, current_user.id)
        if error is not None:
            flash(error)
            return (
                render_template(
                    "expenses/form.html",
                    **_form_context(expense=expense, errors=[error]),
                ),
                400,
            )
        for field, value in cleaned.items():
            setattr(expense, field, value)
        db.session.commit()
        flash("Expense updated.")
        return redirect(url_for("expenses.list_expenses"))
    return render_template("expenses/form.html", **_form_context(expense=expense))


@bp.route("/expenses/<int:expense_id>/delete", methods=["POST"])
@login_required
def delete_expense(expense_id):
    expense = _own_expense_or_404(expense_id)
    db.session.delete(expense)
    db.session.commit()
    flash("Expense deleted.")
    return redirect(url_for("expenses.list_expenses"))


@bp.route("/categories", methods=["GET", "POST"])
@login_required
def categories():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Category name is required.")
            return redirect(url_for("expenses.categories"))
        duplicate = (
            Category.query.filter_by(user_id=current_user.id)
            .filter(func.lower(Category.name) == name.lower())
            .first()
        )
        if duplicate is not None:
            flash("You already have a category with that name.")
            return (
                render_template(
                    "expenses/categories.html",
                    categories=Category.query.filter_by(user_id=current_user.id)
                    .order_by(Category.name)
                    .all(),
                    errors=["You already have a category with that name."],
                ),
                400,
            )
        db.session.add(Category(name=name, user_id=current_user.id))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("You already have a category with that name.")
            return redirect(url_for("expenses.categories"))
        flash("Category added.")
        return redirect(url_for("expenses.categories"))
    return render_template(
        "expenses/categories.html",
        categories=Category.query.filter_by(user_id=current_user.id)
        .order_by(Category.name)
        .all(),
        errors=[],
    )


@bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@login_required
def delete_category(category_id):
    category = _own_category_or_404(category_id)
    db.session.delete(category)
    try:
        db.session.commit()
    except IntegrityError:
        # RESTRICT: a category still used by expenses cannot be deleted.
        db.session.rollback()
        flash("This category is in use by existing expenses and cannot be deleted.")
        return redirect(url_for("expenses.categories"))
    flash("Category deleted.")
    return redirect(url_for("expenses.categories"))
