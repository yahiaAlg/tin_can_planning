"""Audit helpers: current-user context, JSON snapshots/diffs and `log_action`."""
import json
from contextvars import ContextVar

from django.core.serializers.json import DjangoJSONEncoder

_current_user = ContextVar("current_user", default=None)

# Fields never written to the audit detail.
EXCLUDED_FIELDS = {"password", "last_login", "updated_at"}


def get_current_user():
    return _current_user.get()


def set_current_user(user):
    """Return a token usable with `reset_current_user` (tests, management commands)."""
    return _current_user.set(user if getattr(user, "is_authenticated", False) else None)


def reset_current_user(token):
    _current_user.reset(token)


def current_user_middleware(get_response):
    """Function-based middleware; place after AuthenticationMiddleware."""
    def middleware(request):
        token = set_current_user(getattr(request, "user", None))
        try:
            return get_response(request)
        finally:
            reset_current_user(token)
    return middleware


class _Encoder(DjangoJSONEncoder):
    def default(self, o):
        try:
            return super().default(o)
        except TypeError:
            return str(o)


def to_jsonable(data):
    return json.loads(json.dumps(data, cls=_Encoder))


def snapshot(instance):
    """JSON-safe dict of the concrete field values of `instance` (FK as ids)."""
    data = {f.attname: getattr(instance, f.attname) for f in instance._meta.concrete_fields
            if f.name not in EXCLUDED_FIELDS}
    return to_jsonable(data)


def diff(before, after):
    return {k: {"before": (before or {}).get(k), "after": v}
            for k, v in after.items() if (before or {}).get(k) != v}


def log_action(action_type, module, instance=None, user=None, detail=None,
               entity_type="", entity_id="", entity_reference=""):
    """Write one immutable AuditLog row (also used explicitly for calculate / export)."""
    from .models import AuditLog

    if instance is not None:
        entity_type = entity_type or instance.__class__.__name__
        entity_id = entity_id or (str(instance.pk) if instance.pk is not None else "")
        entity_reference = entity_reference or str(
            getattr(instance, "reference", None) or getattr(instance, "code", None) or instance)
    user = user or get_current_user()
    return AuditLog.objects.create(
        user=user if getattr(user, "pk", None) else None,
        action_type=action_type, module=module, entity_type=entity_type,
        entity_id=str(entity_id), entity_reference=str(entity_reference)[:100],
        detail_json=to_jsonable(detail or {}),
    )
