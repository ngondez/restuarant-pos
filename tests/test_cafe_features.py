from datetime import date
from extensions import db
from models import (User, Product, Ingredient, IngredientStock, Recipe, RecipeIngredient,
                    Supplier, PurchaseOrder, PurchaseLine, IngredientBatch, CashShift,
                    AppSetting, DiscountRule, Order, CafeCustomer)
from menu_seed import seed_menu
import json

def login(client, username='admin'):
    return client.post('/login', data={'username': username, 'password': 'test'}, follow_redirects=True)


def open_shift(app, username='admin', float_ksh=500):
    with app.app_context():
        user=User.query.filter_by(username=username).one()
        shift=CashShift(user_id=user.id,opening_cash_cents=int(float_ksh*100),expected_cash_cents=int(float_ksh*100))
        db.session.add(shift); db.session.commit()
        return shift.id


def test_pos_page_renders_once_and_cart_script_is_present(app, client):
    login(client)
    response=client.get('/pos')
    assert response.status_code==302  # till must be opened first
    open_shift(app)
    response=client.get('/pos')
    assert response.status_code==200
    assert b'add-menu-item' in response.data
    assert b'Checkout & Print' in response.data


def test_admin_can_create_menu_item_and_recipe_from_ui(app, client):
    with app.app_context():
        seed_menu(db)
        beans=Ingredient.query.filter_by(name='Coffee beans').one()
        milk=Ingredient.query.filter_by(name='Milk').one()
        bean_id, milk_id=beans.id, milk.id
    login(client)
    response=client.post('/recipes/menu-item', data={
        'name':'Test Flat White','category':'Coffee','unit':'cup','price':'250',
        'ingredient_id[]':[bean_id,milk_id],'quantity[]':['18','120'],'notes':'Test recipe'
    },follow_redirects=True)
    assert response.status_code==200
    with app.app_context():
        item=Product.query.filter_by(name='Test Flat White').one()
        assert item.menu_group=='Coffee'
        assert item.recipe and len(item.recipe.ingredients)==2


def test_admin_email_settings_and_app_password_are_encrypted(app, client):
    login(client)
    client.post('/cafe-admin/settings',data={
        'settings_section':'email','SMTP_USER':'cafe.test@gmail.com','SMTP_PASS':'example-app-password',
        'REPORT_RECIPIENT':'owner@example.com','REPORT_ENABLED':'1','REPORT_TIME':'18:30'
    },follow_redirects=True)
    with app.app_context():
        assert AppSetting.query.filter_by(key='REPORT_RECIPIENT',value='owner@example.com').one()
        secret=AppSetting.query.filter_by(key='SMTP_PASS').one().value
        assert secret.startswith('enc:') and 'example-app-password' not in secret


def test_supplier_purchase_receipt_updates_stock_and_expiry(app, client):
    with app.app_context():
        seed_menu(db)
        supplier=Supplier(name='Test Supplier'); ingredient=Ingredient.query.filter_by(name='Milk').one()
        db.session.add(supplier); db.session.commit(); supplier_id, ingredient_id=supplier.id, ingredient.id
    login(client)
    response=client.post('/cafe-admin/purchase',data={
        'supplier_id':supplier_id,'reference':'INV-TEST-01','action':'receive',
        'ingredient_id[]':[ingredient_id],'quantity[]':['5000'],'unit_cost[]':['0.08'],
        'expiry_date[]':[date.today().isoformat()]
    },follow_redirects=True)
    assert response.status_code==200
    with app.app_context():
        stock=IngredientStock.query.filter_by(ingredient_id=ingredient_id,location='kitchen').one()
        assert stock.qty>=5000
        assert PurchaseOrder.query.filter_by(reference='INV-TEST-01',status='received').count()==1
        assert IngredientBatch.query.filter_by(ingredient_id=ingredient_id).count()>=1


def test_shift_open_and_close_records_variance(app, client):
    login(client,'cashier')
    client.post('/cafe-admin/till',data={'action':'open','opening_cash':'1000','opening_notes':'float'},follow_redirects=True)
    response=client.post('/cafe-admin/till',data={'action':'close','counted_cash':'990','closing_notes':'short by 10'},follow_redirects=True)
    assert response.status_code==200
    with app.app_context():
        shift=CashShift.query.filter_by(user_id=User.query.filter_by(username='cashier').one().id).one()
        assert not shift.is_open
        assert shift.expected_cash_cents==100000
        assert shift.variance_cents==-1000


def test_admin_discount_is_snapshotted_on_sale(app, client):
    with app.app_context():
        seed_menu(db)
        burger=Product.query.filter_by(name='Burger').one()
        for line in burger.recipe.ingredients:
            IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location='kitchen').one().qty=line.quantity*2
        admin=User.query.filter_by(username='admin').one()
        shift=CashShift(user_id=admin.id,opening_cash_cents=10000,expected_cash_cents=10000)
        rule=DiscountRule(name='Staff 10%',percent=10,active=True)
        db.session.add_all([shift,rule]); db.session.commit(); pid,rule_id=burger.id,rule.id
    login(client)
    response=client.post('/checkout',data={'cart_json':'[{"product_id":%s,"qty":1}]'%pid,
        'payment_method':'cash','amount_given':'198','discount_rule_id':rule_id},headers={'Accept':'application/json'})
    assert response.status_code==200,response.get_json()
    with app.app_context():
        sale=Order.query.filter_by(status='closed').one()
        assert sale.subtotal_cents==22000 and sale.discount_cents==2200 and sale.total_cents==19800
        assert sale.cash_shift_id is not None


def test_draft_purchase_does_not_change_stock_until_received(app, client):
    with app.app_context():
        seed_menu(db)
        supplier=Supplier(name='Draft Supplier'); ingredient=Ingredient.query.filter_by(name='Coffee beans').one()
        db.session.add(supplier); db.session.commit(); supplier_id,ingredient_id=supplier.id,ingredient.id
    login(client)
    response=client.post('/cafe-admin/purchase',data={
        'supplier_id':supplier_id,'reference':'PO-DRAFT-01','action':'draft',
        'ingredient_id[]':[ingredient_id],'quantity[]':['1000'],'unit_cost[]':['2.00'],
        'expiry_date[]':['']
    },follow_redirects=True)
    assert response.status_code==200
    with app.app_context():
        po=PurchaseOrder.query.filter_by(reference='PO-DRAFT-01').one(); po_id=po.id
        assert po.status=='draft'
        assert IngredientStock.query.filter_by(ingredient_id=ingredient_id,location='kitchen').one().qty==0
    response=client.post(f'/cafe-admin/purchase/{po_id}/receive',follow_redirects=True)
    assert response.status_code==200
    with app.app_context():
        assert PurchaseOrder.query.get(po_id).status=='received'
        assert IngredientStock.query.filter_by(ingredient_id=ingredient_id,location='kitchen').one().qty==1000


def test_cash_expense_reduces_expected_till_cash(app,client):
    login(client)
    client.post('/cafe-admin/till',data={'action':'open','opening_cash':'1000'},follow_redirects=True)
    client.post('/expenses/',data={'category':'other','amount':'100','note':'cash supplies','payment_method':'cash'},follow_redirects=True)
    client.post('/cafe-admin/till',data={'action':'close','counted_cash':'900'},follow_redirects=True)
    with app.app_context():
        shift=CashShift.query.filter_by(user_id=User.query.filter_by(username='admin').one().id).one()
        assert shift.expected_cash_cents==90000
        assert shift.variance_cents==0


def test_loyalty_reward_redemption_applies_discount_and_deducts_points(app, client):
    with app.app_context():
        seed_menu(db)
        latte=Product.query.filter_by(name='Latte').one()
        for line in latte.recipe.ingredients:
            IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location='kitchen').one().qty=line.quantity*3
        customer=CafeCustomer(name='Reward Customer',phone='0700000001',points=200)
        admin=User.query.filter_by(username='admin').one()
        shift=CashShift(user_id=admin.id,opening_cash_cents=50000,expected_cash_cents=50000)
        db.session.add_all([customer,shift])
        db.session.add_all([AppSetting(key='LOYALTY_ENABLED',value='1'),AppSetting(key='LOYALTY_KSH_PER_POINT',value='100'),
            AppSetting(key='LOYALTY_REWARD_POINTS',value='100'),AppSetting(key='LOYALTY_REWARD_VALUE_KSH',value='100')])
        db.session.commit(); product_id=latte.id; customer_id=customer.id
    login(client)
    response=client.post('/checkout',data={'cart_json':json.dumps([{'product_id':product_id,'qty':1}]),
        'payment_method':'cash','amount_given':'100','customer_id':customer_id,'redeem_reward':'1'},headers={'Accept':'application/json'})
    assert response.status_code==200,response.get_json()
    with app.app_context():
        sale=Order.query.filter_by(status='closed').one()
        customer=CafeCustomer.query.get(customer_id)
        assert sale.subtotal_cents==20000
        assert sale.loyalty_points_redeemed==100
        assert sale.loyalty_discount_cents==10000
        assert sale.total_cents==10000
        assert customer.points==101  # 200 starting - 100 redeemed + 1 earned


def test_seed_includes_coffee_shop_additions(app):
    with app.app_context():
        seed_menu(db)
        expected={'Espresso','Double Espresso','Flat White','Macchiato','Chai Latte','Iced Latte','Iced Americano','Black Tea','Fresh Lemon Ginger','Croissant','Muffin','Mandazi','Toast'}
        names={p.name for p in Product.query.all()}
        assert expected <= names
        assert all(Product.query.filter_by(name=name).one().recipe.ingredients for name in expected)
