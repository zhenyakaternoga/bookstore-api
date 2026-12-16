"""Адреса веб-интерфейса (HTML). Адреса REST API находятся в store/urls.py."""
from django.contrib.auth import views as auth_views
from django.urls import path

from . import web_views
from .forms import LoginForm

urlpatterns = [
    path("", web_views.catalog, name="catalog"),
    path("books/<int:pk>/", web_views.book_detail, name="book_detail"),
    # Имя web_register, чтобы не совпадало с именем "register" в API
    path("register/", web_views.register, name="web_register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="store/login.html",
            authentication_form=LoginForm,
            redirect_authenticated_user=True,
        ),
        name="login",
    ),
    # Выход выполняется POST-запросом (кнопка в меню), так безопаснее
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("orders/", web_views.my_orders, name="my_orders"),
    path("orders/<int:pk>/cancel/", web_views.cancel_order, name="cancel_order"),
]
