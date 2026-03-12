# -*- coding: utf-8 -*-
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from tracking.domain.carrier import Carrier
from tracking.domain.tracking_event import TrackingEvent
from tracking.domain.status_mapping import StatusMapping
from .serializers import CarrierSerializer, TrackingEventSerializer, StatusMappingSerializer


class CarrierViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Carrier.objects.filter(is_active=True)
    serializer_class = CarrierSerializer


class TrackingEventViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = TrackingEventSerializer

    def get_queryset(self):
        reference_id = self.kwargs.get('reference_id')
        return TrackingEvent.objects.filter(
            shipment__reference_id=reference_id
        ).select_related('carrier')

    @action(detail=False, methods=['get'], url_path='status')
    def status(self, request, reference_id=None):
        """Return only the most recent event (current status) for the given reference."""
        event = TrackingEvent.objects.filter(
            shipment__reference_id=reference_id
        ).select_related('carrier').first()

        if not event:
            return Response({'detail': 'No tracking events found.'}, status=404)

        return Response(TrackingEventSerializer(event).data)


class StatusMappingViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StatusMapping.objects.select_related('carrier').all()
    serializer_class = StatusMappingSerializer
