# -*- coding: utf-8 -*-
"""
Run tracking polling synchronously (without Celery).
Useful for local testing and initial data bootstrap.

Usage:
    python manage.py run_polling
    python manage.py run_polling --carrier global_cargo
    python manage.py run_polling --carrier correios
    python manage.py run_polling --carrier global_cargo --dry-run
"""
from django.core.management.base import BaseCommand
from tracking.domain.carrier import Carrier
from tracking.domain.shipment import Shipment
from tracking.adapters.factory import AdapterFactory
from tracking.normalizer.engine import StatusNormalizer
from tracking.tasks.polling import _find_invoice


class Command(BaseCommand):
    help = 'Run tracking polling synchronously (without Celery)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--carrier',
            help='Carrier code (e.g. global_cargo, correios). Default: all active carriers.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Fetch and display occurrences without persisting anything.',
        )

    def handle(self, *args, **options):
        carrier_filter = options.get('carrier')
        dry_run = options['dry_run']

        if dry_run:
            self.stdout.write(self.style.WARNING('\n  [DRY-RUN] No changes will be saved.\n'))

        qs = Carrier.objects.filter(is_active=True)
        if carrier_filter:
            qs = qs.filter(code=carrier_filter)

        if not qs.exists():
            self.stdout.write(self.style.ERROR('  No active carriers found.'))
            return

        for carrier in qs:
            self.stdout.write('\n' + '─' * 60)
            self.stdout.write(self.style.HTTP_INFO(f'  {carrier.name.upper()} ({carrier.code})'))
            self.stdout.write('─' * 60)

            try:
                adapter = AdapterFactory.create(carrier)
            except Exception as exc:
                self.stdout.write(self.style.ERROR(f'  ✗ Failed to create adapter: {exc}'))
                continue

            if adapter.supports_bulk_polling:
                self._run_bulk(carrier, adapter, dry_run)
            else:
                self._run_per_shipment(carrier, adapter, dry_run)

        self.stdout.write(self.style.SUCCESS('\n  Polling complete!\n'))

    # ── Bulk (e.g. Global Cargo) ───────────────────────────────────────────────

    def _run_bulk(self, carrier, adapter, dry_run):
        since_id = carrier.last_polled_id
        self.stdout.write(f'  Mode: BULK | cursor: last_polled_id={since_id}')

        try:
            occurrences, last_id = adapter.fetch_new_occurrences(since_id=since_id)
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f'  ✗ Error fetching occurrences: {exc}'))
            return

        self.stdout.write(f'  Occurrences received: {len(occurrences)}')
        if not occurrences:
            self.stdout.write('  No new occurrences.')
            return

        created_events = 0
        created_shipments = 0
        skipped = 0

        for raw in occurrences:
            parsed = adapter.parse_occurrence(raw)
            if not parsed:
                continue

            invoice_key = parsed.get('invoice_key', '')
            invoice_number = parsed.get('invoice_number', '')
            invoice = _find_invoice(invoice_key, invoice_number)

            if not invoice:
                skipped += 1
                continue

            tracking_number = invoice_number or invoice_key
            self.stdout.write(
                self.style.SUCCESS(
                    f'  ✓ Invoice {invoice_number} → ref={invoice.reference_id} | '
                    f'status: "{parsed.get("original_status", "")}"'
                )
            )

            if dry_run:
                continue

            shipment, s_created = Shipment.objects.get_or_create(
                carrier=carrier,
                tracking_number=tracking_number,
                defaults={'reference_id': invoice.reference_id, 'is_active': True},
            )
            if s_created:
                created_shipments += 1

            new_events = StatusNormalizer.process_events(shipment, carrier, [parsed])
            created_events += len(new_events)

        if not dry_run and last_id and (carrier.last_polled_id is None or last_id > carrier.last_polled_id):
            Carrier.objects.filter(id=carrier.id).update(last_polled_id=last_id)
            self.stdout.write(f'  Cursor updated: last_polled_id={last_id}')

        self.stdout.write('─' * 60)
        self.stdout.write(self.style.SUCCESS(
            f'  Result: {len(occurrences)} received | '
            f'{skipped} unmatched | '
            f'{created_shipments} shipments created | '
            f'{created_events} new events'
        ))

    # ── Pull per shipment (e.g. Correios) ──────────────────────────────────────

    def _run_per_shipment(self, carrier, adapter, dry_run):
        self.stdout.write('  Mode: PULL PER SHIPMENT')

        shipments = Shipment.objects.filter(carrier=carrier, is_active=True)
        if not shipments.exists():
            self.stdout.write('  No active shipments to track.')
            self.stdout.write('  → Create a Shipment with a tracking_number to get started.')
            return

        self.stdout.write(f'  Active shipments: {shipments.count()}')

        for shipment in shipments:
            self.stdout.write(f'\n  Tracking: {shipment.tracking_number}')
            try:
                raw_data = adapter.fetch_tracking(shipment.tracking_number)
                raw_events = adapter.parse_events(raw_data)
                self.stdout.write(f'  Events received: {len(raw_events)}')

                for ev in raw_events:
                    self.stdout.write(
                        f'    {ev.get("event_timestamp", "")} — '
                        f'"{ev.get("original_status", "")}" | {ev.get("location", "")}'
                    )

                if not dry_run:
                    created = StatusNormalizer.process_events(shipment, carrier, raw_events)
                    self.stdout.write(self.style.SUCCESS(
                        f'  ✓ {len(created)} new event(s) saved'
                    ))
            except Exception as exc:
                self.stdout.write(self.style.ERROR(f'  ✗ Error: {exc}'))
