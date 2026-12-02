# routes/backup_routes.py

from flask import Blueprint, redirect, url_for, flash
from flask_login import login_required
import os
from backup import make_local_backup
from utils import admin_required

bp = Blueprint("backup", __name__, url_prefix="/backup")

@bp.route("/manual")
@login_required
@admin_required
def manual():
    path = make_local_backup()
    from backup import upload_to_google_drive_if_enabled
    try:
        drive_id=upload_to_google_drive_if_enabled({},path)
        flash(f"Backup created: {os.path.basename(path)}"+(" and uploaded to Drive." if drive_id else ""), "success")
    except Exception as exc:
        flash(f"Local backup created, but Drive upload failed: {exc}","warning")
    return redirect(url_for("dashboard.index"))
