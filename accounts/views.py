from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.forms import SetPasswordForm
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.http import edit_object, paginate
from core.sorting import table_queryset

from .forms import LoginForm, UserCreateForm, UserEditForm
from .permissions import capability_required

User = get_user_model()


def login_view(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    form = LoginForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        target = request.POST.get("next") or request.GET.get("next")
        if target and url_has_allowed_host_and_scheme(target, {request.get_host()}, request.is_secure()):
            return redirect(target)
        return redirect("core:dashboard")
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def logout_view(request):
    logout(request)
    return redirect("accounts:login")


USER_SORT = {"username": "username", "name": ("last_name", "first_name"), "email": "email", "role": "profile__role",
             "status": "profile__is_active", "last_login": "last_login"}


@capability_required("manage_system")
def user_list(request):
    users = table_queryset(request, User.objects.select_related("profile").order_by("username"), USER_SORT)
    return render(request, "accounts/user_list.html", {"page": paginate(request, users)})


@capability_required("manage_system")
def user_create(request):
    return edit_object(request, UserCreateForm, "accounts/user_form.html", "accounts:user_list",
                       success="User created.")


@capability_required("manage_system")
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    return edit_object(request, UserEditForm, "accounts/user_form.html", "accounts:user_list",
                       instance=user, success="User updated.")


@capability_required("manage_system")
def user_password(request, pk):
    user = get_object_or_404(User, pk=pk)
    form = SetPasswordForm(user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        if user == request.user:
            update_session_auth_hash(request, user)
        messages.success(request, "Password changed.")
        return redirect("accounts:user_list")
    return render(request, "accounts/user_password.html", {"form": form, "object": user})
