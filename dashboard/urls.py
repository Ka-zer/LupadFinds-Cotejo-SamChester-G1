from django.urls import path
from . import manage_views, views

urlpatterns = [
    path("", views.LandingView.as_view(), name="landing"),
    path("home/", views.DashboardRedirectView.as_view(), name="dashboard"),
    path("dashboard/student/", views.StudentDashboardView.as_view(), name="student_dashboard"),
    path("dashboard/staff/", views.StaffDashboardView.as_view(), name="staff_dashboard"),
    path("dashboard/admin/", views.AdminDashboardView.as_view(), name="admin_dashboard"),

    # Admin-only management pages (replace the Django admin links)
    path("manage/users/", manage_views.UserListView.as_view(), name="manage_users"),
    path("manage/users/<int:pk>/edit/", manage_views.UserUpdateView.as_view(), name="manage_user_edit"),
    path("manage/users/<int:pk>/delete/", manage_views.UserDeleteView.as_view(), name="manage_user_delete"),
    path("manage/catalog/", manage_views.CatalogView.as_view(), name="manage_catalog"),
    path("manage/catalog/<str:kind>/new/", manage_views.CatalogCreateView.as_view(), name="manage_catalog_add"),
    path("manage/catalog/<str:kind>/<int:pk>/edit/", manage_views.CatalogUpdateView.as_view(), name="manage_catalog_edit"),
    path("manage/catalog/<str:kind>/<int:pk>/delete/", manage_views.CatalogDeleteView.as_view(), name="manage_catalog_delete"),
]