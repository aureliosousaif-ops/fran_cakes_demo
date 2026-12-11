"""Views do painel administrativo da Fran Menezes Doceria."""

import csv
import json
import secrets

import requests
from io import BytesIO, StringIO

from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme
from apps.accounts.views import RateLimitedLoginView
from django.contrib.auth import login, logout
from django.contrib.auth.forms import PasswordResetForm
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.accounts.loyalty import award_points_for_order, revoke_points_for_order
from apps.catalog.models import Category, Product
from apps.catalog.pricing_suggestion import (
    manual_price_allowed,
    margin_percent,
    suggested_price,
)
from apps.core.audit import log_action
from apps.core.hierarchy import (
    ROLE_CLIENT,
    ROLE_DEVELOPER,
    ROLE_LABELS,
    ROLE_OWNER,
    allowed_target_roles,
    apply_role,
    assert_can_change_role,
    can_toggle_active,
    is_staff_role,
    role_required,
)
from apps.marketing.models import GalleryCategory, GalleryImage, ProductReview

from apps.core.models import User
from apps.core.roles import panel_permission_required

from .generic import build_crud
from .panel_config import CRUD_REGISTRY
from apps.inventory.models import Recipe, StockMovement
from apps.inventory.services import adjust_stock, consume_order, release_order, reserve_order
from apps.production.services import create_tasks_for_order
from apps.core.models import AuditLog
from apps.customers.models import Customer
from apps.finance.models import (
    AccountPayable,
    AccountReceivable,
    Expense,
    FinanceCategory,
    OtherIncome,
    RecurringExpense,
)
from apps.finance.services import build_report, generate_recurring_expenses
from apps.orders.models import Order
from apps.orders.status_service import can_transition, transition_order

from .decorators import painel_required
from .forms import (
    AgentConfigForm,
    CategoryForm,
    CustomerForm,
    ExpenseForm,
    GalleryCategoryForm,
    GalleryImageForm,
    OrderFilterForm,
    OrderStatusForm,
    OtherIncomeForm,
    PainelLoginForm,
    RoleChangeForm,
    UserCreateForm,
    UserFilterForm,
    ProductForm,
    ProductImageFormSet,
    RecipeForm,
    RecipeIngredientFormSet,
    StockMovementForm,
)
from .metrics import build_dashboard
from .services import can_transition


class RateLimitedPanelLoginView(RateLimitedLoginView):
    """Login da equipe com limite de tentativas e validação de `next`."""

    template_name = "admin_panel/login.html"
    form_class = PainelLoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        next_url = self.request.GET.get("next") or ""
        allowed = url_has_allowed_host_and_scheme(
            next_url,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        )
        return next_url if allowed else reverse("admin_panel:dashboard")

    def form_valid(self, form):
        user = form.get_user()
        if not user.is_staff:
            messages.error(self.request, "Esta conta não tem acesso ao painel.")
            return self.render_to_response(self.get_context_data(form=form))
        return super().form_valid(form)


# Compatibilidade: mantido como alias para qualquer código que importe `login_view`.
def login_view(request):
    return RateLimitedPanelLoginView.as_view()(request)


@require_POST
def logout_view(request):
    logout(request)
    return redirect("admin_panel:login")


@painel_required
def dashboard(request):
    return render(
        request,
        "admin_panel/dashboard.html",
        {"metrics": build_dashboard(request), "periodo": request.GET.get("periodo", "30")},
    )


def _paginate(request, queryset, per_page=15):
    return Paginator(queryset, per_page).get_page(request.GET.get("pagina"))


@painel_required
def product_list(request):
    products = Product.objects.select_related("category").order_by("name")
    query = request.GET.get("q", "").strip()
    if query:
        products = products.filter(Q(name__icontains=query) | Q(slug__icontains=query))
    return render(request, "admin_panel/product_list.html", {"products": _paginate(request, products), "query": query})


@painel_required
def product_form(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    image_formset = ProductImageFormSet(
        request.POST or None, request.FILES or None, instance=product, prefix="images"
    )
    if request.method == "POST" and form.is_valid() and image_formset.is_valid():
        with transaction.atomic():
            obj = form.save()
            image_formset.instance = obj
            image_formset.save()
        log_action(request, AuditLog.ACTION_UPDATE if product else AuditLog.ACTION_CREATE, obj)
        messages.success(request, f"Produto {obj.name} salvo.")
        return redirect("admin_panel:product_list")
    return render(
        request,
        "admin_panel/product_form.html",
        {
            "form": form,
            "image_formset": image_formset,
            "product": product,
            "title": "Editar produto" if product else "Novo produto",
            "suggested_price": suggested_price(product) if product else None,
            "margin_percent": margin_percent(),
            "manual_price_allowed": manual_price_allowed(),
        },
    )


@painel_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, product)
    product.delete()
    messages.success(request, "Produto excluído.")
    return redirect("admin_panel:product_list")


@painel_required
def category_list(request):
    categories = Category.objects.order_by("position", "name")
    return render(request, "admin_panel/category_list.html", {"categories": _paginate(request, categories)})


@painel_required
def category_form(request, pk=None):
    category = get_object_or_404(Category, pk=pk) if pk else None
    form = CategoryForm(request.POST or None, request.FILES or None, instance=category)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if category else AuditLog.ACTION_CREATE, obj)
        messages.success(request, f"Categoria {obj.name} salva.")
        return redirect("admin_panel:category_list")
    return render(request, "admin_panel/category_form.html", {"form": form, "category": category, "title": "Editar categoria" if category else "Nova categoria"})


@painel_required
@require_POST
def category_delete(request, pk):
    category = get_object_or_404(Category, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, category)
    category.delete()
    messages.success(request, "Categoria excluída.")
    return redirect("admin_panel:category_list")


# --- Moderação de avaliações ---

@painel_required
def review_list(request):
    reviews = ProductReview.objects.select_related("product", "customer", "order")
    status = request.GET.get("status", "pending")
    if status == "approved":
        reviews = reviews.filter(is_approved=True)
    elif status == "pending":
        reviews = reviews.filter(is_approved=False)
    return render(
        request,
        "admin_panel/review_list.html",
        {"reviews": _paginate(request, reviews, 20), "status": status},
    )


@painel_required
@require_POST
def review_moderate(request, pk):
    review = get_object_or_404(ProductReview, pk=pk)
    approved = request.POST.get("approved") == "1"
    review.is_approved = approved
    review.store_response = request.POST.get("store_response", "").strip()[:1000]
    review.save(update_fields=["is_approved", "store_response", "updated_at"])
    log_action(request, AuditLog.ACTION_UPDATE, review, changes={"aprovada": approved})
    messages.success(request, "Avaliação atualizada.")
    return redirect("admin_panel:review_list")


# --- Galeria de fotografias da doceria ---

@painel_required
def gallery_list(request):
    images = GalleryImage.objects.select_related("category")
    category_slug = request.GET.get("categoria", "").strip()
    if category_slug:
        images = images.filter(category__slug=category_slug)
    return render(
        request,
        "admin_panel/gallery_list.html",
        {
            "images": _paginate(request, images, 24),
            "categories": GalleryCategory.objects.all(),
            "active_category": category_slug,
        },
    )


@painel_required
def gallery_form(request, pk=None):
    image = get_object_or_404(GalleryImage, pk=pk) if pk else None
    form = GalleryImageForm(request.POST or None, request.FILES or None, instance=image)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if image else AuditLog.ACTION_CREATE, obj)
        messages.success(request, "Fotografia salva.")
        return redirect("admin_panel:gallery_list")
    return render(
        request,
        "admin_panel/gallery_form.html",
        {"form": form, "image": image, "title": "Editar fotografia" if image else "Nova fotografia"},
    )


@painel_required
@require_POST
def gallery_delete(request, pk):
    image = get_object_or_404(GalleryImage, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, image)
    image.delete()
    messages.success(request, "Fotografia removida da galeria.")
    return redirect("admin_panel:gallery_list")


@painel_required
def gallery_category_list(request):
    return render(
        request,
        "admin_panel/gallery_category_list.html",
        {"categories": _paginate(request, GalleryCategory.objects.all())},
    )


@painel_required
def gallery_category_form(request, pk=None):
    category = get_object_or_404(GalleryCategory, pk=pk) if pk else None
    form = GalleryCategoryForm(request.POST or None, instance=category)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if category else AuditLog.ACTION_CREATE, obj)
        messages.success(request, "Categoria da galeria salva.")
        return redirect("admin_panel:gallery_category_list")
    return render(
        request,
        "admin_panel/gallery_category_form.html",
        {
            "form": form,
            "category": category,
            "title": "Editar categoria" if category else "Nova categoria da galeria",
        },
    )


@painel_required
@require_POST
def gallery_category_delete(request, pk):
    category = get_object_or_404(GalleryCategory, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, category)
    category.delete()
    messages.success(request, "Categoria da galeria removida.")
    return redirect("admin_panel:gallery_category_list")


@painel_required
@require_POST
def image_reorder(request):
    """Atualiza a ordem das fotografias a partir de uma lista de IDs."""
    try:
        ids = json.loads(request.body.decode("utf-8")).get("ids", [])
    except (ValueError, UnicodeDecodeError, AttributeError):
        ids = []
    ids = [int(value) for value in ids if str(value).isdigit()]
    if not ids:
        messages.error(request, "Nenhuma fotografia foi enviada para reordenação.")
        return redirect("admin_panel:gallery_list")

    images = list(GalleryImage.objects.filter(pk__in=ids))
    by_id = {image.pk: image for image in images}
    with transaction.atomic():
        for position, pk in enumerate(ids):
            if pk in by_id:
                by_id[pk].position = position
                by_id[pk].save(update_fields=["position"])
    if images:
        log_action(request, AuditLog.ACTION_UPDATE, images[0], changes={"ordem": ids})
    messages.success(request, "Ordem das fotografias atualizada.")
    return redirect("admin_panel:gallery_list")


@painel_required
def customer_list(request):
    customers = Customer.objects.order_by("name")
    query = request.GET.get("q", "").strip()
    if query:
        customers = customers.filter(Q(name__icontains=query) | Q(email__icontains=query))
    return render(request, "admin_panel/customer_list.html", {"customers": _paginate(request, customers), "query": query})


@painel_required
def customer_form(request, pk=None):
    customer = get_object_or_404(Customer, pk=pk) if pk else None
    form = CustomerForm(request.POST or None, instance=customer)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if customer else AuditLog.ACTION_CREATE, obj)
        messages.success(request, f"Cliente {obj.name} salvo.")
        return redirect("admin_panel:customer_list")
    return render(request, "admin_panel/customer_form.html", {"form": form, "customer": customer, "title": "Editar cliente" if customer else "Novo cliente"})


@painel_required
@require_POST
def customer_delete(request, pk):
    customer = get_object_or_404(Customer, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, customer)
    customer.delete()
    messages.success(request, "Cliente excluído.")
    return redirect("admin_panel:customer_list")


@painel_required
def order_list(request):
    orders = Order.objects.select_related("customer").prefetch_related("items").order_by("-created_at")
    form = OrderFilterForm(request.GET or None)
    if form.is_valid():
        data = form.cleaned_data
        if data.get("status"):
            orders = orders.filter(status=data["status"])
        if data.get("de"):
            orders = orders.filter(created_at__date__gte=data["de"])
        if data.get("ate"):
            orders = orders.filter(created_at__date__lte=data["ate"])
        if data.get("q"):
            orders = orders.filter(
                Q(number__icontains=data["q"])
                | Q(customer_name__icontains=data["q"])
                | Q(phone__icontains=data["q"])
            )
    return render(request, "admin_panel/order_list.html", {"orders": _paginate(request, orders, 20), "form": form})


@painel_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("customer").prefetch_related("items"), pk=pk)
    form = OrderStatusForm(instance=order)
    return render(request, "admin_panel/order_detail.html", {"order": order, "form": form})


@painel_required
@require_POST
def order_status_update(request, pk):
    order = get_object_or_404(Order, pk=pk)
    old_status = order.status  # o ModelForm altera a instância durante is_valid()
    form = OrderStatusForm(request.POST, instance=order)
    if not form.is_valid():
        messages.error(request, "Status inválido.")
        return redirect("admin_panel:order_detail", pk=pk)

    new_status = form.cleaned_data["status"]
    if not can_transition(old_status, new_status):
        messages.error(request, "Transição de status não permitida.")
        return redirect("admin_panel:order_detail", pk=pk)

    try:
        transition_order(
            order,
            new_status,
            user=request.user,
            note=form.cleaned_data.get("note", ""),
            request=request,
        )
    except ValidationError as exc:
        messages.error(request, str(exc))
        return redirect("admin_panel:order_detail", pk=pk)

    messages.success(request, f"Status atualizado para {order.get_status_display()}.")
    return redirect("admin_panel:order_detail", pk=pk)


@painel_required
def audit_list(request):
    logs = AuditLog.objects.select_related("user").order_by("-created_at")
    return render(request, "admin_panel/audit_list.html", {"logs": _paginate(request, logs, 25)})


@painel_required
def inventory_list(request):
    from apps.inventory.models import Ingredient

    from datetime import timedelta

    from django.utils import timezone

    ingredients = Ingredient.objects.order_by("name")
    low_stock = [item for item in Ingredient.objects.filter(is_active=True) if item.is_low_stock]
    expiring = Ingredient.objects.filter(
        is_active=True, expiry_date__isnull=False,
        expiry_date__lte=timezone.localdate() + timedelta(days=30),
    ).order_by("expiry_date")[:10]
    return render(request, "admin_panel/inventory_list.html", {
        "ingredients": _paginate(request, ingredients, 25),
        "low_stock": low_stock,
        "expiring": expiring,
    })


@painel_required
def stock_movements(request):
    from apps.inventory.models import StockMovement

    movements = StockMovement.objects.select_related("ingredient", "order").order_by("-created_at")
    return render(request, "admin_panel/stock_movements.html", {"movements": _paginate(request, movements, 30)})


@painel_required
def recipe_form(request, pk=None):
    recipe = get_object_or_404(Recipe, pk=pk) if pk else None
    form = RecipeForm(request.POST or None, instance=recipe)
    formset = RecipeIngredientFormSet(request.POST or None, instance=recipe)
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            obj = form.save()
            formset.instance = obj
            formset.save()
        log_action(request, AuditLog.ACTION_UPDATE if recipe else AuditLog.ACTION_CREATE, obj)
        messages.success(request, "Ficha técnica salva com seus ingredientes.")
        return redirect("admin_panel:recipe_list")
    return render(request, "admin_panel/recipe_form.html", {
        "form": form,
        "formset": formset,
        "recipe": recipe,
        "title": "Editar ficha técnica" if recipe else "Nova ficha técnica",
    })


@painel_required
def stock_movement_create(request):
    form = StockMovementForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        tipo = data["movement_type"]
        delta = data["quantity"]
        if tipo != StockMovement.TYPE_IN:
            delta = -delta
        try:
            with transaction.atomic():
                movement = adjust_stock(
                    data["ingredient"].pk,
                    delta,
                    tipo,
                    reason=data.get("reason", ""),
                    unit_cost=data.get("unit_cost"),
                    movement_date=data.get("date"),
                    user=request.user,
                )
                if data.get("generate_expense") and tipo == StockMovement.TYPE_IN:
                    category, _ = FinanceCategory.objects.get_or_create(
                        name="Ingredientes", type=FinanceCategory.TYPE_EXPENSE
                    )
                    Expense.objects.create(
                        description=f"Compra de {data['ingredient'].name}",
                        category=category,
                        amount=movement.quantity * movement.unit_cost,
                        date=movement.date,
                        supplier=data["ingredient"].supplier,
                        is_paid=True,
                        paid_at=movement.date,
                        reference=f"stock-movement:{movement.pk}",
                    )
            log_action(request, AuditLog.ACTION_CREATE, movement, {"type": tipo})
            messages.success(request, "Movimentação registrada com sucesso.")
            return redirect("admin_panel:stock_movements")
        except ValidationError as exc:
            messages.error(request, str(exc))

    return render(request, "admin_panel/stock_movement_form.html", {"form": form})


@painel_required
def production_agenda(request):
    from apps.production.models import ProductionDay, ProductionTask

    days = ProductionDay.objects.prefetch_related("slots", "tasks__order").order_by("date")
    tasks = ProductionTask.objects.select_related("order", "product", "day", "slot").order_by("day", "slot__time")
    return render(
        request,
        "admin_panel/production_agenda.html",
        {"days": days, "tasks": _paginate(request, tasks, 25)},
    )


@painel_required
def finance_dashboard(request):
    report = build_report(request)
    return render(request, "admin_panel/finance_dashboard.html", {"report": report})


@painel_required
def finance_expenses(request):
    expenses = Expense.objects.select_related("category").order_by("-date", "-created_at")
    return render(request, "admin_panel/finance_expenses.html", {"expenses": _paginate(request, expenses, 25)})


@painel_required
def finance_expense_form(request, pk=None):
    expense = get_object_or_404(Expense, pk=pk) if pk else None
    form = ExpenseForm(request.POST or None, instance=expense)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if expense else AuditLog.ACTION_CREATE, obj)
        messages.success(request, "Despesa salva.")
        return redirect("admin_panel:finance_expenses")
    return render(request, "admin_panel/finance_form.html", {
        "form": form, "title": "Editar despesa" if expense else "Nova despesa",
        "back_url": reverse("admin_panel:finance_expenses"),
    })


@painel_required
@require_POST
def finance_expense_delete(request, pk):
    expense = get_object_or_404(Expense, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, expense)
    expense.delete()
    messages.success(request, "Despesa excluída.")
    return redirect("admin_panel:finance_expenses")


@painel_required
def finance_incomes(request):
    incomes = OtherIncome.objects.select_related("category").order_by("-date", "-created_at")
    return render(request, "admin_panel/finance_incomes.html", {"incomes": _paginate(request, incomes, 25)})


@painel_required
def finance_income_form(request, pk=None):
    income = get_object_or_404(OtherIncome, pk=pk) if pk else None
    form = OtherIncomeForm(request.POST or None, instance=income)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE if income else AuditLog.ACTION_CREATE, obj)
        messages.success(request, "Entrada salva.")
        return redirect("admin_panel:finance_incomes")
    return render(request, "admin_panel/finance_form.html", {
        "form": form, "title": "Editar entrada" if income else "Nova entrada",
        "back_url": reverse("admin_panel:finance_incomes"),
    })


@painel_required
@require_POST
def finance_income_delete(request, pk):
    income = get_object_or_404(OtherIncome, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, income)
    income.delete()
    messages.success(request, "Entrada excluída.")
    return redirect("admin_panel:finance_incomes")


@painel_required
def finance_accounts(request):
    payables = AccountPayable.objects.order_by("due_date")
    receivables = AccountReceivable.objects.order_by("due_date")
    return render(request, "admin_panel/finance_accounts.html", {
        "payables": payables, "receivables": receivables,
        "recurring": RecurringExpense.objects.order_by("next_due_date"),
    })


@painel_required
@require_POST
def finance_account_pay(request, pk):
    account = get_object_or_404(AccountPayable, pk=pk)
    account.status = AccountPayable.STATUS_PAID
    account.paid_at = timezone.localdate()
    account.save(update_fields=["status", "paid_at", "updated_at"])
    log_action(request, AuditLog.ACTION_UPDATE, account, changes={"status": "paid"})
    messages.success(request, "Conta marcada como paga.")
    return redirect("admin_panel:finance_accounts")


@painel_required
@require_POST
def finance_account_receive(request, pk):
    account = get_object_or_404(AccountReceivable, pk=pk)
    account.status = AccountReceivable.STATUS_RECEIVED
    account.received_at = timezone.localdate()
    account.save(update_fields=["status", "received_at", "updated_at"])
    log_action(request, AuditLog.ACTION_UPDATE, account, changes={"status": "received"})
    messages.success(request, "Conta marcada como recebida.")
    return redirect("admin_panel:finance_accounts")


@painel_required
@require_POST
def finance_recurring_generate(request):
    created = generate_recurring_expenses()
    messages.success(request, f"{created} despesa(s) recorrente(s) gerada(s).")
    return redirect("admin_panel:finance_accounts")


@painel_required
@require_POST
def order_mark_paid(request, pk):
    order = get_object_or_404(Order, pk=pk)
    order.paid_at = timezone.now()
    order.save(update_fields=["paid_at", "updated_at"])
    log_action(request, AuditLog.ACTION_UPDATE, order, {"paid_at": str(order.paid_at)})
    messages.success(request, "Pagamento do pedido confirmado.")
    return redirect("admin_panel:order_detail", pk=pk)


@painel_required
def payment_history(request):
    from django.conf import settings

    from apps.payments.models import PaymentTransaction, WebhookEvent

    return render(request, "admin_panel/payment_history.html", {
        "transactions": PaymentTransaction.objects.select_related("order").order_by("-created_at"),
        "events": WebhookEvent.objects.order_by("-created_at")[:25],
        "configured": bool(settings.MERCADOPAGO.get("ACCESS_TOKEN")),
    })


@painel_required
def whatsapp_dashboard(request):
    from apps.whatsapp.client import is_configured as wa_configured
    from apps.whatsapp.models import AgentConfig, Conversation, Message, ToolInvocation
    from django.conf import settings

    return render(request, "admin_panel/whatsapp_dashboard.html", {
        "config": AgentConfig.get_solo(),
        "conversations": Conversation.objects.order_by("-last_message_at")[:10],
        "total_conversations": Conversation.objects.count(),
        "total_messages": Message.objects.count(),
        "total_tools": ToolInvocation.objects.count(),
        "wa_configured": wa_configured(),
        "ai_configured": bool(settings.AI.get("API_KEY")),
    })


@painel_required
def whatsapp_conversations(request):
    from apps.whatsapp.models import Conversation

    conversations = Conversation.objects.select_related("assigned_to", "customer").order_by(
        "-last_message_at"
    )
    state = request.GET.get("estado", "").strip()
    if state:
        conversations = conversations.filter(state=state)
    return render(request, "admin_panel/whatsapp_conversations.html", {
        "conversations": _paginate(request, conversations, 20), "state": state,
    })


@painel_required
def whatsapp_conversation_detail(request, pk):
    from apps.whatsapp.models import Conversation, HandoffRecord, ToolInvocation

    conversation = get_object_or_404(Conversation, pk=pk)
    return render(request, "admin_panel/whatsapp_conversation_detail.html", {
        "conversation": conversation,
        "messages": conversation.messages.all(),
        "tool_invocations": ToolInvocation.objects.filter(conversation=conversation)[:20],
        "handoffs": HandoffRecord.objects.filter(conversation=conversation)[:20],
        "orders": conversation.orders.all(),
    })


def _change_conversation_state(request, pk, state, assign=False):
    from apps.whatsapp.models import Conversation, HandoffRecord

    conversation = get_object_or_404(Conversation, pk=pk)
    previous = conversation.state
    conversation.state = state
    if assign:
        conversation.assigned_to = request.user
    if state == Conversation.STATE_CLOSED:
        conversation.assigned_to = None
    conversation.save(update_fields=["state", "assigned_to", "updated_at"])
    if previous != state:
        HandoffRecord.objects.create(
            conversation=conversation,
            from_state=previous,
            to_state=state,
            by_user=request.user,
            reason=f"Alteração pelo painel: {request.POST.get('motivo', '')}"[:500],
        )
    log_action(request, AuditLog.ACTION_UPDATE, conversation, {"state": state})
    messages.success(request, f"Conversa atualizada para {conversation.get_state_display()}.")
    return redirect("admin_panel:whatsapp_conversation_detail", pk=pk)


@painel_required
@require_POST
def whatsapp_takeover(request, pk):
    return _change_conversation_state(request, pk, "human", assign=True)


@painel_required
@require_POST
def whatsapp_pause(request, pk):
    return _change_conversation_state(request, pk, "paused")


@painel_required
@require_POST
def whatsapp_resume(request, pk):
    return _change_conversation_state(request, pk, "bot")


@painel_required
@require_POST
def whatsapp_close(request, pk):
    return _change_conversation_state(request, pk, "closed")


@painel_required
def whatsapp_config(request):
    from apps.whatsapp.models import AgentConfig

    config = AgentConfig.get_solo()
    form = AgentConfigForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request, AuditLog.ACTION_UPDATE, obj)
        messages.success(request, "Configuração do agente salva.")
        return redirect("admin_panel:whatsapp_config")
    return render(request, "admin_panel/whatsapp_config.html", {"form": form, "config": config})


@painel_required
def finance_export_csv(request):
    report = build_report(request)
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Data", "Descrição", "Tipo", "Categoria", "Valor", "Pago/Recebido"])
    for entry in report["entries"]:
        writer.writerow([
            entry["date"].isoformat(), entry["description"], entry["kind"],
            entry["category"], str(entry["amount"]), "Sim" if entry["paid"] else "Não",
        ])
    response = HttpResponse("\ufeff" + output.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="financeiro-{report["end"]}.csv"'
    return response


@painel_required
def finance_export_pdf(request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    report = build_report(request)
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="Relatório financeiro")
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Fran Menezes Doceria — Relatório financeiro", styles["Title"]),
        Paragraph(f"Período: {report['label']}", styles["Normal"]),
        Spacer(1, 14),
    ]

    summary = [
        ["Indicador", "Valor (R$)"],
        ["Faturamento bruto", f"{report['gross_revenue']:.2f}".replace(".", ",")],
        ["Recebido", f"{report['received']:.2f}".replace(".", ",")],
        ["Custo de produção (estimado)", f"{report['production_cost']:.2f}".replace(".", ",")],
        ["Despesas operacionais", f"{report['expenses']:.2f}".replace(".", ",")],
        ["Resultado estimado", f"{report['result']:.2f}".replace(".", ",")],
        ["Saldo em caixa", f"{report['balance']:.2f}".replace(".", ",")],
    ]
    table = Table(summary, colWidths=[320, 150])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#C88090")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E8D6D0")),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    story.append(table)
    story.append(Spacer(1, 18))
    story.append(Paragraph("Lançamentos do período", styles["Heading2"]))
    rows = [["Data", "Descrição", "Tipo", "Valor"]]
    for entry in report["entries"]:
        rows.append([
            entry["date"].strftime("%d/%m/%Y"),
            entry["description"][:48],
            "Entrada" if entry["kind"] == "income" else "Saída",
            f"{entry['amount']:.2f}".replace(".", ","),
        ])
    entries_table = Table(rows, colWidths=[80, 270, 60, 70], repeatRows=1)
    entries_table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E8D6D0")),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (3, 0), (3, -1), "RIGHT"),
    ]))
    story.append(entries_table)
    doc.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="relatorio-{report["end"]}.pdf"'
    return response


# --- CRUDs genéricos registrados em panel_config ---
for _entry in CRUD_REGISTRY:
    _spec = dict(_entry["spec"])
    _spec["title"] = _entry["title"]
    _spec["singleton"] = _entry.get("singleton", False)
    _list, _create, _update, _delete = build_crud(_spec, _entry["permission"])
    globals()[f"{_entry['key']}_list"] = _list
    globals()[f"{_entry['key']}_create"] = _create
    globals()[f"{_entry['key']}_update"] = _update
    globals()[f"{_entry['key']}_delete"] = _delete


# --- Gerenciamento de usuários (cargos hierárquicos) ---

@painel_required
@role_required(ROLE_DEVELOPER, ROLE_OWNER)
def user_list(request):
    """Lista usuários com pesquisa/filtros e ações permitidas por cargo.

    As opções de cargo e de bloqueio são calculadas no servidor para cada
    linha. O template apenas apresenta o que a hierarquia autorizou.
    """

    form = UserFilterForm(request.GET or None)
    users = User.objects.all().order_by("role", "email")
    if form.is_valid():
        data = form.cleaned_data
        if data["q"]:
            users = users.filter(Q(name__icontains=data["q"]) | Q(email__icontains=data["q"]))
        if data["role"]:
            users = users.filter(role=data["role"])
        if data["is_active"]:
            users = users.filter(is_active=data["is_active"] == "1")

    rows = []
    for user in users:
        roles = allowed_target_roles(request.user, user)
        can_toggle, _ = can_toggle_active(request.user, user)
        rows.append({
            "user": user,
            "roles": [(value, ROLE_LABELS[value]) for value in roles],
            "can_toggle": can_toggle,
        })
    return render(request, "admin_panel/user_list.html", {
        "users": _paginate(request, rows, 20),
        "form": form,
        "can_create_roles": [
            (value, ROLE_LABELS[value]) for value in allowed_target_roles(request.user)
        ],
        "role_labels": ROLE_LABELS,
    })


@painel_required
@role_required(ROLE_DEVELOPER, ROLE_OWNER)
def user_create(request):
    """Cria uma conta administrativa a partir do painel.

    A conta nasce sem senha utilizável e recebe um link de redefinição por
    e-mail. Nenhum campo de privilégio é aceito diretamente do POST: o cargo
    passa pelo mesmo filtro de hierarquia usado nas demais operações.
    """

    allowed = allowed_target_roles(request.user)
    form = UserCreateForm(request.POST or None, allowed_roles=allowed)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            user = User.objects.create_user(
                email=data["email"], password=None, name=data["name"], role=ROLE_CLIENT
            )
            apply_role(user, data["role"])
            if data["role"] == ROLE_CLIENT:
                # Cliente criado internamente também ganha perfil de cliente,
                # preservando histórico e consumo de pedidos.
                Customer.objects.update_or_create(
                    email=user.email,
                    defaults={"name": user.name, "user": user},
                )
            log_action(request, AuditLog.ACTION_CREATE, user, changes={
                "cargo": ROLE_LABELS[data["role"]],
                "criado_por": request.user.email,
                "data_hora": timezone.now().isoformat(),
            })

        # O envio é tentativo: se não houver SMTP configurado, a conta existe
        # e a mensagem orienta o administrador a usar "esqueci minha senha".
        # ``PasswordResetForm.get_users()`` ignora senhas inutilizáveis; uma
        # senha aleatória desconhecida torna a conta elegível ao convite sem
        # revelar credencial alguma ao administrador que a criou.
        invited = False
        try:
            if not user.has_usable_password():
                user.set_password(secrets.token_urlsafe(32))
                user.save(update_fields=["password"])
            reset_form = PasswordResetForm({"email": user.email})
            if reset_form.is_valid() and list(reset_form.get_users(user.email)):
                reset_form.save(
                    request=request,
                    use_https=request.is_secure(),
                    email_template_name="accounts/password_reset_email.html",
                    subject_template_name="accounts/password_reset_subject.txt",
                )
                invited = True
        except Exception:  # e-mail nunca pode impedir a criação da conta
            import logging

            logging.getLogger(__name__).exception("Falha ao enviar convite de acesso")
            invited = False
        messages.success(
            request,
            f"Conta de {user.email} criada como {ROLE_LABELS[data['role']]}."
            + (" Convite enviado por e-mail." if invited else " Envie a redefinição de senha ao usuário."),
        )
        return redirect("admin_panel:user_list")
    return render(request, "admin_panel/user_role_form.html", {
        "form": form,
        "title": "Nova conta",
        "action": reverse("admin_panel:user_create"),
    })


@painel_required
@role_required(ROLE_DEVELOPER, ROLE_OWNER)
def user_role_confirm(request, pk):
    """Tela de confirmação antes de alterar o cargo de outro usuário."""

    target = get_object_or_404(User, pk=pk)
    allowed = allowed_target_roles(request.user, target)
    if not allowed:
        raise PermissionDenied("Você não pode alterar o cargo desta conta.")
    form = RoleChangeForm(allowed_roles=allowed, target=target)
    return render(request, "admin_panel/user_role_form.html", {
        "form": form,
        "target": target,
        "title": f"Alterar cargo de {target.email}",
        "action": reverse("admin_panel:user_role_update", args=[target.pk]),
    })


@painel_required
@role_required(ROLE_DEVELOPER, ROLE_OWNER)
@require_POST
def user_role_update(request, pk):
    """Altera o cargo de outro usuário, com confirmação e auditoria.

    A checagem é feita duas vezes: com o valor bruto do POST (bloqueia valores
    arbitrários antes de qualquer processamento) e com o valor já validado
    pelo formulário. A sessão do usuário alterado é invalidada na requisição
    seguinte pelo ``RoleSessionMiddleware``.
    """

    target = get_object_or_404(User, pk=pk)
    assert_can_change_role(request.user, target, request.POST.get("role", ""))
    form = RoleChangeForm(
        request.POST,
        allowed_roles=allowed_target_roles(request.user, target),
        target=target,
    )
    if not form.is_valid():
        messages.error(request, "Confirme a alteração e selecione um cargo permitido.")
        return redirect("admin_panel:user_list")

    new_role = form.cleaned_data["role"]
    assert_can_change_role(request.user, target, new_role)
    old_role = target.role
    with transaction.atomic():
        apply_role(target, new_role)
        log_action(request, AuditLog.ACTION_UPDATE, target, changes={
            "cargo_anterior": ROLE_LABELS[old_role],
            "cargo_novo": ROLE_LABELS[new_role],
            "motivo": form.cleaned_data.get("motivo", ""),
            "alterado_por": request.user.email,
            "data_hora": timezone.now().isoformat(),
        })
    messages.success(
        request, f"Cargo de {target.email} alterado de {ROLE_LABELS[old_role]} para {ROLE_LABELS[new_role]}."
    )
    return redirect("admin_panel:user_list")


@painel_required
@role_required(ROLE_DEVELOPER, ROLE_OWNER)
@require_POST
def user_toggle_active(request, pk):
    """Bloqueia ou desbloqueia uma conta conforme a hierarquia."""

    target = get_object_or_404(User, pk=pk)
    allowed, reason = can_toggle_active(request.user, target)
    if not allowed:
        messages.error(request, reason)
        return redirect("admin_panel:user_list")
    target.is_active = not target.is_active
    target.save(update_fields=["is_active"])
    log_action(request, AuditLog.ACTION_UPDATE, target, changes={
        "is_active": target.is_active,
        "alterado_por": request.user.email,
        "data_hora": timezone.now().isoformat(),
    })
    messages.success(
        request, f"Conta de {target.email} {'desbloqueada' if target.is_active else 'bloqueada'}."
    )
    return redirect("admin_panel:user_list")


# --- Papéis e permissões (somente superusuário) ---

@painel_required
def roles_view(request):
    from django.contrib.auth.models import Group
    from django.core.exceptions import PermissionDenied

    from apps.core.models import User
    from apps.core.roles import ROLE_DEFINITIONS, ensure_roles

    if not request.user.is_superuser:
        raise PermissionDenied("Somente o proprietário pode alterar permissões.")
    ensure_roles()
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        role = request.POST.get("role", "")
        user = User.objects.filter(email=email).first()
        if not user:
            messages.error(request, "Usuário não encontrado.")
        elif role not in ROLE_DEFINITIONS:
            messages.error(request, "Papel inválido.")
        elif user.role == ROLE_DEVELOPER:
            messages.error(request, "Contas de desenvolvedor são administradas em Usuários e cargos.")
        elif not is_staff_role(user.role):
            messages.error(request, "Promova a conta para a equipe em Usuários e cargos antes de atribuir um papel.")
        else:
            user.groups.clear()
            user.groups.add(Group.objects.get(name=role))
            # Mantém o cargo hierárquico coerente com o papel legado: sem isso,
            # um GERENTE com grupo "Proprietário" passava nas checagens de
            # permissão de modelo e ganhava acesso de proprietário no painel.
            user.role = ROLE_OWNER if role == "Proprietário" else ROLE_MANAGER
            user.is_staff = True
            user.is_superuser = False
            user.save(update_fields=["role", "is_staff", "is_superuser"])
            messages.success(request, f"Papel de {user.email} alterado para {role}.")
        return redirect("admin_panel:roles")
    groups = Group.objects.filter(name__in=ROLE_DEFINITIONS).prefetch_related("permissions")
    return render(
        request,
        "admin_panel/roles.html",
        {"groups": groups, "roles": list(ROLE_DEFINITIONS), "users": User.objects.filter(is_staff=True).order_by("email")},
    )


# --- Fidelidade e marketing ---

@painel_required
@panel_permission_required("accounts.view_redemption")
def redemption_list(request):
    from apps.accounts.models import Redemption

    redemptions = Redemption.objects.select_related("user", "reward")
    status = request.GET.get("status", "")
    if status:
        redemptions = redemptions.filter(status=status)
    return render(
        request,
        "admin_panel/redemption_list.html",
        {"redemptions": _paginate(request, redemptions, 20), "status": status},
    )


@painel_required
@panel_permission_required("accounts.change_redemption")
@require_POST
def redemption_update(request, pk):
    from apps.accounts.models import Redemption

    redemption = get_object_or_404(Redemption, pk=pk)
    status = request.POST.get("status", "")
    if status in dict(Redemption.STATUS_CHOICES):
        redemption.status = status
        redemption.notes = request.POST.get("notes", "").strip()[:500]
        redemption.save(update_fields=["status", "notes", "updated_at"])
        log_action(request, AuditLog.ACTION_UPDATE, redemption, changes={"status": status})
        messages.success(request, "Resgate atualizado.")
    return redirect("admin_panel:redemption_list")


@painel_required
@panel_permission_required("customers.view_customer")
def marketing_audience(request):
    from apps.accounts.models import Consent
    from apps.customers.models import Customer

    customers = Customer.objects.filter(accepts_marketing=True).order_by("name")
    consents = Consent.objects.filter(kind="marketing", accepted=True)
    return render(
        request,
        "admin_panel/marketing_audience.html",
        {"customers": customers, "consents": consents.select_related("user")},
    )


@painel_required
@panel_permission_required("customers.view_customer")
def marketing_audience_csv(request):
    from apps.customers.models import Customer

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="publico-marketing.csv"'
    writer = csv.writer(response)
    writer.writerow(["nome", "e-mail", "telefone", "aceita_comunicacoes"])
    for customer in Customer.objects.filter(accepts_marketing=True).order_by("name"):
        writer.writerow([customer.name, customer.email, customer.phone, "sim"])
    return response


@painel_required
@panel_permission_required("finance.view_expense")
def finance_dre(request):
    """ Demonstração de resultado estimado — não é lucro apurado. """
    from apps.finance.services import build_report

    return render(request, "admin_panel/finance_dre.html", {"report": build_report(request)})


@painel_required
@panel_permission_required("payments.change_paymenttransaction")
@require_POST
def payment_refund(request, pk):
    from apps.payments.models import PaymentTransaction
    from apps.payments.services import (
        PaymentProviderNotConfigured,
        refund_payment,
    )

    transaction = get_object_or_404(PaymentTransaction, pk=pk)
    try:
        refund_payment(transaction, reason=request.POST.get("reason", ""))
        log_action(request, AuditLog.ACTION_UPDATE, transaction, changes={"status": "refunded"})
        messages.success(request, "Estorno solicitado ao provedor.")
    except PaymentProviderNotConfigured:
        messages.error(request, "Integração de pagamentos não está configurada.")
    except (ValueError, requests.RequestException) as exc:
        messages.error(request, f"Não foi possível estornar: {exc}")
    return redirect("admin_panel:payment_history")
