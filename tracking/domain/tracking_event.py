# -*- coding: utf-8 -*-
from django.db import models
from .carrier import Carrier


class UnifiedStatus(models.TextChoices):
    CREATED      = 'CREATED',      'Order created'
    COLLECTED    = 'COLLECTED',    'Collected'
    IN_TRANSIT   = 'IN_TRANSIT',   'In transit'
    OUT_FOR_DEL  = 'OUT_FOR_DELIVERY', 'Out for delivery'
    DELIVERED    = 'DELIVERED',    'Delivered'
    FAILED_DEL   = 'FAILED_DELIVERY',  'Failed delivery'
    RETURNED     = 'RETURNED',     'Returned'
    CANCELLED    = 'CANCELLED',    'Cancelled'


class TrackingEvent(models.Model):
    shipment = models.ForeignKey(
        'tracking.Shipment',
        on_delete=models.CASCADE,
        related_name='events',
        null=True, blank=True,
    )
    carrier = models.ForeignKey(Carrier, on_delete=models.PROTECT, related_name='events')
    unified_status = models.CharField(max_length=30, choices=UnifiedStatus.choices)
    original_status = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    location = models.CharField(max_length=255, blank=True)
    event_timestamp = models.DateTimeField()
    raw_payload = models.JSONField(default=dict)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        app_label = 'tracking'
        db_table = 'tracking_events'
        ordering = ['-event_timestamp']

    def __str__(self):
        return f'Shipment {self.shipment_id} | {self.unified_status} | {self.event_timestamp}'
