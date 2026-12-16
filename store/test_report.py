"""Тесты XLSX-отчёта в админ-панели."""
from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.test import TestCase
from openpyxl import load_workbook

from .models import Author, Book
from .reports import get_registry

User = get_user_model()


class ReportTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "a@a.ru", "admin12345")
        self.user = User.objects.create_user("user", "u@u.ru", "user12345")
        author = Author.objects.create(first_name="Лев", last_name="Толстой")
        Book.objects.create(
            title="Война и мир", author=author, isbn="1234567890123",
            price=Decimal("1000.00"), stock=5,
        )

    def test_guest_is_redirected_to_admin_login(self):
        r = self.client.get("/admin/report/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/admin/login/", r.url)

    def test_regular_user_has_no_access(self):
        self.client.login(username="user", password="user12345")
        r = self.client.get("/admin/report/")
        self.assertEqual(r.status_code, 302)

    def test_admin_sees_form(self):
        self.client.login(username="admin", password="admin12345")
        r = self.client.get("/admin/report/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "store.book")

    def test_export_selected_table_and_fields(self):
        self.client.login(username="admin", password="admin12345")
        r = self.client.post("/admin/report/", {
            "models": ["store.book"],
            "fields_store.book": ["id", "title"],
        })
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        sheet = load_workbook(BytesIO(r.content))["Книги"]
        rows = list(sheet.iter_rows(values_only=True))
        self.assertEqual(rows[0], ("ID", "Название"))  # только выбранные поля
        self.assertEqual(rows[1][1], "Война и мир")

    def test_unknown_field_is_ignored(self):
        self.client.login(username="admin", password="admin12345")
        r = self.client.post("/admin/report/", {
            "models": ["store.book"],
            "fields_store.book": ["id", "hacker_field"],
        })
        sheet = load_workbook(BytesIO(r.content))["Книги"]
        self.assertEqual(len(list(sheet.iter_rows(values_only=True))[0]), 1)

    def test_password_hash_is_not_exportable(self):
        names = [name for name, _ in get_registry()["auth.user"]["fields"]]
        self.assertNotIn("password", names)

    def test_empty_selection_shows_form_again(self):
        self.client.login(username="admin", password="admin12345")
        r = self.client.post("/admin/report/", {})
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/html", r["Content-Type"])
