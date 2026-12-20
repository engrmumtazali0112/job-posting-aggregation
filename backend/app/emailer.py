"""Outgoing email for JobBoard: verification links, password resets, job alerts.

Sent ONLY through Resend's HTTPS API with the official `resend` package. Railway blocks outbound SMTP
(ports 25/465/587) on the Free, Trial and Hobby plans, so there is no SMTP code here any more.

  RESEND_API_KEY   re_...  (https://resend.com/api-keys)
  EMAIL_FROM       default:  JobBoard <onboarding@resend.dev>

  IMPORTANT: with onboarding@resend.dev, Resend ONLY delivers to the email address of your own Resend account.
  Any other recipient gets a 403 "You can only send testing emails to your own email address".
  To email real users, verify a domain at https://resend.com/domains and set e.g.
  EMAIL_FROM=JobBoard <noreply@yourdomain.com>

If RESEND_API_KEY is empty the message is only printed to the server log and send_email() returns False.
If Resend refuses the message, the exact Resend error is logged and raised as EmailError, so the routes can
show it instead of pretending the email is on its way.

Quick test from the backend folder:   python -m app.check_email you@example.com
"""
import html as _html
import sys

from .config import settings

try:
    import resend
except ImportError:                       # package missing: reported clearly by describe() / check_email
    resend = None


class EmailError(RuntimeError):
    """Sending failed. str(exc) is a short explanation (never contains the API key)."""


def is_email_configured() -> bool:
    """True only when RESEND_API_KEY is set and the resend package is installed."""
    return bool(settings.resend_api_key) and resend is not None


email_configured = smtp_configured = is_email_configured      # older names


def provider() -> str:
    return "resend" if is_email_configured() else "none"


def email_from() -> str:
    return settings.email_from or "JobBoard <onboarding@resend.dev>"


def uses_test_sender() -> bool:
    return "resend.dev" in email_from()


def describe() -> str:
    """One line for the startup log."""
    if is_email_configured():
        note = " (TEST sender: only delivers to your own Resend account address)" if uses_test_sender() else ""
        return f"Resend API on, sending as {email_from()}{note}"
    if settings.resend_api_key and resend is None:
        return "NOT configured: RESEND_API_KEY is set but the resend package is not installed (check requirements.txt)"
    return "NOT configured: RESEND_API_KEY is empty, emails are only printed to this log"


def smtp_summary() -> dict:
    """What the running process actually loaded. The key itself is never shown."""
    k = settings.resend_api_key
    return {"provider": provider(), "configured": is_email_configured(),
            "resend_package": "installed" if resend is not None else "NOT INSTALLED",
            "resend_api_key": (f"set (starts with {k[:3]}, {len(k)} characters)" if k else "NOT SET"),
            "email_from": email_from(), "from": email_from()}


# ---------- templates ----------
def action_email_html(heading: str, intro: str, button_text: str, link: str, footer: str) -> str:
    """A simple, mail-client-safe HTML email with one button and the plain link underneath."""
    e = _html.escape
    return f"""<!doctype html>
<html><body style="margin:0;padding:0;background:#f4f6fb;font-family:Arial,Helvetica,sans-serif;color:#1f2937">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f4f6fb;padding:32px 12px">
    <tr><td align="center">
      <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:520px;background:#ffffff;border-radius:12px;padding:32px">
        <tr><td style="font-size:20px;font-weight:bold;color:#1d4ed8;padding-bottom:16px">JobBoard</td></tr>
        <tr><td style="font-size:18px;font-weight:bold;padding-bottom:12px">{e(heading)}</td></tr>
        <tr><td style="font-size:15px;line-height:1.6;padding-bottom:24px">{e(intro)}</td></tr>
        <tr><td align="center" style="padding-bottom:24px">
          <a href="{e(link, quote=True)}" style="display:inline-block;background:#1d4ed8;color:#ffffff;text-decoration:none;font-weight:bold;padding:12px 28px;border-radius:8px">{e(button_text)}</a>
        </td></tr>
        <tr><td style="font-size:13px;line-height:1.5;color:#6b7280;padding-bottom:8px">If the button does not work, copy this link into your browser:</td></tr>
        <tr><td style="font-size:13px;word-break:break-all;padding-bottom:24px"><a href="{e(link, quote=True)}" style="color:#1d4ed8">{e(link)}</a></td></tr>
        <tr><td style="font-size:12px;line-height:1.5;color:#9ca3af">{e(footer)}</td></tr>
      </table>
    </td></tr>
  </table>
</body></html>"""


# ---------- sending ----------
def send_email(to: str, subject: str, body: str, html: str | None = None) -> bool:
    """True = Resend accepted the message. False = RESEND_API_KEY is not set (nothing sent, body logged).
    Raises EmailError with Resend's own explanation on a real failure."""
    if not is_email_configured():
        print(f"[email:not sent - {describe()}] to={to}\n  subject: {subject}\n"
              + "\n".join("  " + ln for ln in body.splitlines()) + "\n")
        return False
    resend.api_key = settings.resend_api_key
    params = {"from": email_from(), "to": [to], "subject": subject, "text": body}
    if html:
        params["html"] = html
    try:
        result = resend.Emails.send(params)
    except resend.exceptions.ResendError as exc:              # invalid key, unverified domain, testing-only sender ...
        msg = f"Resend refused the message ({exc.code} {exc.error_type}): {exc.message}"
        if uses_test_sender() and str(exc.code) == "403":
            msg += " | EMAIL_FROM uses onboarding@resend.dev, which only delivers to your own Resend account address."
        print(f"[email] FAILED to {to}: {msg}")
        raise EmailError(msg) from exc
    except Exception as exc:                                   # network problems surface as plain exceptions
        print(f"[email] FAILED to {to}: could not reach Resend: {exc}")
        raise EmailError(f"could not reach Resend: {exc}") from exc
    print(f"[email] sent via Resend to {to}: {subject} (id {(result or {}).get('id', '?')})")
    return True


# ---------- the two account emails ----------
VERIFY_HOURS = 48
RESET_HOURS = 1


def send_verification_email(to_email: str, verify_link: str, name: str | None = None) -> bool:
    """Same return/raise rules as send_email."""
    name = name or "there"
    footer = f"The link works for {VERIFY_HOURS} hours. If you did not create this account you can ignore this email."
    text = (f"Hi {name},\n\nWelcome to JobBoard! Please confirm your email address by opening this link:\n\n"
            f"{verify_link}\n\n{footer}")
    html = action_email_html("Confirm your email", f"Hi {name}, welcome to JobBoard! Please confirm your email address to activate your account.",
                             "Verify my email", verify_link, footer)
    return send_email(to_email, "Verify your email for JobBoard", text, html)


def send_password_reset_email(to_email: str, reset_link: str, name: str | None = None) -> bool:
    """Same return/raise rules as send_email."""
    name = name or "there"
    footer = f"The link works for {RESET_HOURS} hour. If you did not ask for this you can ignore this email; your password stays the same."
    text = (f"Hi {name},\n\nWe received a request to reset your JobBoard password. Open this link to choose a new one:\n\n"
            f"{reset_link}\n\n{footer}")
    html = action_email_html("Reset your password", f"Hi {name}, we received a request to reset your JobBoard password.",
                             "Choose a new password", reset_link, footer)
    return send_email(to_email, "Reset your JobBoard password", text, html)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("Usage: python -m app.emailer you@example.com")
    target = sys.argv[1]
    if not is_email_configured():
        sys.exit("Email is not configured: " + describe())
    send_email(target, "JobBoard test email", "If you can read this, your email settings work.")
    print("Done. Check the inbox (and the spam folder) of", target)
