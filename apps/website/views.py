"""Views públicas do site."""

from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from apps.catalog.models import Category, Product
from apps.marketing.models import (
    Campaign,
    GalleryCategory,
    GalleryImage,
    InstagramPost,
    Testimonial,
)

from .models import Differentiator, HomeContent, LegalPage

INTRO_SESSION_KEY = "intro_seen"


def home(request):
    """Homepage completa. A intro aparece uma vez por sessão."""
    campaign_products = list(Campaign.active_products().select_related("category")[:8])
    featured = campaign_products or list(
        Product.objects.filter(is_available=True, is_featured=True)
        .select_related("category")
        .order_by("-created_at")[:8]
    )
    with_options = set(
        Product.option_groups.through.objects.filter(
            product_id__in=[p.pk for p in featured]
        ).values_list("product_id", flat=True)
    )
    for product in featured:
        product.has_options = product.pk in with_options

    categories = Category.objects.filter(is_active=True, show_in_home=True)

    return render(
        request,
        "website/home.html",
        {
            "home_content": HomeContent.current(),
            "show_intro": not request.session.get(INTRO_SESSION_KEY, False),
            "categories": categories,
            "featured_products": featured,
            "differentiators": Differentiator.objects.filter(is_active=True),
            "gallery_images": GalleryImage.objects.filter(is_active=True).select_related("category"),
            "gallery_categories": GalleryCategory.objects.filter(is_active=True),
            "testimonials": Testimonial.objects.filter(is_active=True),
            "instagram_posts": InstagramPost.objects.filter(is_active=True),
        },
    )


def intro_complete(request):
    """Marca a intro como vista e redireciona para o topo da home."""
    request.session[INTRO_SESSION_KEY] = True
    return redirect("website:home")


def intro_repeat(request):
    """Permite ao usuário ver a intro novamente."""
    request.session.pop(INTRO_SESSION_KEY, None)
    return redirect("website:home")


def legal_page(request, slug):
    page = get_object_or_404(LegalPage, slug=slug, is_active=True)
    return render(request, "website/legal.html", {"page": page})


def robots_txt(request):
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /carrinho/",
        "",
        (
            f"Sitemap: {settings.BRAND['site_url'].rstrip('/')}/sitemap.xml"
            if settings.BRAND.get("site_url")
            else "# Configure SITE_URL para gerar a URL canônica do sitemap."
        ),
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def sitemap_xml(request):
    from django.urls import reverse

    from apps.catalog.models import Category, Product

    paths = [reverse("website:home"), reverse("catalog:product_list")]
    paths += [
        reverse("catalog:product_detail", kwargs={"slug": slug})
        for slug in Product.objects.filter(is_available=True).values_list("slug", flat=True)
    ]
    paths += [
        f"{reverse('catalog:product_list')}?categoria={slug}"
        for slug in Category.objects.filter(is_active=True).values_list("slug", flat=True)
    ]

    base = settings.BRAND.get("site_url", "").rstrip("/")
    host = request.get_host()
    scheme = "https" if request.is_secure() else "http"

    def escape_xml(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    urls = "".join(
        f"<url><loc>{escape_xml(base + path if base else f'{scheme}://{host}{path}')}</loc></url>"
        for path in paths
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{urls}</urlset>"
    )
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")
