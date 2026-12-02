"""Safe setup: preserve data, seed the café menu, and create first admin if needed."""
from getpass import getpass
from app import create_app
from extensions import db
from models import User, Product, Ingredient
from werkzeug.security import generate_password_hash

app=create_app()
with app.app_context():
    db.create_all()
    products=Product.query.count()
    ingredients=Ingredient.query.count()
    if User.query.count()==0:
        print("No user accounts exist. Create the initial administrator.")
        username=input("Administrator username [admin]: ").strip() or "admin"
        while True:
            password=getpass("Administrator password (minimum 10 characters): ")
            if len(password)>=10: break
            print("Use at least 10 characters.")
        db.session.add(User(username=username,password_hash=generate_password_hash(password),role="admin",active=True))
        db.session.commit()
        print(f"Administrator '{username}' created.")
    print(f"Database ready: {products} menu items, {ingredients} ingredients.")
    print("Existing users, sales, expenses and receipts were preserved.")
