"""Тесты безопасности: хеширование паролей, XSS, SQL-инъекции, CSRF, заголовки."""
from django.db import connection
from django.test import Client, TestCase

from store.models import Book, Order

from .helpers import (
    ADMIN_PASSWORD, USER_PASSWORD, api_client, client_for, make_admin, make_author, make_book,
    make_genre, make_order, make_user, User,
)

XSS_PAYLOADS = ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>"]
SQL_PAYLOADS = [
    "' OR '1'='1",
    "'; DROP TABLE store_book; --",
    '" OR ""="',
    "1 OR 1=1",
    "') OR ('1'='1",
    "%",
    "_",
    "\\",
]


class PasswordHashingTests(TestCase):
    def test_password_is_not_stored_in_plain_text(self):
        user = make_user()
        self.assertNotEqual(user.password, USER_PASSWORD)
        self.assertNotIn(USER_PASSWORD, user.password)
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertTrue(user.check_password(USER_PASSWORD))

    def test_raw_database_value_is_a_hash(self):
        make_user()
        make_admin()
        with connection.cursor() as cursor:
            cursor.execute("SELECT password FROM auth_user")
            hashes = [row[0] for row in cursor.fetchall()]
        self.assertEqual(len(hashes), 2)
        for value in hashes:
            self.assertTrue(value.startswith("pbkdf2_sha256$"))

    def test_same_password_gives_different_hashes(self):
        first = make_user("first", USER_PASSWORD)
        second = make_user("second", USER_PASSWORD)
        self.assertNotEqual(first.password, second.password)  # у каждого хеша своя «соль»

    def test_registration_on_site_stores_hash(self):
        self.client.post("/register/", {
            "username": "reader", "email": "r@example.com",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        user = User.objects.get(username="reader")
        self.assertTrue(user.password.startswith("pbkdf2_sha256$"))
        self.assertNotIn("Str0ngPass!42", user.password)

    def test_registration_in_api_stores_hash_and_hides_it(self):
        response = api_client().post(
            "/api/auth/register/", {"username": "apiuser", "password": "Str0ngPass!42"}, format="json"
        )
        self.assertNotIn("password", response.data)
        self.assertTrue(User.objects.get(username="apiuser").password.startswith("pbkdf2_sha256$"))

    def test_profile_does_not_expose_password(self):
        response = api_client(make_user()).get("/api/auth/me/")
        self.assertNotIn("password", response.data)


class XssTests(TestCase):
    """Пользовательский текст выводится экранированным."""

    def assert_escaped(self, response, payload):
        self.assertNotContains(response, payload)  # «сырой» тег на странице не появился
        self.assertContains(response, "&lt;")      # он превратился в безопасный текст

    def test_book_title_in_catalog_and_details(self):
        for payload in XSS_PAYLOADS:
            with self.subTest(payload=payload):
                book = make_book(title=payload)
                self.assert_escaped(self.client.get("/"), payload)
                self.assert_escaped(self.client.get(f"/books/{book.pk}/"), payload)
                book.delete()

    def test_book_description(self):
        for payload in XSS_PAYLOADS:
            with self.subTest(payload=payload):
                book = make_book(description=payload)
                self.assert_escaped(self.client.get(f"/books/{book.pk}/"), payload)
                book.delete()

    def test_author_and_genre_names(self):
        for payload in XSS_PAYLOADS:
            with self.subTest(payload=payload):
                book = make_book(author=make_author(payload, "Автор"), genres=[make_genre(payload)])
                self.assert_escaped(self.client.get("/"), payload)
                book.delete()

    def test_order_address_on_my_orders_page(self):
        user = make_user()
        for payload in XSS_PAYLOADS:
            with self.subTest(payload=payload):
                make_order(user, address=payload)
                response = client_for(user, USER_PASSWORD).get("/orders/")
                self.assert_escaped(response, payload)

    def test_address_submitted_through_form_is_escaped(self):
        user = make_user()
        book = make_book()
        client = client_for(user, USER_PASSWORD)
        payload = XSS_PAYLOADS[1]
        client.post(f"/books/{book.pk}/", {"quantity": 1, "address": payload})
        self.assertEqual(Order.objects.get().address, payload)  # в БД лежит как есть
        self.assert_escaped(client.get("/orders/"), payload)    # а в HTML — экранировано

    def test_search_query_is_escaped_in_page(self):
        for payload in XSS_PAYLOADS:
            with self.subTest(payload=payload):
                self.assert_escaped(self.client.get("/", {"q": payload}), payload)

    def test_next_parameter_is_escaped_on_login_page(self):
        payload = '"><script>alert(1)</script>'
        response = self.client.get("/login/", {"next": payload})
        self.assertNotContains(response, "<script>alert(1)</script>")

    def test_forbidden_username_is_rejected_and_escaped(self):
        payload = "<script>alert(1)</script>"
        response = self.client.post("/register/", {
            "username": payload, "email": "x@example.com",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, payload)
        self.assertFalse(User.objects.filter(username=payload).exists())


class SqlInjectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.book = make_book(title="Война и мир")
        cls.user = make_user()
        cls.admin = make_admin()

    def test_search_query_is_treated_as_text(self):
        for payload in SQL_PAYLOADS:
            with self.subTest(payload=payload):
                response = self.client.get("/", {"q": payload})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(list(response.context["page"]), [])  # ничего «лишнего» не нашлось
        self.assertEqual(Book.objects.count(), 1)  # таблица на месте, данные не потеряны

    def test_genre_parameter_cannot_inject_sql(self):
        for payload in ("1 OR 1=1", "1; DROP TABLE store_book", "abc", "-1", "1' --"):
            with self.subTest(payload=payload):
                response = self.client.get("/", {"genre": payload})
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Война и мир")  # фильтр проигнорирован
        self.assertEqual(Book.objects.count(), 1)

    def test_login_cannot_be_bypassed(self):
        for username in ("admin' --", "' OR '1'='1", "admin\" OR \"1\"=\"1"):
            with self.subTest(username=username):
                client = Client()
                response = client.post("/login/", {"username": username, "password": "' OR '1'='1"})
                self.assertEqual(response.status_code, 200)
                self.assertNotIn("_auth_user_id", client.session)

    def test_registration_rejects_injection_in_username(self):
        before = User.objects.count()
        response = self.client.post("/register/", {
            "username": "x'; DROP TABLE auth_user; --", "email": "x@example.com",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), before)

    def test_order_form_stores_sql_text_literally(self):
        client = client_for(self.user, USER_PASSWORD)
        payload = "'); DROP TABLE store_order; --"
        client.post(f"/books/{self.book.pk}/", {"quantity": 1, "address": payload})
        self.assertEqual(Order.objects.get().address, payload)  # сохранилось как обычный текст

    def test_order_quantity_injection_is_rejected(self):
        client = client_for(self.user, USER_PASSWORD)
        response = client.post(f"/books/{self.book.pk}/", {"quantity": "1; DROP TABLE store_book", "address": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(Book.objects.count(), 1)

    def test_api_search_and_filters(self):
        client = api_client(self.user)
        response = client.get("/api/books/", {"search": "' OR 1=1 --"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(client.get("/api/books/", {"author": "1 OR 1=1"}).status_code, 400)
        self.assertEqual(client.get("/api/books/", {"ordering": "price; DROP TABLE store_book"}).status_code, 200)
        self.assertEqual(Book.objects.count(), 1)


class CsrfAndHeadersTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.book = make_book()

    def test_post_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/login/", {"username": "buyer", "password": USER_PASSWORD}).status_code, 403)
        self.assertEqual(client.post("/register/", {}).status_code, 403)

    def test_order_without_csrf_token_is_rejected(self):
        client = Client(enforce_csrf_checks=True)
        client.login(username="buyer", password=USER_PASSWORD)
        response = client.post(f"/books/{self.book.pk}/", {"quantity": 1, "address": "x"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Order.objects.count(), 0)

    def test_forms_contain_csrf_token(self):
        self.assertContains(self.client.get("/login/"), "csrfmiddlewaretoken")
        self.assertContains(self.client.get("/register/"), "csrfmiddlewaretoken")
        client = client_for(self.user, USER_PASSWORD)
        self.assertContains(client.get(f"/books/{self.book.pk}/"), "csrfmiddlewaretoken")

    def test_security_headers(self):
        response = self.client.get("/")
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")

    def test_session_cookie_is_http_only(self):
        response = self.client.post("/login/", {"username": self.user.username, "password": USER_PASSWORD})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.cookies["sessionid"]["httponly"])

    def test_admin_login_form_is_protected_too(self):
        make_admin()
        client = Client(enforce_csrf_checks=True)
        response = client.post("/admin/login/", {"username": "admin", "password": ADMIN_PASSWORD})
        self.assertEqual(response.status_code, 403)
