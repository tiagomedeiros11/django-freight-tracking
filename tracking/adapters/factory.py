# -*- coding: utf-8 -*-
import importlib
import logging

logger = logging.getLogger(__name__)


class AdapterFactory:
    """
    Instantiates the correct adapter for a Carrier based on carrier.adapter_class.

    The adapter_class field must be a full Python import path, e.g.:
        'tracking.adapters.global_cargo.GlobalCargoAdapter'

    This allows new carriers to be added without modifying any core logic —
    just drop in a new adapter file and register the carrier in the admin.
    """

    @staticmethod
    def create(carrier):
        module_path, class_name = carrier.adapter_class.rsplit('.', 1)
        try:
            module = importlib.import_module(module_path)
            adapter_class = getattr(module, class_name)
            return adapter_class(carrier)
        except (ImportError, AttributeError) as e:
            logger.error('Failed to instantiate adapter "%s": %s', carrier.adapter_class, e)
            raise
