# NetPulse

NetPulse is a small modular-monolith API for registering devices, updating their status, and recording offline-transition alerts. It uses in-memory storage only; device and alert data reset when the application restarts. It does not probe devices or connect to a database.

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

## Architecture

- Routes validate HTTP requests and translate service errors into HTTP responses.
- The service owns registration, lookup, and online-to-offline transition rules.
- The repository owns device and alert storage. Its protocol allows a later database repository to replace the in-memory implementation without moving business rules into the HTTP layer.
- The event function creates and stores an alert only through the repository interface.

The app is a modular monolith: its layers are separated in one Python application and run as one deployable process.