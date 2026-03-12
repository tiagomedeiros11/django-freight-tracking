# -*- coding: utf-8 -*-
from abc import ABC, abstractmethod


class BaseTMSAdapter(ABC):
    """
    Base interface for all carrier adapters.

    Two operating modes:

    1. Pull per tracking number (e.g. Correios):
       - fetch_tracking(tracking_number) → raw_data
       - parse_events(raw_data) → list of normalized event dicts

    2. Bulk polling (e.g. Global Cargo):
       - supports_bulk_polling = True
       - fetch_new_occurrences(since_id) → (occurrences, last_id)
       - parse_occurrence(occurrence) → normalized event dict or None

    The orchestrator (poll_all_carriers task) checks supports_bulk_polling
    and routes to the appropriate strategy automatically.
    """

    supports_bulk_polling = False

    def __init__(self, carrier):
        self.carrier = carrier
        self.config = carrier.config

    # ── Mode 1: Pull per tracking number ──────────────────────────────────

    def fetch_tracking(self, tracking_number: str) -> dict:
        raise NotImplementedError(
            f'{self.__class__.__name__} does not implement fetch_tracking()'
        )

    def parse_events(self, raw_data: dict) -> list:
        raise NotImplementedError(
            f'{self.__class__.__name__} does not implement parse_events()'
        )

    # ── Mode 2: Bulk polling ───────────────────────────────────────────────

    def fetch_new_occurrences(self, since_id: int = None) -> tuple:
        """
        Fetch all new occurrences since since_id (exclusive).
        Returns: (list_of_raw_occurrences, last_seen_id)
        """
        raise NotImplementedError(
            f'{self.__class__.__name__} does not implement fetch_new_occurrences()'
        )

    def parse_occurrence(self, occurrence: dict) -> dict | None:
        """
        Convert a raw bulk occurrence into a normalized dict.
        Return None to skip the occurrence.

        The returned dict must contain:
            - invoice_key    (str): NF-e 44-digit key (preferred for matching)
            - invoice_number (str): short NF number (fallback)
            - tracking_number (str): key used to create/find the Shipment
            - original_status (str)
            - event_timestamp (datetime)
            - description (str)
            - location (str)
            - raw_payload (dict)
        """
        raise NotImplementedError(
            f'{self.__class__.__name__} does not implement parse_occurrence()'
        )
