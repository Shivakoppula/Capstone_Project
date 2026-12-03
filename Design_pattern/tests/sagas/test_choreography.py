from Design_pattern.sagas.choreography import (EscalationFailed, IncidentService, InProcessEventBus,
                                               NotificationService, OutboxPublisher, ProbeMarkedOffline)
from Design_pattern.sagas.models import Incident, OutboxEvent, ProcessedEvent


def test_failure_correlation_causation_and_deduplication(session_factory):
    bus = InProcessEventBus()
    IncidentService(session_factory, bus)
    attempts = []

    def fail(event):
        attempts.append(event.event_id)
        raise RuntimeError("webhook unavailable")

    NotificationService(session_factory, bus, fail)
    original = ProbeMarkedOffline(correlation_id="correlation-1", node_id="router-1")
    bus.publish(original)
    bus.publish(original)
    publisher = OutboxPublisher(session_factory, bus)
    assert publisher.publish_pending() == 2
    assert publisher.publish_pending() == 0
    with session_factory() as session:
        incident = session.query(Incident).one()
        assert incident.status == "ESCALATION_UNDELIVERED"
        assert not incident.auto_paging
        opened, failed = session.query(OutboxEvent).order_by(OutboxEvent.id).all()
        assert opened.correlation_id == failed.correlation_id == original.correlation_id
        assert opened.payload["causation_id"] == original.event_id
        assert failed.payload["causation_id"] == opened.payload["event_id"]
        failure = EscalationFailed.model_validate(failed.payload)
    assert len(attempts) == 3
    bus.publish(failure)
    with session_factory() as session:
        assert session.query(ProcessedEvent).filter_by(consumer="incident.compensate").count() == 1
        assert session.query(OutboxEvent).count() == 2


def test_successful_notification(session_factory):
    bus = InProcessEventBus()
    IncidentService(session_factory, bus)
    deliveries = []
    NotificationService(session_factory, bus, deliveries.append)
    original = ProbeMarkedOffline(correlation_id="correlation-2", node_id="router-2")
    bus.publish(original)
    assert OutboxPublisher(session_factory, bus).publish_pending() == 2
    with session_factory() as session:
        assert session.query(Incident).one().status == "OPEN"
        opened, notified = session.query(OutboxEvent).order_by(OutboxEvent.id).all()
        assert notified.event_type == "EscalationNotified"
        assert notified.payload["causation_id"] == opened.payload["event_id"]
        assert notified.correlation_id == original.correlation_id
    assert len(deliveries) == 1