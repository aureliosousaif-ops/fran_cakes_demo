"""Indicadores do dashboard — calculados somente a partir de dados reais.

Faturamento, pedidos e ticket médio vêm de ``Order``. Quando receitas/estoque e
financeiro estão disponíveis, o custo estimado de produção e o resultado bruto
também são exibidos. Mesmo assim, **faturamento não é lucro**: o resultado aqui
é estimado por competência; o lucro realizado apurado pelo caixa fica no módulo
financeiro (``apps.finance.services.build_report``).
"""

from datetime import timedelta
from decimal import Decimal

from django.apps import apps
from django.db.models import Count, Sum
from django.db.models.functions import TruncDate

from apps.finance.services import resolve_period
from apps.orders.models import Order, OrderItem

CONFIRMED_STATUSES = [
    Order.STATUS_CONFIRMED,
    Order.STATUS_IN_PRODUCTION,
    Order.STATUS_READY,
    Order.STATUS_OUT_FOR_DELIVERY,
    Order.STATUS_COMPLETED,
]
PENDING_STATUSES = [
    Order.STATUS_RECEIVED,
    Order.STATUS_AWAITING_PAYMENT,
    Order.STATUS_AWAITING_QUOTE,
]


# `resolve_period` é reexportado de apps.finance.services — única implementação
# da regra de período usada pelo dashboard e pelos relatórios.

def money_or_zero(value):
    """Evita ``None`` em operações monetárias (agregados vazios do ORM)."""

    return value if value is not None else Decimal("0.00")


def build_dashboard(request) -> dict:
    """Consolida os indicadores operacionais do período do dashboard.

    Usa a mesma regra de período dos relatórios financeiros e compara o
    faturamento com o período imediatamente anterior.
    """
    start, end, label = resolve_period(request)
    in_range = Order.objects.filter(created_at__date__range=[start, end])
    active = in_range.exclude(status=Order.STATUS_CANCELED)
    confirmed = active.filter(status__in=CONFIRMED_STATUSES)

    revenue = money_or_zero(confirmed.aggregate(Sum("total"))["total__sum"])
    confirmed_count = confirmed.count()
    total_orders = active.count()
    pending = active.filter(status__in=PENDING_STATUSES).count()
    completed = active.filter(status=Order.STATUS_COMPLETED).count()
    ticket = revenue / confirmed_count if confirmed_count else Decimal("0.00")

    previous_days = (end - start).days + 1
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=previous_days - 1)
    previous_revenue = money_or_zero(
        Order.objects.filter(
            created_at__date__range=[previous_start, previous_end],
            status__in=CONFIRMED_STATUSES,
        ).aggregate(Sum("total"))["total__sum"]
    )
    if previous_revenue:
        variation = ((revenue - previous_revenue) / previous_revenue) * 100
    else:
        variation = None

    daily = (
        confirmed.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Sum("total"), orders=Count("id"))
        .order_by("day")
    )
    daily_map = {row["day"]: row["total"] for row in daily}
    labels, values = [], []
    cursor = start
    while cursor <= end:
        labels.append(cursor.strftime("%d/%m"))
        values.append(float(daily_map.get(cursor, Decimal("0.00"))))
        cursor += timedelta(days=1)

    top_products = (
        OrderItem.objects.filter(order__in=confirmed)
        .values("product_name")
        .annotate(quantity=Sum("quantity"), total=Sum("line_total"))
        .order_by("-quantity")[:5]
    )

    recent_orders = (
        Order.objects.select_related("customer")
        .order_by("-created_at")[:8]
    )

    low_stock_available = False
    low_stock = []
    cogs_available = False
    production_cost = Decimal("0.00")
    try:
        Ingredient = apps.get_model("inventory", "Ingredient")
    except LookupError:
        Ingredient = None
    if Ingredient is not None:
        low_stock_available = True
        cogs_available = True
        low_stock = [
            item for item in Ingredient.objects.filter(is_active=True).order_by("quantity")
            if item.is_low_stock
        ][:8]
        from apps.inventory.services import order_production_cost

        production_cost = sum(
            (order_production_cost(order) for order in confirmed), Decimal("0.00")
        )
    gross_result = revenue - production_cost

    return {
        "start": start,
        "end": end,
        "label": label,
        "revenue": revenue,
        "total_orders": total_orders,
        "pending": pending,
        "completed": completed,
        "ticket": ticket,
        "variation": variation,
        "previous_revenue": previous_revenue,
        "chart_labels": labels,
        "chart_values": values,
        "top_products": top_products,
        "recent_orders": recent_orders,
        "low_stock": low_stock,
        "low_stock_available": low_stock_available,
        "cogs_available": cogs_available,
        "production_cost": production_cost,
        "gross_result": gross_result,
    }
