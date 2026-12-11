"""Carrinho baseado em sessão com personalização, cupom e entrega.

O preço unitário é gravado no carrinho no momento da adição, mas **revalidado**
no checkout: os valores das opções são relidos do banco antes de criar o pedido.
"""

from decimal import Decimal

from apps.catalog.pricing import calculate_unit_price
from apps.catalog.options import options_signature
from apps.core.utils import money

from .models import Coupon, ShippingConfig

CART_SESSION_KEY = "fran_cart"
COUPON_SESSION_KEY = "fran_coupon"
DELIVERY_SESSION_KEY = "fran_delivery_mode"
MAX_QUANTITY_PER_ITEM = 20


class Cart:
    def __init__(self, request):
        self.session = request.session
        cart = self.session.get(CART_SESSION_KEY)
        if not isinstance(cart, dict):
            cart = {}
            self.session[CART_SESSION_KEY] = cart
        self.cart = cart

    def add(
        self,
        product,
        options: list[dict],
        personalization: dict,
        quantity: int = 1,
        replace_key: str | None = None,
    ) -> str:
        quantity = max(1, min(int(quantity), MAX_QUANTITY_PER_ITEM))
        unit_price = calculate_unit_price(product.price, options)
        key = f"{product.pk}:{options_signature(options, personalization)}"

        if replace_key:
            self.remove(replace_key)

        if key not in self.cart:
            self.cart[key] = {
                "product_id": product.pk,
                "name": product.name,
                "slug": product.slug,
                "image": product.image.url if product.image else "",
                "options": options,
                "unit_price": str(unit_price),
                "custom_text": personalization.get("custom_text", ""),
                "desired_date": personalization.get("desired_date", ""),
                "notes": personalization.get("notes", ""),
                "requires_quote": bool(personalization.get("requires_quote")),
                "quantity": 0,
            }
        self.cart[key]["quantity"] = min(
            self.cart[key]["quantity"] + quantity, MAX_QUANTITY_PER_ITEM
        )
        self.session.modified = True
        return key

    def update(self, key: str, quantity: int) -> None:
        if key not in self.cart:
            return
        quantity = int(quantity)
        if quantity <= 0:
            self.remove(key)
            return
        self.cart[key]["quantity"] = min(quantity, MAX_QUANTITY_PER_ITEM)
        self.session.modified = True

    def remove(self, key: str) -> None:
        if key in self.cart:
            del self.cart[key]
            self.session.modified = True

    def clear(self) -> None:
        self.session.pop(CART_SESSION_KEY, None)
        self.session.pop(COUPON_SESSION_KEY, None)
        self.session.pop(DELIVERY_SESSION_KEY, None)
        self.session.modified = True

    def __iter__(self):
        for key, item in self.cart.items():
            unit_price = money(item["unit_price"])
            yield {
                "key": key,
                **item,
                "unit_price_decimal": unit_price,
                "line_total": money(unit_price * item["quantity"]),
                "options_display": " · ".join(
                    f"{o['group_name']}: {o['name']}" for o in item.get("options", [])
                ),
                "option_ids": [
                    o.get("value_id") for o in item.get("options", []) if o.get("value_id")
                ],
            }

    @property
    def count(self) -> int:
        return sum(item["quantity"] for item in self.cart.values())

    @property
    def subtotal(self) -> Decimal:
        return money(
            sum(Decimal(i["unit_price"]) * i["quantity"] for i in self.cart.values())
        )

    @property
    def delivery_mode(self) -> str:
        return self.session.get(DELIVERY_SESSION_KEY, "pickup")

    @delivery_mode.setter
    def delivery_mode(self, value: str) -> None:
        if value not in ("pickup", "delivery"):
            value = "pickup"
        self.session[DELIVERY_SESSION_KEY] = value
        self.session.modified = True

    @property
    def delivery_fee(self) -> Decimal:
        config = ShippingConfig.get_solo()
        if self.delivery_mode == "pickup":
            return money(0)
        return config.fee_for(self.subtotal)

    def _coupon_items(self):
        return [
            {
                "product_id": item["product_id"],
                "line_total": money(Decimal(item["unit_price"]) * item["quantity"]),
            }
            for item in self.cart.values()
        ]

    @property
    def coupon(self):
        code = self.session.get(COUPON_SESSION_KEY, "")
        if not code:
            return None
        coupon = Coupon.objects.filter(code__iexact=code).first()
        if not coupon:
            self.clear_coupon()
            return None
        discount, error = coupon.discount_for(self.subtotal, self._coupon_items())
        if error:
            self.clear_coupon()
            return None
        return coupon

    @property
    def discount(self) -> Decimal:
        coupon = self.coupon
        if not coupon:
            return money(0)
        discount, error = coupon.discount_for(self.subtotal, self._coupon_items())
        return money(0) if error else discount

    @property
    def total(self) -> Decimal:
        return money(max(Decimal("0"), self.subtotal - self.discount + self.delivery_fee))

    def apply_coupon(self, code: str, customer=None):
        code = (code or "").strip().upper()
        if not code:
            self.clear_coupon()
            return False, "Informe um código de cupom."
        coupon = Coupon.objects.filter(code=code).first()
        if not coupon:
            return False, "Cupom não encontrado."
        if coupon.customer_id and (not customer or coupon.customer_id != customer.pk):
            return False, "Este cupom é exclusivo de outro cliente."
        _, error = coupon.discount_for(self.subtotal, self._coupon_items())
        if error:
            return False, error
        self.session[COUPON_SESSION_KEY] = code
        self.session.modified = True
        return True, "Cupom aplicado."

    def clear_coupon(self) -> None:
        self.session.pop(COUPON_SESSION_KEY, None)
        self.session.modified = True

    def as_dict(self) -> dict:
        return {
            "count": self.count,
            "subtotal": str(self.subtotal),
            "discount": str(self.discount),
            "delivery_fee": str(self.delivery_fee),
            "total": str(self.total),
        }
