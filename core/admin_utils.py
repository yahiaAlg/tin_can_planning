from django.core.exceptions import ValidationError
from django.http import HttpResponseRedirect


class ValidationSafeAdmin:
    """Signal guards raise ValidationError (released format, frozen order...). Show it as an admin
    error message instead of a server error and do not report success."""

    def save_model(self, request, obj, form, change):
        try:
            super().save_model(request, obj, form, change)
        except ValidationError as exc:
            request._save_failed = True
            self.message_user(request, " ".join(exc.messages), level="error")

    def delete_model(self, request, obj):
        try:
            super().delete_model(request, obj)
        except ValidationError as exc:
            request._delete_failed = True
            self.message_user(request, " ".join(exc.messages), level="error")

    def response_add(self, request, obj, post_url_continue=None):
        if getattr(request, "_save_failed", False):
            return HttpResponseRedirect(request.path)
        return super().response_add(request, obj, post_url_continue)

    def response_change(self, request, obj):
        if getattr(request, "_save_failed", False):
            return HttpResponseRedirect(request.path)
        return super().response_change(request, obj)

    def response_delete(self, request, obj_display, obj_id):
        if getattr(request, "_delete_failed", False):
            return HttpResponseRedirect(request.path)
        return super().response_delete(request, obj_display, obj_id)


class ReadOnlyInline:
    """Inline that only displays rows (derived results of an order)."""
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
