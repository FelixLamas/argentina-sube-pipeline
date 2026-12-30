FROM python:3.13-slim

# 1. Traer binario oficial de uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/

WORKDIR /app

# 2. Copiar solo definición de dependencias primero (aprovecha la caché de capas)
COPY pyproject.toml .python-version uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# 3. Agregar el .venv del contenedor al PATH para invocar "python" directo
ENV PATH="/app/.venv/bin:$PATH"

# 4. Copiar tu código al final (cambia seguido sin invalidar la capa de dependencias)
COPY src/ ./src/

# 5. Recibir los flags de click directo desde docker run
ENTRYPOINT ["python", "src/ingest.py"]