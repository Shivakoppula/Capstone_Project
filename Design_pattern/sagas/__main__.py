import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .choreography import (IncidentService, InProcessEventBus, NotificationService, OutboxPublisher,
                           ProbeMarkedOffline, enqueue)
from .models import Base, Incident, SagaExecution, SagaStepLog
from .orchestrator import TargetOnboardingSaga


def main():
    parser = argparse.ArgumentParser(description="Run the isolated NetPulse saga lab")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    onboard = commands.add_parser("onboard")
    onboard.add_argument("node_id")
    onboard.add_argument("ip_address")
    onboard.add_argument("--offline-threshold", type=int, default=3)
    for name in ("status", "resume", "continue"):
        command = commands.add_parser(name)
        command.add_argument("saga_id")
    offline = commands.add_parser("offline")
    offline.add_argument("node_id")
    offline.add_argument("--fail-notification", action="store_true")
    args = parser.parse_args()

    default_db = Path(__file__).resolve().parent.parent / "saga_lab.db"
    engine = create_engine(os.environ.get("SAGA_DATABASE_URL", f"sqlite:///{default_db}"), pool_pre_ping=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    saga = TargetOnboardingSaga(factory)
    if args.command == "init":
        print("Saga tables initialized")
    elif args.command == "onboard":
        saga_id = saga.start({"node_id": args.node_id, "ip_address": args.ip_address,
                              "offline_threshold": args.offline_threshold})
        with factory() as session:
            print(json.dumps({"saga_id": saga_id, "status": session.get(SagaExecution, saga_id).status}))
    elif args.command == "resume":
        saga.resume_failed_compensation(args.saga_id)
        with factory() as session:
            print(json.dumps({"saga_id": args.saga_id, "status": session.get(SagaExecution, args.saga_id).status}))
    elif args.command == "continue":
        saga.run(args.saga_id)
        with factory() as session:
            print(json.dumps({"saga_id": args.saga_id, "status": session.get(SagaExecution, args.saga_id).status}))
    elif args.command == "status":
        with factory() as session:
            execution = session.get(SagaExecution, args.saga_id)
            if execution is None:
                parser.error("unknown saga ID")
            logs = session.query(SagaStepLog).filter_by(saga_id=args.saga_id).order_by(SagaStepLog.id).all()
            print(json.dumps({"saga_id": execution.saga_id, "correlation_id": execution.correlation_id,
                              "status": execution.status, "current_step": execution.current_step,
                              "error_reason": execution.error_reason,
                              "steps": [{"step": log.step_name, "direction": log.direction,
                                         "status": log.status} for log in logs]}))
    else:
        bus = InProcessEventBus()
        IncidentService(factory, bus)

        def gateway(event):
            if args.fail_notification:
                raise RuntimeError("simulated notification failure")

        NotificationService(factory, bus, gateway)
        from uuid import uuid4
        correlation_id = str(uuid4())
        with factory.begin() as session:
            enqueue(session, ProbeMarkedOffline(correlation_id=correlation_id, node_id=args.node_id))
        OutboxPublisher(factory, bus).publish_pending()
        with factory() as session:
            incident = session.query(Incident).filter_by(correlation_id=correlation_id).one()
            print(json.dumps({"incident_id": incident.incident_id, "correlation_id": correlation_id,
                              "status": incident.status, "auto_paging": incident.auto_paging}))
    engine.dispose()


if __name__ == "__main__":
    main()