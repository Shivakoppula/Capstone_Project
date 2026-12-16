# NetPulse

## Workflow Chart

```mermaid
flowchart TD
    A[User opens React dashboard] --> B[App loads Devices or Alerts page]
    B --> C{Selected view}

    C -->|Devices| D[GET /api/devices]
    C -->|Alerts| E[GET /api/alerts]

    D --> F[Vite proxy removes /api prefix]
    E --> F
    F --> G[FastAPI route in app/routes/devices.py]
    G --> H{Repository mode}

    H -->|No database| I[In-memory repository]
    H -->|MongoDB| J[MongoDB repository]
    H -->|MySQL or SQLite| K[MySQL repository]

    I --> L[DeviceService applies business rules]
    J --> L
    K --> L
    L --> M[Repository reads or writes devices and alerts]
    M --> N[Pydantic response model]
    N --> O[FastAPI HTTP response]
    O --> P[Vite /api proxy]
    P --> Q[React state updates dashboard]

    R[User registers device] --> S[POST /api/devices]
    S --> F
    S --> T[Validate DeviceCreate]
    T --> U{device_id already exists?}
    U -->|Yes| V[409 Device already exists]
    U -->|No| W[Repository stores device]
    W --> D

    X[User changes device status] --> Y[PATCH /api/devices/:id/status]
    Y --> F
    Y --> Z[Validate StatusUpdate]
    Z --> AA[Find current device]
    AA --> AB{Device found?}
    AB -->|No| AC[404 Device not found]
    AB -->|Yes| AD[Update device status]
    AD --> AE{online to offline?}
    AE -->|Yes| AF[Create offline-transition alert]
    AF --> AG[Save alert in repository]
    AG --> AH[Updated device response]
    AE -->|No| AH
    AH --> Q

    AI[Application startup] --> AJ{NETPULSE_REPOSITORY and DATABASE_URL}
    AJ -->|No database URL| I
    AJ -->|MongoDB URL| J
    AJ -->|MySQL or SQLite URL| K
```

The dashboard uses the React components in `UI_React/src/components/`, sends JSON requests through `UI_React/src/api/netpulse.ts`, and reaches FastAPI through the `/api` proxy. FastAPI routes validate requests, translate service exceptions into HTTP errors, and delegate business operations to `DeviceService`. The service coordinates devices and alerts through the repository protocol; startup selects in-memory, MongoDB, or SQL persistence. An `online` to `offline` transition creates a timestamped alert automatically.

NetPulse is a modular-monolith FastAPI API for registering devices, updating their status, and recording offline-transition alerts. It includes isolated in-memory storage and optional MongoDB and MySQL repositories.

The in-memory repository is used when neither `DATABASE_URL` nor `NETPULSE_REPOSITORY` is set, so device and alert data reset whenever the application restarts. Set `DATABASE_URL` to a MongoDB or MySQL URL to select that database automatically, or explicitly select a backend with `NETPULSE_REPOSITORY`.

The React + Vite dashboard lives in [`UI_React/`](./UI_React). The API remains in this repository root under `app/`.
The full-stack version is tracked in [`VERSION`](./VERSION) and the frontend package metadata.

## Run

The root `.venv/` contains the Python backend and database drivers. The
React frontend uses `UI_React/node_modules/`; it does not need a separate
Python virtual environment. MongoDB and MySQL run as separate services.

Create and activate the root virtual environment, then install dependencies:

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

## Choose a database by URL

Copy `.env.example` to `.env` only if you do not already have a private
configuration file. Set `DATABASE_URL` privately to your MongoDB or MySQL
connection string; do not put connection strings or credentials in the
repository or send them in chat. Supported schemes are MongoDB standard and
SRV, and MySQL with the PyMySQL driver. URL-encode special characters in
MySQL credentials. For MongoDB, the URL's database name is used unless
`MONGODB_DB_NAME` is set; if neither is supplied, the database defaults to
`netpulse_db`.

Leave `NETPULSE_REPOSITORY` unset or set it to `auto`, then run:

```bash
uvicorn app.main:app --reload
```

Changing the URL requires restarting the backend. MySQL requires an existing
database and user plus `alembic upgrade head` before starting the API. Changing
backends does not migrate data between databases. An explicit
`NETPULSE_REPOSITORY` overrides auto-selection; an incompatible URL is rejected.
Without a URL, explicitly choosing `mongodb` or `mysql` still uses the legacy
settings below.

## React dashboard

The Vite development server runs on port 5173. FastAPI allows the local Vite origins `http://localhost:5173` and `http://127.0.0.1:5173` through CORS.

```bash
cd UI_React
npm install
cp .env.example .env
# Set API_PROXY_TARGET in .env to your FastAPI origin before starting Vite.
npm run dev
```

The backend reads the root `.env`, while Vite reads `UI_React/.env`.
Set `API_PROXY_TARGET` in `UI_React/.env` to the backend's HTTP or HTTPS origin
(for example, `http://localhost:8000` for local development). Vite reads this
server-side setting and forwards browser requests from `/api/...` to FastAPI
without the `/api` prefix. Do not use a `VITE_` prefix for the proxy target:
`VITE_` values are exposed to browser code. Both `.env` files are ignored by
Git. Shell variables take precedence; restart the relevant server after
changing an `.env` file.

The proxy hides the backend's internal origin from the frontend bundle, **not
the API itself**. Anyone who can reach the frontend can call `/api` unless
authentication, authorization, and appropriate network restrictions are
added. For deployment, serve the built frontend through a reverse proxy that
forwards `/api/` to the backend and strips that prefix. Configure its upstream
address privately on the server; do not expose the backend directly. The Vite
development/preview proxy is not a production server.

The dashboard checks `/health`, lists and registers devices, changes device status, and displays alerts. Components and all API requests are kept under `UI_React/src/`.

Build and lint the frontend with:

```bash
cd UI_React
npm run build
npm run lint
```

## Docker and Kubernetes lab

The container setup runs the existing FastAPI backend, React/Vite frontend, and MySQL persistence. The separate Cisco poller and PostgreSQL services in the companion lab guide are not part of this repository.

Copy `.env.example` to `.env`, change both sample passwords, then start the local stack:

```bash
cp .env.example .env
./.venv/bin/python -m pip download --dest docker-wheelhouse -r requirements.txt
docker compose up --build -d
docker compose ps
curl http://localhost:8000/health
```

Open the dashboard at <http://localhost:8080>. Stop the services with `docker compose down`; the named MySQL volume is retained.

To deploy the same images to Minikube, build and load them, then apply the manifests:

```bash
docker compose build
minikube start --driver=docker --cpus=2 --memory=4096
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
kubectl apply -f k8s/
kubectl get pods -n netpulse -w
kubectl get all,pvc -n netpulse
minikube service netpulse-frontend -n netpulse
```

Create the Kubernetes Secret from the ignored local `.env.k8s` file before applying the workload. On a fresh cluster, first create the namespace, then create the Secret, then apply the remaining manifests:

```bash
kubectl apply -f k8s/00-namespace.yaml
kubectl create secret generic netpulse-secret -n netpulse --from-env-file=.env.k8s --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/
```

The backend runs Alembic migrations before starting. Keep it at one replica while deploying schema changes. Remove the lab resources with `kubectl delete namespace netpulse`, then stop Minikube with `minikube stop`.

## Test

```bash
python -m pytest -q
```

The backend test suite ignores local `.env` files so it does not connect to
your configured database. If you have database-related variables exported in
your shell, unset them before running the suite.

For frontend validation and database-persistence checks, install the frontend
dependencies and a Playwright Chromium browser, then run:

```bash
cd UI_React
npm install
npx playwright install chromium
NETPULSE_TEST_PYTHON=../.venv/bin/python npm run test:e2e
```

The browser suite starts isolated FastAPI and Vite servers on temporary ports.
It uses a temporary, file-backed SQLite database through the SQLAlchemy
repository and checks the stored rows and persistence after an API restart.
It never uses your configured MySQL or MongoDB database. To use an existing
Chromium installation instead, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH` to its
executable path. These tests do not establish compatibility with a live MySQL
or MongoDB server.

## MySQL and migrations

Set a MySQL `DATABASE_URL` in `.env`, create the database and user, then apply migrations:

```bash
alembic upgrade head
alembic current
uvicorn app.main:app --reload
```

The migration history includes an initial `devices` and `alerts` schema and a later optional `devices.location` column:

```bash
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
alembic downgrade -1
alembic upgrade head
```

## MongoDB

Set a MongoDB `DATABASE_URL` in `.env` (see `.env.example`), then start the backend:

```bash
uvicorn app.main:app --reload
```

MongoDB must be reachable at startup. The application creates the unique `devices.device_id` index and lookup indexes on `alerts.device_id` and `alerts.timestamp` before serving requests. To initialize and inspect them manually:

```bash
python -c "from app.db.mongo import get_db, close_mongo_client; from app.db.collections import ensure_indexes; db = get_db(); ensure_indexes(db); print(db.list_collection_names(), db.devices.index_information()); close_mongo_client()"
```

The device document's `location` field is optional. Documents created before the field existed are returned with `location: null`. MongoDB's internal `_id` is not part of API responses.

## Latest Verification (2026-11-30)

`./.venv/bin/python -m pytest -q` completed with 13 passing tests and one third-party deprecation warning. `cd UI_React && npm run build` and `npm run lint` passed. The frontend browser suite verifies validation, API errors, device registration, duplicate handling, status updates, alerts and persistence across an API restart against an isolated SQLite database. MongoDB repository and startup behavior is covered with isolated fake collections; live MongoDB/MySQL persistence still requires verification against running database servers.

## Architecture

- Routes validate HTTP requests and translate service errors into HTTP responses.
- The service owns registration, lookup, and online-to-offline transition rules.
- The repository owns device and alert storage. Its protocol allows a later database repository to replace the in-memory implementation without moving business rules into the HTTP layer.
- The event function creates and stores an alert only through the repository interface.
- The MongoDB repository uses the same protocol as the in-memory repository; selection changes persistence without changing service rules or routes.

The app is a modular monolith: its layers are separated in one Python application and run as one deployable process.



## Local database credentials

Docker Compose credentials are kept in the ignored `.env` file. Kubernetes credentials are provisioned from the ignored `.env.k8s` file. Do not copy real credentials into this README or tracked manifests.