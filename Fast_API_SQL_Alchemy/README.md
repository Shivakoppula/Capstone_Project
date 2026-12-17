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
    G -->|POST /auth/login| I[Create a server-managed session]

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

Device routes require sign-in using the shared NetPulse account/session
module. Writes require an operator and an allowed Origin; viewers may list
devices. Public Swagger/schema endpoints are disabled. The lab remains an
alternative application and is not included in the main container image.

## Run with isolated SQLite

Run from the project root so the shared application package can be imported.
Use an isolated lab database configuration, not the main application's
database, and create an account interactively:

```powershell
python -m app.auth create-user
python -m uvicorn Fast_API_SQL_Alchemy.fastapi_sqlalchemy_lab:app --reload
```

Use an authenticated same-origin client. Sign-in sets an HttpOnly session;
do not put account values or tokens into this document or source code.

## Run tests

```powershell
python -m pytest .\Fast_API_SQL_Alchemy\test_fastapi_sqlalchemy.py -v
```

Tests use `test_netpulse.db` unless `TEST_DATABASE_URL` is set.

## Run with another SQL database

```powershell
python -m uvicorn Fast_API_SQL_Alchemy.fastapi_sqlalchemy_lab:app --reload
```

Configure the database through the local environment and restart the server. The application creates its required tables automatically at startup.

## API exercises

Sign in through `/auth/login` using an allowed Origin and keep the returned
cookie in a private client session. Then exercise device registration,
listing, and status updates through the authenticated client. Never paste
session cookies into shared commands or documentation.

For live database testing, provide the test database URL through the local environment and run:

```powershell
python -m pytest .\Fast_API_SQL_Alchemy\test_fastapi_sqlalchemy.py -v
```
