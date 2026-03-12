# -*- coding: utf-8 -*-
import logging
from celery import shared_task
from tracking.domain.carrier import Carrier
from tracking.domain.shipment import Shipment
from tracking.domain.tracking_event import TrackingEvent
from tracking.domain.invoice import Invoice
from tracking.adapters.factory import AdapterFactory
from tracking.normalizer.engine import StatusNormalizer

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def poll_all_carriers(self):
    """
    Triggered by Celery Beat every 5 minutes.
    Routes each active carrier to the correct polling mode: bulk or pull-per-tracking.
    """
    carriers = Carrier.objects.filter(is_active=True)
    for carrier in carriers:
        try:
            adapter = AdapterFactory.create(carrier)
        except Exception as exc:
            logger.error('Failed to create adapter for carrier %s: %s', carrier.code, exc)
            continue

        if adapter.supports_bulk_polling:
            poll_carrier_bulk.delay(carrier.id)
        else:
            poll_carrier_pull.delay(carrier.id)

        logger.info('Task queued for carrier: %s (bulk=%s)', carrier.code, adapter.supports_bulk_polling)


# ── Bulk mode (e.g. Global Cargo) ─────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def poll_carrier_bulk(self, carrier_id: int):
    """
    Fetch ALL new occurrences from the carrier since the last polling cursor.
    For each occurrence, attempts to match against a known Invoice in the system
    and automatically creates Shipment + TrackingEvent.

    Efficiency: a single API call covers all shipments regardless of volume.
    """
    try:
        carrier = Carrier.objects.get(id=carrier_id)
    except Carrier.DoesNotExist:
        logger.error('Carrier id=%s not found', carrier_id)
        return

    try:
        adapter = AdapterFactory.create(carrier)
    except Exception as exc:
        logger.error('Failed to create adapter for carrier %s: %s', carrier.code, exc)
        raise self.retry(exc=exc)

    since_id = carrier.last_polled_id
    logger.info('Carrier %s: fetching occurrences since id=%s', carrier.code, since_id)

    try:
        occurrences, last_id = adapter.fetch_new_occurrences(since_id=since_id)
    except Exception as exc:
        logger.error('Carrier %s: failed to fetch occurrences: %s', carrier.code, exc)
        raise self.retry(exc=exc)

    if not occurrences:
        logger.info('Carrier %s: no new occurrences', carrier.code)
        return

    created_total = 0
    shipments_created = 0

    for raw_occurrence in occurrences:
        parsed = adapter.parse_occurrence(raw_occurrence)
        if not parsed:
            continue

        invoice_key = parsed.get('invoice_key', '')
        invoice_number = parsed.get('invoice_number', '')

        invoice = _find_invoice(invoice_key, invoice_number)
        if not invoice:
            logger.debug(
                'Carrier %s: invoice %s / key %s not found in system — skipped',
                carrier.code, invoice_number, invoice_key[:20] if invoice_key else ''
            )
            continue

        shipment, created = Shipment.objects.get_or_create(
            carrier=carrier,
            tracking_number=invoice_number or invoice_key,
            defaults={'reference_id': invoice.reference_id, 'is_active': True},
        )
        if created:
            shipments_created += 1
            logger.info('Shipment created: carrier=%s invoice=%s ref=%s',
                        carrier.code, invoice_number, invoice.reference_id)

        new_events = StatusNormalizer.process_events(shipment, carrier, [parsed])
        created_total += len(new_events)

    # Persist cursor for next polling cycle
    if last_id and (carrier.last_polled_id is None or last_id > carrier.last_polled_id):
        Carrier.objects.filter(id=carrier.id).update(last_polled_id=last_id)

    logger.info(
        'Carrier %s: %d occurrence(s) processed | %d shipment(s) created | %d new event(s)',
        carrier.code, len(occurrences), shipments_created, created_total
    )


# ── Pull mode (e.g. Correios) ──────────────────────────────────────────────────

@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def poll_carrier_pull(self, carrier_id: int):
    """
    Fetch tracking data for each active Shipment of this carrier.
    Used by carriers that require an explicit tracking code per request.
    """
    try:
        carrier = Carrier.objects.get(id=carrier_id)
    except Carrier.DoesNotExist:
        logger.error('Carrier id=%s not found', carrier_id)
        return

    try:
        adapter = AdapterFactory.create(carrier)
    except Exception as exc:
        logger.error('Failed to create adapter for carrier %s: %s', carrier.code, exc)
        raise self.retry(exc=exc)

    shipments = Shipment.objects.filter(carrier=carrier, is_active=True)
    if not shipments.exists():
        logger.info('Carrier %s: no active shipments to track', carrier.code)
        return

    for shipment in shipments:
        try:
            raw_data = adapter.fetch_tracking(shipment.tracking_number)
            raw_events = adapter.parse_events(raw_data)
            created = StatusNormalizer.process_events(shipment, carrier, raw_events)
            logger.info('Carrier %s | shipment %s | %d new event(s)',
                        carrier.code, shipment.tracking_number, len(created))
        except Exception as exc:
            logger.error('Error | carrier=%s shipment=%s tracking=%s: %s',
                         carrier.code, shipment.id, shipment.tracking_number, exc)


# ── Helpers ────────────────────────────────────────────────────────────────────

def _find_invoice(invoice_key: str, invoice_number: str):
    """
    Look up an Invoice by key (preferred, unambiguous) or number (fallback).

    invoice_key is the 44-digit NF-e access key — globally unique.
    invoice_number is the shorter NF number — may collide across companies,
    so it's only used when the key is unavailable.
    """
    if invoice_key:
        invoice = Invoice.objects.filter(invoice_key=invoice_key).first()
        if invoice:
            return invoice

    if invoice_number:
        invoice = Invoice.objects.filter(invoice_number=invoice_number).first()
        if invoice:
            return invoice

    return None
