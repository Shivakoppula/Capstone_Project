# NetPulse

NetPulse is a modular-monolith FastAPI API for registering devices, updating their status, and recording offline-transition alerts. It includes isolated in-memory storage and optional MongoDB and MySQL repositories.

The in-memory repository is used by default, so device and alert data reset whenever the application restarts. Set `NETPULSE_REPOSITORY=mongodb` for MongoDB persistence or `NETPULSE_REPOSITORY=mysql` for MySQL persistence.

The React + Vite dashboard lives in [`UI_React/`](./UI_React). The API remains in this repository root under `app/`.
The full-stack version is tracked in [`VERSION`](./VERSION) and the frontend package metadata.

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

FastAPI builds `/openapi.json` from the route declarations, request/response models, status codes, and documented error responses. Swagger UI at `/docs` renders that schema, including the request examples declared by the Pydantic models.

## React dashboard

The Vite development server runs on port 5173. FastAPI allows the local Vite origins `http://localhost:5173` and `http://127.0.0.1:5173` through CORS.

```bash
cd UI_React
npm install
cp .env.example .env
npm run dev
```

`UI_React/.env.example` configures `VITE_API_BASE_URL` for the local API. The dashboard checks `/health`, lists and registers devices, changes device status, and displays alerts. Components and all API requests are kept under `UI_React/src/`.

Build and lint the frontend with:

```bash
cd UI_React
npm run build
npm run lint
```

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

## MongoDB

Set `MONGODB_URI`, `MONGODB_DB_NAME`, `DEVICES_COLLECTION`, and `ALERTS_COLLECTION` in `.env` (see `.env.example`), then select the backend:

```bash
NETPULSE_REPOSITORY=mongodb uvicorn app.main:app --reload
```

MongoDB must be reachable at startup. The application creates the unique `devices.device_id` index and lookup indexes on `alerts.device_id` and `alerts.timestamp` before serving requests. To initialize and inspect them manually:

```bash
python -c "from app.db.mongo import get_db, close_mongo_client; from app.db.collections import ensure_indexes; db = get_db(); ensure_indexes(db); print(db.list_collection_names(), db.devices.index_information()); close_mongo_client()"
```

The device document's `location` field is optional. Documents created before the field existed are returned with `location: null`. MongoDB's internal `_id` is not part of API responses.

## Latest Verification (2026-11-30)

`./.venv/bin/python -m pytest -q` completed with 13 passing tests and one third-party deprecation warning. `cd UI_React && npm run build` and `npm run lint` passed. A local browser/API smoke test verified health, CORS preflight, device registration and listing, status updates, and alert display. MongoDB repository and startup behavior is covered with isolated fake collections; live MongoDB/MySQL persistence still requires verification against running database servers.

## Architecture

- Routes validate HTTP requests and translate service errors into HTTP responses.
- The service owns registration, lookup, and online-to-offline transition rules.
- The repository owns device and alert storage. Its protocol allows a later database repository to replace the in-memory implementation without moving business rules into the HTTP layer.
- The event function creates and stores an alert only through the repository interface.
- The MongoDB repository uses the same protocol as the in-memory repository; selection changes persistence without changing service rules or routes.

The app is a modular monolith: its layers are separated in one Python application and run as one deployable process.