"""Testes unitários — download_models.py (download simulado, sem rede)"""

from __future__ import annotations

import bz2
import hashlib
import urllib.request
from typing import TYPE_CHECKING

import pytest

import download_models

if TYPE_CHECKING:
    from pathlib import Path

_CONTENT = b"modelo falso de landmarks"
_COMPRESSED = bz2.compress(_CONTENT)
_GOOD_SHA256 = hashlib.sha256(_COMPRESSED).hexdigest()


def _fake_urlretrieve(calls: list[str]) -> object:
    """Substitui urlretrieve: grava o .bz2 falso no destino e registra a URL."""

    def fake(url: str, filename: Path, reporthook: object = None) -> None:
        calls.append(url)
        filename.write_bytes(_COMPRESSED)

    return fake


class TestDownloadModels:
    def test_url_is_https(self) -> None:
        assert download_models.MODEL_URL.startswith("https://")

    def test_pinned_sha256_format(self) -> None:
        assert len(download_models.MODEL_SHA256) == 64
        int(download_models.MODEL_SHA256, 16)

    def test_good_hash_decompresses(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        calls: list[str] = []
        monkeypatch.setattr(urllib.request, "urlretrieve", _fake_urlretrieve(calls))
        dest = tmp_path / "modelo.dat"

        download_models.download(
            url="https://x.test/m.bz2", expected_sha256=_GOOD_SHA256, dest=dest
        )

        assert dest.read_bytes() == _CONTENT
        assert calls == ["https://x.test/m.bz2"]
        assert list(tmp_path.iterdir()) == [dest]

    def test_bad_hash_aborts_and_cleans_up(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(urllib.request, "urlretrieve", _fake_urlretrieve([]))
        dest = tmp_path / "modelo.dat"

        with pytest.raises(SystemExit) as exc_info:
            download_models.download(
                url="https://x.test/m.bz2", expected_sha256="0" * 64, dest=dest
            )

        assert exc_info.value.code == 1
        assert list(tmp_path.iterdir()) == []

    def test_existing_model_skips_download(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[str] = []
        monkeypatch.setattr(urllib.request, "urlretrieve", _fake_urlretrieve(calls))
        dest = tmp_path / "modelo.dat"
        dest.write_bytes(b"ja existe")

        download_models.download(
            url="https://x.test/m.bz2", expected_sha256=_GOOD_SHA256, dest=dest
        )

        assert calls == []
        assert dest.read_bytes() == b"ja existe"
