# 📚 Книжный магазин: сайт + REST API

Учебный проект на **Django** и **Django REST Framework**. Основная услуга — **оформление заказа** на книги.
Состоит из двух частей:

- **Веб-сайт** (HTML): каталог с поиском, регистрация, вход, оформление и отмена заказов, админ-панель.
- **REST API** (JSON) с JWT-авторизацией и Swagger-документацией — для React/Vue и мобильных приложений.

## Быстрый запуск (Docker)

Нужен установленный Docker Desktop.

```bash
git clone https://github.com/zhenyakaternoga/bookstore-api.git
cd bookstore-api
docker compose up --build
```

Дождитесь строки `Listening at: http://0.0.0.0:8000` и откройте:

| Адрес | Что это |
|---|---|
| http://localhost:8000/ | сайт (каталог) |
| http://localhost:8000/admin/ | админ-панель |
| http://localhost:8000/api/docs/ | Swagger (кнопка **Authorize**) |

Демо-пользователи создаются автоматически:

| Логин | Пароль | Роль |
|---|---|---|
| `admin` | `admin12345` | администратор |
| `user` | `user12345` | зарегистрированный пользователь |

Остановка: `Ctrl+C`, затем `docker compose down`. Чтобы **полностью стереть данные** (БД и обложки): `docker compose down -v`.

Необязательно: `cp .env.example .env` и поменяйте пароли и секретный ключ.

## Запуск без Docker

```bash
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_data
python manage.py runserver
python manage.py test                               # тесты
```

Если переменная `POSTGRES_DB` не задана, проект использует SQLite (удобно для тестов). Чтобы работать с локальным PostgreSQL, задайте `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`.

> По умолчанию `DEBUG` выключен. Для разработки: `DJANGO_DEBUG=True python manage.py runserver`.

> Если вы запускали прошлую версию проекта: удалите старый `db.sqlite3` — структура таблиц изменилась.

## Как выполнены требования

| Требование | Где и как |
|---|---|
| **PostgreSQL** | `docker-compose.yml` (сервис `db`), подключение в `config/settings.py` |
| **≥ 3 связанных таблиц** | `store/models.py`: `Author` → `Book` ↔ `Genre`, `User` → `Order` → `OrderItem` → `Book` |
| **Абстрактная модель с `created_at` / `updated_at`** | `TimeStampedModel` в `store/models.py`, от неё наследуются все 5 моделей |
| **Регистрация и авторизация** | `store/forms.py`, `store/web_views.py` (сайт); `/api/auth/...` (JWT) |
| **Гость / пользователь / администратор** | см. таблицу ролей ниже |
| **Основная услуга — оформление заказа** | `store/web_views.py` → `book_detail`, `my_orders`, `cancel_order`; логика заказа и склада в `store/serializers.py` |
| **Доп. функционал: собственный RESTful API** | `store/views.py`, Swagger на `/api/docs/`, JWT, пагинация. Дополнительно — поиск в каталоге |
| **XLSX-отчёт в админ-панели** | `store/reports.py`, страница `/admin/report/` (ссылка на главной админки) |
| **Адаптивность (3 типа устройств)** | Bootstrap 5, сетка 1 / 2 / 4 колонки, `viewport` в `store/templates/store/base.html` |
| **Docker** | `Dockerfile`, `docker-compose.yml`, `docker-entrypoint.sh` |
| **media и стили** | обложки в `MEDIA_ROOT` (`/media/`), CSS в `static/store/css/style.css` |
| **Пароли зашифрованы** | Django хранит PBKDF2-SHA256-хеш с солью, открытого пароля в БД нет |
| **SQL-инъекции** | везде ORM (параметризованные запросы), числовые параметры проверяются |
| **XSS** | автоэкранирование шаблонов Django, фильтр safe для пользовательских данных не используется, HttpOnly-cookie |
| **Комментарии в коде** | docstring и комментарии во всех модулях |
| **≥ 3 коммитов** | `git log --oneline` |

### Роли

| Возможность | Гость | Пользователь | Администратор |
|---|:-:|:-:|:-:|
| Смотреть каталог и страницы книг, искать | ✅ | ✅ | ✅ |
| Регистрация и вход | ✅ | — | — |
| Оформлять и отменять свои заказы, смотреть «Мои заказы» | ❌ | ✅ | ✅ |
| Админ-панель `/admin/` (книги, авторы, заказы, пользователи) | ❌ | ❌ | ✅ |
| XLSX-отчёт | ❌ | ❌ | ✅ |

Администратор — пользователь с флагом `is_staff`. Назначить его можно в админ-панели (галочка «Статус персонала») или командой `python manage.py createsuperuser`.

## XLSX-отчёт

1. Войдите в `/admin/` как `admin`.
2. На главной странице админ-панели нажмите **«Выгрузка данных в XLSX»**.
3. Отметьте таблицы (Авторы, Жанры, Книги, Заказы, Позиции заказа, Пользователи) и поля каждой таблицы.
4. Нажмите **«Скачать XLSX»** — каждая таблица будет на отдельном листе.

Выгружаются только поля из белого списка; хеши паролей выгрузить нельзя.

## REST API

Документация и проба запросов: **/api/docs/**. Сначала получите токен `POST /api/auth/token/`, затем нажмите **Authorize** и вставьте `access`.

| Метод | URL | Описание |
|---|---|---|
| POST | `/api/auth/register/` | регистрация |
| POST | `/api/auth/token/` · `/refresh/` · `/verify/` | JWT |
| GET / PATCH | `/api/auth/me/` | профиль |
| CRUD | `/api/authors/` · `/api/genres/` · `/api/books/` | каталог (запись — только администратор) |
| CRUD | `/api/orders/` | заказы (пользователь видит свои, админ — все) |
| POST | `/api/orders/{id}/cancel/` | отмена заказа |
| PATCH | `/api/orders/{id}/status/` | смена статуса (админ) |

Все списки с пагинацией: `?page=2&page_size=20` (по умолчанию 10, максимум 100). Для `/api/books/` доступны фильтры, поиск и сортировка: `?author=1&genres=2&search=толстой&ordering=-price`.

## Структура проекта

```
config/                настройки, главный urls.py
store/
  models.py            модели и абстрактная TimeStampedModel
  web_views.py         страницы сайта (каталог, заказ, регистрация)
  web_urls.py          адреса сайта
  forms.py             формы
  views.py, urls.py    REST API
  serializers.py       сериализаторы и логика заказа
  permissions.py       права доступа API
  reports.py           выгрузка в XLSX
  admin.py             настройка админ-панели
  templates/           HTML-шаблоны сайта и админ-страниц
  management/commands/seed_data.py   демо-данные
static/                CSS и картинки сайта
tests/                 автотесты (python manage.py test)
Dockerfile, docker-compose.yml, docker-entrypoint.sh
```

## Технологии

Python 3.12, Django 5, DRF, SimpleJWT, drf-spectacular, django-filter, PostgreSQL 16, openpyxl, Pillow, Bootstrap 5, gunicorn, WhiteNoise, Docker.

## Тестирование

```bash
pip install -r requirements.txt
python manage.py test                                  # все автотесты (SQLite, без Docker)
python manage.py test tests.test_security              # один модуль
docker compose run --rm web python manage.py test      # то же в Docker

pip install -r requirements-dev.txt                    # отчёт о покрытии
coverage run manage.py test && coverage report
```

Подробности: [TESTING.md](TESTING.md) (запуск, соответствие заданию, чек-лист ручного
тестирования) и [COVERAGE_REPORT.md](COVERAGE_REPORT.md) (что покрыто и что нет).
