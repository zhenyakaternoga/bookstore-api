"""Тесты настроек проекта: режим DEBUG, база данных, Docker-конфигурация."""
import os
import runpy
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.test import SimpleTestCase


def run_settings(**env):
    """Выполняет config/settings.py заново с заданными переменными окружения.

    Возвращает словарь настроек, не затрагивая настройки запущенных тестов.
    """
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "POSTGRES_"))}
    clean.update(env)
    with mock.patch.dict(os.environ, clean, clear=True):
        return runpy.run_path(str(Path(settings.BASE_DIR) / "config" / "settings.py"))


class DebugSettingTests(SimpleTestCase):
    def test_debug_is_off_by_default(self):
        self.assertIs(run_settings()["DEBUG"], False)

    def test_debug_can_be_enabled_explicitly(self):
        self.assertIs(run_settings(DJANGO_DEBUG="True")["DEBUG"], True)

    def test_debug_is_off_while_tests_run(self):
        self.assertFalse(settings.DEBUG)

    def test_cors_is_not_open_to_everyone_in_production(self):
        self.assertFalse(run_settings()["CORS_ALLOW_ALL_ORIGINS"])


class DatabaseSettingTests(SimpleTestCase):
    def test_postgresql_is_used_when_configured(self):
        config = run_settings(POSTGRES_DB="bookstore", POSTGRES_USER="u", POSTGRES_PASSWORD="p", POSTGRES_HOST="db")
        database = config["DATABASES"]["default"]
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual((database["NAME"], database["USER"], database["HOST"]), ("bookstore", "u", "db"))

    def test_sqlite_is_fallback_for_quick_tests(self):
        self.assertEqual(run_settings()["DATABASES"]["default"]["ENGINE"], "django.db.backends.sqlite3")


class SecuritySettingTests(SimpleTestCase):
    def test_default_hasher_is_pbkdf2(self):
        self.assertTrue(make_password("secret").startswith("pbkdf2_sha256$"))

    def test_password_validators_are_enabled(self):
        self.assertEqual(len(settings.AUTH_PASSWORD_VALIDATORS), 4)

    def test_clickjacking_and_cookie_settings(self):
        self.assertEqual(settings.X_FRAME_OPTIONS, "DENY")
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)

    def test_jwt_is_the_only_api_authentication(self):
        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_AUTHENTICATION_CLASSES"],
            ("rest_framework_simplejwt.authentication.JWTAuthentication",),
        )
        self.assertEqual(
            settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"],
            ("rest_framework.permissions.IsAuthenticated",),
        )

    def test_pagination_is_enabled_globally(self):
        self.assertEqual(settings.REST_FRAMEWORK["DEFAULT_PAGINATION_CLASS"], "store.pagination.StandardPagination")


class DockerConfigTests(SimpleTestCase):
    """Docker-файлы нельзя запустить в тесте, но можно проверить главные настройки."""

    def read(self, name):
        return (Path(settings.BASE_DIR) / name).read_text(encoding="utf-8")

    def test_compose_runs_postgres_and_web_with_debug_off(self):
        compose = self.read("docker-compose.yml")
        self.assertIn("postgres:16", compose)
        self.assertIn("DJANGO_DEBUG: ${DJANGO_DEBUG:-False}", compose)
        self.assertIn("service_healthy", compose)

    def test_dockerfile_and_entrypoint_exist(self):
        self.assertIn("gunicorn", self.read("docker-entrypoint.sh"))
        self.assertIn("python manage.py migrate", self.read("docker-entrypoint.sh"))
        self.assertIn("FROM python", self.read("Dockerfile"))
