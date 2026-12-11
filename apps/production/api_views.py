"""API de disponibilidade da agenda de produção."""

from datetime import date

from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import available_slots


@extend_schema(
    parameters=[OpenApiParameter("data", str, OpenApiParameter.QUERY,
                                 description="Data no formato YYYY-MM-DD")],
    responses=inline_serializer(
        name="AvailableSlotsResponse",
        fields={
            "date": serializers.CharField(),
            "day_capacity": serializers.IntegerField(),
            "remaining": serializers.IntegerField(),
            "slots": serializers.ListField(child=serializers.DictField()),
        },
    ),
)
class AvailableSlotsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        raw = request.query_params.get("data", "")
        try:
            target = date.fromisoformat(raw) if raw else timezone.localdate()
        except ValueError:
            return Response({"detail": "Data inválida. Use YYYY-MM-DD."}, status=400)
        return Response(available_slots(target))
