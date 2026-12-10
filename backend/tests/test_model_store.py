import asyncio
from pathlib import Path

import pytest

from app.clients.storage import LocalStorage
from app.core.errors import Invalid
from app.ml.model_store import ensure_version, push_version


def _model(root: Path) -> None:
    v = root / "hqnn" / "v1"
    (v / "members").mkdir(parents=True)
    (v / "card.json").write_text('{"version": "v1"}')
    (v / "members" / "m0.bin").write_bytes(b"\x00\x01weights")


def test_a_model_pushed_by_the_training_job_can_be_fetched_by_the_api(tmp_path):
    async def go():
        storage = LocalStorage(str(tmp_path / "store"), "test-secret")
        _model(tmp_path / "job")
        assert await push_version(storage, tmp_path / "job", "hqnn", "v1") == 2
        base = await ensure_version(storage, tmp_path / "api", "hqnn", "v1")  # a different machine: empty registry
        assert (base / "members" / "m0.bin").read_bytes() == b"\x00\x01weights"
        assert (base / "card.json").read_text() == '{"version": "v1"}'
        assert (base / ".synced").exists()

    asyncio.run(go())


def test_a_model_that_was_never_uploaded_says_so_instead_of_crashing(tmp_path):
    async def go():
        with pytest.raises(Invalid, match="not in storage"):
            await ensure_version(LocalStorage(str(tmp_path / "store"), "test-secret"), tmp_path / "api", "hqnn", "v404")

    asyncio.run(go())


def test_a_model_trained_on_this_machine_is_used_without_storage(tmp_path):
    async def go():
        _model(tmp_path / "here")
        base = await ensure_version(LocalStorage(str(tmp_path / "store"), "test-secret"), tmp_path / "here", "hqnn", "v1")
        assert (base / "card.json").exists()

    asyncio.run(go())
