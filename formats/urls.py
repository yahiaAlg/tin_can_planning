from django.urls import path

from . import views

app_name = "formats"
urlpatterns = [
    path("formats/", views.format_list, name="list"),
    path("formats/new/", views.format_create, name="create"),
    path("formats/calibration-report/", views.calibration_report, name="calibration_report"),
    path("formats/<int:pk>/", views.format_detail, name="detail"),
    path("formats/<int:pk>/edit/", views.format_edit, name="edit"),
    path("formats/<int:pk>/consumables/", views.format_consumables, name="consumables"),
    path("formats/<int:pk>/consumables/estimate/", views.format_estimate, name="estimate"),
    path("formats/<int:pk>/routing/", views.format_routing, name="routing"),
    path("formats/<int:pk>/confirmation/", views.supplier_confirmation, name="confirmation"),
    path("formats/<int:pk>/calibration/", views.calibration_edit, name="calibration_edit"),
    path("formats/<int:pk>/calibrate/", views.format_calibrate, name="calibrate"),
    path("formats/<int:pk>/release/", views.format_release, name="release"),
    path("formats/<int:pk>/confirm-yield/", views.format_confirm_yield, name="confirm_yield"),
    path("formats/<int:pk>/new-version/", views.format_new_version, name="new_version"),
    path("formats/<int:pk>/archive/", views.format_archive, name="archive"),
    # fetch / XHR
    path("api/formats/geometry/", views.api_format_geometry, name="api_geometry"),
]
