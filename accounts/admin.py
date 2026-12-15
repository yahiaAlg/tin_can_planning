from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from import_export.admin import ImportExportModelAdmin

from .models import UserProfile
from .resources import UserProfileResource

User = get_user_model()


class UserProfileInline(admin.StackedInline):
    model = UserProfile
    can_delete = False


class ProfileUserAdmin(UserAdmin):
    list_display = UserAdmin.list_display + ("role",)
    list_select_related = ("profile",)

    @admin.display(description="Role")
    def role(self, obj):
        return obj.profile.get_role_display() if hasattr(obj, "profile") else "—"

    def get_inline_instances(self, request, obj=None):
        # the profile is created by a signal when the user is created
        return [i(self.model, self.admin_site) for i in [UserProfileInline]] if obj else []


admin.site.unregister(User)
admin.site.register(User, ProfileUserAdmin)


@admin.register(UserProfile)
class UserProfileAdmin(ImportExportModelAdmin):
    resource_classes = [UserProfileResource]
    list_display = ("user", "role", "is_active")
    list_filter = ("role", "is_active")
    search_fields = ("user__username",)
