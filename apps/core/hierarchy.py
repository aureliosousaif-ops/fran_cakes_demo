"""Hierarquia de cargos e regras de concessão de permissões.

Este módulo é a **fonte única da verdade** para a hierarquia de quatro níveis:

    DESENVOLVEDOR > PROPRIETÁRIO > GERENTE > CLIENTE

As regras são aplicadas no backend: esconder um botão no template é apenas
conveniência visual, nunca uma medida de segurança. Toda alteração de cargo deve
passar por :func:`assert_can_change_role` e por :func:`apply_role`.

O sistema de grupos/permissões granulares do Django continua existindo
(``apps.core.roles``); o cargo define *quem pode delegar o quê* e os grupos
definem *o que cada área do painel permite fazer*. As duas camadas são
complementares e não substitutas.
"""

from functools import wraps

from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import transaction

# Cargos hierárquicos. Valores curtos e estáveis: são gravados no banco.
ROLE_DEVELOPER = "DESENVOLVEDOR"
ROLE_OWNER = "PROPRIETARIO"
ROLE_MANAGER = "GERENTE"
ROLE_CLIENT = "CLIENTE"

ROLE_CHOICES = [
    (ROLE_DEVELOPER, "Desenvolvedor"),
    (ROLE_OWNER, "Proprietário"),
    (ROLE_MANAGER, "Gerente"),
    (ROLE_CLIENT, "Cliente"),
]

ROLE_LABELS = dict(ROLE_CHOICES)

# Ordem decrescente de poder. Usado apenas para mensagens e relatórios; as
# decisões de autorização são explícitas em ``can_grant``/``can_change_role``.
ROLE_RANK = {
    ROLE_CLIENT: 0,
    ROLE_MANAGER: 1,
    ROLE_OWNER: 2,
    ROLE_DEVELOPER: 3,
}

# Cargos que podem entrar no painel administrativo.
STAFF_ROLES = frozenset({ROLE_DEVELOPER, ROLE_OWNER, ROLE_MANAGER})

# Cada cargo administrativo é associado a um grupo Django com permissões de
# modelo. DESENVOLVEDOR e CLIENTE não precisam de grupo: o primeiro é
# superusuário (bypassa permissões) e o segundo não acessa o painel.
GROUP_FOR_ROLE = {
    ROLE_OWNER: "Proprietário",
    ROLE_MANAGER: "Gerente",
}


class RoleChangeNotAllowed(PermissionDenied):
    """Erro de autorização específico para tentativa de alterar cargo."""


def role_required(*allowed_roles: str):
    """Decorador que exige um dos cargos informados (além de autenticação).

    Use em conjunto com ``painel_required``; ele complementa — não substitui —
    a checagem de ``is_staff`` e as permissões de modelo.
    """

    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            user = request.user
            if not getattr(user, "is_authenticated", False) or getattr(user, "role", None) not in allowed_roles:
                raise PermissionDenied("Você não tem permissão para esta área.")
            return view(request, *args, **kwargs)

        return wrapped

    return decorator


def is_staff_role(role: str) -> bool:
    """Indica se o cargo possui acesso ao painel administrativo."""

    return role in STAFF_ROLES


def can_grant(actor_role: str, target_role: str) -> bool:
    """Verifica se um cargo pode conceder ``target_role`` a outra conta.

    Regras de negócio (SPOF de autorização):

    * somente DESENVOLVEDOR concede PROPRIETÁRIO e DESENVOLVEDOR;
    * PROPRIETÁRIO concede apenas GERENTE e CLIENTE;
    * GERENTE e CLIENTE não concedem nenhum cargo.

    :param actor_role: cargo de quem realiza a ação.
    :param target_role: cargo que se deseja atribuir.
    :return: ``True`` quando a concessão é permitida.
    """

    if actor_role == ROLE_DEVELOPER:
        return True
    if actor_role == ROLE_OWNER:
        return target_role in {ROLE_MANAGER, ROLE_CLIENT}
    return False


def can_change_role(actor, target, new_role: str) -> tuple[bool, str]:
    """Avalia uma troca de cargo considerando quem altera e quem é alterado.

    :param actor: usuário autenticado que solicita a alteração.
    :param target: usuário cujo cargo será alterado.
    :param new_role: cargo desejado (valor bruto, ainda não confiável).
    :return: tupla ``(permitido, motivo)``; ``motivo`` é seguro para exibição.
    """

    actor_role = getattr(actor, "role", ROLE_CLIENT)
    old_role = getattr(target, "role", ROLE_CLIENT)

    if new_role not in ROLE_LABELS:
        return False, "Cargo inválido."
    if not getattr(actor, "is_authenticated", False) or not is_staff_role(actor_role):
        return False, "Somente a equipe da doceria pode alterar cargos."
    if actor.pk == target.pk:
        return False, "Você não pode alterar o próprio cargo."
    if new_role == old_role:
        return False, "O usuário já possui este cargo."

    # Contas de desenvolvedor só podem ser tocadas por outro desenvolvedor.
    # Isso impede que o proprietário rebaixe o suporte técnico da plataforma.
    if old_role == ROLE_DEVELOPER and actor_role != ROLE_DEVELOPER:
        return False, "Somente um desenvolvedor pode alterar uma conta de desenvolvedor."
    if new_role == ROLE_DEVELOPER and actor_role != ROLE_DEVELOPER:
        return False, "Somente um desenvolvedor pode criar outro desenvolvedor."

    # Conceder ou retirar PROPRIETÁRIO é privativa do desenvolvedor.
    if ROLE_OWNER in {old_role, new_role} and actor_role != ROLE_DEVELOPER:
        return False, "Somente um desenvolvedor pode conceder ou retirar o cargo de proprietário."

    if not can_grant(actor_role, new_role):
        return False, "Você não tem permissão para conceder este cargo."

    return True, ""


def allowed_target_roles(actor, target=None) -> list[str]:
    """Cargos que ``actor`` pode atribuir, opcionalmente filtrados por alvo.

    Usado para montar o ``<select>`` no servidor: o frontend recebe apenas
    opções já autorizadas, mas a validação final acontece novamente no POST.
    """

    result = []
    for role, _label in ROLE_CHOICES:
        if not can_grant(getattr(actor, "role", ROLE_CLIENT), role):
            continue
        if target is not None:
            allowed, _ = can_change_role(actor, target, role)
            if not allowed:
                continue
        result.append(role)
    return result


def can_toggle_active(actor, target) -> tuple[bool, str]:
    """Verifica se ``actor`` pode bloquear/desbloquear ``target``."""

    actor_role = getattr(actor, "role", ROLE_CLIENT)
    if not is_staff_role(actor_role) or actor_role == ROLE_MANAGER:
        return False, "Somente proprietários e desenvolvedores podem administrar contas."
    if actor.pk == target.pk:
        return False, "Você não pode bloquear a própria conta."
    if target.role == ROLE_DEVELOPER and actor_role != ROLE_DEVELOPER:
        return False, "Somente um desenvolvedor pode bloquear uma conta de desenvolvedor."
    if target.role == ROLE_OWNER and actor_role != ROLE_DEVELOPER:
        return False, "Somente um desenvolvedor pode bloquear uma conta de proprietário."
    if actor_role == ROLE_OWNER and target.role not in {ROLE_MANAGER, ROLE_CLIENT}:
        return False, "Você só pode bloquear gerentes e clientes."
    return True, ""


def assert_can_change_role(actor, target, new_role: str) -> None:
    """Versão estrita de :func:`can_change_role` para uso em views/APIs."""

    allowed, reason = can_change_role(actor, target, new_role)
    if not allowed:
        raise RoleChangeNotAllowed(reason)


@transaction.atomic
def apply_role(user, role: str, *, sync_groups: bool = True):
    """Aplica um cargo ao usuário, ajustando privilégios e grupos.

    A função **não verifica autorização**: quem a chama deve ter chamado
    :func:`assert_can_change_role` antes. Mantém ``is_staff`` e
    ``is_superuser`` coerentes com o cargo, evitando que um ex-superusuário
    continue burlado o RBAC por meio de ``user.has_perm()``.

    :param user: instância de ``core.User``.
    :param role: um dos valores de :data:`ROLE_CHOICES`.
    :param sync_groups: sincroniza o grupo Django correspondente (padrão: sim).
    :return: o próprio usuário, com os campos atualizados em memória.
    """

    if role not in ROLE_LABELS:
        raise ValueError(f"Cargo desconhecido: {role!r}")

    user.role = role
    user.is_staff = is_staff_role(role)
    user.is_superuser = role == ROLE_DEVELOPER
    user.save(update_fields=["role", "is_staff", "is_superuser"])

    if not sync_groups:
        return user

    group_name = GROUP_FOR_ROLE.get(role)
    if group_name:
        # ``get_or_create`` torna a operação segura mesmo antes de
        # ``manage.py setup_roles`` ter sido executado.
        group, _ = Group.objects.get_or_create(name=group_name)
        user.groups.set([group])
    else:
        user.groups.clear()
    return user
