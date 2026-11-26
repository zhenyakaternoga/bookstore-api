# 📚 Bookstore API

RESTful API для книжного магазина на **Django REST Framework** (вариант №8).
Готово к интеграции с фронтендом (React / Vue.js) и мобильными приложениями: JSON, JWT, CORS, пагинация, OpenAPI-схема.

## Возможности

| Требование | Реализация |
|---|---|
| CRUD | `ModelViewSet` для авторов, жанров, книг и заказов (GET / POST / PUT / PATCH / DELETE) |
| ≥ 3 связанных таблиц | `Author` → `Book` ↔ `Genre` (M2M), `User` → `Order` → `OrderItem` → `Book` |
| JWT-аутентификация (обязательная) | `djangorestframework-simplejwt`, по умолчанию `IsAuthenticated` для всех эндпоинтов |
| Пагинация всех списков | `PageNumberPagination`: `?page=2&page_size=20` (по умолчанию 10, максимум 100) |
| Swagger | `drf-spectacular`, `/api/docs/` |
| Кнопка **Authorize** в Swagger | схема безопасности `jwtAuth` (Bearer), токен сохраняется между перезагрузками |

Дополнительно: поиск, фильтрация и сортировка, контроль остатков на складе при заказе, роли (покупатель / администратор), CORS, тесты, команда загрузки демо-данных.

## Схема БД

```
Author 1 ──< Book >──< Genre
               │
               ^
User 1 ──< Order 1 ──< OrderItem
```

- **Author** — автор (имя, фамилия, дата рождения, биография)
- **Genre** — жанр
- **Book** — книга (автор FK, жанры M2M, ISBN, цена, остаток, год издания)
- **Order** — заказ пользователя (статус, адрес доставки)
- **OrderItem** — позиция заказа (книга, количество, цена на момент покупки)

## Быстрый старт

```bash
git clone https://github.com/<your-username>/bookstore-api.git
cd bookstore-api
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_data        # демо-данные + пользователи admin и user
python manage.py runserver
```

Откройте **http://127.0.0.1:8000/api/docs/**

Демо-пользователи (создаются командой `seed_data`):

| Логин | Пароль | Роль |
|---|---|---|
| `admin` | `admin12345` | администратор (полный CRUD каталога, все заказы) |
| `user` | `user12345` | покупатель (чтение каталога, свои заказы) |

## Авторизация в Swagger

1. Раскройте `POST /api/auth/token/` → **Try it out** → введите `{"username": "admin", "password": "admin12345"}` → **Execute**.
2. Скопируйте значение поля `access` из ответа.
3. Нажмите кнопку **Authorize** 🔒 вверху страницы, вставьте токен (без слова `Bearer`) → **Authorize**.
4. Теперь все запросы из Swagger отправляются с заголовком `Authorization: Bearer <token>`.

## Эндпоинты

### Аутентификация
| Метод | URL | Описание |
|---|---|---|
| POST | `/api/auth/register/` | Регистрация (без токена) |
| POST | `/api/auth/token/` | Получить пару `access` / `refresh` |
| POST | `/api/auth/token/refresh/` | Обновить `access` |
| POST | `/api/auth/token/verify/` | Проверить токен |
| GET / PATCH | `/api/auth/me/` | Профиль текущего пользователя |

### Каталог (чтение — любой авторизованный, запись — администратор)
| Метод | URL |
|---|---|
| GET, POST | `/api/authors/` · `/api/genres/` · `/api/books/` |
| GET, PUT, PATCH, DELETE | `/api/authors/{id}/` · `/api/genres/{id}/` · `/api/books/{id}/` |

Параметры для `/api/books/`:
- фильтры: `?author=1&genres=2&published_year=1869`
- поиск: `?search=толстой`
- сортировка: `?ordering=-price`
- пагинация: `?page=2&page_size=5`

### Заказы (покупатель видит только свои, администратор — все)
| Метод | URL | Описание |
|---|---|---|
| GET, POST | `/api/orders/` | Список / оформить заказ |
| GET, PUT, PATCH, DELETE | `/api/orders/{id}/` | Изменять можно только заказ в статусе `new` |
| POST | `/api/orders/{id}/cancel/` | Отменить заказ (книги возвращаются на склад) |
| PATCH | `/api/orders/{id}/status/` | Сменить статус (только администратор) |

## Примеры запросов

```bash
# Получить токен
curl -X POST http://127.0.0.1:8000/api/auth/token/ \
  -H "Content-Type: application/json" \
  -d '{"username": "user", "password": "user12345"}'

# Список книг (с пагинацией)
curl http://127.0.0.1:8000/api/books/?page=1 \
  -H "Authorization: Bearer <access>"

# Оформить заказ
curl -X POST http://127.0.0.1:8000/api/orders/ \
  -H "Authorization: Bearer <access>" \
  -H "Content-Type: application/json" \
  -d '{"address": "г. Екатеринбург, ул. Ленина, 1", "items": [{"book_id": 1, "quantity": 2}]}'
```

Формат спискового ответа:

```json
{
  "count": 6,
  "next": "http://127.0.0.1:8000/api/books/?page=2",
  "previous": null,
  "results": [ { "id": 1, "title": "1984", "author": { "...": "..." }, "genres": [ ] } ]
}
```

## Интеграция с фронтендом

```js
// axios: подставляем JWT в каждый запрос
const api = axios.create({ baseURL: "http://127.0.0.1:8000/api/" });
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
```

CORS по умолчанию разрешён для `http://localhost:3000` (React) и `http://localhost:5173` (Vite / Vue); в режиме `DEBUG` — для всех источников. Список задаётся переменной окружения `CORS_ALLOWED_ORIGINS`.

## Тесты

```bash
python manage.py test
```

## Переменные окружения

| Переменная | По умолчанию |
|---|---|
| `DJANGO_SECRET_KEY` | dev-ключ (обязательно замените в продакшене) |
| `DJANGO_DEBUG` | `True` |
| `DJANGO_ALLOWED_HOSTS` | `*` |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000,http://localhost:5173` |

## Технологии

Python 3.10+, Django 5, Django REST Framework, SimpleJWT, drf-spectacular (Swagger UI / ReDoc), django-filter, django-cors-headers, SQLite.
