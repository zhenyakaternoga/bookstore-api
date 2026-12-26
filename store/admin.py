from django.contrib import admin

from .models import Author, Book, Genre, Order, OrderItem

# Заголовки и главная страница админ-панели (со ссылкой на XLSX-отчёт)
admin.site.site_header = "Книжный магазин — администрирование"
admin.site.site_title = "Книжный магазин"
admin.site.index_template = "admin/custom_index.html"


@admin.register(Author)
class AuthorAdmin(admin.ModelAdmin):
    list_display = ("last_name", "first_name", "birth_date", "updated_at")
    search_fields = ("last_name", "first_name")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Genre)
class GenreAdmin(admin.ModelAdmin):
    search_fields = ("name",)
    readonly_fields = ("created_at", "updated_at")


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "price", "stock", "published_year", "updated_at")
    list_select_related = ("author",)  # одним запросом с книгами — без проблемы N+1
    list_filter = ("genres", "published_year")
    search_fields = ("title", "isbn")
    filter_horizontal = ("genres",)
    readonly_fields = ("created_at", "updated_at")


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "status", "created_at", "updated_at")
    list_select_related = ("user",)  # без проблемы N+1 в списке заказов
    list_filter = ("status",)
    inlines = [OrderItemInline]
    readonly_fields = ("created_at", "updated_at")
