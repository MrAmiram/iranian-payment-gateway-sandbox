FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY ipgs ./ipgs
RUN pip install --no-cache-dir .

RUN mkdir -p /app/data

EXPOSE 8200

CMD ["uvicorn", "ipgs.main:app", "--host", "0.0.0.0", "--port", "8200"]
