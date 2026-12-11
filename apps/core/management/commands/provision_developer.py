"""Provisiona a conta DESENVOLVEDOR fora do cadastro público.

Procedimento seguro (executado no servidor, por operador autorizado):

    FRAN_ALLOW_DEVELOPER_PROVISIONING=1 \
        python manage.py provision_developer --email Tecnico@exemplo.com --confirm

A senha **nunca** é criada nem alterada: a conta precisa existir e seu titular
deve redefinir a senha pelo fluxo público. A variável de ambiente e a flag
``--confirm`` são dupla verificação contra execução acidental. Nenhum segredo
ou e-mail fixo é gravado no código.
"""

import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.audit import log_action
from apps.core.hierarchy import ROLE_DEVELOPER, apply_role


class Command(BaseCommand):
    help = "Promove uma conta existente a DESENVOLVEDOR (procedimento fora do cadastro público)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True, help="E-mail da conta existente")
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Confirmação explícita do operador",
        )

    def handle(self, *args, **options):
        if os.getenv("FRAN_ALLOW_DEVELOPER_PROVISIONING") != "1":
            raise CommandError(
                "Provisionamento desabilitado. Defina FRAN_ALLOW_DEVELOPER_PROVISIONING=1 "
                "no ambiente do servidor para autorizar esta operação."
            )
        if not options["confirm"]:
            raise CommandError("Use --confirm para confirmar o provisionamento.")

        email = options["email"].strip().lower()
        User = get_user_model()
        user = User.objects.filter(email=email).first()
        if not user:
            raise CommandError(
                "Conta não encontrada. Crie a conta normalmente e defina a senha "
                "pelo fluxo de recuperação antes de promovê-la."
            )

        if user.role == ROLE_DEVELOPER and user.is_superuser:
            self.stdout.write(self.style.WARNING(f"{user.email} já é desenvolvedor."))
            return

        previous_label = user.get_role_display()
        apply_role(user, ROLE_DEVELOPER)
        log_action(None, "other", user, changes={
            "cargo_anterior": previous_label,
            "cargo_novo": "Desenvolvedor",
            "data_hora": timezone.now().isoformat(),
            "origem": "management-command",
        })
        self.stdout.write(self.style.SUCCESS(f"{user.email} promovido a DESENVOLVEDOR."))
