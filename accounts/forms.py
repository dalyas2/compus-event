from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import User


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    organizer_requested = forms.BooleanField(
        required=False,
        label="عضو هیئت علمی هستم و درخواست دسترسی برگزارکنندگی دارم",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "نام کاربری"
        self.fields["email"].label = "رایانامه"
        self.fields["password1"].label = "گذرواژه"
        self.fields["password2"].label = "تکرار گذرواژه"
        self.fields["password1"].help_text = "گذرواژه‌ای قوی انتخاب کنید."
        self.fields["password2"].help_text = "برای تأیید، گذرواژه را دوباره وارد کنید."
        for field_name in ("username", "email", "password1", "password2"):
            self.fields[field_name].widget.attrs["dir"] = "ltr"
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            else:
                field.widget.attrs["class"] = "form-control"

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.organizer_requested = self.cleaned_data.get(
            "organizer_requested",
            False,
        )
        if commit:
            user.save()
            self.save_m2m()
        return user


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "نام کاربری"
        self.fields["password"].label = "گذرواژه"
        for field_name in ("username", "password"):
            self.fields[field_name].widget.attrs["dir"] = "ltr"
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"


class AdminUserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("role", "is_active")
        labels = {
            "role": "نقش",
            "is_active": "حساب فعال",
        }
        widgets = {
            "role": forms.Select(attrs={"class": "form-select"}),
            "is_active": forms.CheckboxInput(
                attrs={"class": "form-check-input"},
            ),
        }
