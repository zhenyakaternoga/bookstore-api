"""Тесты представлений: HTTP-статусы для разных ролей, редиректы, CRUD."""
from django.test import TestCase

from store.models import Author, Genre, Order

from .helpers import (
    ADMIN_PASSWORD, USER_PASSWORD, client_for, make_admin, make_book, make_genre, make_order,
    make_user,
)


class StatusCodeTests(TestCase):
    """Каждый адрес возвращает ожидаемый код для гостя, пользователя и администратора."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.admin = make_admin()
        cls.book = make_book()
        cls.order = make_order(cls.user, cls.book)

    def client_for_role(self, role):
        if role == "anon":
            return client_for()
        if role == "user":
            return client_for(self.user, USER_PASSWORD)
        return client_for(self.admin, ADMIN_PASSWORD)

    def assert_statuses(self, url, anon, user, admin, method="get"):
        for role, expected in (("anon", anon), ("user", user), ("admin", admin)):
            with self.subTest(url=url, role=role, method=method):
                response = getattr(self.client_for_role(role), method)(url)
                self.assertEqual(response.status_code, expected)

    # --- публичные страницы ---
    def test_catalog(self):
        self.assert_statuses("/", 200, 200, 200)

    def test_book_page(self):
        self.assert_statuses(f"/books/{self.book.pk}/", 200, 200, 200)

    def test_missing_book_is_404(self):
        self.assert_statuses("/books/999999/", 404, 404, 404)

    def test_unknown_url_is_404(self):
        self.assert_statuses("/no-such-page/", 404, 404, 404)

    def test_missing_media_file_is_404(self):
        self.assert_statuses("/media/missing.png", 404, 404, 404)

    def test_api_documentation_is_public(self):
        for url in ("/api/docs/", "/api/redoc/", "/api/schema/"):
            self.assert_statuses(url, 200, 200, 200)

    # --- вход и регистрация: вошедшего пользователя перенаправляют ---
    def test_register_page(self):
        self.assert_statuses("/register/", 200, 302, 302)

    def test_login_page(self):
        self.assert_statuses("/login/", 200, 302, 302)

    # --- закрытые страницы ---
    def test_my_orders(self):
        self.assert_statuses("/orders/", 302, 200, 200)

    def test_cancel_order_accepts_only_post(self):
        url = f"/orders/{self.order.pk}/cancel/"
        self.assert_statuses(url, 302, 405, 405, method="get")

    def test_logout_accepts_only_post(self):
        self.assert_statuses("/logout/", 405, 405, 405, method="get")

    # --- админ-панель ---
    def test_admin_index(self):
        self.assert_statuses("/admin/", 302, 302, 200)

    def test_admin_tables(self):
        for table in ("author", "genre", "book", "order"):
            self.assert_statuses(f"/admin/store/{table}/", 302, 302, 200)

    def test_admin_report(self):
        self.assert_statuses("/admin/report/", 302, 302, 200)


class RedirectTests(TestCase):
    """После успешных действий пользователь попадает на нужную страницу."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.book = make_book()

    def test_login_redirects_to_catalog(self):
        response = self.client.post("/login/", {"username": "buyer", "password": USER_PASSWORD})
        self.assertRedirects(response, "/")

    def test_login_redirects_to_next_page(self):
        response = self.client.post(
            "/login/", {"username": "buyer", "password": USER_PASSWORD, "next": "/orders/"}
        )
        self.assertRedirects(response, "/orders/")

    def test_failed_login_stays_on_page(self):
        response = self.client.post("/login/", {"username": "buyer", "password": "wrong"})
        self.assertEqual(response.status_code, 200)

    def test_register_redirects_and_logs_in(self):
        response = self.client.post("/register/", {
            "username": "reader", "email": "r@example.com",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        self.assertRedirects(response, "/")
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_redirects_to_catalog(self):
        client = client_for(self.user, USER_PASSWORD)
        response = client.post("/logout/")
        self.assertRedirects(response, "/")
        self.assertNotIn("_auth_user_id", client.session)

    def test_guest_is_sent_to_login_with_next(self):
        response = self.client.get("/orders/")
        self.assertRedirects(response, "/login/?next=/orders/")

    def test_guest_order_attempt_redirects_to_login(self):
        url = f"/books/{self.book.pk}/"
        response = self.client.post(url, {"quantity": 1, "address": "x"})
        self.assertRedirects(response, f"/login/?next={url}")

    def test_guest_is_sent_to_admin_login(self):
        response = self.client.get("/admin/report/")
        self.assertRedirects(response, "/admin/login/?next=/admin/report/")

    def test_order_creation_redirects_to_my_orders(self):
        client = client_for(self.user, USER_PASSWORD)
        response = client.post(f"/books/{self.book.pk}/", {"quantity": 1, "address": "Адрес"})
        self.assertRedirects(response, "/orders/")

    def test_cancel_redirects_to_my_orders(self):
        order = make_order(self.user, self.book)
        client = client_for(self.user, USER_PASSWORD)
        response = client.post(f"/orders/{order.pk}/cancel/")
        self.assertRedirects(response, "/orders/")

    def test_login_does_not_redirect_to_foreign_site(self):
        response = self.client.post("/login/", {
            "username": "buyer", "password": USER_PASSWORD, "next": "https://evil.example/",
        })
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, "/")


class WebCrudTests(TestCase):
    """Создание, чтение, изменение и удаление через веб-страницы."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.admin = make_admin()
        cls.book = make_book(title="Идиот", stock=10)

    # --- пользователь: заказы ---
    def test_create_order(self):
        client = client_for(self.user, USER_PASSWORD)
        before = Order.objects.count()
        client.post(f"/books/{self.book.pk}/", {"quantity": 2, "address": "Адрес доставки"})
        self.assertEqual(Order.objects.count(), before + 1)

    def test_read_pages_show_data(self):
        order = make_order(self.user, self.book, address="Уникальный адрес 42")
        client = client_for(self.user, USER_PASSWORD)
        self.assertContains(client.get("/"), "Идиот")
        self.assertContains(client.get(f"/books/{self.book.pk}/"), "Идиот")
        self.assertContains(client.get("/orders/"), "Уникальный адрес 42")
        self.assertEqual(order.user, self.user)

    def test_update_order_status_by_cancelling(self):
        order = make_order(self.user, self.book)
        client_for(self.user, USER_PASSWORD).post(f"/orders/{order.pk}/cancel/")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

    # --- администратор: CRUD через админ-панель ---
    def test_admin_creates_genre(self):
        client = client_for(self.admin, ADMIN_PASSWORD)
        response = client.post("/admin/store/genre/add/", {"name": "Поэзия", "description": "Стихи", "_save": "1"})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Genre.objects.filter(name="Поэзия").exists())

    def test_admin_reads_genre(self):
        genre = make_genre("Драма")
        client = client_for(self.admin, ADMIN_PASSWORD)
        self.assertContains(client.get("/admin/store/genre/"), "Драма")
        self.assertEqual(client.get(f"/admin/store/genre/{genre.pk}/change/").status_code, 200)

    def test_admin_updates_genre(self):
        genre = make_genre("Драма")
        client = client_for(self.admin, ADMIN_PASSWORD)
        response = client.post(
            f"/admin/store/genre/{genre.pk}/change/", {"name": "Трагедия", "description": "", "_save": "1"}
        )
        self.assertEqual(response.status_code, 302)
        genre.refresh_from_db()
        self.assertEqual(genre.name, "Трагедия")

    def test_admin_deletes_genre(self):
        genre = make_genre("Драма")
        client = client_for(self.admin, ADMIN_PASSWORD)
        self.assertEqual(client.get(f"/admin/store/genre/{genre.pk}/delete/").status_code, 200)
        response = client.post(f"/admin/store/genre/{genre.pk}/delete/", {"post": "yes"})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Genre.objects.filter(pk=genre.pk).exists())

    def test_admin_creates_author(self):
        client = client_for(self.admin, ADMIN_PASSWORD)
        response = client.post("/admin/store/author/add/", {
            "first_name": "Антон", "last_name": "Чехов", "birth_date": "", "bio": "", "_save": "1",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Author.objects.filter(last_name="Чехов").exists())

    def test_regular_user_cannot_use_admin_crud(self):
        client = client_for(self.user, USER_PASSWORD)
        client.post("/admin/store/genre/add/", {"name": "Взлом", "description": "", "_save": "1"})
        self.assertFalse(Genre.objects.filter(name="Взлом").exists())
