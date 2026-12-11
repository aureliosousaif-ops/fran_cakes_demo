"""Compatibilidade: regras de transição ficam em apps.orders.status_service."""

from apps.orders.status_service import ALLOWED_TRANSITIONS, can_transition  # noqa: F401
