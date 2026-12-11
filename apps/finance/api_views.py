"""API somente leitura do resumo financeiro."""

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasModelPermission

from .services import build_report


@extend_schema(
    responses=inline_serializer(
        name="FinanceSummary",
        fields={
            "label": serializers.CharField(),
            "gross_revenue": serializers.DecimalField(max_digits=14, decimal_places=2),
            "received": serializers.DecimalField(max_digits=14, decimal_places=2),
            "expenses": serializers.DecimalField(max_digits=14, decimal_places=2),
            "production_cost": serializers.DecimalField(max_digits=14, decimal_places=2),
            "result": serializers.DecimalField(max_digits=14, decimal_places=2),
            "balance": serializers.DecimalField(max_digits=14, decimal_places=2),
        },
    )
)
class FinanceSummaryView(APIView):
    permission_classes = [HasModelPermission]
    codename = "finance.view_expense"

    def get(self, request):
        report = build_report(request)
        keys = [
            "label", "gross_revenue", "received", "expenses", "production_cost",
            "result", "balance", "payable_open", "receivable_open",
        ]
        return Response({key: report[key] for key in keys})
