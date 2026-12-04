# The platform's API service (ADR 0003). Stage 16, simulated engagement; synthetic personal data.
#   docker compose up -d        (see docker-compose.yml; needs .env)
# The two open models are downloaded by FastEmbed on first use into /app/models (a volume), never baked in.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    KP_MODEL_DIR=/app/models

WORKDIR /app
COPY requirements.txt requirements-platform.txt ./
RUN pip install -r requirements-platform.txt

COPY src/ src/
COPY config/ config/
COPY db/ db/
COPY schemas/ schemas/
ENV PYTHONPATH=/app/src

RUN useradd --create-home --uid 10001 kp && mkdir -p /app/models && chown kp /app/models
USER kp
EXPOSE 8000
CMD ["uvicorn", "kplatform.api:app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000"]
