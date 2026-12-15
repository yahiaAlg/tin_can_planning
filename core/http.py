"""Small helpers shared by the function-based views."""
import json
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import redirect, render

from accounts.permissions import capability_required, has_capability
from planning.engine import CalculationError
from planning.engine.serialize import jsonable


PAGE_SIZES = (10, 25, 50, 100)          # choices of the rows-per-page selector


def page_size(request, default=25):
    """`?per_page=` when it is one of the offered sizes, else the page's default."""
    try:
        size = int(request.GET.get("per_page", ""))
    except ValueError:
        return default
    return size if size in PAGE_SIZES else default


def paginate(request, queryset, per_page=25):
    """One page of `queryset` (`?page=`, `?per_page=`). The page also carries what the pagination bar draws:
    `sizes` (selector choices) and `elided` (page numbers with gaps, e.g. 1 … 4 5 [6] 7 8 … 20)."""
    if hasattr(queryset, "ordered") and not queryset.ordered:
        queryset = queryset.order_by("pk")                  # a stable order is needed to page
    paginator = Paginator(queryset, page_size(request, per_page))
    page = paginator.get_page(request.GET.get("page"))      # out-of-range / invalid -> nearest valid page
    page.sizes = PAGE_SIZES
    page.elided = list(paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1))
    return page


def error_messages(exc):
    if isinstance(exc, ValidationError):
        return exc.messages
    return [str(exc)]


def run_action(request, func, *args, success=None, **kwargs):
    """Run a service call from a POST view; flash its outcome. Returns the result or None on failure."""
    try:
        result = func(*args, **kwargs)
    except CalculationError as exc:
        from planning.presenters import warning_text
        messages.error(request, f"{exc.code} : {warning_text(exc.code, 'error', exc.message)}")
        return None
    except ValidationError as exc:
        for msg in error_messages(exc):
            messages.error(request, msg)
        return None
    if success:
        messages.success(request, success)
    return result if result is not None else True


def edit_object(request, form_class, template, success_url, instance=None, success="Saved.",
                context=None, form_kwargs=None, on_saved=None):
    """GET/POST form handling with Post-Redirect-Get. `success_url` is a URL name or a callable(obj)."""
    kwargs = dict(form_kwargs or {})
    form = form_class(request.POST or None, instance=instance, **kwargs)
    if request.method == "POST" and form.is_valid():
        try:
            obj = form.save()
            if on_saved:
                on_saved(obj, form)
        except ValidationError as exc:
            for msg in error_messages(exc):
                form.add_error(None, msg)
        else:
            messages.success(request, success)
            target = success_url(obj) if callable(success_url) else success_url
            return redirect(*target) if isinstance(target, tuple) else redirect(target)
    return render(request, template, {"form": form, "object": instance, **(context or {})})


# ---- JSON endpoints (only where the spec requires live computation) ----------------------
def api_view(capability):
    """Decorator for fetch/XHR endpoints: JSON errors instead of redirects and HTML error pages."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return JsonResponse({"error": "Authentication required."}, status=401)
            if not has_capability(request.user, capability):
                return JsonResponse({"error": "Permission denied."}, status=403)
            try:
                return view(request, *args, **kwargs)
            except CalculationError as exc:
                from planning.presenters import warning_text      # French wording of the blocking code
                return JsonResponse({"error": exc.message, "code": exc.code,
                                     "text": warning_text(exc.code, "error", exc.message)}, status=422)
            except ValidationError as exc:
                return JsonResponse({"error": " ".join(exc.messages)}, status=400)
            except (ValueError, KeyError, InvalidOperation, TypeError) as exc:
                return JsonResponse({"error": f"Invalid request: {exc}"}, status=400)
        return wrapper
    return decorator


def json_body(request):
    if request.content_type == "application/json":
        return json.loads(request.body or b"{}")
    return request.POST.dict() if request.method == "POST" else request.GET.dict()


def json_response(data, status=200):
    return JsonResponse(jsonable(data), status=status, safe=False)


def dec(value, name):
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"{name} must be a number")
