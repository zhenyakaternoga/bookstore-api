"""Формы веб-интерфейса. Django сам проверяет и очищает введённые данные."""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


class BootstrapMixin:
    """Добавляет всем полям формы CSS-класс Bootstrap (для красивого отображения)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault("class", "form-control")


class LoginForm(BootstrapMixin, AuthenticationForm):
    """Форма входа."""


class RegisterForm(BootstrapMixin, UserCreationForm):
    """Форма регистрации. Пароль сохраняется в БД только в виде хеша."""

    email = forms.EmailField(label="Email")

    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username", "email")


class OrderForm(BootstrapMixin, forms.Form):
    """Форма оформления заказа на одну книгу."""

    quantity = forms.IntegerField(label="Количество", min_value=1, max_value=100, initial=1)
    address = forms.CharField(label="Адрес доставки", max_length=255)
