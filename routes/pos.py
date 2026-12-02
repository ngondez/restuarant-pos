# routes/pos.py

from flask import (
    Blueprint, render_template, request, redirect, url_for, flash, jsonify
)
from flask_login import login_required, current_user
from datetime import datetime, timedelta
import json, math
import pytz
from extensions import db
from models import (
    Product, Stock, Order, OrderItem, adjust_stock, InventoryLocation, Recipe, IngredientStock, CashShift, DiscountRule, CafeCustomer, AppSetting, Ingredient
)
from utils import cents_to_money
from recipe_service import consume_order_recipes
from utils import admin_required


bp = Blueprint("pos", __name__, url_prefix="")

LOW_THRESHOLD = 5.0

def _available_recipe_units(product):
    recipe=Recipe.query.filter_by(product_id=product.id).first()
    if product.category!='menu':
        stock=Stock.query.filter_by(product_id=product.id,location='store').first()
        return stock.qty if stock else 0
    if not recipe or not recipe.ingredients: return 0
    limits=[]
    for line in recipe.ingredients:
        stock=IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location='kitchen').first()
        qty=stock.qty if stock else 0
        limits.append(qty/line.quantity if line.quantity else 0)
    return max(0,min(limits)) if limits else 0

def _within_rule_window(rule, now):
    start, end = rule.start_time, rule.end_time
    return (start <= now <= end) if start <= end else (now >= start or now <= end)

def cleanup_stale_orders():
    cutoff = datetime.utcnow() - timedelta(hours=48)  # ⏳ adjust to 24 if needed
    stale_orders = Order.query.filter(
        Order.status == "open",
        Order.ts < cutoff
    ).all()
    for order in stale_orders:
        db.session.delete(order)
    db.session.commit()

@bp.route("/pos")
@login_required
def pos():
    cleanup_stale_orders()
    products=Product.query.filter_by(active=True).order_by(Product.name).all()
    recipe_ready={}
    recipe_availability={}
    recipe_missing={}
    for product in products:
        recipe=Recipe.query.filter_by(product_id=product.id).first()
        if recipe and recipe.ingredients:
            limits=[]
            missing=[]
            for line in recipe.ingredients:
                stock=IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location='kitchen').first()
                available=stock.qty if stock else 0
                limits.append(available/line.quantity if line.quantity else 0)
                if available+1e-8 < line.quantity:
                    missing.append({'name':line.ingredient.name,'available':round(available,3),'needed':round(line.quantity,3),'unit':line.ingredient.unit})
            recipe_availability[product.id]=max(0,min(limits)) if limits else 0
            recipe_missing[product.id]=missing
        elif product.category=='menu':
            recipe_availability[product.id]=0
            recipe_missing[product.id]=[]
        else:
            stock=Stock.query.filter_by(product_id=product.id,location='store').first()
            recipe_availability[product.id]=stock.qty if stock else 0
        recipe_ready[product.id]=bool(recipe and recipe.ingredients) if product.category=='menu' else True
    shift=CashShift.query.filter_by(user_id=current_user.id,is_open=True).order_by(CashShift.opened_at.desc()).first()
    if not shift:
        flash('Open a cashier shift and enter the starting float before making sales.','warning')
        return redirect(url_for('cafe_admin.till'))
    now=datetime.now(pytz.timezone('Africa/Nairobi')).strftime('%H:%M')
    rules=[]
    for rule in DiscountRule.query.filter_by(active=True).order_by(DiscountRule.name).all():
        if rule.start_time and rule.end_time and not _within_rule_window(rule,now): continue
        rules.append(rule)
    loyalty_enabled=AppSetting.query.filter_by(key='LOYALTY_ENABLED',value='1').first() is not None
    customers=CafeCustomer.query.order_by(CafeCustomer.name).all() if loyalty_enabled else []
    reward_threshold_row=AppSetting.query.filter_by(key='LOYALTY_REWARD_POINTS').first()
    reward_value_row=AppSetting.query.filter_by(key='LOYALTY_REWARD_VALUE_KSH').first()
    reward_threshold=max(1,int(reward_threshold_row.value if reward_threshold_row and reward_threshold_row.value else '100'))
    reward_value_cents=max(0,int(round(float(reward_value_row.value if reward_value_row and reward_value_row.value else '100')*100)))
    return render_template('pos.html',products=products,recipe_ready=recipe_ready,recipe_availability=recipe_availability,
        discount_rules=rules,loyalty_enabled=loyalty_enabled,customers=customers,active_shift=shift,
        recipe_missing=recipe_missing,reward_threshold=reward_threshold,reward_value_cents=reward_value_cents)

@bp.route("/checkout", methods=["POST"])
@login_required
def checkout():
    cleanup_stale_orders()
    try:
        items=json.loads(request.form.get('cart_json') or '[]')
        if not isinstance(items,list) or not items: raise ValueError('Cart is empty or invalid')
        method=request.form.get('payment_method')
        if method not in {'cash','mpesa'}: raise ValueError('Choose a valid payment method')
        shift=CashShift.query.filter_by(user_id=current_user.id,is_open=True).order_by(CashShift.opened_at.desc()).first()
        if not shift: raise ValueError('Open a cashier shift first.')
        quantities={}
        for item in items:
            product=db.session.get(Product,int(item['product_id'])); qty=float(item['qty'])
            if not product or not product.active: raise ValueError('A selected product is unavailable')
            if not math.isfinite(qty) or qty<=0 or qty>1000: raise ValueError('Invalid item quantity')
            quantities[product.id]=quantities.get(product.id,0)+qty
        parsed=[(db.session.get(Product,pid),qty) for pid,qty in quantities.items()]
        from recipe_service import recipe_requirements, recipe_cost_cents
        required=recipe_requirements(parsed)
        for iid,needed in required.items():
            ingredient=db.session.get(Ingredient,iid)
            stock=IngredientStock.query.filter_by(ingredient_id=iid,location='kitchen').with_for_update().first()
            available=stock.qty if stock else 0
            if available+1e-8<needed: raise ValueError(f'Insufficient {ingredient.name}: need {needed:g} {ingredient.unit}, available {available:g}')
        rule_id=request.form.get('discount_rule_id') or None
        discount_percent=0.0
        rule=None
        if rule_id:
            rule=DiscountRule.query.filter_by(id=int(rule_id),active=True).first()
            if not rule: raise ValueError('Selected discount is no longer active.')
            now=datetime.now(pytz.timezone('Africa/Nairobi')).strftime('%H:%M')
            if rule.start_time and rule.end_time and not _within_rule_window(rule,now): raise ValueError('This promotion is outside its configured hours.')
            discount_percent=float(rule.percent)
        customer_id=request.form.get('customer_id') or None
        loyalty_on=AppSetting.query.filter_by(key='LOYALTY_ENABLED',value='1').first() is not None
        customer=CafeCustomer.query.get(int(customer_id)) if customer_id and loyalty_on else None
        if customer_id and loyalty_on and not customer: raise ValueError('Selected loyalty customer does not exist.')
        subtotal=sum(int(round(q*product.price_cents)) for product,q in parsed)
        discount_cents=min(subtotal,int(round(subtotal*discount_percent/100)))
        promo_total=subtotal-discount_cents
        loyalty_discount_cents=0; loyalty_points_redeemed=0
        if request.form.get('redeem_reward')=='1':
            if not loyalty_on or not customer: raise ValueError('Choose an eligible loyalty customer to redeem points.')
            threshold_row=AppSetting.query.filter_by(key='LOYALTY_REWARD_POINTS').first()
            value_row=AppSetting.query.filter_by(key='LOYALTY_REWARD_VALUE_KSH').first()
            threshold=max(1,int(threshold_row.value if threshold_row and threshold_row.value else '100'))
            reward_cents=max(0,int(round(float(value_row.value if value_row and value_row.value else '100')*100)))
            if customer.points<threshold: raise ValueError(f'Customer needs {threshold} points to redeem; balance is {customer.points}.')
            loyalty_points_redeemed=threshold
            loyalty_discount_cents=min(promo_total,reward_cents)
            if loyalty_discount_cents<=0: raise ValueError('The promotion already covers the full bill; no loyalty reward was applied.')
        total_cents=promo_total-loyalty_discount_cents
        amount_given=int(round(float(request.form.get('amount_given',0) or 0)*100))
        change_due=max(0,amount_given-total_cents) if method=='cash' else 0
        if method=='cash' and amount_given<total_cents: raise ValueError('Cash received is less than the amount due.')
        mpesa_ref=(request.form.get('mpesa_ref') or '').strip()
        if method=='mpesa' and not mpesa_ref: raise ValueError('Enter the M-Pesa reference for this payment.')
        order=Order(user_id=current_user.id,status='closed',table_number=request.form.get('table_number'),payment_method=method,mpesa_ref=mpesa_ref,
            amount_given_cents=amount_given,change_due_cents=change_due,cashier_name=current_user.username,cash_shift_id=shift.id,
            customer_id=customer.id if customer else None,discount_cents=discount_cents,
            loyalty_discount_cents=loyalty_discount_cents,loyalty_points_redeemed=loyalty_points_redeemed)
        db.session.add(order); db.session.flush(); subtotal_calc=0
        from models import OrderItemCost
        for product,qty in parsed:
            line_total=int(round(qty*product.price_cents)); subtotal_calc+=line_total
            oi=OrderItem(order=order,product_id=product.id,qty=qty,unit_price_cents=product.price_cents,line_total_cents=line_total)
            db.session.add(oi); db.session.flush()
            recipe=Recipe.query.filter_by(product_id=product.id).first()
            unit_cost=recipe_cost_cents(recipe) if recipe else (product.cost_cents or 0)
            db.session.add(OrderItemCost(order_item_id=oi.id,ingredient_cost_cents=int(round(unit_cost*qty)),basis='recipe' if recipe else 'legacy'))
        order.subtotal_cents=subtotal_calc; order.total_cents=total_cents; order.receipt_no=f'R{order.id:06d}'
        consume_order_recipes(db.session,parsed,f'order:{order.id}')
        for product,qty in parsed:
            if Recipe.query.filter_by(product_id=product.id).first(): continue
            if product.category=='menu': continue
            loc='store' if product.category=='resale' else 'kitchen'
            adjust_stock(db.session,product,loc,-qty,reason='sale',ref=f'order:{order.id}')
        if customer:
            points_setting=AppSetting.query.filter_by(key='LOYALTY_KSH_PER_POINT').first()
            ksh_per_point=max(1,int(float(points_setting.value if points_setting and points_setting.value else '100')))
            earned=max(0,total_cents//(ksh_per_point*100))
            if loyalty_points_redeemed: customer.points-=loyalty_points_redeemed
            customer.points+=earned; customer.visits+=1
        # A kitchen ticket is already printed when an order was held. Avoid reprinting
        # it at checkout; otherwise direct checkout must send a fresh ticket.
        table_number=(request.form.get('table_number') or '').strip()
        previously_held=bool(table_number and Order.query.filter_by(table_number=table_number,status='open').first())
        if table_number:
            held=Order.query.filter_by(table_number=table_number,status='open').first()
            if held: held.status='abandoned'
        if method=='cash': shift.expected_cash_cents+=total_cents
        db.session.commit()
        kitchen_url=None if previously_held else url_for('pos.print_kitchen',order_id=order.id)
        return jsonify({'status':'OK','order_id':order.id,'redirect':url_for('pos.receipt',order_id=order.id),'kitchen_url':kitchen_url})
    except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
        db.session.rollback(); return jsonify({'status':'ERROR','message':str(exc)}),400
    except Exception:
        db.session.rollback(); raise

@bp.route("/receipt/<int:order_id>")
@login_required
def receipt(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        flash("Receipt not found", "danger")
        return redirect(url_for("pos.pos"))
    return render_template("receipt.html", order=order, cents_to_money=cents_to_money)

@bp.route("/receipts")
@login_required
@admin_required
def receipts():
    cleanup_stale_orders()
    start = request.args.get("start")
    end = request.args.get("end")

    if not start or not end:
        today = datetime.utcnow().date()
        start_dt = datetime.combine(today, datetime.min.time())
        end_dt = datetime.combine(today, datetime.max.time())
        start = today.strftime("%Y-%m-%d")
        end = today.strftime("%Y-%m-%d")
    else:
        start_dt = datetime.strptime(start, "%Y-%m-%d")
        end_dt = datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1)

    orders = (
        db.session.query(Order)
        .filter(Order.ts >= start_dt, Order.ts < end_dt)
        .order_by(Order.ts.desc())
        .all()
    )
    return render_template(
        "receipts.html", orders=orders, start=start, end=end, cents_to_money=cents_to_money
    )

@bp.route("/hold_order", methods=["POST"])
@login_required
def hold_order():
    cleanup_stale_orders()
    try:
        table_number=request.form.get('table_number','').strip()
        if not table_number: raise ValueError('Enter a table or order name.')
        items=json.loads(request.form.get('cart_json','[]'))
        if not isinstance(items,list) or not items: raise ValueError('Cannot hold an empty cart.')
        parsed={}; products={}
        for it in items:
            pid=int(it['product_id']); qty=float(it['qty'])
            product=Product.query.get(pid)
            if not product or not product.active: raise ValueError('A held item is unavailable.')
            if not math.isfinite(qty) or qty<=0 or qty>1000: raise ValueError('Invalid held item quantity.')
            parsed[pid]=parsed.get(pid,0)+qty; products[pid]=product
        order=Order.query.filter_by(table_number=table_number,status='open').first()
        existing={it.product_id:it.qty for it in order.items} if order else {}
        if order: OrderItem.query.filter_by(order_id=order.id).delete()
        else:
            order=Order(user_id=current_user.id,table_number=table_number,status='open',payment_method='pending',cashier_name=current_user.username)
            db.session.add(order); db.session.flush()
        subtotal=0; new_items=[]
        for pid,qty in parsed.items():
            product=products[pid]; line_total=int(round(qty*product.price_cents)); subtotal+=line_total
            db.session.add(OrderItem(order=order,product_id=pid,qty=qty,unit_price_cents=product.price_cents,line_total_cents=line_total))
            diff=qty-existing.get(pid,0)
            if diff>0: new_items.append({'product':product,'qty':diff})
        order.subtotal_cents=subtotal; order.total_cents=subtotal; db.session.commit()
        params=['only_new=1'] if new_items else []
        params.extend(f"item={it['product'].id}:{it['qty']}" for it in new_items)
        print_url=url_for('pos.print_kitchen',order_id=order.id)
        if params: print_url+='?'+('&'.join(params))
        return jsonify({'status':'OK','order_id':order.id,'table_number':table_number,'print_url':print_url}),200
    except (ValueError,TypeError,KeyError,json.JSONDecodeError) as exc:
        db.session.rollback(); return jsonify({'status':'ERROR','message':str(exc)}),400

@bp.route("/order/<int:order_id>")
@login_required
def order_details(order_id):
    order = Order.query.get_or_404(order_id)
    return jsonify({
        "id": order.id,
        "table_number": order.table_number,
        "items": [
            {"product_id": i.product_id, "name": i.product.name, "price_cents": i.unit_price_cents, "qty": i.qty, "available": _available_recipe_units(i.product)}
            for i in order.items
        ]
    })

@bp.route("/open_orders")
@login_required
def open_orders():
    orders = Order.query.filter_by(status="open").all()
    return jsonify([
        {"id": o.id, "table_number": o.table_number, "subtotal": o.subtotal_cents}
        for o in orders
    ])


@bp.route("/order_by_table/<table_number>")
@login_required
def order_by_table(table_number):
    order = Order.query.filter_by(table_number=table_number, status="open").first()
    if not order:
        return jsonify({"id": None, "items": []})

    return jsonify({
        "id": order.id,
        "table_number": order.table_number,
        "items": [
            {
                "product_id": i.product_id,
                "name": i.product.name,
                "price_cents": i.unit_price_cents,
                "qty": i.qty,
                "available": _available_recipe_units(i.product)
            }
            for i in order.items
        ]
    })


@bp.route("/cancel_order/<int:order_id>", methods=["POST"])
@login_required
def cancel_order(order_id):
    order = Order.query.get_or_404(order_id)
    if order.status != "open":
        return "Cannot cancel non-held order", 400
    order.status = "abandoned"
    db.session.commit()
    return "OK", 200


@bp.route("/print_kitchen/<int:order_id>")
@login_required
def print_kitchen(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        flash("Order not found", "danger")
        return redirect(url_for("dashboard.index"))

    only_new = request.args.get("only_new") == "1"
    items = []

    # 🔹 Decide order type
    if order.status == "closed" and not only_new:
        order_type = "WALK-IN"
    elif order.status == "open" and only_new:
        order_type = "UPDATED"
    else:
        order_type = "HELD"

    if only_new:
        raw_items = request.args.getlist("item")
        for raw in raw_items:
            try:
                pid, qty = raw.split(":")
                product = Product.query.get(int(pid))
                if product:
                    items.append({"product": product, "qty": float(qty)})
            except Exception:
                continue
    else:
        items = [{"product": it.product, "qty": it.qty} for it in order.items]

    return render_template("kitchen_ticket.html", order=order, items=items, order_type=order_type)




