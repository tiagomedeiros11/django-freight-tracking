# -*- coding: utf-8 -*-
from django.db import models


class Carrier(models.Model):
    code = models.SlugField(unique=True, max_length=50)
    name = models.CharField(max_length=100)
    adapter_class = models.CharField(
        max_length=200,
        help_text='Full Python import path, e.g. tracking.adapters.global_cargo.GlobalCargoAdapter'
    )
    is_active = models.BooleanField(default=True)
    polling_interval = models.PositiveIntegerField(default=300, help_text='Polling interval in seconds')
    config = models.JSONField(default=dict, help_text='Carrier credentials and settings (URL, token, etc.)')
    last_polled_id = models.BigIntegerField(
        null=True, blank=True,
        help_text='Pagination cursor — ID of the last processed occurrence (bulk mode only)'
    )
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        app_label = 'tracking'
        db_table = 'tracking_carriers'

    def __str__(self):
        return f'{self.name} ({self.code})'
