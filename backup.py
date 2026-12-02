"""SQLite-safe local backup bundles and optional Google Drive upload."""
import os, sqlite3, tempfile, zipfile
from datetime import datetime
from pathlib import Path
from flask import current_app
from models import AppSetting


def _setting(key, default=''):
    row=AppSetting.query.filter_by(key=key).first()
    return row.value if row else default


def make_local_backup():
    """Create a restore bundle with a consistent DB snapshot and session-secret file."""
    uri=current_app.config['SQLALCHEMY_DATABASE_URI']
    if not uri.startswith('sqlite:///'):
        raise RuntimeError('Local backup supports SQLite only.')
    source_path=uri.replace('sqlite:///','',1)
    if source_path==':memory:': raise RuntimeError('Cannot back up in-memory database.')
    source=Path(source_path)
    if not source.exists(): raise RuntimeError(f'Database file not found: {source}')
    out_dir=Path(current_app.instance_path,'backups'); out_dir.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%d_%H%M%S')
    bundle=out_dir/f'pos_backup_{stamp}.zip'
    secret_path=Path(current_app.instance_path,'secret_key.txt')
    with tempfile.NamedTemporaryFile(prefix='pos_snapshot_',suffix='.sqlite3',dir=str(out_dir),delete=False) as tmp:
        snapshot=Path(tmp.name)
    try:
        with sqlite3.connect(str(source)) as src, sqlite3.connect(str(snapshot)) as dst:
            src.backup(dst)
        with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(snapshot,'pos.db')
            if secret_path.exists(): zf.write(secret_path,'secret_key.txt')
            zf.writestr('RESTORE.txt','Stop CK POS before restoring. Extract pos.db and secret_key.txt into the POS instance folder (usually instance), replacing the current files only after making a separate backup. Restart the app after restore.\n')
    finally:
        try: snapshot.unlink()
        except OSError: pass
    return str(bundle)


def upload_to_google_drive_if_enabled(config, file_path):
    enabled=_setting('DRIVE_BACKUP_ENABLED','0')=='1'
    if not enabled: return None
    token_file=Path(current_app.instance_path,'drive_token.json')
    if not token_file.exists(): raise RuntimeError('Google Drive is enabled but not authorized. Use Café Admin → Authorize Drive.')
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        credentials=Credentials.from_authorized_user_file(str(token_file),['https://www.googleapis.com/auth/drive.file'])
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request()); token_file.write_text(credentials.to_json(),encoding='utf-8')
        drive=build('drive','v3',credentials=credentials,cache_discovery=False)
        media=MediaFileUpload(file_path,mimetype='application/zip',resumable=True)
        result=drive.files().create(body={'name':os.path.basename(file_path)},media_body=media,fields='id,name').execute()
        return result.get('id')
    except Exception as exc:
        raise RuntimeError(f'Google Drive backup upload failed: {exc}')
