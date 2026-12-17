# NetPulse

NetPulse is a device inventory and status dashboard. The React frontend sends
requests to a FastAPI backend. The backend validates device data, applies
business rules, and reads or writes through a repository that can use
in-memory storage, MySQL, or MongoDB.

The dashboard now requires sign-in. Operators can register devices and change
status; viewers can only read device and alert data. Existing Team entries in
the profile popup are page-only display data, not sign-in accounts.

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
Invoke-RestMethod http://localhost:8080/api/health
Start-Process "http://localhost:8080"
```

The health response should show `status: ok`. The dashboard opens in your
browser. You do not need to activate Python, run npm, download the wheelhouse,
or rebuild images each time.

After upgrading from the earlier unsigned-in version, rebuild the images
once and create your first account using the setup instructions below.
Upgrade the backend, frontend, and Compose configuration together; rebuilding
only the frontend will not enable the new sign-in endpoints.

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
the database or account/session data. Closing the browser alone does not stop
the containers.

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
| `POST` | `/auth/login` | Signs in and sets an HttpOnly session cookie |
| `GET` | `/auth/session` | Returns the current signed-in account and role |
| `POST` | `/auth/logout` | Revokes the session and removes its cookie |
| `GET` | `/devices` | Lists registered devices |
| `POST` | `/devices` | Registers a device |
| `GET` | `/devices/{device_id}` | Returns one device |
| `PATCH` | `/devices/{device_id}/status` | Updates device status |
| `GET` | `/alerts` | Lists recorded alerts |

Device types are `router`, `switch`, and `server`; statuses are `online` and
`offline`. A device has an ID, name, IPv4 address, type, status, and optional
location. The API validates IPv4 addresses and reports duplicate device IDs
and missing devices with HTTP errors.

All device and alert routes require a valid session. Writes require an
operator role and an exact allowed Origin. Browsers use the same-origin
proxy; cross-origin API access is not enabled. Interactive documentation and
the public schema endpoint are disabled.

## Sign-in account setup

There are no default sign-in accounts. From the project directory, create an
account locally with:

```powershell
python -m app.auth create-user
```

The command prompts for account details and an `operator` or `viewer` role.
Password input is hidden and must contain 12-128 characters. Do not put
account values into source files, command arguments, screenshots, or this guide.
To disable an account and revoke its sessions:

```powershell
python -m app.auth disable-user
```

For Docker, after rebuilding and starting the updated backend, use:

```powershell
docker compose exec netpulse-backend python -m app.auth create-user
```

For Minikube, after the backend is ready, use:

```powershell
kubectl --context=minikube exec -it deployment/netpulse-backend -n netpulse -- python -m app.auth create-user
```

Sign out through the SK profile popup. Sessions expire after eight hours,
are stored server-side as token hashes, and can be revoked. Passwords are
stored as salted scrypt hashes. Session cookies are HttpOnly and SameSite
Strict; production mode also requires Secure cookies and HTTPS origins.
JavaScript does not receive session tokens or store passwords, API keys, or
session tokens in localStorage/sessionStorage. Browser owners can still
inspect their own network traffic; HttpOnly prevents script access, not
access through their browser's developer tools.

The account/session SQLite store defaults to the ignored `.netpulse/`
directory for local runs. Containers use a separate persistent volume.
Keep this store private, back it up securely, and retain the single-backend
deployment unless session storage is redesigned for multiple nodes.
Failed sign-ins are throttled, with bounded concurrent password checks.
Do not treat this local account system as an enterprise SSO/MFA service.

## Persistence

With no repository selection configured, the application uses in-memory
storage. Data in this mode is cleared when the backend process restarts.
MySQL and MongoDB repository implementations are also available and are
selected through the backend's runtime environment.

The SQL schema stores devices and alerts. Alembic migrations create the
initial tables and later add the optional device location. MongoDB stores
device and alert documents and creates indexes during application startup.
## Dependency organization

[requirements.txt](requirements.txt) is the single root Python requirements
file for the backend, database drivers, migrations, tests, and SQLAlchemy lab.
Packages are grouped by purpose, version-pinned, and listed once.
It also contains a commented full-stack inventory for frontend packages,
container runtimes, Docker, Kubernetes tools, and Minikube.

Non-Python inventory entries are comments so the file remains valid for pip.
Frontend installation still requires
[package.json](UI_React/package.json) and
[package-lock.json](UI_React/package-lock.json); the lockfile is the authority
for exact npm versions, including transitive dependencies. Docker and cluster
tools are installed separately. Observed local tool versions are recorded as
an inventory, not as minimum requirements or cluster-version guarantees.
External MongoDB and Kubernetes server versions are not pinned by this project.

From the project root:

```powershell
python -m pip install -r requirements.txt
npm --prefix .\UI_React ci
```

The existing application folders, imports, and container build paths are
unchanged. The SQLAlchemy lab uses the root Python environment and requirements;
it does not need a duplicate dependency file.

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
npm ci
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
Invoke-RestMethod http://localhost:8080/api/health
Start-Process "http://localhost:8080"
```

The Docker command creates a Linux-compatible wheelhouse for the backend
image.
The frontend is served only on loopback port `8080`; backend and MySQL ports
are not published to the host. A one-shot `migrate` service must succeed
before the backend starts. Create the first account using the interactive
Docker command above, then sign in through the dashboard.
Stop the containers with `docker compose down`. Named MySQL and account
volumes are retained. The containers use non-root users, bounded resources,
dropped capabilities, and read-only filesystems with specific writable mounts.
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
| `03-backend.yaml` | Deployment, Service, account PVC | Runs migrations in an init container, then FastAPI, with persistent sessions and health probes |
| `04-frontend.yaml` | Deployment, ClusterIP Service | Runs two frontend replicas without exposing a NodePort |
| `05-network-policies.yaml` | NetworkPolicies | Denies traffic by default and allows the required application and DNS paths |
| `kustomization.yaml` | Kustomize base | Renders the local cluster configuration |

The backend and MySQL pods expect a Kubernetes Secret named
`netpulse-secret` in the `netpulse` namespace. Create the namespace and that
resource before creating the workloads; the manifests do not define its data.
MySQL and backend containers receive only the Secret keys they require.
Pods have explicit non-root identities, restricted security contexts,
resource requests/limits, and no mounted service-account token.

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
minikube start --driver=docker --cpus=2 --memory=4096 --cni=calico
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
kubectl --context=minikube apply -k .\k8s\
kubectl --context=minikube rollout status deployment/netpulse-mysql -n netpulse --timeout=300s
kubectl --context=minikube rollout status deployment/netpulse-backend -n netpulse --timeout=300s
kubectl --context=minikube rollout status deployment/netpulse-frontend -n netpulse --timeout=300s
kubectl --context=minikube get pods -n netpulse
kubectl --context=minikube port-forward --address 127.0.0.1 service/netpulse-frontend -n netpulse 8080:80
```

Keep the port-forward terminal open and use `http://localhost:8080`.
Create your account in a separate terminal, then sign in. Press Ctrl+C in
the port-forward terminal when finished.

The MySQL data is mounted on the `mysql-pvc` claim. The backend deployment has
one replica and uses a recreate strategy while database migrations run. The
frontend service is internal-only. NetworkPolicies require a CNI that
actually enforces them. Calico is specified for newly created clusters;
do not delete an existing profile or its data to change networking. Verify
the existing CNI before relying on filtering.

### Restart an already deployed Minikube application

Start Docker Desktop and wait for `docker info` to succeed first. Then:

```powershell
minikube start --driver=docker --cpus=2 --memory=4096
minikube status
kubectl --context=minikube get pods -n netpulse
kubectl --context=minikube port-forward --address 127.0.0.1 service/netpulse-frontend -n netpulse 8080:80
```

Wait until the application pods are ready before opening the service. You do
not need to reload images or reapply manifests for an unchanged deployment.

### Stop Minikube without deleting data

Press Ctrl+C in the terminal running port-forward, then run:

```powershell
minikube stop
```

Use `docker desktop stop` afterward if you want to stop Docker too. Do not
delete the namespace, Minikube profile, or storage volumes during normal
shutdown; removal can delete application data.

## Production preparation and future AWS deployment

These are configuration templates, not an AWS deployment or a claim that the
running application is production-ready. No AWS resources are provisioned.

- `docker-compose.production.yml` is an override for an existing TLS reverse
  proxy. It enables production sessions, requires the exact HTTPS dashboard
  origin, and requires separate migration configuration. The frontend stays
  bound to loopback; the edge proxy and its certificates are not created.
- `deploy/production/` is a Kubernetes overlay with a separate namespace and
  HTTPS-only Nginx ingress. Replace its reserved example hostname consistently
  in the ingress and allowed-origin configuration before use. Supply the TLS
  Secret and application Secret privately. It assumes an existing
  `ingress-nginx` controller and a NetworkPolicy-enforcing CNI; it does not
  install a controller, issue certificates, or configure an AWS load balancer.
- The production migration init container requires its separate migration
  Secret key. Give the serving application only required data permissions,
  not schema-administration privileges. Local examples retain a shared
  database connection for development convenience.
- Runtime base images are digest-pinned. Before deployment, publish and pin
  the application images to registry digests too, scan OS/Python/npm packages,
  and schedule updates. Digest pinning is not a vulnerability scan.
- The supplied single-instance MySQL and single-backend session PVC are local
  development topology, not a multi-zone AWS design. Choose a production
  database/session topology, private networking, verified database TLS,
  encrypted storage and backups, retention, recovery targets, and tested
  restores before public deployment. A PVC alone provides none of those
  guarantees. Do not scale the file-backed session service across nodes.
- Configure and verify AWS security groups, least-privilege cloud access,
  secret delivery/rotation, audit monitoring, edge rate limiting, and recovery
  controls in the actual target account. Backend throttling uses the
  immediate client address; behind a proxy, users may share a throttle bucket.
  Forwarded headers are not trusted as identity or client-address proof.
- The private database NetworkPolicy deliberately allows only the in-cluster
  database. Using an external managed database requires narrowly scoped
  egress rules for the real destination, rather than removing default-deny.

Render configurations for review without deploying:

```powershell
kubectl kustomize .\k8s\
kubectl kustomize .\deploy\production\
docker compose config --quiet
```

Do not publish rendered Secret manifests or full resolved Compose output.
Configuration rendering does not verify live TLS, RBAC, network filtering,
storage encryption, IAM, or backups. Production deployment needs a separate
review and explicit approval after the target account and domain are known.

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
| `requirements.txt` | Grouped root Python requirements and commented full-stack version inventory |
