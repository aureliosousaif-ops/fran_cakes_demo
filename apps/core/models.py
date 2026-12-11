"""Modelos abstratos e usuário base do sistema."""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .hierarchy import ROLE_CHOICES, ROLE_CLIENT, ROLE_DEVELOPER, ROLE_MANAGER, is_staff_role


class UserManager(BaseUserManager):
    """Gerenciador de usuários autenticados por e-mail."""

    use_in_migrations = True

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        """Cria usuário comum; contas de equipe recebem GERENTE por padrão.

        O cargo nunca é inferido de campos enviados por formulário público.
        Apenas código servidor confiável (manager, migration, painel) define
        ``role`` — isso bloqueia escalada de privilégio no cadastro.
        """
        if not email:
            raise ValueError(_("O e-mail é obrigatório."))
        if "role" not in extra_fields and extra_fields.get("is_staff"):
            extra_fields["role"] = ROLE_MANAGER
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        """Cria o usuário técnico máximo (DESENVOLVEDOR).

        ``role`` é forçado para garantir que ``is_superuser=True`` nunca
        fique associado a um cargo inferior, o que furaria a hierarquia.
        """
        extra_fields["role"] = ROLE_DEVELOPER
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError(_("Superusuário precisa ter is_staff=True."))
        if extra_fields.get("is_superuser") is not True:
            raise ValueError(_("Superusuário precisa ter is_superuser=True."))
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Usuário do painel administrativo e do portal do cliente."""

    email = models.EmailField(_("e-mail"), unique=True)
    name = models.CharField(_("nome"), max_length=150)
    phone = models.CharField(_("telefone"), max_length=20, blank=True)
    is_active = models.BooleanField(_("ativo"), default=True)
    is_staff = models.BooleanField(_("equipe"), default=False)
    #: Cargo hierárquico — ver ``apps.core.hierarchy``. Padrão sempre CLIENTE:
    #: conta alguma criada fora do painel começa sem privilégios.
    role = models.CharField(
        _("cargo"), max_length=20, choices=ROLE_CHOICES, default=ROLE_CLIENT, db_index=True
    )
    date_joined = models.DateTimeField(_("data de cadastro"), default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    class Meta:
        verbose_name = _("usuário")
        verbose_name_plural = _("usuários")
        ordering = ["-date_joined"]

    def __str__(self) -> str:
        return self.email

    def get_full_name(self) -> str:
        return self.name

    def get_short_name(self) -> str:
        return self.name.split()[0] if self.name else self.email

    @property
    def is_developer(self) -> bool:
        """Atalho para verificações técnicas sem depender de ``is_superuser``."""

        return self.role == ROLE_DEVELOPER

    @property
    def can_access_panel(self) -> bool:
        """Indica se a conta pode entrar no painel administrativo.

        Exige as duas condições: o cargo precisa ser administrativo e a flag
        ``is_staff`` precisa estar ativa. Isso impede que uma conta antiga com
        ``is_staff=True`` mas sem cargo administrativo acesse o painel.
        """

        return self.is_staff and is_staff_role(self.role)


class TimeStampedModel(models.Model):
    """Modelo abstrato com registro de criação e atualização."""

    created_at = models.DateTimeField(_("criado em"), auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(_("atualizado em"), auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]


class AppSetting(TimeStampedModel):
    """Configurações simplificadas em banco (ex.: parâmetros do agente de IA)."""

    key = models.CharField(_("chave"), max_length=100, unique=True)
    value = models.TextField(_("valor"), blank=True)
    description = models.CharField(_("descrição"), max_length=240, blank=True)
    is_active = models.BooleanField(_("ativo"), default=True)

    class Meta:
        verbose_name = _("configuração")
        verbose_name_plural = _("configurações")
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key

    @classmethod
    def get(cls, key: str, default: str = "") -> str:
        setting = cls.objects.filter(key=key, is_active=True).first()
        return setting.value if setting else default


class AuditLog(models.Model):
    """Registro imutável de operações administrativas e autenticação."""

    ACTION_CREATE = "create"
    ACTION_UPDATE = "update"
    ACTION_DELETE = "delete"
    ACTION_LOGIN = "login"
    ACTION_LOGOUT = "logout"
    ACTION_OTHER = "other"

    ACTION_CHOICES = [
        (ACTION_CREATE, _("Criação")),
        (ACTION_UPDATE, _("Atualização")),
        (ACTION_DELETE, _("Exclusão")),
        (ACTION_LOGIN, _("Login")),
        (ACTION_LOGOUT, _("Logout")),
        (ACTION_OTHER, _("Outro")),
    ]

    user = models.ForeignKey(
        "core.User", on_delete=models.SET_NULL, null=True, blank=True,
        verbose_name=_("usuário"),
    )
    action = models.CharField(_("ação"), max_length=10, choices=ACTION_CHOICES)
    model_label = models.CharField(_("modelo"), max_length=120, blank=True)
    object_id = models.CharField(_("id do objeto"), max_length=64, blank=True)
    object_repr = models.CharField(_("objeto"), max_length=240, blank=True)
    changes = models.JSONField(_("alterações"), default=dict, blank=True)
    ip_address = models.CharField(_("IP"), max_length=45, blank=True)
    user_agent = models.CharField(_("agente do usuário"), max_length=300, blank=True)
    created_at = models.DateTimeField(_("criado em"), auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = _("log de auditoria")
        verbose_name_plural = _("logs de auditoria")
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["action", "created_at"], name="idx_audit_action_date")]

    def __str__(self) -> str:
        return f"{self.get_action_display()} — {self.object_repr}"


class SoftDeleteModel(models.Model):
    """Abstrato: exclusão lógica para preservar histórico financeiro."""

    deleted_at = models.DateTimeField(_("excluído em"), null=True, blank=True)

    class Meta:
        abstract = True

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def soft_delete(self, save: bool = True):
        self.deleted_at = timezone.now()
        if save:
            self.save(update_fields=["deleted_at"])
