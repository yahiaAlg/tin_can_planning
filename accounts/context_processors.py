from django.utils import timezone

from .permissions import capability_flags, get_role


def capabilities(request):
    """Context available in every template (DS §10.2): permissions, role, company, today, pending approvals."""
    from core.models import CompanyInformation
    from planning.models import OrderApproval

    flags = capability_flags(request.user)
    ref_manage = {}
    if request.user.is_authenticated:
        from django.urls import reverse

        from catalog import references as refs
        for d in refs.LISTS.values():
            if refs.can_manage(request.user, d):
                ref_manage[d.key] = {
                    "title": d.title, "singular": d.singular, "hint": d.code_hint, "maxLen": d.max_len,
                    "parent": d.parent, "parentLabel": d.parent_label, "groupLabel": d.group_label,
                    "groupChoices": list(d.group_choices), "extraLabel": d.extra_label, "extraHint": d.extra_hint,
                    "url": reverse("catalog:api_list_create", args=[d.key]),
                    "manage": reverse("catalog:list_values", args=[d.key])}
    return {
        "ref_manage": ref_manage,
        "perms_map": flags,
        "user_role": get_role(request.user),
        "can_see_prices": flags["view_prices"],
        "app_name": "Planification",
        "company": CompanyInformation.objects.first() if request.user.is_authenticated else None,
        "today": timezone.localdate(),
        "language": getattr(request, "LANGUAGE_CODE", "fr"),
        "pending_approvals_count": (OrderApproval.objects.filter(decision="pending").count()
                                    if flags["approve_orders"] else 0),
    }
