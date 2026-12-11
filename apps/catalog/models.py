"""Catálogo: categorias, produtos e imagens.

Os produtos começam vazios: nenhum item ou preço é criado automaticamente.
O cadastro é feito pelo painel administrativo com dados reais da marca.
"""

from decimal import Decimal

from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from apps.core.image_validators import validate_secure_image
from apps.core.models import TimeStampedModel


class Category(TimeStampedModel):
    name = models.CharField(_("nome"), max_length=100)
    slug = models.SlugField(_("slug"), max_length=120, unique=True)
    description = models.TextField(_("descrição"), blank=True)
    image = models.ImageField(_("imagem"), upload_to="categorias/", blank=True,
                              validators=[validate_secure_image])
    is_active = models.BooleanField(_("ativo"), default=True)
    show_in_home = models.BooleanField(_("exibir na homepage"), default=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)

    class Meta:
        verbose_name = _("categoria")
        verbose_name_plural = _("categorias")
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class PriceHistory(TimeStampedModel):
    """Registro imutável de alterações de preço e custo de referência."""

    product = models.ForeignKey("Product", on_delete=models.CASCADE, related_name="price_history",
                                verbose_name=_("produto"))
    old_price = models.DecimalField(_("preço anterior"), max_digits=10, decimal_places=2)
    new_price = models.DecimalField(_("novo preço"), max_digits=10, decimal_places=2)
    cost = models.DecimalField(_("custo unitário"), max_digits=10, decimal_places=2, default=0)
    margin = models.DecimalField(_("margem (%)"), max_digits=6, decimal_places=2, default=0)
    source = models.CharField(_("origem"), max_length=40, default="painel")

    class Meta:
        verbose_name = _("histórico de preço")
        verbose_name_plural = _("históricos de preço")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.product.name}: {self.old_price} → {self.new_price}"


class OptionGroup(TimeStampedModel):
    """Grupo de opções personalizáveis (Tamanho, Massa, Recheio, Cobertura...)."""

    name = models.CharField(_("nome"), max_length=80)
    slug = models.SlugField(_("slug"), max_length=90, unique=True)
    help_text = models.CharField(_("ajuda"), max_length=180, blank=True)
    is_required = models.BooleanField(_("obrigatório"), default=True)
    allows_multiple = models.BooleanField(_("permite múltipla escolha"), default=False)
    position = models.PositiveIntegerField(_("ordem"), default=0)

    class Meta:
        verbose_name = _("grupo de opções")
        verbose_name_plural = _("grupos de opções")
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return self.name


class OptionValue(TimeStampedModel):
    """Valor de um grupo, com acréscimo (ou desconto) de preço cadastrado."""

    group = models.ForeignKey(
        OptionGroup, on_delete=models.CASCADE, related_name="values", verbose_name=_("grupo")
    )
    name = models.CharField(_("nome"), max_length=100)
    price_delta = models.DecimalField(
        _("acréscimo de preço"), max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    is_available = models.BooleanField(_("disponível"), default=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)

    class Meta:
        verbose_name = _("opção")
        verbose_name_plural = _("opções")
        ordering = ["position", "name"]

    def __str__(self) -> str:
        return f"{self.group.name}: {self.name}"


class Product(TimeStampedModel):
    name = models.CharField(_("nome"), max_length=150)
    slug = models.SlugField(_("slug"), max_length=170, unique=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
        verbose_name=_("categoria"),
    )
    option_groups = models.ManyToManyField(
        OptionGroup,
        blank=True,
        related_name="products",
        verbose_name=_("grupos de opções"),
    )
    short_description = models.CharField(_("descrição curta"), max_length=240, blank=True)
    description = models.TextField(_("descrição"), blank=True)
    price = models.DecimalField(
        _("preço"), max_digits=10, decimal_places=2, default=Decimal("0.00")
    )
    image = models.ImageField(_("imagem principal"), upload_to="produtos/", blank=True,
                              validators=[validate_secure_image])
    is_available = models.BooleanField(_("disponível"), default=True)
    is_featured = models.BooleanField(_("destaque na homepage"), default=False)
    size_options = models.TextField(
        _("tamanhos disponíveis"),
        blank=True,
        help_text=_("Um tamanho por linha. Ex.: Pequeno|Médio|Grande"),
    )
    lead_time_days = models.PositiveIntegerField(
        _("prazo de encomenda (dias)"), default=2
    )
    ingredients_info = models.TextField(
        _("informações de ingredientes"), blank=True,
        help_text=_("Alérgenos ou informações relevantes. Preencher com dados reais."),
    )

    class Meta:
        verbose_name = _("produto")
        verbose_name_plural = _("produtos")
        ordering = ["-is_featured", "name"]
        indexes = [
            models.Index(
                fields=["is_available", "is_featured"],
                name="idx_catalog_available_featured",
            )
        ]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:product_detail", kwargs={"slug": self.slug})

    def save(self, *args, **kwargs):
        previous = None
        if self.pk:
            previous = type(self).objects.filter(pk=self.pk).values_list("price", flat=True).first()
        super().save(*args, **kwargs)
        if previous is not None and previous != self.price:
            from apps.catalog.pricing_suggestion import margin_percent

            recipe = getattr(self, "recipe", None)
            PriceHistory.objects.create(
                product=self,
                old_price=previous,
                new_price=self.price,
                cost=recipe.cost_per_unit if recipe and recipe.is_active else Decimal("0.00"),
                margin=margin_percent(),
                source="painel",
            )

    @property
    def sizes(self) -> list[str]:
        return [line.strip() for line in self.size_options.splitlines() if line.strip()]

    @property
    def is_sold_out(self) -> bool:
        return not self.is_available


class ProductImage(TimeStampedModel):
    product = models.ForeignKey(
        Product, on_delete=models.CASCADE, related_name="images", verbose_name=_("produto")
    )
    image = models.ImageField(_("imagem"), upload_to="produtos/galeria/",
                              validators=[validate_secure_image])
    alt = models.CharField(_("texto alternativo"), max_length=180, blank=True)
    position = models.PositiveIntegerField(_("ordem"), default=0)

    class Meta:
        verbose_name = _("imagem do produto")
        verbose_name_plural = _("imagens do produto")
        ordering = ["position", "created_at"]

    def __str__(self) -> str:
        return f"{self.product.name} — imagem {self.position}"
