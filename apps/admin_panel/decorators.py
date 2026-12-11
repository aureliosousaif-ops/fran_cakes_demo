"""Controle de acesso ao painel administrativo."""

from functools import wraps
from urllib.parse import quote

from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse


def painel_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            login_url = reverse("admin_panel:login")
            return redirect(f"{login_url}?next={quote(request.get_full_path())}")
        # Exige as duas condições: flag legada ``is_staff`` e cargo
        # administrativo. Assim, uma conta de cliente nunca entra no painel
        # mesmo que tenha ``is_staff=True`` por herança de dados antigos.
        if not getattr(request.user, "can_access_panel", False):
            raise PermissionDenied("Acesso restrito à equipe da doceria.")
        return view_func(request, *args, **kwargs)

    return _wrapped
