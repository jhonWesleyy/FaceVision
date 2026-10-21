# ── FaceVision Backend — comandos de desenvolvimento ──────────────────────────
# Requer: uv instalado (curl -LsSf https://astral.sh/uv/install.sh | sh)

.PHONY: install install-full run lint format typecheck test test-cov check models clean

# Instala dependências de produção + grupo dev (sem deepface/TensorFlow)
install:
	uv sync

# Instala também o extra de expressões (deepface + TensorFlow, pesado)
install-full:
	uv sync --extra expressions

# Inicia o servidor de desenvolvimento (só localhost; acesso externo via proxy do Vite).
# Carrega backend/.env se existir (ver .env.example).
run:
	uv run uvicorn main:app --host 127.0.0.1 --port 8000 --reload $(if $(wildcard .env),--env-file .env,)

# Linting com ruff
lint:
	uv run ruff check .

# Formata o código com ruff
format:
	uv run ruff format .
	uv run ruff check --fix .

# Verifica tipos com mypy
typecheck:
	uv run mypy .

# Roda todos os testes
test:
	uv run pytest tests/ -v

# Testes com cobertura
test-cov:
	uv run pytest tests/ -v --cov=. --cov-report=term-missing --cov-report=html

# Roda lint + typecheck + testes (pipeline de CI)
check: lint typecheck test

# Baixa o modelo de landmarks do dlib
models:
	uv run python download_models.py

# Remove arquivos gerados
clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .mypy_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .ruff_cache -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name htmlcov -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete
