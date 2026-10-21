"""Persistência simples de embeddings faciais em JSON."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

# Caminho padrão — pode ser sobrescrito em testes via monkeypatch
KNOWN_FACES_PATH: str = str(Path(__file__).parent.parent / "data" / "known_faces.json")

# Tipo de embedding: vetor de 128 floats gerado pelo face_recognition
FaceEncoding = NDArray[np.float64]


def _ensure_dir(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)


def load_known_faces(path: str | None = None) -> dict[str, FaceEncoding]:
    """Carrega os encodings registrados do arquivo JSON.

    Args:
        path: Caminho opcional para o arquivo JSON (usa o padrão se None).

    Returns:
        Dicionário {nome: encoding numpy}.
    """
    target = path or KNOWN_FACES_PATH

    if not os.path.exists(target):
        return {}

    with open(target) as f:
        raw: dict[str, list[float]] = json.load(f)

    return {name: np.array(enc, dtype=np.float64) for name, enc in raw.items()}


def save_known_faces(faces: dict[str, FaceEncoding], path: str | None = None) -> None:
    """Persiste os encodings no arquivo JSON.

    Args:
        faces: Dicionário {nome: encoding numpy}.
        path: Caminho opcional para o arquivo JSON (usa o padrão se None).
    """
    target = path or KNOWN_FACES_PATH
    _ensure_dir(target)

    serializable: dict[str, list[float]] = {
        name: enc.tolist() for name, enc in faces.items()
    }

    with open(target, "w") as f:
        json.dump(serializable, f, ensure_ascii=False, indent=2)
