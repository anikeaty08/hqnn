"""Download the public AiZynthFinder inference assets with resumable retries.

The upstream ``download_public_data`` command downloads six files serially but aborts on any
transient HTTP error. Image builds then lose every earlier download. This helper keeps partials,
resumes HTTP range requests, verifies response lengths, and only publishes complete files.
Asset URLs and the generated config follow MolecularAI's public downloader for AiZynthFinder 4.4.
"""

from __future__ import annotations

import argparse
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import requests
import yaml


@dataclass(frozen=True)
class Asset:
    name: str
    filename: str
    url: str


ASSETS = (
    Asset("policy_model_onnx", "uspto_model.onnx", "https://zenodo.org/records/7797465/files/uspto_model.onnx"),
    Asset("template_file", "uspto_templates.csv.gz", "https://zenodo.org/records/7341155/files/uspto_unique_templates.csv.gz"),
    Asset("ringbreaker_model_onnx", "uspto_ringbreaker_model.onnx", "https://zenodo.org/records/7797465/files/uspto_ringbreaker_model.onnx"),
    Asset("ringbreaker_templates", "uspto_ringbreaker_templates.csv.gz", "https://zenodo.org/records/7341155/files/uspto_ringbreaker_unique_templates.csv.gz"),
    Asset("stock", "zinc_stock.hdf5", "https://ndownloader.figshare.com/files/23086469"),
    Asset("filter_policy_onnx", "uspto_filter_model.onnx", "https://zenodo.org/records/7797465/files/uspto_filter_model.onnx"),
)

MAX_ATTEMPTS = 8
CHUNK_BYTES = 1024 * 1024


class Response(Protocol):
    status_code: int
    headers: dict[str, str]

    def raise_for_status(self) -> None: ...
    def iter_content(self, chunk_size: int) -> object: ...
    def close(self) -> None: ...


def _total_size(headers: dict[str, str], offset: int) -> int | None:
    content_range = headers.get("Content-Range", "")
    match = re.fullmatch(r"bytes \d+-\d+/(\d+)", content_range)
    if match:
        return int(match.group(1))
    length = headers.get("Content-Length")
    return int(length) + offset if length and length.isdigit() else None


def download(asset: Asset, directory: Path, *, get=requests.get, sleep=time.sleep) -> Path:
    """Download one asset atomically; retry transient failures and resume from its partial file."""
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / asset.filename
    partial = destination.with_name(destination.name + ".part")
    if destination.is_file() and destination.stat().st_size > 0:
        return destination

    last_error: Exception | None = None
    for attempt in range(MAX_ATTEMPTS):
        offset = partial.stat().st_size if partial.exists() else 0
        headers = {"Range": f"bytes={offset}-"} if offset else {}
        response: Response | None = None
        try:
            response = get(asset.url, stream=True, headers=headers, timeout=(15, 120))
            if response.status_code == 429 or response.status_code >= 500:
                raise requests.HTTPError(f"transient HTTP {response.status_code} for {asset.name}")
            response.raise_for_status()

            if response.status_code == 206:
                content_range = response.headers.get("Content-Range", "")
                match = re.fullmatch(r"bytes (\d+)-\d+/\d+", content_range)
                if not match or int(match.group(1)) != offset:
                    raise IOError(f"invalid range response while resuming {asset.name}: {content_range!r}")
                mode = "ab"
            else:
                # Some hosts ignore Range and return the whole file; safely restart the partial.
                offset = 0
                mode = "wb"
            expected_size = _total_size(response.headers, offset)
            with partial.open(mode) as output:
                for chunk in response.iter_content(chunk_size=CHUNK_BYTES):
                    if chunk:
                        output.write(chunk)
                output.flush()
                os.fsync(output.fileno())

            actual_size = partial.stat().st_size
            if expected_size is not None and actual_size != expected_size:
                raise IOError(f"incomplete {asset.name}: received {actual_size} of {expected_size} bytes")
            os.replace(partial, destination)
            return destination
        except (requests.RequestException, OSError) as exc:
            last_error = exc
            if attempt + 1 == MAX_ATTEMPTS:
                break
            sleep(min(2**attempt, 60))
        finally:
            if response is not None:
                response.close()

    raise RuntimeError(f"failed to download AiZynthFinder asset {asset.name} after {MAX_ATTEMPTS} attempts") from last_error


def provision(directory: Path) -> Path:
    """Download all public policies/templates/stock and write an absolute-path config.yml."""
    paths = {asset.name: download(asset, directory) for asset in ASSETS}
    config = {
        "expansion": {
            "uspto": [str(paths["policy_model_onnx"]), str(paths["template_file"])],
            "ringbreaker": [str(paths["ringbreaker_model_onnx"]), str(paths["ringbreaker_templates"])],
        },
        "filter": {"uspto": str(paths["filter_policy_onnx"])},
        "stock": {"zinc": str(paths["stock"])},
    }
    config_path = directory / "config.yml"
    temporary_config = config_path.with_suffix(".yml.tmp")
    temporary_config.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    os.replace(temporary_config, config_path)
    return config_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(provision(args.directory))


if __name__ == "__main__":
    main()
