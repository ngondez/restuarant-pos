# routes/users.py
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash
from extensions import db
from models import User
from utils import admin_required

bp = Blueprint("users", __name__, url_prefix="/users")

@bp.route("/")
@login_required
@admin_required
def list_users():
    users = db.session.query(User).all()
    return render_template("users.html", users=users)

@bp.route("/create", methods=["POST"])
@login_required
@admin_required
def create():
    username = request.form["username"]
    password = request.form["password"]
    role = request.form.get("role","clerk")
    email = request.form["email"]
    if db.session.query(User).filter_by(username=username).first():
        flash("Username already exists", "warning")
        return redirect(url_for("users.list_users"))
    u = User(
        username=username, 
        password_hash=generate_password_hash(password), 
        role=role,
        email=email
        )
    db.session.add(u); db.session.commit()
    flash("User created", "success")
    return redirect(url_for("users.list_users"))

@bp.route("/<int:uid>/update", methods=["POST"])
@login_required
@admin_required
def update(uid):
    u = db.session.get(User, uid)
    if not u:
        flash("User not found", "danger")
        return redirect(url_for("users.list_users"))
    u.role = request.form.get("role", u.role)
    u.active = bool(request.form.get("active"))
    if request.form.get("password"):
        u.password_hash = generate_password_hash(request.form["password"])
    db.session.commit()
    flash("User updated", "success")
    return redirect(url_for("users.list_users"))

@bp.route("/<int:uid>/delete", methods=["POST"])
@login_required
@admin_required
def delete(uid):
    u = db.session.get(User, uid)
    if not u:
        flash("User not found", "danger")
        return redirect(url_for("users.list_users"))
    try:
        db.session.delete(u); db.session.commit()
        flash(f"User {u.username} deleted", "success")
    except Exception as e:
        db.session.rollback()
        flash(f"Error deleting user: {str(e)}", "danger")
    return redirect(url_for("users.list_users"))
