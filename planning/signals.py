from django.core.exceptions import ValidationError
from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver
from django.utils import timezone

from core.audit import get_current_user
from core.models import DocumentSequence

from .models import BOMLine, LineCheck, LossBreakdown, OrderApproval, ProductionOrder

S = ProductionOrder.Status
D = OrderApproval.Decision

# Fields still editable on a frozen (issued) order.
ORDER_MUTABLE_AFTER_ISSUE = {"status", "actuals", "cancel_reason"}
BOM_MUTABLE_AFTER_ISSUE = {"unit_price", "amount"}  # purchasing prices the issued BOM


@receiver(pre_save, sender=ProductionOrder, dispatch_uid="planning_order_reference")
def assign_reference(sender, instance, raw=False, **kwargs):
    if not raw and not instance.reference:
        instance.reference = DocumentSequence.next_reference("OF")


@receiver(pre_save, sender=ProductionOrder, dispatch_uid="planning_order_guard")
def guard_order(sender, instance, raw=False, **kwargs):
    instance._entered_pending = False
    if raw or instance._state.adding:
        return
    old = ProductionOrder.objects.filter(pk=instance.pk).first()
    if old is None:
        return

    if old.status != instance.status:
        if not old.can_transition_to(instance.status):
            raise ValidationError(f"Transition {old.status} -> {instance.status} is not allowed.")
        new = instance.status
        if new == S.ISSUED:
            last = old.approvals.order_by("-id").first()
            if last is not None and last.decision != D.APPROVED:
                raise ValidationError("The order has no approved decision; it cannot be issued.")
            if old.status == S.PENDING_APPROVAL and last is None:
                raise ValidationError("A pending-approval order needs an approval before issue.")
            if not (instance.frozen_inputs and instance.frozen_results and instance.rate_versions):
                raise ValidationError("Issuing requires frozen inputs, results and rate versions.")
            instance.issued_at = timezone.now()
        elif new == S.CANCELLED and old.issued_at and not instance.cancel_reason.strip():
            raise ValidationError("Cancelling an issued order requires a reason.")
        elif new == S.CLOSED and not instance.actuals:
            raise ValidationError("Closing an order requires the actual consumption.")
        elif new == S.PENDING_APPROVAL:
            instance._entered_pending = True

    if old.issued_at is not None:  # frozen (rule 18.3.3)
        changed = [f.name for f in ProductionOrder._meta.concrete_fields
                   if f.name not in ORDER_MUTABLE_AFTER_ISSUE and getattr(old, f.attname) != getattr(instance, f.attname)]
        if changed:
            raise ValidationError(f"An issued order is frozen ({', '.join(changed)}).")


@receiver(post_save, sender=ProductionOrder, dispatch_uid="planning_order_request_approval")
def request_approval(sender, instance, raw=False, **kwargs):
    """Entering *pending approval* opens an approval request."""
    if raw or not getattr(instance, "_entered_pending", False):
        return
    instance._entered_pending = False
    user = get_current_user() or instance.created_by
    OrderApproval.objects.create(production_order=instance, requested_by=user)


@receiver(pre_delete, sender=ProductionOrder, dispatch_uid="planning_order_nodelete")
def forbid_issued_delete(sender, instance, **kwargs):
    if instance.issued_at is not None:
        raise ValidationError("An issued order cannot be deleted; cancel it instead.")


# ---- Approvals -------------------------------------------------------------------------
@receiver(pre_save, sender=OrderApproval, dispatch_uid="planning_approval_guard")
def guard_approval(sender, instance, raw=False, **kwargs):
    if raw:
        return
    if not instance._state.adding:
        old = OrderApproval.objects.filter(pk=instance.pk).first()
        if old and old.decision != D.PENDING:
            raise ValidationError("A decided approval cannot be changed.")
    if instance.decision != D.PENDING:
        instance.decided_at = instance.decided_at or timezone.now()
        instance.approved_by = instance.approved_by or get_current_user()


@receiver(post_save, sender=OrderApproval, dispatch_uid="planning_approval_apply")
def apply_rejection(sender, instance, raw=False, **kwargs):
    """Rejected: pending approval -> draft (FS §13.3). Approved: the planner then issues."""
    if raw or instance.decision != D.REJECTED:
        return
    order = ProductionOrder.objects.get(pk=instance.production_order_id)
    if order.status == S.PENDING_APPROVAL:
        order.status = S.DRAFT
        order.save()


# ---- Frozen results --------------------------------------------------------------------
def _order_frozen(order_id):
    return ProductionOrder.objects.filter(pk=order_id, issued_at__isnull=False).exists()


@receiver(pre_save, sender=BOMLine, dispatch_uid="planning_bom_frozen")
@receiver(pre_save, sender=LossBreakdown, dispatch_uid="planning_loss_frozen")
@receiver(pre_save, sender=LineCheck, dispatch_uid="planning_line_frozen")
def guard_frozen_results(sender, instance, raw=False, **kwargs):
    if raw or not _order_frozen(instance.production_order_id):
        return
    old = None if instance._state.adding else sender.objects.filter(pk=instance.pk).first()
    if sender is BOMLine and old is not None:
        changed = [f.name for f in BOMLine._meta.concrete_fields
                   if f.name not in BOM_MUTABLE_AFTER_ISSUE and getattr(old, f.attname) != getattr(instance, f.attname)]
        if not changed:
            return
    raise ValidationError("Results of an issued order are frozen.")


@receiver(pre_delete, sender=BOMLine, dispatch_uid="planning_bom_nodelete")
@receiver(pre_delete, sender=LossBreakdown, dispatch_uid="planning_loss_nodelete")
@receiver(pre_delete, sender=LineCheck, dispatch_uid="planning_line_nodelete")
def forbid_frozen_delete(sender, instance, **kwargs):
    if _order_frozen(instance.production_order_id):
        raise ValidationError("Results of an issued order cannot be deleted.")
