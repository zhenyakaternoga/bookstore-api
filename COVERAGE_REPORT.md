# Отчёт о покрытии тестами

Числовой процент не указан: тесты не запускались в среде разработки. Получите точные цифры:
`coverage run manage.py test && coverage report -m`.

| Модуль | Статус | Чем покрыт / причина |
|---|---|---|
| `store/models.py` | Покрыт | `test_models.py`, `test_order_flow.py` |
| `store/forms.py` | Покрыт | `test_forms.py` |
| `store/web_views.py` | Покрыт | `test_views.py`, `test_permissions.py`, `test_search.py`, `test_errors.py` |
| `store/views.py` (API) | Покрыт | `test_api.py`, `test_permissions.py` |
| `store/serializers.py` | Покрыт | `test_api.py`, `test_order_flow.py` |
| `store/permissions.py` | Покрыт | `test_permissions.py` |
| `store/reports.py` | Покрыт | `test_report.py` |
| `store/management/commands/seed_data.py` | Покрыт | `test_seed.py` |
| `store/admin.py` | Частично | N+1 и отчёт проверены; визуальные настройки админки не тестируются |
| `store/urls.py`, `config/urls.py` | Покрыты косвенно | через запросы во всех тестах |
| `config/settings.py` | Частично | DEBUG, БД, защитные параметры — `test_settings.py`; остальное — конфигурация |
| `store/templates/*` | Частично | рендер и экранирование; внешний вид не проверяется |
| `config/wsgi.py`, `config/asgi.py`, `manage.py` | Не покрыты | шаблонный код Django |
| Docker (контейнеры, PostgreSQL) | Не покрыт автотестами | нужен запуск Docker; проверяется вручную, текст файлов — `test_settings.py` |
| CSS, адаптивность, CDN Bootstrap | Не покрыты | визуальные проверки — только вручную (`TESTING.md`) |
| Кнопка Authorize в Swagger | Не покрыта | это UI; тестируется схема OpenAPI (`jwtAuth`) |
