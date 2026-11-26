"""Testes de integração — POST /api/tracking/landmarks"""

from __future__ import annotations

import base64
import logging
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, Never

import cv2
import numpy as np

from routers import tracking
from routers.tracking import (
    STATUS_DLIB_MISSING,
    STATUS_MODEL_FAILED,
    STATUS_MODEL_MISSING,
    LandmarksState,
    _head_pose_from_points,
    load_landmarks,
)

if TYPE_CHECKING:
    from pathlib import Path

    import pytest
    from fastapi.testclient import TestClient
    from numpy.typing import NDArray

    from models.schemas import HeadPose

_URL = "/api/tracking/landmarks"


class TestTrackingEndpoint:
    def test_blank_returns_200(self, client: TestClient, blank_image_b64: str) -> None:
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200

    def test_response_schema(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert isinstance(data["landmarks_available"], bool)
        assert isinstance(data["faces"], list)
        assert isinstance(data["annotated_image"], str)

    def test_blank_no_faces(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["faces"] == []

    def test_annotated_is_valid_base64(self, client: TestClient, blank_image_b64: str) -> None:
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert len(base64.b64decode(data["annotated_image"])) > 0

    def test_accepts_data_url(self, client: TestClient, blank_image_data_url: str) -> None:
        resp = client.post(_URL, json={"image": blank_image_data_url})
        assert resp.status_code == 200

    def test_invalid_image_returns_400(self, client: TestClient) -> None:
        resp = client.post(_URL, json={"image": "nao_e_base64!!!!"})
        assert resp.status_code == 400

    def test_missing_field_returns_422(self, client: TestClient) -> None:
        resp = client.post(_URL, json={})
        assert resp.status_code == 422

    def test_get_not_allowed(self, client: TestClient) -> None:
        resp = client.get(_URL)
        assert resp.status_code == 405


# ── Geometria da pose (sem fotos: pontos 2D gerados por projeção) ────────────
#
# Rosto sintético definido AQUI, em mm, já na convenção da câmera do OpenCV:
# X para a direita da imagem, Y para baixo, Z para longe da câmera. A pessoa olha
# para a câmera e a imagem não é espelhada, então o olho DIREITO dela (landmark 36)
# aparece à ESQUERDA da imagem (X < 0). Nariz na origem; queixo abaixo dele (Y > 0)
# e mais longe da câmera (Z > 0); olhos acima (Y < 0) e mais fundos que o nariz.
# Não reutiliza _MODEL_POINTS_3D de propósito (ver PLANO-IMPLEMENTACAO.md, B2).
_SYNTH_FACE = np.array(
    [
        (0.0, 0.0, 0.0),  # ponta do nariz (30)
        (0.0, 65.0, 12.0),  # queixo (8)
        (-44.0, -35.0, 28.0),  # canto externo do olho direito da pessoa (36)
        (44.0, -35.0, 28.0),  # canto externo do olho esquerdo da pessoa (45)
        (-29.0, 31.0, 24.0),  # canto da boca, lado direito da pessoa (48)
        (29.0, 31.0, 24.0),  # canto da boca, lado esquerdo da pessoa (54)
    ],
    dtype=np.float64,
)
_W, _H = 640, 480
_DIST_MM = 600.0
_TOL_DEG = 5.0


def _rotated(axis: tuple[float, float, float], degrees: float) -> NDArray[np.float64]:
    """Rosto girado em torno do nariz (eixo da câmera) e posto a 600 mm da lente."""
    rvec = np.array(axis, dtype=np.float64) * np.radians(degrees)
    rot, _ = cv2.Rodrigues(rvec)
    pts: NDArray[np.float64] = (_SYNTH_FACE @ rot.T) + np.array([0.0, 0.0, _DIST_MM])
    return pts


def _project(points_cam: NDArray[np.float64]) -> NDArray[np.float64]:
    """Projeta pontos já no referencial da câmera (sem rotação/translação extra)."""
    camera = np.array([[_W, 0.0, _W / 2], [0.0, _W, _H / 2], [0.0, 0.0, 1.0]])
    pts2d, _ = cv2.projectPoints(points_cam, np.zeros(3), np.zeros(3), camera, np.zeros((4, 1)))
    out: NDArray[np.float64] = pts2d.reshape(-1, 2).astype(np.float64)
    return out


def _pose(points_cam: NDArray[np.float64]) -> HeadPose:
    pose = _head_pose_from_points(_project(points_cam), (_H, _W))
    assert pose is not None
    return pose


_X_AXIS = (1.0, 0.0, 0.0)
_Y_AXIS = (0.0, 1.0, 0.0)
_Z_AXIS = (0.0, 0.0, 1.0)


class TestHeadPoseGeometry:
    def test_frontal(self) -> None:
        pose = _pose(_rotated(_X_AXIS, 0.0))
        assert abs(pose.pitch) < _TOL_DEG
        assert abs(pose.yaw) < _TOL_DEG
        assert abs(pose.roll) < _TOL_DEG
        assert pose.direction == "Frente"

    def test_nariz_para_baixo_queixo_se_afastando(self) -> None:
        pts = _rotated(_X_AXIS, 20.0)
        # Movimento físico: o queixo fica mais longe da câmera que no rosto frontal,
        # ou seja, o nariz aponta para baixo e a pessoa olha para baixo.
        assert pts[1, 2] > _rotated(_X_AXIS, 0.0)[1, 2]
        pose = _pose(pts)
        assert abs(pose.pitch + 20.0) < _TOL_DEG
        assert abs(pose.yaw) < _TOL_DEG
        assert pose.direction == "Olhando para baixo"

    def test_nariz_para_cima_queixo_se_aproximando(self) -> None:
        pts = _rotated(_X_AXIS, -20.0)
        # Movimento físico: o queixo se aproxima da câmera; o nariz aponta para cima.
        assert pts[1, 2] < _rotated(_X_AXIS, 0.0)[1, 2]
        pose = _pose(pts)
        assert abs(pose.pitch - 20.0) < _TOL_DEG
        assert abs(pose.yaw) < _TOL_DEG
        assert pose.direction == "Olhando para cima"

    def test_vira_para_a_direita_da_pessoa(self) -> None:
        pts = _rotated(_Y_AXIS, 25.0)
        # Movimento físico: o nariz vai para a esquerda da imagem em relação aos olhos,
        # ou seja, a pessoa virou para a direita DELA.
        img = _project(pts)
        assert img[0, 0] < (img[2, 0] + img[3, 0]) / 2 - 5
        pose = _pose(pts)
        assert abs(pose.yaw - 25.0) < _TOL_DEG
        assert abs(pose.pitch) < _TOL_DEG
        assert pose.direction == "Virado para direita"

    def test_vira_para_a_esquerda_da_pessoa(self) -> None:
        pts = _rotated(_Y_AXIS, -25.0)
        img = _project(pts)
        assert img[0, 0] > (img[2, 0] + img[3, 0]) / 2 + 5
        pose = _pose(pts)
        assert abs(pose.yaw + 25.0) < _TOL_DEG
        assert abs(pose.pitch) < _TOL_DEG
        assert pose.direction == "Virado para esquerda"

    def test_roll_puro_continua_frente(self) -> None:
        pts = _rotated(_Z_AXIS, 25.0)
        # Movimento físico: o olho à direita da imagem desce (giro horário na imagem).
        img = _project(pts)
        assert img[3, 1] > img[2, 1] + 5
        pose = _pose(pts)
        assert abs(pose.roll - 25.0) < _TOL_DEG
        assert abs(pose.pitch) < _TOL_DEG
        assert abs(pose.yaw) < _TOL_DEG
        assert pose.direction == "Frente"


# ── Inicialização do dlib (sem depender do .dat local) ───────────────────────


def _fake_model(tmp_path: Path) -> str:
    """Arquivo qualquer no lugar do modelo (o dlib falso não o lê)."""
    model = tmp_path / "modelo_falso.dat"
    model.write_bytes(b"nao e um modelo")
    return str(model)


def _raise_runtime(path: str) -> object:
    raise RuntimeError(f"Unable to open {path}")


class TestLoadLandmarks:
    def test_dlib_nao_instalado(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        monkeypatch.setitem(sys.modules, "dlib", None)  # import passa a lançar ImportError
        with caplog.at_level(logging.WARNING, logger="routers.tracking"):
            state = load_landmarks("/qualquer/caminho.dat")
        assert not state.available
        assert state.status == STATUS_DLIB_MISSING
        assert "dlib não está instalado" in caplog.text

    def test_modelo_ausente(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        fake = SimpleNamespace(
            get_frontal_face_detector=lambda: object(), shape_predictor=lambda _p: object()
        )
        monkeypatch.setitem(sys.modules, "dlib", fake)
        missing = str(tmp_path / "nao_existe.dat")
        with caplog.at_level(logging.WARNING, logger="routers.tracking"):
            state = load_landmarks(missing)
        assert not state.available
        assert state.status == STATUS_MODEL_MISSING
        assert "make models" in caplog.text
        assert str(tmp_path) not in caplog.text
        assert str(tmp_path) not in (state.status or "")

    def test_falha_ao_carregar_modelo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        fake = SimpleNamespace(
            get_frontal_face_detector=lambda: object(), shape_predictor=_raise_runtime
        )
        monkeypatch.setitem(sys.modules, "dlib", fake)
        with caplog.at_level(logging.WARNING, logger="routers.tracking"):
            state = load_landmarks(_fake_model(tmp_path))
        assert not state.available
        assert state.status == STATUS_MODEL_FAILED
        assert "RuntimeError" in caplog.text
        # A mensagem do dlib traz o caminho; o log só pode ter o tipo da exceção.
        assert str(tmp_path) not in caplog.text

    def test_sucesso(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        fake = SimpleNamespace(
            get_frontal_face_detector=lambda: object(), shape_predictor=lambda _p: object()
        )
        monkeypatch.setitem(sys.modules, "dlib", fake)
        state = load_landmarks(_fake_model(tmp_path))
        assert state.available
        assert state.status is None


class _NoFacesDetector:
    def __call__(self, image: NDArray[np.uint8], upsample: int, /) -> list[Never]:
        return []


class _UnusedPredictor:
    def __call__(self, image: NDArray[np.uint8], rect: object, /) -> Never:
        raise AssertionError("sem rostos, o preditor não deve ser chamado")


class TestTrackingFallback:
    def test_sem_landmarks_usa_fallback_e_explica(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            tracking, "_LANDMARKS", LandmarksState(None, None, STATUS_MODEL_MISSING)
        )
        monkeypatch.setattr("face_recognition.face_locations", lambda _img: [(20, 120, 140, 40)])
        resp = client.post(_URL, json={"image": blank_image_b64})
        assert resp.status_code == 200
        data = resp.json()
        assert data["landmarks_available"] is False
        assert data["landmarks_status"] == STATUS_MODEL_MISSING
        assert len(data["faces"]) == 1
        face = data["faces"][0]
        assert face["landmarks"] == []
        assert face["head_pose"] is None
        assert face["box"] == {"top": 20, "right": 120, "bottom": 140, "left": 40}

    def test_disponivel_sem_status(
        self, client: TestClient, blank_image_b64: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            tracking, "_LANDMARKS", LandmarksState(_NoFacesDetector(), _UnusedPredictor(), None)
        )
        data = client.post(_URL, json={"image": blank_image_b64}).json()
        assert data["landmarks_available"] is True
        assert data["landmarks_status"] is None
