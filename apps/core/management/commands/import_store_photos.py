"""Importa as fotografias curadas em imagens_loja para a mídia e o banco.

Uso: python manage.py import_store_photos

O comando é idempotente: não duplica galeria nem sobrescreve imagens já
cadastradas. As fotos reais não são usadas na introdução cinematográfica.
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image

from apps.catalog.models import Category, Product
from apps.marketing.models import GalleryCategory, GalleryImage
from apps.website.models import HomeContent

TITLES = {
    "bolo-frutas-vermelhas": ("Bolo de camadas com frutas vermelhas", "bolos"),
    "bolo-red-velvet-morangos": ("Bolo red velvet com morangos", "bolos"),
    "bolo-chocolate-coco": ("Bolo de chocolate com coco", "bolos"),
    "bolo-nude-morangos": ("Bolo nude com morangos", "bolos"),
    "bolo-chocolate-morangos": ("Bolo de chocolate com morangos", "bolos"),
    "bolo-branco-frutas-vermelhas": ("Bolo branco com frutas vermelhas", "bolos"),
    "bolo-cenoura-cobertura": ("Bolo de cenoura com cobertura", "bolos"),
    "bolo-chocolate-fatiado": ("Bolo de chocolate fatiado", "bolos"),
    "bolo-pascoa-coco": ("Fatia de bolo de chocolate com coco", "bolos"),
    "cupcakes-decorados": ("Cupcakes decorados", "doces-e-sobremesas"),
    "morango-chocolate": ("Morango coberto de chocolate", "doces-e-sobremesas"),
    "brigadeiros-sortidos": ("Brigadeiros sortidos", "doces-e-sobremesas"),
    "brigadeiros-amarelos": ("Brigadeiros", "doces-e-sobremesas"),
    "mini-cheesecakes": ("Mini cheesecakes", "doces-e-sobremesas"),
    "sobremesa-creme-biscoito": ("Sobremesa de creme e biscoito", "doces-e-sobremesas"),
    "sobremesas-em-copo": ("Sobremesas em copo", "doces-e-sobremesas"),
    "brownie-morango": ("Brownie com morango", "doces-e-sobremesas"),
    "donuts-decorados": ("Donuts decorados", "doces-e-sobremesas"),
    "mini-quiches": ("Mini quiches", "salgados"),
    "sanduiche-miudo": ("Sanduíche miúdo", "salgados"),
    "salgados-assortidos": ("Salgados sortidos", "salgados"),
    "crocantes-recheados": ("Salgados crocantes recheados", "salgados"),
    "pao-de-queijo": ("Salgados assados", "salgados"),
    "fachada-fran-menezes": ("Fachada da Fran Menezes Doceria", "a-doceria"),
    "fachada-vitrine": ("Vitrine da doceria", "a-doceria"),
    "loja-interior-parede-coracoes": ("Interior da doceria", "a-doceria"),
    "loja-interior-vitrine": ("Interior da loja", "a-doceria"),
    "loja-vitrine-doces": ("Vitrine de doces", "a-doceria"),
}

CATEGORY_NAMES = {
    "bolos": "Bolos",
    "doces-e-sobremesas": "Doces e sobremesas",
    "salgados": "Salgados",
    "a-doceria": "A doceria",
}

CATEGORY_IMAGES = {
    "bolos-de-aniversario": "bolos/bolo-branco-frutas-vermelhas.jpg",
    "bolos-tradicionais": "bolos/bolo-cenoura-cobertura.jpg",
    "bolos-personalizados": "bolos/bolo-nude-morangos.jpg",
    "bolos-de-chocolate": "bolos/bolo-chocolate-morangos.jpg",
    "bolos-especiais": "bolos/bolo-red-velvet-morangos.jpg",
    "doces-e-sobremesas": "doces/cupcakes-decorados.jpg",
    "salgados": "salgados/salgados-assortidos.jpg",
}


class Command(BaseCommand):
    help = "Importa fotografias reais de imagens_loja para galeria, categorias e home."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Atualiza registros existentes.")

    def handle(self, *args, **options):
        source = Path(settings.BASE_DIR) / "imagens_loja"
        media = Path(settings.MEDIA_ROOT)
        created = updated = 0

        for slug, name in CATEGORY_NAMES.items():
            obj, was_created = GalleryCategory.objects.get_or_create(
                slug=slug, defaults={"name": name, "position": list(CATEGORY_NAMES).index(slug)}
            )
            created += int(was_created)

        for position, (stem, (title, category_slug)) in enumerate(TITLES.items()):
            originals = list(source.glob(f"*/{stem}.jpg"))
            if not originals:
                self.stderr.write(f"Foto não encontrada: {stem}.jpg")
                continue
            dst = media / "galeria" / f"{stem}.webp"
            self._to_webp(originals[0], dst, 1200, 80)

            defaults = {
                "title": title,
                "alt": title,
                "category_id": GalleryCategory.objects.get(slug=category_slug).pk,
                "position": position,
            }
            obj, was_created = GalleryImage.objects.get_or_create(
                image=f"galeria/{dst.name}", defaults=defaults
            )
            if not was_created and options["force"]:
                for key, value in defaults.items():
                    setattr(obj, key, value)
                obj.save(update_fields=list(defaults))
                updated += 1
            else:
                created += int(was_created)

        for slug, relative in CATEGORY_IMAGES.items():
            src = source / relative
            category = Category.objects.filter(slug=slug).first()
            if not category or not src.exists():
                continue
            dst = media / "categorias" / f"{slug}.webp"
            self._to_webp(src, dst, 900, 80)
            if not category.image:
                category.image = f"categorias/{dst.name}"
                category.save(update_fields=["image"])

        # Fotos reais disponíveis para associação aos produtos cadastrados.
        for folder in ("bolos", "doces", "salgados"):
            for src in sorted((source / folder).glob("*.jpg")):
                dst = media / "produtos" / f"{src.stem}.webp"
                self._to_webp(src, dst, 1200, 82)

        # Associa automaticamente quando já existe produto com nome compatível.
        for product in Product.objects.filter(image=""):
            name = product.name.lower()
            candidates = [
                media / "produtos" / f"{src.stem}.webp"
                for src in sorted((source / "bolos").glob("*.jpg"))
            ]
            match = next(
                (path for path in candidates if path.exists()
                 and any(token in path.stem for token in name.split() if len(token) > 3)),
                None,
            )
            if match:
                product.image = f"produtos/{match.name}"
                product.save(update_fields=["image"])

        home = HomeContent.objects.filter(slug="inicio").first()
        if not home:
            home = HomeContent(title="Início", slug="inicio")
        changes = []
        if not home.hero_image:
            src = source / "bolos" / "bolo-frutas-vermelhas.jpg"
            dst = media / "website" / "hero" / "destaque-bolo.webp"
            self._to_webp(src, dst, 1600, 82)
            home.hero_image = "website/hero/destaque-bolo.webp"
            changes.append("hero_image")
        if not home.story_image:
            src = source / "loja" / "loja-interior-parede-coracoes.jpg"
            dst = media / "website" / "sobre" / "doceria-parede-coracoes.webp"
            self._to_webp(src, dst, 1200, 82)
            home.story_image = "website/sobre/doceria-parede-coracoes.webp"
            changes.append("story_image")
        if not home.subtitle:
            home.subtitle = (
                "Na Fran Menezes Doceria, cada encomenda é preparada com atenção aos detalhes. "
                "Conheça nosso cardápio e escolha o doce que vai fazer parte do seu momento."
            )
            changes.append("subtitle")
        if not home.is_active:
            home.is_active = True
            changes.append("is_active")
        if changes:
            if home.pk:
                home.save(update_fields=changes)
            else:
                home.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Importação concluída: {created} criados, {updated} atualizados. "
                f"Galeria: {GalleryImage.objects.count()} fotos."
            )
        )

    @staticmethod
    def _to_webp(src: Path, dst: Path, max_side: int, quality: int):
        if dst.exists():
            return
        dst.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(src) as image:
            image = image.convert("RGB")
            image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            image.save(dst, "WEBP", quality=quality, method=6)
