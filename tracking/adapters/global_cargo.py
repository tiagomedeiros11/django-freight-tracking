# -*- coding: utf-8 -*-
import logging
import time
from datetime import datetime
import requests
from .base import BaseTMSAdapter

logger = logging.getLogger(__name__)


class GlobalCargoAdapter(BaseTMSAdapter):
    """
    Adapter for Global Cargo carrier (bulk polling mode).

    API: cursor-based pagination — returns all occurrences since a given ID.
    Auth: static Bearer token.

    Bulk polling means a single API call fetches events for ALL shipments at once,
    making it far more efficient than polling per tracking number.

    carrier.config keys:
        API_URL          → full URL of the occurrences endpoint
        TOKEN            → Bearer token
        SINCE_BOOTSTRAP  → ISO 8601 date used on first run (no cursor yet)
                           e.g. "2024-01-01T00:00:00-03:00"
                           Without this, the first run only returns recent records.

    Rate limit: ~2s between requests from the same IP.
    """

    supports_bulk_polling = True

    def fetch_new_occurrences(self, since_id: int = None) -> tuple:
        """
        Fetch all new occurrences since since_id, paginating until exhausted.

        Logic:
          - since_id set  → uses cursor (incremental)
          - since_id None → uses SINCE_BOOTSTRAP if configured (full history on first run)

        Returns: (list_of_occurrences, last_seen_id)
        """
        api_url = self.config.get('API_URL', '')
        token = self.config.get('TOKEN', '')
        headers = {'Authorization': f'Bearer {token}'}
        since_bootstrap = self.config.get('SINCE_BOOTSTRAP', '')

        all_occurrences = []
        last_id_seen = since_id
        page = 0

        while True:
            params = {}
            if since_id:
                params['start'] = since_id
            elif since_bootstrap and page == 0:
                params['since'] = since_bootstrap

            try:
                resp = requests.get(api_url, headers=headers, params=params, timeout=30)
                resp.raise_for_status()
                if not resp.content:
                    logger.debug('GlobalCargo: empty response — no new occurrences after id=%s', since_id)
                    break
                data = resp.json()
            except Exception as exc:
                logger.error('GlobalCargo: error fetching occurrences (page %d): %s', page, exc)
                break

            occurrences = data.get('data', [])
            paging = data.get('paging', {})

            if not occurrences:
                break

            all_occurrences.extend(occurrences)

            page_max_id = max(oc.get('id', 0) for oc in occurrences)
            if last_id_seen is None or page_max_id > last_id_seen:
                last_id_seen = page_max_id

            next_id = paging.get('next_id')
            if not next_id or paging.get('size', 0) < paging.get('per', 20):
                break

            since_id = next_id
            page += 1
            logger.debug('GlobalCargo: page %d — %d occurrences, next_id=%s', page, len(occurrences), next_id)
            time.sleep(5)  # rate limit: max 1 req/2s, using 5s for safety margin

        logger.info('GlobalCargo: %d new occurrence(s) found', len(all_occurrences))
        return all_occurrences, last_id_seen

    def parse_occurrence(self, occurrence: dict) -> dict | None:
        """Convert a raw occurrence to a normalized dict. Returns None if data is insufficient."""
        invoice = occurrence.get('invoice') or {}
        occurrence_info = occurrence.get('occurrence') or {}
        freight = occurrence.get('freight') or {}

        invoice_key = invoice.get('key', '')
        invoice_number = invoice.get('number', '')
        original_status = occurrence_info.get('description', '')
        occurrence_at = occurrence.get('occurrence_at', '')

        if not original_status or not occurrence_at:
            return None

        try:
            event_timestamp = datetime.fromisoformat(occurrence_at).replace(tzinfo=None)
        except (ValueError, AttributeError):
            logger.warning('GlobalCargo: invalid timestamp "%s" — skipped', occurrence_at)
            return None

        receiver = occurrence.get('receiver') or ''
        description = original_status
        if receiver:
            description += f' | Receiver: {receiver}'

        corporation = freight.get('corporation') or {}
        state = (corporation.get('address') or {}).get('state') or {}
        location = state.get('code', '')

        return {
            'invoice_key': invoice_key,
            'invoice_number': invoice_number,
            'tracking_number': invoice_number,
            'original_status': original_status,
            'event_timestamp': event_timestamp,
            'description': description,
            'location': location,
            'raw_payload': occurrence,
        }

    def fetch_tracking(self, tracking_number: str, query_type: str = 'invoice_key') -> dict:
        """Point query by invoice key, order number, or CT-e key."""
        api_url = self.config.get('API_URL', '')
        token = self.config.get('TOKEN', '')
        headers = {'Authorization': f'Bearer {token}'}
        params = {query_type: tracking_number}
        response = requests.get(api_url, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def parse_events(self, raw_data: dict) -> list:
        events = []
        for occurrence in raw_data.get('data', []):
            parsed = self.parse_occurrence(occurrence)
            if parsed:
                events.append(parsed)
        return events
