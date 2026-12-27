"""Тесты выгрузки отчёта в XLSX (админ-панель)."""
from datetime import datetime
from io import BytesIO

from django.test import Client, TestCase
from openpyxl import load_workbook

from store.models import Book
from store.reports import get_registry

from .helpers import (
    ADMIN_PASSWORD, USER_PASSWORD, client_for, make_admin, make_author, make_book, make_order, make_user,
)


class ReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.user = make_user()
        cls.war = make_book("Война и мир", make_author("Лев", "Толстой"), price="1000.00")
        cls.idiot = make_book("Идиот", make_author("Фёдор", "Достоевский"), price="500.00")
        cls.order = make_order(cls.user, cls.war)

    def setUp(self):
        self.client = client_for(self.admin, ADMIN_PASSWORD)

    def export(self, selection, client=None):
        """selection: {'store.book': ['id', 'title']} -> ответ сервера на отправку формы."""
        data = {"models": list(selection)}
        for key, fields in selection.items():
            data[f"fields_{key}"] = fields
        return (client or self.client).post("/admin/report/", data)

    @staticmethod
    def load(response):
        return load_workbook(BytesIO(response.content))

    @staticmethod
    def rows(sheet):
        return list(sheet.iter_rows(values_only=True))

    # --- доступ ---
    def test_guest_and_user_cannot_export(self):
        data = {"models": ["store.book"], "fields_store.book": ["id"]}
        for name, client in (("guest", Client()), ("user", client_for(self.user, USER_PASSWORD))):
            for method in ("get", "post"):
                with self.subTest(role=name, method=method):
                    response = getattr(client, method)("/admin/report/", data if method == "post" else {})
                    self.assertEqual(response.status_code, 302)
                    self.assertNotIn("spreadsheetml", response.get("Content-Type", ""))

    def test_csrf_protection_is_enabled(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username="admin", password=ADMIN_PASSWORD)
        response = client.post("/admin/report/", {"models": ["store.book"], "fields_store.book": ["id"]})
        self.assertEqual(response.status_code, 403)

    # --- форма ---
    def test_form_offers_all_tables_and_fields(self):
        response = self.client.get("/admin/report/")
        self.assertEqual(response.status_code, 200)
        for key in ("store.author", "store.genre", "store.book", "store.order", "store.orderitem", "auth.user"):
            with self.subTest(table=key):
                self.assertContains(response, f'value="{key}"')
        self.assertContains(response, 'value="title"')

    def test_form_never_offers_password_field(self):
        self.assertNotContains(self.client.get("/admin/report/"), 'value="password"')

    def test_link_on_admin_index(self):
        self.assertContains(self.client.get("/admin/"), "/admin/report/")

    # --- содержимое файла ---
    def test_file_type_and_name(self):
        response = self.export({"store.book": ["id"]})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response["Content-Type"], "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        self.assertRegex(response["Content-Disposition"], r'attachment; filename="report_\d{4}-\d{2}-\d{2}\.xlsx"')

    def test_only_selected_columns_are_exported(self):
        workbook = self.load(self.export({"store.book": ["id", "title"]}))
        rows = self.rows(workbook["Книги"])
        self.assertEqual(rows[0], ("ID", "Название"))  # заголовки — русские названия полей
        self.assertEqual(len(rows[1]), 2)

    def test_columns_follow_model_order(self):
        workbook = self.load(self.export({"store.book": ["title", "id"]}))
        self.assertEqual(self.rows(workbook["Книги"])[0], ("ID", "Название"))

    def test_only_selected_tables_are_exported(self):
        workbook = self.load(self.export({"store.book": ["id"], "store.genre": ["id"]}))
        self.assertEqual(set(workbook.sheetnames), {"Книги", "Жанры"})
        self.assertNotIn("Авторы", workbook.sheetnames)
        self.assertNotIn("Заказы", workbook.sheetnames)

    def test_all_rows_are_exported(self):
        workbook = self.load(self.export({"store.book": ["id", "title"]}))
        rows = self.rows(workbook["Книги"])
        self.assertEqual(len(rows) - 1, Book.objects.count())
        self.assertEqual({row[1] for row in rows[1:]}, {"Война и мир", "Идиот"})

    def test_values_are_exported_correctly(self):
        workbook = self.load(self.export({"store.book": ["id", "title", "price", "author_id"]}))
        rows = self.rows(workbook["Книги"])
        columns = {name: index for index, name in enumerate(rows[0])}
        by_title = {row[columns["Название"]]: row for row in rows[1:]}
        war = by_title["Война и мир"]
        self.assertEqual(war[0], self.war.pk)
        self.assertEqual(float(war[columns["Цена"]]), 1000.0)
        self.assertEqual(war[columns["Автор"]], self.war.author_id)

    def test_dates_are_exported_as_dates(self):
        workbook = self.load(self.export({"store.book": ["id", "created_at", "updated_at"]}))
        row = self.rows(workbook["Книги"])[1]
        self.assertIsInstance(row[1], datetime)
        self.assertIsInstance(row[2], datetime)
        self.assertIsNone(row[1].tzinfo)

    def test_orders_and_items_are_exported(self):
        workbook = self.load(self.export({
            "store.order": ["id", "status", "address"],
            "store.orderitem": ["order_id", "book_id", "quantity"],
        }))
        order_rows = self.rows(workbook["Заказы"])
        item_rows = self.rows(workbook["Позиции заказа"])
        self.assertEqual(order_rows[1][0], self.order.pk)
        self.assertEqual(order_rows[1][1], "new")
        self.assertEqual(item_rows[1], (self.order.pk, self.war.pk, 1))

    def test_empty_table_has_only_header(self):
        workbook = self.load(self.export({"store.genre": ["id", "name"]}))
        self.assertEqual(len(self.rows(workbook["Жанры"])), 1)

    def test_all_tables_at_once(self):
        registry = get_registry()
        selection = {key: [name for name, _ in entry["fields"]] for key, entry in registry.items()}
        workbook = self.load(self.export(selection))
        self.assertEqual(len(workbook.sheetnames), 6)

    # --- выбор таблиц и полей ---
    def test_fields_without_checked_table_are_ignored(self):
        response = self.client.post("/admin/report/", {"fields_store.book": ["id", "title"]})
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response["Content-Type"])

    def test_table_without_fields_is_skipped(self):
        response = self.client.post("/admin/report/", {
            "models": ["store.book", "store.genre"], "fields_store.genre": ["id"],
        })
        workbook = self.load(response)
        self.assertEqual(workbook.sheetnames, ["Жанры"])

    def test_empty_selection_returns_form_with_error(self):
        response = self.client.post("/admin/report/", {})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Выберите хотя бы одну таблицу")

    def test_unknown_tables_and_fields_are_ignored(self):
        response = self.client.post("/admin/report/", {
            "models": ["store.book", "auth.permission", "sessions.session"],
            "fields_store.book": ["id", "hacker_field", "author__password"],
            "fields_auth.permission": ["id"],
        })
        workbook = self.load(response)
        self.assertEqual(workbook.sheetnames, ["Книги"])
        self.assertEqual(self.rows(workbook["Книги"])[0], ("ID",))

    # --- безопасность отчёта ---
    def test_password_hashes_are_never_exported(self):
        response = self.export({"auth.user": ["id", "username", "password", "email"]})
        sheet = self.load(response).worksheets[0]
        rows = self.rows(sheet)
        self.assertEqual(len(rows[0]), 3)  # поле password отброшено
        self.assertEqual({row[1] for row in rows[1:]}, {"admin", "buyer"})
        for row in rows:
            for cell in row:
                self.assertNotIn("pbkdf2_", str(cell))

    def test_formulas_in_data_are_neutralised(self):
        make_book("=1+1", make_author("Э", "Тест"))
        workbook = self.load(self.export({"store.book": ["title"]}))
        cells = [row[0] for row in self.rows(workbook["Книги"])[1:]]
        self.assertIn("'=1+1", cells)
        for row in workbook["Книги"].iter_rows(min_row=2):
            self.assertNotEqual(row[0].data_type, "f")  # ни одна ячейка не является формулой
