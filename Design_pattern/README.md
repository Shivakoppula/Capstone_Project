# NetPulse Saga Labs

This standalone lab implements the four exercises in `NetPulse_Saga_Patterns_Lab01.docx` without changing the existing API, repositories, or database tables. Its implementation and tests are under `Design_pattern/sagas` and `Design_pattern/tests/sagas` respectively. The repository has no existing transactional outbox, probe allocator, incident service, or notification gateway, so this lab supplies isolated SQLAlchemy-backed examples rather than claiming to integrate with them.

For a detailed explanation of the implementation, workflows, commands, tests, and limitations, see [Saga_Pattern.docx](Saga_Pattern.docx).

## Workflows

### Device onboarding

```mermaid
flowchart TD
	A[Start onboarding: PENDING] --> B[Set status to RUNNING]
	B --> C[Register node: PROVISIONING]
	C -->|Success| D[Reserve probe slot]
	D -->|Success| E[Enable alert rule and activate node]
	E -->|Success| F[Set status to COMPLETED]
	C -->|Failure| G[Compensate completed steps in reverse order]
	D -->|Failure| G
	E -->|Failure| G
	G --> H{All compensations succeed?}
	H -->|Yes| I[Set status to ROLLED_BACK]
	H -->|Retries exhausted| J[Set status to COMPENSATION_FAILED]
	J --> K[Record dead letter and intervention outbox event]
	K --> L[Operator fixes issue and resumes failed step]
	L --> G
```

Each forward or compensation step commits its resource change, idempotency record, step log, and outbox event in one transaction. Compensations are attempted up to three times with jittered exponential backoff. For example, if enabling the alert rule fails, the slot is released before the node is marked `DEPROVISIONED`.

### Offline alert escalation

```mermaid
flowchart TD
	A[ProbeMarkedOffline] --> B[IncidentService opens incident]
	B --> C[Publish IncidentOpened through outbox]
	C --> D[NotificationService attempts delivery]
	D -->|Success| E[Publish EscalationNotified]
	D -->|Three failed attempts| F[Publish EscalationFailed]
	F --> G[IncidentService handles failure]
	G --> H[Mark incident ESCALATION_UNDELIVERED]
	H --> I[Disable auto-paging]
```

Downstream events retain the correlation ID and identify their parent through the causation ID. Consumers record event IDs to ignore duplicate deliveries. The notification gateway is simulated, and this standalone flow is not connected to the existing API's offline alerts.

## Setup and run

From the repository root, create and activate the lab virtual environment, then install the project dependencies:

```bash
python3 -m venv Design_pattern/.venv
source Design_pattern/.venv/bin/activate
python -m pip install -r requirements.txt
```

If your terminal is already in `Design_pattern`, activate it with `source .venv/bin/activate`, then run `cd ..` before the commands below. Activation applies only to the current terminal. Do not put database URLs, passwords, API keys, or tokens in this file or other committed files.

```bash
python -m pytest Design_pattern/tests/sagas -v
python -m Design_pattern.sagas init
python -m Design_pattern.sagas onboard router-1 192.0.2.1 --offline-threshold 3
python -m Design_pattern.sagas status SAGA_ID
python -m Design_pattern.sagas offline router-1
python -m Design_pattern.sagas offline router-1 --fail-notification
```

The CLI commands create the isolated schema in `Design_pattern/saga_lab.db` when needed. For another database, set `SAGA_DATABASE_URL` privately in the environment to a SQLAlchemy URL before running the commands. For MySQL, use the installed PyMySQL driver and an existing database; the configured user must be allowed to create the lab tables. Never commit credentials or database files. Schema creation uses `create_all`, not an Alembic migration; these tables are not added to the main application's migration history.

## Database support and tests

The Saga lab uses SQLAlchemy with SQLite or MySQL. MongoDB is **not** a Saga storage backend: the existing NetPulse API has a separate MongoDB repository, but it does not persist Saga steps, outbox records, or compensation state. The live MongoDB test below verifies that existing repository, not the Saga workflow.

The default Saga tests use in-memory SQLite, and the CLI persistence test uses a temporary SQLite file. To run the Saga scenarios and an additional CLI workflow against MySQL, create a **dedicated, empty, disposable** database whose name begins with `netpulse_saga_test_`. Configure its SQLAlchemy `mysql+pymysql://` URL privately as `SAGA_TEST_MYSQL_URL`, then run:

```bash
python -m pytest Design_pattern/tests/sagas -v
```

The MySQL test user needs permission to create and drop tables. The fixture refuses databases with existing tables and drops the lab tables after each test. Do not point it at a database containing application data or run multiple test processes against the same database. The regular SQLite CLI test remains SQLite; the separate MySQL CLI test uses the MySQL test URL. For normal CLI use, set `SAGA_DATABASE_URL` instead; it is separate from the test setting.

To test the existing MongoDB device repository against a live server, privately set `NETPULSE_TEST_MONGODB_URI` to its MongoDB connection URI and run:

```bash
python -m pytest tests/test_mongo_live.py tests/test_mongo_device_repository.py -v
```

The live test creates and drops a uniquely named `netpulse_test_*` database, so its MongoDB user needs permission to create collections, manage indexes, write data, and drop that test database. Without the test URI, the live test is skipped and the other repository tests use fakes. Never put credentials into committed files or commands shared with others.

Verified locally with disposable MySQL 8.0.46 and MongoDB 8.0.38 servers; the MongoDB check covers the existing repository only.

`onboard` returns a saga ID. Use `status` to inspect its state and ordered step log. For a `COMPENSATION_FAILED` saga, fix the dependency, then run:

```bash
python -m Design_pattern.sagas resume SAGA_ID
```

The same command resumes an interrupted `COMPENSATING` saga, and `continue SAGA_ID` resumes an interrupted `PENDING` or `RUNNING` onboarding. Only run recovery after confirming the original worker has stopped. A successful recovery marks its dead letters resolved; previous records remain available for audit.

## Behavior and boundaries

- Onboarding registers a provisioning node, reserves a probe slot, and enables an alert rule. Each step commits its resource, idempotency key, step log, and domain and `StepCompleted` outbox events together. Completed steps compensate in reverse order, keeping the node as `DEPROVISIONED` rather than deleting it.
- Compensation retries three times with jittered exponential backoff. Exhaustion stores the failed step, payload, and traceback in a dead letter and atomically emits a high-priority `SagaInterventionRequired` event. Recovery starts at that step.
- Offline events produce an incident and then a notification result. A failed gateway is retried three times, emits `EscalationFailed`, and disables incident auto-paging. Events carry correlation and causation IDs, and consumers deduplicate event IDs. The CLI gateway is a simulation, not a real webhook or email sender.
- `OutboxPublisher.publish_pending()` dispatches the choreography event types on an in-process bus, with at-least-once delivery. The remaining onboarding and intervention outbox records are persisted for an external publisher or operator; no broker or background worker is included. This lab is not wired into the existing API's offline alerts.
- The example is intended for a single active orchestrator and publisher. Production deployment needs worker leasing/locking, a durable broker, a scheduled outbox relay, migrations, monitoring, and an idempotent external notification gateway. A gateway call can succeed before its database transaction commits, so external delivery is not guaranteed exactly once.