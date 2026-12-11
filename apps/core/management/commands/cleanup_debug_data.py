"""Remove apenas os dados de debug classificados e autorizados.

Por padrão é DRY-RUN: nada é excluído sem ``--confirm``. Antes de excluir,
grava um fixture JSON com os objetos removidos, que pode ser recarregado com
``python manage.py loaddata <arquivo>``. A reversão completa é restaurar o
backup imediatamente anterior ao comando.
"""

import json
from datetime import datetime
from itertools import chain
from pathlib import Path

from django.conf import settings
from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from apps.catalog.models import Product
from apps.core.models import User
from apps.customers.models import Customer
from apps.inventory.models import Ingredient, RecipeIngredient, StockMovement, StockReservation
from apps.orders.models import Order
from apps.payments.models import PaymentTransaction

# Autorizados explicitamente após classificação (ver docs/RELATORIO_CORRECOES_P0.md).
DEBUG_USER_EMAILS = [
    "browser1795385695664@example.com",
    "verificador@example.com",
    "groq-live@example.com",
    "groq-order@example.com",
    "debug@example.com",
]
# Nunca excluir estas contas, mesmo que apareçam em alguma lista.
PROTECTED_EMAILS = [
    "aureliosousaif@gmail.com",
    "aureliosouusaif@gmail.com",
    "aureliorodriguesdesousa11@gmail.com",
]


class Command(BaseCommand):
    help = "Limpeza segura e reversível de registros de debug (dry-run por padrão)."

    def add_arguments(self, parser):
        parser.add_argument("--confirm", action="store_true", help="Executa a exclusão")
        parser.add_argument("--backup-dir", default="", help="Diretório do fixture de reversão")

    def handle(self, *args, **options):
        targets = self._collect()
        total = sum(len(qs) for qs in targets.values())
        self.stdout.write("Registros classificados como teste confirmado:")
        for label, qs in targets.items():
            for obj in qs:
                self.stdout.write(f"  {label}: {obj.pk} — {obj}")
        self.stdout.write(f"Total: {total}")

        if not options["confirm"]:
            self.stdout.write(self.style.WARNING("DRY-RUN: nenhum registro foi excluído."))
            return

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_dir = Path(options["backup_dir"] or Path(settings.BASE_DIR) / "backups")
        backup_dir.mkdir(parents=True, exist_ok=True)
        fixture = backup_dir / f"cleanup_debug_{stamp}.json"
        objects = list(chain.from_iterable(targets.values()))
        fixture.write_text(serializers.serialize("json", objects, indent=2), encoding="utf-8")
        self.stdout.write(f"Fixture de reversão: {fixture}")

        with transaction.atomic():
            for qs in targets.values():
                qs.delete()

        log = Path(settings.BASE_DIR) / "logs" / "cleanup_debug_data.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a", encoding="utf-8") as handle:
            handle.write(
                f"{datetime.now().isoformat(timespec='seconds')} OK removidos={total} "
                f"fixture={fixture.name}\n"
            )
        self.stdout.write(self.style.SUCCESS(f"{total} registro(s) removido(s) com sucesso."))
        self.stdout.write(
            f"Reversão: python manage.py loaddata {fixture} "
            "(ou restaure o backup imediatamente anterior)."
        )

    def _collect(self) -> dict:
        users = User.objects.filter(email__in=DEBUG_USER_EMAILS)
        if users.filter(email__in=PROTECTED_EMAILS).exists():
            raise CommandError("Lista de exclusão contém e-mail protegido.")
        for user in users:
            if Order.objects.filter(Q(customer__user=user) | Q(email__iexact=user.email)).exists():
                raise CommandError(f"Usuário {user.email} possui pedidos; abortando.")
            if PaymentTransaction.objects.filter(order__email__iexact=user.email).exists():
                raise CommandError(f"Usuário {user.email} possui pagamentos; abortando.")

        customers = Customer.objects.filter(email__in=DEBUG_USER_EMAILS)
        products = Product.objects.filter(name="Produto debug")
        ingredients = Ingredient.objects.filter(name="Farinha debug")

        if RecipeIngredient.objects.filter(ingredient__in=ingredients).exists():
            raise CommandError("Insumo debug é usado por receita; abortando.")
        if StockMovement.objects.filter(ingredient__in=ingredients).exists():
            raise CommandError("Insumo debug possui movimentação de estoque; abortando.")
        if StockReservation.objects.filter(ingredient__in=ingredients).exists():
            raise CommandError("Insumo debug possui reserva de estoque; abortando.")

        return {
            "User": users,
            "Customer": customers,
            "Product": products,
            "Ingredient": ingredients,
        }
