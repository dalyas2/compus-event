from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserCreationForm,
)

from .models import User


def _clean_unique_email(email, user=None):
    """Reject an email already used by another account; password reset needs this."""
    others = User.objects.filter(email__iexact=email)
    if user is not None and user.pk:
        others = others.exclude(pk=user.pk)
    if others.exists():
        raise forms.ValidationError("این رایانامه پیش‌تر ثبت شده است.")
    return email


def _style_password_fields(form):
    for field in form.fields.values():
        field.widget.attrs.update({"class": "form-control", "dir": "ltr"})


class SignUpForm(UserCreationForm):
    email = forms.EmailField(required=True)
    organizer_requested = forms.BooleanField(
        required=False,
        label="عضو هیئت علمی هستم و درخواست دسترسی برگزارکنندگی دارم",
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("first_name", "last_name", "username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].label = "نام"
        self.fields["last_name"].label = "نام خانوادگی"
        self.fields["username"].label = "نام کاربری"
        self.fields["username"].widget.attrs.pop("autofocus", None)
        self.fields["username"].help_text = "حروف انگلیسی، عدد و نشانه‌های @ . + - _"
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

    def clean_email(self):
        return _clean_unique_email(self.cleaned_data["email"])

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


class ProfileForm(forms.ModelForm):
    email = forms.EmailField(label="رایانامه")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")
        labels = {"first_name": "نام", "last_name": "نام خانوادگی"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["email"].widget.attrs["dir"] = "ltr"

    def clean_email(self):
        return _clean_unique_email(self.cleaned_data["email"], self.instance)


class StyledPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "گذرواژه فعلی"
        self.fields["new_password1"].label = "گذرواژه جدید"
        self.fields["new_password2"].label = "تکرار گذرواژه جدید"
        self.fields["new_password2"].help_text = ""
        _style_password_fields(self)


class StyledPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "رایانامه"
        _style_password_fields(self)


class StyledSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "گذرواژه جدید"
        self.fields["new_password2"].label = "تکرار گذرواژه جدید"
        self.fields["new_password2"].help_text = ""
        _style_password_fields(self)
