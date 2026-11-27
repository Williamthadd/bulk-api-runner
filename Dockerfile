# Bulk API Runner - the app image. Start everything with `docker compose up -d --build`.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# dependencies first, so code changes do not reinstall them
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# run as a normal user; /app/data (uploads + encryption key) is mounted from ./data by docker compose
RUN useradd --uid 1000 --create-home app && mkdir -p /app/data && chown app:app /app/data
USER app

# listen on the container network; compose publishes the port on 127.0.0.1 only
ENV APP_BIND_HOST=0.0.0.0 \
    BULK_RUNNER_DATA_DIR=/app/data

EXPOSE 8765
CMD ["python", "run.py"]
