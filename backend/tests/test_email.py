"""Job-alert emails: the branded template, when an alert is sent, and every delivery backend."""

import types

import pytest

from app.clients import email as email_mod
from app.emails.templates import job_finished
from tests.conftest import auth
from tests.test_jobs import handlers, make_job, run_one, send  # noqa: F401  (fixture re-exported)


def settings(monkeypatch, **kw):
    s = email_mod.get_settings().model_copy(update=kw)
    monkeypatch.setattr(email_mod, "get_settings", lambda: s)
    monkeypatch.setattr("app.config.get_settings", lambda: s)
    return s


# ---------------- template ---------------------------------------------------------------------------
def test_template_has_title_facts_button_and_a_matching_text_part():
    m = job_finished("batch_screen", "succeeded", "Screening finished: 1,000 molecules scored, 127 passed your constraints.",
                     {"n_screened": 1000, "n_passed": 127}, "https://app.example/app/jobs?job=1&x=<b>", project="BACE <inhibitors>")  # fmt: skip
    assert m.subject == "Screening finished in BACE <inhibitors>"
    assert "Molecules scored" in m.html and "1,000" in m.html and "127" in m.html and "Open in EntangleBio" in m.html
    assert "BACE &lt;inhibitors&gt;" in m.html and "<inhibitors>" not in m.html  # user text is escaped
    assert 'href="https://app.example/app/jobs?job=1&amp;x=&lt;b&gt;"' in m.html
    assert "- Passed your constraints: 127" in m.text and "https://app.example/app/jobs?job=1&x=<b>" in m.text
    failed = job_finished("docking", "failed", "Your docking job failed.", {}, "https://x")
    assert failed.subject == "Your docking job did not finish" and "Stopped" in failed.html and "Best score" not in failed.html


# ---------------- when an alert goes out ---------------------------------------------------------------
@pytest.fixture
def outbox(monkeypatch):
    sent = []

    async def capture(to, subject, text, html=None):
        sent.append({"to": to, "subject": subject, "text": text, "html": html})
        return True

    monkeypatch.setattr(email_mod, "send_email", capture)
    monkeypatch.setattr("app.jobs.runner.EMAIL_KINDS", {"purge"})  # the cheap test kind stands in for a long job
    return sent


async def test_a_long_job_emails_its_owner_after_it_finishes(users, handlers, outbox, monkeypatch):  # noqa: F811
    settings(monkeypatch, email_min_job_seconds=0, app_url="https://app.example")

    async def ok(ctx):
        return {"n_screened": 5}

    handlers["purge"] = ok
    jid = await make_job(users["alice"])
    await send(jid)
    await run_one()
    assert len(outbox) == 1 and outbox[0]["to"] == "alice@example.com"
    assert f"https://app.example/app/jobs?job={jid}" in outbox[0]["text"] and outbox[0]["html"].startswith("<!doctype html>")


async def test_short_jobs_and_opted_out_users_get_no_email(client, users, handlers, outbox, monkeypatch):  # noqa: F811
    async def ok(ctx):
        return {}

    handlers["purge"] = ok
    settings(monkeypatch, email_min_job_seconds=3600)  # this job is far shorter
    jid = await make_job(users["alice"])
    await send(jid)
    await run_one()
    assert outbox == []
    settings(monkeypatch, email_min_job_seconds=0)
    assert (await client.put("/me/notifications", json={"email_alerts": False}, headers=auth("alice"))).json() == {"email_alerts": False}
    jid = await make_job(users["alice"])
    await send(jid)
    await run_one()
    assert outbox == [] and (await client.get("/me/notifications", headers=auth("alice"))).json() == {"email_alerts": False}


async def test_a_failing_mail_server_never_fails_the_job(users, handlers, monkeypatch):  # noqa: F811
    from app.core.db import session_scope
    from app.models.jobs import Job

    monkeypatch.setattr("app.jobs.runner.EMAIL_KINDS", {"purge"})
    settings(monkeypatch, email_min_job_seconds=0, email_backend="smtp", smtp_host="127.0.0.1", smtp_port=1)  # nothing listens

    async def ok(ctx):
        return {"done": True}

    handlers["purge"] = ok
    jid = await make_job(users["alice"])
    await send(jid)
    _, outcome = await run_one()
    async with session_scope() as db:
        assert outcome == "succeeded" and (await db.get(Job, jid)).status == "succeeded"


# ---------------- backends ---------------------------------------------------------------------------
async def test_resend_backend_posts_to_the_api_with_the_key(monkeypatch):
    settings(monkeypatch, email_backend="resend", resend_api_key="re_test_123", email_from="EntangleBio <alerts@entangle.bio>")
    calls = []

    async def request(method, url, **kw):
        calls.append((method, url, kw))
        return types.SimpleNamespace(status_code=200, text='{"id":"e1"}')

    monkeypatch.setattr("app.clients.http.request", request)
    assert await email_mod.send_email("ada@example.com", "Screening finished", "plain", "<p>html</p>")
    method, url, kw = calls[0]
    assert (method, url) == ("POST", "https://api.resend.com/emails") and kw["headers"]["Authorization"] == "Bearer re_test_123"
    assert kw["json"] == {"from": "EntangleBio <alerts@entangle.bio>", "to": ["ada@example.com"], "subject": "Screening finished", "text": "plain", "html": "<p>html</p>"}


async def test_resend_errors_and_a_missing_key_are_logged_not_raised(monkeypatch):
    settings(monkeypatch, email_backend="resend", resend_api_key="")
    assert await email_mod.send_email("ada@example.com", "s", "t") is False
    settings(monkeypatch, email_backend="resend", resend_api_key="re_x")

    async def rejected(method, url, **kw):
        return types.SimpleNamespace(status_code=422, text='{"message":"domain not verified"}')

    monkeypatch.setattr("app.clients.http.request", rejected)
    assert await email_mod.send_email("ada@example.com", "s", "t") is False


async def test_smtp_and_ses_backends_hand_over_one_message(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            sent.append(("smtp", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def send_message(self, msg):
            sent.append(("msg", msg["To"], msg["Subject"], msg.is_multipart()))

    monkeypatch.setattr(email_mod.smtplib, "SMTP", FakeSMTP)
    settings(monkeypatch, email_backend="smtp", smtp_host="mailpit", smtp_port=1025)
    assert await email_mod.send_email("ada@example.com", "Hello", "plain", "<p>html</p>")
    assert sent == [("smtp", "mailpit", 1025), ("msg", "ada@example.com", "Hello", True)]

    class FakeSES:
        def send_email(self, **kw):
            sent.append(("ses", kw["Destination"]["ToAddresses"], b"Subject: Hello" in kw["Content"]["Raw"]["Data"]))

    import boto3

    monkeypatch.setattr(boto3, "client", lambda name, **kw: FakeSES())
    settings(monkeypatch, email_backend="ses")
    assert await email_mod.send_email("ada@example.com", "Hello", "plain")
    assert sent[-1] == ("ses", ["ada@example.com"], True)
    settings(monkeypatch, email_backend="none")
    assert await email_mod.send_email("ada@example.com", "Hello", "plain") is False
