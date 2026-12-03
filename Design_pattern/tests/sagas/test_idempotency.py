import pytest

from Design_pattern.sagas.models import IdempotencyRecord, Node, OutboxEvent, ProbeSlot, SagaExecution, SagaStepLog
from Design_pattern.sagas.steps import StepExecutor


@pytest.fixture
def executor(session_factory):
    with session_factory.begin() as session:
        session.add(SagaExecution(saga_id="saga-1", correlation_id="correlation-1", workflow_type="target_onboarding",
                                  status="RUNNING", current_step=0,
                                  payload_json={"node_id": "node-1", "ip_address": "192.0.2.1"}))
    return StepExecutor(session_factory)


def test_duplicate_forward_and_compensation(session_factory, executor):
    executor.execute("saga-1", 0)
    first = executor.execute("saga-1", 1)
    assert executor.execute("saga-1", 1) == first
    compensated = executor.execute("saga-1", 1, "COMPENSATE")
    assert executor.execute("saga-1", 1, "COMPENSATE") == compensated
    with session_factory() as session:
        assert session.query(ProbeSlot).count() == 1
        assert session.query(OutboxEvent).filter_by(event_type="ProbeSlotAssigned").count() == 1
        assert session.query(OutboxEvent).filter_by(event_type="StepCompensated").count() == 1
        assert session.get(IdempotencyRecord, "saga-1:assign_probe_slot:FORWARD").status == "SUCCEEDED"


def test_compensating_unexecuted_step_is_noop(session_factory, executor):
    result = executor.execute("saga-1", 1, "COMPENSATE")
    assert result["status"] == "NO_OP_COMPENSATED"
    assert executor.execute("saga-1", 1, "COMPENSATE") == result
    with session_factory() as session:
        assert session.query(ProbeSlot).count() == 0
        assert session.query(SagaStepLog).one().status == "NO_OP_COMPENSATED"
        assert session.query(OutboxEvent).count() == 1


def test_failed_mutation_rolls_back_guard_and_outbox(session_factory, executor):
    with session_factory.begin() as session:
        session.add(Node(node_id="node-1", ip_address="192.0.2.1", status="ACTIVE"))
    with pytest.raises(Exception):
        executor.execute("saga-1", 0)
    with session_factory() as session:
        assert session.get(IdempotencyRecord, "saga-1:register_node:FORWARD") is None
        assert session.query(OutboxEvent).count() == 0
        assert session.query(SagaStepLog).count() == 0