"""Тесты производительности: нет проблемы N+1 и страницы отдаются быстро."""
import time

from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext

from .helpers import (
    ADMIN_PASSWORD, USER_PASSWORD, api_client, client_for, make_admin, make_book, make_genre,
    make_order, make_user,
)


class QueryCountMixin:
    def count_queries(self, client, url):
        """Сколько SQL-запросов выполнено при открытии страницы."""
        with CaptureQueriesContext(connection) as queries:
            response = client.get(url)
        self.assertEqual(response.status_code, 200, url)
        return len(queries)


class SiteQueryCountTests(QueryCountMixin, TestCase):
    def test_catalog_queries_do_not_grow_with_number_of_books(self):
        genre = make_genre()
        for number in range(3):
            make_book(f"Book {number}", genres=[genre])
        client = Client()
        client.get("/")  # прогрев (кэши, первое подключение)
        few = self.count_queries(client, "/")

        for number in range(3, 8):
            make_book(f"Book {number}", genres=[genre])
        many = self.count_queries(client, "/")

        self.assertEqual(few, many)  # 8 книг — столько же запросов, сколько и 3
        self.assertLessEqual(many, 8)

    def test_my_orders_queries_do_not_grow_with_number_of_orders(self):
        user = make_user()
        for _ in range(2):
            make_order(user)
        client = client_for(user, USER_PASSWORD)
        client.get("/orders/")
        few = self.count_queries(client, "/orders/")

        for _ in range(3):
            make_order(user)
        many = self.count_queries(client, "/orders/")

        self.assertEqual(few, many)
        self.assertLessEqual(many, 10)

    def test_book_page_has_few_queries(self):
        book = make_book(genres=[make_genre("A"), make_genre("B"), make_genre("C")])
        client = Client()
        self.assertLessEqual(self.count_queries(client, f"/books/{book.pk}/"), 6)


class ApiQueryCountTests(QueryCountMixin, TestCase):
    def test_books_list(self):
        client = api_client(make_admin())
        genre = make_genre()
        for number in range(3):
            make_book(f"Book {number}", genres=[genre])
        few = self.count_queries(client, "/api/books/")
        for number in range(3, 8):
            make_book(f"Book {number}", genres=[genre])
        self.assertEqual(few, self.count_queries(client, "/api/books/"))

    def test_authors_list(self):
        client = api_client(make_admin())
        for number in range(3):
            make_book(f"Book {number}")
        few = self.count_queries(client, "/api/authors/")
        for number in range(3, 8):
            make_book(f"Book {number}")
        self.assertEqual(few, self.count_queries(client, "/api/authors/"))

    def test_orders_list(self):
        admin = make_admin()
        client = api_client(admin)
        user = make_user()
        for _ in range(2):
            make_order(user)
        few = self.count_queries(client, "/api/orders/")
        for _ in range(4):
            make_order(user)
        self.assertEqual(few, self.count_queries(client, "/api/orders/"))


class AdminQueryCountTests(QueryCountMixin, TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.client = client_for(self.admin, ADMIN_PASSWORD)

    def test_book_changelist(self):
        for number in range(3):
            make_book(f"Book {number}")
        self.client.get("/admin/store/book/")
        few = self.count_queries(self.client, "/admin/store/book/")
        for number in range(3, 8):
            make_book(f"Book {number}")
        self.assertEqual(few, self.count_queries(self.client, "/admin/store/book/"))

    def test_order_changelist(self):
        user = make_user()
        for _ in range(2):
            make_order(user)
        self.client.get("/admin/store/order/")
        few = self.count_queries(self.client, "/admin/store/order/")
        for _ in range(4):
            make_order(make_user(f"user{_}", "pass12345!"))
        self.assertEqual(few, self.count_queries(self.client, "/admin/store/order/"))


class SpeedTests(TestCase):
    """Грубая проверка скорости: страницы с запасом укладываются в 2–3 секунды."""

    def test_catalog_with_many_books_is_fast(self):
        genre = make_genre()
        for number in range(40):
            make_book(f"Book {number}", genres=[genre])
        started = time.perf_counter()
        response = self.client.get("/")
        elapsed = time.perf_counter() - started
        self.assertEqual(response.status_code, 200)
        self.assertLess(elapsed, 2.0)
