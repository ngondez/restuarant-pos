# routes/products.py
from flask import (
    Blueprint, render_template, redirect, url_for, request, flash, abort,
    send_file
)
from flask_login import login_required, current_user
from extensions import db
from models import (
    Product, InventoryLocation, Stock, User,
    adjust_stock, Expense, ExpenseCategory
)
from utils import money_to_cents, cents_to_money, admin_required
import io
import pandas as pd
from utils_email import send_email, send_excel_report


bp = Blueprint("products", __name__, url_prefix="/products")

@bp.route("/")
@login_required
@admin_required
def list_products():
    products = db.session.query(Product).filter(Product.category != "archived").order_by(Product.name).all()
    stocks = {(s.product_id, s.location): s.qty for s in db.session.query(Stock).all()}
    return render_template("products.html", products=products, stocks=stocks, InventoryLocation=InventoryLocation)

@bp.route("/create", methods=["POST"])
@login_required
@admin_required
def create():
    name = request.form["name"]
    category = request.form["category"]
    if category not in {"menu", "resale"}:
        flash("Choose a café menu item or resale item category.", "warning")
        return redirect(url_for("products.list_products"))
    unit = request.form["unit"]
    price = money_to_cents(request.form["price"])
    cost = money_to_cents(request.form["cost"])
    p = Product(name=name, category=category, menu_group=request.form.get("menu_group","Menu").strip()[:40], unit=unit, price_cents=price, cost_cents=cost)
    db.session.add(p); db.session.commit()
    for loc in [InventoryLocation.KITCHEN.value, InventoryLocation.STORE.value]:
        db.session.add(Stock(product_id=p.id, location=loc, qty=0.0))
    db.session.commit()
    flash("Product created", "success")
    return redirect(url_for("products.list_products"))

@bp.route("/<int:pid>/delete", methods=["POST"])
@login_required
@admin_required
def delete(pid):
    p = db.session.get(Product, pid)
    if not p:
        flash("Product not found", "danger")
        return redirect(url_for("products.list_products"))
    try:
        p.active = not p.active
        db.session.commit()
        flash(f"Product {p.name} {'restored' if p.active else 'deleted'}", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error updating product: {str(e)}", "danger")
    return redirect(url_for("products.list_products"))

@bp.route("/<int:pid>/update", methods=["POST"])
@login_required
@admin_required
def update(pid):
    if not current_user.is_admin():
        abort(403)
    p = Product.query.get_or_404(pid)
    p.name = request.form["name"]
    category=request.form["category"]
    if category not in {"menu", "resale"}:
        flash("Choose a café menu item or resale item category.", "warning")
        return redirect(url_for("products.list_products"))
    p.category = category
    p.menu_group = request.form.get("menu_group",p.menu_group or "Menu").strip()[:40]
    p.unit = request.form["unit"]
    p.price_cents = money_to_cents(request.form["price"])
    p.cost_cents = money_to_cents(request.form["cost"])
    db.session.commit()
    flash(f"Product '{p.name}' updated", "success")
    return redirect(url_for("products.list_products"))


@bp.route("/export_inventory")
@login_required
@admin_required
def export_inventory():
    products = Product.query.filter(Product.category != "archived").all()
    data = [{
        "Name": p.name,
        "Category": p.menu_group or p.category,
        "Unit": p.unit,
        "Price": p.price_cents/100,
        "Cost": p.cost_cents/100,
    } for p in products]

    df = pd.DataFrame(data)
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    buf.seek(0)

    from models import AppSetting
    recipient_row=AppSetting.query.filter_by(key="REPORT_RECIPIENT").first()
    recipient=recipient_row.value if recipient_row else ""
    if not recipient:
        flash("Configure an email recipient under Café Administration.", "danger")
        return redirect(url_for("products.list_products"))

    send_email(recipient, "Inventory Export",
               "Attached is the current inventory.",
               [("inventory.xlsx", buf.read(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])

    flash("Inventory sent via email.", "success")
    return redirect(url_for("products.list_products"))


@bp.route("/export_excel")
@login_required
@admin_required
def export_inventory_excel():
    from exporter import df_to_excel_response
    from models import Stock

    stocks = { (s.product_id, s.location): s.qty for s in Stock.query.all() }
    rows = [{
        "Name": p.name, "Category": p.category, "Unit": p.unit,
        "Price (KSh)": p.price_cents/100, "Cost (KSh)": p.cost_cents/100,
        "Kitchen": stocks.get((p.id, "kitchen"), 0),
        "Store": stocks.get((p.id, "store"), 0),
    } for p in Product.query.filter(Product.category != "archived").all()]
    
    import pandas as pd
    df = pd.DataFrame(rows)
    return df_to_excel_response(df, "inventory.xlsx")
