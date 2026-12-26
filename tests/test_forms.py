"""Тесты форм: регистрация, вход, оформление заказа."""
from django.test import TestCase

from store.forms import LoginForm, OrderForm, RegisterForm

from .helpers import USER_PASSWORD, make_book, make_user, User


class RegisterFormTests(TestCase):
    def data(self, **override):
        data = {
            "username": "newuser",
            "email": "new@example.com",
            "password1": "Str0ngPass!42",
            "password2": "Str0ngPass!42",
        }
        data.update(override)
        return data

    def test_valid_data(self):
        form = RegisterForm(self.data())
        self.assertTrue(form.is_valid(), form.errors)

    def test_save_creates_user_with_hashed_password(self):
        user = RegisterForm(self.data()).save()
        self.assertNotEqual(user.password, "Str0ngPass!42")
        self.assertTrue(user.password.startswith("pbkdf2_"))
        self.assertTrue(user.check_password("Str0ngPass!42"))
        self.assertFalse(user.is_staff)  # через форму администратора не создать

    def test_passwords_must_match(self):
        form = RegisterForm(self.data(password2="Other!Pass99"))
        self.assertFalse(form.is_valid())
        self.assertIn("password2", form.errors)

    def test_duplicate_username(self):
        make_user("newuser")
        form = RegisterForm(self.data())
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_invalid_email(self):
        form = RegisterForm(self.data(email="not-an-email"))
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_email_is_required(self):
        form = RegisterForm(self.data(email=""))
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_username_is_required(self):
        form = RegisterForm(self.data(username=""))
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_username_with_forbidden_characters(self):
        form = RegisterForm(self.data(username="<script>alert(1)</script>"))
        self.assertFalse(form.is_valid())
        self.assertIn("username", form.errors)

    def test_weak_passwords_are_rejected(self):
        for password in ("12345678", "password", "short1"):
            with self.subTest(password=password):
                form = RegisterForm(self.data(password1=password, password2=password))
                self.assertFalse(form.is_valid())
                # в разных версиях Django ошибка пароля привязана к password1 или password2
                self.assertTrue({"password1", "password2"} & set(form.errors))

    def test_empty_form_has_errors_for_every_field(self):
        form = RegisterForm({})
        self.assertFalse(form.is_valid())
        self.assertEqual(set(form.errors), {"username", "email", "password1", "password2"})

    def test_fields_have_bootstrap_class(self):
        for name, field in RegisterForm().fields.items():
            with self.subTest(field=name):
                self.assertIn("form-control", field.widget.attrs["class"])

    def test_errors_are_shown_on_page(self):
        response = self.client.post("/register/", self.data(password2="different"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "text-danger")  # блок с текстом ошибки
        self.assertFalse(User.objects.filter(username="newuser").exists())


class LoginFormTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_valid_credentials(self):
        form = LoginForm(data={"username": "buyer", "password": USER_PASSWORD})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.get_user(), self.user)

    def test_wrong_password(self):
        form = LoginForm(data={"username": "buyer", "password": "wrong-password"})
        self.assertFalse(form.is_valid())
        self.assertTrue(form.non_field_errors())

    def test_unknown_user(self):
        form = LoginForm(data={"username": "ghost", "password": USER_PASSWORD})
        self.assertFalse(form.is_valid())

    def test_inactive_user_cannot_log_in(self):
        make_user("sleepy", is_active=False)
        form = LoginForm(data={"username": "sleepy", "password": USER_PASSWORD})
        self.assertFalse(form.is_valid())

    def test_empty_fields(self):
        form = LoginForm(data={"username": "", "password": ""})
        self.assertFalse(form.is_valid())
        self.assertEqual(set(form.errors), {"username", "password"})

    def test_error_is_shown_on_login_page(self):
        response = self.client.post("/login/", {"username": "buyer", "password": "wrong-password"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alert-danger")
        self.assertNotIn("_auth_user_id", self.client.session)


class OrderFormTests(TestCase):
    def test_valid_data(self):
        form = OrderForm({"quantity": 2, "address": "Екатеринбург, ул. Ленина, 1"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["quantity"], 2)

    def test_quantity_defaults_to_one_in_form(self):
        self.assertEqual(OrderForm().fields["quantity"].initial, 1)

    def test_invalid_quantities(self):
        for value in ("0", "-3", "abc", "", "101", "1.5"):
            with self.subTest(quantity=value):
                form = OrderForm({"quantity": value, "address": "x"})
                self.assertFalse(form.is_valid())
                self.assertIn("quantity", form.errors)

    def test_address_is_required(self):
        form = OrderForm({"quantity": 1, "address": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("address", form.errors)

    def test_address_length_limit(self):
        self.assertTrue(OrderForm({"quantity": 1, "address": "a" * 255}).is_valid())
        form = OrderForm({"quantity": 1, "address": "a" * 256})
        self.assertFalse(form.is_valid())
        self.assertIn("address", form.errors)

    def test_null_character_in_address_is_rejected(self):
        form = OrderForm({"quantity": 1, "address": "улица\x00"})
        self.assertFalse(form.is_valid())

    def test_errors_are_shown_on_book_page(self):
        user = make_user()
        book = make_book()
        self.client.login(username=user.username, password=USER_PASSWORD)
        response = self.client.post(f"/books/{book.pk}/", {"quantity": 0, "address": ""})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "text-danger")
        self.assertEqual(user.orders.count(), 0)
