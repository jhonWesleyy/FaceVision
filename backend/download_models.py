"""Script para baixar o modelo shape_predictor_68_face_landmarks.dat do dlib.

Execute uma vez antes de iniciar o servidor:
    uv run python download_models.py
"""

from __future__ import annotations

import bz2
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

MODEL_DIR = Path(__file__).parent / "models"
MODEL_NAME = "shape_predictor_68_face_landmarks.dat"
MODEL_PATH = MODEL_DIR / MODEL_NAME
# Alternativa (mesmo arquivo):
# https://github.com/davisking/dlib-models/raw/master/shape_predictor_68_face_landmarks.dat.bz2
MODEL_URL = "https://dlib.net/files/shape_predictor_68_face_landmarks.dat.bz2"
# SHA-256 do .bz2 (64.040.097 bytes), conferido em 2026-10-21: idêntico nos downloads
# HTTPS de dlib.net e de github.com/davisking/dlib-models.
MODEL_SHA256 = "7d6637b8f34ddb0c1363e09a4628acb34314019ec3566fd66b80c04dda6980f5"

_CHUNK = 1 << 20  # 1 MB


def _progress(block_num: int, block_size: int, total_size: int) -> None:
    downloaded = block_num * block_size
    if total_size > 0:
        pct = min(downloaded / total_size * 100, 100)
        bar = "█" * int(pct // 5) + "░" * (20 - int(pct // 5))
        sys.stdout.write(f"\r  [{bar}] {pct:.1f}%")
        sys.stdout.flush()


def _sha256(path: Path) -> str:
    """Calcula o SHA-256 de um arquivo lendo em blocos."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(_CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def download(
    url: str = MODEL_URL,
    expected_sha256: str = MODEL_SHA256,
    dest: Path = MODEL_PATH,
) -> None:
    """Baixa o modelo, confere o SHA-256 e só então descompacta.

    Em qualquer falha apaga o .bz2 e o .dat parcial e encerra com código 1.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        print(f"✓ Modelo já existe em: {dest}")
        return

    bz2_path = dest.with_name(dest.name + ".bz2")
    print(f"⬇ Baixando modelo de {url} ...")

    try:
        urllib.request.urlretrieve(url, bz2_path, _progress)
        print("\n✓ Download concluído. Verificando SHA-256...")

        actual = _sha256(bz2_path)
        if actual != expected_sha256:
            raise ValueError(f"SHA-256 não confere (esperado {expected_sha256}, obtido {actual}).")

        print("✓ SHA-256 confere. Descompactando...")
        with bz2.open(bz2_path, "rb") as f_in, dest.open("wb") as f_out:
            shutil.copyfileobj(f_in, f_out, _CHUNK)

        print(f"✓ Modelo salvo em: {dest}")

    except Exception as exc:
        dest.unlink(missing_ok=True)
        print(f"\n✗ Erro: {exc}")
        print(f"  Baixe manualmente: {url}")
        sys.exit(1)

    finally:
        bz2_path.unlink(missing_ok=True)


if __name__ == "__main__":
    download()
