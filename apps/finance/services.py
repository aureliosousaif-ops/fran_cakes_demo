"""Cálculos financeiros a partir de dados reais do banco.

Conceitos mantidos separados:
- **Faturamento** = vendas confirmadas + outras entradas (competência).
- **Recebido** = pagamentos efetivamente confirmados (caixa).
- **Despesa** = saída registrada; só entra no caixa se paga.
"""

from datetime import timedelta
from decimal import Decimal

from django.db.models import F, Sum
from django.utils import timezone

from apps.inventory.models import StockMovement
from apps.inventory.services import order_production_cost
from apps.payments.models import PaymentTransaction
from apps.orders.models import Order

from .models import (
    AccountPayable,
    AccountReceivable,
    Expense,
    FinanceSettings,
    OtherIncome,
    RecurringExpense,
)

CONFIRMED_STATUSES = [
    Order.STATUS_CONFIRMED,
    Order.STATUS_IN_PRODUCTION,
    Order.STATUS_READY,
    Order.STATUS_OUT_FOR_DELIVERY,
    Order.STATUS_COMPLETED,
]


def resolve_period(request):
    """Resolve o intervalo do relatório a partir da query string.

    Aceita ``de``/``ate`` (ISO) ou ``periodo`` em dias (7 a 365). Retorna
    ``(início, fim, rótulo)``; datas inválidas caem no padrão de 30 dias.
    """
    today = timezone.localdate()
    de = request.GET.get("de", "").strip()
    ate = request.GET.get("ate", "").strip()
    if de and ate:
        try:
            start = timezone.datetime.strptime(de, "%Y-%m-%d").date()
            end = timezone.datetime.strptime(ate, "%Y-%m-%d").date()
            if start <= end:
                return start, end, f"{start:%d/%m/%Y} – {end:%d/%m/%Y}"
        except ValueError:
            pass
    try:
        days = int(request.GET.get("periodo", "30"))
    except (TypeError, ValueError):
        days = 30
    days = min(max(days, 7), 365)
    return today - timedelta(days=days - 1), today, f"Últimos {days} dias"


def d(value):
    """Converte agregados ``NULL`` do banco em ``Decimal('0.00')`` (Money)."""

    return value or Decimal("0.00")


def paid_sales_total(start, end=None, *, up_to_end=False) -> tuple[Decimal, int]:
    """Recebimentos de vendas conciliados com PaymentTransaction.

    Quando existe transação aprovada, o valor pago é o da transação (releitura do
    provedor). Pedidos pagos manualmente (sem transação) continuam valendo `paid_at`.
    """
    transactions = PaymentTransaction.objects.filter(
        status=PaymentTransaction.STATUS_APPROVED,
        order__status__in=CONFIRMED_STATUSES,
    )
    if up_to_end:
        transactions = transactions.filter(confirmed_at__date__lte=end)
    elif end:
        transactions = transactions.filter(confirmed_at__date__range=[start, end])

    by_order = {}
    for item in transactions.select_related("order"):
        by_order[item.order_id] = d(item.amount - item.refunded_amount)

    total = sum(by_order.values(), Decimal("0.00"))
    manual = Order.objects.filter(
        status__in=CONFIRMED_STATUSES, paid_at__isnull=False
    ).exclude(pk__in=list(by_order))
    if up_to_end:
        manual = manual.filter(paid_at__date__lte=end)
    elif end:
        manual = manual.filter(paid_at__date__range=[start, end])
    total += d(manual.aggregate(Sum("total"))["total__sum"])
    return d(total), len(by_order)


def ledger(start, end):
    """Lista única de lançamentos do período (competência)."""
    entries = []
    paid_order_ids = set(
        PaymentTransaction.objects.filter(status=PaymentTransaction.STATUS_APPROVED)
        .values_list("order_id", flat=True)
    )

    for order in Order.objects.filter(
        created_at__date__range=[start, end], status__in=CONFIRMED_STATUSES
    ):
        entries.append({
            "date": order.created_at.date(),
            "description": f"Venda {order.number} — {order.customer_name}",
            "kind": "income",
            "amount": order.total,
            "paid": bool(order.paid_at) or order.pk in paid_order_ids,
            "category": "Vendas",
            "source": "Pedido",
        })

    for income in OtherIncome.objects.filter(date__range=[start, end]):
        entries.append({
            "date": income.date,
            "description": income.description,
            "kind": "income",
            "amount": income.amount,
            "paid": income.is_received,
            "category": income.category.name if income.category else "Outras entradas",
            "source": "Outra entrada",
        })

    for expense in Expense.objects.filter(date__range=[start, end]):
        entries.append({
            "date": expense.date,
            "description": expense.description,
            "kind": "expense",
            "amount": expense.amount,
            "paid": expense.is_paid,
            "category": expense.category.name if expense.category else "Sem categoria",
            "source": "Despesa",
        })

    for refund in PaymentTransaction.objects.filter(
        refunded_amount__gt=0,
        updated_at__date__range=[start, end],
    ).select_related("order"):
        entries.append({
            "date": refund.updated_at.date(),
            "description": f"Estorno pedido {refund.order.number}",
            "kind": "expense",
            "amount": refund.refunded_amount,
            "paid": True,
            "category": "Estornos",
            "source": "Reembolso",
        })

    return sorted(entries, key=lambda item: (item["date"], item["description"]))


def build_report(request):
    """Consolida o relatório financeiro do período.

    ``result`` é o **resultado estimado** por competência (faturamento menos
    custo estimado de produção e despesas) e ``realized_profit`` é o **lucro
    realizado** pelo caixa (recebido menos consumo real e despesas pagas).
    São grandezas diferentes e não devem ser apresentadas como sinônimo de
    faturamento. Estornos já reduzem ``received`` e não são descontados duas vezes.
    """
    start, end, label = resolve_period(request)
    entries = ledger(start, end)

    confirmed = Order.objects.filter(
        created_at__date__range=[start, end], status__in=CONFIRMED_STATUSES
    )
    gross_sales = d(confirmed.aggregate(Sum("total"))["total__sum"])
    other_income = d(OtherIncome.objects.filter(date__range=[start, end]).aggregate(Sum("amount"))["amount__sum"])
    gross_revenue = gross_sales + other_income

    received_orders, reconciled_count = paid_sales_total(start, end)
    received_other = d(
        OtherIncome.objects.filter(is_received=True, received_at__range=[start, end])
        .aggregate(Sum("amount"))["amount__sum"]
    )
    received = received_orders + received_other

    production_cost = sum((order_production_cost(order) for order in confirmed), Decimal("0.00"))
    expenses = d(Expense.objects.filter(date__range=[start, end]).aggregate(Sum("amount"))["amount__sum"])
    paid_expenses = d(
        Expense.objects.filter(is_paid=True, paid_at__range=[start, end])
        .aggregate(Sum("amount"))["amount__sum"]
    )
    result = gross_revenue - production_cost - expenses

    # Lucro realizado (caixa apurado): recebido − custo real consumido
    # − despesas pagas − estornos. Diferente do resultado estimado acima.
    consumed = d(
        StockMovement.objects.filter(
            type=StockMovement.TYPE_CONSUMPTION,
            created_at__date__range=[start, end],
        ).aggregate(total=Sum(F("quantity") * F("unit_cost")))["total"]
    )
    # Os estornos JÁ reduziram `received` em paid_sales_total — não descontar aqui.
    refunds = d(
        PaymentTransaction.objects.filter(
            refunded_amount__gt=0,
            updated_at__date__range=[start, end],
        ).aggregate(Sum("refunded_amount"))["refunded_amount__sum"]
    )
    realized_profit = received - consumed - paid_expenses

    payable_open = d(
        AccountPayable.objects.filter(status=AccountPayable.STATUS_OPEN)
        .aggregate(Sum("amount"))["amount__sum"]
    )
    receivable_open = d(
        AccountReceivable.objects.filter(status=AccountReceivable.STATUS_OPEN)
        .aggregate(Sum("amount"))["amount__sum"]
    )

    # Saldo: saldo inicial + entras pagas até o fim do período − saídas pagas até o fim.
    settings = FinanceSettings.get_solo()
    balance = settings.opening_balance
    paid_orders_all, _ = paid_sales_total(start, end, up_to_end=True)
    paid_income_all = d(
        OtherIncome.objects.filter(is_received=True, received_at__lte=end)
        .aggregate(Sum("amount"))["amount__sum"]
    )
    paid_expenses_all = d(
        Expense.objects.filter(is_paid=True, paid_at__lte=end)
        .aggregate(Sum("amount"))["amount__sum"]
    )
    balance += paid_orders_all + paid_income_all - paid_expenses_all

    # Fluxo diário (caixa) e despesas por categoria (competência)
    flow = []
    expense_by_category = {}
    for entry in entries:
        if entry["kind"] == "expense":
            expense_by_category[entry["category"]] = (
                expense_by_category.get(entry["category"], Decimal("0.00")) + entry["amount"]
            )
    cursor = start
    accumulated = Decimal("0.00")
    income_labels, income_values, expense_values = [], [], []
    while cursor <= end:
        day_entries = [e for e in entries if e["date"] == cursor and e["paid"]]
        daily_in = sum((e["amount"] for e in day_entries if e["kind"] == "income"), Decimal("0.00"))
        daily_out = sum((e["amount"] for e in day_entries if e["kind"] == "expense"), Decimal("0.00"))
        accumulated += daily_in - daily_out
        income_labels.append(cursor.strftime("%d/%m"))
        income_values.append(float(daily_in))
        expense_values.append(float(daily_out))
        cursor += timedelta(days=1)

    return {
        "start": start,
        "end": end,
        "label": label,
        "entries": entries,
        "gross_sales": gross_sales,
        "other_income": other_income,
        "gross_revenue": gross_revenue,
        "received": received,
        "reconciled_payments": reconciled_count,
        "production_cost": production_cost,
        "expenses": expenses,
        "paid_expenses": paid_expenses,
        "result": result,
        "realized_profit": realized_profit,
        "consumed_cost": consumed,
        "refunds": refunds,
        "payable_open": payable_open,
        "receivable_open": receivable_open,
        "balance": balance,
        "chart_labels": income_labels,
        "chart_income": income_values,
        "chart_expenses": expense_values,
        "expense_categories": list(expense_by_category.keys()),
        "expense_category_values": [float(v) for v in expense_by_category.values()],
    }


def generate_recurring_expenses(today=None):
    """Gera despesas recorrentes vencidas. Idempotente por referência."""
    today = today or timezone.localdate()
    created = 0
    for recurring in RecurringExpense.objects.filter(is_active=True, next_due_date__lte=today):
        reference = f"recurring:{recurring.pk}:{recurring.next_due_date.isoformat()}"
        if not Expense.objects.filter(reference=reference).exists():
            Expense.objects.create(
                description=recurring.description,
                category=recurring.category,
                amount=recurring.amount,
                date=recurring.next_due_date,
                is_paid=False,
                reference=reference,
                notes="Gerada automaticamente por despesa recorrente.",
            )
            created += 1
        if recurring.frequency == RecurringExpense.FREQUENCY_WEEKLY:
            recurring.next_due_date += timedelta(days=7)
        elif recurring.frequency == RecurringExpense.FREQUENCY_YEARLY:
            recurring.next_due_date += timedelta(days=365)
        else:
            month = recurring.next_due_date.month + 1
            year = recurring.next_due_date.year
            if month == 13:
                month, year = 1, year + 1
            day = min(recurring.next_due_date.day, 28)
            recurring.next_due_date = recurring.next_due_date.replace(year=year, month=month, day=day)
        recurring.last_generated = today
        recurring.save(update_fields=["next_due_date", "last_generated", "updated_at"])
    return created
