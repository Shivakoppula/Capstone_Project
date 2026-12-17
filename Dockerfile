FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS dependencies

WORKDIR /build

COPY requirements.txt .
COPY docker-wheelhouse /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels --prefix=/install -r requirements.txt

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY --from=dependencies /install /usr/local

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

RUN useradd --uid 10001 --create-home appuser \
    && mkdir -p /var/lib/netpulse \
    && chown -R appuser:appuser /app /var/lib/netpulse
USER 10001:10001

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]