# Mesma versão do uv_build exigida no pyproject.toml
FROM ghcr.io/astral-sh/uv:0.8.22 AS uv

FROM python:3.12.16-slim-trixie

# DISABLE_SAFETENSORS_CONVERSION: sem ela, o transformers baixa os pesos do bge-m3 duas vezes (.bin e
# depois, em segundo plano, o .safetensors do PR de conversão).
ENV PATH=/app/.venv/bin:$PATH \
    DISABLE_SAFETENSORS_CONVERSION=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data /home/app/.cache/huggingface \
    && chown -R app:app /app/data /home/app

# Só as dependências: mudar o código não refaz esta camada. uv e cache vêm por mount, fora da imagem.
COPY pyproject.toml uv.lock ./
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Instalação editável: o código acha sql/ a partir de /app/src.
COPY sql/ sql/
COPY src/ src/
RUN --mount=from=uv,source=/uv,target=/bin/uv \
    --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --start-period=60s --start-interval=2s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/saude', timeout=4)"]

CMD ["uvicorn", "projeto_b.api:app", "--host", "0.0.0.0", "--port", "8000"]
