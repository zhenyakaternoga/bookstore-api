"""Интеграционные тесты основной услуги — оформления заказа — от начала до конца."""
from decimal import Decimal

from django.test import Client, TestCase

from store.models import Order, OrderItem

from .helpers import (
    USER_PASSWORD, api_client, client_for, make_admin, make_book, make_order, make_user, User,
)


class WebOrderLifecycleTests(TestCase):
    """Полный путь покупателя на сайте."""

    def test_full_cycle_register_order_cancel(self):
        book = make_book(title="Идиот", price="500.00", stock=5)
        client = Client()

        # 1. Гость видит книгу в каталоге
        self.assertContains(client.get("/"), "Идиот")

        # 2. Регистрация (вход выполняется автоматически)
        client.post("/register/", {
            "username": "reader", "email": "reader@example.com",
            "password1": "Str0ngPass!42", "password2": "Str0ngPass!42",
        })
        user = User.objects.get(username="reader")
        orders_before, items_before = Order.objects.count(), OrderItem.objects.count()

        # 3. Оформление заказа
        response = client.post(
            f"/books/{book.pk}/", {"quantity": 3, "address": "Екатеринбург, Ленина 1"}, follow=True
        )
        self.assertContains(response, "Заказ оформлен!")

        # 4. Данные сохранились в БД, состояние системы изменилось
        self.assertEqual(Order.objects.count(), orders_before + 1)
        self.assertEqual(OrderItem.objects.count(), items_before + 1)
        order = Order.objects.get(user=user)
        self.assertEqual(order.status, Order.Status.NEW)
        self.assertEqual(order.address, "Екатеринбург, Ленина 1")
        item = order.items.get()
        self.assertEqual((item.book, item.quantity, item.price), (book, 3, Decimal("500.00")))
        self.assertEqual(order.total_price, Decimal("1500.00"))
        book.refresh_from_db()
        self.assertEqual(book.stock, 2)  # 5 - 3

        # 5. Заказ виден на странице «Мои заказы»
        response = client.get("/orders/")
        self.assertContains(response, "Екатеринбург, Ленина 1")
        self.assertContains(response, "Идиот")

        # 6. Отмена возвращает книги на склад
        response = client.post(f"/orders/{order.pk}/cancel/", follow=True)
        self.assertContains(response, "отменён")
        order.refresh_from_db()
        book.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(book.stock, 5)

        # 7. Повторная отмена ничего не меняет
        response = client.post(f"/orders/{order.pk}/cancel/", follow=True)
        self.assertContains(response, "уже нельзя отменить")
        book.refresh_from_db()
        self.assertEqual(book.stock, 5)

    def test_price_is_fixed_at_purchase_time(self):
        book = make_book(price="500.00", stock=5)
        client = client_for(make_user(), USER_PASSWORD)
        client.post(f"/books/{book.pk}/", {"quantity": 2, "address": "Адрес"})
        order = Order.objects.get()

        book.price = Decimal("999.00")  # магазин поднял цену
        book.save()

        item = order.items.get()
        self.assertEqual(item.price, Decimal("500.00"))
        self.assertEqual(order.total_price, Decimal("1000.00"))

    def test_not_enough_stock_leaves_no_traces(self):
        book = make_book(stock=2)
        client = client_for(make_user(), USER_PASSWORD)
        response = client.post(f"/books/{book.pk}/", {"quantity": 3, "address": "Адрес"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Недостаточно")
        self.assertEqual(Order.objects.count(), 0)
        self.assertEqual(OrderItem.objects.count(), 0)
        book.refresh_from_db()
        self.assertEqual(book.stock, 2)

    def test_stock_is_shared_between_customers(self):
        book = make_book(stock=3)
        first = client_for(make_user("first", "first12345"), "first12345")
        second = client_for(make_user("second", "second12345"), "second12345")

        first.post(f"/books/{book.pk}/", {"quantity": 2, "address": "Адрес 1"})
        second.post(f"/books/{book.pk}/", {"quantity": 1, "address": "Адрес 2"})
        book.refresh_from_db()
        self.assertEqual(book.stock, 0)
        self.assertEqual(Order.objects.count(), 2)

        # Склад пуст: форма заказа больше не показывается, а попытка заказа отклоняется
        page = second.get(f"/books/{book.pk}/")
        self.assertContains(page, "Книги нет в наличии")
        second.post(f"/books/{book.pk}/", {"quantity": 1, "address": "Адрес 3"})
        self.assertEqual(Order.objects.count(), 2)

    def test_shipped_order_cannot_be_cancelled(self):
        book = make_book(stock=5)
        user = make_user()
        order = make_order(user, book, quantity=2, status=Order.Status.SHIPPED)
        client = client_for(user, USER_PASSWORD)

        response = client.post(f"/orders/{order.pk}/cancel/", follow=True)
        self.assertContains(response, "уже нельзя отменить")
        order.refresh_from_db()
        book.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        self.assertEqual(book.stock, 5)

    def test_user_sees_status_changed_by_admin(self):
        book = make_book()
        user = make_user()
        order = make_order(user, book)
        admin_api = api_client(make_admin())

        for new_status, label in (("paid", "Оплачен"), ("shipped", "Отправлен"), ("completed", "Выполнен")):
            response = admin_api.patch(f"/api/orders/{order.pk}/status/", {"status": new_status}, format="json")
            self.assertEqual(response.status_code, 200)
            order.refresh_from_db()
            self.assertEqual(order.status, new_status)
            page = client_for(user, USER_PASSWORD).get("/orders/")
            self.assertContains(page, label)


class ApiOrderLifecycleTests(TestCase):
    """Тот же путь через REST API с настоящим JWT-токеном."""

    def test_full_cycle_with_jwt(self):
        make_user()
        book = make_book(price="300.00", stock=4)
        client = api_client()

        # 1. Получаем токен и подставляем его в заголовок
        response = client.post("/api/auth/token/", {"username": "buyer", "password": USER_PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")

        # 2. Создаём заказ
        before = Order.objects.count()
        response = client.post("/api/orders/", {
            "address": "Екатеринбург",
            "items": [{"book_id": book.pk, "quantity": 3}],
        }, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Order.objects.count(), before + 1)
        self.assertEqual(Decimal(response.data["total_price"]), Decimal("900.00"))
        order_id = response.data["id"]
        book.refresh_from_db()
        self.assertEqual(book.stock, 1)

        # 3. Читаем заказ
        response = client.get(f"/api/orders/{order_id}/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["quantity"], 3)

        # 4. Меняем адрес (пока заказ новый)
        response = client.patch(f"/api/orders/{order_id}/", {"address": "Москва"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Order.objects.get(pk=order_id).address, "Москва")

        # 5. Отменяем: остаток возвращается
        response = client.post(f"/api/orders/{order_id}/cancel/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "cancelled")
        book.refresh_from_db()
        self.assertEqual(book.stock, 4)

        # 6. Отменённый заказ нельзя ни отменить повторно, ни изменить
        self.assertEqual(client.post(f"/api/orders/{order_id}/cancel/").status_code, 400)
        self.assertEqual(client.patch(f"/api/orders/{order_id}/", {"address": "x"}, format="json").status_code, 400)

    def test_deleting_new_order_returns_books_to_stock(self):
        user = make_user()
        book = make_book(stock=10)
        client = api_client(user)
        response = client.post("/api/orders/", {
            "address": "Адрес", "items": [{"book_id": book.pk, "quantity": 4}],
        }, format="json")
        book.refresh_from_db()
        self.assertEqual(book.stock, 6)

        self.assertEqual(client.delete(f"/api/orders/{response.data['id']}/").status_code, 204)
        book.refresh_from_db()
        self.assertEqual(book.stock, 10)
        self.assertEqual(Order.objects.count(), 0)

    def test_order_with_several_books(self):
        user = make_user()
        first, second = make_book("Первая", price="100.00", stock=5), make_book("Вторая", price="40.00", stock=5)
        client = api_client(user)
        response = client.post("/api/orders/", {
            "address": "Адрес",
            "items": [{"book_id": first.pk, "quantity": 2}, {"book_id": second.pk, "quantity": 1}],
        }, format="json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Decimal(response.data["total_price"]), Decimal("240.00"))
        self.assertEqual(OrderItem.objects.count(), 2)
