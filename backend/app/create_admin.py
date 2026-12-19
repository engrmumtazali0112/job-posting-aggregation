"""Create the first admin, or reset an existing account to admin with a new password (safe to run twice).

Usage:  python -m app.create_admin admin@example.com 'a-strong-password'
"""
import sys
from sqlalchemy import select
from .database import SessionLocal, Base, engine
from .models import User
from .security import hash_password

if len(sys.argv) != 3:
    sys.exit("Usage: python -m app.create_admin <email> '<password>'")

Base.metadata.create_all(bind=engine)
email, password = sys.argv[1].strip().lower(), sys.argv[2]
with SessionLocal() as db:
    user = db.scalar(select(User).where(User.email == email))
    if user:
        user.password_hash = hash_password(password)
        user.role = "admin"
        user.is_verified = True
        action = "Admin updated (password reset, role=admin):"
    else:
        db.add(User(email=email, password_hash=hash_password(password), role="admin", is_verified=True))
        action = "Admin created:"
    db.commit()
print(action, email)
