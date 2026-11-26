"""Testes de integração — /api/recognition/*"""

from __future__ import annotations

import json
import unicodedata
from typing import TYPE_CHECKING

import cv2
import face_recognition
import numpy as np
import pytest

from tests.conftest import TEST_API_KEY

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from numpy.typing import NDArray

_REGISTER = "/api/recognition/register"
_RECOGNIZE = "/api/recognition/recognize"
_LIST = "/api/recognition/registered"
_AUTH = {"X-API-Key": TEST_API_KEY}
_BOX = (10, 60, 60, 10)


def _fake_faces(monkeypatch: pytest.MonkeyPatch, n_faces: int) -> None:
    """Simula face_recognition no router: n_faces rostos, embeddings sintéticos."""

    def fake_locations(_rgb: NDArray[np.uint8]) -> list[tuple[int, int, int, int]]:
        return [_BOX] * n_faces

    def fake_encodings(
        _rgb: NDArray[np.uint8], locations: list[tuple[int, int, int, int]]
    ) -> list[NDArray[np.float64]]:
        rng = np.random.default_rng(7)
        return [rng.random(128) for _ in locations]

    monkeypatch.setattr(face_recognition, "face_locations", fake_locations)
    monkeypatch.setattr(face_recognition, "face_encodings", fake_encodings)


def _names(client: TestClient) -> list[str]:
    names: list[str] = client.get(_LIST, headers=_AUTH).json()["names"]
    return names


class TestListRegistered:
    def test_list_empty_db(self, client: TestClient, tmp_faces_db: str) -> None:
        resp = client.get(_LIST, headers=_AUTH)
        assert resp.status_code == 200
        data = resp.json()
        assert "names" in data
        assert "total" in data

    def test_list_total_matches_names(self, client: TestClient, populated_faces_db: str) -> None:
        data = client.get(_LIST, headers=_AUTH).json()
        assert data["total"] == len(data["names"])

    def test_list_contains_registered_name(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        data = client.get(_LIST, headers=_AUTH).json()
        assert "TestUser" in data["names"]


class TestDeleteRegistered:
    def test_delete_existing_returns_200(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_delete_removes_from_list(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        data = client.get(_LIST, headers=_AUTH).json()
        assert "TestUser" not in data["names"]

    def test_delete_nonexistent_returns_404(
        self, client: TestClient, tmp_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered/NinguemAqui", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_twice_returns_404(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        resp = client.delete("/api/recognition/registered/TestUser", headers=auth_headers)
        assert resp.status_code == 404


class TestRegisterFace:
    def test_register_invalid_image_returns_400(
        self, client: TestClient, tmp_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": "invalido!!!!", "name": "X"},
            headers=auth_headers,
        )
        assert resp.status_code == 400

    def test_register_missing_name_returns_422(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register", json={"image": blank_image_b64}, headers=auth_headers
        )
        assert resp.status_code == 422

    def test_register_blank_image_returns_422(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers=auth_headers,
        )
        assert resp.status_code == 422


class TestRecognizeFace:
    def test_recognize_invalid_image_returns_400(
        self, client: TestClient, tmp_faces_db: str
    ) -> None:
        resp = client.post(_RECOGNIZE, json={"image": "invalido!!!!"}, headers=_AUTH)
        assert resp.status_code == 400

    def test_recognize_blank_returns_200(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH)
        assert resp.status_code == 200

    def test_recognize_response_schema(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        data = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH).json()
        assert "recognized" in data
        assert "unknown_count" in data
        assert "annotated_image" in data

    def test_recognize_blank_no_faces(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        data = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH).json()
        assert data["recognized"] == []
        assert data["unknown_count"] == 0

    @pytest.mark.parametrize("tolerance", [0.3, 0.5, 0.6, 0.9])
    def test_recognize_valid_tolerances(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str, tolerance: float
    ) -> None:
        resp = client.post(
            _RECOGNIZE, json={"image": blank_image_b64, "tolerance": tolerance}, headers=_AUTH
        )
        assert resp.status_code == 200

    def test_recognize_missing_image_returns_422(
        self, client: TestClient, tmp_faces_db: str
    ) -> None:
        resp = client.post(_RECOGNIZE, json={}, headers=_AUTH)
        assert resp.status_code == 422


class TestWriteAuth:
    def test_register_without_key_returns_401(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post(
            "/api/recognition/register", json={"image": blank_image_b64, "name": "Fulano"}
        )
        assert resp.status_code == 401

    def test_register_wrong_key_returns_401(
        self, client: TestClient, blank_image_b64: str, tmp_faces_db: str
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers={"X-API-Key": "chave-errada"},
        )
        assert resp.status_code == 401

    def test_register_without_server_key_returns_503(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("FACEVISION_API_KEY")
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "Fulano"},
            headers=auth_headers,
        )
        assert resp.status_code == 503

    def test_delete_one_without_key_returns_401(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        resp = client.delete("/api/recognition/registered/TestUser")
        assert resp.status_code == 401
        names = client.get(_LIST, headers=_AUTH).json()["names"]
        assert "TestUser" in names

    def test_delete_all_without_key_returns_401(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        resp = client.delete("/api/recognition/registered")
        assert resp.status_code == 401
        assert client.get(_LIST, headers=_AUTH).json()["total"] == 1

    def test_delete_all_with_key_returns_200(
        self, client: TestClient, populated_faces_db: str, auth_headers: dict[str, str]
    ) -> None:
        resp = client.delete("/api/recognition/registered", headers=auth_headers)
        assert resp.status_code == 200
        assert client.get(_LIST, headers=_AUTH).json()["total"] == 0

    def test_list_with_key_returns_200(self, client: TestClient, tmp_faces_db: str) -> None:
        assert client.get(_LIST, headers=_AUTH).status_code == 200


class TestRegisterDuplicate:
    def test_duplicate_name_returns_409(
        self,
        client: TestClient,
        blank_image_b64: str,
        populated_faces_db: str,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.post(
            "/api/recognition/register",
            json={"image": blank_image_b64, "name": "TestUser"},
            headers=auth_headers,
        )
        assert resp.status_code == 409
        assert client.get(_LIST, headers=_AUTH).json()["total"] == 1


class TestRegisterFaceCount:
    @pytest.mark.parametrize(
        ("n_faces", "status", "fragment"),
        [(0, 422, "Nenhum rosto"), (1, 200, "registrado"), (2, 422, "Mais de um rosto (2)")],
    )
    def test_requires_exactly_one_face(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
        n_faces: int,
        status: int,
        fragment: str,
    ) -> None:
        _fake_faces(monkeypatch, n_faces)
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": "Ana"}, headers=auth_headers
        )
        assert resp.status_code == status
        body = resp.json()
        text = body["message"] if status == 200 else body["detail"]
        assert fragment.replace(" (2)", "") in text
        assert _names(client) == (["Ana"] if status == 200 else [])

    def test_two_faces_message_has_count(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _fake_faces(monkeypatch, 2)
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": "Ana"}, headers=auth_headers
        )
        assert "(2)" in resp.json()["detail"]


class TestRegisterNameRules:
    @pytest.mark.parametrize(
        ("name", "fragment"),
        [
            ("   ", "em branco"),
            ("Ana/Bia", "'/'"),
            ("Ana\nBia", "controle"),
            ("Ana\tBia", "controle"),
            ("A" * 101, "100"),
        ],
        ids=["so-espacos", "barra", "quebra-linha", "tab", "longo"],
    )
    def test_invalid_name_returns_422(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
        name: str,
        fragment: str,
    ) -> None:
        _fake_faces(monkeypatch, 1)
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": name}, headers=auth_headers
        )
        assert resp.status_code == 422
        msgs = " ".join(err["msg"] for err in resp.json()["detail"])
        assert fragment in msgs
        assert _names(client) == []

    def test_name_is_stripped_and_nfc(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _fake_faces(monkeypatch, 1)
        nfd = unicodedata.normalize("NFD", "  José  ")
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": nfd}, headers=auth_headers
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == unicodedata.normalize("NFC", "José")
        assert _names(client) == [unicodedata.normalize("NFC", "José")]

    def test_equivalent_unicode_forms_conflict(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _fake_faces(monkeypatch, 1)
        first = client.post(
            _REGISTER,
            json={"image": blank_image_b64, "name": unicodedata.normalize("NFC", "José")},
            headers=auth_headers,
        )
        second = client.post(
            _REGISTER,
            json={"image": blank_image_b64, "name": unicodedata.normalize("NFD", "José")},
            headers=auth_headers,
        )
        assert first.status_code == 200
        assert second.status_code == 409
        assert len(_names(client)) == 1

    def test_legacy_nfd_name_conflicts_with_new_nfc(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        with open(tmp_faces_db, "w", encoding="utf-8") as f:
            json.dump({unicodedata.normalize("NFD", "José"): [0.1] * 128}, f)
        _fake_faces(monkeypatch, 1)
        resp = client.post(
            _REGISTER,
            json={"image": blank_image_b64, "name": unicodedata.normalize("NFC", "José")},
            headers=auth_headers,
        )
        assert resp.status_code == 409


class TestDeleteLegacyName:
    @pytest.mark.parametrize("url_name", ["a/b", "a%2Fb"], ids=["literal", "codificado"])
    def test_delete_name_with_slash(
        self,
        client: TestClient,
        tmp_faces_db: str,
        auth_headers: dict[str, str],
        url_name: str,
    ) -> None:
        with open(tmp_faces_db, "w", encoding="utf-8") as f:
            json.dump({"a/b": [0.1] * 128, "Outro": [0.2] * 128}, f)
        resp = client.delete(f"/api/recognition/registered/{url_name}", headers=auth_headers)
        assert resp.status_code == 200
        assert _names(client) == ["Outro"]


class TestCorruptedDatabase:
    @pytest.fixture
    def corrupted_db(self, tmp_faces_db: str) -> bytes:
        content = b'{"Ana": [0.1, 0.2'
        with open(tmp_faces_db, "wb") as f:
            f.write(content)
        return content

    def _assert_untouched(self, path: str, content: bytes) -> None:
        with open(path, "rb") as f:
            assert f.read() == content

    def test_list_returns_500(
        self, client: TestClient, tmp_faces_db: str, corrupted_db: bytes
    ) -> None:
        resp = client.get(_LIST, headers=_AUTH)
        assert resp.status_code == 500
        assert "não será sobrescrito" in resp.json()["detail"]

    def test_register_does_not_overwrite(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        corrupted_db: bytes,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _fake_faces(monkeypatch, 1)
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": "Bia"}, headers=auth_headers
        )
        assert resp.status_code == 500
        self._assert_untouched(tmp_faces_db, corrupted_db)

    def test_delete_one_does_not_overwrite(
        self,
        client: TestClient,
        tmp_faces_db: str,
        corrupted_db: bytes,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.delete("/api/recognition/registered/Ana", headers=auth_headers)
        assert resp.status_code == 500
        self._assert_untouched(tmp_faces_db, corrupted_db)

    def test_delete_all_does_not_overwrite(
        self,
        client: TestClient,
        tmp_faces_db: str,
        corrupted_db: bytes,
        auth_headers: dict[str, str],
    ) -> None:
        resp = client.delete("/api/recognition/registered", headers=auth_headers)
        assert resp.status_code == 500
        self._assert_untouched(tmp_faces_db, corrupted_db)

    def test_recognize_returns_500(
        self,
        client: TestClient,
        blank_image_b64: str,
        tmp_faces_db: str,
        corrupted_db: bytes,
    ) -> None:
        resp = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH)
        assert resp.status_code == 500


class TestWriteFailure:
    def test_write_failure_returns_500_and_keeps_db(
        self,
        client: TestClient,
        blank_image_b64: str,
        populated_faces_db: str,
        auth_headers: dict[str, str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        import os

        with open(populated_faces_db, "rb") as f:
            original = f.read()
        _fake_faces(monkeypatch, 1)

        def fail_replace(_src: str, _dst: str) -> None:
            raise OSError("disco cheio (simulado)")

        monkeypatch.setattr(os, "replace", fail_replace)
        resp = client.post(
            _REGISTER, json={"image": blank_image_b64, "name": "Bia"}, headers=auth_headers
        )
        assert resp.status_code == 500
        assert "Falha ao gravar" in resp.json()["detail"]
        with open(populated_faces_db, "rb") as f:
            assert f.read() == original


class TestReadAuth:
    """Leitura biométrica (listar nomes, reconhecer) exige a chave, com falha fechada."""

    @pytest.fixture
    def read_calls(self, blank_image_b64: str) -> list[tuple[str, str, dict[str, object] | None]]:
        return [("GET", _LIST, None), ("POST", _RECOGNIZE, {"image": blank_image_b64})]

    def _call(
        self,
        client: TestClient,
        call: tuple[str, str, dict[str, object] | None],
        headers: dict[str, str] | None,
    ) -> int:
        method, url, body = call
        if method == "GET":
            resp = client.get(url, headers=headers)
        else:
            resp = client.post(url, json=body, headers=headers)
        status: int = resp.status_code
        return status

    def test_without_key_returns_401(
        self,
        client: TestClient,
        populated_faces_db: str,
        read_calls: list[tuple[str, str, dict[str, object] | None]],
    ) -> None:
        for call in read_calls:
            assert self._call(client, call, None) == 401, call[1]

    def test_wrong_key_returns_401(
        self,
        client: TestClient,
        populated_faces_db: str,
        read_calls: list[tuple[str, str, dict[str, object] | None]],
    ) -> None:
        for call in read_calls:
            assert self._call(client, call, {"X-API-Key": "chave-errada"}) == 401, call[1]

    def test_without_server_key_returns_503(
        self,
        client: TestClient,
        populated_faces_db: str,
        read_calls: list[tuple[str, str, dict[str, object] | None]],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv("FACEVISION_API_KEY")
        for call in read_calls:
            assert self._call(client, call, _AUTH) == 503, call[1]

    def test_unauthorized_list_has_no_names(
        self, client: TestClient, populated_faces_db: str
    ) -> None:
        resp = client.get(_LIST)
        assert "TestUser" not in resp.text

    def test_with_key_returns_data(
        self, client: TestClient, populated_faces_db: str, blank_image_b64: str
    ) -> None:
        assert _names(client) == ["TestUser"]
        resp = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH)
        assert resp.status_code == 200


class TestAnnotatedLabel:
    def test_label_shows_similarity_not_percent(
        self,
        client: TestClient,
        populated_faces_db: str,
        blank_image_b64: str,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _fake_faces(monkeypatch, 1)

        def fake_distance(
            _known: list[NDArray[np.float64]], _enc: NDArray[np.float64]
        ) -> NDArray[np.float64]:
            return np.array([0.38])

        monkeypatch.setattr(face_recognition, "face_distance", fake_distance)
        texts: list[str] = []
        monkeypatch.setattr(cv2, "putText", lambda _img, text, *_a: texts.append(text))

        resp = client.post(_RECOGNIZE, json={"image": blank_image_b64}, headers=_AUTH)

        assert resp.status_code == 200
        assert resp.json()["recognized"][0]["confidence"] == pytest.approx(0.62)
        assert texts == ["TestUser (sim. 0.62)"]
