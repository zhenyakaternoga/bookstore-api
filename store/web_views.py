"""Веб-интерфейс магазина (HTML-страницы): каталог, регистрация, оформление заказа.

Роли:
  * гость — видит каталог и страницы книг, но не может заказывать;
  * зарегистрированный пользователь — оформляет и отменяет свои заказы;
  * администратор — дополнительно заходит в админ-панель /admin/.
"""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from rest_framework.exceptions import ValidationError

from .forms import OrderForm, RegisterForm
from .models import Book, Genre, Order
from .serializers import OrderSerializer, restore_stock


def _flatten(detail):
    """Превращает вложенные ошибки DRF в одну строку для показа пользователю."""
    if isinstance(detail, dict):
        return " ".join(_flatten(v) for v in detail.values())
    if isinstance(detail, (list, tuple)):
        return " ".join(_flatten(v) for v in detail)
    return str(detail)


def catalog(request):
    """Каталог книг с поиском, фильтром по жанру и пагинацией. Доступен гостям."""
    books = Book.objects.select_related("author").prefetch_related("genres")

    # Символ NUL (\x00) PostgreSQL не принимает — убираем его, чтобы поиск не падал с ошибкой 500
    q = request.GET.get("q", "").replace("\x00", "").strip()
    genre_id = request.GET.get("genre", "")

    if q:
        # ORM передаёт значение как параметр запроса, а не вставляет его в SQL-текст,
        # поэтому SQL-инъекция через строку поиска невозможна.
        books = books.filter(
            Q(title__icontains=q)
            | Q(author__last_name__icontains=q)
            | Q(author__first_name__icontains=q)
            | Q(isbn__icontains=q)
        )
    if genre_id.isdigit():  # принимаем только число
        books = books.filter(genres__id=int(genre_id))

    page = Paginator(books, 8).get_page(request.GET.get("page"))
    # Параметры поиска сохраняются в ссылках пагинации
    querystring = urlencode({k: v for k, v in (("q", q), ("genre", genre_id)) if v})

    return render(request, "store/catalog.html", {
        "page": page,
        "genres": Genre.objects.all(),
        "q": q,
        "genre_id": genre_id,
        "querystring": querystring,
    })


def book_detail(request, pk):
    """Страница книги. Зарегистрированный пользователь может оформить заказ."""
    book = get_object_or_404(
        Book.objects.select_related("author").prefetch_related("genres"), pk=pk
    )
    error = None
    form = OrderForm()

    if request.method == "POST":
        # Гость заказывать не может — отправляем на страницу входа
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        form = OrderForm(request.POST)
        if form.is_valid():
            # Переиспользуем сериализатор API: там уже есть проверка остатков и списание со склада
            serializer = OrderSerializer(data={
                "address": form.cleaned_data["address"],
                "items": [{"book_id": book.pk, "quantity": form.cleaned_data["quantity"]}],
            })
            try:
                serializer.is_valid(raise_exception=True)
                serializer.save(user=request.user)
            except ValidationError as exc:
                error = _flatten(exc.detail)
            else:
                messages.success(request, "Заказ оформлен!")
                return redirect("my_orders")

    return render(request, "store/book_detail.html", {"book": book, "form": form, "error": error})


def register(request):
    """Регистрация нового пользователя (после неё вход выполняется автоматически)."""
    if request.user.is_authenticated:
        return redirect("catalog")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()  # пароль хешируется внутри формы
            login(request, user)
            messages.success(request, "Добро пожаловать! Регистрация прошла успешно.")
            return redirect("catalog")
    else:
        form = RegisterForm()
    return render(request, "store/register.html", {"form": form})


@login_required
def my_orders(request):
    """Список заказов текущего пользователя (чужие заказы увидеть нельзя)."""
    orders = Order.objects.filter(user=request.user).prefetch_related("items__book")
    page = Paginator(orders, 5).get_page(request.GET.get("page"))
    return render(request, "store/orders.html", {"page": page, "querystring": ""})


@login_required
@require_POST
def cancel_order(request, pk):
    """Отмена своего заказа: книги возвращаются на склад."""
    with transaction.atomic():
        # Фильтр user=request.user — нельзя отменить чужой заказ
        order = get_object_or_404(Order.objects.select_for_update(), pk=pk, user=request.user)
        if order.status in (Order.Status.NEW, Order.Status.PAID):
            restore_stock(order)
            order.status = Order.Status.CANCELLED
            order.save()
            messages.success(request, f"Заказ №{order.pk} отменён.")
        else:
            messages.error(request, "Этот заказ уже нельзя отменить.")
    return redirect("my_orders")
