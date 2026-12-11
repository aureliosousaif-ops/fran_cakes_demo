"""Backup do banco e da mídia com checksum, manifesto, log e retenção."""

import gzip
import os
import shutil
import subprocess
from datetime import datetime
from io import StringIO
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.backup_utils import (
    create_media_archive,
    prune,
    write_log,
    write_manifest,
)


class Command(BaseCommand):
    help = "Gera backup comprimido do banco e de media/, com manifesto e retenção."

    def add_arguments(self, parser):
        parser.add_argument("--output-dir", default="", help="Diretório de destino")
        parser.add_argument("--keep", type=int, default=14, help="Dias de retenção")
        parser.add_argument("--skip-media", action="store_true", help="Não incluir media/")

    def handle(self, *args, **options):
        config = settings.DATABASES["default"]
        engine = config["ENGINE"]
        output_dir = Path(
            options["output_dir"]
            or os.getenv("BACKUP_DIR", str(Path(settings.BASE_DIR) / "backups"))
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        db_file = None

        try:
            if "sqlite" in engine:
                db_file = output_dir / f"fran-{stamp}.sqlite3.gz"
                source = Path(config["NAME"])
                if source.exists():
                    # sqlite3 backup() produz snapshot consistente mesmo com WAL.
                    import sqlite3

                    source_conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
                    temp_conn = sqlite3.connect(":memory:")
                    source_conn.backup(temp_conn)
                    payload = temp_conn.serialize()
                    temp_conn.close()
                    source_conn.close()
                    with gzip.open(db_file, "wb") as compressed:
                        compressed.write(payload)
                else:
                    # Banco em memória (testes): backup lógico via dumpdata.
                    from django.core.management import call_command

                    data = StringIO()
                    call_command("dumpdata", format="json", indent=2, stdout=data)
                    with gzip.open(db_file, "wb") as compressed:
                        compressed.write(data.getvalue().encode("utf-8"))
            elif "postgresql" in engine:
                db_file = output_dir / f"fran-{stamp}.sql.gz"
                url = os.getenv("DATABASE_URL", "")
                if not url:
                    raise CommandError("DATABASE_URL é necessária para backup PostgreSQL.")
                parsed = urlparse(url)
                env = dict(os.environ)
                if parsed.password:
                    env["PGPASSWORD"] = parsed.password
                command = [
                    "pg_dump", "-h", parsed.hostname or "127.0.0.1",
                    "-p", str(parsed.port or 5432), "-U", parsed.username or "",
                    "-d", parsed.path.lstrip("/"), "-Fp", "--no-owner", "--no-privileges",
                ]
                result = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode != 0:
                    raise CommandError(result.stderr.decode("utf-8", "replace"))
                with gzip.open(db_file, "wb") as compressed:
                    compressed.write(result.stdout)
            else:
                raise CommandError(f"Backup não implementado para {engine}")

            media_file = None
            if not options["skip_media"]:
                media_file = create_media_archive(settings.MEDIA_ROOT, output_dir, stamp)

            manifest = write_manifest(output_dir, stamp, engine, db_file, media_file)
            self.stdout.write(self.style.SUCCESS(f"Backup criado: {db_file}"))
            if media_file:
                self.stdout.write(f"Mídia incluída: {media_file}")
            self.stdout.write(f"Manifesto: {manifest}")
            write_log(output_dir, f"OK backup {stamp} db={db_file.name}")
        except Exception as exc:
            write_log(output_dir, f"FALHA backup {stamp}: {type(exc).__name__}")
            raise

        removed = prune(output_dir, options["keep"])
        if removed:
            self.stdout.write(f"{removed} arquivo(s) antigo(s) removido(s).")
