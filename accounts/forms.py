from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError

from .models import UserProfile

User = get_user_model()


class LoginForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        profile = getattr(user, "profile", None)
        if not user.is_superuser and (profile is None or not profile.is_active):
            raise ValidationError("This account is disabled.", code="inactive")


class UserCreateForm(forms.ModelForm):
    role = forms.ChoiceField(choices=UserProfile.Role.choices, initial=UserProfile.Role.VIEWER)
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Password (again)", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean(self):
        data = super().clean()
        if data.get("password1") != data.get("password2"):
            self.add_error("password2", "The passwords do not match.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        user.save()
        profile = user.profile          # created by the post_save signal
        profile.role = self.cleaned_data["role"]
        profile.save()
        return user


class UserEditForm(forms.ModelForm):
    role = forms.ChoiceField(choices=UserProfile.Role.choices)
    is_active = forms.BooleanField(required=False, label="Active")

    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["role"].initial = self.instance.profile.role
            self.fields["is_active"].initial = self.instance.profile.is_active

    def save(self, commit=True):
        user = super().save(commit=False)
        user.is_active = self.cleaned_data["is_active"]
        user.save()
        profile = user.profile
        profile.role, profile.is_active = self.cleaned_data["role"], self.cleaned_data["is_active"]
        profile.save()
        return user
