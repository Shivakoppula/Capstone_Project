# FastAPI SQLAlchemy Lab - Today's Work

Date: 3 December 2026

## What I Did

Today, I created a small FastAPI laboratory application inside this folder for working with SQLAlchemy 2.0 and SQLite. The application contains a device table and an alert table. Each new device receives an initial alert, and changing a device status creates a warning alert.

The application can use SQLite for local work and SQLAlchemy's async MySQL setup for a MySQL environment. I added isolated test setup, Docker configuration, and a short README for running the lab.

## Files in This Folder

- `fastapi_sqlalchemy_lab.py` contains the FastAPI application and database models.
- `test_fastapi_sqlalchemy.py` contains the automated integration tests.
- `requirements.txt` contains the Python packages used by the lab.
- `docker-compose.yml` contains the MySQL container setup.
- `README.md` contains basic setup and use instructions.
- `TODAY_LAB_WORK.md` records today's work and commands.

## Virtual Environment Setup

From the project folder, create and activate a virtual environment:

```bash
cd '/home/shkoppul615/Desktop/Phase 4/Capstone_Project/Fast_API_SQL_Alchemy'
python3 -m venv .venv
source .venv/bin/activate
```

After activation, install the required packages:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Check that the environment is active:

```bash
python --version
which python
```

The virtual environment is active when the terminal prompt begins with `(.venv)`.

## Running the Application

Make sure the virtual environment is active, then run:

```bash
python -m uvicorn fastapi_sqlalchemy_lab:app --reload
```

The server normally starts at:

- http://127.0.0.1:8000
- http://127.0.0.1:8000/docs
- http://127.0.0.1:8000/openapi.json
- http://127.0.0.1:8000/devices

To stop the server, press `Ctrl+C` in the terminal.

## Available API Operations

Create a device:

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'
```

Change a device status:

```bash
curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
```

List devices:

```bash
curl http://127.0.0.1:8000/devices
```

If the same hostname is submitted again, the application returns a conflict response.

## Running Test Cases

Run the lab tests from this folder:

```bash
cd '/home/shkoppul615/Desktop/Phase 4/Capstone_Project/Fast_API_SQL_Alchemy'
source .venv/bin/activate
python -m pytest test_fastapi_sqlalchemy.py -v
```

A short test command is:

```bash
python -m pytest test_fastapi_sqlalchemy.py -q
```

The tests cover:

1. Creating a device and its initial alert.
2. Duplicate hostname handling and transaction rollback.
3. Status changes and warning alert creation.
4. A missing device returning a not-found response.

Final local result: 4 tests passed.

## MySQL with Docker

Start the MySQL container:

```bash
docker compose up -d mysql
```

The application can then be configured through the normal environment settings described by the lab when a MySQL database is available.

Stop and remove the container if needed:

```bash
docker compose down
```

## Problems Found and Fixed

### Virtual Environment Folder

The virtual environment is stored under `.venv` inside this lab folder. The folder is ignored by Git and does not need to be committed.

### Port Already in Use

If port 8000 is occupied, Uvicorn may report that the address is already in use. Stop the existing server with `Ctrl+C`, or start Uvicorn on another available port:

```bash
python -m uvicorn fastapi_sqlalchemy_lab:app --host 127.0.0.1 --port 8001 --reload
```

### Root URL Returned 404

The root route initially was not defined. It was added so `http://127.0.0.1:8000/` now returns a small application overview instead of a 404 response.

### 404 Requests at the Root

A 404 at `/` means that no route is available for the browser's base URL. This is not a server startup failure. The working routes are `/docs`, `/openapi.json`, `/devices`, and `/`.

### Transaction and Alert Test Issues

Two test-session issues were corrected:

- Database transactions are now closed correctly between operations.
- Warning alerts are attached through the device relationship, so they appear in status responses.

## Git Ignore

Python cache directories and database files are excluded from Git by the repository root `.gitignore`. There is no separate `.gitignore` inside this lab folder.

Generated items that remain local include:

- `.venv/`
- `__pycache__/`
- `.pytest_cache/`
- SQLite database files

## Final Verification

The following were confirmed:

- The FastAPI server starts successfully.
- Swagger documentation opens from `/docs`.
- The root route responds successfully.
- Device creation works.
- Duplicate hostname handling works.
- Status updates create warning alerts.
- Missing devices return a not-found response.
- All 4 lab tests pass.
