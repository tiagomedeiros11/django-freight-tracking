from django.contrib import admin
from tracking.domain.carrier import Carrier
from tracking.domain.shipment import Shipment
from tracking.domain.tracking_event import TrackingEvent
from tracking.domain.status_mapping import StatusMapping
from tracking.domain.invoice import Invoice


@admin.register(Carrier)
class CarrierAdmin(admin.ModelAdmin):
    list_display = ['code', 'name', 'is_active', 'polling_interval', 'last_polled_id', 'updated']
    list_filter = ['is_active']
    search_fields = ['code', 'name']


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ['tracking_number', 'carrier', 'reference_id', 'is_active', 'created_at']
    list_filter = ['carrier', 'is_active']
    search_fields = ['tracking_number']


@admin.register(TrackingEvent)
class TrackingEventAdmin(admin.ModelAdmin):
    list_display = ['shipment', 'carrier', 'unified_status', 'original_status', 'location', 'event_timestamp']
    list_filter = ['carrier', 'unified_status']
    search_fields = ['original_status', 'description']
    readonly_fields = ['raw_payload']


@admin.register(StatusMapping)
class StatusMappingAdmin(admin.ModelAdmin):
    list_display = ['carrier', 'original_value', 'unified_value']
    list_filter = ['carrier', 'unified_value']
    search_fields = ['original_value']


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ['invoice_number', 'invoice_key', 'reference_id', 'created_at']
    search_fields = ['invoice_number', 'invoice_key']
