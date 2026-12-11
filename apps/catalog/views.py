"""Catálogo público com filtros, ordenação e paginação."""

from django.core.paginator import Paginator
from django.db.models import Avg, Q
from django.shortcuts import get_object_or_404, render

from apps.orders.cart import Cart

from .models import Category, Product

SORT_OPTIONS = {
    "recent": ("-created_at", "Mais recentes"),
    "price_asc": ("price", "Menor preço"),
    "price_desc": ("-price", "Maior preço"),
    "name": ("name", "Nome A–Z"),
}


def product_list(request):
    products = Product.objects.select_related("category")
    category_slug = request.GET.get("categoria", "").strip()
    query = request.GET.get("q", "").strip()
    availability = request.GET.get("disponibilidade", "all")
    featured_only = request.GET.get("destaques") == "1"
    sort = request.GET.get("ordem", "recent")
    if sort not in SORT_OPTIONS:
        sort = "recent"

    if category_slug:
        products = products.filter(category__slug=category_slug)
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(short_description__icontains=query)
        )
    if availability == "available":
        products = products.filter(is_available=True)
    elif availability == "unavailable":
        products = products.filter(is_available=False)
    if featured_only:
        products = products.filter(is_featured=True)

    products = products.order_by(SORT_OPTIONS[sort][0])
    paginator = Paginator(products, 12)
    page = paginator.get_page(request.GET.get("pagina"))

    categories = Category.objects.filter(is_active=True)
    active_category = categories.filter(slug=category_slug).first() if category_slug else None

    params = request.GET.copy()
    params.pop("pagina", None)
    return render(
        request,
        "catalog/product_list.html",
        {
            "products": page,
            "categories": categories,
            "active_category": active_category,
            "query": query,
            "availability": availability,
            "featured_only": featured_only,
            "sort": sort,
            "sort_options": {key: label for key, (_, label) in SORT_OPTIONS.items()},
            "query_string": params.urlencode(),
        },
    )


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category")
        .prefetch_related("images", "option_groups__values"),
        slug=slug,
    )

    editing_key = request.GET.get("editar", "")
    editing_item = next((i for i in Cart(request) if i["key"] == editing_key), None)

    approved = product.reviews.filter(is_approved=True)
    is_favorite = False
    if request.user.is_authenticated:
        is_favorite = product.favorited_by.filter(user=request.user).exists()

    return render(
        request,
        "catalog/product_detail.html",
        {
            "product": product,
            "editing_item": editing_item,
            "option_groups": list(product.option_groups.all()),
            "reviews": approved.select_related("customer")[:10],
            "review_count": approved.count(),
            "average_rating": approved.aggregate(avg=Avg("rating"))["avg"],
            "is_favorite": is_favorite,
        },
    )
