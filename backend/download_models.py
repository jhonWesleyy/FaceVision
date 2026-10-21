"""Script para baixar o modelo shape_predictor_68_face_landmarks.dat do dlib.

Execute uma vez antes de iniciar o servidor:
    uv run python download_models.py
"""

from __future__ import annotations

import bz2
import os
import sys
import urllib.request
from pathlib import Path

MODEL_DIR = Path(__file__).parent / "models"
MODEL_NAME = "shape_predictor_68_face_landmarks.dat"
MODEL_PATH = MODEL_DIR / MODEL_NAME
MODEL_URL = "http://dlib.net/files/shape_predictor_68_face_landmarks.dat.bz2"


def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(downloaded / total_size * 100, 100)
        bar = "█" * int(pct // 5) + "░" * (20 - int(pct // 5))
        sys.stdout.write(f"\r  [{bar}] {pct:.1f}%")
        sys.stdout.flush()


def download() -> None:
    """Baixa e descompacta o modelo do dlib."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    if MODEL_PATH.exists():
        print(f"✓ Modelo já existe em: {MODEL_PATH}")
        return

    bz2_path = Path(str(MODEL_PATH) + ".bz2")
    print(f"⬇ Baixando modelo de {MODEL_URL} ...")

    try:
        urllib.request.urlretrieve(MODEL_URL, bz2_path, _progress)
        print("\n✓ Download concluído. Descompactando...")

        with bz2.open(bz2_path, "rb") as f_in, MODEL_PATH.open("wb") as f_out:
            f_out.write(f_in.read())

        bz2_path.unlink()
        print(f"✓ Modelo salvo em: {MODEL_PATH}")

    except Exception as exc:
        print(f"\n✗ Erro: {exc}")
        print(f"  Baixe manualmente: {MODEL_URL}")
        sys.exit(1)


if __name__ == "__main__":
    download()
