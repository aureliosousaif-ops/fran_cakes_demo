"""Validação segura de imagens enviadas por usuários e administradores."""

from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif")
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF"}


def validate_secure_image(value) -> None:
    """Valida extensão, tamanho e conteúdo real do arquivo (Pillow)."""
    name = (getattr(value, "name", "") or "").lower()
    if not name.endswith(ALLOWED_EXTENSIONS):
        raise ValidationError("Use uma imagem JPG, PNG, WebP ou GIF.")

    max_bytes = getattr(settings, "MAX_UPLOAD_MB", 8) * 1024 * 1024
    if getattr(value, "size", 0) > max_bytes:
        raise ValidationError(f"A imagem deve ter no máximo {getattr(settings, 'MAX_UPLOAD_MB', 8)} MB.")

    try:
        position = value.tell()
        with Image.open(value) as image:
            image.verify()
            if image.format not in ALLOWED_FORMATS:
                raise ValidationError("Formato de imagem não suportado.")
        value.seek(position)
    except ValidationError:
        raise
    except Exception:
        raise ValidationError("O arquivo não é uma imagem válida.")
