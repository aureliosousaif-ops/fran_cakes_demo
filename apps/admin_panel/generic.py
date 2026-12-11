"""CRUDs simples reutilizáveis para modelos já existentes no painel."""

from functools import partial

from django.apps import apps
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.forms import modelform_factory
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.core.audit import log_action
from apps.core.models import AuditLog
from apps.core.roles import panel_permission_required
from .decorators import painel_required


def list_view(request, spec):
    model = apps.get_model(spec["model"])
    queryset = model.objects.all()
    query = request.GET.get("q", "").strip()
    search_fields = spec.get("search_fields", [])
    if query and search_fields:
        condition = Q()
        for field in search_fields:
            condition |= Q(**{f"{field}__icontains": query})
        queryset = queryset.filter(condition)
    queryset = queryset.order_by(*spec.get("ordering", ["pk"]))

    columns = spec["columns"]
    rows = []
    for obj in queryset:
        values = []
        for column in columns:
            value = getattr(obj, column, "")
            if callable(value):
                value = value()
            values.append(str(value) if value is not None else "—")
        rows.append({"pk": obj.pk, "values": values, "object": obj})

    page = Paginator(rows, spec.get("per_page", 20)).get_page(request.GET.get("pagina"))
    return render(
        request,
        spec.get("list_template", "admin_panel/simple_list.html"),
        {
            "title": spec["title"],
            "page": page,
            "headers": spec.get("headers", columns),
            "urls": spec["urls"],
            "query": query,
            "has_search": bool(search_fields),
            "singleton": spec.get("singleton", False),
            "note": spec.get("note", ""),
        },
    )


def form_view(request, spec, pk=None):
    model = apps.get_model(spec["model"])
    instance = None
    if spec.get("singleton"):
        instance = model.objects.filter(pk=1).first()
    elif pk:
        instance = get_object_or_404(model, pk=pk)

    FormClass = spec.get("form_class") or modelform_factory(model, fields=spec["fields"])
    form = FormClass(request.POST or None, request.FILES or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(
            request,
            AuditLog.ACTION_UPDATE if instance else AuditLog.ACTION_CREATE,
            obj,
        )
        messages.success(request, f"{spec['title']} salvo.")
        return redirect_after_save(request, spec)
    return render(
        request,
        spec.get("form_template", "admin_panel/simple_form.html"),
        {"title": spec["title"], "form": form, "object": instance, "urls": spec["urls"]},
    )


def delete_view(request, spec, pk):
    model = apps.get_model(spec["model"])
    obj = get_object_or_404(model, pk=pk)
    log_action(request, AuditLog.ACTION_DELETE, obj)
    obj.delete()
    messages.success(request, "Registro excluído.")
    return redirect_after_save(request, spec)


def redirect_after_save(request, spec):
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return HttpResponseRedirect(next_url)
    return HttpResponseRedirect(reverse(spec["urls"]["list"]))


def build_crud(spec, permission):
    """Devolve (list, create, update, delete) já decorados para uma spec."""
    guard = lambda view: painel_required(panel_permission_required(permission)(view))

    list_fn = guard(partial(list_view, spec=spec))

    def create_fn(request):
        return form_view(request, spec)

    def update_fn(request, pk):
        return form_view(request, spec, pk)

    def delete_fn(request, pk):
        return delete_view(request, spec, pk)

    create_fn = guard(create_fn)
    update_fn = guard(update_fn)
    delete_fn = guard(require_POST(delete_fn))
    return list_fn, create_fn, update_fn, delete_fn
