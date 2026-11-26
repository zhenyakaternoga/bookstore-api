from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Author, Book, Genre, Order

User = get_user_model()


class BookstoreAPITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "a@a.ru", "admin12345")
        self.user = User.objects.create_user("user", "u@u.ru", "user12345")
        self.other = User.objects.create_user("other", "o@o.ru", "other12345")
        self.author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.genre = Genre.objects.create(name="Классика")
        self.book = Book.objects.create(
            title="Война и мир", author=self.author, isbn="1234567890123",
            price=Decimal("1000.00"), stock=5,
        )
        self.book.genres.add(self.genre)

    def auth(self, username, password):
        r = self.client.post("/api/auth/token/", {"username": username, "password": password})
        self.assertEqual(r.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")

    def test_jwt_required(self):
        r = self.client.get("/api/books/")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_register(self):
        r = self.client.post("/api/auth/register/", {"username": "new", "password": "Str0ngPass!42"})
        self.assertEqual(r.status_code, 201)

    def test_list_is_paginated(self):
        self.auth("user", "user12345")
        r = self.client.get("/api/books/")
        self.assertEqual(r.status_code, 200)
        for key in ("count", "next", "previous", "results"):
            self.assertIn(key, r.data)

    def test_only_admin_can_modify_catalog(self):
        self.auth("user", "user12345")
        r = self.client.post("/api/genres/", {"name": "Поэзия"})
        self.assertEqual(r.status_code, 403)

        self.auth("admin", "admin12345")
        r = self.client.post("/api/genres/", {"name": "Поэзия"})
        self.assertEqual(r.status_code, 201)
        gid = r.data["id"]
        r = self.client.patch(f"/api/genres/{gid}/", {"description": "Стихи"})
        self.assertEqual(r.status_code, 200)
        r = self.client.delete(f"/api/genres/{gid}/")
        self.assertEqual(r.status_code, 204)

    def test_book_crud_admin(self):
        self.auth("admin", "admin12345")
        r = self.client.post("/api/books/", {
            "title": "Анна Каренина", "author_id": self.author.id, "genre_ids": [self.genre.id],
            "isbn": "9999999999999", "price": "700.00", "stock": 3,
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["author"]["last_name"], "Толстой")

    def test_order_flow(self):
        self.auth("user", "user12345")
        r = self.client.post("/api/orders/", {
            "address": "Екатеринбург, ул. Ленина, 1",
            "items": [{"book_id": self.book.id, "quantity": 2}],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(r.data["total_price"]), Decimal("2000.00"))
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 3)

        order_id = r.data["id"]
        r = self.client.post(f"/api/orders/{order_id}/cancel/")
        self.assertEqual(r.status_code, 200)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 5)

    def test_insufficient_stock(self):
        self.auth("user", "user12345")
        r = self.client.post("/api/orders/", {
            "address": "x", "items": [{"book_id": self.book.id, "quantity": 100}],
        }, format="json")
        self.assertEqual(r.status_code, 400)

    def test_user_cannot_see_foreign_orders(self):
        order = Order.objects.create(user=self.other, address="x")
        self.auth("user", "user12345")
        self.assertEqual(self.client.get(f"/api/orders/{order.id}/").status_code, 404)
        self.assertEqual(self.client.get("/api/orders/").data["count"], 0)

    def test_swagger_schema(self):
        r = self.client.get("/api/schema/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"jwtAuth", r.content)  # схема безопасности -> кнопка Authorize
