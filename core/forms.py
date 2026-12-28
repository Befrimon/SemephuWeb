from django import forms
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm

from .models import User


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Почта или имя пользователя"
        self.fields["username"].max_length = 254
        self.fields["username"].widget.attrs["maxlength"] = 254


class RegisterForm(BaseUserCreationForm):
    email = forms.EmailField(label="Электронная почта")

    class Meta:
        model = User
        fields = ("user_name", "email")
        help_texts = {"user_name": "Имя или псевдоним для таблицы результатов."}

    def clean_user_name(self):
        name = self.cleaned_data["user_name"]
        if "@" in name:
            raise forms.ValidationError("Используйте псевдоним без адреса почты.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if (
            User.objects.filter(email__iexact=email).exists()
            or User.objects.filter(user_name__iexact=email).exists()
        ):
            raise forms.ValidationError("Этот адрес уже используется.")
        return email
