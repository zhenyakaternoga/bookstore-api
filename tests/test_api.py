"""Тесты REST API: JWT, CRUD, пагинация, ошибки, документация."""
import json
from decimal import Decimal

from rest_framework.test import APITestCase

from store.models import Author, Book, Genre, Order

from .helpers import (
    USER_PASSWORD, api_client, make_admin, make_author, make_book, make_genre, make_order,
    make_user, User,
)


class JwtAuthTests(APITestCase):
    def setUp(self):
        self.user = make_user()

    def obtain(self, username="buyer", password=USER_PASSWORD):
        return self.client.post(
            "/api/auth/token/", {"username": username, "password": password}, format="json"
        )

    def test_token_is_issued_for_valid_credentials(self):
        response = self.obtain()
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_wrong_password(self):
        self.assertEqual(self.obtain(password="wrong").status_code, 401)

    def test_unknown_user(self):
        self.assertEqual(self.obtain(username="ghost").status_code, 401)

    def test_inactive_user_gets_no_token(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.obtain().status_code, 401)

    def test_access_token_opens_the_api(self):
        token = self.obtain().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/api/books/").status_code, 200)

    def test_request_without_token_is_rejected(self):
        self.assertEqual(self.client.get("/api/books/").status_code, 401)

    def test_garbage_token_is_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not.a.token")
        self.assertEqual(self.client.get("/api/books/").status_code, 401)

    def test_wrong_scheme_is_rejected(self):
        token = self.obtain().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/books/").status_code, 401)

    def test_refresh_gives_new_access_token(self):
        refresh = self.obtain().data["refresh"]
        response = self.client.post("/api/auth/token/refresh/", {"refresh": refresh}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)

    def test_refresh_token_cannot_be_used_as_access(self):
        refresh = self.obtain().data["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {refresh}")
        self.assertEqual(self.client.get("/api/books/").status_code, 401)

    def test_verify_endpoint(self):
        access = self.obtain().data["access"]
        self.assertEqual(self.client.post("/api/auth/token/verify/", {"token": access}, format="json").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/token/verify/", {"token": "bad"}, format="json").status_code, 401)


class RegisterApiTests(APITestCase):
    PAYLOAD = {"username": "newbie", "email": "n@example.com", "password": "Str0ngPass!42"}

    def test_registration_is_open_to_guests(self):
        response = self.client.post("/api/auth/register/", self.PAYLOAD, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["username"], "newbie")

    def test_password_is_hashed_and_not_returned(self):
        response = self.client.post("/api/auth/register/", self.PAYLOAD, format="json")
        self.assertNotIn("password", response.data)
        user = User.objects.get(username="newbie")
        self.assertTrue(user.password.startswith("pbkdf2_"))
        self.assertTrue(user.check_password("Str0ngPass!42"))

    def test_new_user_can_log_in(self):
        self.client.post("/api/auth/register/", self.PAYLOAD, format="json")
        response = self.client.post(
            "/api/auth/token/", {"username": "newbie", "password": "Str0ngPass!42"}, format="json"
        )
        self.assertEqual(response.status_code, 200)

    def test_duplicate_username(self):
        make_user("newbie")
        response = self.client.post("/api/auth/register/", self.PAYLOAD, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)

    def test_weak_password(self):
        response = self.client.post("/api/auth/register/", {**self.PAYLOAD, "password": "123"}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("password", response.data)

    def test_missing_fields(self):
        response = self.client.post("/api/auth/register/", {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("username", response.data)
        self.assertIn("password", response.data)

    def test_profile_can_be_read_and_updated(self):
        user = make_user()
        client = api_client(user)
        self.assertEqual(client.get("/api/auth/me/").data["username"], "buyer")
        response = client.patch("/api/auth/me/", {"first_name": "Иван"}, format="json")
        self.assertEqual(response.status_code, 200)
        user.refresh_from_db()
        self.assertEqual(user.first_name, "Иван")
        self.assertNotIn("password", client.get("/api/auth/me/").data)


class CatalogCrudTests(APITestCase):
    """Администратор создаёт, читает, изменяет и удаляет справочники и книги."""

    def setUp(self):
        self.client = api_client(make_admin())

    def test_author_crud(self):
        response = self.client.post("/api/authors/", {"first_name": "Антон", "last_name": "Чехов"}, format="json")
        self.assertEqual(response.status_code, 201)
        pk = response.data["id"]

        response = self.client.get(f"/api/authors/{pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual((response.data["last_name"], response.data["books_count"]), ("Чехов", 0))

        response = self.client.put(
            f"/api/authors/{pk}/", {"first_name": "Антон", "last_name": "Чехов-2"}, format="json"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Author.objects.get(pk=pk).last_name, "Чехов-2")

        response = self.client.patch(f"/api/authors/{pk}/", {"bio": "Драматург"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Author.objects.get(pk=pk).bio, "Драматург")

        self.assertEqual(self.client.delete(f"/api/authors/{pk}/").status_code, 204)
        self.assertEqual(self.client.get(f"/api/authors/{pk}/").status_code, 404)

    def test_author_requires_names(self):
        response = self.client.post("/api/authors/", {"first_name": ""}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertIn("first_name", response.data)
        self.assertIn("last_name", response.data)

    def test_genre_crud(self):
        response = self.client.post("/api/genres/", {"name": "Поэзия"}, format="json")
        self.assertEqual(response.status_code, 201)
        pk = response.data["id"]
        self.assertEqual(self.client.get(f"/api/genres/{pk}/").data["name"], "Поэзия")
        self.assertEqual(
            self.client.put(f"/api/genres/{pk}/", {"name": "Лирика", "description": "x"}, format="json").status_code, 200
        )
        self.assertEqual(Genre.objects.get(pk=pk).name, "Лирика")
        self.assertEqual(self.client.patch(f"/api/genres/{pk}/", {"description": "y"}, format="json").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/genres/{pk}/").status_code, 204)

    def test_genre_name_must_be_unique(self):
        make_genre("Поэзия")
        response = self.client.post("/api/genres/", {"name": "Поэзия"}, format="json")
        self.assertEqual(response.status_code, 400)

    def book_payload(self, **override):
        author = make_author()
        genre, _ = Genre.objects.get_or_create(name="Роман")  # жанр уникален — создаём один раз
        payload = {
            "title": "Анна Каренина", "author_id": author.pk, "genre_ids": [genre.pk],
            "isbn": "9999999999999", "price": "700.00", "stock": 3, "published_year": 1878,
        }
        payload.update(override)
        return payload

    def test_book_crud(self):
        payload = self.book_payload()
        response = self.client.post("/api/books/", payload, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        pk = response.data["id"]
        self.assertEqual(response.data["author"]["last_name"], "Толстой")  # вложенный автор
        self.assertEqual([g["name"] for g in response.data["genres"]], ["Роман"])
        self.assertIsNone(response.data["cover"])
        self.assertIn("created_at", response.data)
        self.assertIn("updated_at", response.data)

        response = self.client.get(f"/api/books/{pk}/")
        self.assertEqual(Decimal(response.data["price"]), Decimal("700.00"))

        payload.update(title="Анна Каренина (новое издание)", price="750.00")
        response = self.client.put(f"/api/books/{pk}/", payload, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Book.objects.get(pk=pk).price, Decimal("750.00"))

        response = self.client.patch(f"/api/books/{pk}/", {"stock": 10}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Book.objects.get(pk=pk).stock, 10)

        self.assertEqual(self.client.delete(f"/api/books/{pk}/").status_code, 204)
        self.assertFalse(Book.objects.filter(pk=pk).exists())

    def test_book_validation_errors(self):
        existing = make_book()
        cases = {
            "price": {"price": "-5"},
            "stock": {"stock": -1},
            "isbn": {"isbn": "1" * 14},
            "title": {"title": ""},
            "author_id": {"author_id": 999999},
        }
        for field, override in cases.items():
            with self.subTest(field=field):
                response = self.client.post("/api/books/", self.book_payload(**override), format="json")
                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.data)
        with self.subTest(field="duplicate isbn"):
            response = self.client.post("/api/books/", self.book_payload(isbn=existing.isbn), format="json")
            self.assertEqual(response.status_code, 400)
            self.assertIn("isbn", response.data)
        self.assertEqual(Book.objects.count(), 1)

    def test_author_with_books_cannot_be_deleted(self):
        book = make_book()
        response = self.client.delete(f"/api/authors/{book.author_id}/")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Author.objects.filter(pk=book.author_id).exists())

    def test_book_in_order_cannot_be_deleted(self):
        book = make_book()
        make_order(make_user(), book)
        response = self.client.delete(f"/api/books/{book.pk}/")
        self.assertEqual(response.status_code, 409)
        self.assertTrue(Book.objects.filter(pk=book.pk).exists())

    def test_missing_object_returns_json_404(self):
        response = self.client.get("/api/books/999999/")
        self.assertEqual(response.status_code, 404)
        self.assertIn("detail", response.data)


class OrderApiTests(APITestCase):
    def setUp(self):
        self.user = make_user()
        self.client = api_client(self.user)
        self.book = make_book(stock=10, price="1000.00")

    def create_order(self, **override):
        payload = {"address": "Екатеринбург", "items": [{"book_id": self.book.pk, "quantity": 2}]}
        payload.update(override)
        return self.client.post("/api/orders/", payload, format="json")

    def test_order_crud(self):
        response = self.create_order()
        self.assertEqual(response.status_code, 201, response.data)
        pk = response.data["id"]
        self.assertEqual(response.data["user"], "buyer")
        self.assertEqual(response.data["status"], "new")
        self.assertEqual(Decimal(response.data["total_price"]), Decimal("2000.00"))

        self.assertEqual(self.client.get(f"/api/orders/{pk}/").status_code, 200)
        self.assertEqual(self.client.get("/api/orders/").data["count"], 1)

        response = self.client.patch(f"/api/orders/{pk}/", {"address": "Москва"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.get(pk=pk).address, "Москва")

        self.assertEqual(self.client.delete(f"/api/orders/{pk}/").status_code, 204)
        self.assertEqual(Order.objects.count(), 0)

    def test_order_creation_reduces_stock(self):
        self.create_order()
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 8)

    def test_not_enough_stock(self):
        response = self.create_order(items=[{"book_id": self.book.pk, "quantity": 100}])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Order.objects.count(), 0)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 10)

    def test_invalid_orders_are_rejected(self):
        cases = {
            "empty items": {"items": []},
            "duplicate book": {"items": [{"book_id": self.book.pk, "quantity": 1}] * 2},
            "unknown book": {"items": [{"book_id": 999999, "quantity": 1}]},
            "zero quantity": {"items": [{"book_id": self.book.pk, "quantity": 0}]},
            "no address": {"address": ""},
        }
        for name, override in cases.items():
            with self.subTest(case=name):
                self.assertEqual(self.create_order(**override).status_code, 400)
        self.assertEqual(Order.objects.count(), 0)

    def test_paid_order_cannot_be_edited(self):
        order = make_order(self.user, self.book, status=Order.Status.PAID)
        response = self.client.patch(f"/api/orders/{order.pk}/", {"address": "x"}, format="json")
        self.assertEqual(response.status_code, 400)

    def test_cancel_endpoint(self):
        pk = self.create_order().data["id"]
        response = self.client.post(f"/api/orders/{pk}/cancel/")
        self.assertEqual(response.status_code, 200)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 10)
        self.assertEqual(self.client.post(f"/api/orders/{pk}/cancel/").status_code, 400)

    def test_admin_can_set_status_but_not_invalid_one(self):
        order = make_order(self.user, self.book)
        admin = api_client(make_admin())
        response = admin.patch(f"/api/orders/{order.pk}/status/", {"status": "paid"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(admin.patch(f"/api/orders/{order.pk}/status/", {"status": "bogus"}, format="json").status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, "paid")


class PaginationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        books = [make_book(f"Книга {number:02d}") for number in range(25)]
        admin = make_admin()
        for _ in range(12):
            make_order(admin, books[0])  # заказы на уже созданную книгу, чтобы книг осталось 25

    def setUp(self):
        self.client = api_client(make_admin("viewer", "viewer12345"))

    def test_list_has_pagination_structure(self):
        response = self.client.get("/api/books/")
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, response.data)

    def test_first_page(self):
        response = self.client.get("/api/books/")
        self.assertEqual(response.data["count"], 25)
        self.assertEqual(len(response.data["results"]), 10)
        self.assertIsNone(response.data["previous"])
        self.assertIn("page=2", response.data["next"])
        self.assertEqual(response.data["results"][0]["title"], "Книга 00")

    def test_last_page(self):
        response = self.client.get("/api/books/", {"page": 3})
        self.assertEqual(len(response.data["results"]), 5)
        self.assertIsNone(response.data["next"])
        self.assertIsNotNone(response.data["previous"])

    def test_custom_page_size(self):
        self.assertEqual(len(self.client.get("/api/books/", {"page_size": 5}).data["results"]), 5)

    def test_page_size_is_capped(self):
        response = self.client.get("/api/books/", {"page_size": 100000})
        self.assertEqual(len(response.data["results"]), 25)  # всего 25 < максимума 100

    def test_page_out_of_range(self):
        self.assertEqual(self.client.get("/api/books/", {"page": 99}).status_code, 404)
        self.assertEqual(self.client.get("/api/books/", {"page": "abc"}).status_code, 404)

    def test_every_list_endpoint_is_paginated(self):
        for url in ("/api/books/", "/api/authors/", "/api/genres/", "/api/orders/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertLessEqual(len(response.data["results"]), 10)
                self.assertIn("count", response.data)

    def test_orders_list_is_paginated(self):
        response = self.client.get("/api/orders/")
        self.assertEqual(response.data["count"], 12)
        self.assertEqual(len(response.data["results"]), 10)


class DocumentationTests(APITestCase):
    def test_swagger_ui_page(self):
        response = self.client.get("/api/docs/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "swagger-ui")

    def test_schema_has_jwt_security_scheme(self):
        response = self.client.get("/api/schema/", {"format": "json"})
        self.assertEqual(response.status_code, 200)
        schema = json.loads(response.content)
        scheme = schema["components"]["securitySchemes"]["jwtAuth"]  # из него строится кнопка Authorize
        self.assertEqual((scheme["type"], scheme["scheme"]), ("http", "bearer"))

    def test_schema_describes_main_endpoints(self):
        schema = json.loads(self.client.get("/api/schema/", {"format": "json"}).content)
        for path in ("/api/books/", "/api/authors/", "/api/genres/", "/api/orders/", "/api/auth/token/"):
            with self.subTest(path=path):
                self.assertIn(path, schema["paths"])

    def test_schema_describes_pagination_parameters(self):
        schema = json.loads(self.client.get("/api/schema/", {"format": "json"}).content)
        names = [p["name"] for p in schema["paths"]["/api/books/"]["get"]["parameters"]]
        self.assertIn("page", names)
        self.assertIn("page_size", names)
