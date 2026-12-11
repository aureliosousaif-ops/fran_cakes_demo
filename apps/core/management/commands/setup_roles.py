"""Cria os papéis do painel com suas permissões (idempotente).

Uso: python manage.py setup_roles
Opcional: --user email@exemplo.com --role "Atendente"
"""

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import User
from apps.core.roles import ROLE_DEFINITIONS, ensure_roles


class Command(BaseCommand):
    help = "Configura grupos e permissões do painel administrativo."

    def add_arguments(self, parser):
        parser.add_argument("--user", default="", help="E-mail de um usuário para associar ao papel")
        parser.add_argument("--role", default="", help="Nome do papel")

    def handle(self, *args, **options):
        created = ensure_roles()
        self.stdout.write(self.style.SUCCESS(f"Papéis configurados ({created} novos grupos)."))
        if options["user"] or options["role"]:
            if not options["user"] or not options["role"]:
                raise CommandError("Informe --user e --role juntos.")
            if options["role"] not in ROLE_DEFINITIONS:
                raise CommandError(f"Papel inválido. Use: {', '.join(ROLE_DEFINITIONS)}")
            user = User.objects.filter(email=options["user"]).first()
            if not user:
                raise CommandError("Usuário não encontrado.")
            user.groups.clear()
            from django.contrib.auth.models import Group

            user.groups.add(Group.objects.get(name=options["role"]))
            self.stdout.write(self.style.SUCCESS(f"{user.email} → {options['role']}"))
