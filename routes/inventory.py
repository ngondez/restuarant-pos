# routes/inventory.py

from flask import Blueprint, request, redirect, url_for, flash
from flask_login import login_required
from extensions import db
from models import Product, InventoryLocation, Stock, Expense, ExpenseCategory, adjust_stock
from utils import admin_required

bp = Blueprint("inventory", __name__, url_prefix="/inventory")

@bp.route("/adjust", methods=["POST"])
@login_required
@admin_required
def adjust():
    product_id = int(request.form["product_id"])
    location = request.form["location"]
    if location not in {"kitchen","store"}: flash("Choose Kitchen or Store.","warning"); return redirect(url_for("products.list_products"))
    delta = float(request.form["delta"])
    reason = request.form.get("reason","adjust")
    product = db.session.get(Product, product_id)
    adjust_stock(db.session, product, location, delta, reason=reason, ref="manual")
    db.session.commit()
    flash("Inventory adjusted", "success")
    return redirect(url_for("products.list_products"))

@bp.route("/transfer", methods=["POST"])
@login_required
@admin_required
def transfer():
    product_id = int(request.form["product_id"])
    src = request.form["src"]
    dst = request.form["dst"]
    if src not in {"kitchen","store"} or dst not in {"kitchen","store"} or src==dst: flash("Choose different valid stock locations.","warning"); return redirect(url_for("products.list_products"))
    qty = float(request.form["qty"])
    product = db.session.get(Product, product_id)
    adjust_stock(db.session, product, src, -qty, reason="transfer", ref=f"{src}->{dst}")
    adjust_stock(db.session, product, dst, qty, reason="transfer", ref=f"{src}->{dst}")
    db.session.commit()
    flash("Transfer completed", "success")
    return redirect(url_for("products.list_products"))

@bp.route("/waste", methods=["POST"])
@login_required
@admin_required
def waste():
    product_id = int(request.form["product_id"])
    location = request.form["location"]
    if location not in {"kitchen","store"}: flash("Choose Kitchen or Store.","warning"); return redirect(url_for("products.list_products"))
    qty = float(request.form["qty"])
    product = db.session.get(Product, product_id)
    adjust_stock(db.session, product, location, -qty, reason="waste", ref="waste")
    amount = int(product.cost_cents * qty)
    db.session.add(Expense(category=ExpenseCategory.WASTE_DISPOSAL.value, amount_cents=amount, note=f"waste {product.name}"))
    db.session.commit()
    flash("Waste recorded", "success")
    return redirect(url_for("products.list_products"))
