# app.py

import os
import shutil
import sqlite3
from pathlib import Path
from datetime import datetime
from flask import (
    Flask, current_app, render_template, redirect, flash,
    url_for
) 
from config import Config
from extensions import db, login_manager
from routes import (
    dashboard, auth, users, products, inventory, pos,
    reports, backup_routes, expenses, recipes, cafe_admin
)
from models import User, Product, AppSetting

from datetime import datetime

from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from flask_wtf.csrf import CSRFError

def _init_extensions(app):
    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"


def _migrate_additive_columns(app):
    """Small SQLite additive migration for columns introduced after initial installs."""
    uri=app.config.get('SQLALCHEMY_DATABASE_URI','')
    if not uri.startswith('sqlite:///') or ':memory:' in uri: return
    db_path=uri.replace('sqlite:///','',1)
    try:
        with sqlite3.connect(db_path) as conn:
            tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'order' not in tables: return
            columns={row[1] for row in conn.execute('PRAGMA table_info("order")')}
            additions={'cash_shift_id':'INTEGER','customer_id':'INTEGER','discount_cents':'INTEGER NOT NULL DEFAULT 0',
                      'loyalty_discount_cents':'INTEGER NOT NULL DEFAULT 0','loyalty_points_redeemed':'INTEGER NOT NULL DEFAULT 0'}
            for name,definition in additions.items():
                if name not in columns: conn.execute(f'ALTER TABLE "order" ADD COLUMN {name} {definition}')
            if 'expense' in tables:
                ecols={row[1] for row in conn.execute('PRAGMA table_info(expense)')}
                if 'payment_method' not in ecols: conn.execute("ALTER TABLE expense ADD COLUMN payment_method VARCHAR(20) NOT NULL DEFAULT 'cash'")
                if 'cash_shift_id' not in ecols: conn.execute('ALTER TABLE expense ADD COLUMN cash_shift_id INTEGER')
            if 'product' in tables:
                pcols={row[1] for row in conn.execute('PRAGMA table_info(product)')}
                if 'menu_group' not in pcols:
                    conn.execute("ALTER TABLE product ADD COLUMN menu_group VARCHAR(40) NOT NULL DEFAULT 'Menu'")
            conn.commit()
    except sqlite3.Error:
        app.logger.exception('Additive database migration failed')
        raise

def create_app(config_class=Config):
    app = Flask(__name__, instance_path=getattr(config_class, "INSTANCE_PATH", None), instance_relative_config=True)
    app.config.from_object(config_class)
    if not app.config.get("MAX_CONTENT_LENGTH"): app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
    os.makedirs(app.instance_path, exist_ok=True)

    _init_extensions(app)

    with app.app_context():
        # Back up before schema/menu/legacy-category upgrades whenever the SQLite
        # database needs an additive migration or a new menu seed.
        uri=app.config.get("SQLALCHEMY_DATABASE_URI", "")
        if uri.startswith("sqlite:///") and uri != "sqlite://" and not uri.endswith(":memory:"):
            db_path=Path(uri.replace("sqlite:///", "", 1))
            if db_path.exists():
                try:
                    with sqlite3.connect(str(db_path)) as conn:
                        tables={row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                        needs_backup="ingredient" not in tables
                        if "order" in tables:
                            order_columns={row[1] for row in conn.execute('PRAGMA table_info("order")')}
                            required_order_columns={'cash_shift_id','customer_id','discount_cents','loyalty_discount_cents','loyalty_points_redeemed'}
                            needs_backup=needs_backup or not required_order_columns.issubset(order_columns)
                        if "expense" in tables:
                            expense_columns={row[1] for row in conn.execute('PRAGMA table_info(expense)')}
                            needs_backup=needs_backup or not {'payment_method','cash_shift_id'}.issubset(expense_columns)
                        if "product" in tables:
                            product_columns={row[1] for row in conn.execute('PRAGMA table_info(product)')}
                            needs_backup=needs_backup or 'menu_group' not in product_columns
                        if "app_setting" in tables:
                            seed_marker=conn.execute("SELECT 1 FROM app_setting WHERE key='cks_menu_seed_v3' LIMIT 1").fetchone()
                            needs_backup=needs_backup or seed_marker is None
                        if "product" in tables:
                            old_category=conn.execute("SELECT 1 FROM product WHERE category='butchery' LIMIT 1").fetchone()
                            needs_backup=needs_backup or old_category is not None
                    if needs_backup:
                        backup=db_path.with_name(db_path.stem+"_pre_upgrade_"+datetime.now().strftime("%Y%m%d_%H%M%S")+db_path.suffix)
                        shutil.copy2(db_path,backup)
                        app.logger.warning("Pre-upgrade database backup created: %s",backup)
                except sqlite3.Error:
                    app.logger.exception("Could not inspect SQLite database before upgrade backup")
                    raise
        db.create_all()
        _migrate_additive_columns(app)
        # Versioned menu seed: apply once to existing v1 installs so newly-added
        # menu entries/recipes are present. Back up before the one-time price/group sync.
        if AppSetting.query.filter_by(key="cks_menu_seed_v2").first() is None:
            old_marker=AppSetting.query.filter_by(key="cks_menu_seed_v1").first()
            if Product.query.count()>0 and uri.startswith("sqlite:///") and not uri.endswith(":memory:"):
                try:
                    db_path=Path(uri.replace("sqlite:///", "", 1))
                    if db_path.exists():
                        backup=db_path.with_name(db_path.stem+"_before_menu_v2_"+datetime.now().strftime("%Y%m%d_%H%M%S")+db_path.suffix)
                        with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(backup)) as dst: src.backup(dst)
                        app.logger.warning("Menu v2 backup created: %s",backup)
                except Exception: app.logger.exception("Could not create pre-menu-update backup")
            from menu_seed import seed_menu
            seed_menu(db)
            marker=AppSetting.query.filter_by(key="cks_menu_seed_v2").first()
            if marker is None: db.session.add(AppSetting(key="cks_menu_seed_v2",value="2026-11-29")); db.session.commit()
        # Versioned seed for additional café menu entries/recipes (one-time per database).
        if AppSetting.query.filter_by(key="cks_menu_seed_v3").first() is None:
            from menu_seed import seed_menu
            seed_menu(db, sync_prices=False)
            db.session.add(AppSetting(key="cks_menu_seed_v3",value="2026-11-29"))
            db.session.commit()
        # Legacy meat/butcher inventory is archived out of the café interface.
        # Historical orders, stock ledgers and old inventory rows are retained.
        legacy_count=Product.query.filter_by(category="butchery").count()
        if legacy_count:
            if AppSetting.query.filter_by(key="cks_legacy_archive_v1").first() is None and uri.startswith("sqlite:///") and not uri.endswith(":memory:"):
                try:
                    db_path=Path(uri.replace("sqlite:///", "", 1))
                    if db_path.exists():
                        legacy_backup=db_path.with_name(db_path.stem+"_before_legacy_archive_"+datetime.now().strftime("%Y%m%d_%H%M%S")+db_path.suffix)
                        with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(legacy_backup)) as dst: src.backup(dst)
                except Exception: app.logger.exception("Could not create pre-legacy archive backup")
            Product.query.filter_by(category="butchery").update({"active":False,"category":"archived","menu_group":"Archived"})
            if AppSetting.query.filter_by(key="cks_legacy_archive_v1").first() is None:
                db.session.add(AppSetting(key="cks_legacy_archive_v1",value="2026-11-29"))
            db.session.commit()

    # 🔗 Register all blueprints
    app.register_blueprint(dashboard.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(users.bp)
    app.register_blueprint(products.bp)
    app.register_blueprint(inventory.bp)
    app.register_blueprint(pos.bp)
    app.register_blueprint(reports.bp)
    app.register_blueprint(backup_routes.bp)
    app.register_blueprint(expenses.bp)
    app.register_blueprint(recipes.bp)
    app.register_blueprint(cafe_admin.bp)

    # Daily reporting/backups run once per local app process; skip test app contexts.
    scheduler=None
    if not app.config.get('TESTING'):
        from apscheduler.schedulers.background import BackgroundScheduler
        import pytz
        scheduler=BackgroundScheduler(timezone=pytz.timezone('Africa/Nairobi'))
        def _run_daily_report():
            with app.app_context():
                try:
                    from models import Order, Expense, AppSetting
                    from utils_email import send_configured_email
                    from datetime import datetime, timedelta
                    enabled=AppSetting.query.filter_by(key='REPORT_ENABLED',value='1').first()
                    recipient=AppSetting.query.filter_by(key='REPORT_RECIPIENT').first()
                    if not enabled or not recipient or not recipient.value: return
                    tz=pytz.timezone('Africa/Nairobi')
                    local_now=datetime.now(tz); local_start=local_now.replace(hour=0,minute=0,second=0,microsecond=0); local_end=local_start+timedelta(days=1)
                    start=local_start.astimezone(pytz.utc).replace(tzinfo=None); end=local_end.astimezone(pytz.utc).replace(tzinfo=None)
                    orders=Order.query.filter(Order.status=='closed',Order.ts>=start,Order.ts<end).all()
                    revenue=sum(o.total_cents for o in orders)
                    expenses=sum(e.amount_cents for e in Expense.query.filter(Expense.ts>=start,Expense.ts<end).all())
                    now=local_now
                    cash=sum(o.total_cents for o in orders if o.payment_method=='cash')
                    mpesa=sum(o.total_cents for o in orders if o.payment_method=='mpesa')
                    from io import BytesIO
                    import pandas as pd
                    item_rows=[]; top={}
                    for order in orders:
                        for line in order.items:
                            item_rows.append({'Receipt':order.receipt_no or order.id,'Time':order.ts.strftime('%Y-%m-%d %H:%M'),
                                'Cashier':order.cashier_name or '', 'Item':line.product.name,'Quantity':line.qty,
                                'Unit Price KSh':line.unit_price_cents/100,'Line Total KSh':line.line_total_cents/100})
                            top[line.product.name]=top.get(line.product.name,0)+line.qty
                    best_sellers='\n'.join(f'- {name}: {qty:g}' for name,qty in sorted(top.items(),key=lambda x:x[1],reverse=True)[:5]) or 'No items sold.'
                    body=(f"CK's Coffee Shop Daily Summary ({now:%Y-%m-%d})\n\nRevenue: KSh {revenue/100:,.2f}\nCash: KSh {cash/100:,.2f}\nM-Pesa: KSh {mpesa/100:,.2f}\nExpenses: KSh {expenses/100:,.2f}\nNet after recorded expenses: KSh {(revenue-expenses)/100:,.2f}\nClosed orders: {len(orders)}\n\nTop sellers:\n{best_sellers}")
                    attachment=[]
                    if item_rows:
                        buffer=BytesIO()
                        with pd.ExcelWriter(buffer,engine='openpyxl') as writer: pd.DataFrame(item_rows).to_excel(writer,index=False,sheet_name='Daily Sales')
                        buffer.seek(0); attachment=[(f"daily_sales_{now:%Y%m%d}.xlsx",buffer.read(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')]
                    send_configured_email(recipient.value,'CK Coffee Shop Daily Summary',body,attachment)
                except Exception: app.logger.exception('Daily summary email failed')
        def _run_backup():
            with app.app_context():
                try:
                    from backup import make_local_backup, upload_to_google_drive_if_enabled
                    path=make_local_backup()
                    upload_to_google_drive_if_enabled(app.config,path)
                    app.logger.info('Daily backup completed: %s',path)
                except Exception: app.logger.exception('Scheduled backup failed')
        def _schedule_from_settings():
            from models import AppSetting
            for job_id in ('daily_report','daily_backup'):
                try: scheduler.remove_job(job_id)
                except Exception: pass
            report=AppSetting.query.filter_by(key='REPORT_ENABLED',value='1').first()
            backup_enabled=AppSetting.query.filter_by(key='BACKUP_ENABLED',value='1').first()
            report_time=AppSetting.query.filter_by(key='REPORT_TIME').first()
            backup_time=AppSetting.query.filter_by(key='BACKUP_TIME').first()
            def parsed(value,default):
                try:return datetime.strptime(value,'%H:%M').time()
                except Exception:return datetime.strptime(default,'%H:%M').time()
            if report: scheduler.add_job(_run_daily_report,'cron',hour=parsed(report_time.value if report_time else '', '18:00').hour,minute=parsed(report_time.value if report_time else '', '18:00').minute,id='daily_report',replace_existing=True)
            if backup_enabled: scheduler.add_job(_run_backup,'cron',hour=parsed(backup_time.value if backup_time else '', '02:00').hour,minute=parsed(backup_time.value if backup_time else '', '02:00').minute,id='daily_backup',replace_existing=True)
        with app.app_context(): _schedule_from_settings()
        scheduler.start()
        app.extensions['cafe_scheduler']=scheduler
        app.extensions['refresh_cafe_jobs']=_schedule_from_settings

    # ---------------------------
    # Global error handlers
    # ---------------------------
    @app.errorhandler(404)
    def not_found_error(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(e):
        # rollback any bad DB session
        db.session.rollback()
        flash("❌ An unexpected error occurred. Please try again.", "danger")
        return render_template("errors/500.html"), 500
    
    # -----------------------------
    # Unauthorized / Forbidden
    # -----------------------------
    @app.errorhandler(401)
    def unauthorized_error(error):
        flash("🔑 Please  log in to continue.", "warning")
        return redirect(url_for("auth.login"))

    @app.errorhandler(403)
    def forbidden_error(error):
        flash("🚫 You  don’t have permission to access this page.", "danger")
        return redirect(url_for("dashboard.index"))

    # -----------------------------
    # Database Errors
    # ----------------------------
    @app.errorhandler(SQLAlchemyError)
    def handle_sqlalchemy_error(error):
        db.session.rollback()
        flash("❌ Database error occurred. Please try again.", "danger")
        return redirect(url_for("dashboard.index"))

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(error):
        db.session.rollback()
        flash("⚠️ Data conflict – maybe a duplicate entry.", "warning")
        return redirect(url_for("dashboard.index"))
    
    # ----------------------------------
    # Bad Requests / Invalid Forms
    # -----------------------------------
    @app.errorhandler(400)
    def bad_request_error(error):
        flash("⚠️ Invalid request. Please check your input and try again.", "warning")
        return redirect(url_for("dashboard.index"))
    
    # -----------------------------------------
    # Method Not Allowed
    # ------------------------------------------
    @app.errorhandler(405)
    def method_not_allowed_error(error):
        flash("⚠️ That action is not allowed.", "warning")
        return redirect(url_for("dashboard.index"))

    # ----------------------------------------------------
    # CSRF Errors (Flask-WTF forms)
    # -------------------------------------------------
    
    @app.errorhandler(CSRFError)
    def handle_csrf_error(e):
        flash("⏳ Your session expired. Please try again.", "warning")
        return redirect(url_for("dashboard.index"))

    return app
    

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))
