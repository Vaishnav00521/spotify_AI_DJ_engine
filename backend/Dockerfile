FROM python:3.12.16-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    RUFF_CACHE_DIR=/tmp/ruff_cache \
    COVERAGE_FILE=/tmp/.coverage \
    PYTEST_ADDOPTS="-o cache_dir=/tmp/pytest_cache"

WORKDIR /app
ARG EXTRAS=dev,audio
COPY pyproject.toml requirements.lock ./
RUN pip install pip==26.3.1 && mkdir app && touch app/__init__.py && pip install -c requirements.lock -e ".[${EXTRAS}]"
RUN useradd --create-home --uid 10001 app && mkdir -p /app/media && chown -R app:app /app
COPY --chown=app:app . .

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=4)"]
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port 8000 --workers 1 --ws-max-size 32768"]
