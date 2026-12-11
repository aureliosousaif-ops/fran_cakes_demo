"""Rotas das páginas públicas, SEO e páginas legais."""

from django.urls import path

from . import views

app_name = "website"

urlpatterns = [
    path("", views.home, name="home"),
    path("intro/concluir/", views.intro_complete, name="intro_complete"),
    path("intro/repetir/", views.intro_repeat, name="intro_repeat"),
    path("privacidade/", views.legal_page, {"slug": "privacidade"}, name="privacy"),
    path("termos/", views.legal_page, {"slug": "termos"}, name="terms"),
    path("robots.txt", views.robots_txt, name="robots"),
    path("sitemap.xml", views.sitemap_xml, name="sitemap"),
]
