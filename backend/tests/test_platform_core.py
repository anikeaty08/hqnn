import time

import jwt
import pytest

from app.config import get_settings
from app.core import security
from app.core.errors import RateLimited, Unauthorized


def test_dev_token_roundtrip_and_claims():
    t = security.mint_dev_token("sub-1", "a@b.co")
    c = security.verify_jwt(t)
    assert (c.sub, c.email) == ("sub-1", "a@b.co") and c.exp > time.time()


@pytest.mark.parametrize("make", [
    lambda s: "garbage",
    lambda s: jwt.encode({"sub": "x", "exp": int(time.time()) - 10}, s, algorithm="HS256"),  # expired
    lambda s: jwt.encode({"sub": "x", "exp": int(time.time()) + 60}, "wrong-secret-0123456789-0123456789", algorithm="HS256"),
    lambda s: jwt.encode({"exp": int(time.time()) + 60}, s, algorithm="HS256"),  # no sub
    lambda s: jwt.encode({"sub": "x"}, s, algorithm="HS256"),  # no exp
])
def test_bad_tokens_are_401(make):
    with pytest.raises(Unauthorized):
        security.verify_jwt(make(get_settings().dev_jwt_secret))


def test_dev_auth_is_refused_in_production():
    s = get_settings().model_copy(update={"app_env": "production"})
    with pytest.raises(Unauthorized):
        security.verify_jwt(security.mint_dev_token("x", "x@y.z"), s)


def test_cognito_mode_requires_configuration():
    s = get_settings().model_copy(update={"auth_mode": "cognito", "cognito_user_pool_id": "", "cognito_app_client_id": ""})
    with pytest.raises(Unauthorized):
        security.verify_jwt("a.b.c", s)


def test_api_keys_are_hashed_prefixed_and_unique():
    k1, p1, h1 = security.new_api_key()
    k2, _, h2 = security.new_api_key()
    assert k1 != k2 and h1 != h2 and len(h1) == 64 and k1.startswith("hq_") and p1 == k1[:10]
    assert security.hash_secret(k1) == h1 and k1 not in h1 and security.looks_like_api_key(k1) and not security.looks_like_api_key("eyJ.abc.def")


def test_share_tokens_are_unguessable_and_hashed():
    t, h = security.new_share_token()
    assert len(t) >= 30 and security.hash_secret(t) == h


def test_sliding_window_rate_limit_per_key():
    now = [0.0]
    lim = security.SlidingWindowLimiter(3, 60.0, clock=lambda: now[0])
    for _ in range(3):
        lim.check("k")
    with pytest.raises(RateLimited):
        lim.check("k")
    lim.check("other")  # keys are independent
    now[0] = 61.0
    lim.check("k")  # the window slid


def test_local_storage_signed_urls_expire_and_reject_tampering(tmp_path):
    from app.clients.storage import LocalStorage

    st = LocalStorage(str(tmp_path), "secret")
    exp = int(time.time()) + 60
    sig = st.sign("a/b.txt", exp)
    assert st.verify("a/b.txt", exp, sig) and not st.verify("a/c.txt", exp, sig) and not st.verify("a/b.txt", exp + 1, sig)
    assert not st.verify("a/b.txt", int(time.time()) - 1, st.sign("a/b.txt", int(time.time()) - 1))
    assert not st.verify("a/b.txt", exp, sig, "POST")  # a GET signature cannot authorise an upload


@pytest.mark.parametrize("key", ["../etc/passwd", "/abs/path", "a/../../b"])
async def test_storage_rejects_path_traversal(tmp_path, key):
    from app.clients.storage import LocalStorage

    with pytest.raises(ValueError):
        await LocalStorage(str(tmp_path), "s").put(key, b"x")


async def test_storage_roundtrip_is_atomic_and_sized(tmp_path):
    from app.clients.storage import LocalStorage, key_from_uri

    st = LocalStorage(str(tmp_path), "s")
    uri = await st.put("x/y.bin", b"hello")
    assert key_from_uri(uri) == "x/y.bin" and await st.get("x/y.bin") == b"hello" and await st.size("x/y.bin") == 5
    assert await st.exists("x/y.bin") and not await st.exists("nope")
    await st.delete("x/y.bin")
    assert not await st.exists("x/y.bin") and not list(tmp_path.rglob("*.part"))
    assert key_from_uri("s3://bkt/a/b.c") == "a/b.c"


async def test_memory_queue_visibility_redelivery_and_dead_letter():
    from app.clients.queue import MemoryQueue

    t = [0.0]
    q = MemoryQueue(clock=lambda: t[0])
    await q.send("cpu", {"a": 1})
    m1 = await q.receive("cpu", 0, visibility=10)
    assert m1.receive_count == 1 and await q.receive("cpu", 0) is None  # invisible while in flight
    t[0] = 11.0
    m2 = await q.receive("cpu", 0, visibility=10)
    assert m2.receive_count == 2 and m2.id == m1.id
    await q.extend("cpu", m2, 100)
    t[0] = 50.0
    assert await q.receive("cpu", 0) is None  # extended
    t[0] = 200.0
    m3 = await q.receive("cpu", 0, visibility=10)
    assert m3.receive_count == 3
    t[0] = 300.0
    assert await q.receive("cpu", 0) is None and q.dead_letter == [{"a": 1}]  # maxReceiveCount=3 → DLQ


async def test_memory_queue_delete():
    from app.clients.queue import MemoryQueue

    q = MemoryQueue()
    await q.send("cpu", {"x": 1})
    m = await q.receive("cpu", 0)
    await q.delete("cpu", m)
    assert q.depth("cpu") == 0
