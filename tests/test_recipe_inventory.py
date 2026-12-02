import json
import pytest
from extensions import db
from models import Product, Ingredient, IngredientStock, Recipe, RecipeIngredient, Order, OrderItem, IngredientLedger, CashShift, User
from menu_seed import seed_menu, MENU, INGREDIENTS

def login(client,username="admin"):
    return client.post("/login",data={"username":username,"password":"test"},follow_redirects=True)

def test_seed_menu_is_idempotent_and_does_not_duplicate(app):
    with app.app_context():
        seed_menu(db); seed_menu(db)
        assert Product.query.count()==len(MENU)
        assert Ingredient.query.count()==len({row[0] for row in INGREDIENTS})
        assert all(product.recipe and product.recipe.ingredients for product in Product.query.filter_by(category='menu').all())

def test_recipe_checkout_deducts_only_recipe_ingredients(app,client):
    with app.app_context():
        seed_menu(db)
        burger=Product.query.filter_by(name="Burger").one()
        patty=Ingredient.query.filter_by(name="Beef patty").one()
        bun=Ingredient.query.filter_by(name="Burger bun").one()
        for ingredient,qty in [(patty,5),(bun,5)]:
            IngredientStock.query.filter_by(ingredient_id=ingredient.id,location="kitchen").one().qty=qty
        # Set every other burger recipe ingredient to sufficient stock.
        for line in burger.recipe.ingredients:
            stock=IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location="kitchen").one()
            stock.qty=max(stock.qty,line.quantity*3)
        db.session.commit(); burger_id=burger.id; patty_id=patty.id; bun_id=bun.id
        admin=User.query.filter_by(username='admin').one(); db.session.add(CashShift(user_id=admin.id,opening_cash_cents=50000,expected_cash_cents=50000)); db.session.commit()
    login(client)
    response=client.post("/checkout",data={"cart_json":json.dumps([{"product_id":burger_id,"qty":1}]),"payment_method":"cash","amount_given":"220","change_due":"0"})
    assert response.status_code==200, response.get_json()
    with app.app_context():
        assert IngredientStock.query.filter_by(ingredient_id=patty_id,location="kitchen").one().qty==4
        assert IngredientStock.query.filter_by(ingredient_id=bun_id,location="kitchen").one().qty==4
        assert IngredientLedger.query.filter_by(ingredient_id=patty_id,reason="sale").count()==1
        assert Order.query.filter_by(status="closed").count()==1

def test_checkout_rejects_insufficient_ingredients_without_partial_sale(app,client):
    with app.app_context():
        seed_menu(db); burger=Product.query.filter_by(name="Burger").one(); pid=burger.id
        admin=User.query.filter_by(username='admin').one(); db.session.add(CashShift(user_id=admin.id,opening_cash_cents=50000,expected_cash_cents=50000)); db.session.commit()
    login(client)
    response=client.post("/checkout",data={"cart_json":json.dumps([{"product_id":pid,"qty":1}]),"payment_method":"cash"})
    assert response.status_code==400
    with app.app_context():
        assert Order.query.count()==0
        assert IngredientLedger.query.filter_by(reason="sale").count()==0

def test_missing_recipe_blocks_menu_sale(app,client):
    with app.app_context():
        product=Product(name="Unconfigured",category="menu",unit="piece",price_cents=10000); db.session.add(product); db.session.flush(); pid=product.id
        admin=User.query.filter_by(username='admin').one(); db.session.add(CashShift(user_id=admin.id,opening_cash_cents=50000,expected_cash_cents=50000)); db.session.commit()
    login(client)
    response=client.post("/checkout",data={"cart_json":json.dumps([{"product_id":pid,"qty":1}]),"payment_method":"cash"})
    assert response.status_code==400
    assert "no recipe" in response.get_json()["message"].lower()

def test_cashier_cannot_manage_recipes(app,client):
    login(client,"cashier")
    response=client.get("/recipes/")
    assert response.status_code in (302,403)


def test_clerk_navigation_is_sales_and_till_only(app,client):
    login(client,"cashier")
    response=client.get('/')
    assert response.status_code==302 and response.location.endswith('/pos')
    response=client.get('/receipts')
    assert response.status_code in (302,403)
    assert client.get('/products/export_excel').status_code in (302,403)
    assert client.get('/products/export_inventory').status_code in (302,403)


def test_pos_out_of_ingredients_details_button_shows_missing_ingredients(app,client):
    with app.app_context():
        seed_menu(db)
        product=Product.query.filter_by(name='Burger').one()
        # Make one recipe ingredient insufficient, while the others remain stocked.
        target=product.recipe.ingredients[0]
        stock=IngredientStock.query.filter_by(ingredient_id=target.ingredient_id,location='kitchen').one()
        stock.qty=0
        for line in product.recipe.ingredients[1:]:
            other=IngredientStock.query.filter_by(ingredient_id=line.ingredient_id,location='kitchen').one()
            other.qty=max(other.qty,line.quantity*3)
        cashier=User.query.filter_by(username='cashier').one()
        db.session.add(CashShift(user_id=cashier.id,opening_cash_cents=50000,expected_cash_cents=50000)); db.session.commit()
        missing_name=target.ingredient.name
    login(client,'cashier')
    response=client.get('/pos')
    assert response.status_code==200
    assert b'Out of ingredients' in response.data
    assert b'missingIngredientsModal' in response.data
    assert missing_name.encode() in response.data
