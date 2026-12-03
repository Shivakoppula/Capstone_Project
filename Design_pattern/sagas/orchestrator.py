import logging
import random
import time
import traceback
from uuid import uuid4

from .models import OutboxEvent, SagaDeadLetter, SagaExecution, utc_now
from .steps import StepExecutor


logger = logging.getLogger(__name__)


class TargetOnboardingSaga:
    def __init__(self, session_factory, executor=None, sleep=time.sleep, base_delay=0.1):
        self.session_factory = session_factory
        self.executor = executor or StepExecutor(session_factory)
        self.sleep = sleep
        self.base_delay = base_delay

    def start(self, payload, correlation_id=None, saga_id=None):
        if not payload.get("node_id") or not payload.get("ip_address"):
            raise ValueError("node_id and ip_address are required")
        if not isinstance(payload.get("offline_threshold", 3), int) or payload.get("offline_threshold", 3) < 1:
            raise ValueError("offline_threshold must be a positive integer")
        saga_id = saga_id or str(uuid4())
        correlation_id = correlation_id or str(uuid4())
        with self.session_factory.begin() as session:
            session.add(SagaExecution(saga_id=saga_id, correlation_id=correlation_id,
                                      workflow_type="target_onboarding", status="PENDING",
                                      current_step=0, payload_json=payload))
        self.run(saga_id)
        return saga_id

    def run(self, saga_id):
        with self.session_factory.begin() as session:
            execution = session.get(SagaExecution, saga_id)
            if execution is None:
                raise ValueError(f"Unknown saga: {saga_id}")
            if execution.status not in ("PENDING", "RUNNING"):
                raise ValueError(f"Cannot run saga in state {execution.status}")
            execution.status = "RUNNING"
            current_step = execution.current_step
            correlation_id = execution.correlation_id
        logger.info("Saga running", extra={"saga_id": saga_id, "correlation_id": correlation_id})
        try:
            for index in range(current_step, len(self.executor.step_names)):
                self.executor.execute(saga_id, index)
        except Exception as error:
            with self.session_factory.begin() as session:
                execution = session.get(SagaExecution, saga_id)
                execution.status = "COMPENSATING"
                execution.error_reason = str(error)
                last_step = execution.current_step - 1
            logger.exception("Saga step failed", extra={"saga_id": saga_id, "correlation_id": correlation_id})
            self._compensate(saga_id, last_step)
            return
        with self.session_factory.begin() as session:
            session.get(SagaExecution, saga_id).status = "COMPLETED"

    def _compensate(self, saga_id, last_step):
        for index in range(last_step, -1, -1):
            for attempt in range(3):
                try:
                    self.executor.execute(saga_id, index, "COMPENSATE")
                    break
                except Exception:
                    failure_trace = traceback.format_exc()
                    if attempt < 2:
                        self.sleep(self.base_delay * (2 ** attempt) * random.uniform(0.5, 1.5))
                        continue
                    with self.session_factory.begin() as session:
                        execution = session.get(SagaExecution, saga_id)
                        execution.status = "COMPENSATION_FAILED"
                        session.add(SagaDeadLetter(saga_id=saga_id, failed_step_index=index,
                                                   traceback=failure_trace, payload=execution.payload_json))
                        session.add(OutboxEvent(event_type="SagaInterventionRequired",
                                                correlation_id=execution.correlation_id,
                                                payload={"saga_id": saga_id, "failed_step_index": index,
                                                         "priority": "HIGH"}))
                    return
        with self.session_factory.begin() as session:
            execution = session.get(SagaExecution, saga_id)
            execution.status = "ROLLED_BACK"
            for dead_letter in session.query(SagaDeadLetter).filter_by(saga_id=saga_id, resolved_at=None):
                dead_letter.resolved_at = utc_now()

    def resume_failed_compensation(self, saga_id):
        with self.session_factory.begin() as session:
            execution = session.get(SagaExecution, saga_id)
            if execution is None or execution.status not in ("COMPENSATION_FAILED", "COMPENSATING"):
                raise ValueError("Saga is not awaiting compensation recovery")
            if execution.status == "COMPENSATING":
                index = execution.current_step - 1
            else:
                dead_letter = (session.query(SagaDeadLetter).filter_by(saga_id=saga_id, resolved_at=None)
                               .order_by(SagaDeadLetter.id.desc()).first())
                if dead_letter is None:
                    raise ValueError("Saga has no unresolved dead letter")
                index = dead_letter.failed_step_index
            execution.status = "COMPENSATING"
        self._compensate(saga_id, index)