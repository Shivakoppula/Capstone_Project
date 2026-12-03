# FastAPI + MySQL + SQLAlchemy Lab

This folder contains the executable workbook implementation.

## API Runtime Workflow

```mermaid
flowchart TD
    A[Run Uvicorn server] --> B[FastAPI application starts]
    B --> C[Load SQLite or configured database engine]
    C --> D[Create SQLAlchemy session factory]
    D --> E[Create tables if they do not exist]
    E --> F[Open API routes]

    F --> G{Incoming API request}

    G -->|GET /| H[Return application overview]
    G -->|GET /docs| I[Open Swagger documentation]

    G -->|POST /devices| J[Validate JSON payload]
    J --> K[Open database session]
    K --> L[Start transaction]
    L --> M[Insert device record]
    M --> N[Flush device ID]
    N --> O[Insert INFO alert]
    O --> P[Commit transaction]
    P --> Q[Load device with alerts]
    Q --> R[Return device JSON]

    G -->|PATCH /devices/id/status| S[Open database session]
    S --> T[Find device]
    T -->|Not found| U[Return 404 response]
    T -->|Found| V[Update device status]
    V --> W[Insert WARNING alert]
    W --> X[Commit transaction]
    X --> Y[Load updated device with alerts]
    Y --> Z[Return updated device JSON]

    G -->|GET /devices| AA[Open database session]
    AA --> AB[Load devices with eager-loaded alerts]
    AB --> AC[Return device list JSON]

    G -->|Invalid request| AD[Return validation response]
```

When the server starts, FastAPI creates the application lifecycle, initializes the asynchronous database engine, creates database tables when needed, and prepares API routes. Each API request opens a database session and reads or changes records through SQLAlchemy.

A device creation request inserts the device and an initial `INFO` alert in one transaction. A status request updates the device and adds a `WARNING` alert. A device-list request loads related alerts together with the devices and returns JSON.

## Run with isolated SQLite

```bash
cd /home/shkoppul615/Desktop/Phase\ 4/Capstone_Project/Fast_API_SQL_Alchemy
../.venv/bin/python -m pip install -r requirements.txt
../.venv/bin/python -m uvicorn fastapi_sqlalchemy_lab:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Run tests

```bash
cd /home/shkoppul615/Desktop/Phase\ 4/Capstone_Project/Fast_API_SQL_Alchemy
../.venv/bin/python -m pytest test_fastapi_sqlalchemy.py -v
```

Tests use `test_netpulse.db` unless `TEST_DATABASE_URL` is set.

## Run with another SQL database

```bash
docker compose up -d mysql
../.venv/bin/python -m uvicorn fastapi_sqlalchemy_lab:app --reload
```

Configure the database through the local environment and restart the server. The application creates its required tables automatically at startup.

## API exercises

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
curl http://127.0.0.1:8000/devices
```

For live database testing, provide the test database URL through the local environment and run:

```bash
../.venv/bin/python -m pytest test_fastapi_sqlalchemy.py -v
```
