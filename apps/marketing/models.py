"""Conteúdos de apoio da homepage.

Nenhum depoimento é criado automaticamente. Quando cadastrados como
``is_demo=True``, aparecem identificados como demonstração no site.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Product
from apps.core.image_validators import validate_secure_image
from apps.core.models import TimeStampedModel
from apps.customers.models import Customer
from apps.orders.models import Order


class GalleryCategory(TimeStampedModel):
    """Categoria usada para organizar as fotografias da galeria."""

    name = models.CharField(_("nome"), max_length=80)
    slug = models.SlugField(_("slug"), max_length=90, unique=True)
    description = models.TextField(_("descrição"), blank=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("categoria da galeria")
        verbose_name_plural = _("categorias da galeria")
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class GalleryImage(TimeStampedModel):
    title = models.CharField(_("título"), max_length=120)
    image = models.ImageField(_("imagem"), upload_to="galeria/",
                              validators=[validate_secure_image])
    alt = models.CharField(_("texto alternativo"), max_length=180, blank=True)
    description = models.TextField(_("descrição"), blank=True)
    category = models.ForeignKey(
        GalleryCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="images",
        verbose_name=_("categoria"),
    )
    position = models.PositiveIntegerField(_("ordem"), default=0)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("imagem da galeria")
        verbose_name_plural = _("galeria")
        ordering = ["position", "-created_at"]

    def __str__(self) -> str:
        return self.title


class ProductReview(TimeStampedModel):
    """Avaliação transacional de um produto, vinculada a uma compra real."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="reviews", verbose_name=_("produto")
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        verbose_name=_("pedido"),
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        verbose_name=_("cliente"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        verbose_name=_("conta"),
    )
    rating = models.PositiveSmallIntegerField(
        _("nota"), default=5, validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    comment = models.TextField(_("comentário"))
    date = models.DateField(_("data da avaliação"), default=timezone.localdate)
    image = models.ImageField(_("foto"), upload_to="avaliacoes/", blank=True,
                              validators=[validate_secure_image])
    is_verified_purchase = models.BooleanField(_("compra verificada"), default=False)
    is_approved = models.BooleanField(_("aprovada"), default=False)
    store_response = models.TextField(_("resposta da doceria"), blank=True)

    class Meta:
        verbose_name = _("avaliação de produto")
        verbose_name_plural = _("avaliações de produtos")
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["product", "is_approved"],
                name="idx_review_product_approved",
            )
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "product"],
                name="uniq_review_order_product",
                condition=models.Q(order__isnull=False),
            )
        ]

    def __str__(self) -> str:
        return f"{self.product.name} — {self.rating}★"


class Testimonial(TimeStampedModel):
    name = models.CharField(_("nome do cliente"), max_length=100)
    rating = models.PositiveSmallIntegerField(_("nota"), default=5)
    comment = models.TextField(_("comentário"))
    date = models.DateField(_("data"), blank=True, null=True)
    is_demo = models.BooleanField(
        _("é demonstração"),
        default=False,
        help_text=_("Exibe um selo visível identificando que não é um depoimento real."),
    )
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("depoimento")
        verbose_name_plural = _("depoimentos")
        # PostgreSQL e SQLite discordam sobre NULL em DESC; forçar NULL por último.
        ordering = [F("date").desc(nulls_last=True), "-created_at"]

    def __str__(self) -> str:
        return self.name


class InstagramPost(TimeStampedModel):
    """Cadastro manual de publicações.

    Não simula integração com a API Meta. Quando a integração oficial for
    habilitada, este modelo pode ser alimentado automaticamente.
    """

    image = models.ImageField(_("imagem"), upload_to="instagram/",
                              validators=[validate_secure_image])
    caption = models.CharField(_("legenda"), max_length=280, blank=True)
    url = models.URLField(_("link da publicação"), blank=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("publicação do Instagram")
        verbose_name_plural = _("publicações do Instagram")
        ordering = ["position", "-created_at"]

    def __str__(self) -> str:
        return self.caption or f"Publicação {self.pk}"


class Campaign(TimeStampedModel):
    """Campanha com janela, desconto e produtos em destaque programados."""

    TYPE_PERCENT = "percent"
    TYPE_FIXED = "fixed"

    TYPE_CHOICES = [
        (TYPE_PERCENT, _("Percentual")),
        (TYPE_FIXED, _("Valor fixo")),
    ]

    name = models.CharField(_("nome"), max_length=120)
    slug = models.SlugField(_("slug"), max_length=140, unique=True)
    description = models.TextField(_("descrição"), blank=True)
    starts_at = models.DateTimeField(_("início"))
    ends_at = models.DateTimeField(_("fim"))
    discount_type = models.CharField(_("tipo de desconto"), max_length=8,
                                     choices=TYPE_CHOICES, default=TYPE_PERCENT)
    discount_value = models.DecimalField(
        _("valor do desconto"), max_digits=10, decimal_places=2, default=0
    )
    products = models.ManyToManyField(
        Product, blank=True, related_name="campaigns", verbose_name=_("produtos")
    )
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("campanha")
        verbose_name_plural = _("campanhas")
        ordering = ["-starts_at"]

    def __str__(self) -> str:
        return self.name

    @classmethod
    def active_products(cls, now=None):
        """Produtos das campanhas vigentes, sem duplicatas."""
        from django.utils import timezone

        now = now or timezone.now()
        return Product.objects.filter(
            campaigns__is_active=True,
            campaigns__starts_at__lte=now,
            campaigns__ends_at__gte=now,
            is_available=True,
        ).distinct()
