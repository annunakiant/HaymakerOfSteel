from app import app
from models import db, User
from werkzeug.security import generate_password_hash

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(username='admin', pin_hash=generate_password_hash('1234'), role='admin')
        db.session.add(admin)
        db.session.commit()
        print('Created admin user: admin / 1234')
