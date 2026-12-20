"""Outgoing email for JobBoard: verification links, password resets, job alerts.

Production (Railway) sends through Resend's HTTPS API with the official `resend` package, because Railway blocks
outbound SMTP on the Free, Trial and Hobby plans:
  RESEND_API_KEY   re_...  (https://resend.com/api-keys)
  EMAIL_FROM       e.g.  JobBoard <noreply@yourdomain.com>   default: JobBoard <onboarding@resend.dev>
                   onboarding@resend.dev can ONLY deliver to the email address of your own Resend account.
                   To email anyone else, verify a domain in Resend and use an address on it.

SMTP is kept only as a fallback for local development (used when RESEND_API_KEY is empty):
  SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL, SMTP_FROM_NAME

If neither is configured the message is only printed to the server log and send_email() returns False.
If sending fails the real error (e.g. Resend's "domain is not verified") is logged and raised as EmailError,
so the routes can show it instead of pretending the email is on its way.

Quick test from the backend folder:   python -m app.check_email you@example.com
"""
import html as _html
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr

from .config import settings

try:
    import resend
except ImportError:                       # package missing: Resend is reported as not configured
    resend = None

TIMEOUT = 15                  # seconds for SMTP; the resend package uses its own 30 s timeout


class EmailError(RuntimeError):
    """Sending failed. str(exc) is a short explanation (never contains a password or API key)."""


# ---------- which provider ----------
def _resend_ready() -> bool:
    return bool(settings.resend_api_key) and resend is not None


def _smtp_ready() -> bool:
    return bool(settings.smtp_host and settings.smtp_user and settings.smtp_password)


def provider() -> str:
    """The provider that will actually be used: 'resend', 'smtp' or 'none'. EMAIL_PROVIDER can force one."""
    p = (settings.email_provider or "auto").strip().lower()
    if p == "resend":
        return "resend" if _resend_ready() else "none"
    if p == "smtp":
        return "smtp" if _smtp_ready() else "none"
    if _resend_ready():
        return "resend"
    return "smtp" if _smtp_ready() else "none"


def is_email_configured() -> bool:
    return provider() != "none"


email_configured = smtp_configured = is_email_configured      # older names


def _resend_from() -> str:
    return settings.email_from or "JobBoard <onboarding@resend.dev>"


def _smtp_from() -> str:
    return formataddr((settings.smtp_from_name, settings.smtp_from_email or settings.smtp_user))


def smtp_summary() -> dict:
    """What the running process actually loaded. Secrets are never shown, only whether they are set."""
    pw = settings.smtp_password.replace(" ", "")
    return {"provider": provider(), "configured": is_email_configured(),
            "resend_api_key": ("set" if settings.resend_api_key else "NOT SET")
                              + ("" if resend is not None else " (the resend package is NOT installed)"),
            "email_from": _resend_from(),
            "host": settings.smtp_host or "(empty)", "port": settings.smtp_port,
            "user": settings.smtp_user or "(empty)", "password": f"set ({len(pw)} characters)" if pw else "NOT SET",
            "from": _resend_from() if provider() == "resend" else _smtp_from()}


def describe() -> str:
    """One line for the startup log."""
    p = provider()
    if p == "resend":
        note = " (onboarding@resend.dev only delivers to your own Resend account address)" if "resend.dev" in _resend_from() else ""
        return f"Resend API on, sending as {_resend_from()}{note}"
    if p == "smtp":
        return f"SMTP on, sending as {settings.smtp_user} via {settings.smtp_host}:{settings.smtp_port}"
    if settings.resend_api_key and resend is None:
        return "NOT configured: RESEND_API_KEY is set but the resend package is not installed (add it to requirements.txt)"
    return "NOT configured (set RESEND_API_KEY), emails are only printed to this log"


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


# ---------- senders ----------
def _send_resend(to: str, subject: str, body: str, html: str | None) -> None:
    resend.api_key = settings.resend_api_key
    params = {"from": _resend_from(), "to": [to], "subject": subject, "text": body}
    if html:
        params["html"] = html
    try:
        resend.Emails.send(params)
    except resend.exceptions.ResendError as exc:              # invalid key, unverified domain, testing-only sender ...
        raise EmailError(f"Resend refused the message ({exc.code} {exc.error_type}): {exc.message}") from exc
    except Exception as exc:                                   # network problems surface as plain exceptions
        raise EmailError(f"could not reach Resend: {exc}") from exc


def _send_smtp(to: str, subject: str, body: str, html: str | None) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = _smtp_from()
    msg["To"] = to
    msg.set_content(body)
    if html:
        msg.add_alternative(html, subtype="html")
    password = settings.smtp_password.replace(" ", "")           # Google shows app passwords in groups of 4 with spaces
    ctx = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:                            # implicit TLS
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT, context=ctx) as s:
                s.login(settings.smtp_user, password)
                s.send_message(msg)
        else:                                                    # 587: upgrade the connection with STARTTLS
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT) as s:
                s.ehlo()
                s.starttls(context=ctx)
                s.ehlo()
                s.login(settings.smtp_user, password)
                s.send_message(msg)
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailError(f"{settings.smtp_host} refused the login ({exc.smtp_code}). For Gmail use a 16-character App Password.") from exc
    except OSError as exc:                                        # timeouts, 'Network is unreachable', refused connections
        raise EmailError(f"could not connect to {settings.smtp_host}:{settings.smtp_port} ({exc!r}). "
                         "Railway blocks SMTP on Free/Trial/Hobby plans: set RESEND_API_KEY instead.") from exc
    except smtplib.SMTPException as exc:
        raise EmailError(f"SMTP error from {settings.smtp_host}: {exc!r}") from exc


def send_email(to: str, subject: str, body: str, html: str | None = None) -> bool:
    """True = the provider accepted the message. False = nothing is configured (nothing was sent, body logged).
    Raises EmailError on a real failure."""
    p = provider()
    if p == "none":
        print(f"[email:not sent - {describe()}] to={to}\n  subject: {subject}\n"
              + "\n".join("  " + ln for ln in body.splitlines()) + "\n")
        return False
    try:
        (_send_resend if p == "resend" else _send_smtp)(to, subject, body, html)
    except EmailError as exc:
        print(f"[email] FAILED via {p} to {to}: {exc}")
        raise
    print(f"[email] sent via {p} to {to}: {subject}")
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
    target = sys.argv[1] if len(sys.argv) > 1 else settings.smtp_user
    if not is_email_configured():
        sys.exit("Email is not configured: " + describe())
    send_email(target, "JobBoard test email", "If you can read this, your email settings work.")
    print("Done. Check the inbox (and the spam folder) of", target)
