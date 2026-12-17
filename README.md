# NetPulse

NetPulse is a device inventory and status dashboard. The React frontend sends
requests to a FastAPI backend. The backend validates device data, applies
business rules, and reads or writes through a repository that can use
in-memory storage, MySQL, or MongoDB.

## PowerShell: run again after stopping

Use Docker Compose for normal use on this laptop. Minikube is optional and
adds Kubernetes overhead; do not start both stacks unless you need both.
These commands use the existing images and saved application setup. They do
not rebuild the application or delete its database volume.

Run each command separately. If a command fails, stop and resolve that error
before continuing.

### 1. Start Docker Desktop

```powershell
Set-Location "C:\Users\shkoppul\OneDrive - Cisco\Desktop\AWS_TAsk\Capstone_Project"
docker desktop start
```

Wait for Docker Desktop to finish starting, then check:

```powershell
docker info
```

Continue only when the output contains Server details without a connection
error. If it is still starting, wait and run `docker info` again.

### 2. Start the existing application

```powershell
docker compose up -d --wait --wait-timeout 180
docker compose ps
Invoke-RestMethod http://localhost:8000/health
Start-Process "http://localhost:8080"
```

The health response should show `status: ok`. The dashboard opens in your
browser. You do not need to activate Python, run npm, download the wheelhouse,
or rebuild images each time.

### 3. Check memory use

```powershell
docker stats --no-stream
```

This shows actual container usage. `Total Memory` in `docker info` is the
engine's available memory, not its current usage.

### 4. Stop the application and release Docker resources

```powershell
docker compose down
```

If you also started Minikube, stop it before stopping Docker:

```powershell
minikube stop
```

Then stop Docker Desktop. This also affects any other Docker workloads:

```powershell
docker desktop stop
```

Optional: after saving any other WSL work, stop all WSL distributions to
release their remaining memory:

```powershell
wsl --shutdown
```

Do not add `--volumes` or `-v` to `docker compose down` if you want to keep
the database data. Closing the browser alone does not stop the containers.

### Troubleshooting a restart

If Docker cannot connect to its engine, open Docker Desktop manually, wait
until it is running, and retry `docker info`:

```powershell
Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
```

If the application does not become ready, inspect its status and recent logs
locally:

```powershell
docker compose ps -a
docker compose logs --tail=80 netpulse-backend frontend
```

If PowerShell says the Docker engine is unavailable, fix that before retrying
application commands. Do not delete images or volumes as a startup fix.

## What it does

- Lists devices and registers routers, switches, and servers.
- Changes a device between `online` and `offline`.
- Creates an alert when a device changes from `online` to `offline`.
- Lists the recorded alerts and reports API health.
- Supports in-memory, MySQL, and MongoDB repository implementations.

## Application flow

```mermaid
flowchart LR
    Browser[React dashboard] -->|/api requests| Proxy[Vite or Nginx proxy]
    Proxy --> FastAPI[FastAPI routes]
    FastAPI --> Service[DeviceService]
    Service --> Repository[Device repository]
    Repository --> Storage[In-memory, MySQL, or MongoDB]
    Service -->|offline transition| Alert[Create alert]
    Alert --> Repository
```

The HTTP routes are in `app/routes/`, request and response models are in
`app/models.py`, and device rules are in `app/services/device_service.py`.
Repository implementations live in `app/repositories/`. The React API client
is in `UI_React/src/api/`, with screens and form components in
`UI_React/src/components/`.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Reports API health |
| `GET` | `/devices` | Lists registered devices |
| `POST` | `/devices` | Registers a device |
| `GET` | `/devices/{device_id}` | Returns one device |
| `PATCH` | `/devices/{device_id}/status` | Updates device status |
| `GET` | `/alerts` | Lists recorded alerts |

Device types are `router`, `switch`, and `server`; statuses are `online` and
`offline`. A device has an ID, name, IPv4 address, type, status, and optional
location. The API validates IPv4 addresses and reports duplicate device IDs
and missing devices with HTTP errors.

When running the API, interactive documentation is available at
`http://127.0.0.1:8000/docs`.

## Persistence

With no repository selection configured, the application uses in-memory
storage. Data in this mode is cleared when the backend process restarts.
MySQL and MongoDB repository implementations are also available and are
selected through the backend's runtime environment.

The SQL schema stores devices and alerts. Alembic migrations create the
initial tables and later add the optional device location. MongoDB stores
device and alert documents and creates indexes during application startup.

## Requirements and versions

The backend Python package versions are pinned in `requirements.txt`. The
React package versions are resolved in `UI_React/package-lock.json`.

| Component | Version |
| --- | --- |
| Python backend container | Python 3.12 |
| FastAPI | 0.115.14 |
| Uvicorn | 0.58.0 |
| Pydantic | 2.14.4 |
| SQLAlchemy | 2.1.10 |
| Greenlet | 3.5.6 |
| PyMySQL | 1.2.4 |
| PyMongo | 4.20.3 |
| Alembic | 1.20.1 |
| python-dotenv | 1.2.4 |
| aiomysql | 0.3.2 |
| aiosqlite | 0.22.1 |
| cryptography | 51.0.1 |
| pytest | 8.4.2 |
| pytest-asyncio | 1.5.0 |
| httpx | 0.28.1 |
| React / React DOM | 19.3.1 / 19.3.1 |
| Vite | 8.4.0 |
| TypeScript | 7.0.2 |
| Playwright | 1.65.1 |
| Oxlint | 1.95.0 |
| @vitejs/plugin-react | 6.3.0 |
| @types/node | 26.6.11 |
| @types/react | 19.3.3 |
| @types/react-dom | 19.3.0 |
| Frontend build container | Node 22 |
| Frontend web server | Nginx 1.27 |
| MySQL | 8.4 |

Transitive frontend package versions are recorded in `UI_React/package-lock.json`.

## Run locally

### Backend

From the project directory, create a Python environment, install dependencies,
and start FastAPI:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

### React dashboard

The Vite development server needs `API_PROXY_TARGET` in
`UI_React/.env` to point to the running backend origin. This setting is read by
Vite for server-side request forwarding.

```powershell
cd UI_React
npm install
npm run dev
```

The dashboard uses `/api` requests. Vite forwards those requests to the
configured backend origin and removes the `/api` prefix. For a production
frontend container, Nginx performs the corresponding forwarding.

## Docker Compose

### First build or rebuilding after code changes

Docker Compose runs MySQL, the FastAPI backend, and the frontend. Provide the
existing local runtime configuration required by Compose, then run these
commands separately:

```powershell
Set-Location "C:\Users\shkoppul\OneDrive - Cisco\Desktop\AWS_TAsk\Capstone_Project"
docker desktop start
docker info
```

Wait until `docker info` shows a working Server section, then continue:

```powershell
$project = (Get-Location).Path
docker run --rm --volume "${project}:/work" --workdir /work python:3.12-slim python -m pip download --dest docker-wheelhouse -r requirements.txt
docker compose up --build -d --wait --wait-timeout 180
docker compose ps
Invoke-RestMethod http://localhost:8000/health
Start-Process "http://localhost:8080"
```

The Docker command creates a Linux-compatible wheelhouse for the backend
image.
The frontend is served on port `8080`, and the backend health endpoint is on
port `8000`. Stop the containers with `docker compose down`. The named MySQL
volume is retained when the containers are stopped.
For later starts without code changes, use the shorter
[run-again instructions](#powershell-run-again-after-stopping) instead.

## Kubernetes (`k8s/`)

The `k8s/` directory contains plain Kubernetes YAML manifests for running the
same three application parts in a cluster. It separates the deployment into
small resources so Kubernetes can schedule, restart, expose, and persist each
part independently.

| File | Kubernetes resources | Purpose |
| --- | --- | --- |
| `00-namespace.yaml` | Namespace `netpulse` | Groups the project resources |
| `01-config-secret.yaml` | ConfigMap `netpulse-config` | Selects the MySQL repository mode |
| `02-mysql.yaml` | PersistentVolumeClaim, Deployment, Service | Runs MySQL with persistent storage and exposes it inside the namespace |
| `03-backend.yaml` | Deployment, Service | Waits for MySQL, applies Alembic migrations, runs FastAPI, and provides health probes |
| `04-frontend.yaml` | Deployment, NodePort Service | Runs two frontend replicas and exposes the dashboard through the cluster |

The backend and MySQL pods expect a Kubernetes Secret named
`netpulse-secret` in the `netpulse` namespace. Create the namespace and that
resource before creating the workloads; the manifests do not define its data.

### Minikube prerequisites

Docker must be running. This project's example uses 4 GiB for Minikube, so
do not run it while Docker reports only about 1.916 GiB available. Increasing
the allocation consumes laptop RAM; it is optional if you use Compose instead.
Compose and Minikube use separate database storage; switching does not copy
application data between them.

If Minikube or kubectl is not installed:

```powershell
winget install --exact --id Kubernetes.minikube
winget install --exact --id Kubernetes.kubectl
```

Close and reopen PowerShell (or restart VS Code if using its terminal), then
verify:

```powershell
minikube version
kubectl version --client
```

If Minikube is installed but not recognized in the terminal, refresh the
current session's PATH from the saved Windows settings:

```powershell
$env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
minikube version
```

### First Minikube deployment

Start Docker and prepare the wheelhouse using the Docker Compose build
instructions above. Supply the namespace's required runtime configuration
locally before applying the workloads; no values are included in this guide.
Run each command separately:

```powershell
Set-Location "C:\Users\shkoppul\OneDrive - Cisco\Desktop\AWS_TAsk\Capstone_Project"
docker compose down
docker compose build
minikube start --driver=docker --cpus=2 --memory=4096
minikube image load netpulse-backend:v1
minikube image load netpulse-frontend:v1
kubectl --context=minikube apply -f .\k8s\00-namespace.yaml
```

The next step uses your already prepared local `.env.k8s` file; it does not
print its contents. This file must be configured for the Kubernetes deployment,
not copied unchanged from the Compose configuration. If it is missing, prepare
it locally before continuing.

```powershell
Test-Path .\.env.k8s
```

Continue only if this returns `True`:

```powershell
kubectl --context=minikube create secret generic netpulse-secret -n netpulse --from-env-file=.env.k8s --dry-run=client -o yaml | kubectl --context=minikube apply -f -
kubectl --context=minikube apply -f .\k8s\
kubectl --context=minikube rollout status deployment/netpulse-mysql -n netpulse --timeout=300s
kubectl --context=minikube rollout status deployment/netpulse-backend -n netpulse --timeout=300s
kubectl --context=minikube rollout status deployment/netpulse-frontend -n netpulse --timeout=300s
kubectl --context=minikube get pods -n netpulse
minikube service netpulse-frontend -n netpulse
```

On Windows with the Docker driver, keep the service command's terminal open
while using the URL it prints. Press Ctrl+C when finished.

The MySQL data is mounted on the `mysql-pvc` claim. The backend deployment has
one replica and uses a recreate strategy while database migrations run. The
frontend service is a NodePort service configured on port `30080`.

### Restart an already deployed Minikube application

Start Docker Desktop and wait for `docker info` to succeed first. Then:

```powershell
minikube start --driver=docker --cpus=2 --memory=4096
minikube status
kubectl --context=minikube get pods -n netpulse
minikube service netpulse-frontend -n netpulse
```

Wait until the application pods are ready before opening the service. You do
not need to reload images or reapply manifests for an unchanged deployment.

### Stop Minikube without deleting data

Press Ctrl+C in the terminal running `minikube service`, then run:

```powershell
minikube stop
```

Use `docker desktop stop` afterward if you want to stop Docker too. Do not
delete the namespace, Minikube profile, or storage volumes during normal
shutdown; removal can delete application data.

## Tests and checks

Run the backend tests from the project directory:

```powershell
python -m pytest -q
```

Run frontend build and lint checks:

```powershell
cd UI_React
npm run build
npm run lint
```

The browser workflow suite is run from `UI_React`. On Windows, select the
Python executable before starting it:

```powershell
$env:NETPULSE_TEST_PYTHON = "python"
npm run test:e2e
```

It starts its own API and frontend servers and uses an isolated SQLite
database for its persistence checks.

## Project layout

| Path | Contents |
| --- | --- |
| `app/` | FastAPI application, validation models, services, repositories, and database adapters |
| `UI_React/` | React + TypeScript + Vite dashboard and browser tests |
| `alembic/` | SQL database migration history |
| `k8s/` | Kubernetes manifests for the application stack |
| `tests/` | Backend service, repository, and database-selection tests |
| `docker-compose.yml` | Local MySQL, backend, and frontend services |
| `Dockerfile` | Backend container image |
