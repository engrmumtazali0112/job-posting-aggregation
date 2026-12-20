"""Mark one account as verified, or send it a fresh verification link. Safe to run twice.

    python -m app.verify_user someone@example.com            -> sets is_verified = true (no email needed)
    python -m app.verify_user someone@example.com --resend   -> creates a new link and emails it (also prints the link)

It changes the database that DATABASE_URL points to. On your own PC that is your local SQLite file unless you set
$env:DATABASE_URL to the Railway Postgres PUBLIC url first. On Railway, run it in the BACKEND service
(railway ssh --service job-posting-aggregation); the frontend service has no Python.
"""
import sys

from sqlalchemy import select

from .database import SessionLocal, engine
from .models import User


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        print("Usage: python -m app.verify_user <email> [--resend]")
        return 2
    email = args[0].strip().lower()
    print("Database:", engine.url.render_as_string(hide_password=True))
    if engine.url.get_backend_name() == "sqlite":
        print("  NOTE: this is a LOCAL SQLite file, not Railway Postgres. Changes here do not affect the live site.")
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if not user:
            print("No account with email", email)
            return 1
        if "--resend" in sys.argv:
            from .routes_auth import send_verification_email, start_verification
            token = start_verification(user)
            db.commit()
            link, sent = send_verification_email(user, token)
            print({True: "Email sent.", False: "No email provider configured, nothing sent.", None: "Sending FAILED (see the line above)."}[sent])
            print("Verification link (valid 48 hours):", link)
            return 0 if sent else 1
        user.is_verified = True
        user.verification_token = None
        user.verification_sent_at = None
        db.commit()
        print("Verified:", email, "- this account can log in now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
