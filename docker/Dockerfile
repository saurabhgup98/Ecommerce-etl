FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config

RUN pip install --no-cache-dir -e ".[dev]"

# Default: show CLI; override in compose or `docker run ... etl-demo demo`
CMD ["etl-demo", "version"]
