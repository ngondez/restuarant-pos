from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from datetime import datetime, date, timedelta
import pytz
from pathlib import Path
import json, base64, hashlib
from cryptography.fernet import Fernet
from extensions import db
from models import (AppSetting, Supplier, PurchaseOrder, PurchaseLine, Ingredient,
                    IngredientStock, IngredientBatch, IngredientLedger, CashShift,
                    Order, DiscountRule, CafeCustomer, User, Expense, adjust_ingredient_stock)
from utils import admin_required, money_to_cents

bp = Blueprint('cafe_admin', __name__, url_prefix='/cafe-admin')

def setting(key, default=''):
    row = AppSetting.query.filter_by(key=key).first()
    return row.value if row else default

def set_setting(key, value):
    row = AppSetting.query.filter_by(key=key).first()
    if row is None:
        row = AppSetting(key=key, value=str(value)); db.session.add(row)
    else:
        row.value = str(value)

def _fernet():
    digest=hashlib.sha256(str(current_app.config.get('SECRET_KEY','')).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))

def set_secret(key,value):
    encrypted='enc:'+_fernet().encrypt(value.encode()).decode()
    set_setting(key,encrypted)

def local_time(value):
    if value is None: return None
    if value.tzinfo is None: value=pytz.utc.localize(value)
    return value.astimezone(pytz.timezone('Africa/Nairobi'))

def settings_dict():
    keys = ['SMTP_USER','REPORT_RECIPIENT','REPORT_ENABLED','REPORT_TIME',
             'BACKUP_ENABLED','BACKUP_TIME','DRIVE_BACKUP_ENABLED','MPESA_ENABLED',
             'MPESA_SHORTCODE','MPESA_CALLBACK_URL','LOYALTY_ENABLED','LOYALTY_KSH_PER_POINT','LOYALTY_REWARD_POINTS','LOYALTY_REWARD_VALUE_KSH']
    return {k: setting(k) for k in keys}

@bp.route('/', methods=['GET'])
@login_required
@admin_required
def index():
    ingredients = Ingredient.query.filter_by(active=True).order_by(Ingredient.name).all()
    suppliers = Supplier.query.order_by(Supplier.name).all()
    purchases = PurchaseOrder.query.order_by(PurchaseOrder.created_at.desc()).limit(40).all()
    rules = DiscountRule.query.order_by(DiscountRule.id.desc()).all()
    customers = CafeCustomer.query.order_by(CafeCustomer.name).limit(100).all()
    shifts = CashShift.query.order_by(CashShift.opened_at.desc()).limit(50).all()
    for shift_row in shifts:
        if shift_row.is_open:
            shift_row.expected_cash_cents=shift_row.opening_cash_cents+sum(o.total_cents for o in Order.query.filter_by(cash_shift_id=shift_row.id,status='closed',payment_method='cash').all())-sum(e.amount_cents for e in Expense.query.filter_by(cash_shift_id=shift_row.id,payment_method='cash').all())
    soon = date.today() + timedelta(days=30)
    batches = IngredientBatch.query.filter(IngredientBatch.quantity_remaining > 0,
        IngredientBatch.expiry_date != None, IngredientBatch.expiry_date <= soon).order_by(IngredientBatch.expiry_date).all()
    tz=pytz.timezone('Africa/Nairobi')
    local_now=datetime.now(tz); local_start=(local_now.date()-timedelta(days=6))
    start_local=tz.localize(datetime.combine(local_start,datetime.min.time()))
    start=start_local.astimezone(pytz.utc).replace(tzinfo=None)
    end=datetime.now(pytz.utc).replace(tzinfo=None)
    best=db.session.query(Order).filter(Order.status=='closed',Order.ts>=start,Order.ts<=end).all()
    sales_map={day.isoformat():[0,0] for day in (local_start+timedelta(days=i) for i in range(7))}
    popular={}; hourly={h:0 for h in range(24)}
    for order in best:
        local_dt=local_time(order.ts); day_key=local_dt.date().isoformat()
        if day_key in sales_map: sales_map[day_key][0]+=order.total_cents; sales_map[day_key][1]+=1
        hourly[local_dt.hour]+=1
        for line in order.items: popular[line.product.name]=popular.get(line.product.name,0)+line.qty
    sales=[(day,values[0],values[1]) for day,values in sorted(sales_map.items())]
    top_items=sorted(popular.items(),key=lambda x:x[1],reverse=True)[:10]
    busiest_hours=sorted(hourly.items(),key=lambda x:x[1],reverse=True)[:5]
    return render_template('cafe_admin.html', ingredients=ingredients, suppliers=suppliers, purchases=purchases,
        rules=rules, customers=customers, shifts=shifts, batches=batches, sales=sales, top_items=top_items,
        settings=settings_dict(), settings_get=setting, busiest_hours=busiest_hours, today=date.today(), local_time=local_time, drive_authorized=Path(current_app.instance_path,'drive_token.json').exists())

@bp.route('/settings', methods=['POST'])
@login_required
@admin_required
def save_settings():
    section=request.form.get('settings_section')
    groups={
        'email':['SMTP_USER','SMTP_PASS','REPORT_RECIPIENT','REPORT_ENABLED','REPORT_TIME'],
        'backup':['BACKUP_ENABLED','BACKUP_TIME','DRIVE_BACKUP_ENABLED'],
        'mpesa':['MPESA_ENABLED','MPESA_SHORTCODE','MPESA_PASSKEY','MPESA_CONSUMER_KEY','MPESA_CONSUMER_SECRET','MPESA_CALLBACK_URL'],
        'loyalty':['LOYALTY_ENABLED','LOYALTY_KSH_PER_POINT','LOYALTY_REWARD_POINTS','LOYALTY_REWARD_VALUE_KSH']
    }
    if section not in groups: flash('Settings section is invalid.','danger'); return redirect(url_for('cafe_admin.index'))
    for key in groups[section]:
        if key.endswith('_ENABLED'):
            value='1' if request.form.get(key) else '0'
        else:
            value=request.form.get(key,'').strip()
        if key in {'REPORT_TIME','BACKUP_TIME'} and value:
            try: datetime.strptime(value,'%H:%M')
            except ValueError: flash(f'{key} should be HH:MM.','warning'); return redirect(url_for('cafe_admin.index'))
        if key in {'LOYALTY_KSH_PER_POINT','LOYALTY_REWARD_POINTS'} and value:
            try:
                if int(value)<=0: raise ValueError
            except ValueError: flash(f'{key} must be a positive integer.','warning'); return redirect(url_for('cafe_admin.index'))
        if key=='LOYALTY_REWARD_VALUE_KSH' and value:
            try:
                if float(value)<0: raise ValueError
            except ValueError: flash('Reward value must be zero or more KSh.','warning'); return redirect(url_for('cafe_admin.index'))
        if key in {'SMTP_PASS','MPESA_PASSKEY','MPESA_CONSUMER_KEY','MPESA_CONSUMER_SECRET'}:
            if not value: continue # blank secret fields preserve existing
            set_secret(key,value)
        else: set_setting(key,value)
    db.session.commit()
    refresh=current_app.extensions.get('refresh_cafe_jobs')
    if refresh:
        try: refresh()
        except Exception: current_app.logger.exception('Scheduler refresh failed')
    flash('Café settings saved.','success')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/google-client', methods=['POST'])
@login_required
@admin_required
def upload_google_client():
    upload=request.files.get('client_json')
    if not upload or not upload.filename: flash('Choose Google OAuth client JSON file.','warning'); return redirect(url_for('cafe_admin.index'))
    try:
        data=json.loads(upload.read().decode('utf-8'))
        if not data.get('installed'): raise ValueError('Choose a Google OAuth Desktop client JSON file (not Web client).')
        path=Path(current_app.instance_path,'google_oauth_client.json'); path.write_text(json.dumps(data),encoding='utf-8')
        flash('Google OAuth client file saved. Next, use Authorize Drive.','success')
    except Exception as exc: flash(f'Invalid Google OAuth file: {exc}','danger')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/authorize-drive')
@login_required
@admin_required
def authorize_drive():
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        client_path=Path(current_app.instance_path,'google_oauth_client.json')
        if not client_path.exists(): raise RuntimeError('Upload the OAuth client JSON first.')
        flow=InstalledAppFlow.from_client_secrets_file(str(client_path), ['https://www.googleapis.com/auth/drive.file'])
        credentials=flow.run_local_server(port=0, open_browser=True, authorization_prompt_message='Authorize Google Drive for café backups')
        Path(current_app.instance_path,'drive_token.json').write_text(credentials.to_json(),encoding='utf-8')
        flash('Google Drive authorization completed.','success')
    except Exception as exc:
        flash(f'Drive authorization did not complete: {exc}','danger')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/supplier', methods=['POST'])
@login_required
@admin_required
def add_supplier():
    name=request.form.get('name','').strip()
    if not name: flash('Supplier name is required.','warning'); return redirect(url_for('cafe_admin.index'))
    if Supplier.query.filter_by(name=name).first(): flash('Supplier already exists.','warning'); return redirect(url_for('cafe_admin.index'))
    db.session.add(Supplier(name=name,contact_person=request.form.get('contact_person',''),phone=request.form.get('phone',''),email=request.form.get('email',''),notes=request.form.get('notes','')))
    db.session.commit(); flash('Supplier added.','success'); return redirect(url_for('cafe_admin.index'))

@bp.route('/purchase', methods=['POST'])
@login_required
@admin_required
def receive_purchase():
    try:
        supplier=Supplier.query.get_or_404(int(request.form.get('supplier_id')))
        ingredient_ids=request.form.getlist('ingredient_id[]'); quantities=request.form.getlist('quantity[]')
        costs=request.form.getlist('unit_cost[]'); expiries=request.form.getlist('expiry_date[]')
        if not ingredient_ids or not (len(ingredient_ids)==len(quantities)==len(costs)==len(expiries)): raise ValueError('Purchase lines are invalid.')
        reference=request.form.get('reference','').strip() or None
        if reference and PurchaseOrder.query.filter_by(reference=reference).first(): raise ValueError('Purchase reference already exists.')
        action=request.form.get('action','receive')
        if action not in {'draft','receive'}: raise ValueError('Choose a valid purchase action.')
        purchase=PurchaseOrder(supplier_id=supplier.id,reference=reference,status='draft' if action=='draft' else 'received',received_at=datetime.utcnow() if action=='receive' else None,notes=request.form.get('notes',''))
        db.session.add(purchase); db.session.flush(); line_count=0
        for raw_id,raw_qty,raw_cost,raw_expiry in zip(ingredient_ids,quantities,costs,expiries):
            if not raw_id: continue
            ingredient=Ingredient.query.get_or_404(int(raw_id)); qty=float(raw_qty); unit_cost=money_to_cents(raw_cost)
            if qty<=0 or unit_cost<0: raise ValueError(f'Invalid quantity or cost for {ingredient.name}.')
            expiry=date.fromisoformat(raw_expiry) if raw_expiry else None
            line=PurchaseLine(purchase_id=purchase.id,ingredient_id=ingredient.id,quantity=qty,unit_cost_cents=unit_cost,expiry_date=expiry); db.session.add(line); db.session.flush()
            line_count+=1
            if action=='receive': _apply_received_line(line)
        if not line_count: raise ValueError('Add at least one purchase line.')
        db.session.commit(); flash(f'Purchase #{purchase.id} {"saved as draft" if action=="draft" else "received"}. {line_count} line(s).','success')
    except (ValueError,TypeError) as exc: db.session.rollback(); flash(str(exc),'danger')
    return redirect(url_for('cafe_admin.index'))

def _apply_received_line(line):
    ingredient=line.ingredient; qty=float(line.quantity); unit_cost=line.unit_cost_cents
    stock=IngredientStock.query.filter_by(ingredient_id=ingredient.id,location='kitchen').first()
    if not stock: stock=IngredientStock(ingredient_id=ingredient.id,location='kitchen',qty=0); db.session.add(stock); db.session.flush()
    stock.qty+=qty; ingredient.unit_cost_cents=unit_cost
    db.session.add(IngredientLedger(ingredient_id=ingredient.id,location='kitchen',delta_qty=qty,unit_cost_cents=unit_cost,reason='purchase',ref=f'PO:{line.purchase_id}'))
    if line.expiry_date: db.session.add(IngredientBatch(ingredient_id=ingredient.id,purchase_line_id=line.id,location='kitchen',quantity_received=qty,quantity_remaining=qty,expiry_date=line.expiry_date))

@bp.route('/purchase/<int:purchase_id>/receive',methods=['POST'])
@login_required
@admin_required
def receive_draft_purchase(purchase_id):
    purchase=PurchaseOrder.query.get_or_404(purchase_id)
    if purchase.status!='draft': flash('Only draft purchases can be received.','warning'); return redirect(url_for('cafe_admin.index'))
    if not purchase.lines: flash('This purchase order has no lines.','danger'); return redirect(url_for('cafe_admin.index'))
    try:
        for line in purchase.lines: _apply_received_line(line)
        purchase.status='received'; purchase.received_at=datetime.utcnow(); db.session.commit()
        flash(f'Purchase #{purchase.id} received and inventory updated.','success')
    except Exception as exc: db.session.rollback(); flash(f'Could not receive purchase: {exc}','danger')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/discount', methods=['POST'])
@login_required
@admin_required
def add_discount():
    try:
        name=request.form.get('name','').strip(); percent=float(request.form.get('percent',0))
        start=request.form.get('start_time','').strip() or None; end=request.form.get('end_time','').strip() or None
        if not name or not 0<percent<=100: raise ValueError('Name and discount percentage (0–100) required.')
        for t in (start,end):
            if t: datetime.strptime(t,'%H:%M')
        if bool(start)!=bool(end): raise ValueError('Set both start and end times, or leave both blank.')
        db.session.add(DiscountRule(name=name,percent=percent,start_time=start,end_time=end,active=True)); db.session.commit(); flash('Discount rule added.','success')
    except (ValueError,TypeError) as exc: db.session.rollback(); flash(str(exc),'danger')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/discount/<int:rule_id>/toggle', methods=['POST'])
@login_required
@admin_required
def toggle_discount(rule_id):
    rule=DiscountRule.query.get_or_404(rule_id); rule.active=not rule.active; db.session.commit(); flash('Discount status updated.','success'); return redirect(url_for('cafe_admin.index'))

@bp.route('/customer', methods=['POST'])
@login_required
@admin_required
def add_customer():
    name=request.form.get('name','').strip(); phone=request.form.get('phone','').strip() or None
    if not name: flash('Customer name required.','warning'); return redirect(url_for('cafe_admin.index'))
    if phone and CafeCustomer.query.filter_by(phone=phone).first(): flash('Phone already registered.','warning'); return redirect(url_for('cafe_admin.index'))
    db.session.add(CafeCustomer(name=name,phone=phone,email=request.form.get('email',''))); db.session.commit(); flash('Customer added.','success'); return redirect(url_for('cafe_admin.index'))

@bp.route('/till', methods=['GET','POST'])
@login_required
def till():
    shift=CashShift.query.filter_by(user_id=current_user.id,is_open=True).order_by(CashShift.opened_at.desc()).first()
    if request.method=='POST':
        action=request.form.get('action')
        try:
            if action=='open':
                if shift: raise ValueError('You already have an open shift.')
                opening=money_to_cents(request.form.get('opening_cash',0))
                if opening<0: raise ValueError('Opening float cannot be negative.')
                shift=CashShift(user_id=current_user.id,opening_cash_cents=opening,expected_cash_cents=opening,opening_notes=request.form.get('opening_notes',''))
                db.session.add(shift); db.session.commit(); flash('Till opened. Your opening float is recorded.','success')
            elif action=='close':
                if not shift: raise ValueError('No open shift found.')
                counted=money_to_cents(request.form.get('counted_cash',0))
                if counted<0: raise ValueError('Counted cash cannot be negative.')
                shift.expected_cash_cents=shift.opening_cash_cents+sum(o.total_cents for o in Order.query.filter_by(cash_shift_id=shift.id,status='closed',payment_method='cash').all())-sum(e.amount_cents for e in Expense.query.filter_by(cash_shift_id=shift.id,payment_method='cash').all())
                shift.counted_cash_cents=counted; shift.variance_cents=counted-shift.expected_cash_cents
                shift.closed_at=datetime.utcnow(); shift.is_open=False; shift.closing_notes=request.form.get('closing_notes','')
                db.session.commit(); flash(f'Shift closed. Cash variance: KSh {shift.variance_cents/100:,.2f}.','success')
        except (ValueError,TypeError) as exc: db.session.rollback(); flash(str(exc),'danger')
        return redirect(url_for('cafe_admin.till'))
    if shift:
        shift.expected_cash_cents=shift.opening_cash_cents+sum(o.total_cents for o in Order.query.filter_by(cash_shift_id=shift.id,status='closed',payment_method='cash').all())-sum(e.amount_cents for e in Expense.query.filter_by(cash_shift_id=shift.id,payment_method='cash').all())
    history=CashShift.query.filter_by(user_id=current_user.id).order_by(CashShift.opened_at.desc()).limit(20).all()
    return render_template('till.html',shift=shift,history=history,local_time=local_time)

@bp.route('/email-test',methods=['POST'])
@login_required
@admin_required
def email_test():
    recipient=setting('REPORT_RECIPIENT')
    try:
        from utils_email import send_configured_email
        if not recipient: raise RuntimeError('Set the report recipient email first.')
        send_configured_email(recipient,'CK Coffee Shop POS - Email Test','This is a test email from CK Coffee Shop POS. Gmail SMTP settings are working.')
        flash(f'Test email sent to {recipient}.','success')
    except Exception as exc: flash(f'Test email failed: {exc}','danger')
    return redirect(url_for('cafe_admin.index'))

@bp.route('/backup-now',methods=['POST'])
@login_required
@admin_required
def backup_now():
    try:
        from backup import make_local_backup, upload_to_google_drive_if_enabled
        path=make_local_backup()
    except Exception as exc:
        flash(f'Local backup failed: {exc}','danger'); return redirect(url_for('cafe_admin.index'))
    try:
        drive_id=upload_to_google_drive_if_enabled(current_app.config,path)
        flash('Backup saved locally: '+Path(path).name+((' and uploaded to Google Drive.' if drive_id else '')),'success')
    except Exception as exc:
        flash(f'Local backup saved ({Path(path).name}), but Drive upload failed: {exc}','warning')
    return redirect(url_for('cafe_admin.index'))
