from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
    TokenVerifyView,
)
from store.reports import report_view

urlpatterns = [
    # XLSX-отчёт: стоит ДО admin/, иначе адрес перехватит сама админка.
    # admin_view пускает только сотрудников и добавляет CSRF-защиту.
    path("admin/report/", admin.site.admin_view(report_view), name="admin_report"),
    path("admin/", admin.site.urls),
    # JWT
    path("api/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/auth/token/verify/", TokenVerifyView.as_view(), name="token_verify"),
    # REST API
    path("api/", include("store.urls")),
    # Документация
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
    # Загруженные файлы (обложки книг). Для учебного проекта раздаём средствами Django.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    # Веб-интерфейс (каталог, вход, заказы) — главная страница сайта
    path("", include("store.web_urls")),
]
