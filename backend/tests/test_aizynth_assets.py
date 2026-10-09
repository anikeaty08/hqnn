from __future__ import annotations

from pathlib import Path

import requests
import yaml

from app.tools import aizynth_assets
from app.tools.aizynth_assets import Asset, download


class FakeResponse:
    def __init__(self, status: int, headers: dict[str, str], chunks: list[bytes]):
        self.status_code = status
        self.headers = headers
        self.chunks = chunks

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")

    def iter_content(self, chunk_size: int):
        return iter(self.chunks)

    def close(self) -> None:
        pass


def test_download_resumes_after_gateway_timeout_and_publishes_only_complete_file(tmp_path: Path):
    asset = Asset("policy", "policy.onnx", "https://assets.invalid/policy.onnx")
    partial = tmp_path / "policy.onnx.part"
    partial.write_bytes(b"prefix00")
    responses = [
        FakeResponse(504, {}, []),
        FakeResponse(206, {"Content-Range": "bytes 8-10/11", "Content-Length": "3"}, [b"abc"]),
    ]
    calls: list[dict] = []

    def get(url: str, **kwargs):
        calls.append(kwargs)
        return responses.pop(0)

    result = download(asset, tmp_path, get=get, sleep=lambda _: None)
    assert result.read_bytes() == b"prefix00abc"
    assert calls[0]["headers"] == {"Range": "bytes=8-"}
    assert calls[1]["headers"] == {"Range": "bytes=8-"}
    assert not partial.exists()


def test_download_restarts_if_server_ignores_range(tmp_path: Path):
    asset = Asset("policy", "policy.onnx", "https://assets.invalid/policy.onnx")
    (tmp_path / "policy.onnx.part").write_bytes(b"stale-partial")
    result = download(
        asset,
        tmp_path,
        get=lambda *_args, **_kwargs: FakeResponse(200, {"Content-Length": "3"}, [b"new"]),
    )
    assert result.read_bytes() == b"new"


def test_provision_writes_absolute_paths_for_every_policy_and_stock(tmp_path: Path, monkeypatch):
    def fake_download(asset: Asset, directory: Path) -> Path:
        path = directory / asset.filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"asset")
        return path

    monkeypatch.setattr(aizynth_assets, "download", fake_download)
    config_path = aizynth_assets.provision(tmp_path)
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert set(config["expansion"]) == {"uspto", "ringbreaker"}
    assert config["filter"]["uspto"].endswith("uspto_filter_model.onnx")
    assert config["stock"]["zinc"].endswith("zinc_stock.hdf5")
    assert all(Path(path).is_file() for values in config["expansion"].values() for path in values)
