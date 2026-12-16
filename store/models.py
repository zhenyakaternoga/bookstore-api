from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class TimeStampedModel(models.Model):
    """Абстрактная базовая модель с общими полями дат.

    Таблица для неё в БД не создаётся (abstract = True): поля created_at и
    updated_at просто «подмешиваются» во все модели-наследники.
    """

    # Заполняется один раз при создании записи
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    # Обновляется автоматически при каждом сохранении записи
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        abstract = True


class Author(TimeStampedModel):
    first_name = models.CharField("Имя", max_length=100)
    last_name = models.CharField("Фамилия", max_length=100)
    birth_date = models.DateField("Дата рождения", null=True, blank=True)
    bio = models.TextField("Биография", blank=True)

    class Meta:
        verbose_name = "Автор"
        verbose_name_plural = "Авторы"
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Genre(TimeStampedModel):
    name = models.CharField("Название", max_length=100, unique=True)
    description = models.TextField("Описание", blank=True)

    class Meta:
        verbose_name = "Жанр"
        verbose_name_plural = "Жанры"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Book(TimeStampedModel):
    title = models.CharField("Название", max_length=255)
    # Один автор -> много книг
    author = models.ForeignKey(
        Author, on_delete=models.PROTECT, related_name="books", verbose_name="Автор"
    )
    # Много жанров <-> много книг
    genres = models.ManyToManyField(Genre, related_name="books", blank=True, verbose_name="Жанры")
    isbn = models.CharField("ISBN", max_length=13, unique=True)
    description = models.TextField("Описание", blank=True)
    price = models.DecimalField(
        "Цена", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.00"))]
    )
    stock = models.PositiveIntegerField("Остаток на складе", default=0)
    published_year = models.PositiveSmallIntegerField("Год издания", null=True, blank=True)
    # Обложка хранится в папке MEDIA_ROOT/covers/
    cover = models.ImageField("Обложка", upload_to="covers/", blank=True)

    class Meta:
        verbose_name = "Книга"
        verbose_name_plural = "Книги"
        ordering = ["title"]

    def __str__(self):
        return self.title


class Order(TimeStampedModel):
    class Status(models.TextChoices):
        NEW = "new", "Новый"
        PAID = "paid", "Оплачен"
        SHIPPED = "shipped", "Отправлен"
        COMPLETED = "completed", "Выполнен"
        CANCELLED = "cancelled", "Отменён"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name="orders", verbose_name="Покупатель",
    )
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.NEW)
    address = models.CharField("Адрес доставки", max_length=255)

    class Meta:
        verbose_name = "Заказ"
        verbose_name_plural = "Заказы"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Заказ #{self.pk} ({self.user})"

    @property
    def total_price(self):
        return sum((item.price * item.quantity for item in self.items.all()), Decimal("0.00"))


class OrderItem(TimeStampedModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    book = models.ForeignKey(Book, on_delete=models.PROTECT, related_name="order_items")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField("Цена на момент покупки", max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = "Позиция заказа"
        verbose_name_plural = "Позиции заказа"
        constraints = [
            models.UniqueConstraint(fields=["order", "book"], name="unique_book_per_order")
        ]

    def __str__(self):
        return f"{self.book} × {self.quantity}"
