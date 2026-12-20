"""Outgoing email for JobBoard: verification links, password resets, job alerts.

Three ways to send, picked with EMAIL_PROVIDER (default "auto"):
  brevo   HTTPS API (https://api.brevo.com).  Set BREVO_API_KEY. Works on every Railway plan.
  resend  HTTPS API (https://api.resend.com). Set RESEND_API_KEY. Works on every Railway plan,
          but needs your own verified domain to email anyone other than yourself.
  smtp    Classic SMTP (Gmail, Zoho ...). Set SMTP_HOST, SMTP_USER, SMTP_PASSWORD.
          Railway blocks outbound SMTP on the Free, Trial and Hobby plans (Pro and above only),
          so on those plans use brevo or resend instead.
  auto    brevo if BREVO_API_KEY is set, else resend if RESEND_API_KEY is set, else smtp.

The From address is SMTP_FROM_EMAIL (or SMTP_USER) with the name SMTP_FROM_NAME, for every provider.
For Brevo that address must be a verified sender in your Brevo account.

If nothing is configured the message is only printed to the server log and send_email() returns False.
If sending fails the real error is logged and raised as EmailError, so callers can show it.

Quick test from the backend folder:   python -m app.check_email you@example.com
"""
import html as _html
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr

import httpx

from .config import settings

TIMEOUT = 15                  # seconds; a stuck mail server must not hang the request for long


class EmailError(RuntimeError):
    """Sending failed. str(exc) is a short, safe explanation (never contains a password or API key)."""


# ---------- which provider ----------
def _smtp_ready() -> bool:
    return bool(settings.smtp_host and settings.smtp_user and settings.smtp_password)


def provider() -> str:
    """The provider that will actually be used: 'brevo', 'resend', 'smtp' or 'none'."""
    p = (settings.email_provider or "auto").strip().lower()
    if p == "auto":
        if settings.brevo_api_key:
            return "brevo"
        if settings.resend_api_key:
            return "resend"
        return "smtp" if _smtp_ready() else "none"
    if p == "brevo":
        return "brevo" if settings.brevo_api_key else "none"
    if p == "resend":
        return "resend" if settings.resend_api_key else "none"
    if p == "smtp":
        return "smtp" if _smtp_ready() else "none"
    return "none"


def email_configured() -> bool:
    return provider() != "none"


smtp_configured = email_configured            # old name, still imported in a few places


def _sender() -> str:
    return settings.smtp_from_email or settings.smtp_user


def smtp_summary() -> dict:
    """What the running process actually loaded. Secrets are never shown, only whether they are set."""
    pw = settings.smtp_password.replace(" ", "")
    return {"provider": provider(), "configured": email_configured(),
            "host": settings.smtp_host or "(empty)", "port": settings.smtp_port,
            "user": settings.smtp_user or "(empty)", "password": f"set ({len(pw)} characters)" if pw else "NOT SET",
            "brevo_api_key": "set" if settings.brevo_api_key else "NOT SET",
            "resend_api_key": "set" if settings.resend_api_key else "NOT SET",
            "from": f"{settings.smtp_from_name} <{_sender() or '(empty)'}>"}


def describe() -> str:
    """One line for the startup log."""
    p = provider()
    if p == "brevo":
        return f"Brevo API on, sending as {_sender() or '(SMTP_FROM_EMAIL NOT SET)'}"
    if p == "resend":
        return f"Resend API on, sending as {_sender() or '(SMTP_FROM_EMAIL NOT SET)'}"
    if p == "smtp":
        return f"SMTP on, sending as {settings.smtp_user} via {settings.smtp_host}:{settings.smtp_port}"
    return "NOT configured, emails are only printed to this log"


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
def _send_brevo(to: str, subject: str, body: str, html: str | None) -> None:
    payload = {"sender": {"name": settings.smtp_from_name, "email": _sender()},
               "to": [{"email": to}], "subject": subject}
    if html:
        payload["htmlContent"] = html
    else:
        payload["textContent"] = body
    try:
        r = httpx.post("https://api.brevo.com/v3/smtp/email", json=payload, timeout=TIMEOUT,
                       headers={"api-key": settings.brevo_api_key, "accept": "application/json"})
    except httpx.HTTPError as exc:
        raise EmailError(f"could not reach Brevo: {exc.__class__.__name__}") from exc
    if r.status_code >= 300:
        raise EmailError(f"Brevo refused the message ({r.status_code}): {r.text[:300]}")


def _send_resend(to: str, subject: str, body: str, html: str | None) -> None:
    payload = {"from": formataddr((settings.smtp_from_name, _sender())), "to": [to], "subject": subject, "text": body}
    if html:
        payload["html"] = html
    try:
        r = httpx.post("https://api.resend.com/emails", json=payload, timeout=TIMEOUT,
                       headers={"Authorization": f"Bearer {settings.resend_api_key}"})
    except httpx.HTTPError as exc:
        raise EmailError(f"could not reach Resend: {exc.__class__.__name__}") from exc
    if r.status_code >= 300:
        raise EmailError(f"Resend refused the message ({r.status_code}): {r.text[:300]}")


def _send_smtp(to: str, subject: str, body: str, html: str | None) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((settings.smtp_from_name, _sender()))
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
                         "On Railway Free/Trial/Hobby plans SMTP is blocked: set BREVO_API_KEY or RESEND_API_KEY instead.") from exc
    except smtplib.SMTPException as exc:
        raise EmailError(f"SMTP error from {settings.smtp_host}: {exc!r}") from exc


def send_email(to: str, subject: str, body: str, html: str | None = None) -> bool:
    """True = the provider accepted the message. False = no provider is configured (nothing was sent, body logged).
    Raises EmailError on a real failure (wrong key/password, blocked port, unverified sender ...)."""
    p = provider()
    if p == "none":
        print(f"[email:not sent - no email provider configured] to={to}\n  subject: {subject}\n"
              + "\n".join("  " + ln for ln in body.splitlines()) + "\n")
        return False
    if not _sender():
        raise EmailError("SMTP_FROM_EMAIL is not set, so there is no From address")
    try:
        {"brevo": _send_brevo, "resend": _send_resend, "smtp": _send_smtp}[p](to, subject, body, html)
    except EmailError as exc:
        print(f"[email] FAILED via {p} to {to}: {exc}")
        raise
    print(f"[email] sent via {p} to {to}: {subject}")
    return True


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else _sender()
    if not email_configured():
        sys.exit("No email provider is configured. Set BREVO_API_KEY, RESEND_API_KEY or SMTP_* first.")
    send_email(target, "JobBoard test email", "If you can read this, your email settings work.")
    print("Done. Check the inbox (and the spam folder) of", target)
