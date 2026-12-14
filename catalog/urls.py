from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("sheets/", views.sheet_list, name="sheet_list"),
    path("sheets/new/", views.sheet_create, name="sheet_create"),
    path("sheets/<int:pk>/", views.sheet_edit, name="sheet_edit"),
    path("ends/", views.end_list, name="end_list"),
    path("ends/new/", views.end_create, name="end_create"),
    path("ends/<int:pk>/", views.end_edit, name="end_edit"),
    path("rates/", views.rate_list, name="rate_list"),
    path("rates/new/", views.rate_create, name="rate_create"),
    path("rates/<int:pk>/", views.rate_edit, name="rate_edit"),
    path("rates/<int:pk>/price/", views.rate_price, name="rate_price"),
    path("psf/", views.psf_list, name="psf_list"),
    path("psf/new/", views.psf_create, name="psf_create"),
    path("machines/", views.machine_list, name="machine_list"),
    path("machines/new/", views.machine_create, name="machine_create"),
    path("machines/<int:pk>/", views.machine_edit, name="machine_edit"),
    path("machines/<int:machine_pk>/profiles/new/", views.profile_create, name="profile_create"),
    path("profiles/<int:pk>/", views.profile_edit, name="profile_edit"),
    path("profiles/<int:pk>/archive/", views.profile_archive, name="profile_archive"),
    path("profiles/<int:pk>/delete/", views.profile_delete, name="profile_delete"),
    # value lists
    path("lists/", views.list_index, name="list_index"),
    path("lists/<str:key>/", views.list_values, name="list_values"),
    path("lists/<str:key>/new/", views.list_create, name="list_create"),
    path("lists/<str:key>/<int:pk>/", views.list_edit, name="list_edit"),
    path("lists/<str:key>/<int:pk>/toggle/", views.list_toggle, name="list_toggle"),
    path("lists/<str:key>/<int:pk>/delete/", views.list_delete, name="list_delete"),
    # fetch / XHR
    path("api/psf/", views.api_psf_builder, name="api_psf"),
    path("api/lists/<str:key>/", views.api_list_create, name="api_list_create"),
]
