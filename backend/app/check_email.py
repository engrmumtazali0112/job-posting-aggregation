"""Shows what the backend actually loaded, then (optionally) sends a test email through Resend.

    python -m app.check_email                    -> only prints the settings (API key hidden)
    python -m app.check_email you@gmail.com      -> prints the settings AND sends a test email to that address

On Railway run it in the BACKEND service (railway ssh --service job-posting-aggregation), where RESEND_API_KEY is set.
"""
import sys

from .config import BACKEND_DIR, settings
from . import emailer


def main() -> int:
    env = BACKEND_DIR / ".env"
    s = emailer.smtp_summary()
    print("backend folder :", BACKEND_DIR)
    print(".env file      :", env, "(found)" if env.exists() else "(not found - fine on Railway, which uses Variables)")
    print("environment    :", settings.environment)
    print("resend package :", s["resend_package"])
    print("RESEND_API_KEY :", s["resend_api_key"])
    print("EMAIL_FROM     :", s["email_from"])
    if emailer.uses_test_sender():
        print("  NOTE: onboarding@resend.dev only delivers to the address of your own Resend account.")
    print("SITE_URL       :", settings.site_url)
    print("  verify link  :", f"{settings.site_url}/verify-email?token=<token>")
    print("  reset link   :", f"{settings.site_url}/reset-password?token=<token>")
    if not emailer.is_email_configured():
        print("\nEmail is NOT configured. ", emailer.describe())
        return 1
    if len(sys.argv) < 2:
        print("\nSettings look complete. Add an address to send a test:  python -m app.check_email you@gmail.com")
        return 0
    to = sys.argv[1]
    try:
        emailer.send_email(to, "JobBoard test email", "If you can read this, Resend works for JobBoard.",
                           "<p>If you can read this, <b>Resend works</b> for JobBoard.</p>")
    except emailer.EmailError as exc:
        print("\nFAILED:", exc)
        return 1
    print("\nOK. Resend accepted the test email to", to, "(check the Spam folder too).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
