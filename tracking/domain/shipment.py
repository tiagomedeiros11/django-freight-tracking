# -*- coding: utf-8 -*-
from django.db import models
from .carrier import Carrier


class Shipment(models.Model):
    """
    Represents a shipment being tracked by a carrier.

    Intentionally decoupled from any specific Order model — any external entity
    can generate a Shipment by providing a generic reference_id.

    Bulk mode (e.g. Global Cargo): tracking_number = NF-e number or invoice key
    Pull mode (e.g. Correios):     tracking_number = carrier tracking code (AA123456789BR)
    """
    carrier = models.ForeignKey(Carrier, on_delete=models.PROTECT, related_name='shipments')
    tracking_number = models.CharField(max_length=100)
    reference_id = models.IntegerField(
        db_index=True, null=True, blank=True,
        help_text='ID of the originating entity (e.g. Order.id). Optional.'
    )
    is_active = models.BooleanField(default=True, help_text='Set to False when delivered or cancelled')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'tracking'
        db_table = 'shipments'
        unique_together = ('carrier', 'tracking_number')

    def __str__(self):
        return f'{self.carrier.code} | {self.tracking_number}'
