# -*- coding: utf-8 -*-
from django.db import models


class Invoice(models.Model):
    """
    Represents a fiscal invoice (NF-e) that can be matched against carrier occurrences.

    In bulk polling mode, carriers report events by invoice key or number.
    This model is the lookup table that connects carrier data to your orders.

    In a real integration:
      - invoice_key  = NF-e 44-digit access key (chave de acesso)
      - invoice_number = shorter NF number used as fallback
      - reference_id = your internal Order/OS ID

    Populate this table whenever a new invoice is issued for an order.
    """
    invoice_key = models.CharField(
        max_length=44, blank=True, db_index=True,
        help_text='NF-e 44-digit access key (unambiguous, preferred for matching)'
    )
    invoice_number = models.CharField(
        max_length=20, blank=True, db_index=True,
        help_text='Short NF number — used as fallback if invoice_key is unavailable'
    )
    reference_id = models.IntegerField(
        null=True, blank=True, db_index=True,
        help_text='ID of the related order in your system'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'tracking'
        db_table = 'tracking_invoices'

    def __str__(self):
        return f'NF {self.invoice_number} (key: {self.invoice_key[:10]}...)'
