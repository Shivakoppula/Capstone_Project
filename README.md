# NetPulse

NetPulse is a modular-monolith FastAPI API for registering devices, updating their status, and recording offline-transition alerts. It includes isolated in-memory storage and an optional MySQL repository using SQLAlchemy.

The in-memory repository is used by default, so device and alert data reset whenever the application restarts. Set `NETPULSE_REPOSITORY=mysql` to select MySQL persistence.

## Run

Create and activate a virtual environment, then install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Start the API from this project directory:

```bash
uvicorn app.main:app --reload
```

Interactive API documentation is available at <http://127.0.0.1:8000/docs>; the OpenAPI schema is at <http://127.0.0.1:8000/openapi.json>.

## Test

```bash
python -m pytest -q
```

## MySQL and migrations

Copy `.env.example` to `.env`, set the MySQL connection values, create the database and user, then apply migrations:

```bash
alembic upgrade head
alembic current
NETPULSE_REPOSITORY=mysql uvicorn app.main:app --reload
```

The migration history includes an initial `devices` and `alerts` schema and a later optional `devices.location` column:

```bash
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
alembic downgrade -1
alembic upgrade head
```

## Architecture

- Routes validate HTTP requests and translate service errors into HTTP responses.
- The service owns registration, lookup, and online-to-offline transition rules.
- The repository owns device and alert storage. Its protocol allows a later database repository to replace the in-memory implementation without moving business rules into the HTTP layer.
- The event function creates and stores an alert only through the repository interface.

The app is a modular monolith: its layers are separated in one Python application and run as one deployable process.