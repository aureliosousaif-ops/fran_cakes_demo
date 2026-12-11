"""URLs da área do cliente."""

from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .views import RateLimitedLoginView

app_name = "accounts"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("cadastro/", views.register, name="register"),
    path(
        "entrar/",
        RateLimitedLoginView.as_view(
            template_name="accounts/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("sair/", auth_views.LogoutView.as_view(next_page="/"), name="logout"),
    path(
        "recuperar-senha/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/password_reset.html",
            email_template_name="accounts/password_reset_email.html",
            subject_template_name="accounts/password_reset_subject.txt",
            success_url=reverse_lazy("accounts:password_reset_done"),
        ),
        name="password_reset",
    ),
    path(
        "recuperar-senha/enviado/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"),
        name="password_reset_done",
    ),
    path(
        "recuperar-senha/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html",
            success_url=reverse_lazy("accounts:password_reset_complete"),
        ),
        name="password_reset_confirm",
    ),
    path(
        "recuperar-senha/concluido/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/password_reset_complete.html"
        ),
        name="password_reset_complete",
    ),
    path("perfil/", views.profile, name="profile"),
    path("enderecos/", views.address_list, name="address_list"),
    path("enderecos/novo/", views.address_form, name="address_create"),
    path("enderecos/<int:pk>/editar/", views.address_form, name="address_update"),
    path("enderecos/<int:pk>/excluir/", views.address_delete, name="address_delete"),
    path("pedidos/", views.order_list, name="order_list"),
    path("pedidos/<uuid:token>/", views.order_detail, name="order_detail"),
    path("favoritos/", views.favorite_list, name="favorite_list"),
    path("favoritos/<int:product_id>/alternar/", views.toggle_favorite, name="toggle_favorite"),
    path("pontos/", views.points, name="points"),
    path("pontos/recompensas/", views.rewards, name="rewards"),
    path("pontos/recompensas/<int:pk>/resgatar/", views.redeem_reward, name="redeem_reward"),
    path("privacidade/", views.privacy, name="privacy"),
    path("privacidade/consentimento/<str:kind>/", views.update_consent, name="update_consent"),
    path("privacidade/exportar/", views.export_data, name="export_data"),
    path("privacidade/excluir/", views.delete_data, name="delete_data"),
    path("avaliar/<int:product_id>/", views.review_create, name="review_create"),
    path("avaliacoes/<int:pk>/editar/", views.review_update, name="review_update"),
]
