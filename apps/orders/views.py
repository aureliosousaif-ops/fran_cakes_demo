"""Carrinho, checkout e consulta de pedidos."""

from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Product
from apps.catalog.options import validate_selection
from apps.core.utils import format_brl

from .cart import Cart
from .checkout import TOKEN_SESSION_KEY, create_order_from_cart
from .forms import CheckoutForm
from .models import Order, ShippingConfig


def _is_ajax(request) -> bool:
    return request.headers.get("X-Requested-With") == "XMLHttpRequest"


def _json_cart(cart) -> dict:
    return {
        "ok": True,
        **cart.as_dict(),
        "subtotal": format_brl(cart.subtotal),
        "discount": format_brl(cart.discount),
        "delivery_fee": format_brl(cart.delivery_fee),
        "total": format_brl(cart.total),
    }


def cart_detail(request):
    cart = Cart(request)
    return render(
        request,
        "orders/cart_detail.html",
        {
            "cart": cart,
            "cart_items": list(cart),
            "shipping": ShippingConfig.get_solo(),
        },
    )


def cart_count(request):
    return JsonResponse(Cart(request).as_dict())


@require_POST
def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    options, personalization, errors = validate_selection(product, request.POST)
    if errors:
        if _is_ajax(request):
            return JsonResponse({"ok": False, "errors": errors}, status=400)
        for message in errors.values():
            messages.error(request, message)
        return redirect(product.get_absolute_url())

    try:
        quantity = int(request.POST.get("quantity", "1"))
    except (TypeError, ValueError):
        quantity = 1

    cart = Cart(request)
    key = cart.add(
        product,
        options,
        personalization,
        quantity=quantity,
        replace_key=request.POST.get("edit_key") or None,
    )

    if _is_ajax(request):
        return JsonResponse(
            {
                **_json_cart(cart),
                "message": (
                    f"{product.name} atualizado no carrinho."
                    if request.POST.get("edit_key")
                    else f"{product.name} adicionado ao carrinho."
                ),
                "edit_key": key,
            }
        )
    messages.success(request, f"{product.name} adicionado ao carrinho.")
    return redirect("orders:cart_detail")


@require_POST
def cart_update(request):
    cart = Cart(request)
    cart.update(request.POST.get("key", ""), request.POST.get("quantity", "0"))
    if _is_ajax(request):
        return JsonResponse(_json_cart(cart))
    return redirect("orders:cart_detail")


@require_POST
def cart_remove(request):
    Cart(request).remove(request.POST.get("key", ""))
    messages.info(request, "Item removido do carrinho.")
    if _is_ajax(request):
        return JsonResponse(_json_cart(Cart(request)))
    return redirect("orders:cart_detail")


@require_POST
def cart_apply_coupon(request):
    cart = Cart(request)
    ok, message = cart.apply_coupon(request.POST.get("code", ""), getattr(request.user, "customer_profile", None))
    if _is_ajax(request):
        return JsonResponse(
            {**_json_cart(cart), "ok": ok, "message": message},
            status=200 if ok else 400,
        )
    if ok:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect("orders:cart_detail")


@require_POST
def cart_clear_coupon(request):
    Cart(request).clear_coupon()
    if _is_ajax(request):
        return JsonResponse(_json_cart(Cart(request)))
    return redirect("orders:cart_detail")


@require_POST
def cart_set_delivery(request):
    cart = Cart(request)
    cart.delivery_mode = request.POST.get("delivery_mode", "pickup")
    if _is_ajax(request):
        return JsonResponse(_json_cart(cart))
    return redirect("orders:cart_detail")


def checkout(request):
    cart = Cart(request)
    if not cart.cart:
        messages.info(request, "Seu carrinho está vazio.")
        return redirect("orders:cart_detail")

    if request.method == "POST":
        form = CheckoutForm(request.POST, cart=cart)
        if form.is_valid():
            try:
                order = create_order_from_cart(request, form.cleaned_data)
            except ValidationError as exc:
                messages.error(request, str(exc))
                return redirect("orders:cart_detail")
            return redirect("orders:order_confirmation", token=order.token)
    else:
        initial = {"delivery_mode": cart.delivery_mode}
        form = CheckoutForm(cart=cart, initial=initial)

    return render(
        request,
        "orders/checkout.html",
        {"form": form, "cart": cart, "cart_items": list(cart)},
    )


def _order_for_request(request, token):
    allowed = request.session.get(TOKEN_SESSION_KEY, [])
    if str(token) not in allowed:
        return None
    return Order.objects.filter(token=token).select_related("coupon").prefetch_related("items").first()


def order_confirmation(request, token):
    order = _order_for_request(request, token)
    if not order:
        messages.error(request, "Pedido não encontrado.")
        return redirect("website:home")
    return render(request, "orders/order_confirmation.html", {"order": order})


def order_detail(request, token):
    return order_confirmation(request, token)


def order_tracking(request, token):
    """Acompanhamento público por link seguro, com validade e throttling.

    Expõe apenas número, status, itens, prazo e total — nunca dados pessoais.
    """
    ip = request.META.get("REMOTE_ADDR", "unknown")
    rate_key = f"order_tracking:{ip}"
    hits = cache.get(rate_key, 0)
    if hits >= 30:
        messages.error(request, "Muitas consultas. Tente novamente em uma hora.")
        return redirect("website:home")
    cache.set(rate_key, hits + 1, 3600)

    order = Order.objects.filter(token=token).prefetch_related("items").first()
    ttl = getattr(settings, "ORDER_TRACKING_TTL_DAYS", 30)
    if not order or timezone.now() - order.created_at > timedelta(days=ttl):
        messages.error(request, "Link inválido ou expirado.")
        return redirect("website:home")

    return render(request, "orders/order_tracking.html", {"order": order})
