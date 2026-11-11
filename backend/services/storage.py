"""Persistência de embeddings faciais em JSON.

Modelo de execução suportado: **um único processo** uvicorn (o que ``make run`` faz).
As rotas são ``def`` síncronas e rodam no threadpool; um ``threading.Lock`` de módulo
coordena a sequência carregar → alterar → gravar (``edit_known_faces``). Vários workers
(``--workers N``) **não** são suportados: a trava não vale entre processos.

A gravação é atômica: arquivo temporário no mesmo diretório, ``flush`` + ``os.fsync`` e
``os.replace`` só no final. Um banco inválido ou corrompido nunca é sobrescrito: a leitura
levanta ``FacesDatabaseError`` e quem chama decide como responder.

Os logs trazem só caminho, tipo do erro e posição da entrada — nunca nomes ou vetores.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from collections.abc import Generator

logger = logging.getLogger(__name__)

# Caminho padrão — pode ser sobrescrito em testes via monkeypatch
KNOWN_FACES_PATH: str = str(Path(__file__).parent.parent / "data" / "known_faces.json")

# Dimensão do embedding gerado pelo face_recognition (dlib)
ENCODING_DIM = 128

# Tipo de embedding: vetor de 128 floats gerado pelo face_recognition
FaceEncoding = NDArray[np.float64]

# Coordena carregar → alterar → gravar dentro do processo
_LOCK = threading.Lock()


class FacesDatabaseError(Exception):
    """Banco de rostos ilegível ou com conteúdo inválido (nunca é sobrescrito)."""


class FacesDatabaseWriteError(FacesDatabaseError):
    """Falha ao gravar o banco de rostos (o arquivo anterior é preservado)."""


def _invalid(target: str, reason: str) -> FacesDatabaseError:
    logger.error("Banco de rostos inválido em %s: %s", target, reason)
    return FacesDatabaseError(reason)


def _parse_encoding(raw: object) -> FaceEncoding | None:
    """Converte um valor do JSON em embedding válido, ou None se inválido."""
    if not isinstance(raw, list) or len(raw) != ENCODING_DIM:
        return None
    if not all(isinstance(v, int | float) and not isinstance(v, bool) for v in raw):
        return None
    enc = np.asarray(raw, dtype=np.float64)
    if not bool(np.isfinite(enc).all()):
        return None
    return enc


def _is_valid_encoding(enc: FaceEncoding) -> bool:
    return enc.shape == (ENCODING_DIM,) and bool(np.isfinite(enc).all())


def load_known_faces(path: str | None = None) -> dict[str, FaceEncoding]:
    """Carrega e valida os encodings registrados do arquivo JSON.

    Nomes legados (cadastrados antes das regras atuais, ex.: com ``/``) são aceitos
    como estão; só o cadastro novo aplica a validação de nome.

    Args:
        path: Caminho opcional para o arquivo JSON (usa o padrão se None).

    Returns:
        Dicionário {nome: encoding numpy}; vazio se o arquivo não existir.

    Raises:
        FacesDatabaseError: arquivo ilegível, JSON inválido ou entrada inválida.
    """
    target = path or KNOWN_FACES_PATH

    try:
        with open(target, encoding="utf-8") as f:
            raw: object = json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as exc:
        raise _invalid(target, f"JSON inválido (linha {exc.lineno}, coluna {exc.colno})") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise _invalid(target, f"falha de leitura ({type(exc).__name__})") from exc

    if not isinstance(raw, dict):
        raise _invalid(target, "a raiz do JSON não é um objeto")

    faces: dict[str, FaceEncoding] = {}
    for index, (name, value) in enumerate(raw.items(), start=1):
        if not isinstance(name, str) or not name:
            raise _invalid(target, f"entrada nº {index}: nome vazio")
        enc = _parse_encoding(value)
        if enc is None:
            raise _invalid(
                target,
                f"entrada nº {index}: embedding deve ter {ENCODING_DIM} números finitos",
            )
        faces[name] = enc

    return faces


def _fsync_dir(directory: str) -> None:
    """Sincroniza o diretório para tornar o ``os.replace`` durável (melhor esforço)."""
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError as exc:
        logger.warning("fsync do diretório %s falhou (%s)", directory, type(exc).__name__)
    finally:
        os.close(fd)


def save_known_faces(faces: dict[str, FaceEncoding], path: str | None = None) -> None:
    """Persiste os encodings no arquivo JSON de forma atômica.

    Args:
        faces: Dicionário {nome: encoding numpy}.
        path: Caminho opcional para o arquivo JSON (usa o padrão se None).

    Raises:
        ValueError: algum encoding não tem 128 valores finitos (erro de programação).
        FacesDatabaseWriteError: falha de E/S; o arquivo anterior fica intacto.
    """
    target = path or KNOWN_FACES_PATH
    directory = os.path.dirname(os.path.abspath(target))

    serializable: dict[str, list[float]] = {}
    for index, (name, enc) in enumerate(faces.items(), start=1):
        if not _is_valid_encoding(enc):
            raise ValueError(f"Entrada nº {index}: embedding inválido para gravação.")
        serializable[name] = [float(v) for v in enc.tolist()]

    tmp_name: str | None = None
    try:
        os.makedirs(directory, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=directory,
            prefix=".known_faces.",
            suffix=".tmp",
            delete=False,
        ) as tmp:
            tmp_name = tmp.name
            json.dump(serializable, tmp, ensure_ascii=False, indent=2, allow_nan=False)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_name, target)
        tmp_name = None
    except (OSError, ValueError, TypeError) as exc:
        logger.error("Falha ao gravar o banco de rostos em %s (%s)", target, type(exc).__name__)
        raise FacesDatabaseWriteError("falha ao gravar o banco de rostos") from exc
    finally:
        if tmp_name is not None:
            try:
                os.unlink(tmp_name)
            except OSError:
                logger.warning("Não foi possível remover o temporário %s", tmp_name)

    _fsync_dir(directory)


@contextmanager
def edit_known_faces(path: str | None = None) -> Generator[dict[str, FaceEncoding], None, None]:
    """Carrega, entrega para alteração e grava o banco sob a trava do processo.

    Se o bloco ``with`` levantar exceção (ex.: HTTPException 409), nada é gravado.
    Um banco inválido levanta ``FacesDatabaseError`` antes do bloco e nunca é sobrescrito.

    Args:
        path: Caminho opcional para o arquivo JSON (usa o padrão se None).

    Yields:
        Dicionário mutável {nome: encoding}.
    """
    with _LOCK:
        faces = load_known_faces(path)
        yield faces
        save_known_faces(faces, path)
