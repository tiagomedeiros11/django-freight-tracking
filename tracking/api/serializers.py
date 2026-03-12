# -*- coding: utf-8 -*-
from rest_framework import serializers
from tracking.domain.carrier import Carrier
from tracking.domain.tracking_event import TrackingEvent
from tracking.domain.status_mapping import StatusMapping


class CarrierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Carrier
        fields = ['id', 'code', 'name', 'is_active', 'polling_interval', 'created', 'updated']


class TrackingEventSerializer(serializers.ModelSerializer):
    carrier_code = serializers.CharField(source='carrier.code', read_only=True)
    carrier_name = serializers.CharField(source='carrier.name', read_only=True)
    reference_id = serializers.IntegerField(source='shipment.reference_id', read_only=True)
    tracking_number = serializers.CharField(source='shipment.tracking_number', read_only=True)

    class Meta:
        model = TrackingEvent
        fields = [
            'id', 'reference_id', 'tracking_number', 'carrier_code', 'carrier_name',
            'unified_status', 'original_status',
            'description', 'location', 'event_timestamp', 'created',
        ]


class StatusMappingSerializer(serializers.ModelSerializer):
    carrier_code = serializers.CharField(source='carrier.code', read_only=True)

    class Meta:
        model = StatusMapping
        fields = ['id', 'carrier_code', 'original_value', 'unified_value']
