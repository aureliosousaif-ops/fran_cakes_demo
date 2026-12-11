"""Endpoints de carrinho, checkout, pedidos e clientes."""

from django.core.exceptions import ValidationError
from django.http import QueryDict
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.core.permissions import HasModelPermission
from apps.catalog.options import validate_selection

from .cart import Cart
from .models import Order
from .serializers import (
    CartAddSerializer,
    CartDeliverySerializer,
    CartSerializer,
    CheckoutSerializer,
    CouponApplySerializer,
    CustomerSerializer,
    OrderSerializer,
)


def cart_payload(cart: Cart) -> dict:
    return {
        "count": cart.count,
        "subtotal": cart.subtotal,
        "discount": cart.discount,
        "delivery_fee": cart.delivery_fee,
        "total": cart.total,
        "delivery_mode": cart.delivery_mode,
        "coupon_code": cart.coupon.code if cart.coupon else "",
        "items": list(cart),
    }


@extend_schema(responses=CartSerializer)
class CartView(APIView):
    """Carrinho da sessão atual (público)."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(CartSerializer(cart_payload(Cart(request))).data)


@extend_schema(request=CartAddSerializer, responses=CartSerializer)
class CartAddView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CartAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        product = get_object_or_404(Product, pk=data["product_id"], is_available=True)

        post_data = QueryDict(mutable=True)
        for key, values in data.get("options", {}).items():
            for value in values:
                post_data.appendlist(key, value)
        if data.get("custom_text"):
            post_data["custom_text"] = data["custom_text"]
        if data.get("desired_date"):
            post_data["desired_date"] = data["desired_date"].isoformat()
        if data.get("notes"):
            post_data["notes"] = data["notes"]
        if data.get("requires_quote"):
            post_data["requires_quote"] = "1"
        if product.sizes and not data.get("options"):
            post_data["size"] = product.sizes[0]

        options, personalization, errors = validate_selection(product, post_data)
        if errors:
            return Response({"errors": errors}, status=status.HTTP_400_BAD_REQUEST)

        Cart(request).add(product, options, personalization, quantity=data["quantity"])
        return Response(CartSerializer(cart_payload(Cart(request))).data, status=status.HTTP_201_CREATED)


@extend_schema(
    parameters=[OpenApiParameter("key", str, OpenApiParameter.PATH)],
    responses=CartSerializer,
)
class CartRemoveView(generics.GenericAPIView):
    serializer_class = CartSerializer
    permission_classes = [AllowAny]

    def post(self, request, key: str):
        Cart(request).remove(key)
        return Response(CartSerializer(cart_payload(Cart(request))).data)


@extend_schema(request=CouponApplySerializer, responses=CartSerializer)
class CartCouponView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        ok, message = Cart(request).apply_coupon(
            request.data.get("code", ""), getattr(request.user, "customer_profile", None)
        )
        payload = CartSerializer(cart_payload(Cart(request))).data
        return Response({**payload, "message": message}, status=200 if ok else 400)

    def delete(self, request):
        Cart(request).clear_coupon()
        return Response(CartSerializer(cart_payload(Cart(request))).data)


@extend_schema(request=CartDeliverySerializer, responses=CartSerializer)
class CartDeliveryView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        cart = Cart(request)
        cart.delivery_mode = request.data.get("delivery_mode", "pickup")
        return Response(CartSerializer(cart_payload(cart)).data)


@extend_schema(request=CheckoutSerializer, responses=OrderSerializer)
class CheckoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = CheckoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        try:
            order = serializer.save()
        except ValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)


class OrderListView(generics.ListAPIView):
    """Somente equipe: listagem completa de pedidos."""

    serializer_class = OrderSerializer
    permission_classes = [HasModelPermission]
    codename = "orders.view_order"
    filterset_fields = ["status", "payment_method", "delivery_mode", "customer"]
    search_fields = ["number", "customer_name", "email", "phone"]
    ordering_fields = ["created_at", "total", "desired_date"]
    ordering = ["-created_at"]

    def get_queryset(self):
        return Order.objects.select_related("customer").prefetch_related("items").all()


class OrderDetailView(generics.RetrieveAPIView):
    serializer_class = OrderSerializer
    permission_classes = [HasModelPermission]
    codename = "orders.view_order"
    queryset = Order.objects.select_related("customer").prefetch_related("items").all()


class CustomerListView(generics.ListAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [HasModelPermission]
    codename = "customers.view_customer"
    search_fields = ["name", "email", "phone"]
    ordering = ["name"]

    def get_queryset(self):
        from apps.customers.models import Customer

        return Customer.objects.all()


class CustomerDetailView(generics.RetrieveAPIView):
    serializer_class = CustomerSerializer
    permission_classes = [HasModelPermission]
    codename = "customers.view_customer"

    def get_queryset(self):
        from apps.customers.models import Customer

        return Customer.objects.all()
