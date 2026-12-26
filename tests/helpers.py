"""Вспомогательные функции для создания тестовых данных и клиентов."""
from decimal import Decimal
from itertools import count

from django.contrib.auth import get_user_model
from django.test import Client
from rest_framework.test import APIClient

from store.models import Author, Book, Genre, Order, OrderItem

User = get_user_model()

USER_PASSWORD = "buyer12345"
ADMIN_PASSWORD = "admin12345"

# Счётчик для уникальных 13-значных ISBN (поле isbn уникально)
_isbn_counter = count(1000000000000)


def make_user(username="buyer", password=USER_PASSWORD, **extra):
    """Обычный пользователь (не персонал)."""
    return User.objects.create_user(username, f"{username}@example.com", password, **extra)


def make_admin(username="admin", password=ADMIN_PASSWORD):
    """Администратор: is_staff=True и is_superuser=True."""
    return User.objects.create_superuser(username, f"{username}@example.com", password)


def make_author(first_name="Лев", last_name="Толстой", **extra):
    return Author.objects.create(first_name=first_name, last_name=last_name, **extra)


def make_genre(name="Классика", **extra):
    return Genre.objects.create(name=name, **extra)


def make_book(title="Война и мир", author=None, price="1000.00", stock=5, genres=(), **extra):
    """Создаёт книгу; если автор не передан — создаёт нового."""
    book = Book.objects.create(
        title=title,
        author=author or make_author(),
        isbn=str(next(_isbn_counter)),
        price=Decimal(price),
        stock=stock,
        **extra,
    )
    if genres:
        book.genres.set(genres)
    return book


def make_order(user, book=None, quantity=1, address="Екатеринбург, ул. Ленина, 1",
               status=Order.Status.NEW):
    """Заказ с одной позицией. Склад не списывается (создаём записи напрямую)."""
    book = book or make_book()
    order = Order.objects.create(user=user, address=address, status=status)
    OrderItem.objects.create(order=order, book=book, quantity=quantity, price=book.price)
    return order


def api_client(user=None):
    """Клиент REST API; без аргумента — без токена (гость), иначе — от имени пользователя."""
    client = APIClient()
    if user is not None:
        client.force_authenticate(user)
    return client


def client_for(user=None, password=None):
    """Клиент браузера: без аргументов — гость, иначе уже вошедший пользователь."""
    client = Client()
    if user is not None and not client.login(username=user.username, password=password):
        raise AssertionError(f"Не удалось войти под пользователем {user.username}")
    return client
