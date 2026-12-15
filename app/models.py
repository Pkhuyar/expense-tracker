"""Database models — the entire database layer (design §2).

Three tables only: ``users``, ``categories``, ``expenses``.

Design decisions encoded here:
- Money is integer ``amount_cents`` (never floats), CHECK ``> 0``.
- Deleting a user cascades (DB-level ``ON DELETE CASCADE``) to their
  categories and expenses.
- Deleting a category that still has expenses is RESTRICTed at the DB.
- ``role`` is 'user' | 'admin' (CHECK); multiple admins allowed.
- Passwords are only ever stored as Werkzeug hashes (spec §4).
"""

from datetime import date, datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

#: Seeded per-user on registration (registration itself is backend-layer;
#: the backend branch imports this list).
DEFAULT_CATEGORIES = [
    "Food",
    "Transport",
    "Housing",
    "Utilities",
    "Entertainment",
    "Health",
    "Shopping",
    "Other",
]

#: Fixed list validated in app code by the backend layer (design §2).
PAYMENT_METHODS = ["Cash", "Card", "UPI", "Bank Transfer", "Other"]

ROLES = ("user", "admin")


def _utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('user', 'admin')", name="ck_users_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    is_blocked = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    # passive_deletes: let the DB's ON DELETE CASCADE do the work.
    categories = db.relationship(
        "Category",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    expenses = db.relationship(
        "Expense",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f"<User {self.username!r} role={self.role!r}>"


class Category(db.Model):
    __tablename__ = "categories"
    __table_args__ = (
        db.UniqueConstraint("user_id", "name", name="uq_categories_user_name"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)

    user = db.relationship("User", back_populates="categories")
    # passive_deletes: DB RESTRICT on expenses.category_id must fire,
    # not an ORM nullify attempt.
    expenses = db.relationship(
        "Expense", back_populates="category", passive_deletes=True
    )

    def __repr__(self):
        return f"<Category {self.name!r} user_id={self.user_id}>"


class Expense(db.Model):
    __tablename__ = "expenses"
    __table_args__ = (
        db.CheckConstraint("amount_cents > 0", name="ck_expenses_amount_positive"),
        db.CheckConstraint(
            "length(trim(title)) > 0", name="ck_expenses_title_not_empty"
        ),
        db.Index("ix_expenses_user_date", "user_id", "expense_date"),
        db.Index("ix_expenses_user_category", "user_id", "category_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_id = db.Column(
        db.Integer,
        db.ForeignKey("categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(255), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    expense_date = db.Column(db.Date, nullable=False, default=date.today)
    payment_method = db.Column(db.String(50), nullable=False)
    note = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    user = db.relationship("User", back_populates="expenses")
    category = db.relationship("Category", back_populates="expenses")

    def __repr__(self):
        return f"<Expense {self.title!r} amount_cents={self.amount_cents}>"
