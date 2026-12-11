"""URLs raiz do projeto."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.http import JsonResponse
from django.urls import include, path


def healthcheck(request):
    """Healthcheck com verificação real de conexão com o banco."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "error", "service": "fran-menezes-doceria", "db": "down"}, status=503)
    return JsonResponse({"status": "ok", "service": "fran-menezes-doceria", "db": "up"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", healthcheck, name="healthcheck"),
    path("", include("apps.whatsapp.urls")),
    path("", include("apps.payments.urls")),
    path("painel/", include("apps.admin_panel.urls")),
    path("conta/", include("apps.accounts.urls")),
    path("api/v1/", include("config.api_urls")),
    path("", include("apps.website.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.orders.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
