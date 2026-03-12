# -*- coding: utf-8 -*-
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .viewsets import CarrierViewSet, TrackingEventViewSet, StatusMappingViewSet

router = DefaultRouter()
router.register(r'carriers', CarrierViewSet, basename='carrier')
router.register(r'status-mappings', StatusMappingViewSet, basename='status-mapping')

urlpatterns = [
    path('', include(router.urls)),
    # GET /api/tracking/{reference_id}/timeline/
    path(
        '<int:reference_id>/timeline/',
        TrackingEventViewSet.as_view({'get': 'list'}),
        name='tracking-timeline',
    ),
    # GET /api/tracking/{reference_id}/status/
    path(
        '<int:reference_id>/status/',
        TrackingEventViewSet.as_view({'get': 'status'}),
        name='tracking-status',
    ),
]
