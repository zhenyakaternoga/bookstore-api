"""Тесты моделей: создание, связи, автоматические даты, валидация."""
import time
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from store.models import Author, Book, Genre, Order, OrderItem, TimeStampedModel

from .helpers import make_author, make_book, make_genre, make_order, make_user, User


class ModelCreationTests(TestCase):
    """Все модели создаются и сохраняются в БД."""

    def test_author_is_saved(self):
        author = make_author(bio="Писатель")
        saved = Author.objects.get(pk=author.pk)
        self.assertEqual((saved.first_name, saved.last_name, saved.bio), ("Лев", "Толстой", "Писатель"))
        self.assertEqual(str(saved), "Лев Толстой")

    def test_genre_is_saved(self):
        genre = make_genre("Роман", description="Большая проза")
        self.assertEqual(Genre.objects.get(pk=genre.pk).description, "Большая проза")
        self.assertEqual(str(genre), "Роман")

    def test_book_is_saved(self):
        book = make_book(title="Анна Каренина", price="890.50", stock=7, published_year=1878)
        saved = Book.objects.get(pk=book.pk)
        self.assertEqual(saved.title, "Анна Каренина")
        self.assertEqual(saved.price, Decimal("890.50"))
        self.assertEqual((saved.stock, saved.published_year), (7, 1878))
        self.assertEqual(str(saved), "Анна Каренина")

    def test_book_defaults(self):
        book = Book.objects.create(title="x", author=make_author(), isbn="1234567890123", price=Decimal("1"))
        self.assertEqual(book.stock, 0)
        self.assertIsNone(book.published_year)
        self.assertFalse(book.cover)  # обложка не обязательна

    def test_order_and_item_are_saved(self):
        user = make_user()
        order = make_order(user, quantity=2)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(OrderItem.objects.count(), 1)
        self.assertEqual(order.status, Order.Status.NEW)  # статус по умолчанию
        self.assertEqual(str(order), f"Заказ #{order.pk} (buyer)")
        self.assertEqual(str(order.items.get()), "Война и мир × 2")

    def test_user_is_saved(self):
        user = make_user()
        self.assertTrue(User.objects.filter(pk=user.pk).exists())
        self.assertFalse(user.is_staff)


class ModelRelationTests(TestCase):
    """Связи ForeignKey и ManyToManyField."""

    def test_book_to_author_foreign_key(self):
        author = make_author()
        book = make_book(author=author)
        self.assertEqual(book.author, author)
        self.assertIn(book, author.books.all())  # обратная связь related_name="books"

    def test_one_author_many_books(self):
        author = make_author()
        make_book("Книга 1", author=author)
        make_book("Книга 2", author=author)
        self.assertEqual(author.books.count(), 2)

    def test_many_to_many_books_and_genres(self):
        classic, novel = make_genre("Классика"), make_genre("Роман")
        book1 = make_book("Книга 1", genres=[classic, novel])
        book2 = make_book("Книга 2", genres=[classic])
        self.assertEqual(set(book1.genres.all()), {classic, novel})
        self.assertEqual(set(classic.books.all()), {book1, book2})
        self.assertEqual(list(novel.books.all()), [book1])

    def test_remove_genre_from_book(self):
        genre = make_genre()
        book = make_book(genres=[genre])
        book.genres.remove(genre)
        self.assertEqual(book.genres.count(), 0)
        self.assertTrue(Genre.objects.filter(pk=genre.pk).exists())  # сам жанр остался

    def test_order_belongs_to_user_and_has_items(self):
        user = make_user()
        order = make_order(user)
        self.assertEqual(order.user, user)
        self.assertIn(order, user.orders.all())
        self.assertEqual(order.items.count(), 1)

    def test_item_links_order_and_book(self):
        book = make_book()
        order = make_order(make_user(), book)
        item = order.items.get()
        self.assertEqual((item.order, item.book), (order, book))
        self.assertIn(item, book.order_items.all())

    def test_total_price_sums_all_items(self):
        user = make_user()
        order = Order.objects.create(user=user, address="x")
        OrderItem.objects.create(order=order, book=make_book("A", price="100.00"), quantity=2, price=Decimal("100.00"))
        OrderItem.objects.create(order=order, book=make_book("B", price="50.50"), quantity=1, price=Decimal("50.50"))
        self.assertEqual(order.total_price, Decimal("250.50"))

    def test_total_price_of_empty_order_is_zero(self):
        order = Order.objects.create(user=make_user(), address="x")
        self.assertEqual(order.total_price, Decimal("0.00"))

    def test_deleting_order_deletes_its_items(self):
        order = make_order(make_user())
        order.delete()
        self.assertEqual(OrderItem.objects.count(), 0)

    def test_deleting_user_deletes_orders(self):
        user = make_user()
        make_order(user)
        user.delete()
        self.assertEqual(Order.objects.count(), 0)

    def test_author_with_books_is_protected_from_deletion(self):
        author = make_author()
        make_book(author=author)
        with self.assertRaises(ProtectedError):
            author.delete()

    def test_ordered_book_is_protected_from_deletion(self):
        book = make_book()
        make_order(make_user(), book)
        with self.assertRaises(ProtectedError):
            book.delete()


class TimestampTests(TestCase):
    """Поля created_at / updated_at приходят из абстрактной модели."""

    def make_all(self):
        user = make_user()
        book = make_book()
        order = make_order(user, book)
        return {
            "Author": book.author,
            "Genre": make_genre(),
            "Book": book,
            "Order": order,
            "OrderItem": order.items.get(),
        }

    def test_base_model_is_abstract(self):
        self.assertTrue(TimeStampedModel._meta.abstract)

    def test_all_models_inherit_timestamps(self):
        for model in (Author, Genre, Book, Order, OrderItem):
            with self.subTest(model=model.__name__):
                self.assertTrue(issubclass(model, TimeStampedModel))
                names = [f.name for f in model._meta.fields]
                self.assertIn("created_at", names)
                self.assertIn("updated_at", names)

    def test_dates_filled_automatically_on_create(self):
        now = timezone.now()
        for name, instance in self.make_all().items():
            with self.subTest(model=name):
                self.assertIsNotNone(instance.created_at)
                self.assertIsNotNone(instance.updated_at)
                self.assertTrue(timezone.is_aware(instance.created_at))
                self.assertLess(abs(instance.created_at - now), timedelta(seconds=10))
                self.assertLessEqual(instance.created_at, instance.updated_at)

    def test_created_at_does_not_change_but_updated_at_does(self):
        for name, instance in self.make_all().items():
            with self.subTest(model=name):
                created, updated = instance.created_at, instance.updated_at
                time.sleep(0.02)  # чтобы разница во времени точно была заметна
                instance.save()
                instance.refresh_from_db()
                self.assertEqual(instance.created_at, created)
                self.assertGreater(instance.updated_at, updated)

    def test_dates_are_stored_in_database(self):
        author = make_author()
        stored = Author.objects.get(pk=author.pk)
        self.assertEqual(stored.created_at, author.created_at)


class ModelValidationTests(TestCase):
    """Ограничения, уникальность и валидаторы на уровне моделей."""

    def test_isbn_must_be_unique(self):
        book = make_book()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Book.objects.create(title="Дубль", author=book.author, isbn=book.isbn, price=Decimal("1"))

    def test_genre_name_must_be_unique(self):
        make_genre("Классика")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Genre.objects.create(name="Классика")

    def test_same_book_cannot_be_twice_in_one_order(self):
        book = make_book()
        order = make_order(make_user(), book)
        with self.assertRaises(IntegrityError), transaction.atomic():
            OrderItem.objects.create(order=order, book=book, quantity=1, price=book.price)

    def test_negative_price_is_invalid(self):
        book = Book(title="x", author=make_author(), isbn="1234567890123", price=Decimal("-1"), stock=1)
        with self.assertRaises(ValidationError) as ctx:
            book.full_clean()
        self.assertIn("price", ctx.exception.error_dict)

    def test_negative_stock_is_invalid(self):
        book = Book(title="x", author=make_author(), isbn="1234567890123", price=Decimal("1"), stock=-1)
        with self.assertRaises(ValidationError) as ctx:
            book.full_clean()
        self.assertIn("stock", ctx.exception.error_dict)

    def test_isbn_longer_than_13_is_invalid(self):
        book = Book(title="x", author=make_author(), isbn="1" * 14, price=Decimal("1"), stock=1)
        with self.assertRaises(ValidationError) as ctx:
            book.full_clean()
        self.assertIn("isbn", ctx.exception.error_dict)

    def test_required_fields_cannot_be_blank(self):
        with self.assertRaises(ValidationError) as ctx:
            Author(first_name="", last_name="").full_clean()
        self.assertEqual(set(ctx.exception.error_dict), {"first_name", "last_name"})

    def test_item_quantity_must_be_positive(self):
        order = make_order(make_user())
        item = OrderItem(order=order, book=make_book("Другая"), quantity=0, price=Decimal("1"))
        with self.assertRaises(ValidationError) as ctx:
            item.full_clean()
        self.assertIn("quantity", ctx.exception.error_dict)

    def test_unknown_order_status_is_invalid(self):
        order = Order(user=make_user(), address="x", status="bogus")
        with self.assertRaises(ValidationError) as ctx:
            order.full_clean()
        self.assertIn("status", ctx.exception.error_dict)

    def test_valid_book_passes_validation(self):
        book = Book(title="x", author=make_author(), isbn="1234567890123", price=Decimal("1.00"), stock=0)
        book.full_clean()  # не должно быть исключения
