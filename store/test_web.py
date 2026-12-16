"""Тесты веб-интерфейса: роли, заказ, защита от XSS и SQL-инъекций."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Author, Book, Order

User = get_user_model()


class WebTests(TestCase):
    def setUp(self):
        self.author = Author.objects.create(first_name="Лев", last_name="Толстой")
        self.book = Book.objects.create(
            title="Война и мир", author=self.author, isbn="1234567890123",
            price=Decimal("1000.00"), stock=5,
        )
        self.user = User.objects.create_user("buyer", "b@b.ru", "buyer12345")

    def test_guest_can_view_catalog(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Война и мир")

    def test_guest_cannot_order(self):
        r = self.client.post(f"/books/{self.book.pk}/", {"quantity": 1, "address": "x"})
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.url)
        self.assertEqual(Order.objects.count(), 0)

    def test_my_orders_requires_login(self):
        r = self.client.get("/orders/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.url)

    def test_register_hashes_password(self):
        r = self.client.post("/register/", {
            "username": "newuser", "email": "n@n.ru",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        self.assertEqual(r.status_code, 302)
        user = User.objects.get(username="newuser")
        self.assertNotEqual(user.password, "Str0ngPass!42")  # открытый пароль не хранится
        self.assertTrue(user.password.startswith("pbkdf2_"))

    def test_user_can_order_and_cancel(self):
        self.client.login(username="buyer", password="buyer12345")
        r = self.client.post(f"/books/{self.book.pk}/", {"quantity": 2, "address": "Екатеринбург"})
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.user, self.user)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 3)

        r = self.client.post(f"/orders/{order.pk}/cancel/")
        self.assertEqual(r.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.book.refresh_from_db()
        self.assertEqual(self.book.stock, 5)

    def test_not_enough_stock(self):
        self.client.login(username="buyer", password="buyer12345")
        r = self.client.post(f"/books/{self.book.pk}/", {"quantity": 50, "address": "x"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Недостаточно")
        self.assertEqual(Order.objects.count(), 0)

    def test_cannot_cancel_foreign_order(self):
        other = User.objects.create_user("other", "o@o.ru", "other12345")
        order = Order.objects.create(user=other, address="x")
        self.client.login(username="buyer", password="buyer12345")
        r = self.client.post(f"/orders/{order.pk}/cancel/")
        self.assertEqual(r.status_code, 404)

    def test_xss_is_escaped(self):
        Book.objects.create(
            title="<script>alert(1)</script>", author=self.author, isbn="9999999999999",
            price=Decimal("1.00"), stock=1,
        )
        r = self.client.get("/")
        self.assertNotContains(r, "<script>alert(1)</script>")
        self.assertContains(r, "&lt;script&gt;")

    def test_search_sql_injection_is_harmless(self):
        r = self.client.get("/", {"q": "' OR '1'='1"})
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Война и мир")  # инъекция не вернула все записи
