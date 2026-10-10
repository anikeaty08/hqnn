"""Authentication primitives: Cognito JWTs (JWKS), API keys, share-link tokens, rate limiting.

Request path (security.md): TLS/WAF → JWT or API key here → ownership check in the service →
Pydantic validation → parameterised SQL. Each step can reject before the next runs."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from functools import lru_cache

import jwt

from app.config import Settings, get_settings
from app.core.errors import RateLimited, Unauthorized


@dataclass(frozen=True, slots=True)
class Claims:
    sub: str
    email: str
    name: str | None = None
    exp: int = 0
    sid: str | None = None  # sign-in session id (dev and local tokens); checked against auth_sessions


@lru_cache
def _jwks_client(region: str, pool_id: str) -> jwt.PyJWKClient:
    url = f"https://cognito-idp.{region}.amazonaws.com/{pool_id}/.well-known/jwks.json"
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600)


def verify_jwt(token: str, settings: Settings | None = None) -> Claims:
    """Signature, expiry and audience are all checked; any failure is a 401."""
    s = settings or get_settings()
    try:
        if s.auth_mode in ("dev", "local"):
            if s.auth_mode == "dev" and s.app_env == "production":
                raise Unauthorized("dev auth is disabled in production")
            if s.app_env == "production" and s.dev_jwt_secret == DEFAULT_SECRET:
                raise Unauthorized("auth is not configured")
            # local accounts must carry a session id, so signing out (or "sign out everywhere") is real
            required = ["exp", "sub", "sid"] if s.auth_mode == "local" else ["exp", "sub"]
            data = jwt.decode(token, s.dev_jwt_secret, algorithms=["HS256"], options={"require": required})
        else:
            if not (s.cognito_user_pool_id and s.cognito_app_client_id):
                raise Unauthorized("auth is not configured")
            issuer = f"https://cognito-idp.{s.cognito_region}.amazonaws.com/{s.cognito_user_pool_id}"
            key = _jwks_client(s.cognito_region, s.cognito_user_pool_id).get_signing_key_from_jwt(token).key
            data = jwt.decode(
                token, key, algorithms=["RS256"], issuer=issuer,
                options={"require": ["exp", "sub", "iss"], "verify_aud": False},
            )  # fmt: skip
            # Cognito access tokens carry `client_id`, ID tokens carry `aud`; accept only our app client.
            audience = data.get("aud") or data.get("client_id")
            if audience != s.cognito_app_client_id:
                raise Unauthorized("token was not issued for this application")
            if data.get("token_use") not in ("access", "id"):
                raise Unauthorized("unexpected token type")
    except Unauthorized:
        raise
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("token expired") from exc
    except jwt.PyJWTError as exc:
        raise Unauthorized("invalid token") from exc
    sid = data.get("sid")
    return Claims(sub=str(data["sub"]), email=str(data.get("email", "")), name=data.get("name"), exp=int(data.get("exp", 0)),
                  sid=str(sid) if sid else None)  # fmt: skip


def mint_dev_token(sub: str, email: str, ttl: int = 3600, settings: Settings | None = None) -> str:
    """Local development and tests only."""
    s = settings or get_settings()
    return jwt.encode({"sub": sub, "email": email, "exp": int(time.time()) + ttl}, s.dev_jwt_secret, algorithm="HS256")


def mint_session_token(sub: str, email: str, name: str | None, sid: str, exp: int, settings: Settings | None = None) -> str:
    """HS256 token for a password sign-in. `sid` names the auth_sessions row that keeps it valid."""
    s = settings or get_settings()
    claims = {"sub": sub, "email": email, "sid": sid, "exp": exp, "iat": int(time.time())}
    if name:
        claims["name"] = name
    return jwt.encode(claims, s.dev_jwt_secret, algorithm="HS256")


# --- passwords -------------------------------------------------------------------------------

DEFAULT_SECRET = "change-me-dev-only"
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}  # ~16 MiB, ~50 ms: slow for guessing, fine for one sign-in


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    return f"scrypt${_SCRYPT['n']}${_SCRYPT['r']}${_SCRYPT['p']}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    """Constant-time check. With no stored hash it still does the work, so an unknown email takes
    as long as a wrong password and the response time does not reveal which accounts exist."""
    try:
        scheme, n, r, p, salt, digest = (stored or _DUMMY_HASH).split("$")
        if scheme != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(digest) // 2)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(got.hex(), digest) and stored is not None


_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# --- API keys & share tokens -------------------------------------------------------------

KEY_PREFIX = "hq_"


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def new_api_key() -> tuple[str, str, str]:
    """→ (full key shown once, display prefix, sha256 hash to store)."""
    body = secrets.token_urlsafe(32)
    full = f"{KEY_PREFIX}{body}"
    return full, full[:10], hash_secret(full)


def looks_like_api_key(value: str) -> bool:
    return value.startswith(KEY_PREFIX) and len(value) > 20


def constant_time_eq(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_share_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(24)
    return token, hash_secret(token)


# --- rate limiting -----------------------------------------------------------------------


class SlidingWindowLimiter:
    """Per-key sliding window (per API key, per user, per WebSocket). In-process: each API task
    limits its own share, which is the intended coarse guard; the WAF rate rule limits per IP."""

    def __init__(self, limit: int, window_seconds: float = 60.0, clock=time.monotonic):
        self.limit, self.window, self._clock = limit, window_seconds, clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                raise RateLimited(f"rate limit of {self.limit} per {int(self.window)}s exceeded")
            q.append(now)
            if len(self._hits) > 50_000:  # bound memory
                for k in [k for k, v in self._hits.items() if not v]:
                    del self._hits[k]
