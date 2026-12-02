"""Atomic recipe availability, costing and ingredient consumption."""
from collections import defaultdict
from models import Recipe, IngredientStock, adjust_ingredient_stock

def recipe_requirements(order_lines):
    required = defaultdict(float)
    for product, sale_qty in order_lines:
        recipe = Recipe.query.filter_by(product_id=product.id).first()
        if product.category == "menu" and recipe is None:
            raise ValueError(f"{product.name} has no recipe. Ask an administrator to configure it before sale.")
        if recipe:
            if not recipe.ingredients:
                raise ValueError(f"{product.name} has an empty recipe.")
            for line in recipe.ingredients:
                if not line.ingredient.active or line.quantity <= 0:
                    raise ValueError(f"Invalid recipe ingredient for {product.name}.")
                required[line.ingredient_id] += float(line.quantity) * float(sale_qty)
    return required

def check_recipe_stock(order_lines):
    required = recipe_requirements(order_lines)
    shortages = []
    for ingredient_id, qty in required.items():
        rows = IngredientStock.query.filter_by(ingredient_id=ingredient_id, location="kitchen").all()
        available = sum(r.qty for r in rows)
        from models import Ingredient
        ingredient = db.session.get(Ingredient, ingredient_id)
        if available + 1e-8 < qty:
            shortages.append(f"{ingredient.name}: need {qty:g} {ingredient.unit}, available {available:g}")
    return required, shortages

def consume_order_recipes(session, order_lines, order_ref):
    required = recipe_requirements(order_lines)
    from models import Ingredient
    for ingredient_id, qty in required.items():
        ingredient = session.get(Ingredient, ingredient_id)
        adjust_ingredient_stock(session, ingredient, "kitchen", -qty, "sale", order_ref)
        # Keep expiry batches in sync using FIFO (earliest expiry first). Legacy/manual
        # opening stock without batches remains represented in IngredientStock only.
        from models import IngredientBatch
        remaining=float(qty)
        batches=session.query(IngredientBatch).filter(IngredientBatch.ingredient_id==ingredient_id,
            IngredientBatch.location=="kitchen",IngredientBatch.quantity_remaining>0).order_by(
            IngredientBatch.expiry_date.asc().nullslast(),IngredientBatch.received_at.asc()).with_for_update().all()
        for batch in batches:
            take=min(batch.quantity_remaining,remaining)
            batch.quantity_remaining=max(0.0,batch.quantity_remaining-take)
            remaining-=take
            if remaining<=1e-8: break
    return required

def recipe_cost_cents(recipe):
    return sum(int(round(line.quantity * line.ingredient.unit_cost_cents)) for line in recipe.ingredients)

# imported late to avoid model import cycles
from extensions import db

def order_item_cost_cents(order_item):
    """Use immutable checkout COGS snapshot; fall back for historical orders."""
    snapshot=getattr(order_item,"cost_snapshot",None)
    if snapshot is not None:
        return snapshot.ingredient_cost_cents
    return int(round(order_item.qty * (order_item.product.cost_cents or 0)))
