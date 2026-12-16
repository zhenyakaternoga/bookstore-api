"""Выгрузка данных из БД в XLSX для администратора.

Администратор выбирает, из каких таблиц и какие поля попадут в отчёт.
Каждая выбранная таблица выгружается на отдельный лист Excel.
"""
from datetime import datetime

from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.template.response import TemplateResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from .models import Author, Book, Genre, Order, OrderItem

# Поля, которые нельзя выгружать никогда (хеши паролей)
EXCLUDED_FIELDS = {"password"}

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def get_registry():
    """Белый список таблиц и полей, доступных для выгрузки.

    Ключ — «приложение.модель» (например, store.book). Всё, чего нет в этом
    списке, выгрузить нельзя, даже если подделать запрос.
    """
    registry = {}
    for model in (Author, Genre, Book, Order, OrderItem, get_user_model()):
        fields = [
            # attname у внешнего ключа — это имя столбца в БД (например, author_id)
            (f.attname, str(f.verbose_name))
            for f in model._meta.concrete_fields
            if f.name not in EXCLUDED_FIELDS
        ]
        registry[model._meta.label_lower] = {
            "model": model,
            "title": str(model._meta.verbose_name_plural).capitalize(),
            "fields": fields,
        }
    return registry


def _clean(value):
    """Подготавливает значение ячейки для Excel."""
    if isinstance(value, datetime) and timezone.is_aware(value):
        return timezone.make_naive(value)  # Excel не поддерживает часовые пояса
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
        # Защита от «формульной инъекции»: текст, начинающийся с = + - @,
        # Excel мог бы выполнить как формулу
        if value[:1] in ("=", "+", "-", "@"):
            value = "'" + value
    return value


def build_workbook(registry, selection):
    """selection: {'store.book': ['id', 'title'], ...} -> готовая книга Excel."""
    workbook = Workbook()
    workbook.remove(workbook.active)  # убираем пустой лист по умолчанию
    for key, attnames in selection.items():
        entry = registry[key]
        sheet = workbook.create_sheet(title=entry["title"][:31])  # в Excel имя листа ≤ 31 символа
        labels = dict(entry["fields"])
        sheet.append([labels[name] for name in attnames])  # строка заголовков
        rows = entry["model"].objects.order_by("pk").values_list(*attnames).iterator()
        for row in rows:
            sheet.append([_clean(value) for value in row])
    return workbook


def report_view(request):
    """Страница в админ-панели: выбор таблиц и полей + скачивание xlsx.

    Доступна только сотрудникам (обёртка admin.site.admin_view в config/urls.py).
    """
    registry = get_registry()

    if request.method == "POST":
        chosen_models = request.POST.getlist("models")
        selection = {}
        for key, entry in registry.items():
            if key not in chosen_models:
                continue
            # Берём только поля из белого списка — остальное игнорируем
            requested = set(request.POST.getlist(f"fields_{key}"))
            attnames = [name for name, _ in entry["fields"] if name in requested]
            if attnames:
                selection[key] = attnames

        if selection:
            workbook = build_workbook(registry, selection)
            filename = f"report_{timezone.localdate():%Y-%m-%d}.xlsx"
            response = HttpResponse(content_type=XLSX_CONTENT_TYPE)
            response["Content-Disposition"] = f'attachment; filename="{filename}"'
            workbook.save(response)
            return response
        messages.error(request, "Выберите хотя бы одну таблицу и хотя бы одно поле.")

    context = {
        **admin.site.each_context(request),  # шапка и меню админ-панели
        "title": "Выгрузка отчёта в XLSX",
        "registry": registry,
    }
    return TemplateResponse(request, "admin/report.html", context)
