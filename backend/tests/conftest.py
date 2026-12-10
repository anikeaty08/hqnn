import os
import tempfile

# Settings are read once; set the environment before anything imports app.config.
_TMP = tempfile.mkdtemp(prefix="hqnn-test-")
os.environ.update({
    "APP_ENV": "test", "AUTH_MODE": "dev", "DEV_JWT_SECRET": "test-secret-0123456789-0123456789", "STORAGE_BACKEND": "local", "QUEUE_BACKEND": "local",
    "LOCAL_STORAGE_DIR": _TMP + "/storage", "DATABASE_URL": "sqlite+aiosqlite://", "EMBEDDING_BACKEND": "hash", "PREPARED_DIR": _TMP + "/prepared",
    "CHUNK_SIZE": "5", "API_RATE_LIMIT_PER_MINUTE": "100000", "REDIS_URL": "", "CACHE_URL": "", "LITERATURE_AUTOGROW": "false",
})

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_cache():
    """Each test starts with an empty in-process cache, so no test sees another's cached lookups."""
    from app.core.cache import MemoryCache, set_cache
    from app.core.ratelimit import SharedLimiter

    set_cache(MemoryCache())
    SharedLimiter.reset_local()
    yield
    set_cache(None)


@pytest.fixture(scope="session")
def prepared():
    pytest.importorskip("rdkit")
    from app.ml.synthetic import make_prepared

    return make_prepared(n=160, seed=3)


# ---------------- platform fixtures (in-memory SQLite, memory queue, local storage) ----------------
import uuid  # noqa: E402

import pytest_asyncio  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402


@pytest_asyncio.fixture
async def db_engine():
    from app.clients.queue import MemoryQueue, set_queue
    from app.clients.storage import get_storage
    from app.core import db as dbmod
    from app.models import Base
    from app.realtime import events

    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    dbmod.set_engine(engine)
    set_queue(MemoryQueue())
    events.clear_local_sinks()
    get_storage.cache_clear()
    async with dbmod.session_scope() as s:
        from app.models.seed import seed_all

        await seed_all(s)
    yield engine
    await engine.dispose()
    set_queue(None)


@pytest_asyncio.fixture
async def users(db_engine):
    """Three users: alice and bob (members of a project later) and eve (a stranger)."""
    from app.core.db import session_scope
    from app.models.core import User

    out = {}
    async with session_scope() as s:
        for name in ("alice", "bob", "eve"):
            u = User(cognito_sub=f"sub-{name}", email=f"{name}@example.com", display_name=name)
            s.add(u)
            await s.flush()
            out[name] = u.id
    return out


@pytest_asyncio.fixture
async def client(db_engine):
    import httpx

    from app.main import create_app

    app = create_app()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


def auth(name: str) -> dict:
    from app.core.security import mint_dev_token

    return {"Authorization": f"Bearer {mint_dev_token(f'sub-{name}', f'{name}@example.com')}"}


# ---------------- a fake production model, so platform logic is tested without training ----------------
class FakeEngine:
    """Quacks like InferenceEngine: deterministic predictions from the molecule's size."""

    def __init__(self):
        self.calls = 0

    def predict(self, smiles):
        from app.ml.inference import MoleculePrediction, TaskPrediction

        self.calls += 1
        out = []
        for s in smiles:
            p = min(0.99, 0.1 + 0.02 * len(s))
            mp = MoleculePrediction(s, "K" + s, True, 0.9, "vtest")
            mp.tasks["herg"] = TaskPrediction("herg", p, 0.8, "high", "classification")
            mp.tasks["solubility_logs"] = TaskPrediction("solubility_logs", -0.1 * len(s), 0.7, "medium", "regression")
            out.append(mp)
        return out


@pytest.fixture
def fake_engine(monkeypatch):
    eng = FakeEngine()
    monkeypatch.setattr("app.services.predictions.get_engine", lambda name="hqnn": eng)
    return eng
