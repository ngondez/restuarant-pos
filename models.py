# models.py
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
from enum import Enum
from decimal import Decimal
from utils import money_to_cents, cents_to_money
from extensions import db

class Role(Enum):
    ADMIN = "admin"
    CLERK = "clerk"

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default=Role.CLERK.value)
    active = db.Column(db.Boolean, default=True)
    email = db.Column(db.String(120), unique=False)  # 📧 NEW field

    def is_admin(self):
        return self.role == Role.ADMIN.value


class ProductCategory(Enum):
    MENU = "menu"          # meals/portions
    RESALE = "resale"      # bottled drinks, etc.

class InventoryLocation(Enum):
    KITCHEN = "kitchen"
    STORE = "store"

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(20), nullable=False)  # legacy sales/inventory behavior
    menu_group = db.Column(db.String(40), nullable=False, default="Menu")
    unit = db.Column(db.String(20), nullable=False, default="pc")  # 'kg','pc','bottle','portion', etc.
    price_cents = db.Column(db.Integer, nullable=False, default=0)  # retail price per unit
    cost_cents = db.Column(db.Integer, nullable=False, default=0)   # estimated cost per unit (for COGS)
    active = db.Column(db.Boolean, default=True)

    def price(self):
        return cents_to_money(self.price_cents)

    def cost(self):
        return cents_to_money(self.cost_cents)

class Stock(db.Model):
    __tablename__ = "stock"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    location = db.Column(db.String(20), nullable=False)  # InventoryLocation
    qty = db.Column(db.Float, nullable=False, default=0.0)  # allows fractional kg
    product = db.relationship("Product", backref="stocks")

class StockLedger(db.Model):
    __tablename__ = "stock_ledger"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    location = db.Column(db.String(20), nullable=False)
    delta_qty = db.Column(db.Float, nullable=False)  # +in, -out
    unit_cost_cents = db.Column(db.Integer, nullable=False, default=0)  # snapshot cost at movement
    reason = db.Column(db.String(50), nullable=False)  # purchase, sale, transfer, waste, adjust
    ref = db.Column(db.String(50))  # order id / note
    ts = db.Column(db.DateTime, default=datetime.utcnow)
    product = db.relationship("Product")

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ts = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    payment_method = db.Column(db.String(20), nullable=True)  # null if held
    mpesa_ref = db.Column(db.String(64))
    subtotal_cents = db.Column(db.Integer, nullable=False, default=0)
    total_cents = db.Column(db.Integer, nullable=False, default=0)
    receipt_no = db.Column(db.String(32), nullable=True)
    user = db.relationship("User")

    amount_given_cents = db.Column(db.Integer, default=0)
    change_due_cents = db.Column(db.Integer, default=0)
    cashier_name = db.Column(db.String(50))
    table_number = db.Column(db.String(50), nullable=True)
    cash_shift_id = db.Column(db.Integer, db.ForeignKey("cash_shift.id"), nullable=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("cafe_customer.id"), nullable=True)
    discount_cents = db.Column(db.Integer, nullable=False, default=0)
    loyalty_discount_cents = db.Column(db.Integer, nullable=False, default=0)
    loyalty_points_redeemed = db.Column(db.Integer, nullable=False, default=0)

    status = db.Column(db.String(20), default="open")  # "open" (held), "closed" (checked out), "abandoned"

    items = db.relationship("OrderItem", backref="order", lazy=True, cascade="all, delete-orphan")



class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("order.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False)
    qty = db.Column(db.Float, nullable=False)
    unit_price_cents = db.Column(db.Integer, nullable=False)
    line_total_cents = db.Column(db.Integer, nullable=False)
    # REMOVE duplicate order relationship here
    product = db.relationship("Product")


class ExpenseCategory(Enum):
    WATER = "water"
    GAS = "gas"
    ELECTRICITY = "electricity"
    RENT = "rent"
    SECURITY = "security"
    WASTE_DISPOSAL = "waste_disposal"
    KITCHEN_HARDWARE = "kitchen_hardware"
    INPUTS = "inputs"  # flour, milk, onions
    OTHER = "other"

class Expense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    ts = db.Column(db.DateTime, default=datetime.utcnow)
    category = db.Column(db.String(40), nullable=False)  # ExpenseCategory
    amount_cents = db.Column(db.Integer, nullable=False)
    note = db.Column(db.String(255))
    payment_method = db.Column(db.String(20), nullable=False, default="cash")
    cash_shift_id = db.Column(db.Integer, db.ForeignKey("cash_shift.id"), nullable=True)


def adjust_stock(session, product, location, delta_qty, reason, ref=None, unit_cost_cents=None):
    # Update Stock table, but prevent negative inventory
    st = session.query(Stock).filter_by(product_id=product.id, location=location).one_or_none()
    if not st:
        st = Stock(product_id=product.id, location=location, qty=0.0)
        session.add(st)
        session.flush()
    new_qty = st.qty + float(delta_qty)
    if new_qty < 0:
        raise ValueError(f"Insufficient stock for product {product.name} at {location}. Requested change {delta_qty}, available {st.qty}")
    st.qty = new_qty
    # Write ledger
    if unit_cost_cents is None:
        unit_cost_cents = product.cost_cents or 0
    ledger = StockLedger(product_id=product.id, location=location, delta_qty=delta_qty,
                         unit_cost_cents=unit_cost_cents, reason=reason, ref=ref)
    session.add(ledger)
    return st.qty


def get_new_items(order, updated_items):
    """Return only items that are new compared to DB order state."""
    existing = {it.product_id: it.qty for it in order.items}
    new_items = []
    for item in updated_items:
        if item.product_id not in existing or item.qty > existing[item.product_id]:
            diff_qty = item.qty - existing.get(item.product_id, 0)
            if diff_qty > 0:
                new_items.append(item)
    return new_items


# ---------------------------------------------------------------------------
# Recipe-based café inventory (additive schema; legacy Product/Stock retained)
# ---------------------------------------------------------------------------
class Ingredient(db.Model):
    __tablename__ = "ingredient"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    unit = db.Column(db.String(8), nullable=False)  # g, ml, pc
    unit_cost_cents = db.Column(db.Integer, nullable=False, default=0)
    low_stock_threshold = db.Column(db.Float, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)

    stocks = db.relationship("IngredientStock", back_populates="ingredient", cascade="all, delete-orphan")
    def stock_at(self, location="kitchen"):
        row = next((x for x in self.stocks if x.location == location), None)
        return row.qty if row else 0.0

class IngredientStock(db.Model):
    __tablename__ = "ingredient_stock"
    id = db.Column(db.Integer, primary_key=True)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id"), nullable=False)
    location = db.Column(db.String(20), nullable=False, default="kitchen")
    qty = db.Column(db.Float, nullable=False, default=0.0)
    ingredient = db.relationship("Ingredient", back_populates="stocks")
    __table_args__ = (db.UniqueConstraint("ingredient_id", "location", name="uq_ingredient_stock_location"),)

class Recipe(db.Model):
    __tablename__ = "recipe"
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id"), nullable=False, unique=True)
    notes = db.Column(db.String(255))
    is_provisional = db.Column(db.Boolean, nullable=False, default=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    product = db.relationship("Product", backref=db.backref("recipe", uselist=False))
    ingredients = db.relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")

class RecipeIngredient(db.Model):
    __tablename__ = "recipe_ingredient"
    id = db.Column(db.Integer, primary_key=True)
    recipe_id = db.Column(db.Integer, db.ForeignKey("recipe.id"), nullable=False)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id"), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    recipe = db.relationship("Recipe", back_populates="ingredients")
    ingredient = db.relationship("Ingredient")
    __table_args__ = (db.UniqueConstraint("recipe_id", "ingredient_id", name="uq_recipe_ingredient"),)

class IngredientLedger(db.Model):
    __tablename__ = "ingredient_ledger"
    id = db.Column(db.Integer, primary_key=True)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id"), nullable=False)
    location = db.Column(db.String(20), nullable=False, default="kitchen")
    delta_qty = db.Column(db.Float, nullable=False)
    unit_cost_cents = db.Column(db.Integer, nullable=False, default=0)
    reason = db.Column(db.String(40), nullable=False)
    ref = db.Column(db.String(80))
    ts = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    ingredient = db.relationship("Ingredient")

def adjust_ingredient_stock(session, ingredient, location, delta_qty, reason, ref=None):
    """Adjust ingredient stock and append an immutable movement record."""
    if ingredient is None or not ingredient.active:
        raise ValueError("Ingredient is missing or inactive")
    row = session.query(IngredientStock).filter_by(ingredient_id=ingredient.id, location=location).with_for_update().one_or_none()
    if row is None:
        row = IngredientStock(ingredient_id=ingredient.id, location=location, qty=0.0)
        session.add(row)
        session.flush()
    new_qty = round(float(row.qty) + float(delta_qty), 6)
    if new_qty < -0.000001:
        raise ValueError(f"Insufficient {ingredient.name}: need {abs(float(delta_qty)):g} {ingredient.unit}, available {row.qty:g} {ingredient.unit}")
    row.qty = max(0.0, new_qty)
    session.add(IngredientLedger(ingredient_id=ingredient.id, location=location, delta_qty=float(delta_qty),
        unit_cost_cents=ingredient.unit_cost_cents, reason=reason, ref=ref))
    return row.qty


class OrderItemCost(db.Model):
    """Per-line COGS snapshot so later recipe/cost edits do not rewrite history."""
    __tablename__ = "order_item_cost"
    id = db.Column(db.Integer, primary_key=True)
    order_item_id = db.Column(db.Integer, db.ForeignKey("order_item.id"), nullable=False, unique=True)
    ingredient_cost_cents = db.Column(db.Integer, nullable=False, default=0)
    basis = db.Column(db.String(20), nullable=False, default="legacy")
    order_item = db.relationship("OrderItem", backref=db.backref("cost_snapshot", uselist=False, cascade="all, delete-orphan"))


class AppSetting(db.Model):
    __tablename__ = "app_setting"
    key = db.Column(db.String(80), primary_key=True)
    value = db.Column(db.String(255), nullable=False)


# --- Café operations modules (additive, database-safe models) ---
class Supplier(db.Model):
    __tablename__ = "supplier"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    contact_person = db.Column(db.String(120))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(120))
    notes = db.Column(db.String(500))
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

class PurchaseOrder(db.Model):
    __tablename__ = "purchase_order"
    id = db.Column(db.Integer, primary_key=True)
    supplier_id = db.Column(db.Integer, db.ForeignKey("supplier.id"), nullable=False)
    reference = db.Column(db.String(80), unique=True)
    status = db.Column(db.String(20), nullable=False, default="draft")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    received_at = db.Column(db.DateTime)
    notes = db.Column(db.String(500))
    supplier = db.relationship("Supplier")
    lines = db.relationship("PurchaseLine", back_populates="purchase", cascade="all, delete-orphan")

class PurchaseLine(db.Model):
    __tablename__ = "purchase_line"
    id = db.Column(db.Integer, primary_key=True)
    purchase_id = db.Column(db.Integer, db.ForeignKey("purchase_order.id"), nullable=False)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id"), nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    unit_cost_cents = db.Column(db.Integer, nullable=False, default=0)
    expiry_date = db.Column(db.Date)
    purchase = db.relationship("PurchaseOrder", back_populates="lines")
    ingredient = db.relationship("Ingredient")

class IngredientBatch(db.Model):
    __tablename__ = "ingredient_batch"
    id = db.Column(db.Integer, primary_key=True)
    ingredient_id = db.Column(db.Integer, db.ForeignKey("ingredient.id"), nullable=False)
    purchase_line_id = db.Column(db.Integer, db.ForeignKey("purchase_line.id"))
    location = db.Column(db.String(20), nullable=False, default="kitchen")
    quantity_received = db.Column(db.Float, nullable=False)
    quantity_remaining = db.Column(db.Float, nullable=False)
    expiry_date = db.Column(db.Date)
    received_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    ingredient = db.relationship("Ingredient")

class CashShift(db.Model):
    __tablename__ = "cash_shift"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    opened_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    closed_at = db.Column(db.DateTime)
    opening_cash_cents = db.Column(db.Integer, nullable=False, default=0)
    expected_cash_cents = db.Column(db.Integer, nullable=False, default=0)
    counted_cash_cents = db.Column(db.Integer)
    variance_cents = db.Column(db.Integer)
    opening_notes = db.Column(db.String(300))
    closing_notes = db.Column(db.String(300))
    is_open = db.Column(db.Boolean, nullable=False, default=True)
    user = db.relationship("User")

class DiscountRule(db.Model):
    __tablename__ = "discount_rule"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    percent = db.Column(db.Float, nullable=False, default=0)
    start_time = db.Column(db.String(5))
    end_time = db.Column(db.String(5))
    active = db.Column(db.Boolean, nullable=False, default=True)

class CafeCustomer(db.Model):
    __tablename__ = "cafe_customer"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(40), unique=True)
    email = db.Column(db.String(120))
    points = db.Column(db.Integer, nullable=False, default=0)
    visits = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

