# -*- coding: utf-8 -*-
from django.db import models
from .carrier import Carrier
from .tracking_event import UnifiedStatus


class StatusMapping(models.Model):
    carrier = models.ForeignKey(Carrier, on_delete=models.CASCADE, related_name='status_mappings')
    original_value = models.CharField(max_length=255, help_text='Raw status string from the carrier API')
    unified_value = models.CharField(max_length=30, choices=UnifiedStatus.choices)

    class Meta:
        app_label = 'tracking'
        db_table = 'tracking_status_mappings'
        unique_together = ('carrier', 'original_value')

    def __str__(self):
        return f'{self.carrier.code}: "{self.original_value}" → {self.unified_value}'
