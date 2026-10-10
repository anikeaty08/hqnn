"""Outgoing email (job alerts). One function; the backend is chosen by EMAIL_BACKEND:

  console  write the message to the log (local development; the default)
  smtp     any SMTP server, e.g. Mailpit locally or a relay (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD)
  resend   Resend's HTTP API (RESEND_API_KEY; the sending domain must be verified in Resend)
  ses      Amazon SES with the task's IAM role (architecture.png "SES email (job done)")
  none     send nothing

Sending never raises: an alert that cannot be delivered is logged and the caller carries on."""

from __future__ import annotations

import asyncio
import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings

log = logging.getLogger(__name__)


def _message(to: str, subject: str, text: str, html: str | None) -> EmailMessage:
    s = get_settings()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.email_from, to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


def _smtp(msg: EmailMessage) -> None:
    s = get_settings()
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as server:
        if s.smtp_starttls:
            server.starttls()
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(msg)


async def _resend(to: str, subject: str, text: str, html: str | None) -> None:
    from app.clients.http import request
    from app.core.errors import Upstream

    s = get_settings()
    if not s.resend_api_key:
        raise Upstream("RESEND_API_KEY is not set")
    body = {"from": s.email_from, "to": [to], "subject": subject, "text": text, **({"html": html} if html else {})}
    r = await request("POST", "https://api.resend.com/emails", json=body, headers={"Authorization": f"Bearer {s.resend_api_key}"}, timeout=15.0)
    if r.status_code >= 300:
        raise Upstream(f"Resend returned HTTP {r.status_code}: {r.text[:300]}")


def _ses(msg: EmailMessage) -> None:
    import boto3

    s = get_settings()
    client = boto3.client("sesv2", **({"region_name": s.ses_region} if s.ses_region else {}))
    client.send_email(FromEmailAddress=s.email_from, Destination={"ToAddresses": [msg["To"]]}, Content={"Raw": {"Data": msg.as_bytes()}})


async def send_email(to: str, subject: str, text: str, html: str | None = None) -> bool:
    """→ True if handed to the backend. Blocking backends run in a thread."""
    backend = get_settings().email_backend
    if backend == "none" or not to:
        return False
    msg = _message(to, subject, text, html)
    try:
        if backend == "console":
            log.info("email (console backend)", extra={"to": to, "subject": subject, "text": text[:2000]})
        elif backend == "smtp":
            await asyncio.to_thread(_smtp, msg)
        elif backend == "resend":
            await _resend(to, subject, text, html)
        elif backend == "ses":
            await asyncio.to_thread(_ses, msg)
        else:
            log.warning("unknown EMAIL_BACKEND %r; email not sent", backend)
            return False
        return True
    except Exception:  # noqa: BLE001 - an undeliverable alert must not fail the job that triggered it
        log.exception("email to %s could not be sent", to)
        return False
