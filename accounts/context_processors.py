from django.utils import timezone

from .permissions import capability_flags, get_role


def capabilities(request):
    """Context available in every template (DS §10.2): permissions, role, company, today, pending approvals."""
    from core.models import CompanyInformation
    from planning.models import OrderApproval

    flags = capability_flags(request.user)
    return {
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
