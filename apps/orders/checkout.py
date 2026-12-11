"""Criação transacional de pedidos a partir do carrinho."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F

from apps.catalog.models import OptionValue, Product
from apps.catalog.options import serialize_option
from apps.catalog.pricing import calculate_unit_price
from apps.core.utils import money
from apps.customers.models import Customer
from apps.accounts.loyalty import award_points_for_order
from apps.orders.notifications import send_order_confirmation
from apps.orders.shipping import fee_for_cep
from apps.production.services import validate_capacity_for_date

from .cart import Cart
from .models import Coupon, Order, OrderItem, ShippingConfig

TOKEN_SESSION_KEY = "order_tokens"


@transaction.atomic
def create_order_from_cart(request, cleaned_data) -> Order:
    """Revalida preços/opções, grava o pedido e limpa o carrinho.

    Tudo acontece em uma única transação: se qualquer item falhar, nenhum
    pedido, item, cupom ou token é persistido.
    """
    cart = Cart(request)
    if not cart.cart:
        raise ValidationError("O carrinho está vazio.")

    delivery_mode = cleaned_data["delivery_mode"]
    config = ShippingConfig.get_solo()
    if delivery_mode == "delivery" and not config.delivery_enabled:
        raise ValidationError("A entrega não está disponível.")
    if delivery_mode == "pickup" and not config.pickup_enabled:
        raise ValidationError("A retirada não está disponível.")

    # Seleciona linhas com bloqueio para consistência durante a transação.
    items = list(Product.objects.select_for_update().filter(
        pk__in=[i["product_id"] for i in cart]
    ))
    products = {p.pk: p for p in items}
    requested_ids = [
        o["value_id"]
        for item in cart
        for o in item.get("options", [])
        if o.get("value_id")
    ]
    values = {
        v.pk: v
        for v in OptionValue.objects.select_related("group")
        .select_for_update()
        .filter(pk__in=requested_ids, is_available=True)
    }

    snapshot_items = []
    for item in cart:
        product = products.get(item["product_id"])
        if not product or not product.is_available:
            raise ValidationError(f"{item['name']} não está mais disponível.")

        from apps.inventory.services import stock_shortages_for_product

        shortages = stock_shortages_for_product(product, item["quantity"])
        if shortages:
            raise ValidationError(
                f"Estoque insuficiente para {product.name}: " + "; ".join(shortages)
            )

        allowed_groups = set(product.option_groups.values_list("id", flat=True))
        valid_options = []
        for option in item.get("options", []):
            value_id = option.get("value_id")
            if value_id == 0:  # opção legada de tamanho (sem acréscimo)
                valid_options.append(option)
                continue
            value = values.get(value_id)
            if not value or value.group_id not in allowed_groups:
                raise ValidationError(
                    f"Uma opção escolhida para {product.name} não está mais disponível."
                )
            valid_options.append(serialize_option(value))

        unit_price = calculate_unit_price(product.price, valid_options)
        snapshot_items.append(
            {
                "product": product,
                "product_name": product.name,
                "product_slug": product.slug,
                "image": item.get("image", ""),
                "options": valid_options,
                "custom_text": item.get("custom_text", ""),
                "desired_date": item.get("desired_date") or None,
                "notes": item.get("notes", ""),
                "requires_quote": bool(item.get("requires_quote")),
                "quantity": item["quantity"],
                "unit_price": unit_price,
                "line_total": money(unit_price * item["quantity"]),
            }
        )

    subtotal = money(sum(i["line_total"] for i in snapshot_items))
    coupon = cart.coupon
    coupon_code = coupon.code if coupon else ""
    coupon_items = [
        {"product_id": item["product"].pk, "line_total": item["line_total"]}
        for item in snapshot_items
    ]
    discount, error = (
        coupon.discount_for(subtotal, coupon_items) if coupon else (money(0), None)
    )
    if error:
        raise ValidationError(error)
    discount = money(discount or 0)

    if delivery_mode == "pickup":
        delivery_fee = money(0)
    else:
        delivery_fee = fee_for_cep(cleaned_data.get("cep", ""), subtotal)
    total = money(max(money(0), subtotal - discount + delivery_fee))

    requires_quote = any(i["requires_quote"] for i in snapshot_items)
    status = (
        Order.STATUS_AWAITING_QUOTE
        if requires_quote
        else Order.STATUS_AWAITING_PAYMENT
        if cleaned_data["payment_method"] != Order.PAYMENT_CASH
        else Order.STATUS_RECEIVED
    )
    payment_method = Order.PAYMENT_QUOTE if requires_quote else cleaned_data["payment_method"]

    desired_date = cleaned_data.get("desired_date")
    if desired_date:
        validate_capacity_for_date(
            desired_date, sum(item["quantity"] for item in snapshot_items)
        )
    email = cleaned_data["email"].strip().lower()
    customer, _ = Customer.objects.get_or_create(
        email=email,
        defaults={
            "name": cleaned_data["customer_name"].strip(),
            "phone": cleaned_data["phone"].strip(),
        },
    )
    # Cliente autenticado passa a ter seus pedidos vinculados à conta.
    if (
        getattr(request, "user", None)
        and request.user.is_authenticated
        and customer.user_id is None
        and not Customer.objects.filter(user=request.user).exclude(pk=customer.pk).exists()
    ):
        customer.user = request.user
        customer.save(update_fields=["user"])

    order = Order.objects.create(
        number=Order.generate_number(),
        status=status,
        customer=customer,
        customer_name=cleaned_data["customer_name"].strip(),
        email=email,
        phone=cleaned_data["phone"].strip(),
        delivery_mode=delivery_mode,
        cep=cleaned_data.get("cep", "").strip(),
        address=cleaned_data.get("address", "").strip(),
        complement=cleaned_data.get("complement", "").strip(),
        city=cleaned_data.get("city", "").strip(),
        state=cleaned_data.get("state", "").strip().upper(),
        desired_date=desired_date,
        desired_time=cleaned_data.get("desired_time", "").strip(),
        notes=cleaned_data.get("notes", "").strip(),
        lgpd_accepted=bool(cleaned_data.get("accept_lgpd")),
        payment_method=payment_method,
        coupon=coupon,
        coupon_code=coupon_code,
        subtotal=subtotal,
        discount=discount,
        delivery_fee=delivery_fee,
        total=total,
    )

    for data in snapshot_items:
        OrderItem.objects.create(order=order, **data)

    if coupon:
        Coupon.objects.filter(pk=coupon.pk).update(used_count=F("used_count") + 1)

    tokens = list(request.session.get(TOKEN_SESSION_KEY, []))
    tokens.append(str(order.token))
    request.session[TOKEN_SESSION_KEY] = tokens[-10:]  # mantém apenas os recentes
    cart.clear()
    award_points_for_order(order)
    send_order_confirmation(order)
    return order
