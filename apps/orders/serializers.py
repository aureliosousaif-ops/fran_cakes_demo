"""Serializers da API de pedidos e carrinho."""

from rest_framework import serializers

from apps.core.validators import validate_cep, validate_future_date, validate_phone
from apps.customers.models import Customer

from .models import Order, OrderItem


class CartItemSerializer(serializers.Serializer):
    key = serializers.CharField()
    product_id = serializers.IntegerField()
    name = serializers.CharField()
    image = serializers.CharField()
    options = serializers.ListField(child=serializers.DictField())
    options_display = serializers.CharField()
    custom_text = serializers.CharField()
    desired_date = serializers.CharField()
    notes = serializers.CharField()
    requires_quote = serializers.BooleanField()
    quantity = serializers.IntegerField()
    unit_price_decimal = serializers.DecimalField(max_digits=12, decimal_places=2)
    line_total = serializers.DecimalField(max_digits=12, decimal_places=2)


class CartSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2)
    discount = serializers.DecimalField(max_digits=12, decimal_places=2)
    delivery_fee = serializers.DecimalField(max_digits=12, decimal_places=2)
    total = serializers.DecimalField(max_digits=12, decimal_places=2)
    delivery_mode = serializers.CharField()
    coupon_code = serializers.CharField()
    items = CartItemSerializer(many=True)


class CartAddSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    options = serializers.DictField(
        child=serializers.ListField(child=serializers.CharField()), required=False
    )
    custom_text = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    desired_date = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    requires_quote = serializers.BooleanField(required=False, default=False)
    quantity = serializers.IntegerField(min_value=1, max_value=20, default=1)


class CouponApplySerializer(serializers.Serializer):
    code = serializers.CharField(max_length=30)


class CartDeliverySerializer(serializers.Serializer):
    delivery_mode = serializers.ChoiceField(choices=["pickup", "delivery"])


class CheckoutSerializer(serializers.Serializer):
    customer_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=20, validators=[validate_phone])
    delivery_mode = serializers.ChoiceField(choices=Order.DELIVERY_CHOICES)
    cep = serializers.CharField(max_length=9, required=False, allow_blank=True)
    address = serializers.CharField(max_length=220, required=False, allow_blank=True)
    complement = serializers.CharField(max_length=120, required=False, allow_blank=True)
    city = serializers.CharField(max_length=100, required=False, allow_blank=True)
    state = serializers.CharField(max_length=2, required=False, allow_blank=True)
    desired_date = serializers.DateField(required=False, allow_null=True)
    desired_time = serializers.CharField(max_length=30, required=False, allow_blank=True)
    payment_method = serializers.ChoiceField(choices=Order.PAYMENT_CHOICES)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    accept_lgpd = serializers.BooleanField()

    def validate_desired_date(self, value):
        return validate_future_date(value) if value else value

    def validate(self, attrs):
        if attrs["delivery_mode"] == "delivery":
            validate_cep(attrs.get("cep", ""))
            for field in ("address", "city", "state"):
                if not attrs.get(field):
                    raise serializers.ValidationError(
                        {field: "Campo obrigatório para entrega."}
                    )
        return attrs

    def create(self, validated_data):
        from .checkout import create_order_from_cart

        validated_data["accept_lgpd"] = validated_data.get("accept_lgpd", False)
        return create_order_from_cart(self.context["request"], validated_data)


class OrderItemSerializer(serializers.ModelSerializer):
    options_display = serializers.CharField(read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id", "product", "product_name", "product_slug", "options", "options_display",
            "custom_text", "desired_date", "notes", "requires_quote", "quantity",
            "unit_price", "line_total",
        ]


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    customer_email = serializers.CharField(source="customer.email", read_only=True, default="")
    status_display = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Order
        fields = [
            "id", "number", "status", "status_display", "customer", "customer_email",
            "customer_name", "email", "phone", "delivery_mode", "cep", "address",
            "complement", "city", "state", "desired_date", "desired_time", "notes",
            "payment_method", "coupon_code", "subtotal", "discount", "delivery_fee",
            "total", "items", "created_at",
        ]


class CustomerSerializer(serializers.ModelSerializer):
    total_orders = serializers.IntegerField(read_only=True)
    total_spent = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Customer
        fields = [
            "id", "name", "email", "phone", "cep", "address", "city", "state",
            "notes", "accepts_marketing", "total_orders", "total_spent", "created_at",
        ]
