"""Mapeia contas existentes para os quatro cargos sem alterar privilégios.

Regra adotada para não promover ninguém automaticamente:

* superusuários atuais já tinham acesso técnico máximo → DESENVOLVEDOR;
* demais usuários da equipe com grupo "Proprietário" → PROPRIETÁRIO;
* demais usuários da equipe → GERENTE;
* visitantes/compradores → CLIENTE.

Nenhuma ``is_staff``/``is_superuser`` é modificada: a migração apenas preenche
o novo campo. Ela é, portanto, reversível junto com ``0003_user_role``.
"""

from django.db import migrations

ROLE_DEVELOPER = "DESENVOLVEDOR"
ROLE_OWNER = "PROPRIETARIO"
ROLE_MANAGER = "GERENTE"
ROLE_CLIENT = "CLIENTE"


def forwards(apps, schema_editor):
    User = apps.get_model("core", "User")
    for user in list(User.objects.all()):
        if user.is_superuser:
            role = ROLE_DEVELOPER
        elif user.is_staff:
            names = set(user.groups.values_list("name", flat=True))
            role = ROLE_OWNER if "Proprietário" in names else ROLE_MANAGER
        else:
            role = ROLE_CLIENT
        if user.role != role:
            user.role = role
            user.save(update_fields=["role"])


def backwards(apps, schema_editor):
    """Não há dados a restaurar: o campo é removido pela migração anterior."""

    return None


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_user_role"),
    ]

    operations = [
        migrations.RunPython(forwards, backwards, elidable=False),
    ]
