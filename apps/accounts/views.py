"""Views da área do cliente (perfil, pedidos, favoritos, LGPD e avaliações)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.catalog.models import Product
from apps.customers.models import Customer
from apps.marketing.models import ProductReview
from apps.orders.checkout import TOKEN_SESSION_KEY
from apps.orders.models import Order

from .forms import AddressForm, CustomerRegistrationForm, ProfileForm, ReviewForm
from .models import Address, Consent, Favorite, LoyaltyAccount
from .services import anonymize_user, export_as_json


class RateLimitedLoginView(auth_views.LoginView):
    """Login com limite de tentativas falhas por IP + usuário."""

    def post(self, request, *args, **kwargs):
        ip = self._client_ip(request)
        username = (request.POST.get("username") or "").strip().lower()
        key = f"login_attempts:{ip}:{username}"
        limit = getattr(settings, "LOGIN_MAX_ATTEMPTS", 5)
        window = getattr(settings, "LOGIN_LOCKOUT_SECONDS", 900)
        attempts = cache.get(key, 0)

        if attempts >= limit:
            messages.error(request, "Muitas tentativas. Aguarde alguns minutos para entrar.")
            return self.render_to_response(self.get_context_data(form=self.get_form()))

        response = super().post(request, *args, **kwargs)
        if request.user.is_authenticated:
            cache.delete(key)
        else:
            cache.set(key, attempts + 1, window)
        return response

    @staticmethod
    def _client_ip(request):
        remote = request.META.get("REMOTE_ADDR", "unknown")
        trusted = getattr(settings, "TRUST_X_FORWARDED_FOR", False)
        proxies = getattr(settings, "TRUSTED_PROXY_IPS", []) or []
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if trusted and remote in proxies and forwarded:
            return forwarded.split(",")[0].strip()
        return remote


def _customer_for(user):
    if getattr(user, "customer_profile", None):
        return user.customer_profile
    return Customer.objects.filter(user=user).first() or Customer.objects.filter(email=user.email).first()


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = CustomerRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        Consent.objects.update_or_create(
            user=user,
            kind="marketing",
            defaults={"accepted": False},
        )
        messages.success(request, "Conta criada. Você já pode acompanhar seus pedidos.")
        return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def dashboard(request):
    customer = _customer_for(request.user)
    orders = Order.objects.filter(customer=customer) if customer else Order.objects.none()
    context = {
        "orders": orders.select_related("coupon").prefetch_related("items")[:5],
        "favorite_count": Favorite.objects.filter(user=request.user).count(),
        "points": getattr(LoyaltyAccount.objects.filter(user=request.user).first(), "points", 0),
        "address_count": Address.objects.filter(user=request.user).count(),
    }
    return render(request, "accounts/dashboard.html", context)


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        Customer.objects.filter(email=user.email).update(name=user.name, phone=user.phone)
        messages.success(request, "Dados atualizados.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})


@login_required
def address_list(request):
    addresses = Address.objects.filter(user=request.user)
    return render(request, "accounts/address_list.html", {"addresses": addresses})


@login_required
def address_form(request, pk=None):
    address = get_object_or_404(Address, pk=pk, user=request.user) if pk else None
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.user = request.user
        if obj.is_default:
            Address.objects.filter(user=request.user).update(is_default=False)
        obj.save()
        messages.success(request, "Endereço salvo.")
        return redirect("accounts:address_list")
    return render(request, "accounts/address_form.html", {"form": form, "address": address})


@login_required
@require_POST
def address_delete(request, pk):
    address = get_object_or_404(Address, pk=pk, user=request.user)
    address.delete()
    messages.success(request, "Endereço removido.")
    return redirect("accounts:address_list")


@login_required
def order_list(request):
    customer = _customer_for(request.user)
    orders = Order.objects.filter(customer=customer) if customer else Order.objects.none()
    return render(
        request,
        "accounts/order_list.html",
        {"orders": orders.select_related("coupon").prefetch_related("items")},
    )


@login_required
def order_detail(request, token):
    customer = _customer_for(request.user)
    order = get_object_or_404(Order, token=token)
    owned = (customer and order.customer_id == customer.pk) or order.email.lower() == request.user.email.lower()
    if not owned:
        messages.error(request, "Pedido não encontrado.")
        return redirect("accounts:order_list")
    # Permite o acompanhamento pelo portal também em sessões antigas.
    tokens = list(request.session.get(TOKEN_SESSION_KEY, []))
    if str(order.token) not in tokens:
        request.session[TOKEN_SESSION_KEY] = (tokens + [str(order.token)])[-10:]
    return render(request, "accounts/order_detail.html", {"order": order})


@login_required
def favorite_list(request):
    favorites = Favorite.objects.filter(user=request.user).select_related("product")
    return render(request, "accounts/favorite_list.html", {"favorites": favorites})


@login_required
@require_POST
def toggle_favorite(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    favorite = Favorite.objects.filter(user=request.user, product=product).first()
    if favorite:
        favorite.delete()
        created = False
    else:
        Favorite.objects.create(user=request.user, product=product)
        created = True
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"favorite": created})
    messages.success(request, "Favoritos atualizados.")
    return redirect(request.POST.get("next") or product.get_absolute_url())


@login_required
def points(request):
    account, _ = LoyaltyAccount.objects.get_or_create(user=request.user)
    return render(
        request,
        "accounts/points.html",
        {"account": account, "transactions": account.transactions.all()[:20]},
    )


@login_required
def privacy(request):
    consents = Consent.objects.filter(user=request.user)
    return render(request, "accounts/privacy.html", {"consents": consents})


@login_required
@require_POST
def update_consent(request, kind):
    accepted = request.POST.get("accepted") == "on"
    kind = kind[:40]
    consent, _ = Consent.objects.update_or_create(
        user=request.user,
        kind=kind,
        defaults={"accepted": accepted, "accepted_at": timezone_now() if accepted else None},
    )
    # O público de marketing lê Customer.accepts_marketing, não o Consent.
    # Sem esta sincronização, retirar o consentimento na área do cliente não
    # remove o cliente da audiência (LGPD).
    if kind == "marketing":
        customer = _customer_for(request.user)
        if customer:
            Customer.objects.filter(pk=customer.pk).update(accepts_marketing=accepted)
    messages.success(request, "Preferência salva.")
    return redirect("accounts:privacy")


def timezone_now():
    from django.utils import timezone

    return timezone.now()


@login_required
def export_data(request):
    response = HttpResponse(export_as_json(request.user), content_type="application/json; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="meus-dados-fran-menezes.json"'
    return response


@login_required
@require_POST
def delete_data(request):
    if request.POST.get("confirm") != "EXCLUIR":
        messages.error(request, "Confirme digitando EXCLUIR.")
        return redirect("accounts:privacy")
    anonymize_user(request.user)
    messages.success(request, "Seus dados foram anonimizados.")
    return redirect("accounts:logout")


@login_required
def review_create(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_available=True)
    customer = _customer_for(request.user)
    orders = Order.objects.filter(customer=customer) if customer else Order.objects.none()
    purchased_order = orders.filter(items__product=product, status=Order.STATUS_COMPLETED).first()
    form = ReviewForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.product = product
        review.user = request.user
        review.customer = customer
        review.order = purchased_order
        review.is_verified_purchase = bool(purchased_order)
        review.is_approved = False
        review.save()
        messages.success(request, "Avaliação enviada. Ela será publicada após moderação.")
        return redirect(product.get_absolute_url())
    return render(
        request,
        "accounts/review_form.html",
        {"form": form, "product": product, "verified": bool(purchased_order)},
    )


@login_required
@require_POST
def review_update(request, pk):
    """Permite ao autor editar texto/nota enquanto a avaliação não foi aprovada."""
    review = get_object_or_404(ProductReview, pk=pk, user=request.user, is_approved=False)
    form = ReviewForm(request.POST or None, instance=review)
    if form.is_valid():
        form.save()
        messages.success(request, "Avaliação atualizada.")
    return redirect(review.product.get_absolute_url())


# --- Recompensas e resgate ---

@login_required
def rewards(request):
    from .models import Redemption, Reward

    account, _ = LoyaltyAccount.objects.get_or_create(user=request.user)
    return render(
        request,
        "accounts/rewards.html",
        {
            "account": account,
            "rewards": Reward.objects.filter(is_active=True),
            "redemptions": Redemption.objects.filter(user=request.user)[:20],
        },
    )


@login_required
@require_POST
def redeem_reward(request, pk):
    from .loyalty import redeem_reward as redeem
    from .models import Reward

    reward = get_object_or_404(Reward, pk=pk, is_active=True)
    ok, message, _ = redeem(request.user, reward)
    if ok:
        messages.success(request, message)
    else:
        messages.error(request, message)
    return redirect("accounts:rewards")
