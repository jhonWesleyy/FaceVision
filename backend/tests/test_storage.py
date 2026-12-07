"""Testes unitários — services/storage.py (validação, gravação atômica e concorrência)."""

from __future__ import annotations

import json
import os
import stat
import threading
import time
from typing import TYPE_CHECKING

import numpy as np
import pytest

import services.storage as storage
from services.storage import (
    FaceEncoding,
    FacesDatabaseError,
    FacesDatabaseWriteError,
    edit_known_faces,
    load_known_faces,
    save_known_faces,
)

if TYPE_CHECKING:
    from pathlib import Path
    from typing import IO


def _enc(seed: int) -> FaceEncoding:
    """Embedding sintético (não biométrico) de 128 floats."""
    return np.random.default_rng(seed).random(128)


def _write_raw(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def _read_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _tmp_leftovers(directory: Path) -> list[str]:
    return [p.name for p in directory.iterdir() if p.name.endswith(".tmp")]


# ── Leitura e validação ───────────────────────────────────────────────────────


class TestLoad:
    def test_missing_file_returns_empty(self, tmp_path: Path) -> None:
        assert load_known_faces(str(tmp_path / "nao_existe.json")) == {}

    def test_valid_file_round_trip_float64(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        loaded = load_known_faces(path)
        assert list(loaded) == ["Ana"]
        assert loaded["Ana"].dtype == np.float64
        assert loaded["Ana"].shape == (128,)
        np.testing.assert_allclose(loaded["Ana"], _enc(1))

    def test_accepts_current_format_with_ints(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        _write_raw(path, json.dumps({"Ana": [0] * 64 + [0.5] * 64}))
        assert load_known_faces(path)["Ana"].dtype == np.float64

    def test_legacy_name_with_slash_is_accepted(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        _write_raw(path, json.dumps({"a/b": _enc(2).tolist()}))
        assert "a/b" in load_known_faces(path)

    @pytest.mark.parametrize(
        "content",
        [
            "{ isto não é json",
            "",
            json.dumps([1, 2, 3]),
            json.dumps({"Ana": [0.1] * 127}),
            json.dumps({"Ana": [0.1] * 129}),
            json.dumps({"Ana": ["x"] * 128}),
            json.dumps({"Ana": [True] * 128}),
            json.dumps({"Ana": "texto"}),
            json.dumps({"": [0.1] * 128}),
            '{"Ana": [NaN' + ", 0.1" * 127 + "]}",
            '{"Ana": [Infinity' + ", 0.1" * 127 + "]}",
        ],
        ids=[
            "json-quebrado",
            "vazio",
            "raiz-lista",
            "dim-127",
            "dim-129",
            "texto",
            "booleanos",
            "nao-lista",
            "nome-vazio",
            "nan",
            "infinito",
        ],
    )
    def test_invalid_content_raises(self, tmp_path: Path, content: str) -> None:
        path = str(tmp_path / "db.json")
        _write_raw(path, content)
        with pytest.raises(FacesDatabaseError):
            load_known_faces(path)

    def test_invalid_bytes_raise(self, tmp_path: Path) -> None:
        path = tmp_path / "db.json"
        path.write_bytes(b"\xff\xfe\x00 lixo")
        with pytest.raises(FacesDatabaseError):
            load_known_faces(str(path))

    def test_log_has_no_names_or_vectors(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        path = str(tmp_path / "db.json")
        _write_raw(path, json.dumps({"NomeSecreto": [0.123456] * 127}))
        with pytest.raises(FacesDatabaseError):
            load_known_faces(path)
        assert "entrada nº 1" in caplog.text
        assert "NomeSecreto" not in caplog.text
        assert "0.123456" not in caplog.text


# ── Gravação atômica ─────────────────────────────────────────────────────────


class TestSave:
    def test_creates_directory(self, tmp_path: Path) -> None:
        path = str(tmp_path / "sub" / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        assert os.path.exists(path)

    @pytest.mark.skipif(os.name == "nt", reason="permissões POSIX")
    def test_file_is_owner_only_after_each_save(self, tmp_path: Path) -> None:
        """O README promete 0600: vale para o arquivo novo e para um regravado."""
        path = str(tmp_path / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600

        os.chmod(path, 0o644)  # arquivo antigo, criado com a umask
        save_known_faces({"Ana": _enc(1), "Bia": _enc(2)}, path)
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600

    def test_replace_failure_keeps_original(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = str(tmp_path / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        original = _read_bytes(path)

        def fail_replace(_src: str, _dst: str) -> None:
            raise OSError("disco cheio (simulado)")

        monkeypatch.setattr(os, "replace", fail_replace)
        with pytest.raises(FacesDatabaseWriteError):
            save_known_faces({"Ana": _enc(1), "Bia": _enc(2)}, path)

        assert _read_bytes(path) == original
        assert _tmp_leftovers(tmp_path) == []

    def test_partial_write_keeps_original(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = str(tmp_path / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        original = _read_bytes(path)

        def partial_dump(_obj: object, fp: IO[str], **_kwargs: object) -> None:
            fp.write('{"Bia": [0.1, ')
            raise OSError("gravação interrompida (simulada)")

        monkeypatch.setattr(json, "dump", partial_dump)
        with pytest.raises(FacesDatabaseWriteError):
            save_known_faces({"Bia": _enc(2)}, path)

        assert _read_bytes(path) == original
        assert _tmp_leftovers(tmp_path) == []

    def test_rejects_invalid_encoding(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        bad = np.full(128, np.nan)
        with pytest.raises(ValueError, match="embedding inválido"):
            save_known_faces({"Ana": bad}, path)
        assert not os.path.exists(path)


# ── Edição coordenada ────────────────────────────────────────────────────────


class TestEdit:
    def test_exception_inside_block_does_not_save(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        save_known_faces({"Ana": _enc(1)}, path)
        original = _read_bytes(path)

        with pytest.raises(RuntimeError), edit_known_faces(path) as faces:
            faces["Bia"] = _enc(2)
            raise RuntimeError("abortado")

        assert _read_bytes(path) == original

    def test_corrupted_db_is_not_overwritten(self, tmp_path: Path) -> None:
        path = str(tmp_path / "db.json")
        _write_raw(path, "{ corrompido")
        with pytest.raises(FacesDatabaseError), edit_known_faces(path) as faces:
            faces.clear()
        assert _read_bytes(path) == b"{ corrompido"

    def test_concurrent_edits_are_not_lost(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        path = str(tmp_path / "db.json")
        real_load = storage.load_known_faces

        def slow_load(p: str | None = None) -> dict[str, FaceEncoding]:
            # Alarga a janela carregar → gravar: sem a trava, threads perderiam escritas.
            result = real_load(p)
            time.sleep(0.005)
            return result

        monkeypatch.setattr(storage, "load_known_faces", slow_load)

        n_threads = 20
        barrier = threading.Barrier(n_threads)
        errors: list[BaseException] = []

        def worker(i: int) -> None:
            try:
                barrier.wait()
                with edit_known_faces(path) as faces:
                    faces[f"pessoa-{i}"] = _enc(i)
            except BaseException as exc:  # repassado ao assert do teste principal
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert errors == []
        assert sorted(real_load(path)) == sorted(f"pessoa-{i}" for i in range(n_threads))
