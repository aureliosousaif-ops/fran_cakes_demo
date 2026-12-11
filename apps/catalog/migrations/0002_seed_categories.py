"""Categorias listadas no briefing da marca.

Nenhum produto ou preço é criado. A categoria "Salgados" fica inativa até que
a cliente cadastre produtos salgados reais.
"""

from django.db import migrations

CATEGORIES = [
    ("bolos-de-aniversario", "Bolos de aniversário", True, 1),
    ("bolos-tradicionais", "Bolos tradicionais", True, 2),
    ("bolos-personalizados", "Bolos personalizados", True, 3),
    ("bolos-de-chocolate", "Bolos de chocolate", True, 4),
    ("bolos-especiais", "Bolos especiais", True, 5),
    ("doces-e-sobremesas", "Doces e sobremesas", True, 6),
    ("salgados", "Salgados", False, 7),
]


def seed(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    for slug, name, active, position in CATEGORIES:
        Category.objects.get_or_create(
            slug=slug,
            defaults={
                "name": name,
                "is_active": active,
                "show_in_home": active,
                "position": position,
            },
        )


def unseed(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    Category.objects.filter(slug__in=[item[0] for item in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_initial")]

    operations = [migrations.RunPython(seed, unseed)]
