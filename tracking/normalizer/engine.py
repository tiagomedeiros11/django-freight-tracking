# -*- coding: utf-8 -*-
import logging
from tracking.domain.carrier import Carrier
from tracking.domain.shipment import Shipment
from tracking.domain.tracking_event import TrackingEvent
from tracking.domain.status_mapping import StatusMapping

logger = logging.getLogger(__name__)


class StatusNormalizer:
    """
    Receives raw events from an adapter, maps them to canonical statuses,
    and persists as TrackingEvent — skipping duplicates.
    """

    @classmethod
    def process_events(cls, shipment: Shipment, carrier: Carrier, raw_events: list) -> list:
        """
        Process a list of raw events and return the TrackingEvents created.

        Each item in raw_events must be a dict with:
            - original_status (str)
            - event_timestamp (datetime)
            - description     (str, optional)
            - location        (str, optional)
            - raw_payload     (dict, optional)
        """
        created_events = []

        for raw in raw_events:
            original_status = raw.get('original_status', '')
            event_timestamp = raw.get('event_timestamp')
            description = raw.get('description', '')
            location = raw.get('location', '')
            raw_payload = raw.get('raw_payload', {})

            unified_status = cls._map_status(carrier, original_status)
            if not unified_status:
                logger.warning(
                    'Carrier %s: status "%s" has no mapping — skipped',
                    carrier.code, original_status
                )
                continue

            # Deduplication: same shipment + timestamp + canonical status
            already_exists = TrackingEvent.objects.filter(
                shipment=shipment,
                carrier=carrier,
                event_timestamp=event_timestamp,
                unified_status=unified_status,
            ).exists()

            if already_exists:
                continue

            event = TrackingEvent.objects.create(
                shipment=shipment,
                carrier=carrier,
                unified_status=unified_status,
                original_status=original_status,
                description=description,
                location=location,
                event_timestamp=event_timestamp,
                raw_payload=raw_payload,
            )
            created_events.append(event)
            logger.info(
                'TrackingEvent created: shipment=%s carrier=%s status=%s ts=%s',
                shipment.id, carrier.code, unified_status, event_timestamp
            )

        return created_events

    @classmethod
    def _map_status(cls, carrier: Carrier, original_status: str) -> str | None:
        """Look up the canonical status via StatusMapping. Returns None if not found."""
        try:
            mapping = StatusMapping.objects.get(carrier=carrier, original_value=original_status)
            return mapping.unified_value
        except StatusMapping.DoesNotExist:
            return None
