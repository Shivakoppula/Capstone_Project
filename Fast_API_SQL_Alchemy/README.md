# FastAPI + MySQL + SQLAlchemy Lab

This folder contains the executable workbook implementation.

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

## Run MySQL with Docker

```bash
docker compose up -d mysql
export DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
../.venv/bin/python -m uvicorn fastapi_sqlalchemy_lab:app --reload
```

The application creates its tables automatically at startup.

## API exercises

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'

curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
curl http://127.0.0.1:8000/devices
```

For a live MySQL test database:

```bash
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS netpulse_test_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON netpulse_test_db.* TO 'netpulse_user'@'localhost';"
export TEST_DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_test_db?charset=utf8mb4"
../.venv/bin/python -m pytest test_fastapi_sqlalchemy.py -v
```
