from collections import defaultdict
from datetime import datetime
from typing import Callable
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError

from .models import Incident, OutboxEvent, ProcessedEvent, utc_now


class EventEnvelope(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    correlation_id: str
    causation_id: str | None = None
    timestamp: datetime = Field(default_factory=utc_now)


class ProbeMarkedOffline(EventEnvelope):
    node_id: str


class IncidentOpened(EventEnvelope):
    node_id: str
    incident_id: str


class EscalationNotified(EventEnvelope):
    incident_id: str


class EscalationFailed(EventEnvelope):
    incident_id: str
    reason: str


EVENT_TYPES = {event.__name__: event for event in
               (ProbeMarkedOffline, IncidentOpened, EscalationNotified, EscalationFailed)}


def enqueue(session, event):
    session.add(OutboxEvent(event_type=type(event).__name__, correlation_id=event.correlation_id,
                            payload=event.model_dump(mode="json")))


class InProcessEventBus:
    def __init__(self):
        self.handlers = defaultdict(list)

    def subscribe(self, event_type, handler: Callable):
        self.handlers[event_type].append(handler)

    def publish(self, event):
        for handler in self.handlers[type(event)]:
            handler(event)


class OutboxPublisher:
    def __init__(self, session_factory, bus):
        self.session_factory = session_factory
        self.bus = bus

    def publish_pending(self):
        published = 0
        while True:
            with self.session_factory() as session:
                row = (session.query(OutboxEvent).filter(OutboxEvent.published_at.is_(None),
                                                        OutboxEvent.event_type.in_(EVENT_TYPES))
                       .order_by(OutboxEvent.id).first())
                if row is None:
                    return published
                row_id = row.id
                event = EVENT_TYPES[row.event_type].model_validate(row.payload)
            self.bus.publish(event)
            with self.session_factory.begin() as session:
                session.get(OutboxEvent, row_id).published_at = utc_now()
            published += 1


class IncidentService:
    def __init__(self, session_factory, bus):
        self.session_factory = session_factory
        bus.subscribe(ProbeMarkedOffline, self.open_incident)
        bus.subscribe(EscalationFailed, self.compensate)

    def open_incident(self, event):
        try:
            with self.session_factory.begin() as session:
                session.add(ProcessedEvent(consumer="incident.open", event_id=event.event_id))
                session.flush()
                incident_id = str(uuid4())
                session.add(Incident(incident_id=incident_id, node_id=event.node_id,
                                     correlation_id=event.correlation_id, status="OPEN", auto_paging=True))
                enqueue(session, IncidentOpened(correlation_id=event.correlation_id, causation_id=event.event_id,
                                               node_id=event.node_id, incident_id=incident_id))
        except IntegrityError:
            with self.session_factory() as session:
                if not session.query(ProcessedEvent).filter_by(consumer="incident.open", event_id=event.event_id).first():
                    raise

    def compensate(self, event):
        try:
            with self.session_factory.begin() as session:
                session.add(ProcessedEvent(consumer="incident.compensate", event_id=event.event_id))
                session.flush()
                incident = session.get(Incident, event.incident_id)
                if incident is None:
                    raise ValueError(f"Unknown incident: {event.incident_id}")
                incident.status = "ESCALATION_UNDELIVERED"
                incident.auto_paging = False
        except IntegrityError:
            with self.session_factory() as session:
                if not session.query(ProcessedEvent).filter_by(consumer="incident.compensate", event_id=event.event_id).first():
                    raise


class NotificationService:
    def __init__(self, session_factory, bus, gateway, max_attempts=3):
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.session_factory = session_factory
        self.gateway = gateway
        self.max_attempts = max_attempts
        bus.subscribe(IncidentOpened, self.notify)

    def notify(self, event):
        try:
            with self.session_factory.begin() as session:
                session.add(ProcessedEvent(consumer="notification.notify", event_id=event.event_id))
                session.flush()
                for attempt in range(self.max_attempts):
                    try:
                        self.gateway(event)
                        outgoing = EscalationNotified(correlation_id=event.correlation_id,
                                                       causation_id=event.event_id, incident_id=event.incident_id)
                        break
                    except Exception as error:
                        if attempt == self.max_attempts - 1:
                            outgoing = EscalationFailed(correlation_id=event.correlation_id,
                                                        causation_id=event.event_id, incident_id=event.incident_id,
                                                        reason=str(error))
                enqueue(session, outgoing)
        except IntegrityError:
            with self.session_factory() as session:
                if not session.query(ProcessedEvent).filter_by(consumer="notification.notify", event_id=event.event_id).first():
                    raise