from decimal import Decimal
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

from store.models import Author, Book, Genre

# Цвета для автоматически создаваемых обложек
COVER_COLORS = [(52, 73, 94), (142, 68, 173), (192, 57, 43), (39, 174, 96), (41, 128, 185), (211, 84, 0)]


def make_cover(index):
    """Рисует простую цветную обложку (PNG), чтобы в демо-данных были картинки."""
    img = Image.new("RGB", (400, 600), COVER_COLORS[index % len(COVER_COLORS)])
    draw = ImageDraw.Draw(img)
    draw.rectangle((30, 30, 370, 570), outline=(255, 255, 255), width=4)
    draw.rectangle((60, 240, 340, 360), fill=(255, 255, 255))
    buffer = BytesIO()
    img.save(buffer, "PNG")
    return ContentFile(buffer.getvalue())


class Command(BaseCommand):
    help = (
        "Заполняет БД демонстрационными данными и создаёт пользователей "
        "admin/admin12345 и user/user12345. Команду можно запускать повторно."
    )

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
                book, created = Book.objects.get_or_create(
                    isbn=isbn,
                    defaults=dict(title=title, author=author, price=Decimal(price),
                                  stock=stock, published_year=year),
                )
                if created:
                    book.genres.set([genres[g] for g in genre_names])
                if not book.cover:
                    book.cover.save(f"book_{book.pk}.png", make_cover(book.pk), save=True)

        self.stdout.write(self.style.SUCCESS("Демо-данные загружены."))
