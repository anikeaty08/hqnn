"""Email + password accounts, revocable sessions and the profile name."""

import pytest

from app.config import get_settings
from app.core.errors import Unauthorized
from app.core.security import hash_password, mint_dev_token, verify_password, verify_jwt
from tests.conftest import auth


PW = "correct horse battery"


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def signup(client, email="ada@example.com", password=PW, name="Ada Lovelace"):
    return await client.post("/auth/signup", json={"email": email, "password": password, "name": name})


async def login(client, email="ada@example.com", password=PW, remember=True):
    return await client.post("/auth/login", json={"email": email, "password": password, "remember": remember})


@pytest.fixture
def local_mode(monkeypatch):
    s = get_settings().model_copy(update={"auth_mode": "local"})
    for mod in ("app.core.security", "app.services.auth", "app.routers.auth"):
        monkeypatch.setattr(f"{mod}.get_settings", lambda: s)
    return s


def test_passwords_hash_with_salt_and_verify_in_constant_form():
    a, b = hash_password(PW), hash_password(PW)
    assert a != b and a.startswith("scrypt$")
    assert verify_password(PW, a) and not verify_password("wrong", a)
    assert not verify_password(PW, None) and not verify_password(PW, "md5$x")


async def test_sign_up_returns_a_working_token_and_profile_name(client):
    r = await signup(client, email="  Ada@Example.com ", name="  Ada   Lovelace ")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"] == {**body["user"], "email": "ada@example.com", "name": "Ada Lovelace", "has_password": True}
    me = (await client.get("/me", headers=bearer(body["token"]))).json()
    assert me["name"] == "Ada Lovelace" and me["session_id"] == body["session_id"] and me["auth"] == "jwt"


@pytest.mark.parametrize(("payload", "message"), [
    ({"email": "not-an-email", "password": PW, "name": "A"}, "valid email"),
    ({"email": "a@b.co", "password": "short", "name": "A"}, "at least 8"),
    ({"email": "ada@example.com", "password": "ADA@example.com", "name": "A"}, "cannot be your email"),
    ({"email": "a@b.co", "password": PW, "name": "   "}, "your name"),
])  # fmt: skip
async def test_sign_up_validates_input(client, payload, message):
    r = await client.post("/auth/signup", json=payload)
    assert r.status_code == 422 and message in r.json()["error"]["message"]


async def test_duplicate_email_is_refused(client):
    assert (await signup(client)).status_code == 201
    r = await signup(client, email="ADA@example.com")
    assert r.status_code == 409 and "Sign in instead" in r.json()["error"]["message"]


async def test_sign_in_errors_do_not_reveal_whether_the_account_exists(client):
    await signup(client)
    wrong = await login(client, password="nope nope nope")
    unknown = await login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"] == "Email or password is incorrect."
    assert (await login(client)).status_code == 200


async def test_sessions_list_marks_this_device_and_sign_out_is_immediate(client):
    first = (await signup(client)).json()
    second = (await login(client, remember=False)).json()
    listed = (await client.get("/auth/sessions", headers=bearer(second["token"]))).json()
    assert {s["id"] for s in listed} == {first["session_id"], second["session_id"]}
    assert [s["current"] for s in listed if s["id"] == second["session_id"]] == [True]

    # sign the first device out from the second: its unexpired token stops working at once
    assert (await client.delete(f"/auth/sessions/{first['session_id']}", headers=bearer(second["token"]))).status_code == 204
    r = await client.get("/me", headers=bearer(first["token"]))
    assert r.status_code == 401 and "signed out" in r.json()["error"]["message"]

    assert (await client.post("/auth/logout", headers=bearer(second["token"]))).status_code == 204
    assert (await client.get("/me", headers=bearer(second["token"]))).status_code == 401


async def test_sign_out_everywhere_else_keeps_this_device(client):
    a = (await signup(client)).json()
    b = (await login(client)).json()
    c = (await login(client)).json()
    r = await client.post("/auth/sessions/revoke-others", headers=bearer(c["token"]))
    assert r.json() == {"revoked": 2}
    assert (await client.get("/me", headers=bearer(c["token"]))).status_code == 200
    for other in (a, b):
        assert (await client.get("/me", headers=bearer(other["token"]))).status_code == 401


async def test_one_user_cannot_revoke_another_users_session(client):
    ada = (await signup(client)).json()
    bob = (await signup(client, email="bob@example.com", name="Bob")).json()
    r = await client.delete(f"/auth/sessions/{ada['session_id']}", headers=bearer(bob["token"]))
    assert r.status_code == 404
    assert (await client.get("/me", headers=bearer(ada["token"]))).status_code == 200


async def test_changing_password_signs_out_other_devices(client):
    a = (await signup(client)).json()
    b = (await login(client)).json()
    bad = await client.post("/auth/password", headers=bearer(b["token"]), json={"current": "wrong pass", "new": "a brand new password"})
    assert bad.status_code == 422
    r = await client.post("/auth/password", headers=bearer(b["token"]), json={"current": PW, "new": "a brand new password"})
    assert r.json() == {"revoked_other_sessions": 1}
    assert (await client.get("/me", headers=bearer(a["token"]))).status_code == 401
    assert (await login(client)).status_code == 401
    assert (await login(client, password="a brand new password")).status_code == 200


async def test_profile_name_can_be_changed_and_must_not_be_blank(client, users):
    r = await client.patch("/me", headers=auth("alice"), json={"name": "  Alice   Liddell "})
    assert r.status_code == 200 and r.json()["name"] == "Alice Liddell"
    assert (await client.get("/me", headers=auth("alice"))).json()["name"] == "Alice Liddell"
    assert (await client.patch("/me", headers=auth("alice"), json={"name": "   "})).status_code == 422


async def test_dev_mode_lets_a_passwordless_dev_user_claim_the_account_by_signing_up(client, users):
    r = await signup(client, email="alice@example.com", name="Alice")
    assert r.status_code == 201 and r.json()["user"]["id"] == str(users["alice"])


async def test_local_mode_refuses_claims_and_tokens_without_a_session(client, users, local_mode):
    r = await signup(client, email="alice@example.com", name="Alice")
    assert r.status_code == 409
    assert (await client.get("/me", headers=auth("alice"))).status_code == 401  # dev token: no sid
    with pytest.raises(Unauthorized):
        verify_jwt(mint_dev_token("sub-x", "x@example.com"), local_mode)
    ok = (await signup(client)).json()
    assert (await client.get("/me", headers=bearer(ok["token"]))).status_code == 200


async def test_a_signed_out_session_cannot_open_a_socket(client):
    from app.routers.ws import authenticate

    s = (await signup(client)).json()
    user_id, _ = await authenticate(s["token"])
    assert str(user_id) == s["user"]["id"]
    await client.post("/auth/logout", headers=bearer(s["token"]))
    with pytest.raises(Unauthorized):
        await authenticate(s["token"])


async def test_password_routes_are_absent_with_cognito(client, monkeypatch):
    s = get_settings().model_copy(update={"auth_mode": "cognito"})
    monkeypatch.setattr("app.routers.auth.get_settings", lambda: s)
    assert (await signup(client)).status_code == 404
