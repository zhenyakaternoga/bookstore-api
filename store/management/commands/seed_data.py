from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from store.models import Author, Book, Genre


class Command(BaseCommand):
    help = "Заполняет БД демонстрационными данными и создаёт пользователей admin/admin12345 и user/user12345"

    def handle(self, *args, **options):
        User = get_user_model()
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "admin12345")
        if not User.objects.filter(username="user").exists():
            User.objects.create_user("user", "user@example.com", "user12345")

        genres = {
            name: Genre.objects.get_or_create(name=name)[0]
            for name in ["Классика", "Роман", "Фантастика", "Антиутопия", "Детектив"]
        }

        data = [
            ("Лев", "Толстой", [
                ("Война и мир", "9785170902260", "1450.00", 12, 1869, ["Классика", "Роман"]),
                ("Анна Каренина", "9785170878237", "890.00", 7, 1878, ["Классика", "Роман"]),
            ]),
            ("Фёдор", "Достоевский", [
                ("Преступление и наказание", "9785170906299", "650.00", 15, 1866, ["Классика", "Роман"]),
            ]),
            ("Джордж", "Оруэлл", [
                ("1984", "9785171080916", "520.00", 20, 1949, ["Антиутопия", "Фантастика"]),
            ]),
            ("Агата", "Кристи", [
                ("Убийство в «Восточном экспрессе»", "9785699120451", "480.00", 9, 1934, ["Детектив"]),
            ]),
        ]

        for first, last, books in data:
            author, _ = Author.objects.get_or_create(first_name=first, last_name=last)
            for title, isbn, price, stock, year, genre_names in books:
                book, _ = Book.objects.get_or_create(
                    isbn=isbn,
                    defaults=dict(title=title, author=author, price=Decimal(price),
                                  stock=stock, published_year=year),
                )
                book.genres.set([genres[g] for g in genre_names])

        self.stdout.write(self.style.SUCCESS("Демо-данные загружены."))
