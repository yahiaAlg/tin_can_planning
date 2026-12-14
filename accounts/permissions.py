"""Role -> capability matrix (Req. §9.2) and the decorators that enforce it."""
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

from .models import UserProfile

R = UserProfile.Role
ALL = set(R.values)

CAPABILITIES = {
    "manage_catalog": {R.ADMIN, R.METHODS},       # sheets, formats, ends, routing
    "release_format": {R.ADMIN, R.METHODS},
    "manage_rates": {R.ADMIN, R.METHODS},         # rates and PSF codes
    "manage_machines": {R.ADMIN, R.METHODS},      # machines, routing, limit confirmations
    "manage_lists": {R.ADMIN, R.METHODS},         # value lists feeding the selects (PSF segments, grades, units...)
    "enter_prices": {R.ADMIN, R.PURCHASING},
    "view_prices": {R.ADMIN, R.PURCHASING},       # rule 13.3.2
    "view_costs": {R.ADMIN, R.PURCHASING, R.MANAGER},  # amounts derived from prices (interpretation)
    "edit_orders": {R.ADMIN, R.PLANNER},
    "calculate": ALL,
    "approve_orders": {R.ADMIN, R.MANAGER},
    "issue_orders": {R.ADMIN, R.PLANNER},
    "cancel_orders": {R.ADMIN, R.PLANNER, R.MANAGER},
    "export": {R.ADMIN, R.METHODS, R.PLANNER, R.PURCHASING, R.MANAGER},
    "view_reports": ALL,
    "view_audit": {R.ADMIN, R.MANAGER},
    "manage_system": {R.ADMIN},                   # settings, company information, users
}


def get_role(user):
    """Effective role of `user`, or None (anonymous, inactive profile, no profile)."""
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return R.ADMIN
    profile = getattr(user, "profile", None)
    if profile is None or not profile.is_active:
        return None
    return profile.role


def has_capability(user, capability):
    return get_role(user) in CAPABILITIES[capability]


def capability_flags(user):
    return {cap: has_capability(user, cap) for cap in CAPABILITIES}


def capability_required(capability):
    """Function-view decorator: anonymous -> login page, missing capability -> 403."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not has_capability(request.user, capability):
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator
