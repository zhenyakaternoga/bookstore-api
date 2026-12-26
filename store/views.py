from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import ProtectedError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Author, Book, Genre, Order
from .permissions import IsAdminOrReadOnly, IsOwnerOrAdmin
from .serializers import (
    AuthorSerializer,
    BookSerializer,
    GenreSerializer,
    OrderSerializer,
    OrderStatusSerializer,
    RegisterSerializer,
    UserSerializer,
    restore_stock,
)

User = get_user_model()


class ProtectedDeleteMixin:
    """Возвращает 409 вместо ошибки 500, если объект нельзя удалить:
    на него ссылаются другие записи (например, у автора есть книги)."""

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response(
                {"detail": "Объект нельзя удалить: на него ссылаются другие записи."},
                status=status.HTTP_409_CONFLICT,
            )


@extend_schema(tags=["Аутентификация"], summary="Регистрация нового пользователя")
class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = (permissions.AllowAny,)
    authentication_classes = ()


@extend_schema(tags=["Аутентификация"], summary="Профиль текущего пользователя")
class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "put"]

    def get_object(self):
        return self.request.user


@extend_schema_view(
    list=extend_schema(summary="Список авторов"),
    retrieve=extend_schema(summary="Автор по id"),
    create=extend_schema(summary="Создать автора (admin)"),
    update=extend_schema(summary="Обновить автора (admin)"),
    partial_update=extend_schema(summary="Частично обновить автора (admin)"),
    destroy=extend_schema(summary="Удалить автора (admin)"),
)
@extend_schema(tags=["Авторы"])
class AuthorViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Author.objects.prefetch_related("books")
    serializer_class = AuthorSerializer
    permission_classes = (IsAdminOrReadOnly,)
    search_fields = ("first_name", "last_name")
    ordering_fields = ("last_name", "birth_date")


@extend_schema_view(
    list=extend_schema(summary="Список жанров"),
    retrieve=extend_schema(summary="Жанр по id"),
    create=extend_schema(summary="Создать жанр (admin)"),
    update=extend_schema(summary="Обновить жанр (admin)"),
    partial_update=extend_schema(summary="Частично обновить жанр (admin)"),
    destroy=extend_schema(summary="Удалить жанр (admin)"),
)
@extend_schema(tags=["Жанры"])
class GenreViewSet(viewsets.ModelViewSet):
    queryset = Genre.objects.all()
    serializer_class = GenreSerializer
    permission_classes = (IsAdminOrReadOnly,)
    search_fields = ("name",)


@extend_schema_view(
    list=extend_schema(summary="Список книг (фильтры: author, genres, published_year; поиск; сортировка)"),
    retrieve=extend_schema(summary="Книга по id"),
    create=extend_schema(summary="Создать книгу (admin)"),
    update=extend_schema(summary="Обновить книгу (admin)"),
    partial_update=extend_schema(summary="Частично обновить книгу (admin)"),
    destroy=extend_schema(summary="Удалить книгу (admin)"),
)
@extend_schema(tags=["Книги"])
class BookViewSet(ProtectedDeleteMixin, viewsets.ModelViewSet):
    queryset = Book.objects.select_related("author").prefetch_related("genres", "author__books")
    serializer_class = BookSerializer
    permission_classes = (IsAdminOrReadOnly,)
    filterset_fields = ("author", "genres", "published_year")
    search_fields = ("title", "isbn", "author__last_name", "description")
    ordering_fields = ("title", "price", "published_year", "created_at")


@extend_schema_view(
    list=extend_schema(summary="Мои заказы (admin видит все)"),
    retrieve=extend_schema(summary="Заказ по id"),
    create=extend_schema(summary="Оформить заказ"),
    update=extend_schema(summary="Изменить заказ (только статус «new»)"),
    partial_update=extend_schema(summary="Частично изменить заказ (только статус «new»)"),
    destroy=extend_schema(summary="Удалить заказ (остаток книг возвращается на склад)"),
)
@extend_schema(tags=["Заказы"])
class OrderViewSet(viewsets.ModelViewSet):
    serializer_class = OrderSerializer
    permission_classes = (permissions.IsAuthenticated, IsOwnerOrAdmin)
    filterset_fields = ("status",)
    ordering_fields = ("created_at",)

    def get_queryset(self):
        qs = Order.objects.select_related("user").prefetch_related("items__book")
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        if self.request.user.is_staff:
            return qs
        return qs.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @transaction.atomic
    def perform_destroy(self, instance):
        if instance.status in (Order.Status.NEW, Order.Status.PAID):
            restore_stock(instance)
        instance.delete()

    @extend_schema(summary="Отменить заказ", request=None, responses=OrderSerializer)
    @action(detail=True, methods=["post"])
    @transaction.atomic
    def cancel(self, request, pk=None):
        order = self.get_object()
        if order.status not in (Order.Status.NEW, Order.Status.PAID):
            return Response(
                {"detail": "Этот заказ уже нельзя отменить."}, status=status.HTTP_400_BAD_REQUEST
            )
        restore_stock(order)
        order.status = Order.Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return Response(OrderSerializer(order).data)

    @extend_schema(summary="Сменить статус заказа (admin)", request=OrderStatusSerializer,
                   responses=OrderSerializer)
    @action(detail=True, methods=["patch"], url_path="status",
            permission_classes=[permissions.IsAdminUser])
    def set_status(self, request, pk=None):
        order = self.get_object()
        serializer = OrderStatusSerializer(order, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(OrderSerializer(order).data)
