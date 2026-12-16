from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.db.models import F
from rest_framework import serializers

from .models import Author, Book, Genre, Order, OrderItem

User = get_user_model()


# ---------- Пользователи ----------
class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])

    class Meta:
        model = User
        fields = ("id", "username", "email", "password", "first_name", "last_name")

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("id", "username", "email", "first_name", "last_name", "is_staff")
        read_only_fields = ("id", "username", "is_staff")


# ---------- Каталог ----------
class AuthorSerializer(serializers.ModelSerializer):
    books_count = serializers.IntegerField(source="books.count", read_only=True)

    class Meta:
        model = Author
        fields = ("id", "first_name", "last_name", "birth_date", "bio", "books_count")


class GenreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Genre
        fields = ("id", "name", "description")


class BookSerializer(serializers.ModelSerializer):
    # Запись — по id, чтение — вложенные объекты (удобно фронтенду)
    author = AuthorSerializer(read_only=True)
    author_id = serializers.PrimaryKeyRelatedField(
        queryset=Author.objects.all(), source="author", write_only=True
    )
    genres = GenreSerializer(many=True, read_only=True)
    genre_ids = serializers.PrimaryKeyRelatedField(
        queryset=Genre.objects.all(), source="genres", many=True, write_only=True, required=False
    )

    # Обложка в API только для чтения (загружается через админ-панель)
    cover = serializers.ImageField(read_only=True)

    class Meta:
        model = Book
        fields = (
            "id", "title", "author", "author_id", "genres", "genre_ids", "isbn",
            "description", "price", "stock", "published_year", "cover",
            "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")


# ---------- Заказы ----------
class OrderItemSerializer(serializers.ModelSerializer):
    book_id = serializers.PrimaryKeyRelatedField(
        queryset=Book.objects.all(), source="book", write_only=True
    )
    book = serializers.StringRelatedField(read_only=True)

    class Meta:
        model = OrderItem
        fields = ("id", "book", "book_id", "quantity", "price")
        read_only_fields = ("id", "price")


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True)
    user = serializers.StringRelatedField(read_only=True)
    total_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Order
        fields = ("id", "user", "status", "address", "items", "total_price", "created_at", "updated_at")
        read_only_fields = ("id", "user", "status", "created_at", "updated_at")

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("Заказ должен содержать хотя бы одну книгу.")
        book_ids = [i["book"].id for i in items]
        if len(book_ids) != len(set(book_ids)):
            raise serializers.ValidationError("Одна и та же книга указана несколько раз.")
        return items

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items")
        order = Order.objects.create(**validated_data)
        self._add_items(order, items)
        return order

    @transaction.atomic
    def update(self, instance, validated_data):
        if instance.status != Order.Status.NEW:
            raise serializers.ValidationError("Изменять можно только заказ в статусе «Новый».")
        items = validated_data.pop("items", None)
        instance.address = validated_data.get("address", instance.address)
        instance.save()
        if items is not None:
            restore_stock(instance)
            instance.items.all().delete()
            self._add_items(instance, items)
        return instance

    @staticmethod
    def _add_items(order, items):
        for item in items:
            # блокируем строку книги, чтобы избежать гонки при списании остатка
            book = Book.objects.select_for_update().get(pk=item["book"].pk)
            if book.stock < item["quantity"]:
                raise serializers.ValidationError(
                    {"items": f"Недостаточно экземпляров «{book.title}» (в наличии: {book.stock})."}
                )
            Book.objects.filter(pk=book.pk).update(stock=F("stock") - item["quantity"])
            OrderItem.objects.create(order=order, book=book, quantity=item["quantity"], price=book.price)


class OrderStatusSerializer(serializers.ModelSerializer):
    """Смена статуса заказа администратором."""

    class Meta:
        model = Order
        fields = ("status",)


def restore_stock(order):
    for item in order.items.all():
        Book.objects.filter(pk=item.book_id).update(stock=F("stock") + item.quantity)
