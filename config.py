import os, sys, secrets
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from datetime import timedelta

def _app_base_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.dirname(__file__))

_BASE = _app_base_dir()
_INSTANCE_DIR = os.path.join(_BASE, "instance")
os.makedirs(_INSTANCE_DIR, exist_ok=True)

_DB_PATH = os.getenv("DATABASE_PATH", os.path.join(_INSTANCE_DIR, "pos.db"))
os.makedirs(os.path.dirname(os.path.abspath(_DB_PATH)), exist_ok=True)

def _secret_key():
    configured=os.getenv('SECRET_KEY')
    path=os.path.join(_INSTANCE_DIR,'secret_key.txt')
    if configured:
        # Persist the active environment key in the instance bundle so encrypted
        # settings can be restored from backups; env key takes precedence.
        with open(path,'w',encoding='utf-8') as f: f.write(configured)
        return configured
    try:
        with open(path,'r',encoding='utf-8') as f: return f.read().strip()
    except FileNotFoundError:
        value=secrets.token_urlsafe(48)
        with open(path,'w',encoding='utf-8') as f: f.write(value)
        return value

class Config:
    INSTANCE_PATH = _INSTANCE_DIR
    SECRET_KEY = _secret_key()
    SQLALCHEMY_DATABASE_URI = "sqlite:///" + _DB_PATH
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    REMEMBER_COOKIE_DURATION = timedelta(days=30)
    TIMEZONE = os.getenv("TIMEZONE", "Africa/Nairobi")
    
    SMTP_SERVER = "smtp.gmail.com"
    SMTP_PORT = 587
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASS = os.getenv("SMTP_PASS", "")
    # SMTP_RECEPIENT = "ngondoarthur@gmail.com"
    SMTP_RECIPIENT = os.getenv("SMTP_RECIPIENT", "")
    SMTP_RECEPIENT = os.getenv("SMTP_RECEPIENT", SMTP_RECIPIENT)  # legacy typo compatibility
