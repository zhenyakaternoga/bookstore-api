"""Тест команды seed_data (демо-данные)."""
import tempfile
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from store.models import Author, Book, Genre

from .helpers import ADMIN_PASSWORD, User, client_for


class SeedDataTests(TestCase):
    def setUp(self):
        # Обложки пишем во временную папку, чтобы не засорять настоящую media/
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        override = override_settings(MEDIA_ROOT=folder.name)
        override.enable()
        self.addCleanup(override.disable)

    def seed(self):
        call_command("seed_data", stdout=StringIO())

    def test_creates_users_and_catalog(self):
        self.seed()
        admin = User.objects.get(username="admin")
        self.assertTrue(admin.is_staff and admin.is_superuser)
        self.assertFalse(User.objects.get(username="user").is_staff)
        self.assertEqual((Author.objects.count(), Genre.objects.count(), Book.objects.count()), (4, 5, 5))

    def test_demo_users_can_log_in(self):
        self.seed()
        self.assertEqual(client_for(User.objects.get(username="admin"), ADMIN_PASSWORD).get("/admin/").status_code, 200)
        self.assertEqual(client_for(User.objects.get(username="user"), "user12345").get("/orders/").status_code, 200)

    def test_every_book_has_cover_file(self):
        self.seed()
        for book in Book.objects.all():
            with self.subTest(book=book.title):
                self.assertTrue(book.cover)
                self.assertTrue(book.cover.storage.exists(book.cover.name))

    def test_command_is_idempotent(self):
        self.seed()
        self.seed()
        self.assertEqual((Author.objects.count(), Genre.objects.count(), Book.objects.count()), (4, 5, 5))
        self.assertEqual(User.objects.count(), 2)

    def test_repeated_run_keeps_manual_changes(self):
        self.seed()
        book = Book.objects.get(title="1984")
        book.genres.clear()
        self.seed()
        self.assertEqual(book.genres.count(), 0)  # правки администратора не затираются

    def test_catalog_page_shows_seeded_books_with_covers(self):
        self.seed()
        response = self.client.get("/")
        self.assertContains(response, "Война и мир")
        self.assertContains(response, "/media/covers/")
