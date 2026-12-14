"""Generic audit trail: create / update / delete of business models and logins."""
from django.apps import apps
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models.signals import post_delete, post_save, pre_save

from .audit import diff, log_action, snapshot
from .models import AuditLog

A = AuditLog.Action

AUDITED_MODELS = [
    "core.CompanyInformation", "core.SystemSetting",
    "accounts.UserProfile",
    "catalog.SteelSheet", "catalog.EndSpec", "catalog.MaterialRate", "catalog.PSFCode", "catalog.MachineSpec",
    "catalog.MachineRateProfile", "catalog.ReferenceValue",
    "formats.CanFormat", "formats.FormatConsumable", "formats.CalibrationRecord",
    "formats.RoutingStep", "formats.SupplierConfirmation",
    "planning.PrintSpec", "planning.ProductionOrder", "planning.OrderApproval",
]


def _before(sender, instance, raw=False, **kwargs):
    if raw:
        return
    instance._audit_before = None
    if instance.pk and not instance._state.adding:
        old = sender._default_manager.filter(pk=instance.pk).first()
        instance._audit_before = snapshot(old) if old else None


def _action(instance, changes, created):
    if created:
        return A.CREATE
    label = instance._meta.label
    if label == "planning.ProductionOrder" and "status" in changes:
        new = changes["status"]["after"]
        if new == "issued":
            return A.ISSUE
        if new == "cancelled":
            return A.CANCEL
    if label == "planning.OrderApproval" and "decision" in changes:
        return A.APPROVE
    return A.UPDATE


def _after(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    after = snapshot(instance)
    if created:
        changes, detail = None, {"after": after}
    else:
        changes = diff(getattr(instance, "_audit_before", None), after)
        if not changes:
            return
        detail = {"changes": changes}
    log_action(_action(instance, changes, created), instance._meta.app_label, instance, detail=detail)


def _deleted(sender, instance, **kwargs):
    log_action(A.UPDATE, instance._meta.app_label, instance,
               detail={"deleted": True, "before": snapshot(instance)})


def _on_login(sender, request, user, **kwargs):
    log_action(A.LOGIN, "accounts", user=user, entity_type="User",
               entity_id=user.pk, entity_reference=user.get_username())


def _on_login_failed(sender, credentials, request=None, **kwargs):
    log_action(A.FAILED_LOGIN, "accounts", entity_type="User",
               entity_reference=str(credentials.get("username", "")), detail={"username": credentials.get("username", "")})


def connect():
    for label in AUDITED_MODELS:
        model = apps.get_model(label)
        uid = f"audit_{label}"
        pre_save.connect(_before, sender=model, dispatch_uid=f"{uid}_pre", weak=False)
        post_save.connect(_after, sender=model, dispatch_uid=f"{uid}_post", weak=False)
        post_delete.connect(_deleted, sender=model, dispatch_uid=f"{uid}_del", weak=False)
    user_logged_in.connect(_on_login, dispatch_uid="audit_login")
    user_login_failed.connect(_on_login_failed, dispatch_uid="audit_login_failed")


connect()
