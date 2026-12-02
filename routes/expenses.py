# routes/expenses.py

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash,
    send_file
)
from flask_login import login_required, current_user
from extensions import db
from models import Expense, ExpenseCategory, Product, User, CashShift
from utils import admin_required, money_to_cents, cents_to_money, EXPENSE_CATEGORIES
import io
import pandas as pd
from utils_email import send_email, send_excel_report
from datetime import datetime, timedelta
from exporter import df_to_excel_response

bp = Blueprint("expenses", __name__, url_prefix="/expenses")

@bp.route("/", methods=["GET", "POST"])
@login_required
@admin_required
def list_expenses():
    if request.method == "POST":
        category = request.form["category"]
        amount_cents = money_to_cents(request.form["amount"])
        note = request.form.get("note", "")
        payment_method=request.form.get("payment_method","cash")
        if payment_method not in {"cash","mpesa","other"}: payment_method="other"
        shift=CashShift.query.filter_by(user_id=current_user.id,is_open=True).first() if payment_method=="cash" else None
        db.session.add(Expense(category=category, amount_cents=amount_cents, note=note, payment_method=payment_method, cash_shift_id=shift.id if shift else None))
        db.session.commit()
        flash("Expense added", "success")
        return redirect(url_for("expenses.list_expenses"))

    # 🗓️ Date filters (default = current month)
    today = datetime.now()
    start_str = request.args.get("start")
    end_str = request.args.get("end")

    if start_str:
        start = datetime.fromisoformat(start_str)
    else:
        start = datetime(today.year, today.month, 1)  # first of this month

    if end_str:
        end = datetime.fromisoformat(end_str)
    else:
        # last second of today
        end = datetime(today.year, today.month, today.day, 23, 59, 59)

    # categories = [e.value for e in ExpenseCategory]
    items = (
        db.session.query(Expense)
        .filter(Expense.ts >= start, Expense.ts <= end)
        .order_by(Expense.ts.desc())
        .all()
    )

    total_cents = sum(e.amount_cents for e in items)

    return render_template(
        "expenses.html",
        categories=EXPENSE_CATEGORIES,
        items=items,
        cents_to_money=cents_to_money,
        start=start.date(),
        end=end.date(),
        total_cents=total_cents,
    )


@bp.route("/export_excel")
@login_required
@admin_required
def export_expenses_excel():
    """Export Expenses to Excel (download)."""
    start_str = request.args.get("start")
    end_str = request.args.get("end")

    # 🗓️ Convert string dates -> datetime
    start = datetime.fromisoformat(start_str) if start_str else datetime.now() - timedelta(days=7)
    if isinstance(start, datetime) == False:  # ensure date-only becomes datetime
        start = datetime.combine(start, datetime.min.time())

    end = datetime.fromisoformat(end_str) if end_str else datetime.now()
    if isinstance(end, datetime) == False:
        end = datetime.combine(end, datetime.max.time())

    q = db.session.query(Expense).filter(Expense.ts >= start, Expense.ts <= end)

    rows = [{
        "Date": e.ts.strftime("%Y-%m-%d %H:%M"),
        "Category": e.category,
        "Amount (KSh)": e.amount_cents / 100,
        "Paid By": e.payment_method,
        "Note": e.note,
    } for e in q.all()]

    df = pd.DataFrame(rows)
    return df_to_excel_response(df, "expenses.xlsx")

@bp.route("/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
@admin_required
def edit_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)

    if request.method == "POST":
        expense.category = request.form["category"]
        expense.amount_cents = money_to_cents(request.form["amount"])
        expense.note = request.form.get("note", "")
        expense.payment_method=request.form.get("payment_method",expense.payment_method)
        if expense.payment_method=='cash':
            shift=CashShift.query.filter_by(user_id=current_user.id,is_open=True).first()
            if shift: expense.cash_shift_id=shift.id
        else: expense.cash_shift_id=None
        db.session.commit()
        flash("Expense updated", "success")
        return redirect(url_for("expenses.list_expenses"))

    categories = [e.value for e in ExpenseCategory]
    return render_template("expense_edit.html", expense=expense, categories=categories)


@bp.route("/delete/<int:expense_id>", methods=["POST"])
@login_required
@admin_required
def delete_expense(expense_id):
    expense = Expense.query.get_or_404(expense_id)
    db.session.delete(expense)
    db.session.commit()
    flash("Expense deleted", "info")
    return redirect(url_for("expenses.list_expenses"))

