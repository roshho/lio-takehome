FROM python:3.12-alpine

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

RUN apk upgrade --no-cache

WORKDIR /app

# Install dependencies first for better layer caching
COPY pyproject.toml ./
# pip is dropped afterwards: nothing needs it at runtime and its bundled metadata trips scanners.
RUN pip install --upgrade pip 'setuptools>=78.1.1' && pip install . && pip uninstall -y pip

# Copy application code
COPY . .

# Apply schema migrations, seed reference data (both idempotent), then serve
CMD ["sh", "-c", "alembic upgrade head && python -m app.seed && uvicorn app.main:app --host 0.0.0.0 --port 7200"]

EXPOSE 7200
