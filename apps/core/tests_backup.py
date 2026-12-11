"""Ensaio isolado de backup e restauração (nível de comando)."""

import gzip
import json
import sqlite3
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings


class BackupRestoreTests(TestCase):
    def test_backup_and_restore_database_and_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.sqlite3"
            conn = sqlite3.connect(source)
            conn.execute("CREATE TABLE evidencia (id INTEGER PRIMARY KEY, nome TEXT)")
            conn.execute("INSERT INTO evidencia (nome) VALUES ('bolo')")
            conn.commit()
            conn.close()

            media_root = root / "media"
            media_root.mkdir()
            (media_root / "foto.txt").write_text("conteudo de mídia", encoding="utf-8")

            output = root / "backups"
            # Este ensaio exercise explicitamente o ramo SQLite do backup/restore,
            # mesmo quando a suíte inteira está rodando sobre PostgreSQL.
            sqlite_config = {
                **settings.DATABASES["default"],
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": str(source),
            }
            with override_settings(
                DATABASES={**settings.DATABASES, "default": sqlite_config},
                MEDIA_ROOT=str(media_root),
            ):
                call_command("backup_db", output_dir=str(output), keep=14)
                manifests = sorted(output.glob("manifest-*.json"))
                self.assertEqual(len(manifests), 1)

                manifest = json.loads(manifests[0].read_text(encoding="utf-8"))
                db_file = output / manifest["database_file"]
                media_file = output / manifest["media_file"]
                self.assertTrue(db_file.exists())
                self.assertTrue(media_file.exists())

                target = root / "restored.sqlite3"
                media_target = root / "restored_media"
                call_command(
                    "restore_db",
                    file=str(db_file),
                    target=str(target),
                    manifest=str(manifests[0]),
                    media_file=str(media_file),
                    media_target=str(media_target),
                )
            self.assertEqual(len(manifests), 1)

            check = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
            self.assertEqual(check.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(check.execute("SELECT nome FROM evidencia").fetchone()[0], "bolo")
            check.close()
            self.assertEqual(
                (media_target / "foto.txt").read_text(encoding="utf-8"), "conteudo de mídia"
            )

    def test_restore_refuses_to_overwrite_current_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            backup = root / "fake.sqlite3.gz"
            with gzip.open(backup, "wb") as handle:
                handle.write(b"SQLite format 3\x00conteudo ficticio")
            current = settings.DATABASES["default"].get("NAME") or str(root / "atual.sqlite3")
            with self.assertRaises(CommandError):
                call_command("restore_db", file=str(backup), target=str(current))
