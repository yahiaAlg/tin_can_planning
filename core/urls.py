from django.urls import path

from . import views

app_name = "core"
urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/company/", views.company_view, name="company"),
    path("audit/", views.audit_log, name="audit"),
]
