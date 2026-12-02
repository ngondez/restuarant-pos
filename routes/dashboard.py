# routes/dashboard.py
from flask import Blueprint, render_template, redirect, url_for
from flask_login import login_required
from datetime import datetime, timedelta
from extensions import db
from models import Order, Stock, Product, Expense

from sqlalchemy import func


bp = Blueprint("dashboard", __name__)

@bp.route("/")
@login_required
def index():
    from flask_login import current_user
    if not current_user.is_admin():
        return redirect(url_for("pos.pos"))
    CATEGORY_TO_LOC = {
        "menu": "kitchen",
        "resale": "store"
    }

    # Today window (UTC) [00:00:00, 24:00:00)
    today = datetime.utcnow().date()
    start_of_day = datetime(today.year, today.month, today.day)
    end_of_day = start_of_day + timedelta(days=1)

    # Closed sales only
    sales_q = (
        db.session.query(Order)
        .filter(
            Order.status == "closed",
            Order.ts >= start_of_day,
            Order.ts < end_of_day,
        )
    )

    # Totals
    total = sum(o.total_cents for o in sales_q.all())
    sales_count = db.session.query(func.count(Order.id)).filter(
        Order.status == "closed",
        Order.ts >= start_of_day,
        Order.ts < end_of_day,
    ).scalar() or 0

    # Low stock (location-aware)
    all_low = (
        db.session.query(Stock, Product)
        .join(Product, Stock.product_id == Product.id)
        .filter(Stock.qty <= 1.0)
        .all()
    )
    low = [
        (s, p)
        for s, p in all_low
        if s.location == CATEGORY_TO_LOC.get(p.category)
    ]

    # Expenses today
    expenses_today = db.session.query(func.sum(Expense.amount_cents)).filter(
        Expense.ts >= start_of_day,
        Expense.ts < end_of_day
    ).scalar() or 0

    return render_template(
        "dashboard.html",
        sales_today_cents=total,
        sales_today_count=sales_count,
        expenses_today_cents=expenses_today,
        low=low,
    )
