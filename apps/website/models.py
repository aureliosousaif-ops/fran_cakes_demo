"""Conteúdos institucionais editáveis pelo painel administrativo."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.image_validators import validate_secure_image
from apps.core.models import TimeStampedModel


class HomeContent(TimeStampedModel):
    """Textos da homepage. A interface pública usa o registro ativo mais recente.

    Nenhum texto biográfico é inventado: os campos começam vazios e devem ser
    preenchidos pelo administrador com informações reais da marca.
    """

    title = models.CharField(_("título"), max_length=120)
    slug = models.SlugField(_("slug"), max_length=140, unique=True)
    headline = models.CharField(_("chamada principal"), max_length=180, blank=True)
    subtitle = models.TextField(_("texto de apresentação"), blank=True)
    hero_image = models.ImageField(_("imagem do destaque"), upload_to="website/hero/", blank=True,
                                   validators=[validate_secure_image])
    story_title = models.CharField(_("título da seção sobre"), max_length=120, blank=True)
    story_text = models.TextField(_("texto sobre a marca"), blank=True)
    story_image = models.ImageField(_("imagem da seção sobre"), upload_to="website/sobre/", blank=True,
                                    validators=[validate_secure_image])
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("conteúdo da homepage")
        verbose_name_plural = _("conteúdos da homepage")

    def __str__(self) -> str:
        return self.title

    @classmethod
    def current(cls):
        return cls.objects.filter(is_active=True).order_by("-updated_at").first()


class Differentiator(TimeStampedModel):
    """Diferencial exibido na homepage. Textos definidos pelo administrador."""

    title = models.CharField(_("título"), max_length=100)
    description = models.TextField(_("descrição"), blank=True)
    icon = models.CharField(
        _("ícone"),
        max_length=30,
        default="heart",
        help_text=_("Nome do ícone: heart, cake, sparkles, leaf, hand, clock."),
    )
    position = models.PositiveIntegerField(_("ordem"), default=0)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("diferencial")
        verbose_name_plural = _("diferenciais")
        ordering = ["position", "title"]

    def __str__(self) -> str:
        return self.title


class StoreProfile(TimeStampedModel):
    """Dados comerciais e de contato editáveis pelo painel (registro único).

    Valores em branco fazem o site continuar usando o fallback de ``settings.BRAND``.
    Assim, nenhuma informação é inventada: o painel apenas preenche o que a
    proprietária informar. Nunca armazene tokens ou segredos aqui — esta tela
    é acessível ao proprietário, não ao desenvolvedor.
    """

    store_name = models.CharField(_("nome comercial"), max_length=120, blank=True)
    description = models.TextField(_("descrição institucional"), blank=True)
    phone = models.CharField(_("telefone"), max_length=30, blank=True)
    email = models.EmailField(_("e-mail"), blank=True)
    whatsapp_number = models.CharField(_("WhatsApp"), max_length=30, blank=True)
    whatsapp_message = models.CharField(_("mensagem padrão do WhatsApp"), max_length=180, blank=True)
    instagram_url = models.URLField(_("Instagram"), blank=True)
    facebook_url = models.URLField(_("Facebook"), blank=True)
    address = models.CharField(_("endereço"), max_length=220, blank=True)
    google_maps_url = models.URLField(_("Google Maps"), blank=True)
    opening_hours = models.CharField(_("horários de funcionamento"), max_length=180, blank=True)
    delivery_info = models.TextField(_("informações de entrega"), blank=True)
    banner = models.ImageField(
        _("banner"), upload_to="website/banner/", blank=True,
        validators=[validate_secure_image],
    )
    banner_text = models.CharField(_("texto do banner"), max_length=180, blank=True)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("perfil da loja")
        verbose_name_plural = _("perfil da loja")

    def __str__(self) -> str:
        return self.store_name or "Perfil da loja"

    @classmethod
    def get_solo(cls):
        """Retorna o único registro, criando-o vazio na primeira chamada."""

        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class FaqItem(TimeStampedModel):
    """Pergunta frequente exibida na homepage, ordenável e ativável."""

    question = models.CharField(_("pergunta"), max_length=200)
    answer = models.TextField(_("resposta"))
    position = models.PositiveIntegerField(_("ordem"), default=0)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("pergunta frequente")
        verbose_name_plural = _("perguntas frequentes")
        ordering = ["position", "question"]

    def __str__(self) -> str:
        return self.question


class LegalPage(TimeStampedModel):
    """Páginas institucionais editáveis (política de privacidade e termos)."""

    title = models.CharField(_("título"), max_length=140)
    slug = models.SlugField(_("slug"), max_length=150, unique=True)
    content = models.TextField(_("conteúdo"))
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("página institucional")
        verbose_name_plural = _("páginas institucionais")

    def __str__(self) -> str:
        return self.title
