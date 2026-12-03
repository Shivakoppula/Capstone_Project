from Design_pattern.sagas.models import AlertRule, Node, OutboxEvent, ProbeSlot, SagaDeadLetter, SagaExecution, SagaStepLog
from Design_pattern.sagas.orchestrator import TargetOnboardingSaga
from Design_pattern.sagas.steps import SagaStepError, StepExecutor


PAYLOAD = {"node_id": "router-1", "ip_address": "192.0.2.1", "offline_threshold": 5}


class FaultyExecutor(StepExecutor):
    def __init__(self, factory, failures=0):
        super().__init__(factory)
        self.failures = failures
        self.attempts = 0

    def forward(self, session, index, payload):
        if index == 2:
            raise SagaStepError("alert service unavailable")
        return super().forward(session, index, payload)

    def compensate(self, session, index, payload):
        if index == 1:
            self.attempts += 1
            if self.attempts <= self.failures:
                raise SagaStepError("simulated deadlock")
        return super().compensate(session, index, payload)


def test_happy_path(session_factory):
    saga_id = TargetOnboardingSaga(session_factory).start(PAYLOAD, correlation_id="correlation-1")
    with session_factory() as session:
        assert session.get(SagaExecution, saga_id).status == "COMPLETED"
        assert session.get(Node, PAYLOAD["node_id"]).status == "ACTIVE"
        assert session.query(ProbeSlot).one().active
        assert session.get(AlertRule, PAYLOAD["node_id"]).enabled
        assert session.get(AlertRule, PAYLOAD["node_id"]).offline_threshold == 5
        assert {event.correlation_id for event in session.query(OutboxEvent)} == {"correlation-1"}


def test_failure_compensates_in_reverse_order(session_factory):
    executor = FaultyExecutor(session_factory)
    saga_id = TargetOnboardingSaga(session_factory, executor, sleep=lambda delay: None).start(PAYLOAD)
    with session_factory() as session:
        assert session.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert session.get(Node, PAYLOAD["node_id"]).status == "DEPROVISIONED"
        assert not session.query(ProbeSlot).one().active
        logs = session.query(SagaStepLog).filter_by(direction="COMPENSATE").order_by(SagaStepLog.id).all()
        assert [log.step_name for log in logs] == ["assign_probe_slot", "register_node"]


def test_transient_compensation_retries(session_factory):
    executor = FaultyExecutor(session_factory, failures=2)
    delays = []
    saga_id = TargetOnboardingSaga(session_factory, executor, sleep=delays.append).start(PAYLOAD)
    with session_factory() as session:
        assert session.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert session.query(SagaDeadLetter).count() == 0
    assert executor.attempts == 3
    assert len(delays) == 2
    assert 0.05 <= delays[0] <= 0.15 and 0.1 <= delays[1] <= 0.3


def test_persistent_failure_and_operator_recovery(session_factory):
    executor = FaultyExecutor(session_factory, failures=3)
    saga = TargetOnboardingSaga(session_factory, executor, sleep=lambda delay: None)
    saga_id = saga.start(PAYLOAD)
    with session_factory() as session:
        execution = session.get(SagaExecution, saga_id)
        dead_letter = session.query(SagaDeadLetter).one()
        assert execution.status == "COMPENSATION_FAILED"
        assert dead_letter.failed_step_index == 1
        assert "simulated deadlock" in dead_letter.traceback
        assert dead_letter.payload == PAYLOAD
        assert session.query(OutboxEvent).filter_by(event_type="SagaInterventionRequired").one().payload["priority"] == "HIGH"
        assert session.get(Node, PAYLOAD["node_id"]).status == "PROVISIONING"
    saga.resume_failed_compensation(saga_id)
    with session_factory() as session:
        assert session.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert session.query(SagaDeadLetter).one().resolved_at is not None
        assert not session.query(ProbeSlot).one().active
        assert session.get(Node, PAYLOAD["node_id"]).status == "DEPROVISIONED"


def test_resume_interrupted_compensation_from_next_step(session_factory):
    executor = FaultyExecutor(session_factory, failures=3)
    saga = TargetOnboardingSaga(session_factory, executor, sleep=lambda delay: None)
    saga_id = saga.start(PAYLOAD)
    with session_factory.begin() as session:
        session.get(SagaExecution, saga_id).status = "COMPENSATING"
    executor.execute(saga_id, 1, "COMPENSATE")
    saga.resume_failed_compensation(saga_id)
    with session_factory() as session:
        assert session.get(SagaExecution, saga_id).status == "ROLLED_BACK"
        assert session.get(Node, PAYLOAD["node_id"]).status == "DEPROVISIONED"
        assert session.query(SagaStepLog).filter_by(direction="COMPENSATE").count() == 2
        assert session.query(SagaDeadLetter).one().resolved_at is not None