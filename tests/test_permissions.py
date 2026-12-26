"""Тесты авторизации: что доступно гостю, пользователю и администратору."""
from django.test import TestCase

from store.models import Book, Order

from .helpers import (
    ADMIN_PASSWORD, USER_PASSWORD, api_client, client_for, make_admin, make_book, make_order,
    make_user, User,
)


class GuestAccessTests(TestCase):
    """Гость не имеет доступа к закрытым разделам."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.book = make_book()
        cls.order = make_order(cls.user, cls.book)

    def test_private_pages_redirect_to_login(self):
        for url in ("/orders/", "/admin/", "/admin/report/", "/admin/store/book/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertIn("login", response.url)

    def test_guest_cannot_cancel_order(self):
        response = self.client.post(f"/orders/{self.order.pk}/cancel/")
        self.assertEqual(response.status_code, 302)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.NEW)

    def test_guest_cannot_create_order(self):
        self.client.post(f"/books/{self.book.pk}/", {"quantity": 1, "address": "x"})
        self.assertEqual(Order.objects.count(), 1)  # новых заказов нет

    def test_guest_can_browse_public_pages(self):
        for url in ("/", f"/books/{self.book.pk}/", "/login/", "/register/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_guest_sees_login_hint_instead_of_order_form(self):
        response = self.client.get(f"/books/{self.book.pk}/")
        self.assertContains(response, "войдите")
        self.assertNotContains(response, "Заказать</button>")

    def test_guest_menu_has_no_private_links(self):
        response = self.client.get("/")
        self.assertNotContains(response, "Мои заказы")
        self.assertNotContains(response, "Админ-панель")

    def test_api_requires_token(self):
        client = api_client()
        for url in ("/api/books/", "/api/authors/", "/api/genres/", "/api/orders/", "/api/auth/me/"):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 401)

    def test_api_write_requires_token(self):
        client = api_client()
        self.assertEqual(client.post("/api/orders/", {}, format="json").status_code, 401)
        self.assertEqual(client.post("/api/genres/", {"name": "x"}, format="json").status_code, 401)
        self.assertEqual(client.delete(f"/api/books/{self.book.pk}/").status_code, 401)

    def test_session_login_does_not_open_api(self):
        # API принимает только JWT, обычная сессия сайта для него не подходит
        client = client_for(self.user, USER_PASSWORD)
        self.assertEqual(client.get("/api/books/").status_code, 401)


class UserAccessTests(TestCase):
    """Обычный пользователь пользуется только своим функционалом."""

    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.other = make_user("other", "other12345")
        cls.book = make_book()
        cls.own_order = make_order(cls.user, cls.book)
        cls.foreign_order = make_order(cls.other, cls.book)

    def setUp(self):
        self.web = client_for(self.user, USER_PASSWORD)
        self.api = api_client(self.user)

    def test_can_open_own_pages(self):
        for url in ("/", f"/books/{self.book.pk}/", "/orders/"):
            with self.subTest(url=url):
                self.assertEqual(self.web.get(url).status_code, 200)

    def test_cannot_open_admin_panel(self):
        for url in ("/admin/", "/admin/report/", "/admin/store/book/", "/admin/auth/user/"):
            with self.subTest(url=url):
                response = self.web.get(url)
                self.assertEqual(response.status_code, 302)
                self.assertTrue(response.url.startswith("/admin/login/"))

    def test_menu_has_own_links_but_no_admin_link(self):
        response = self.web.get("/")
        self.assertContains(response, "Мои заказы")
        self.assertNotContains(response, "Админ-панель")

    def test_sees_only_own_orders_on_site(self):
        response = self.web.get("/orders/")
        orders = list(response.context["page"])
        self.assertEqual(orders, [self.own_order])

    def test_cannot_cancel_foreign_order(self):
        response = self.web.post(f"/orders/{self.foreign_order.pk}/cancel/")
        self.assertEqual(response.status_code, 404)
        self.foreign_order.refresh_from_db()
        self.assertEqual(self.foreign_order.status, Order.Status.NEW)

    def test_api_catalog_is_read_only(self):
        self.assertEqual(self.api.get("/api/books/").status_code, 200)
        self.assertEqual(self.api.get(f"/api/books/{self.book.pk}/").status_code, 200)
        payload = {"name": "Новый жанр"}
        self.assertEqual(self.api.post("/api/genres/", payload, format="json").status_code, 403)
        self.assertEqual(self.api.patch(f"/api/books/{self.book.pk}/", {"stock": 1}, format="json").status_code, 403)
        self.assertEqual(self.api.delete(f"/api/books/{self.book.pk}/").status_code, 403)
        self.assertEqual(Book.objects.get(pk=self.book.pk).stock, 5)

    def test_api_orders_are_limited_to_owner(self):
        response = self.api.get("/api/orders/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([o["id"] for o in response.data["results"]], [self.own_order.pk])
        self.assertEqual(self.api.get(f"/api/orders/{self.foreign_order.pk}/").status_code, 404)
        self.assertEqual(self.api.delete(f"/api/orders/{self.foreign_order.pk}/").status_code, 404)
        self.assertEqual(self.api.post(f"/api/orders/{self.foreign_order.pk}/cancel/").status_code, 404)

    def test_api_user_cannot_change_order_status(self):
        response = self.api.patch(f"/api/orders/{self.own_order.pk}/status/", {"status": "paid"}, format="json")
        self.assertEqual(response.status_code, 403)
        self.own_order.refresh_from_db()
        self.assertEqual(self.own_order.status, Order.Status.NEW)

    def test_user_cannot_make_himself_staff(self):
        response = self.api.patch("/api/auth/me/", {"is_staff": True, "is_superuser": True}, format="json")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        self.assertFalse(self.user.is_superuser)

    def test_registration_cannot_create_staff(self):
        response = api_client().post("/api/auth/register/", {
            "username": "sneaky", "password": "Str0ngPass!42", "is_staff": True, "is_superuser": True,
        }, format="json")
        self.assertEqual(response.status_code, 201)
        created = User.objects.get(username="sneaky")
        self.assertFalse(created.is_staff)
        self.assertFalse(created.is_superuser)


class AdminAccessTests(TestCase):
    """Администратор видит панель управления и все данные."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = make_admin()
        cls.user = make_user()
        cls.other = make_user("other", "other12345")
        cls.book = make_book()
        cls.order1 = make_order(cls.user, cls.book)
        cls.order2 = make_order(cls.other, cls.book)

    def setUp(self):
        self.web = client_for(self.admin, ADMIN_PASSWORD)
        self.api = api_client(self.admin)

    def test_can_open_admin_panel(self):
        for url in ("/admin/", "/admin/report/", "/admin/store/book/", "/admin/store/order/", "/admin/auth/user/"):
            with self.subTest(url=url):
                self.assertEqual(self.web.get(url).status_code, 200)

    def test_menu_has_admin_link(self):
        self.assertContains(self.web.get("/"), "Админ-панель")

    def test_sees_all_orders_in_api(self):
        response = self.api.get("/api/orders/")
        self.assertEqual(response.data["count"], 2)

    def test_can_open_foreign_order_in_api(self):
        self.assertEqual(self.api.get(f"/api/orders/{self.order1.pk}/").status_code, 200)

    def test_sees_all_orders_in_admin_panel(self):
        response = self.web.get("/admin/store/order/")
        self.assertEqual(response.context["cl"].result_count, 2)

    def test_can_change_catalog_in_api(self):
        response = self.api.post("/api/genres/", {"name": "Поэзия"}, format="json")
        self.assertEqual(response.status_code, 201)
        genre_id = response.data["id"]
        self.assertEqual(self.api.patch(f"/api/genres/{genre_id}/", {"description": "x"}, format="json").status_code, 200)
        self.assertEqual(self.api.delete(f"/api/genres/{genre_id}/").status_code, 204)

    def test_can_change_order_status(self):
        response = self.api.patch(f"/api/orders/{self.order1.pk}/status/", {"status": "shipped"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.order1.refresh_from_db()
        self.assertEqual(self.order1.status, Order.Status.SHIPPED)

    def test_admin_flag_is_what_matters(self):
        # Администратор — это флаг is_staff: его включение даёт доступ в админ-панель
        self.user.is_staff = True
        self.user.save()
        client = client_for(self.user, USER_PASSWORD)
        self.assertEqual(client.get("/admin/").status_code, 200)
