# utils.py
from functools import wraps
from flask import redirect, url_for, flash
from flask_login import current_user

# ---------- Decorators ----------
def admin_required(func):
    """Restrict a route to admin users only."""
    @wraps(func)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash("Admin access required", "warning")
            return redirect(url_for("dashboard.index"))
        return func(*args, **kwargs)
    return wrapper

# ---------- Money helpers ----------
def money_to_cents(value):
    """
    Convert a form value / float / str to integer cents.
    Accepts "100.50", 100.5, "100" etc.
    """
    if value is None or value == "":
        return 0
    try:
        return int(round(float(value) * 100))
    except (ValueError, TypeError):
        return 0

def cents_to_money(cents):
    """
    Convert integer cents into float money with 2 decimals.
    """
    try:
        return round(cents / 100.0, 2)
    except (TypeError, ZeroDivisionError):
        return 0.0


EXPENSE_CATEGORIES = {
    "🧺 Utilities" : [
		"Tap Water",
		"Gas (LPG)",
		"Electricity",
		"Fuel & Transport",
		"Deliveries",
		"Waste Disposal",
		"Security",
		"Rent",
		"Internet",
        "Others"
	],
    
	" 🥦 Vegetables" : [
		"Onions (red)",
		"Onions (white)",
		"Garlic",
		"Tomatoes",
		"Lettuce"
	],

	"🧂 Oils & Seasonings" : [
		"Cooking oil (vegetable or sunflower)",
		"Salt",
		"Black pepper",
		"Mixed spices (pilau masala, curry powder, paprika)",
		"Fresh herbs (coriander, rosemary, thyme)",
		"Vinegar",
		"Soy sauce",
		"Tomato Sauce",
		"Chilli Sauce",
		"Mayonaise",
		"Mustard Sauce",
		"(BBQ) Barbacue Sauce"
	],


	"🍞 Breakfast Items" : [
		"Sandwich Bread (loaves)",
        "Burger buns",
		"Hotdog buns",
		"Milk",
        "Eggs (30 Pc Tray)",
		"Honey",
		"Sugar (white and brown)",
		"Tea Leaves",
		"Coffee",
        "Lemons",
	],

	"🧼 Cleaning & Service Supplies" : [
		'Coffee Cups + Lids',
		'Clear cups (tumblers)'
		"Stirrers"
		"Packing Bags - Big",
		"Packing Bags - Small"
		"Serviettes/napkins",
		"Dish soap",
		"Sponges & scrubbers",
		"Trash bags",
		"Paper towels (Serviettes)",
		"Hand sanitizer"
	],

	"🔪 Food Prep Tools" : [
		"Cutting boards",
		"Chef knives & specialty blades",
		"Mixing bowls",
		"Blenders & food processors",
		"Mandolins & slicers",
		"Scales & measuring cups"
	],

	"🧼 Cleaning & Sanitation Supplies" : [
		"Dishwashing machines",
		"Mops, brooms, and buckets",
		"Sanitizers & degreasers",
		"Griddle brushes & scrapers",
		"Hand soap & paper towels",
		"Trash bins & liners"
	],

	"🍽️ Smallwares & Serving Items" : [
		"Pots, pans, and baking sheets",
		"Tongs, ladles, spatulas",
		"Serving trays & platters",
		"Plates, bowls, and cutlery",
		"Glassware & mugs"
	],

	"🧺 Front-of-House Essentials" : [
		"Serviettes/napkins",
		"Tablecloths",
		"Condiment dispensers",
		"Menu holders",
		"Salt & pepper shakers"
	],

	" 🧯 Safety & Ventilation" : [
		"Fire extinguishers",
		"First aid kits",
		"Vent hoods & filters",
		"Non-slip mats",
		"Protective gloves & aprons"
	]	
}
