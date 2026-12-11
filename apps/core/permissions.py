"""Permissões DRF alinhadas ao RBAC por modelo e à hierarquia de cargos."""

from rest_framework.permissions import BasePermission

from .hierarchy import ROLE_CLIENT, ROLE_DEVELOPER, ROLE_OWNER, is_staff_role


class HasModelPermission(BasePermission):
    """Exige `app.codename`; define `codename` na view.

    Diferente de `IsAdminUser`, respeita grupos/permissões granulares e
    impede que qualquer `is_staff` leia dados administrativos restritos.
    """

    codename = ""

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        codename = getattr(view, "codename", self.codename)
        if not codename:
            return False
        # Grupos legados não podem conceder acesso à API a quem não pertence à
        # equipe pela hierarquia de cargos. Sem esta checagem, um CLIENTE
        # adicionado ao grupo "Proprietário" pela tela técnica de papéis
        # conseguiria consultar auditoria, pedidos e financeiro via token.
        if not is_staff_role(getattr(user, "role", ROLE_CLIENT)):
            return False
        return user.has_perm(codename)


class HasRole(BasePermission):
    """Exige um dos cargos hierárquicos definidos em ``view.allowed_roles``.

    Diferente de ``IsAdminUser``, não considera ``is_staff`` suficiente: um
    gerente autenticado não pode, por exemplo, consultar a lista de usuários.
    """

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view):
        user = getattr(request, "user", None)
        if not user or not user.is_authenticated:
            return False
        roles = getattr(view, "allowed_roles", self.allowed_roles)
        return bool(roles) and user.role in roles


class IsDeveloperOrOwner(HasRole):
    """Atalho para endpoints de administração comercial de usuários."""

    allowed_roles = (ROLE_DEVELOPER, ROLE_OWNER)


class IsDeveloper(HasRole):
    """Atalho para endpoints técnicos e de diagnóstico."""

    allowed_roles = (ROLE_DEVELOPER,)
