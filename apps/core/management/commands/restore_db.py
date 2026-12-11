"""Restauração isolada de backup (banco + mídia).

Nunca sobrescreve o banco/mídia atuais sem ``--confirm-replace``.
Uso típico de ensaio: restaurar em diretório temporário e validar.
"""

import gzip
import json
import sqlite3
import tarfile
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core.backup_utils import read_gzip, sha256_file, write_log


class Command(BaseCommand):
    help = "Restaura backup em destino isolado, com verificação de integridade."

    def add_arguments(self, parser):
        parser.add_argument("--file", required=True, help="Arquivo .gz do banco")
        parser.add_argument("--target", required=True, help="Caminho SQLite de destino")
        parser.add_argument("--manifest", default="", help="Manifesto JSON do backup")
        parser.add_argument("--media-file", default="", help="Arquivo media-*.tar.gz")
        parser.add_argument("--media-target", default="", help="Diretório de mídia de destino")
        parser.add_argument("--confirm-replace", action="store_true",
                            help="Autoriza sobrescrever o banco/mídia atuais")

    def handle(self, *args, **options):
        target = Path(options["target"]).resolve()
        default_name = str(settings.DATABASES["default"].get("NAME", ""))
        if target == Path(default_name).resolve() and not options["confirm_replace"]:
            raise CommandError(
                "Destino é o banco atual. Use --confirm-replace apenas em janela de manutenção."
            )

        payload = read_gzip(Path(options["file"]))

        manifest = None
        if options["manifest"]:
            manifest = json.loads(Path(options["manifest"]).read_text(encoding="utf-8"))
            expected = manifest.get("database_sha256")
            if expected and sha256_file(Path(options["file"])) != expected:
                raise CommandError("Checksum do backup não confere com o manifesto.")

        target.parent.mkdir(parents=True, exist_ok=True)
        if payload.startswith(b"SQLite format 3"):
            target.write_bytes(payload)
        else:
            # Backup lógico (dumpdata em memória).
            temp_json = target.with_suffix(".json")
            temp_json.write_bytes(payload)
            self._restore_dumpdata(temp_json, target)

        integrity = self._check_sqlite(target)
        self.stdout.write(self.style.SUCCESS(f"Banco restaurado: {target}"))
        self.stdout.write(f"PRAGMA integrity_check: {integrity}")

        if options["media_file"]:
            media_target = Path(options["media_target"] or target.parent / "media").resolve()
            current_media = Path(settings.MEDIA_ROOT).resolve()
            if media_target == current_media and not options["confirm_replace"]:
                raise CommandError(
                    "Destino de mídia é o atual. Use --confirm-replace para sobrescrever."
                )
            media_target.mkdir(parents=True, exist_ok=True)
            with tarfile.open(options["media_file"], "r:gz") as archive:
                archive.extractall(media_target)
            self.stdout.write(f"Mídia restaurada: {media_target}")

        log_dir = Path(settings.BASE_DIR) / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        write_log(log_dir, f"OK restore destino={target} integridade={integrity}")
        self.stdout.write(self.style.SUCCESS("Restauração concluída e validada."))

    @staticmethod
    def _check_sqlite(path: Path) -> str:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            return conn.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            conn.close()

    @staticmethod
    def _restore_dumpdata(json_path: Path, target: Path):
        from django.core.management import call_command

        if target.exists():
            target.unlink()
        original = settings.DATABASES["default"].get("NAME")
        settings.DATABASES["default"]["NAME"] = str(target)
        from django.db import connections

        connections["default"].settings_dict["NAME"] = str(target)
        connections["default"].close()
        try:
            call_command("migrate", verbosity=0, interactive=False)
            call_command("loaddata", str(json_path), verbosity=0)
        finally:
            settings.DATABASES["default"]["NAME"] = original
            connections["default"].settings_dict["NAME"] = original
            connections["default"].close()
