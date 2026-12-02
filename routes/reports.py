# routes/reports.py

from flask import (
    Blueprint, render_template, request, flash, redirect, url_for
)
from flask_login import login_required
from datetime import datetime, timedelta, date
from sqlalchemy.orm import aliased
from sqlalchemy import func
from extensions import db
from models import Order, OrderItem, Expense, Product, User
from utils import admin_required, cents_to_money
from recipe_service import order_item_cost_cents
import pandas as pd
from utils_email import send_email, send_excel_report

bp = Blueprint("reports", __name__, url_prefix="/reports")

# -----------------------
# SALES (Closed only)
# -----------------------
@bp.route("/sales")
@login_required
@admin_required
def sales():
    start_str = request.args.get("start")
    end_str = request.args.get("end")
    orders, total = [], 0

    try:
        if not start_str and not end_str:
            end = datetime.now().replace(microsecond=0, second=0)
            start = end - timedelta(days=7)
            start_str, end_str = start.isoformat(), end.isoformat()
            flash("Showing last 7 days by default", "info")
        else:
            start = datetime.fromisoformat(start_str) if start_str else None
            end = datetime.fromisoformat(end_str) if end_str else None

        q = db.session.query(Order).filter(Order.status == "closed")
        if start: q = q.filter(Order.ts >= start)
        if end: q = q.filter(Order.ts <= end)
        orders = q.order_by(Order.ts.desc()).all()
        total = sum(o.total_cents for o in orders)
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return render_template("reports_sales.html", orders=orders, total_cents=total,
                           cents_to_money=cents_to_money, start=start_str, end=end_str)


# -----------------------
# P&L (Closed only)
# -----------------------
@bp.route("/pl")
@login_required
@admin_required
def pl():
    start_str = request.args.get("start")
    end_str = request.args.get("end")
    revenue = cogs = expenses = profit = 0

    try:
        if not start_str and not end_str:
            end = datetime.now().replace(microsecond=0, second=0)
            start = end - timedelta(days=7)
            start_str, end_str = start.isoformat(), end.isoformat()
            flash("Showing last 7 days by default", "info")
        else:
            start = datetime.fromisoformat(start_str) if start_str else None
            end = datetime.fromisoformat(end_str) if end_str else None

        OrderAlias = aliased(Order)
        q = db.session.query(OrderItem).join(OrderAlias, OrderAlias.id == OrderItem.order_id) \
                                       .filter(OrderAlias.status == "closed")
        if start: q = q.filter(OrderAlias.ts >= start)
        if end: q = q.filter(OrderAlias.ts <= end)
        items = q.all()
        revenue = sum(it.line_total_cents for it in items)
        cogs = sum(order_item_cost_cents(it) for it in items)

        qe = db.session.query(Expense)
        if start: qe = qe.filter(Expense.ts >= start)
        if end: qe = qe.filter(Expense.ts <= end)
        expenses = sum(e.amount_cents for e in qe.all())

        profit = revenue - cogs - expenses
    except Exception as e:
        flash(f"Error: {e}", "danger")

    return render_template("reports_pl.html", revenue=revenue, cogs=cogs,
                           expenses=expenses, profit=profit,
                           cents_to_money=cents_to_money, start=start_str, end=end_str)


# -----------------------
# ITEMIZED SALES (Closed only)
# -----------------------
@bp.route("/items")
@login_required
@admin_required
def items():
    start_date=request.args.get("start"); end_date=request.args.get("end")
    if not start_date and not end_date:
        today=date.today(); start=datetime.combine(today,datetime.min.time()); end=datetime.combine(today,datetime.max.time())
    else:
        start=datetime.combine(datetime.fromisoformat(start_date).date(),datetime.min.time()) if start_date else None
        end=datetime.combine(datetime.fromisoformat(end_date).date(),datetime.max.time()) if end_date else None
    query=db.session.query(OrderItem).join(Order,Order.id==OrderItem.order_id).filter(Order.status=="closed")
    if start: query=query.filter(Order.ts>=start)
    if end: query=query.filter(Order.ts<=end)
    grouped={}
    for item in query.all():
        key=item.product_id
        row=grouped.setdefault(key,{"name":item.product.name,"unit":item.product.unit,"qty":0.0,"sales":0,"cost":0})
        row["qty"]+=item.qty; row["sales"]+=item.line_total_cents; row["cost"]+=order_item_cost_cents(item)
    report_data=[]; total_sales=total_cost=total_profit=0
    for row in grouped.values():
        profit=row["sales"]-row["cost"]; margin=(profit/row["sales"]*100) if row["sales"] else 0
        report_data.append({"name":row["name"],"unit":row["unit"],"qty":row["qty"],"sales":row["sales"]/100,"cost":row["cost"]/100,"profit":profit/100,"margin":margin})
        total_sales+=row["sales"]; total_cost+=row["cost"]; total_profit+=profit
    return render_template("sales_report.html",results=report_data,start=start.date() if start else "",end=end.date() if end else "",total_sales=total_sales/100,total_cost=total_cost/100,total_profit=total_profit/100)

# -----------------------
# HELD ORDERS (Open only)
# -----------------------
@bp.route("/held")
@login_required
@admin_required
def held_orders():
    try:
        orders = db.session.query(Order).filter(Order.status == "open") \
                                        .order_by(Order.ts.desc()).all()
    except Exception as e:
        flash(f"Error: {e}", "danger")
        orders = []
    return render_template("reports_held.html", orders=orders, cents_to_money=cents_to_money)


# -----------------------
# EXPORTS (Excel downloads)
# -----------------------
from exporter import df_to_excel_response

@bp.route("/sales/export_excel")
@login_required
@admin_required
def export_sales_excel():
    """Export sales to Excel (download)."""
    start_str = request.args.get("start")
    end_str = request.args.get("end")
    start = datetime.fromisoformat(start_str) if start_str else datetime.now() - timedelta(days=7)
    end = datetime.fromisoformat(end_str) if end_str else datetime.now()

    q = db.session.query(Order).filter(
        Order.status == "closed",
        Order.ts >= start, Order.ts <= end
    )

    rows = [{
        "Date": o.ts.strftime("%Y-%m-%d %H:%M"),
        "Receipt": o.receipt_no,
        "Cashier": o.user.username,
        "Payment": o.payment_method,
        "Total (KSh)": o.total_cents / 100
    } for o in q.all()]

    df = pd.DataFrame(rows)
    return df_to_excel_response(df, "sales.xlsx")


@bp.route("/pl/export_excel")
@login_required
@admin_required
def export_pl_excel():
    """Export P&L to Excel (download)."""
    start_str = request.args.get("start")
    end_str = request.args.get("end")
    start = datetime.fromisoformat(start_str) if start_str else datetime.now() - timedelta(days=7)
    end = datetime.fromisoformat(end_str) if end_str else datetime.now()

    OrderAlias = aliased(Order)
    q = db.session.query(OrderItem).join(OrderAlias, OrderAlias.id == OrderItem.order_id) \
                                   .filter(OrderAlias.status == "closed")
    if start: q = q.filter(OrderAlias.ts >= start)
    if end: q = q.filter(OrderAlias.ts <= end)
    items = q.all()

    revenue = sum(it.line_total_cents for it in items)
    cogs = sum(order_item_cost_cents(it) for it in items)

    qe = db.session.query(Expense)
    if start: qe = qe.filter(Expense.ts >= start)
    if end: qe = qe.filter(Expense.ts <= end)
    expenses = sum(e.amount_cents for e in qe.all())

    profit = revenue - cogs - expenses

    rows = [
        {"Metric": "Revenue", "Amount (KSh)": revenue / 100},
        {"Metric": "COGS", "Amount (KSh)": cogs / 100},
        {"Metric": "Expenses", "Amount (KSh)": expenses / 100},
        {"Metric": "Profit", "Amount (KSh)": profit / 100},
    ]

    df = pd.DataFrame(rows)
    return df_to_excel_response(df, "profit_loss.xlsx")

@bp.route("/send_summary", methods=["POST"])
@login_required
@admin_required
def send_summary():
    today = datetime.utcnow().date()
    start_dt = datetime.combine(today, datetime.min.time())
    end_dt = datetime.combine(today, datetime.max.time())

    # --- Sales & Expenses Summary ---
    sales_total = (
        db.session.query(func.sum(Order.total_cents))
        .filter(Order.status == "closed", Order.ts >= start_dt, Order.ts <= end_dt)
        .scalar()
        or 0
    )
    sales_count = (
        db.session.query(func.count(Order.id))
        .filter(Order.status == "closed", Order.ts >= start_dt, Order.ts <= end_dt)
        .scalar()
        or 0
    )
    expenses_total = (
        db.session.query(func.sum(Expense.amount_cents))
        .filter(Expense.ts >= start_dt, Expense.ts <= end_dt)
        .scalar()
        or 0
    )
    profit = sales_total - expenses_total

    # --- Itemized Summary (per product) ---
    q = (
        db.session.query(
            Product.name,
            Product.unit,
            func.sum(OrderItem.qty).label("total_qty"),
            func.sum(OrderItem.line_total_cents).label("total_sales_cents"),
            func.sum(OrderItem.qty * Product.cost_cents).label("total_cost_cents"),
        )
        .join(Product, Product.id == OrderItem.product_id)
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.status == "closed", Order.ts >= start_dt, Order.ts <= end_dt)
        .group_by(Product.id, Product.name, Product.unit)
    )
    rows = []
    for name, unit, qty, sales_cents, cost_cents in q.all():
        sales_cents = sales_cents or 0
        cost_cents = cost_cents or 0
        profit_cents = sales_cents - cost_cents
        rows.append({
            "Product": name,
            "Unit": unit,
            "Quantity": qty or 0,
            "Sales (KSh)": sales_cents / 100,
            "Cost (KSh)": cost_cents / 100,
            "Profit (KSh)": profit_cents / 100,
        })

    df = pd.DataFrame(rows) if rows else pd.DataFrame([{"Note": "No sales today"}])

    # --- Save Excel in-memory ---
    from io import BytesIO
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Itemized Summary")
    buffer.seek(0)

    # --- Email message ---
    body = f"""
    Daily Sales Summary ({today}):
    - Sales: KSh {sales_total/100:,.2f}
    - Receipts: {sales_count}
    - Expenses: KSh {expenses_total/100:,.2f}
    - Profit: KSh {profit/100:,.2f}
    """

    send_email(
        subject=f"Daily Report {today}",
        body=body,
        attachments=[("itemized_summary.xlsx", buffer.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")],
    )

    flash("Daily report sent with itemized summary.", "success")
    return redirect(url_for("dashboard.index"))


@bp.route("/items/export_excel")
@login_required
@admin_required
def export_items_excel():
    """Export itemized sales to Excel (download)."""
    start_str = request.args.get("start")
    end_str = request.args.get("end")

    # Default = today
    if not start_str and not end_str:
        today = date.today()
        start = datetime.combine(today, datetime.min.time())
        end = datetime.combine(today, datetime.max.time())
    else:
        start = datetime.fromisoformat(start_str) if start_str else None
        if start:
            start = datetime.combine(start.date(), datetime.min.time())
        end = datetime.fromisoformat(end_str) if end_str else None
        if end:
            end = datetime.combine(end.date(), datetime.max.time())

    q = db.session.query(
        Product.name, Product.unit,
        func.sum(OrderItem.qty).label("total_qty"),
        func.sum(OrderItem.line_total_cents).label("total_sales_cents"),
        func.sum(OrderItem.qty * Product.cost_cents).label("total_cost_cents")
    ).join(Product, Product.id == OrderItem.product_id) \
     .join(Order, Order.id == OrderItem.order_id) \
     .filter(Order.status == "closed") \
     .group_by(Product.id, Product.name, Product.unit)

    if start: q = q.filter(Order.ts >= start)
    if end: q = q.filter(Order.ts <= end)

    results = q.all()

    rows = []
    total_sales = total_cost = total_profit = 0

    for name, unit, qty, sales_cents, cost_cents in results:
        sales_cents, cost_cents = sales_cents or 0, cost_cents or 0
        profit_cents = sales_cents - cost_cents
        margin_pct = (profit_cents / sales_cents * 100) if sales_cents else 0

        rows.append({
            "Product": name,
            "Unit": unit,
            "Total Qty": qty or 0,
            "Sales (KSh)": sales_cents / 100,
            "Cost (KSh)": cost_cents / 100,
            "Profit (KSh)": profit_cents / 100,
            "Margin %": margin_pct,
        })

        total_sales += sales_cents
        total_cost += cost_cents
        total_profit += profit_cents

    # Add summary row
    rows.append({
        "Product": "TOTAL",
        "Unit": "",
        "Total Qty": "",
        "Sales (KSh)": total_sales / 100,
        "Cost (KSh)": total_cost / 100,
        "Profit (KSh)": total_profit / 100,
        "Margin %": ""
    })

    df = pd.DataFrame(rows)
    return df_to_excel_response(df, "itemized_sales.xlsx")
