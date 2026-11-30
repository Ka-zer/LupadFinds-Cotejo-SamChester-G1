"""
URL configuration for lupadfinds project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
"""
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
    path("reports/", include("items.urls")),
    path("reports/", include("items.search_urls")),
    path("claims/", include("claims.urls")),
    path("notifications/", include("notifications.urls")),
    path("summary/", include("summary.urls")),
    path("", include("dashboard.urls")),
]

# Custom error pages (templates/404.html, 500.html, 403.html, 400.html)
handler400 = "django.views.defaults.bad_request"
handler403 = "django.views.defaults.permission_denied"
handler404 = "django.views.defaults.page_not_found"
handler500 = "django.views.defaults.server_error"