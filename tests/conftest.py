import pytest
from app import create_app
from extensions import db
from werkzeug.security import generate_password_hash
from models import User

class TestConfig:
    TESTING=True
    SECRET_KEY="test-secret"
    SQLALCHEMY_DATABASE_URI="sqlite://"
    SQLALCHEMY_TRACK_MODIFICATIONS=False
    WTF_CSRF_ENABLED=False
    ENABLE_DRIVE_BACKUP=False

@pytest.fixture
def app():
    app=create_app(TestConfig)
    with app.app_context():
        db.create_all()
        db.session.add(User(username="admin",password_hash=generate_password_hash("test"),role="admin",active=True))
        db.session.add(User(username="cashier",password_hash=generate_password_hash("test"),role="clerk",active=True))
        db.session.commit()
        yield app
        db.session.remove(); db.drop_all()

@pytest.fixture
def client(app): return app.test_client()
