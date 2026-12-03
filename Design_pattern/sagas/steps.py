from sqlalchemy.exc import IntegrityError

from .models import AlertRule, IdempotencyRecord, Node, OutboxEvent, ProbeSlot, SagaExecution, SagaStepLog


class SagaStepError(Exception):
    pass


class StepExecutor:
    step_names = ("register_node", "assign_probe_slot", "enable_alert_rule")
    event_names = ("NodeRegistered", "ProbeSlotAssigned", "AlertRuleEnabled")

    def __init__(self, session_factory):
        self.session_factory = session_factory

    def execute(self, saga_id, index, direction="FORWARD"):
        if direction not in ("FORWARD", "COMPENSATE") or index not in range(len(self.step_names)):
            raise ValueError("Invalid saga step or direction")
        step_name = self.step_names[index]
        key = f"{saga_id}:{step_name}:{direction}"
        try:
            with self.session_factory.begin() as session:
                cached = session.get(IdempotencyRecord, key)
                if cached is not None:
                    return cached.result
                execution = session.get(SagaExecution, saga_id)
                if execution is None:
                    raise ValueError(f"Unknown saga: {saga_id}")
                record = IdempotencyRecord(key=key, status="SUCCEEDED", result={})
                session.add(record)
                session.flush()
                if direction == "FORWARD":
                    result = self.forward(session, index, execution.payload_json)
                    execution.current_step = max(execution.current_step, index + 1)
                    event_type = self.event_names[index]
                else:
                    result = self.compensate(session, index, execution.payload_json)
                    execution.current_step = index
                    event_type = "StepCompensated"
                record.result = result
                session.add(SagaStepLog(saga_id=saga_id, step_name=step_name, direction=direction,
                                        status=result.get("status", "SUCCEEDED")))
                session.add(OutboxEvent(event_type=event_type, correlation_id=execution.correlation_id,
                                        payload={"saga_id": saga_id, "step_name": step_name,
                                                 "direction": direction, "result": result}))
                if direction == "FORWARD":
                    session.add(OutboxEvent(event_type="StepCompleted", correlation_id=execution.correlation_id,
                                            payload={"saga_id": saga_id, "step_name": step_name,
                                                     "direction": direction, "result": result}))
                return result
        except IntegrityError:
            with self.session_factory() as session:
                cached = session.get(IdempotencyRecord, key)
                if cached is not None:
                    return cached.result
            raise

    def forward(self, session, index, payload):
        node_id = payload["node_id"]
        if index == 0:
            if session.get(Node, node_id) is not None:
                raise SagaStepError(f"Node already exists: {node_id}")
            session.add(Node(node_id=node_id, ip_address=payload["ip_address"], status="PROVISIONING"))
        elif index == 1:
            session.add(ProbeSlot(node_id=node_id, ip_address=payload["ip_address"], active=True))
        else:
            session.add(AlertRule(node_id=node_id, offline_threshold=payload.get("offline_threshold", 3), enabled=True))
            node = session.get(Node, node_id)
            if node is None:
                raise SagaStepError(f"Node not found: {node_id}")
            node.status = "ACTIVE"
        return {"status": "SUCCEEDED", "node_id": node_id}

    def compensate(self, session, index, payload):
        node_id = payload["node_id"]
        if index == 0:
            resource = session.get(Node, node_id)
            if resource is not None and resource.status != "DEPROVISIONED":
                resource.status = "DEPROVISIONED"
                return {"status": "SUCCEEDED", "node_id": node_id}
        elif index == 1:
            resource = session.query(ProbeSlot).filter_by(node_id=node_id).one_or_none()
            if resource is not None and resource.active:
                resource.active = False
                return {"status": "SUCCEEDED", "node_id": node_id}
        else:
            resource = session.get(AlertRule, node_id)
            if resource is not None and resource.enabled:
                resource.enabled = False
                return {"status": "SUCCEEDED", "node_id": node_id}
        return {"status": "NO_OP_COMPENSATED", "node_id": node_id}