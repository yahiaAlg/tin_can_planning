from django.urls import path

from . import api, views

app_name = "planning"
urlpatterns = [
    path("orders/", views.order_list, name="order_list"),
    path("orders/new/", views.order_create, name="order_create"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),
    path("orders/<int:pk>/edit/", views.order_edit, name="order_edit"),
    path("orders/<int:pk>/calculate/", views.order_calculate, name="order_calculate"),
    path("orders/<int:pk>/issue/", views.order_issue, name="order_issue"),
    path("orders/<int:pk>/cancel/", views.order_cancel, name="order_cancel"),
    path("orders/<int:pk>/close/", views.order_close, name="order_close"),
    path("orders/<int:pk>/print/", views.order_print, name="order_print"),
    path("orders/<int:pk>/bom.csv", views.order_bom_csv, name="order_bom_csv"),
    path("approvals/", views.approval_list, name="approval_list"),
    path("approvals/<int:pk>/", views.approval_decide, name="approval_decide"),
    path("print-specs/", views.printspec_list, name="printspec_list"),
    path("print-specs/new/", views.printspec_create, name="printspec_create"),
    path("print-specs/<int:pk>/", views.printspec_edit, name="printspec_edit"),
    path("reports/<slug:name>/", views.report, name="report"),
    # fetch / XHR
    path("api/calc/preview/", api.api_calc_preview, name="api_preview"),
    path("api/orders/<int:pk>/nesting/", api.api_order_nesting, name="api_nesting"),
    path("api/orders/<int:pk>/line-check/", api.api_order_line_check, name="api_line_check"),
    path("api/reports/<slug:name>/", api.api_report, name="api_report"),
]
