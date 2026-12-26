"""Тесты надёжности: свои страницы ошибок и устойчивость к неверному вводу."""
from django.template.loader import render_to_string
from django.test import TestCase

from store.models import Order

from .helpers import USER_PASSWORD, api_client, client_for, make_book, make_user


class ErrorPageTests(TestCase):
    def test_unknown_url_shows_custom_404_page(self):
        response = self.client.get("/no-such-page/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertContains(response, "Страница не найдена", status_code=404)

    def test_404_page_is_not_django_debug_page(self):
        response = self.client.get("/no-such-page/")
        # в debug-странице Django были бы список адресов и слово URLconf
        self.assertNotContains(response, "URLconf", status_code=404)
        self.assertNotContains(response, "DEBUG = True", status_code=404)

    def test_404_page_keeps_site_layout_and_link_to_catalog(self):
        response = self.client.get("/no-such-page/")
        self.assertContains(response, "bootstrap", status_code=404)
        self.assertContains(response, 'href="/"', status_code=404)

    def test_missing_book_shows_custom_404(self):
        response = self.client.get("/books/999999/")
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")

    def test_missing_order_returns_404(self):
        client = client_for(make_user(), USER_PASSWORD)
        self.assertEqual(client.post("/orders/999999/cancel/").status_code, 404)

    def test_500_template_renders_without_request(self):
        html = render_to_string("500.html")
        self.assertIn("500", html)
        self.assertIn("Ошибка сервера", html)

    def test_api_errors_are_json(self):
        client = api_client(make_user())
        response = client.get("/api/books/999999/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["Content-Type"], "application/json")


class InvalidInputTests(TestCase):
    """Некорректный ввод не приводит к ошибке 500."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.book = make_book()

    def test_catalog_survives_strange_parameters(self):
        weird = [
            {"page": "abc"}, {"page": "-5"}, {"page": "0"}, {"page": "99999"},
            {"genre": "abc"}, {"genre": "-1"}, {"genre": ""},
            {"q": "a" * 5000}, {"q": "📚🔥"}, {"q": "\x00"}, {"q": "%00"},
            {"q": "<>&\"'"}, {"unknown": "value"},
        ]
        for params in weird:
            with self.subTest(params=params):
                self.assertEqual(self.client.get("/", params).status_code, 200)

    def test_my_orders_survives_bad_page(self):
        client = client_for(self.user, USER_PASSWORD)
        for page in ("abc", "-1", "99999"):
            with self.subTest(page=page):
                self.assertEqual(client.get("/orders/", {"page": page}).status_code, 200)

    def test_non_numeric_book_id_is_404(self):
        self.assertEqual(self.client.get("/books/abc/").status_code, 404)

    def test_order_form_rejects_bad_values(self):
        client = client_for(self.user, USER_PASSWORD)
        bad = [
            {"quantity": "abc", "address": "x"},
            {"quantity": "", "address": "x"},
            {"quantity": "-1", "address": "x"},
            {"quantity": "99999999999999999999", "address": "x"},
            {"quantity": "1", "address": ""},
            {"quantity": "1", "address": "x" * 1000},
            {"quantity": "1", "address": "улица\x00"},
            {},
        ]
        for data in bad:
            with self.subTest(data=data):
                response = client.post(f"/books/{self.book.pk}/", data)
                self.assertEqual(response.status_code, 200)  # форма показана снова с ошибками
        self.assertEqual(Order.objects.count(), 0)

    def test_login_and_register_forms_reject_empty_post(self):
        self.assertEqual(self.client.post("/login/", {}).status_code, 200)
        self.assertEqual(self.client.post("/register/", {}).status_code, 200)

    def test_api_rejects_malformed_json(self):
        client = api_client(self.user)
        response = client.post("/api/orders/", "{not json", content_type="application/json")
        self.assertEqual(response.status_code, 400)

    def test_api_rejects_wrong_types(self):
        client = api_client(self.user)
        for payload in ({"address": "x", "items": "oops"}, {"address": "x", "items": [1, 2]}, {"items": None}, []):
            with self.subTest(payload=payload):
                self.assertEqual(client.post("/api/orders/", payload, format="json").status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_api_lists_survive_bad_parameters(self):
        client = api_client(self.user)
        for params in ({"page_size": "abc"}, {"page_size": "-1"}, {"ordering": "nonexistent"}, {"search": "<>&"}):
            with self.subTest(params=params):
                self.assertEqual(client.get("/api/books/", params).status_code, 200)
