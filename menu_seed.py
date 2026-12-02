"""CK's Coffee Shop menu and editable provisional recipe quantities.

All quantities below are starter estimates, not verified kitchen standards.
An administrator should adjust them to match actual portions and supplier packs.
Ingredient units are normalized to g, ml and pc.
"""
from models import Product, Ingredient, IngredientStock, Recipe, RecipeIngredient, Stock, InventoryLocation, AppSetting

# product name, category, selling price KSh, sale unit
MENU = [
 ("Americano","Coffee",100,"cup"),("Cappuccino","Coffee",180,"cup"),("Latte","Coffee",200,"cup"),
 ("Mocha","Coffee",200,"cup"),("Meru Uji","Porridge & Local",70,"cup"),
 ("Raw Uji (1 litre)","Porridge & Local",130,"bottle"),("Mhogo Nazi + Kachumbari","Porridge & Local",120,"portion"),
 ("Dawa","Porridge & Local",150,"cup"),("Burger","Burgers & Hot Food",220,"piece"),
 ("Cheeseburger","Burgers & Hot Food",300,"piece"), ("Cheeseburger + Chips","Burgers & Hot Food",430,"portion"),
 ("Burger + Chips","Burgers & Hot Food",350,"portion"), ("Chicken + Chips","Burgers & Hot Food",370,"portion"),
 ("Quarter Chicken","Burgers & Hot Food",250,"portion"), ("Honey Glazed Chicken Wings","Burgers & Hot Food",250,"portion"),
 ("Hotdog","Burgers & Hot Food",170,"piece"),("Chips","Burgers & Hot Food",140,"portion"),
 ("Sandwich","Light Bites",150,"piece"),("Cheese Sandwich","Light Bites",200,"piece"),
 ("Crepes","Light Bites",150,"piece"),("Sausages","Light Bites",70,"piece"),("Smokies","Light Bites",60,"piece"),
 ("Two Fried Eggs","Light Bites",120,"portion"),("Two Boiled Eggs","Light Bites",80,"portion"),
 ("Nuts Mix (100g)","Light Bites",250,"pack"),("Marble Cake (Slice)","Light Bites",100,"slice"),
 ("Cardamon Tea","Hot",100,"cup"),("Hot Chocolate with Milk","Hot",120, "cup"),("Hot Chocolate","Hot", 100, "cup"),
 ("Loaded Sausage","Light Bites",200,"piece"),("Coleslaw 50g","Light Bites",50,"portion"),("Bottled Water","Cold",50,"piece"),
 ("Soda","Cold",50,"piece"),("Chocolate Vanilla Double Scoop Ice-Cream","Cold",150,"portion"),
 ("Peach Melba Double Scoop Ice-Cream","Cold",150,"portion"),("Strawberry Vanilla Double Scoop Ice-Cream","Cold",150,"portion"),
 ("Blueberry Double Scoop Ice-Cream","Cold",150,"portion"), ("Milkshake (Chocolate)","Cold",220,"glass"),
 ("Milkshake (Strawberry)","Cold",220,"glass"), ("Milkshake (Vanilla)","Cold",220,"glass"),
 ("Espresso","Coffee",100,"shot"),("Double Espresso","Coffee",150,"double shot"),
 ("Flat White","Coffee",200,"cup"),("Macchiato","Coffee",150,"cup"),
 ("Chai Latte","Tea & Chai",180,"cup"),("Iced Latte","Cold Coffee",220,"glass"),
 ("Iced Americano","Cold Coffee",150,"glass"),("Black Tea","Tea & Chai",80,"cup"),
 ("Fresh Lemon Ginger","Hot",120,"cup"),("Croissant","Pastries",120,"piece"),
 ("Muffin","Pastries",100,"piece"),("Mandazi","Pastries",40,"piece"),
 ("Toast","Light Bites",80,"portion")
]
# ingredient name, base unit, provisional unit cost in KSh per base unit, low-stock warning threshold
INGREDIENTS = [
 ("Coffee beans","g",1.92,200),("Milk","ml",0.08,2000),("Caramel syrup","ml",1.27,250),("Hazelnut syrup","ml",1.27,250),
 ("Pepermint syrup","ml",1.27,250),("Vanilla Syrup","ml",1.27,250),("Chocolate Syrup","ml",0.52,250),
 ("Meru uji (prepared)","ml",0.2,1000),("Cassava","g",0.05,1000),("Coconut sauce","ml",2,500),
 ("Tomato","g",0.05,500),("Onion","g",0.09,500),("Lemon","pc",10,10),("Honey","ml",0.80,250),("Ginger","g",1,100),
 ("Beef patty","pc",90,10),("Burger bun","pc",18,10),("Lettuce","g",5,200),("Burger sauce","ml",0.25,250),
 ("Cheese slice","pc",35,10),("Chicken portion","pc",112,10),("Potatoes","g",0.047,2000),("Cooking oil","ml",0.28,1000),
 ("Salt","g",0.06,250), ("Sausage","pc",33.18,10),("Hotdog bun","pc",15,10),("Sandwich bread","slice",3.75,30),
 ("Spread (Magarine)","g",0.06,200),("Vienna Sausage","pc",55,10), ("Nutella","g",3.5,250),
 ("Egg","pc",16,30),("Nuts","g",1.9,500),("Cookie","pc",20,10),("Marble Cake slice","pc",53,10),("Smokie","pc",30,10),
 ("Flour","g",0.1,1000),("Sugar","g",0.14,500),("Tea/spice mix","g",1.5,100),("Filtered Water","ml",0.005,5000),
 ("Icing Sugar","g",0.26,5000),("Sandwitch beef","g",0.45,5000),("Skewers","pc",0.88,50),("Soda","pc",30,25),
 ("Bottled Water(500ml)","pc",30,25), ("Cardamon","g",2,50),("Cinnamon","g",3,50),
 ("Vomichelli","g",5,50),("Chocholate chips","g",5,50), ("Peach Melba Ice cream","ml",0.37,500),
 ("Chocolate Vanilla Ice cream","ml",0.34,500), ("Flavour syrup","ml",0.60,250),
 ("Strawberry Vanilla Ice cream","ml",0.34,500), ("Blueberry Ice cream","ml",0.37,500),
 ("Chicken Wings","pc",30,12), ("Cucumber","g",30,12),
 ("Ice cream","ml",0.34,500),
 ("Tea leaves","g",0.55,300), ("Cocoa powder","g",1.20,250), ("Cabbage","g",0.08,500),
 ("Mayonnaise","g",0.35,250), ("Hot chocolate mix","g",0.80,250), ("Drinking water","ml",0.005,5000),
 ("Croissant","pc",45,8),("Muffin","pc",35,8),("Mandazi","pc",18,12),
 ("Bread slice","slice",4,30),("Butter","g",0.45,200)
]
# Recipe ingredients as ingredient name -> quantity in ingredient's base unit per one saleable item.
RECIPES = {
 "Americano":{"Coffee beans":18,"Filtered Water":180},
 "Cappuccino":{"Coffee beans":18,"Milk":150,"Caramel syrup":8},
 "Latte":{"Coffee beans":18,"Milk":200,"Vanilla Syrup":8},
 "Mocha":{"Coffee beans":18,"Chocolate Syrup":20,"Milk":180},
 "Milkshake (Strawberry)":{"Ice cream":150,"Milk":200,"Flavour syrup":20},
 "Milkshake (Vanilla)":{"Ice cream":150,"Milk":200,"Flavour syrup":20},
 "Milkshake (Chocolate)":{"Ice cream":150,"Milk":200,"Flavour syrup":20},
 "Meru Uji":{"Meru uji (prepared)":250}, "Raw Uji (1 litre)":{"Meru uji (prepared)":1000},
 "Mhogo Nazi + Kachumbari":{"Cassava":200,"Coconut sauce":100,"Tomato":40,"Onion":20},
 "Dawa":{"Filtered Water":200,"Lemon":0.5,"Honey":15,"Ginger":5},
 "Burger":{"Beef patty":1,"Burger bun":1,"Lettuce":15,"Tomato":25,"Onion":10,"Burger sauce":20},
 "Cheeseburger":{"Beef patty":1,"Burger bun":1,"Cheese slice":1,"Lettuce":15,"Tomato":25,"Burger sauce":20},
 "Burger + Chips":{"Beef patty":1,"Burger bun":1,"Lettuce":15,"Tomato":25,"Onion":10,"Burger sauce":20,"Potatoes":200,"Cooking oil":30,"Salt":3},
 "Chicken + Chips":{"Chicken portion":1,"Potatoes":250,"Cooking oil":40,"Salt":4}, "Quarter Chicken":{"Chicken portion":1},
 "Hotdog":{"Vienna Sausage":1,"Hotdog bun":1,"Onion":10,"Burger sauce":15},
 "Chips":{"Potatoes":300,"Cooking oil":45,"Salt":4},
 "Sandwich":{"Sandwich bread":2,"Tomato":30,"Lettuce":10,"Spread (Magarine)":15},
 "Cheese Sandwich":{"Sandwich bread":2,"Cheese slice":1,"Tomato":25},
 "Crepes":{"Flour":60,"Milk":60,"Egg":0.5,"Sugar":10,"Nutella":25},
 "Sausages":{"Sausage":1,"Cooking oil":5}, "Smokies":{"Smokie":1},
 "Two Fried Eggs":{"Egg":2,"Cooking oil":8,"Salt":2}, "Two Boiled Eggs":{"Egg":2,"Salt":1},
 "Nuts Mix (100g)":{"Nuts":100,"Cookie":1}, "Marble Cake (Slice)":{"Marble Cake slice":1},
 "Cheeseburger + Chips": {"Beef patty":1,"Burger bun":1,"Cheese slice":1,"Lettuce":15,"Tomato":25,"Burger sauce":20,"Potatoes":200,"Cooking oil":30,"Salt":3},
 "Loaded Sausage":{"Sausage":1,"Cooking oil":5,"Onion":15,"Burger sauce":20,"Cheese slice":1},
 "Chocolate Vanilla Double Scoop Ice-Cream":{"Chocolate Vanilla Ice cream":100,"Ice cream":100},
 "Strawberry Vanilla Double Scoop Ice-Cream":{"Strawberry Vanilla Ice cream":100,"Ice cream":100},
 "Peach Melba Double Scoop Ice-Cream":{"Peach Melba Ice cream":100,"Ice cream":100,"Flavour syrup":10},
 "Blueberry Double Scoop Ice-Cream":{"Blueberry Ice cream":100,"Ice cream":100},
 "Cardamon Tea":{"Tea leaves":3,"Cardamon":0.5,"Sugar":8,"Filtered Water":200},
 "Hot Chocolate with Milk":{"Hot chocolate mix":25,"Milk":180,"Sugar":5},
 "Hot Chocolate":{"Hot chocolate mix":25,"Filtered Water":180,"Sugar":5},
 "Coleslaw 50g":{"Cabbage":40,"Mayonnaise":8,"Tomato":2},
 "Bottled Water":{"Bottled Water(500ml)":1},
 "Soda":{"Soda":1},
 "Honey Glazed Chicken Wings":{"Chicken Wings":4,"Honey":20,"Cooking oil":10,"Salt":3},
 "Espresso":{"Coffee beans":18,"Filtered Water":30},
 "Double Espresso":{"Coffee beans":36,"Filtered Water":45},
 "Flat White":{"Coffee beans":18,"Milk":160},
 "Macchiato":{"Coffee beans":18,"Milk":30},
 "Chai Latte":{"Tea/spice mix":5,"Milk":180,"Sugar":10,"Filtered Water":80},
 "Iced Latte":{"Coffee beans":18,"Milk":200,"Flavour syrup":10,"Filtered Water":60},
 "Iced Americano":{"Coffee beans":18,"Filtered Water":180},
 "Black Tea":{"Tea leaves":3,"Sugar":8,"Filtered Water":200},
 "Fresh Lemon Ginger":{"Filtered Water":200,"Lemon":0.5,"Ginger":8,"Honey":12},
 "Croissant":{"Croissant":1},"Muffin":{"Muffin":1},"Mandazi":{"Mandazi":1},
 "Toast":{"Bread slice":2,"Butter":10},
 }

def seed_menu(db, sync_prices=True):
    ingredient_map={}
    for name,unit,cost,threshold in INGREDIENTS:
        obj=Ingredient.query.filter_by(name=name).first()
        if obj is None:
            obj=Ingredient(name=name,unit=unit,unit_cost_cents=int(round(cost*100)),low_stock_threshold=threshold)
            db.session.add(obj); db.session.flush()
        ingredient_map[name]=obj
        if IngredientStock.query.filter_by(ingredient_id=obj.id,location="kitchen").first() is None:
            db.session.add(IngredientStock(ingredient_id=obj.id,location="kitchen",qty=0))
    products={}
    for name,category,price,unit in MENU:
        product=Product.query.filter(db.func.lower(Product.name)==name.lower(),Product.category.in_(["menu","resale"])).first()
        if product is None:
            product=Product(name=name,category="menu",menu_group=category,unit=unit,price_cents=price*100,cost_cents=0,active=True)
            db.session.add(product); db.session.flush()
        else:
            # Versioned menu sync updates prices only when explicitly requested.
            # The additions-only upgrade preserves existing café prices.
            if sync_prices: product.price_cents=price*100
            product.category="menu"; product.menu_group=category; product.unit=unit
        products[name]=product
        for loc in ["kitchen","store"]:
            if Stock.query.filter_by(product_id=product.id,location=loc).first() is None:
                db.session.add(Stock(product_id=product.id,location=loc,qty=0))
        recipe=Recipe.query.filter_by(product_id=product.id).first()
        if recipe is None:
            recipe=Recipe(product_id=product.id,notes="Starter recipe: verify quantities with the café",is_provisional=True)
            db.session.add(recipe); db.session.flush()
        if not recipe.ingredients and RECIPES.get(name):
            for ingredient_name,qty in RECIPES[name].items():
                db.session.add(RecipeIngredient(recipe_id=recipe.id,ingredient_id=ingredient_map[ingredient_name].id,quantity=qty))
    marker=AppSetting.query.filter_by(key="cks_menu_seed_v1").first()
    if marker is None:
        db.session.add(AppSetting(key="cks_menu_seed_v1",value="2026-11-12"))
    db.session.commit()
    return len(products),len(ingredient_map)
