from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()


class RegistrationForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("email",)


class EmailLoginForm(AuthenticationForm):
    username = AuthenticationForm.base_fields["username"]
    username.label = "Email"
    username.widget.attrs.update({"autofocus": True})
