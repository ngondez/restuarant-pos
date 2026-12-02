from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from extensions import db
from models import Product, Ingredient, IngredientStock, IngredientLedger, Recipe, RecipeIngredient, adjust_ingredient_stock, Stock, AppSetting
from utils import admin_required, money_to_cents
from recipe_service import recipe_cost_cents

bp = Blueprint("recipes", __name__, url_prefix="/recipes")

@bp.route("/")
@login_required
@admin_required
def index():
    products=Product.query.filter_by(active=True).order_by(Product.name).all()
    ingredients=Ingredient.query.filter_by(active=True).order_by(Ingredient.name).all()
    stocks={(s.ingredient_id,s.location):s.qty for s in IngredientStock.query.all()}
    return render_template("recipes.html",products=products,ingredients=ingredients,stocks=stocks,recipe_cost_cents=recipe_cost_cents)


@bp.route('/menu-item', methods=['POST'])
@login_required
@admin_required
def create_menu_item():
    try:
        name=request.form.get('name','').strip()
        category=request.form.get('category','Menu').strip()[:40] or 'Menu'
        unit=request.form.get('unit','portion').strip()[:20] or 'portion'
        price=money_to_cents(request.form.get('price',0))
        if not name or price<=0: raise ValueError('Enter a menu name and a positive price.')
        if Product.query.filter(db.func.lower(Product.name)==name.lower()).first(): raise ValueError('A menu item with this name already exists.')
        ids=request.form.getlist('ingredient_id[]'); quantities=request.form.getlist('quantity[]')
        if len(ids)!=len(quantities): raise ValueError('Recipe rows do not match.')
        lines=[]; seen=set()
        for raw_id,raw_qty in zip(ids,quantities):
            if not raw_id: continue
            ing=Ingredient.query.get(int(raw_id)); qty=float(raw_qty)
            if not ing or not ing.active or qty<=0 or ing.id in seen: raise ValueError('Recipe rows must contain unique active ingredients and positive quantities.')
            lines.append((ing,qty)); seen.add(ing.id)
        if not lines: raise ValueError('Add at least one ingredient to the recipe.')
        product=Product(name=name,category='menu',menu_group=category,unit=unit,price_cents=price,cost_cents=0,active=True)
        db.session.add(product); db.session.flush()
        recipe=Recipe(product_id=product.id,notes=request.form.get('notes','')[:255],is_provisional=False); db.session.add(recipe); db.session.flush()
        for ing,qty in lines: db.session.add(RecipeIngredient(recipe_id=recipe.id,ingredient_id=ing.id,quantity=qty))
        for loc in ('kitchen','store'): db.session.add(Stock(product_id=product.id,location=loc,qty=0))
        db.session.commit(); flash(f'Menu item and recipe created: {name}.','success')
    except (ValueError,TypeError) as exc: db.session.rollback(); flash(str(exc),'danger')
    return redirect(url_for('recipes.index'))

@bp.route("/ingredient",methods=["POST"])
@login_required
@admin_required
def create_ingredient():
    name=request.form.get("name","").strip(); unit=request.form.get("unit","").strip().lower()
    if not name or unit not in {"g","ml","pc","slice"}:
        flash("Enter a name and supported base unit (g, ml, pc or slice).","danger"); return redirect(url_for("recipes.index"))
    if Ingredient.query.filter(db.func.lower(Ingredient.name)==name.lower()).first():
        flash("Ingredient already exists.","warning"); return redirect(url_for("recipes.index"))
    item=Ingredient(name=name,unit=unit,unit_cost_cents=money_to_cents(request.form.get("unit_cost",0)),low_stock_threshold=float(request.form.get("threshold",0) or 0))
    db.session.add(item); db.session.flush(); db.session.add(IngredientStock(ingredient_id=item.id,location="kitchen",qty=0)); db.session.commit()
    flash("Ingredient created. Add opening stock and include it in recipes.","success"); return redirect(url_for("recipes.index"))

@bp.route("/ingredient/<int:ingredient_id>/stock",methods=["POST"])
@login_required
@admin_required
def adjust_ingredient(ingredient_id):
    item=Ingredient.query.get_or_404(ingredient_id)
    try:
        qty=float(request.form.get("qty",0)); reason=request.form.get("reason","purchase")
        if qty <= 0: raise ValueError("Quantity must be greater than zero")
        adjust_ingredient_stock(db.session,item,"kitchen",qty,reason,ref="manual-stock-in")
        db.session.commit(); flash(f"Added {qty:g} {item.unit} of {item.name}.","success")
    except (ValueError,TypeError) as exc:
        db.session.rollback(); flash(str(exc),"danger")
    return redirect(url_for("recipes.index"))

@bp.route("/<int:product_id>/save",methods=["POST"])
@login_required
@admin_required
def save_recipe(product_id):
    product=Product.query.get_or_404(product_id)
    try:
        ids=request.form.getlist("ingredient_id[]"); quantities=request.form.getlist("quantity[]")
        if len(ids)!=len(quantities): raise ValueError("Recipe rows are invalid")
        rows=[]; seen=set()
        for raw_id,raw_qty in zip(ids,quantities):
            if not raw_id: continue
            iid=int(raw_id); qty=float(raw_qty)
            if qty<=0 or iid in seen: raise ValueError("Each ingredient must be unique and have a positive quantity")
            ingredient=Ingredient.query.get(iid)
            if not ingredient or not ingredient.active: raise ValueError("Select a valid active ingredient")
            rows.append((ingredient,qty)); seen.add(iid)
        if not rows: raise ValueError("A recipe must contain at least one ingredient")
        recipe=Recipe.query.filter_by(product_id=product.id).first()
        if recipe is None: recipe=Recipe(product_id=product.id); db.session.add(recipe); db.session.flush()
        RecipeIngredient.query.filter_by(recipe_id=recipe.id).delete()
        for ingredient,qty in rows: db.session.add(RecipeIngredient(recipe_id=recipe.id,ingredient_id=ingredient.id,quantity=qty))
        recipe.notes=request.form.get("notes","")[:255]; recipe.is_provisional=False
        db.session.commit(); flash(f"Recipe saved for {product.name}.","success")
    except (ValueError,TypeError) as exc:
        db.session.rollback(); flash(str(exc),"danger")
    return redirect(url_for("recipes.index"))


@bp.route("/ingredient/<int:ingredient_id>/update",methods=["POST"])
@login_required
@admin_required
def update_ingredient(ingredient_id):
    item=Ingredient.query.get_or_404(ingredient_id)
    try:
        item.unit_cost_cents=money_to_cents(request.form.get("unit_cost",0))
        item.low_stock_threshold=float(request.form.get("threshold",0) or 0)
        if item.unit_cost_cents<0 or item.low_stock_threshold<0: raise ValueError("Cost and threshold cannot be negative")
        db.session.commit(); flash(f"Updated costing and alert threshold for {item.name}.","success")
    except (ValueError,TypeError) as exc:
        db.session.rollback(); flash(str(exc),"danger")
    return redirect(url_for("recipes.index"))

@bp.route("/ingredient/<int:ingredient_id>/adjust",methods=["POST"])
@login_required
@admin_required
def stock_adjustment(ingredient_id):
    item=Ingredient.query.get_or_404(ingredient_id)
    try:
        delta=float(request.form.get("delta",0)); reason=request.form.get("reason","adjustment")
        if delta==0: raise ValueError("Stock change cannot be zero")
        if reason not in {"purchase","opening","adjustment","waste"}: raise ValueError("Invalid stock movement reason")
        adjust_ingredient_stock(db.session,item,"kitchen",delta,reason,ref="manual-stock-movement")
        db.session.commit(); flash(f"Stock updated for {item.name}.","success")
    except (ValueError,TypeError) as exc:
        db.session.rollback(); flash(str(exc),"danger")
    return redirect(url_for("recipes.index"))

@bp.route("/consumption")
@login_required
@admin_required
def consumption():
    from datetime import datetime, timedelta
    start=request.args.get("start"); end=request.args.get("end")
    try:
        start_dt=datetime.strptime(start,"%Y-%m-%d") if start else datetime.utcnow()-timedelta(days=30)
        end_dt=datetime.strptime(end,"%Y-%m-%d")+timedelta(days=1) if end else datetime.utcnow()+timedelta(days=1)
    except ValueError:
        flash("Invalid report date.","danger"); return redirect(url_for("recipes.index"))
    movements=IngredientLedger.query.filter(IngredientLedger.ts>=start_dt,IngredientLedger.ts<end_dt).order_by(IngredientLedger.ts.desc()).all()
    totals={}
    for movement in movements:
        key=movement.ingredient_id
        if key not in totals: totals[key]={"ingredient":movement.ingredient,"used":0.0,"received":0.0,"cost_cents":0}
        if movement.delta_qty<0 and movement.reason=="sale":
            totals[key]["used"]+=abs(movement.delta_qty)
            totals[key]["cost_cents"]+=int(round(abs(movement.delta_qty)*movement.unit_cost_cents))
        elif movement.delta_qty>0: totals[key]["received"]+=movement.delta_qty
    return render_template("recipe_consumption.html",movements=movements,totals=totals,start=start or start_dt.strftime("%Y-%m-%d"),end=end or end_dt.strftime("%Y-%m-%d"))
